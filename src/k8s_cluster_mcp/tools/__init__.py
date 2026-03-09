"""Register all tool modules with the MCP server."""

from . import (  # noqa: F401
    cluster,
    workloads,
    networking,
    storage,
    config,
    autoscaling,
    rbac,
    custom,
    metrics,
)
