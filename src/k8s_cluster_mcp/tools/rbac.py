"""RBAC tools: ServiceAccounts, Roles, ClusterRoles, RoleBindings, ClusterRoleBindings."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age


def _rules_summary(rules) -> list[dict]:
    if not rules:
        return []
    return [
        {
            "api_groups": r.api_groups or [""],
            "resources": r.resources or [],
            "verbs": r.verbs or [],
        }
        for r in rules
    ]


@mcp.tool()
def get_service_accounts(namespace: str = "default") -> list[dict]:
    """List ServiceAccounts in a namespace."""
    ensure_k8s()
    try:
        sas = clients["core_v1"].list_namespaced_service_account(namespace)
        return [
            {
                "name": sa.metadata.name,
                "namespace": sa.metadata.namespace,
                "secrets": len(sa.secrets or []),
                "age": _age(sa.metadata.creation_timestamp),
            }
            for sa in sas.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_roles(namespace: str = "default") -> list[dict]:
    """List Roles in a namespace with rule summaries."""
    ensure_k8s()
    try:
        roles = clients["rbac_v1"].list_namespaced_role(namespace)
        return [
            {
                "name": r.metadata.name,
                "namespace": r.metadata.namespace,
                "rules": _rules_summary(r.rules),
                "age": _age(r.metadata.creation_timestamp),
            }
            for r in roles.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_cluster_roles() -> list[dict]:
    """List ClusterRoles with rule summaries."""
    ensure_k8s()
    try:
        crs = clients["rbac_v1"].list_cluster_role()
        return [
            {
                "name": cr.metadata.name,
                "rules": _rules_summary(cr.rules),
                "age": _age(cr.metadata.creation_timestamp),
            }
            for cr in crs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_role_bindings(namespace: str = "default") -> list[dict]:
    """List RoleBindings in a namespace."""
    ensure_k8s()
    try:
        rbs = clients["rbac_v1"].list_namespaced_role_binding(namespace)
        return [
            {
                "name": rb.metadata.name,
                "namespace": rb.metadata.namespace,
                "role_ref": f"{rb.role_ref.kind}/{rb.role_ref.name}",
                "subjects": [
                    {"kind": s.kind, "name": s.name, "namespace": s.namespace}
                    for s in (rb.subjects or [])
                ],
                "age": _age(rb.metadata.creation_timestamp),
            }
            for rb in rbs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_cluster_role_bindings() -> list[dict]:
    """List ClusterRoleBindings."""
    ensure_k8s()
    try:
        crbs = clients["rbac_v1"].list_cluster_role_binding()
        return [
            {
                "name": crb.metadata.name,
                "role_ref": f"{crb.role_ref.kind}/{crb.role_ref.name}",
                "subjects": [
                    {"kind": s.kind, "name": s.name, "namespace": s.namespace}
                    for s in (crb.subjects or [])
                ],
                "age": _age(crb.metadata.creation_timestamp),
            }
            for crb in crbs.items
        ]
    except ApiException as e:
        return [{"error": str(e)}]
