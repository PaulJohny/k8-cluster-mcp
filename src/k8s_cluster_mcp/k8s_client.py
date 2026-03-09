"""Lazy Kubernetes multi-client initialization."""

from kubernetes import client, config
from kubernetes.client.rest import ApiException  # re-exported for tool modules

__all__ = ["ensure_k8s", "clients", "ApiException"]

clients: dict = {}


def ensure_k8s() -> None:
    """Initialize all API clients on first call; no-op afterwards."""
    if clients:
        return

    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()

    clients["core_v1"] = client.CoreV1Api()
    clients["apps_v1"] = client.AppsV1Api()
    clients["batch_v1"] = client.BatchV1Api()
    clients["networking_v1"] = client.NetworkingV1Api()
    clients["autoscaling_v2"] = client.AutoscalingV2Api()
    clients["rbac_v1"] = client.RbacAuthorizationV1Api()
    clients["apiext_v1"] = client.ApiextensionsV1Api()
    clients["custom_obj"] = client.CustomObjectsApi()
    clients["version"] = client.VersionApi()
