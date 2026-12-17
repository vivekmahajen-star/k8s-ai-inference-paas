# Developer Onboarding Guide

Welcome to the self-hosted Kubernetes AI Inference PaaS. Application teams connect to a single OpenAI-compatible gateway (`enterprise-llm`) without managing underlying model servers, GPU/CPU scheduling, or failover logic.

## 1. Service Endpoints

| Interface | Local Access URL | In-Cluster CoreDNS URL | Auth Requirement |
| :--- | :--- | :--- | :--- |
| **LiteLLM OpenAI API** | `http://localhost:4000/v1` (via `port-forward`) | `http://litellm-service:4000/v1` | `Authorization: Bearer <MASTER_KEY>` |
| **Open WebUI Portal** | `http://localhost:31973` | `http://open-webui-service:3000` | Pre-wired (`WEBUI_AUTH=False`) |
| **Prometheus Metrics** | `http://localhost:4000/metrics/` | `http://litellm-service:4000/metrics/` | `Authorization: Bearer <MASTER_KEY>` |

## 2. Calling the Gateway from Applications

### Python (`openai` SDK)
```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:4000/v1",
    api_key="sk-shasta-intel-lab-2026-998877",
)

response = client.chat.completions.create(
    model="enterprise-llm",
    messages=[{"role": "user", "content": "Summarize Kubernetes PodDisruptionBudgets."}],
    max_tokens=150,
)
print(response.choices[0].message.content)
```

### PowerShell (`Invoke-RestMethod`)
```powershell
$headers = @{
    "Content-Type"  = "application/json"
    "Authorization" = "Bearer sk-shasta-intel-lab-2026-998877"
}
$body = @{
    model      = "enterprise-llm"
    max_tokens = 100
    messages   = @(@{ role = "user"; content = "Hello from Folsom!" })
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Uri "http://localhost:4000/v1/chat/completions" -Method Post -Headers $headers -Body $body
```

## 3. Built-In Resilience Guarantees
- **Automatic Failover:** If `vLLM` is undergoing maintenance or experiences high load, your request automatically fails over to `Ollama` (`qwen2.5:0.5b`) with zero code changes required.
- **Tool & Function Calling:** `enterprise-llm` supports standard OpenAI `tools` and `tool_choice: "auto"` payloads via the `hermes` parser.
