FROM python:3.12-slim

WORKDIR /app

# Install dependencies first for layer caching
COPY pyproject.toml .
RUN pip install --no-cache-dir mcp[cli]>=1.3.0 kubernetes>=29.0.0

COPY src/ src/
RUN pip install --no-cache-dir -e .

# Run as non-root
RUN useradd -u 1000 -m appuser
USER appuser

ENV MCP_TRANSPORT=streamable-http
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=8080

EXPOSE 8080

CMD ["k8s-cluster-mcp"]
