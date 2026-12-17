# System Architecture & Resource Isolation

## 1. Platform Topology
The platform migrates a standalone Docker Compose LLM setup into a multi-tier Kubernetes PaaS architecture designed for high availability and strict resource isolation within a constrained `7.59 GiB` WSL2/Linux node footprint.

```mermaid
flowchart TD
    Client["Browser / API Client (:31973 | :4000)"] --> WebUI["Open WebUI (:8080)"]
    Client -.->|"Bearer Auth"| GatewaySvc["litellm-service (:4000)"]
    WebUI -->|"OPENAI_API_BASE_URL"| GatewaySvc
    GatewaySvc --> Gateway["LiteLLM AI Gateway (Circuit Breaker + Prometheus)"]
    Gateway ==>|"1. Primary Route (enterprise-llm)"| vLLMSvc["vllm-service (:8000)"]
    Gateway -.->|"2. Failover (Timeout / Outage / Context Overflow)"| OllamaSvc["ollama-service (:11434)"]
    vLLMSvc --> vLLM["vLLM Engine (Qwen2.5-0.5B-Instruct | bfloat16 | 8192 ctx)"]
    vLLM <--> PVC[("hf-cache-pvc (5Gi)")]
    OllamaSvc --> Ollama["Ollama Engine (qwen2.5:0.5b | 4096 ctx)"]
```

## 2. Linux Cgroups & Memory Tuning
Running multiple inference engines on a single host can trigger control-plane starvation (`kube-apiserver` TLS handshake timeouts) or Linux OOM kills. The platform enforces multi-layer resource guardrails:

| Component | CPU Req / Limit | Memory Req / Limit | Kernel / Engine Optimization |
| :--- | :--- | :--- | :--- |
| **`vllm-deployment`** | `1` / `2` | `2Gi` / `3Gi` | `--dtype bfloat16` (halves model RAM vs `float32`), `--kv-cache-memory-bytes 419430400` (`400 MiB`), `OMP_NUM_THREADS=2`, `/dev/shm` `sizeLimit: 1Gi`. |
| **`ollama-deployment`** | `500m` / `1` | `1Gi` / `3Gi` | `OLLAMA_HOST=0.0.0.0` for CoreDNS pod routing, `OLLAMA_CONTEXT_LENGTH=4096` to bound KV buffer spikes. |
| **`litellm-deployment`** | `250m` / `500m` | `256Mi` / `512Mi` | `PodDisruptionBudget` (`minAvailable: 1`) + stateless proxy workers. |
| **`open-webui-deployment`** | `250m` / `1` | `512Mi` / `1500Mi` | `ENABLE_OLLAMA_API=False` to enforce gateway routing policies. |
| **Namespace Quota** | `4` / `6` | `6Gi` / `8Gi` | Enforced via `ResourceQuota` (`ai-platform-quota`). |

## 3. Circuit-Breaker & Failover Policies
Configured in `litellm-config` (`ConfigMap`):
- **Primary Model (`enterprise-llm`):** Routes to `http://vllm-service:8000/v1` with `--enable-auto-tool-choice` and `--tool-call-parser hermes` to support OpenAI function-calling schemas.
- **Bidirectional Failover:** Links `enterprise-llm` ↔ `ollama-fallback` (`http://ollama-service:11434`) across both standard `fallbacks` and `context_window_fallbacks`.
- **Failure Isolation:** `allowed_fails: 2` and `cooldown_time: 15` short-circuit traffic during outages, while `BadRequestErrorAllowedFails: 100` prevents client `400` payloads from tripping the circuit breaker.
