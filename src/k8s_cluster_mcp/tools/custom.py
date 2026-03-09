"""Custom resource tools: CRD listing and instance querying."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age


@mcp.tool()
def list_crds() -> list[dict]:
    """List all CustomResourceDefinitions in the cluster."""
    ensure_k8s()
    try:
        crds = clients["apiext_v1"].list_custom_resource_definition()
        result = []
        for crd in crds.items:
            versions = [v.name for v in (crd.spec.versions or [])]
            served = [v.name for v in (crd.spec.versions or []) if v.served]
            result.append(
                {
                    "name": crd.metadata.name,
                    "group": crd.spec.group,
                    "scope": crd.spec.scope,
                    "kind": crd.spec.names.kind,
                    "plural": crd.spec.names.plural,
                    "versions": versions,
                    "served_versions": served,
                    "established": next(
                        (c.status for c in (crd.status.conditions or []) if c.type == "Established"),
                        "Unknown",
                    ),
                    "age": _age(crd.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_custom_resources(
    group: str,
    version: str,
    plural: str,
    namespace: str = "",
) -> list[dict]:
    """List instances of a custom resource. Pass namespace='' for cluster-scoped CRDs."""
    ensure_k8s()
    try:
        if namespace:
            resp = clients["custom_obj"].list_namespaced_custom_object(
                group, version, namespace, plural
            )
        else:
            resp = clients["custom_obj"].list_cluster_custom_object(
                group, version, plural
            )
        items = resp.get("items", [])
        result = []
        for item in items:
            meta = item.get("metadata", {})
            result.append(
                {
                    "name": meta.get("name"),
                    "namespace": meta.get("namespace"),
                    "age": _age(meta.get("creationTimestamp")),
                    "status": item.get("status", {}),
                    "spec_keys": list(item.get("spec", {}).keys()),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]
