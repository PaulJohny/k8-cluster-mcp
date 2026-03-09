"""
Kubernetes MCP Server
Exposes Kubernetes cluster details and status via the Model Context Protocol.
Supports both stdio (local) and SSE/HTTP (network) transports.
"""

from __future__ import annotations

import os
import logging
from typing import Optional
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP
from kubernetes import client, config
from kubernetes.client.rest import ApiException

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Kubernetes client initialisation (lazy) ───────────────────────────────────

_k8s_ready = False
core_v1: client.CoreV1Api
apps_v1: client.AppsV1Api
version: client.VersionApi


def _ensure_k8s() -> None:
    """Load kubeconfig on first use: prefer in-cluster, fall back to ~/.kube/config."""
    global _k8s_ready, core_v1, apps_v1, version
    if _k8s_ready:
        return
    try:
        config.load_incluster_config()
        logger.info("Using in-cluster Kubernetes config")
    except config.ConfigException:
        config.load_kube_config()
        logger.info("Using local kubeconfig")
    core_v1 = client.CoreV1Api()
    apps_v1 = client.AppsV1Api()
    version = client.VersionApi()
    _k8s_ready = True

# ── Helpers ───────────────────────────────────────────────────────────────────

def _age(ts) -> str:
    """Return human-readable age string from a Kubernetes timestamp."""
    if ts is None:
        return "unknown"
    now = datetime.now(timezone.utc)
    delta = now - ts
    s = int(delta.total_seconds())
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    if s < 86400:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def _conditions(conds) -> list[dict]:
    if not conds:
        return []
    return [{"type": c.type, "status": c.status, "reason": getattr(c, "reason", None)} for c in conds]


# ── MCP server ────────────────────────────────────────────────────────────────

mcp = FastMCP(
    "Kubernetes Cluster MCP Server",
    instructions=(
        "This server provides read-only access to Kubernetes cluster information. "
        "Use the available tools to inspect nodes, pods, deployments, services, "
        "events, and overall cluster health."
    ),
)

# ── Tools ─────────────────────────────────────────────────────────────────────

@mcp.tool()
def get_cluster_info() -> dict:
    """Return Kubernetes API server version and build metadata."""
    _ensure_k8s()
    v = version.get_code()
    return {
        "git_version":  v.git_version,
        "major":        v.major,
        "minor":        v.minor,
        "platform":     v.platform,
        "go_version":   v.go_version,
        "build_date":   v.build_date,
        "compiler":     v.compiler,
    }


@mcp.tool()
def get_nodes() -> list[dict]:
    """Return all nodes with status, conditions, capacity, and allocatable resources."""
    _ensure_k8s()
    nodes = core_v1.list_node().items
    result = []
    for n in nodes:
        status = n.status
        conditions = _conditions(status.conditions)
        ready = next((c["status"] for c in conditions if c["type"] == "Ready"), "Unknown")
        result.append({
            "name":        n.metadata.name,
            "ready":       ready,
            "roles":       [
                k.split("/")[-1]
                for k in (n.metadata.labels or {})
                if k.startswith("node-role.kubernetes.io/")
            ],
            "age":         _age(n.metadata.creation_timestamp),
            "os_image":    status.node_info.os_image if status.node_info else None,
            "kernel":      status.node_info.kernel_version if status.node_info else None,
            "container_runtime": status.node_info.container_runtime_version if status.node_info else None,
            "capacity":    {k: v for k, v in (status.capacity or {}).items()},
            "allocatable": {k: v for k, v in (status.allocatable or {}).items()},
            "conditions":  conditions,
            "taints":      [
                {"key": t.key, "effect": t.effect, "value": getattr(t, "value", None)}
                for t in (n.spec.taints or [])
            ],
        })
    return result


@mcp.tool()
def get_namespaces() -> list[dict]:
    """Return all namespaces with their phase/status and age."""
    _ensure_k8s()
    nss = core_v1.list_namespace().items
    return [
        {
            "name":   ns.metadata.name,
            "status": ns.status.phase,
            "age":    _age(ns.metadata.creation_timestamp),
            "labels": ns.metadata.labels or {},
        }
        for ns in nss
    ]


