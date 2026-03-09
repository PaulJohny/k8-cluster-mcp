"""Metrics tools: node and pod metrics via metrics-server."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException


_METRICS_NOT_AVAILABLE = (
    "metrics-server is not installed or not reachable. "
    "Deploy it with: kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml"
)


@mcp.tool()
def get_node_metrics() -> list[dict] | dict:
    """Return CPU and memory usage for all nodes (requires metrics-server)."""
    ensure_k8s()
    try:
        resp = clients["custom_obj"].list_cluster_custom_object(
            "metrics.k8s.io", "v1beta1", "nodes"
        )
        result = []
        for item in resp.get("items", []):
            usage = item.get("usage", {})
            result.append(
                {
                    "node": item.get("metadata", {}).get("name"),
                    "cpu": usage.get("cpu"),
                    "memory": usage.get("memory"),
                    "timestamp": item.get("timestamp"),
                    "window": item.get("window"),
                }
            )
        return result
    except ApiException as e:
        if e.status == 404:
            return {"error": _METRICS_NOT_AVAILABLE}
        return {"error": str(e)}


@mcp.tool()
def get_pod_metrics(namespace: str = "default") -> list[dict] | dict:
    """Return CPU and memory usage for pods in a namespace (requires metrics-server)."""
    ensure_k8s()
    try:
        resp = clients["custom_obj"].list_namespaced_custom_object(
            "metrics.k8s.io", "v1beta1", namespace, "pods"
        )
        result = []
        for item in resp.get("items", []):
            meta = item.get("metadata", {})
            containers = [
                {
                    "name": c.get("name"),
                    "cpu": c.get("usage", {}).get("cpu"),
                    "memory": c.get("usage", {}).get("memory"),
                }
                for c in item.get("containers", [])
            ]
            result.append(
                {
                    "pod": meta.get("name"),
                    "namespace": meta.get("namespace"),
                    "containers": containers,
                    "timestamp": item.get("timestamp"),
                    "window": item.get("window"),
                }
            )
        return result
    except ApiException as e:
        if e.status == 404:
            return {"error": _METRICS_NOT_AVAILABLE}
        return {"error": str(e)}
