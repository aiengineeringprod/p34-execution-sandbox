"""Latency and outcome benchmark against a running API. Standard library only.

Usage:  P34_API_URL=http://127.0.0.1:8234 P34_API_KEY=... python3 eval/latency_bench.py --runs 60 --workload python
The key is read from the environment and never printed. Each run uses a fresh Idempotency-Key.
Reports p50 / p95 / p99 end-to-end latency (client side), throughput and the outcome counts.
"""

import argparse
import json
import os
import statistics
import time
import urllib.request
import uuid

WORKLOADS = {
    "python": {"command": "python", "code": "print(sum(range(10)))", "deadline_seconds": 2.0},
    "echo": {"command": "echo", "args": ["bench"], "deadline_seconds": 2.0},
}


def post(base: str, key: str, body: dict) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"{base}/api/v1/executions", data=json.dumps(body).encode(), method="POST",
        headers={"X-API-Key": key, "Idempotency-Key": f"bench-{uuid.uuid4().hex}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, json.loads(response.read())


def percentile(sorted_values: list[float], fraction: float) -> float:
    index = max(0, min(len(sorted_values) - 1, round(fraction * (len(sorted_values) - 1))))
    return sorted_values[index]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=60)
    parser.add_argument("--workload", choices=sorted(WORKLOADS), default="python")
    args = parser.parse_args()
    base = os.environ.get("P34_API_URL", "http://127.0.0.1:8234")
    key = os.environ["P34_API_KEY"]
    body = {"tenant_id": "learning-lab", "caller_id": "local-engineer", "purpose": "Benchmark a sandboxed run",
            **WORKLOADS[args.workload]}
    latencies, outcomes = [], {}
    started = time.perf_counter()
    for _ in range(args.runs):
        began = time.perf_counter()
        _, record = post(base, key, body)
        latencies.append((time.perf_counter() - began) * 1000)
        outcomes[record["status"]] = outcomes.get(record["status"], 0) + 1
    elapsed = time.perf_counter() - started
    ordered = sorted(latencies)
    print(json.dumps({
        "workload": args.workload, "runs": args.runs, "sequential": True,
        "p50_ms": round(percentile(ordered, 0.50), 1), "p95_ms": round(percentile(ordered, 0.95), 1),
        "p99_ms": round(percentile(ordered, 0.99), 1), "mean_ms": round(statistics.mean(ordered), 1),
        "throughput_per_s": round(args.runs / elapsed, 2), "outcomes": outcomes,
    }, indent=2))


if __name__ == "__main__":
    main()