@mcp.tool()
def get_pods(namespace: Optional[str] = None, field_selector: Optional[str] = None) -> list[dict]:
    """
    Return pods with phase, node, restarts, and container statuses.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
        field_selector: Optional Kubernetes field selector, e.g. 'status.phase=Running'.
    """
    _ensure_k8s()
    kwargs: dict = {}
    if field_selector:
        kwargs["field_selector"] = field_selector

    if namespace:
        pods = core_v1.list_namespaced_pod(namespace, **kwargs).items
    else:
        pods = core_v1.list_pod_for_all_namespaces(**kwargs).items

    result = []
    for p in pods:
        containers = []
        for cs in (p.status.container_statuses or []):
            state_key = "unknown"
            if cs.state:
                if cs.state.running:
                    state_key = "running"
                elif cs.state.waiting:
                    state_key = f"waiting:{cs.state.waiting.reason}"
                elif cs.state.terminated:
                    state_key = f"terminated:{cs.state.terminated.reason}"
            containers.append({
                "name":     cs.name,
                "ready":    cs.ready,
                "restarts": cs.restart_count,
                "state":    state_key,
                "image":    cs.image,
            })

        result.append({
            "name":        p.metadata.name,
            "namespace":   p.metadata.namespace,
            "phase":       p.status.phase,
            "node":        p.spec.node_name,
            "pod_ip":      p.status.pod_ip,
            "age":         _age(p.metadata.creation_timestamp),
            "containers":  containers,
            "conditions":  _conditions(p.status.conditions),
            "labels":      p.metadata.labels or {},
        })
    return result


@mcp.tool()
def get_deployments(namespace: Optional[str] = None) -> list[dict]:
    """
    Return deployments with desired/ready/available replica counts.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
    """
    _ensure_k8s()
    if namespace:
        deps = apps_v1.list_namespaced_deployment(namespace).items
    else:
        deps = apps_v1.list_deployment_for_all_namespaces().items

    return [
        {
            "name":               d.metadata.name,
            "namespace":          d.metadata.namespace,
            "age":                _age(d.metadata.creation_timestamp),
            "desired":            d.spec.replicas,
            "ready":              d.status.ready_replicas or 0,
            "available":          d.status.available_replicas or 0,
            "updated":            d.status.updated_replicas or 0,
            "strategy":           d.spec.strategy.type if d.spec.strategy else None,
            "conditions":         _conditions(d.status.conditions),
            "selector":           d.spec.selector.match_labels if d.spec.selector else {},
        }
        for d in deps
    ]


@mcp.tool()
def get_services(namespace: Optional[str] = None) -> list[dict]:
    """
    Return services with type, cluster IP, external IP, and port mappings.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
    """
    _ensure_k8s()
    if namespace:
        svcs = core_v1.list_namespaced_service(namespace).items
    else:
        svcs = core_v1.list_service_for_all_namespaces().items

    result = []
    for s in svcs:
        external_ips = []
        if s.status.load_balancer and s.status.load_balancer.ingress:
            external_ips = [
                ing.ip or ing.hostname
                for ing in s.status.load_balancer.ingress
            ]
        result.append({
            "name":         s.metadata.name,
            "namespace":    s.metadata.namespace,
            "type":         s.spec.type,
            "cluster_ip":   s.spec.cluster_ip,
            "external_ips": external_ips or (s.spec.external_i_ps or []),
            "ports": [
                {
                    "name":        p.name,
                    "port":        p.port,
                    "target_port": str(p.target_port),
                    "protocol":    p.protocol,
                    "node_port":   getattr(p, "node_port", None),
                }
                for p in (s.spec.ports or [])
            ],
            "selector": s.spec.selector or {},
            "age":      _age(s.metadata.creation_timestamp),
        })
    return result


@mcp.tool()
def get_daemonsets(namespace: Optional[str] = None) -> list[dict]:
    """
    Return DaemonSets with scheduled/ready/available counts.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
    """
    _ensure_k8s()
    if namespace:
        dss = apps_v1.list_namespaced_daemon_set(namespace).items
    else:
        dss = apps_v1.list_daemon_set_for_all_namespaces().items

    return [
        {
            "name":               ds.metadata.name,
            "namespace":          ds.metadata.namespace,
            "age":                _age(ds.metadata.creation_timestamp),
            "desired":            ds.status.desired_number_scheduled,
            "current":            ds.status.current_number_scheduled,
            "ready":              ds.status.number_ready,
            "available":          ds.status.number_available or 0,
            "misscheduled":       ds.status.number_misscheduled,
            "update_strategy":    ds.spec.update_strategy.type if ds.spec.update_strategy else None,
        }
        for ds in dss
    ]


