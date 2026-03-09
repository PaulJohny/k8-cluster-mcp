"""Networking tools: services, ingresses, network policies, endpoints."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age, _labels


@mcp.tool()
def get_services(namespace: str = "default") -> list[dict]:
    """List services in a namespace with type, cluster IP, and ports."""
    ensure_k8s()
    try:
        svcs = clients["core_v1"].list_namespaced_service(namespace)
        result = []
        for s in svcs.items:
            ports = [
                {
                    "port": p.port,
                    "protocol": p.protocol,
                    "target_port": str(p.target_port) if p.target_port else None,
                    "node_port": p.node_port,
                }
                for p in (s.spec.ports or [])
            ]
            result.append(
                {
                    "name": s.metadata.name,
                    "namespace": s.metadata.namespace,
                    "type": s.spec.type,
                    "cluster_ip": s.spec.cluster_ip,
                    "external_ip": (s.status.load_balancer.ingress[0].ip if s.status.load_balancer and s.status.load_balancer.ingress else None),
                    "ports": ports,
                    "selector": s.spec.selector or {},
                    "age": _age(s.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_ingresses(namespace: str = "default") -> list[dict]:
    """List Ingress resources in a namespace with rules and TLS info."""
    ensure_k8s()
    try:
        ings = clients["networking_v1"].list_namespaced_ingress(namespace)
        result = []
        for i in ings.items:
            rules = []
            for r in i.spec.rules or []:
                paths = []
                if r.http:
                    for p in r.http.paths or []:
                        paths.append(
                            {
                                "path": p.path,
                                "path_type": p.path_type,
                                "backend": f"{p.backend.service.name}:{p.backend.service.port.number}" if p.backend and p.backend.service else None,
                            }
                        )
                rules.append({"host": r.host, "paths": paths})
            result.append(
                {
                    "name": i.metadata.name,
                    "namespace": i.metadata.namespace,
                    "class": i.spec.ingress_class_name,
                    "rules": rules,
                    "tls": [{"hosts": t.hosts, "secret": t.secret_name} for t in (i.spec.tls or [])],
                    "age": _age(i.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_network_policies(namespace: str = "default") -> list[dict]:
    """List NetworkPolicies in a namespace."""
    ensure_k8s()
    try:
        nps = clients["networking_v1"].list_namespaced_network_policy(namespace)
        result = []
        for np in nps.items:
            result.append(
                {
                    "name": np.metadata.name,
                    "namespace": np.metadata.namespace,
                    "pod_selector": np.spec.pod_selector.match_labels if np.spec.pod_selector else {},
                    "policy_types": np.spec.policy_types or [],
                    "ingress_rules": len(np.spec.ingress or []),
                    "egress_rules": len(np.spec.egress or []),
                    "age": _age(np.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]


@mcp.tool()
def get_endpoints(namespace: str = "default") -> list[dict]:
    """List Endpoints in a namespace showing addresses and ports."""
    ensure_k8s()
    try:
        eps = clients["core_v1"].list_namespaced_endpoints(namespace)
        result = []
        for ep in eps.items:
            subsets = []
            for sub in ep.subsets or []:
                addresses = [a.ip for a in (sub.addresses or [])]
                ports = [{"name": p.name, "port": p.port, "protocol": p.protocol} for p in (sub.ports or [])]
                subsets.append({"addresses": addresses, "ports": ports})
            result.append(
                {
                    "name": ep.metadata.name,
                    "namespace": ep.metadata.namespace,
                    "subsets": subsets,
                    "age": _age(ep.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]
