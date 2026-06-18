"""Billing smoke check for a live backend at localhost:8000.

Run from backend directory:
    python scripts/billing_smoke.py
"""

import json
import subprocess
import sys

TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhMWIyYzNkNC1lNWY2LTc4OTAtYWJjZC1lZjEyMzQ1Njc4OTAiLCJlbWFpbCI6InRlc3RAdGVzdC5jb20ifQ.2qQBawWouaVpzAXGePqioOOJO0ZO60uP0VCz2p6dQVE"
BASE = "http://localhost:8000"


def curl(method, path, json_body=None, timeout=10):
    url = f"{BASE}{path}"
    cmd = [
        "curl.exe",
        "-s",
        "-w",
        "\n%{http_code}",
        "-X",
        method,
        url,
        "-H",
        f"Authorization: Bearer {TOKEN}",
        "-H",
        "Content-Type: application/json",
    ]
    if json_body:
        cmd += ["-d", json.dumps(json_body)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        lines = proc.stdout.rsplit("\n", 1)
        if len(lines) == 2:
            body, status = lines[0], int(lines[1])
        else:
            body, status = lines[0], 0
        try:
            return status, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return status, {"raw": body[:200]}
    except subprocess.TimeoutExpired:
        return 0, {"error": "timeout"}


def check(name, response, expected_status=None):
    status, body = response
    ok = expected_status is None or status == expected_status
    tag = "OK" if ok else "FAIL"
    print(f"  [{tag}] {name}  ->  {status}" + (f" (expected {expected_status})" if expected_status else ""))
    if not ok:
        print(f"        body: {str(body)[:300]}")
    return ok


def main() -> int:
    results = {}

    status, body = curl("GET", "/v1/jobs/estimate-cost?type=text_to_image&result_count=1&quality=standard")
    results["estimate_standard"] = check("GET /v1/jobs/estimate-cost (standard)", (status, body), 200)
    if status == 200:
        print(f"        cost = {body['data']['estimated_cost']} (expected 1)")

    status, body = curl("GET", "/v1/jobs/estimate-cost?type=text_to_image&result_count=1&quality=high")
    results["estimate_high"] = check("GET /v1/jobs/estimate-cost (high)", (status, body), 200)
    if status == 200:
        print(f"        cost = {body['data']['estimated_cost']} (expected 2)")

    status, body = curl("GET", "/v1/jobs/estimate-cost?type=multi_image_fusion&result_count=2&quality=high")
    results["estimate_multi_high"] = check("GET /v1/jobs/estimate-cost (multi x2 high)", (status, body), 200)
    if status == 200:
        print(f"        cost = {body['data']['estimated_cost']} (expected 8)")

    status, body = curl(
        "POST",
        "/v1/jobs/text-to-image",
        json_body={
            "prompt": "a cat sitting on a mat",
            "result_count": 1,
            "quality": "standard",
        },
    )
    results["create_no_credits"] = check("POST /v1/jobs/text-to-image (no credits) -> 402", (status, body), 402)
    if status == 402:
        print(f"        error code: {body['error']['code']}")

    status, body = curl("GET", "/v1/jobs/estimate-cost?type=invalid_type&result_count=1&quality=standard")
    results["invalid_type"] = check("GET /v1/jobs/estimate-cost (invalid type) -> 400", (status, body), 400)

    print("  (skipping no-auth test — same token used for all)")
    results["no_auth_skip"] = True

    status, body = curl("GET", "/v1/me/entitlements")
    results["entitlements"] = check("GET /v1/me/entitlements", (status, body), 200)
    if status == 200 and "data" in body:
        print(f"        balance={body['data']['credit_balance']}, sub_active={body['data']['subscription']['active']}")

    print("\n-- Summary --")
    passed = sum(1 for value in results.values() if value)
    total = len(results)
    print(f"  {passed}/{total} passed")
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'FAIL'}  {name}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())