@mcp.tool()
def get_statefulsets(namespace: Optional[str] = None) -> list[dict]:
    """
    Return StatefulSets with replica counts and update strategy.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
    """
    _ensure_k8s()
    if namespace:
        sss = apps_v1.list_namespaced_stateful_set(namespace).items
    else:
        sss = apps_v1.list_stateful_set_for_all_namespaces().items

    return [
        {
            "name":             ss.metadata.name,
            "namespace":        ss.metadata.namespace,
            "age":              _age(ss.metadata.creation_timestamp),
            "desired":          ss.spec.replicas,
            "ready":            ss.status.ready_replicas or 0,
            "current":          ss.status.current_replicas or 0,
            "update_strategy":  ss.spec.update_strategy.type if ss.spec.update_strategy else None,
            "service_name":     ss.spec.service_name,
        }
        for ss in sss
    ]


@mcp.tool()
def get_persistent_volumes() -> list[dict]:
    """Return all PersistentVolumes with capacity, access modes, reclaim policy, and status."""
    _ensure_k8s()
    pvs = core_v1.list_persistent_volume().items
    return [
        {
            "name":            pv.metadata.name,
            "capacity":        pv.spec.capacity or {},
            "access_modes":    pv.spec.access_modes or [],
            "reclaim_policy":  pv.spec.persistent_volume_reclaim_policy,
            "status":          pv.status.phase,
            "claim":           (
                f"{pv.spec.claim_ref.namespace}/{pv.spec.claim_ref.name}"
                if pv.spec.claim_ref else None
            ),
            "storage_class":   pv.spec.storage_class_name,
            "age":             _age(pv.metadata.creation_timestamp),
        }
        for pv in pvs
    ]


@mcp.tool()
def get_resource_quotas(namespace: Optional[str] = None) -> list[dict]:
    """
    Return ResourceQuotas showing hard limits and current usage.

    Args:
        namespace: Filter by namespace (omit or None for all namespaces).
    """
    _ensure_k8s()
    if namespace:
        rqs = core_v1.list_namespaced_resource_quota(namespace).items
    else:
        rqs = core_v1.list_resource_quota_for_all_namespaces().items

    return [
        {
            "name":      rq.metadata.name,
            "namespace": rq.metadata.namespace,
            "hard":      dict(rq.status.hard or {}),
            "used":      dict(rq.status.used or {}),
        }
        for rq in rqs
    ]


@mcp.tool()
def get_events(
    namespace: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = 50,
) -> list[dict]:
    """
    Return recent cluster events, optionally filtered by namespace and type.

    Args:
        namespace:  Filter by namespace (omit for all namespaces).
        event_type: 'Warning' or 'Normal' (omit for all types).
        limit:      Maximum number of events to return (default 50).
    """
    _ensure_k8s()
    kwargs: dict = {"limit": limit}
    if event_type:
        kwargs["field_selector"] = f"type={event_type}"

    if namespace:
        raw = core_v1.list_namespaced_event(namespace, **kwargs).items
    else:
        raw = core_v1.list_event_for_all_namespaces(**kwargs).items

    events = []
    for e in raw:
        events.append({
            "namespace":   e.metadata.namespace,
            "name":        e.metadata.name,
            "type":        e.type,
            "reason":      e.reason,
            "message":     e.message,
            "object":      f"{e.involved_object.kind}/{e.involved_object.name}",
            "count":       e.count or 1,
            "first_seen":  str(e.first_timestamp) if e.first_timestamp else None,
            "last_seen":   str(e.last_timestamp) if e.last_timestamp else None,
        })

    # Sort by last_seen descending
    events.sort(key=lambda x: x["last_seen"] or "", reverse=True)
    return events[:limit]


