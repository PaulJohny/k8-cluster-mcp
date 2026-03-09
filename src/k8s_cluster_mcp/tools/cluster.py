"""Cluster-level tools: info, health, nodes, namespaces, events."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age, _conditions, _labels


@mcp.tool()
def get_cluster_info() -> dict:
    """Return Kubernetes server version and API endpoint information."""
    ensure_k8s()
    try:
        ver = clients["version"].get_code()
        return {
            "git_version": ver.git_version,
            "major": ver.major,
            "minor": ver.minor,
            "platform": ver.platform,
            "go_version": ver.go_version,
        }
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_cluster_health() -> dict:
    """Return summary of node readiness and pod phase counts across all namespaces."""
    ensure_k8s()
    try:
        nodes = clients["core_v1"].list_node()
        node_ready = sum(
            1
            for n in nodes.items
            for c in (n.status.conditions or [])
            if c.type == "Ready" and c.status == "True"
        )
        node_total = len(nodes.items)

        pods = clients["core_v1"].list_pod_for_all_namespaces()
        phase_counts: dict[str, int] = {}
        for p in pods.items:
            phase = p.status.phase or "Unknown"
            phase_counts[phase] = phase_counts.get(phase, 0) + 1

        return {
            "nodes": {"ready": node_ready, "total": node_total},
            "pods": phase_counts,
        }
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_nodes() -> list[dict]:
    """List all nodes with status, roles, capacity, and age."""
    ensure_k8s()
    try:
        nodes = clients["core_v1"].list_node()
        result = []
        for n in nodes.items:
            roles = [
                k.replace("node-role.kubernetes.io/", "")
                for k in (n.metadata.labels or {})
                if k.startswith("node-role.kubernetes.io/")
            ]
            ready = next(
                (c.status for c in (n.status.conditions or []) if c.type == "Ready"),
                "Unknown",
            )
            result.append(
                {
                    "name": n.metadata.name,
                    "roles": roles or ["worker"],
                    "ready": ready,
                    "age": _age(n.metadata.creation_timestamp),
                    "kubelet_version": n.status.node_info.kubelet_version if n.status.node_info else None,
                    "os": n.status.node_info.os_image if n.status.node_info else None,
                    "cpu": n.status.capacity.get("cpu") if n.status.capacity else None,
                    "memory": n.status.capacity.get("memory") if n.status.capacity else None,
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def describe_node(name: str) -> dict:
    """Describe a specific node: conditions, addresses, allocatable resources, taints."""
    ensure_k8s()
    try:
        n = clients["core_v1"].read_node(name)
        return {
            "name": n.metadata.name,
            "labels": _labels(n.metadata.labels),
            "age": _age(n.metadata.creation_timestamp),
            "conditions": _conditions(n.status.conditions),
            "addresses": [
                {"type": a.type, "address": a.address}
                for a in (n.status.addresses or [])
            ],
            "capacity": n.status.capacity or {},
            "allocatable": n.status.allocatable or {},
            "taints": [
                {"key": t.key, "effect": t.effect, "value": t.value}
                for t in (n.spec.taints or [])
            ],
            "node_info": {
                "kubelet_version": n.status.node_info.kubelet_version,
                "container_runtime": n.status.node_info.container_runtime_version,
                "os": n.status.node_info.os_image,
                "kernel": n.status.node_info.kernel_version,
            } if n.status.node_info else {},
        }
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_namespaces() -> list[dict]:
    """List all namespaces with phase and age."""
    ensure_k8s()
    try:
        nss = clients["core_v1"].list_namespace()
        return [
            {
                "name": ns.metadata.name,
                "phase": ns.status.phase,
                "age": _age(ns.metadata.creation_timestamp),
                "labels": _labels(ns.metadata.labels),
            }
            for ns in nss.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_events(namespace: str = "default", field_selector: str = "") -> list[dict]:
    """List events in a namespace. Pass field_selector to filter (e.g. 'type=Warning')."""
    ensure_k8s()
    try:
        kwargs: dict = {}
        if field_selector:
            kwargs["field_selector"] = field_selector
        events = clients["core_v1"].list_namespaced_event(namespace, **kwargs)
        result = []
        for e in sorted(
            events.items,
            key=lambda x: x.last_timestamp or x.event_time or x.metadata.creation_timestamp,
            reverse=True,
        )[:50]:
            result.append(
                {
                    "type": e.type,
                    "reason": e.reason,
                    "message": e.message,
                    "object": f"{e.involved_object.kind}/{e.involved_object.name}",
                    "count": e.count,
                    "age": _age(e.last_timestamp or e.event_time or e.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]
