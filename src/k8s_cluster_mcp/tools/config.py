"""Config tools: ConfigMaps (keys only) and Secrets (redacted values)."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age


@mcp.tool()
def get_configmaps(namespace: str = "default") -> list[dict]:
    """List ConfigMaps in a namespace. Returns key names only, not values."""
    ensure_k8s()
    try:
        cms = clients["core_v1"].list_namespaced_config_map(namespace)
        return [
            {
                "name": cm.metadata.name,
                "namespace": cm.metadata.namespace,
                "keys": list((cm.data or {}).keys()) + list((cm.binary_data or {}).keys()),
                "age": _age(cm.metadata.creation_timestamp),
            }
            for cm in cms.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_secrets(namespace: str = "default") -> list[dict]:
    """List Secrets in a namespace. Returns key names only — values are always redacted."""
    ensure_k8s()
    try:
        secrets = clients["core_v1"].list_namespaced_secret(namespace)
        return [
            {
                "name": s.metadata.name,
                "namespace": s.metadata.namespace,
                "type": s.type,
                "keys": list((s.data or {}).keys()),
                "age": _age(s.metadata.creation_timestamp),
            }
            for s in secrets.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]