@mcp.tool()
def describe_pod(name: str, namespace: str = "default") -> dict:
    """
    Return detailed information for a specific Pod including init containers,
    volumes, and recent events.

    Args:
        name:      Pod name.
        namespace: Pod namespace (default: 'default').
    """
    _ensure_k8s()
    try:
        p = core_v1.read_namespaced_pod(name, namespace)
    except ApiException as e:
        return {"error": f"Pod '{namespace}/{name}' not found: {e.reason}"}

    init_containers = [
        {
            "name":  c.name,
            "image": c.image,
            "ready": (
                next(
                    (cs.ready for cs in (p.status.init_container_statuses or []) if cs.name == c.name),
                    False,
                )
            ),
        }
        for c in (p.spec.init_containers or [])
    ]

    volumes = [
        {
            "name":   v.name,
            "type":   next(
                (k for k in vars(v).keys() if not k.startswith("_") and k != "name" and getattr(v, k) is not None),
                "unknown",
            ),
        }
        for v in (p.spec.volumes or [])
    ]

    # Fetch events for this pod
    try:
        pod_events_raw = core_v1.list_namespaced_event(
            namespace,
            field_selector=f"involvedObject.name={name},involvedObject.kind=Pod",
        ).items
        pod_events = [
            {"type": e.type, "reason": e.reason, "message": e.message, "count": e.count}
            for e in pod_events_raw
        ]
    except ApiException:
        pod_events = []

    return {
        "name":             p.metadata.name,
        "namespace":        p.metadata.namespace,
        "uid":              p.metadata.uid,
        "node":             p.spec.node_name,
        "service_account":  p.spec.service_account_name,
        "phase":            p.status.phase,
        "pod_ip":           p.status.pod_ip,
        "host_ip":          p.status.host_ip,
        "age":              _age(p.metadata.creation_timestamp),
        "labels":           p.metadata.labels or {},
        "annotations":      p.metadata.annotations or {},
        "qos_class":        p.status.qos_class,
        "priority":         p.spec.priority,
        "init_containers":  init_containers,
        "containers": [
            {
                "name":    c.name,
                "image":   c.image,
                "command": c.command,
                "args":    c.args,
                "ports":   [{"name": pt.name, "container_port": pt.container_port, "protocol": pt.protocol} for pt in (c.ports or [])],
                "resources": {
                    "requests": dict(c.resources.requests or {}) if c.resources else {},
                    "limits":   dict(c.resources.limits or {}) if c.resources else {},
                },
                "env": [
                    {"name": e.name, "value": e.value or "(from secret/configmap)"}
                    for e in (c.env or [])
                ],
            }
            for c in (p.spec.containers or [])
        ],
        "volumes":          volumes,
        "conditions":       _conditions(p.status.conditions),
        "events":           pod_events,
    }


@mcp.tool()
def get_cluster_health() -> dict:
    """
    Return a high-level health summary of the cluster including node readiness,
    pod phase counts, and any recent Warning events.
    """
    _ensure_k8s()
    # Nodes
    nodes = core_v1.list_node().items
    node_summary = {"total": len(nodes), "ready": 0, "not_ready": 0}
    for n in nodes:
        conds = {c.type: c.status for c in (n.status.conditions or [])}
        if conds.get("Ready") == "True":
            node_summary["ready"] += 1
        else:
            node_summary["not_ready"] += 1

    # Pods
    pods = core_v1.list_pod_for_all_namespaces().items
    pod_phases: dict[str, int] = {}
    for p in pods:
        phase = p.status.phase or "Unknown"
        pod_phases[phase] = pod_phases.get(phase, 0) + 1

    # Recent warnings
    try:
        warnings = core_v1.list_event_for_all_namespaces(
            field_selector="type=Warning", limit=10
        ).items
        recent_warnings = [
            {"object": f"{e.involved_object.kind}/{e.involved_object.name}", "reason": e.reason, "message": e.message}
            for e in warnings
        ]
    except ApiException:
        recent_warnings = []

    # Namespaces
    namespaces = core_v1.list_namespace().items
    active_ns = sum(1 for ns in namespaces if ns.status.phase == "Active")

    return {
        "nodes":           node_summary,
        "pods":            pod_phases,
        "namespaces":      {"total": len(namespaces), "active": active_ns},
        "recent_warnings": recent_warnings,
    }


