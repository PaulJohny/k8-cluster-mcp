# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## Commands

```bash
# Install for development
pip install -e .

# Run locally (stdio transport)
k8s-cluster-mcp

# Run with SSE transport
MCP_TRANSPORT=sse MCP_HOST=0.0.0.0 MCP_PORT=8080 k8s-cluster-mcp

# Build Docker image
docker build -t k8s-cluster-mcp:latest .

# Deploy to Kubernetes
kubectl apply -k k8s/

# Test tool list (requires valid kubeconfig)
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | k8s-cluster-mcp
```

No test suite or linting configuration exists in this project.

## Architecture

35 read-only Kubernetes inspection tools split into domain modules under `src/k8s_cluster_mcp/tools/`.

### Module layout
- `server.py` — FastMCP instance + `main()` entry point
- `k8s_client.py` — lazy multi-client initialization (`ensure_k8s()` + `clients` dict)
- `helpers.py` — shared utilities: `_age()`, `_conditions()`, `_labels()`
- `tools/` — one file per domain, all decorated with `@mcp.tool()`

### Transport modes
- **stdio** (default): for CLI/local MCP clients
- **SSE** (default in Docker): HTTP Server-Sent Events on port 8080 via `MCP_TRANSPORT=sse`

### Tool domains
| Module | Tools |
|--------|-------|
| cluster.py | get_cluster_info, get_cluster_health, get_nodes, describe_node, get_namespaces, get_events |
| workloads.py | get_pods, describe_pod, get_pod_logs, get_deployments, describe_deployment, get_daemonsets, get_statefulsets, get_replicasets, get_jobs, get_cronjobs |
| networking.py | get_services, get_ingresses, get_network_policies, get_endpoints |
| storage.py | get_persistent_volumes, get_persistent_volume_claims, get_storage_classes, get_resource_quotas |
| config.py | get_configmaps, get_secrets |
| autoscaling.py | get_horizontal_pod_autoscalers |
| rbac.py | get_service_accounts, get_roles, get_cluster_roles, get_role_bindings, get_cluster_role_bindings |
| custom.py | list_crds, get_custom_resources |
| metrics.py | get_node_metrics, get_pod_metrics |

### Kubernetes deployment
RBAC grants read-only cluster-wide access. Deployment runs as non-root UID 1000 in namespace `k8s-cluster-mcp`.
