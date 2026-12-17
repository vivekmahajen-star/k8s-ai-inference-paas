# SRE Operations & Incident Response Runbook

## 1. Routine Health & Telemetry Verification
Use `platform_ops.py` to audit pod readiness, cgroup boundaries, and live inference latency:

```bash
# Full cluster health & synthetic inference probe
python platform_ops.py status

# Scrape Prometheus request, error, and deployment state metrics
python platform_ops.py metrics
```

**Healthy Baseline Indicators:**
- `litellm_deployment_state == 0.0` (healthy; `1.0` = degraded, `2.0` = circuit breaker open/cooldown).
- All 4 pods (`vllm`, `ollama`, `litellm`, `open-webui`) in `1/1 Running` state with `0` recent restarts.

## 2. Incident Playbooks

### Incident A: `kube-apiserver` TLS Handshake Timeout
- **Symptom:** `kubectl` commands fail with `Unable to connect to the server: net/http: TLS handshake timeout`.
- **Root Cause:** Unbounded container memory/CPU or WSL2 VM exhaustion starving the Kubernetes control plane.
- **Resolution:**
  1. Check Docker engine responsiveness (`docker ps`). If hung, reset WSL2 (`wsl --shutdown`) and restart Docker Desktop.
  2. Delete any pod left in `Unknown` state (`kubectl delete pod <pod-name> --force --grace-period=0`).
  3. Verify `resources.limits.memory` and `ai-platform-quota` are active.

### Incident B: `vLLM` CrashLoopBackOff (`EngineCore` KV Cache `ValueError`)
- **Symptom:** `vLLM` exits with code `1` logging `Available memory on node 0 ... is less than requested memory for kv`.
- **Root Cause:** Free host RAM dropped below `VLLM_CPU_KVCACHE_SPACE` (`1 GiB` default).
- **Resolution:** Ensure `VLLM_CPU_KVCACHE_SPACE` is unset and `--kv-cache-memory-bytes 419430400` (`400 MiB`) + `--dtype bfloat16` are configured in `vllm-deployment`.

### Incident C: Circuit Breaker Locked in Cooldown (`No deployments available`)
- **Symptom:** Gateway returns `All deployments for selected model are in cooldown` for 15–30s.
- **Root Cause:** Backend pod restarted or exceeded `allowed_fails`.
- **Resolution:** Wait for the `15s` `cooldown_time` window to expire and verify readiness probes pass (`kubectl get pods`). Ensure `BadRequestErrorAllowedFails: 100` is set so client `400` errors do not trigger cooldowns.

## 3. Disaster Recovery & Chaos Testing
```bash
# Export live Kubernetes manifests & Docker image SHA inventory
python platform_ops.py backup

# Execute controlled failover chaos test (scales vLLM 1 -> 0 -> 1)
python platform_ops.py chaos-failover
```
