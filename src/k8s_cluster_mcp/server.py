"""FastMCP server entry point for k8s-cluster-mcp."""

import os
from mcp.server.fastmcp import FastMCP

_transport = os.environ.get("MCP_TRANSPORT", "streamable-http")
_host = os.environ.get("MCP_HOST", "0.0.0.0")
_port = int(os.environ.get("MCP_PORT", "8080"))

mcp = FastMCP(
    "k8s-cluster-mcp",
    instructions=(
        "Read-only Kubernetes inspection server. "
        "Use these tools to inspect cluster state: workloads, networking, "
        "storage, RBAC, custom resources, and live metrics."
    ),
    host=_host,
    port=_port,
)

# Import tools package — all @mcp.tool() decorators execute here
from k8s_cluster_mcp import tools  # noqa: F401, E402


def main() -> None:
    mcp.run(transport=_transport)


if __name__ == "__main__":
    main()
