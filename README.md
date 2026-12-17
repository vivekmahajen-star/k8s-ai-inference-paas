# Self-Hosted Kubernetes AI PaaS & Circuit-Breaker Inference Gateway

A resilient, self-hosted LLM inference platform migrated from Docker Compose to Kubernetes. Built to demonstrate Data Center & Kubernetes Platform Engineering patterns—including Linux cgroup memory guardrails, CoreDNS service discovery, automated circuit-breaker failover, Prometheus telemetry, and Python SRE automation.

## Documentation & Runbooks
- **[Architecture & Cgroup Tuning (docs/ARCHITECTURE.md)](docs/ARCHITECTURE.md)** — System topology, Mermaid diagram, kernel memory guardrails, and circuit-breaker design.
- **[SRE Operations & Incident Runbook (docs/RUNBOOK.md)](docs/RUNBOOK.md)** — Troubleshooting playbooks (TLS handshake timeout, EngineCore KV OOM, cooldown recovery) and disaster recovery procedures.
- **[Developer Onboarding Guide (docs/DEVELOPER_ONBOARDING.md)](docs/DEVELOPER_ONBOARDING.md)** — Endpoints, Python SDK / PowerShell integration examples, and SLA/failover guarantees.

## Quick Start

1. **Create the Gateway Master Key Secret:**
   `kubectl create secret generic litellm-secret --from-literal=master-key=<YOUR_MASTER_KEY>`

2. **Deploy the Consolidated Kubernetes PaaS Stack:**
   `kubectl apply -f k8s-ai-platform.yaml && kubectl get pods -w`

3. **Access Endpoints:**
   - **Open WebUI:** http://localhost:31973 (or kubectl port-forward svc/open-webui-service 3000:3000)
   - **LiteLLM API Gateway:** kubectl port-forward svc/litellm-service 4000:4000",
  ",
  
- python platform_ops.py status — Audit pod health, cgroup limits, and live gateway latency
- python platform_ops.py metrics — Scrape Prometheus request and deployment state metrics
- python platform_ops.py chaos-failover — Simulate vLLM outage (1 -> 0 -> 1) and verify Ollama failover
- python platform_ops.py backup — Export timestamped Kubernetes manifests and Docker image inventory
