"""Autoscaling tools: HorizontalPodAutoscalers."""

from k8s_cluster_mcp.server import mcp
from k8s_cluster_mcp.k8s_client import ensure_k8s, clients, ApiException
from k8s_cluster_mcp.helpers import _age


@mcp.tool()
def get_horizontal_pod_autoscalers(namespace: str = "default") -> list[dict]:
    """List HorizontalPodAutoscalers in a namespace with replica counts and metrics."""
    ensure_k8s()
    try:
        hpas = clients["autoscaling_v2"].list_namespaced_horizontal_pod_autoscaler(namespace)
        result = []
        for hpa in hpas.items:
            metrics = []
            for m in hpa.spec.metrics or []:
                if m.type == "Resource" and m.resource:
                    target = m.resource.target
                    metrics.append(
                        {
                            "type": "Resource",
                            "resource": m.resource.name,
                            "target_type": target.type if target else None,
                            "target_value": (
                                str(target.average_utilization) + "%"
                                if target and target.average_utilization
                                else str(target.average_value) if target and target.average_value else None
                            ),
                        }
                    )
                else:
                    metrics.append({"type": m.type})

            result.append(
                {
                    "name": hpa.metadata.name,
                    "namespace": hpa.metadata.namespace,
                    "reference": f"{hpa.spec.scale_target_ref.kind}/{hpa.spec.scale_target_ref.name}",
                    "min_replicas": hpa.spec.min_replicas,
                    "max_replicas": hpa.spec.max_replicas,
                    "current_replicas": hpa.status.current_replicas,
                    "desired_replicas": hpa.status.desired_replicas,
                    "metrics": metrics,
                    "age": _age(hpa.metadata.creation_timestamp),
                }
            )
        return result
    except ApiException as e:
        return [{"error": str(e)}]