@mcp.tool()
def get_cluster_status_report(namespace: Optional[str] = None, warning_limit: int = 20) -> dict:
    """
    Return a detailed status report for the cluster or a single namespace.

    Args:
        namespace: Optional namespace scope. If omitted, includes all namespaces.
        warning_limit: Maximum number of warning events to include.
    """
    _ensure_k8s()

    # Cluster version and node state are always cluster-wide.
    v = version.get_code()
    nodes = core_v1.list_node().items
    node_details = []
    for node in nodes:
        conds = _conditions(node.status.conditions)
        ready = next((c["status"] for c in conds if c["type"] == "Ready"), "Unknown")
        node_details.append(
            {
                "name": node.metadata.name,
                "ready": ready,
                "roles": [
                    k.split("/")[-1]
                    for k in (node.metadata.labels or {})
                    if k.startswith("node-role.kubernetes.io/")
                ],
                "age": _age(node.metadata.creation_timestamp),
                "conditions": conds,
            }
        )

    # Namespace-scoped workload/resource data.
    if namespace:
        pods = core_v1.list_namespaced_pod(namespace).items
        deployments = apps_v1.list_namespaced_deployment(namespace).items
        daemonsets = apps_v1.list_namespaced_daemon_set(namespace).items
        statefulsets = apps_v1.list_namespaced_stateful_set(namespace).items
        services = core_v1.list_namespaced_service(namespace).items
        events = core_v1.list_namespaced_event(
            namespace, field_selector="type=Warning", limit=warning_limit
        ).items
    else:
        pods = core_v1.list_pod_for_all_namespaces().items
        deployments = apps_v1.list_deployment_for_all_namespaces().items
        daemonsets = apps_v1.list_daemon_set_for_all_namespaces().items
        statefulsets = apps_v1.list_stateful_set_for_all_namespaces().items
        services = core_v1.list_service_for_all_namespaces().items
        events = core_v1.list_event_for_all_namespaces(
            field_selector="type=Warning", limit=warning_limit
        ).items

    pod_phases: dict[str, int] = {}
    non_running_pods = []
    for pod in pods:
        phase = pod.status.phase or "Unknown"
        pod_phases[phase] = pod_phases.get(phase, 0) + 1
        if phase != "Running":
            non_running_pods.append(
                {
                    "namespace": pod.metadata.namespace,
                    "name": pod.metadata.name,
                    "phase": phase,
                    "node": pod.spec.node_name,
                }
            )

    unhealthy_deployments = [
        {
            "namespace": d.metadata.namespace,
            "name": d.metadata.name,
            "desired": d.spec.replicas or 0,
            "ready": d.status.ready_replicas or 0,
            "available": d.status.available_replicas or 0,
        }
        for d in deployments
        if (d.status.available_replicas or 0) < (d.spec.replicas or 0)
    ]

    unhealthy_daemonsets = [
        {
            "namespace": ds.metadata.namespace,
            "name": ds.metadata.name,
            "desired": ds.status.desired_number_scheduled or 0,
            "ready": ds.status.number_ready or 0,
        }
        for ds in daemonsets
        if (ds.status.number_ready or 0) < (ds.status.desired_number_scheduled or 0)
    ]

    unhealthy_statefulsets = [
        {
            "namespace": ss.metadata.namespace,
            "name": ss.metadata.name,
            "desired": ss.spec.replicas or 0,
            "ready": ss.status.ready_replicas or 0,
        }
        for ss in statefulsets
        if (ss.status.ready_replicas or 0) < (ss.spec.replicas or 0)
    ]

    warnings = [
        {
            "namespace": e.metadata.namespace,
            "object": f"{e.involved_object.kind}/{e.involved_object.name}",
            "reason": e.reason,
            "message": e.message,
            "last_seen": str(e.last_timestamp) if e.last_timestamp else None,
        }
        for e in events
    ]
    warnings.sort(key=lambda x: x["last_seen"] or "", reverse=True)

    return {
        "scope": namespace or "cluster",
        "cluster_version": {
            "git_version": v.git_version,
            "platform": v.platform,
        },
        "summary": {
            "nodes_total": len(nodes),
            "nodes_ready": sum(1 for n in node_details if n["ready"] == "True"),
            "pods_total": len(pods),
            "pod_phases": pod_phases,
            "deployments_total": len(deployments),
            "daemonsets_total": len(daemonsets),
            "statefulsets_total": len(statefulsets),
            "services_total": len(services),
            "warning_events": len(warnings),
        },
        "problems": {
            "nodes_not_ready": [n for n in node_details if n["ready"] != "True"],
            "pods_not_running": non_running_pods,
            "deployments_not_available": unhealthy_deployments,
            "daemonsets_not_ready": unhealthy_daemonsets,
            "statefulsets_not_ready": unhealthy_statefulsets,
            "recent_warnings": warnings[:warning_limit],
        },
    }


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    host      = os.environ.get("MCP_HOST", "0.0.0.0")
    port      = int(os.environ.get("MCP_PORT", "8080"))

    if transport == "sse":
        logger.info("Starting MCP server with SSE transport on %s:%d", host, port)
        # Patch settings before run — host/port are baked into the FastMCP instance
        mcp.settings.host = host
        mcp.settings.port = port
        mcp.settings.transport_security = None  # disable localhost-only rebinding guard
        mcp.run(transport="sse")
    else:
        logger.info("Starting MCP server with stdio transport")
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
