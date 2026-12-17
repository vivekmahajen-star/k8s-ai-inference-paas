# Self-Hosted Kubernetes AI PaaS & Circuit-Breaker Inference Gateway

A resilient, self-hosted LLM inference platform migrated from Docker Compose to Kubernetes. Designed to demonstrate Data Center & Kubernetes Platform Engineering patterns—including Linux cgroup memory guardrails, CoreDNS service discovery, automated circuit-breaker failover, Prometheus telemetry, and Python SRE automation.

## Architecture Overview

- **API Gateway & Circuit Breaker (`litellm-service :4000`):** Exposes a unified OpenAI-compatible endpoint (`enterprise-llm`) backed by automated failover, cooldown isolation (`15s`), context-window overflow routing, and Prometheus metrics (`/metrics/`).
- **Primary Inference Engine (`vllm-service :8000`):** Runs `Qwen/Qwen2.5-0.5B-Instruct` on CPU tuned for constrained node footprints (`bfloat16`, `400 MiB` KV cache, `8192` token window, and native `hermes` tool-call parsing).
- **Fallback Inference Engine (`ollama-service :11434`):** Runs `qwen2.5:0.5b` (`OLLAMA_CONTEXT_LENGTH=4096`) to absorb traffic automatically during `vLLM` pod outages, timeouts, or context-length spikes.
- **Developer Self-Service Portal (`open-webui-service :3000 / :31973`):** Internal chat UI routed exclusively through the LiteLLM gateway (`ENABLE_OLLAMA_API=False`).
- **SRE Operations CLI (`platform_ops.py`):** Standard-library Python tool automating pod/cgroup audits, Prometheus scraping, chaos failover testing, and YAML + Docker image digest backups.

## Quick Start

1. **Create the Gateway Master Key Secret:**
   ```bash
   kubectl create secret generic litellm-secret --from-literal=master-key=<YOUR_MASTER_KEY>
   ```

2. **Deploy the Consolidated Kubernetes PaaS Stack:**
   ```bash
   kubectl apply -f k8s-ai-platform.yaml
   kubectl get pods -w
   ```

3. **Access Endpoints:**
   - **Open WebUI:** `http://localhost:31973` (or `kubectl port-forward svc/open-webui-service 3000:3000`)
   - **LiteLLM API Gateway:** `kubectl port-forward svc/litellm-service 4000:4000`

## SRE Operations & Chaos Testing (`platform_ops.py`)

```bash
# Audit pod health, cgroup limits, and live gateway latency
python platform_ops.py status

# Scrape Prometheus request and deployment state metrics
python platform_ops.py metrics

# Run automated chaos test (scales vLLM 1 -> 0 -> 1 and verifies Ollama failover)
python platform_ops.py chaos-failover

# Export timestamped Kubernetes manifests and Docker image inventory
python platform_ops.py backup
```

## Key Engineering & Root-Cause Solutions

- **Control-Plane & WSL2 Memory Isolation:** Eliminated `kube-apiserver` TLS handshake timeouts and worker OOM kills on a `7.59 GiB` node by switching `vLLM` from `float32` to `bfloat16`, bounding KV cache allocation via `--kv-cache-memory-bytes 419430400`, capping `/dev/shm` `emptyDir` to `1Gi`, and enforcing namespace `ResourceQuota` limits.
- **Zero-Downtime Failover & Failback:** Configured LiteLLM `fallbacks` and `context_window_fallbacks` paired with `BadRequestErrorAllowedFails: 100` so client `400` errors never trip the circuit breaker while true pod outages fail over seamlessly to Ollama.
