"""Storage tools: PVs, PVCs, StorageClasses, ResourceQuotas."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age


@mcp.tool()
def get_persistent_volumes() -> list[dict]:
    """List all PersistentVolumes in the cluster."""
    ensure_k8s()
    try:
        pvs = clients["core_v1"].list_persistent_volume()
        return [
            {
                "name": pv.metadata.name,
                "capacity": pv.spec.capacity or {},
                "access_modes": pv.spec.access_modes or [],
                "reclaim_policy": pv.spec.persistent_volume_reclaim_policy,
                "status": pv.status.phase,
                "claim": (
                    f"{pv.spec.claim_ref.namespace}/{pv.spec.claim_ref.name}"
                    if pv.spec.claim_ref
                    else None
                ),
                "storage_class": pv.spec.storage_class_name,
                "age": _age(pv.metadata.creation_timestamp),
            }
            for pv in pvs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_persistent_volume_claims(namespace: str = "default") -> list[dict]:
    """List PersistentVolumeClaims in a namespace."""
    ensure_k8s()
    try:
        pvcs = clients["core_v1"].list_namespaced_persistent_volume_claim(namespace)
        return [
            {
                "name": pvc.metadata.name,
                "namespace": pvc.metadata.namespace,
                "status": pvc.status.phase,
                "volume": pvc.spec.volume_name,
                "capacity": pvc.status.capacity or {},
                "access_modes": pvc.spec.access_modes or [],
                "storage_class": pvc.spec.storage_class_name,
                "age": _age(pvc.metadata.creation_timestamp),
            }
            for pvc in pvcs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_storage_classes() -> list[dict]:
    """List StorageClasses in the cluster."""
    ensure_k8s()
    try:
        from kubernetes import client as k8s_client
        sc_api = k8s_client.StorageV1Api(clients["core_v1"].api_client)
        scs = sc_api.list_storage_class()
        return [
            {
                "name": sc.metadata.name,
                "provisioner": sc.provisioner,
                "reclaim_policy": sc.reclaim_policy,
                "volume_binding_mode": sc.volume_binding_mode,
                "allow_volume_expansion": sc.allow_volume_expansion,
                "is_default": (sc.metadata.annotations or {}).get(
                    "storageclass.kubernetes.io/is-default-class"
                ) == "true",
                "age": _age(sc.metadata.creation_timestamp),
            }
            for sc in scs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_resource_quotas(namespace: str = "default") -> list[dict]:
    """List ResourceQuotas in a namespace showing hard limits and current usage."""
    ensure_k8s()
    try:
        rqs = clients["core_v1"].list_namespaced_resource_quota(namespace)
        result = []
        for rq in rqs.items:
            items = []
            hard = rq.status.hard or {}
            used = rq.status.used or {}
            for k in sorted(hard):
                items.append({"resource": k, "hard": hard[k], "used": used.get(k, "0")})
            result.append(
                {
                    "name": rq.metadata.name,
                    "namespace": rq.metadata.namespace,
                    "scope": rq.spec.scope_selector,
                    "items": items,
                    "age": _age(rq.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]
