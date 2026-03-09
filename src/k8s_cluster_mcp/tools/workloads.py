"""Workload tools: pods, deployments, daemonsets, statefulsets, replicasets, jobs, cronjobs."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age, _conditions, _labels


@mcp.tool()
def get_pods(namespace: str = "default") -> list[dict]:
    """List pods in a namespace with phase, ready containers, restarts, and age."""
    ensure_k8s()
    try:
        pods = clients["core_v1"].list_namespaced_pod(namespace)
        result = []
        for p in pods.items:
            containers = p.spec.containers or []
            statuses = p.status.container_statuses or []
            ready = sum(1 for s in statuses if s.ready)
            restarts = sum(s.restart_count for s in statuses)
            result.append(
                {
                    "name": p.metadata.name,
                    "namespace": p.metadata.namespace,
                    "phase": p.status.phase,
                    "ready": f"{ready}/{len(containers)}",
                    "restarts": restarts,
                    "node": p.spec.node_name,
                    "age": _age(p.metadata.creation_timestamp),
                    "labels": _labels(p.metadata.labels),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def describe_pod(name: str, namespace: str = "default") -> dict:
    """Describe a pod: containers, resource requests/limits, conditions, volumes."""
    ensure_k8s()
    try:
        p = clients["core_v1"].read_namespaced_pod(name, namespace)
        containers = []
        for c in p.spec.containers or []:
            status = next(
                (s for s in (p.status.container_statuses or []) if s.name == c.name),
                None,
            )
            entry: dict = {
                "name": c.name,
                "image": c.image,
                "ports": [{"containerPort": port.container_port, "protocol": port.protocol} for port in (c.ports or [])],
                "resources": {
                    "requests": c.resources.requests if c.resources and c.resources.requests else {},
                    "limits": c.resources.limits if c.resources and c.resources.limits else {},
                },
            }
            if status:
                entry["ready"] = status.ready
                entry["restarts"] = status.restart_count
                if status.state:
                    if status.state.running:
                        entry["state"] = "running"
                    elif status.state.waiting:
                        entry["state"] = f"waiting:{status.state.waiting.reason}"
                    elif status.state.terminated:
                        entry["state"] = f"terminated:{status.state.terminated.reason}"
            containers.append(entry)

        return {
            "name": p.metadata.name,
            "namespace": p.metadata.namespace,
            "node": p.spec.node_name,
            "phase": p.status.phase,
            "age": _age(p.metadata.creation_timestamp),
            "labels": _labels(p.metadata.labels),
            "conditions": _conditions(p.status.conditions),
            "containers": containers,
            "volumes": [v.name for v in (p.spec.volumes or [])],
            "service_account": p.spec.service_account_name,
        }
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_pod_logs(
    name: str,
    namespace: str = "default",
    container: str = "",
    tail_lines: int = 100,
) -> dict:
    """Fetch recent logs from a pod container."""
    ensure_k8s()
    try:
        kwargs: dict = {"tail_lines": tail_lines}
        if container:
            kwargs["container"] = container
        logs = clients["core_v1"].read_namespaced_pod_log(name, namespace, **kwargs)
        return {"pod": name, "namespace": namespace, "logs": logs}
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_deployments(namespace: str = "default") -> list[dict]:
    """List deployments in a namespace with replica counts and age."""
    ensure_k8s()
    try:
        deploys = clients["apps_v1"].list_namespaced_deployment(namespace)
        result = []
        for d in deploys.items:
            spec_replicas = d.spec.replicas or 0
            ready = d.status.ready_replicas or 0
            result.append(
                {
                    "name": d.metadata.name,
                    "namespace": d.metadata.namespace,
                    "ready": f"{ready}/{spec_replicas}",
                    "up_to_date": d.status.updated_replicas or 0,
                    "available": d.status.available_replicas or 0,
                    "age": _age(d.metadata.creation_timestamp),
                    "labels": _labels(d.metadata.labels),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def describe_deployment(name: str, namespace: str = "default") -> dict:
    """Describe a deployment: strategy, replicas, selector, container images."""
    ensure_k8s()
    try:
        d = clients["apps_v1"].read_namespaced_deployment(name, namespace)
        containers = [
            {
                "name": c.name,
                "image": c.image,
                "resources": {
                    "requests": c.resources.requests if c.resources and c.resources.requests else {},
                    "limits": c.resources.limits if c.resources and c.resources.limits else {},
                },
            }
            for c in (d.spec.template.spec.containers or [])
        ]
        return {
            "name": d.metadata.name,
            "namespace": d.metadata.namespace,
            "age": _age(d.metadata.creation_timestamp),
            "labels": _labels(d.metadata.labels),
            "replicas": {
                "desired": d.spec.replicas,
                "ready": d.status.ready_replicas,
                "available": d.status.available_replicas,
                "updated": d.status.updated_replicas,
            },
            "strategy": d.spec.strategy.type if d.spec.strategy else None,
            "selector": d.spec.selector.match_labels if d.spec.selector else {},
            "containers": containers,
            "conditions": _conditions(d.status.conditions),
        }
    except ApiException as e:
        return {"error": str(e)}


@mcp.tool()
def get_daemonsets(namespace: str = "default") -> list[dict]:
    """List DaemonSets in a namespace."""
    ensure_k8s()
    try:
        dss = clients["apps_v1"].list_namespaced_daemon_set(namespace)
        return [
            {
                "name": ds.metadata.name,
                "namespace": ds.metadata.namespace,
                "desired": ds.status.desired_number_scheduled,
                "ready": ds.status.number_ready,
                "up_to_date": ds.status.updated_number_scheduled,
                "age": _age(ds.metadata.creation_timestamp),
            }
            for ds in dss.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_statefulsets(namespace: str = "default") -> list[dict]:
    """List StatefulSets in a namespace."""
    ensure_k8s()
    try:
        stss = clients["apps_v1"].list_namespaced_stateful_set(namespace)
        return [
            {
                "name": sts.metadata.name,
                "namespace": sts.metadata.namespace,
                "ready": f"{sts.status.ready_replicas or 0}/{sts.spec.replicas or 0}",
                "service_name": sts.spec.service_name,
                "age": _age(sts.metadata.creation_timestamp),
            }
            for sts in stss.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_replicasets(namespace: str = "default") -> list[dict]:
    """List ReplicaSets in a namespace."""
    ensure_k8s()
    try:
        rss = clients["apps_v1"].list_namespaced_replica_set(namespace)
        return [
            {
                "name": rs.metadata.name,
                "namespace": rs.metadata.namespace,
                "desired": rs.spec.replicas or 0,
                "ready": rs.status.ready_replicas or 0,
                "owner": (rs.metadata.owner_references[0].name if rs.metadata.owner_references else None),
                "age": _age(rs.metadata.creation_timestamp),
            }
            for rs in rss.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_jobs(namespace: str = "default") -> list[dict]:
    """List Jobs in a namespace with completion status."""
    ensure_k8s()
    try:
        jobs = clients["batch_v1"].list_namespaced_job(namespace)
        return [
            {
                "name": j.metadata.name,
                "namespace": j.metadata.namespace,
                "completions": f"{j.status.succeeded or 0}/{j.spec.completions or 1}",
                "active": j.status.active or 0,
                "failed": j.status.failed or 0,
                "age": _age(j.metadata.creation_timestamp),
            }
            for j in jobs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_cronjobs(namespace: str = "default") -> list[dict]:
    """List CronJobs in a namespace."""
    ensure_k8s()
    try:
        cjs = clients["batch_v1"].list_namespaced_cron_job(namespace)
        return [
            {
                "name": cj.metadata.name,
                "namespace": cj.metadata.namespace,
                "schedule": cj.spec.schedule,
                "suspend": cj.spec.suspend,
                "active": len(cj.status.active or []),
                "last_schedule": _age(cj.status.last_schedule_time),
                "age": _age(cj.metadata.creation_timestamp),
            }
            for cj in cjs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]
