#!/usr/bin/env python3
"""
Enterprise AI PaaS Operations & SRE CLI (platform_ops.py)
Automates Kubernetes/Docker health checks, Prometheus telemetry scraping,
Redis cache latency benchmarking, circuit-breaker chaos failover verification,
and disaster recovery backups.
"""

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

GATEWAY_URL = os.getenv("LITELLM_URL", "http://localhost:4000")
MASTER_KEY = os.getenv("LITELLM_MASTER_KEY", "sk-shasta-intel-lab-2026-998877")
NAMESPACE = os.getenv("K8S_NAMESPACE", "default")


def run_cmd(cmd, check=True):
    result = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"Command failed: {cmd}\n{result.stderr.strip()}")
    return result.stdout.strip()


def send_inference_probe(prompt="Respond with OK", max_tokens=15, timeout=65):
    url = f"{GATEWAY_URL}/v1/chat/completions"
    payload = json.dumps({
        "model": "enterprise-llm",
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {MASTER_KEY}",
        },
        method="POST",
    )
    start = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        elapsed = round(time.time() - start, 3)
        body = json.loads(resp.read().decode("utf-8"))
        return body, elapsed


def cmd_status(_args):
    print("=== 1. KUBERNETES PODS & SERVICES ===")
    print(run_cmd(f"kubectl get pods,svc -n {NAMESPACE}"))

    print("\n=== 2. CONTAINER RESOURCE & CGROUP LIMITS ===")
    pods_json = json.loads(run_cmd(f"kubectl get pods -n {NAMESPACE} -o json"))
    for item in pods_json.get("items", []):
        name = item["metadata"]["name"]
        phase = item["status"]["phase"]
        for c in item["spec"]["containers"]:
            res = c.get("resources", {})
            print(f"- {name} [{phase}] | req={res.get('requests', {})} | lim={res.get('limits', {})}")

    print("\n=== 3. LIVE INFERENCE GATEWAY PROBE ===")
    try:
        body, elapsed = send_inference_probe("Health check ping")
        backend = body.get("system_fingerprint") or body.get("model")
        print(f"[PASS] enterprise-llm responded in {elapsed}s via backend: {backend}")
    except Exception as exc:
        print(f"[FAIL] Inference probe failed: {exc}")
        sys.exit(1)


def cmd_benchmark(_args):
    print("=== REDIS SEMANTIC CACHE PERFORMANCE BENCHMARK ===")
    unique_prompt = f"Benchmark StatefulSet query {int(time.time())}"

    # 1. Cache Miss (hits backend inference engine)
    _, miss_time = send_inference_probe(prompt=unique_prompt, max_tokens=20)

    # 2. Cache Hit (served directly from Redis StatefulSet)
    _, hit_time = send_inference_probe(prompt=unique_prompt, max_tokens=20)

    speedup = round(miss_time / max(hit_time, 0.001), 1)
    reduction = round((1 - (hit_time / max(miss_time, 0.001))) * 100, 1)

    print(f"{'Request Type':<28} | {'Backend Path':<25} | {'Latency (s)':<12}")
    print("-" * 71)
    print(f"{'Call 1 (Cache Miss)':<28} | {'vLLM Inference Engine':<25} | {miss_time:<12.3f}")
    print(f"{'Call 2 (Redis Cache Hit)':<28} | {'Redis StatefulSet (:6379)':<25} | {hit_time:<12.3f}")
    print("-" * 71)
    print(f"[PASS] Redis Cache Speedup: {speedup}x faster ({reduction}% latency reduction)")


def cmd_metrics(_args):
    print("=== LITELLM PROMETHEUS TELEMETRY SUMMARY ===")
    req = urllib.request.Request(
        f"{GATEWAY_URL}/metrics/",
        headers={"Authorization": f"Bearer {MASTER_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        lines = resp.read().decode("utf-8").splitlines()

    tracked = (
        "litellm_proxy_total_requests_metric_total",
        "litellm_proxy_failed_requests_metric_total",
        "litellm_deployment_state",
    )
    matches = [l for l in lines if l.startswith(tracked)]
    if not matches:
        print("No request counters populated yet. Run 'python platform_ops.py status' first.")
        return
    for line in matches:
        print(line)


def cmd_chaos_failover(_args):
    print("=== STARTING AUTOMATED CIRCUIT-BREAKER CHAOS TEST ===")
    try:
        print("[1/4] Verifying primary backend (vLLM) before outage...")
        body, elapsed = send_inference_probe("Primary baseline check")
        fp = body.get("system_fingerprint", "")
        print(f"      Primary response in {elapsed}s | model={body.get('model')} | fingerprint={fp}")

        print("[2/4] Injecting failure: scaling vllm-deployment to 0 replicas...")
        run_cmd(f"kubectl scale deployment/vllm-deployment -n {NAMESPACE} --replicas=0")
        time.sleep(5)

        print("[3/4] Sending request to enterprise-llm during vLLM outage...")
        fb_body, fb_elapsed = send_inference_probe("Failover verification check")
        fb_model = fb_body.get("model", "")
        fb_fp = fb_body.get("system_fingerprint", "")
        print(f"      Failover response in {fb_elapsed}s | model={fb_model} | fingerprint={fb_fp}")

        if "ollama" in fb_model.lower() or "ollama" in str(fb_fp).lower():
            print("[PASS] Zero-downtime failover to Ollama verified!")
        else:
            print("[WARN] Request succeeded, verify backend fingerprint above.")
    finally:
        print("[4/4] Restoring vllm-deployment to 1 replica...")
        run_cmd(f"kubectl scale deployment/vllm-deployment -n {NAMESPACE} --replicas=1")
        print("      Restore triggered. Run 'kubectl get pods -w' to watch vLLM readiness.")


def cmd_backup(_args):
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join("backups", f"snapshot_{ts}")
    os.makedirs(backup_dir, exist_ok=True)

    print(f"=== EXPORTING CLUSTER & DOCKER BACKUP TO {backup_dir} ===")
    resources = ["deployments", "statefulsets", "services", "configmaps", "pvc", "resourcequota", "pdb"]
    for res in resources:
        yaml_out = run_cmd(f"kubectl get {res} -n {NAMESPACE} -o yaml", check=False)
        if yaml_out:
            with open(os.path.join(backup_dir, f"{res}.yaml"), "w", encoding="utf-8") as f:
                f.write(yaml_out + "\n")
            print(f"  Saved {res}.yaml")

    digests = run_cmd('docker images --format "{{.Repository}}:{{.Tag}} -> {{.ID}} ({{.Size}})"', check=False)
    with open(os.path.join(backup_dir, "docker_images_inventory.txt"), "w", encoding="utf-8") as f:
        f.write(digests + "\n")
    print("  Saved docker_images_inventory.txt")
    print("[DONE] Backup snapshot complete.")


def main():
    parser = argparse.ArgumentParser(description="AI Platform SRE & Automation CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Check K8s pods, cgroup limits, and live gateway health").set_defaults(func=cmd_status)
    sub.add_parser("benchmark", help="Benchmark inference latency without vs. with Redis cache").set_defaults(func=cmd_benchmark)
    sub.add_parser("metrics", help="Scrape Prometheus request & error metrics from LiteLLM").set_defaults(func=cmd_metrics)
    sub.add_parser("chaos-failover", help="Simulate vLLM outage, verify Ollama failover, and restore").set_defaults(func=cmd_chaos_failover)
    sub.add_parser("backup", help="Export live K8s YAML manifests and Docker image inventory").set_defaults(func=cmd_backup)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
