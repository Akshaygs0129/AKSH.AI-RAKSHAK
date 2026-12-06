import concurrent.futures
import json
import statistics
import time
import urllib.request
from collections import Counter

BASE_URL = "http://127.0.0.1:8000"


def percentile(values, p):
    values = sorted(values)
    index = max(0, min(len(values) - 1, int((p / 100) * len(values) + 0.999999) - 1))
    return values[index]


def send_request(scenario):
    if scenario == "ALLOW":
        payload = {
            "agent_id": "support-agent",
            "customer_id": "C101",
            "new_address": "12 Lake Road",
            "customer_confirmed_address": "12 Lake Road"
        }
        expected = "ALLOW"

    elif scenario == "BLOCK":
        payload = {
            "agent_id": "support-agent",
            "customer_id": "C101",
            "new_address": "Wrong Address",
            "customer_confirmed_address": "12 Lake Road"
        }
        expected = "BLOCK"

    else:
        payload = {
            "agent_id": "unknown-agent",
            "customer_id": "C101",
            "new_address": "12 Lake Road",
            "customer_confirmed_address": "12 Lake Road"
        }
        expected = "BLOCK"

    request = urllib.request.Request(
        f"{BASE_URL}/agent/actions/update-address",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    start = time.perf_counter()

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))

        latency_ms = (time.perf_counter() - start) * 1000
        correct = result.get("decision") == expected

        return latency_ms, correct

    except Exception as error:
        print(f"Request failed: {error}")
        return None, False


def benchmark(scenario, total_requests=200, concurrency=1):
    print(f"\nScenario: {scenario}")
    print(f"Requests: {total_requests} | Concurrent workers: {concurrency}")

    start = time.perf_counter()

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=concurrency
    ) as executor:
        results = list(
            executor.map(
                lambda _: send_request(scenario),
                range(total_requests)
            )
        )

    elapsed = time.perf_counter() - start

    successful = [
        latency for latency, correct in results
        if latency is not None and correct
    ]

    failed = len(results) - len(successful)

    if not successful:
        print("No successful requests. Check the server and API.")
        return

    print(f"Correct responses: {len(successful)}")
    print(f"Failed or incorrect responses: {failed}")
    print(f"Throughput: {len(results) / elapsed:.2f} requests/sec")
    print(f"Mean latency: {statistics.mean(successful):.3f} ms")
    print(f"p50 latency: {percentile(successful, 50):.3f} ms")
    print(f"p95 latency: {percentile(successful, 95):.3f} ms")
    print(f"p99 latency: {percentile(successful, 99):.3f} ms")
    print(f"Maximum latency: {max(successful):.3f} ms")


if __name__ == "__main__":
    try:
        with urllib.request.urlopen(f"{BASE_URL}/health", timeout=5) as response:
            assert response.status == 200
    except Exception as error:
        raise SystemExit(
            f"AKSH.AI is not reachable at {BASE_URL}. "
            f"Start the server first. Details: {error}"
        )

    print("AKSH.AI Local API Benchmark")
    print("Development prototype — not a production performance claim.")

    for scenario in ["ALLOW", "BLOCK", "UNAUTHORIZED"]:
        benchmark(scenario, total_requests=200, concurrency=1)

    for scenario in ["ALLOW", "BLOCK", "UNAUTHORIZED"]:
        benchmark(scenario, total_requests=200, concurrency=10)

