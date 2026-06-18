#!/usr/bin/env python3
"""Live smoke check for the AI image generation jobs API.

Run from backend directory:
    $env:JWT_TOKEN="Bearer eyJ..."
    $env:BASE_URL="http://localhost:8000"
    python scripts/jobs_api_smoke.py
"""

import json
import os
import subprocess
import time
import uuid

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
JWT_TOKEN = os.environ.get("JWT_TOKEN", "").strip()


def curl(method: str, path: str, body: dict | None = None, params: str = "") -> tuple[int, str]:
    cmd = [
        "curl",
        "-s",
        "-w",
        "\n__HTTP_CODE__:%{http_code}",
        "-X",
        method,
        f"{BASE_URL}{path}{params}",
        "-H",
        f"Authorization: Bearer {JWT_TOKEN}",
        "-H",
        "Content-Type: application/json",
    ]
    if body:
        cmd += ["-d", json.dumps(body)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    body_out = result.stdout
    http_code = result.returncode
    if "__HTTP_CODE__:" in body_out:
        parts = body_out.rsplit("__HTTP_CODE__:")
        body_out = parts[0].strip()
        try:
            http_code = int(parts[1].strip())
        except ValueError:
            http_code = 0
    return http_code, body_out


def parse(body: str) -> dict:
    return json.loads(body)


def assert_status(code: int, expected: int, label: str) -> dict:
    if code != expected:
        raise AssertionError(f"[{label}] expected {expected}, got {code}")
    print(f"  PASS [{label}] {code}")
    return {}


def assert_key(data: dict, key: str, label: str, expected=None):
    value = data.get(key)
    if value is None:
        raise AssertionError(f"[{label}] missing key {key!r} in {data}")
    if expected is not None and value != expected:
        raise AssertionError(f"[{label}] key {key!r} expected {expected!r}, got {value!r}")
    print(f"  PASS [{label}] {key}={value!r}")
    return value


def assert_in(data: dict, key: str, label: str, choices: tuple):
    value = data.get(key)
    if value not in choices:
        raise AssertionError(f"[{label}] key {key!r} value {value!r} not in {choices}")
    print(f"  PASS [{label}] {key}={value!r} in {choices}")


def banner(text: str):
    print(f"\n{'=' * 60}")
    print(f"  {text}")
    print("=" * 60)


def health():
    banner("Health check")
    code, body = curl("GET", "/health")
    print(f"  /health: {code} {body[:200]}")


def check_estimate_cost():
    banner("GET /v1/jobs/estimate-cost")
    code, body = curl("GET", "/v1/jobs/estimate-cost", params="?type=text_to_image&result_count=1&quality=high")
    data = parse(body)
    print(f"  HTTP {code}")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if code == 401:
        print("  SKIP (no JWT_TOKEN)")
        return None
    assert_status(code, 200, "status")
    assert data.get("success") is True, f"expected success=true, got {data}"
    cost_data = data["data"]
    assert_key(cost_data, "job_type", "job_type", "text_to_image")
    assert_key(cost_data, "result_count", "result_count", 1)
    assert_key(cost_data, "quality", "quality", "high")
    assert_key(cost_data, "estimated_cost", "estimated_cost")
    print(f"  Estimated cost: {cost_data['estimated_cost']}")
    return cost_data["estimated_cost"]


def check_create_text_to_image():
    banner("POST /v1/jobs/text-to-image")
    payload = {
        "prompt": "A beautiful sunset over the ocean",
        "negative_prompt": "blurry, low quality",
        "aspect_ratio": "16:9",
        "image_size": "1024x1024",
        "quality": "high",
        "output_format": "png",
        "result_count": 1,
        "style_preset": "photorealistic",
    }
    code, body = curl("POST", "/v1/jobs/text-to-image", body=payload)
    data = parse(body)
    print(f"  HTTP {code}")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if code in (0, 401):
        print("  SKIP (no JWT_TOKEN or backend not reachable)")
        return None, None
    if code == 402:
        print("  Got 402 (insufficient credits) - expected if wallet is empty")
        return None, None
    assert_status(code, 201, "status")
    assert data.get("success") is True
    job = data["data"]
    assert_in(job, "status", "initial status", ("queued", "pending"))
    job_id = assert_key(job, "id", "job_id")
    assert_key(job, "type", "type", "text_to_image")
    print(f"  Created job: {job_id}")
    return job_id, data.get("meta", {}).get("celery_task_id")


def check_create_image_to_image():
    banner("POST /v1/jobs/image-to-image (needs existing asset - expect 400)")
    payload = {
        "reference_asset_id": str(uuid.uuid4()),
        "prompt": "Turn this into a sketch",
        "aspect_ratio": "1:1",
        "image_size": "512x512",
        "quality": "high",
        "output_format": "png",
        "result_count": 1,
        "reference_strength": 0.75,
    }
    code, body = curl("POST", "/v1/jobs/image-to-image", body=payload)
    print(f"  HTTP {code}")
    print(json.dumps(parse(body), indent=2, ensure_ascii=False))
    if code in (0, 401):
        print("  SKIP")
        return None
    if code not in (400, 402):
        print(f"  WARN: unexpected {code}, expected 400 or 402")
    return code


def check_create_multi_image_fusion():
    banner("POST /v1/jobs/multi-image-fusion (validation: <2 assets -> 422)")
    payload = {
        "reference_asset_ids": [str(uuid.uuid4())],
        "prompt": "Blend these images",
        "aspect_ratio": "1:1",
        "image_size": "512x512",
        "quality": "high",
        "output_format": "png",
        "result_count": 1,
    }
    code, body = curl("POST", "/v1/jobs/multi-image-fusion", body=payload)
    print(f"  HTTP {code}")
    print(body[:500])
    if code in (0, 401):
        print("  SKIP")
        return
    if code not in (400, 422):
        print(f"  WARN: unexpected {code}, expected 400 or 422")


def check_create_edit_image():
    banner("POST /v1/jobs/edit-image (validation: missing mask -> 422)")
    payload = {
        "original_asset_id": str(uuid.uuid4()),
        "prompt": "Remove the background",
        "image_size": "auto",
        "quality": "high",
        "output_format": "png",
        "result_count": 1,
    }
    code, body = curl("POST", "/v1/jobs/edit-image", body=payload)
    print(f"  HTTP {code}")
    print(body[:500])
    if code in (0, 401):
        print("  SKIP")
        return
    if code not in (400, 422):
        print(f"  WARN: unexpected {code}, expected 400 or 422")


def check_get_job(job_id: str | None):
    banner("GET /v1/jobs/{job_id}")
    if job_id is None:
        print("  SKIP (no job_id from create step)")
        return
    code, body = curl("GET", f"/v1/jobs/{job_id}")
    data = parse(body)
    print(f"  HTTP {code}")
    print(json.dumps(data, indent=2, ensure_ascii=False)[:600])
    if code in (0, 401):
        print("  SKIP")
        return
    assert_status(code, 200, "status")
    assert data.get("success") is True
    assert_key(data["data"], "id", "id", job_id)


def check_list_jobs():
    banner("GET /v1/jobs")
    code, body = curl("GET", "/v1/jobs", params="?offset=0&limit=5")
    data = parse(body)
    print(f"  HTTP {code}")
    if code in (0, 401):
        print("  SKIP")
        return
    print(json.dumps(data, indent=2, ensure_ascii=False)[:800])
    assert_status(code, 200, "status")
    assert data.get("success") is True
    jobs = data["data"]["jobs"]
    total = data["data"]["total"]
    print(f"  Total jobs: {total}, Returned: {len(jobs)}")
    assert "offset" in data["data"]
    assert "limit" in data["data"]


def check_cancel_job(job_id: str | None):
    banner("POST /v1/jobs/{job_id}/cancel")
    if job_id is None:
        print("  SKIP (no job_id from create step)")
        return
    code, body = curl("POST", f"/v1/jobs/{job_id}/cancel")
    data = parse(body)
    print(f"  HTTP {code}")
    print(json.dumps(data, indent=2, ensure_ascii=False)[:600])
    if code in (0, 401):
        print("  SKIP")
        return
    if code not in (200, 404):
        print(f"  WARN: unexpected {code}")
    if code == 200:
        assert data.get("success") is True
        print(f"  Canceled job: {data['data']['id']} status={data['data']['status']}")


def check_cancel_not_found():
    banner("POST /v1/jobs/{fake-uuid}/cancel (404)")
    fake_id = str(uuid.uuid4())
    code, body = curl("POST", f"/v1/jobs/{fake_id}/cancel")
    print(f"  HTTP {code}")
    if code in (0, 401):
        print("  SKIP")
        return
    data = parse(body)
    print(json.dumps(data, indent=2, ensure_ascii=False)[:400])
    assert_status(code, 404, "status")


def check_get_job_not_found():
    banner("GET /v1/jobs/{fake-uuid} (404)")
    fake_id = str(uuid.uuid4())
    code, _body = curl("GET", f"/v1/jobs/{fake_id}")
    print(f"  HTTP {code}")
    if code in (0, 401):
        print("  SKIP")
        return
    assert_status(code, 404, "status")


def check_validation_prompt_empty():
    banner("POST /v1/jobs/text-to-image (empty prompt -> 422)")
    code, _body = curl("POST", "/v1/jobs/text-to-image", body={"prompt": ""})
    print(f"  HTTP {code}")
    if code in (0, 401):
        print("  SKIP")
        return
    if code not in (400, 422):
        print(f"  WARN: unexpected {code}, expected 400 or 422")
    else:
        print(f"  PASS (got expected {code})")


def check_result_count_too_high():
    banner("POST /v1/jobs/text-to-image (result_count=99 -> 422)")
    code, _body = curl("POST", "/v1/jobs/text-to-image", body={"prompt": "test", "result_count": 99})
    print(f"  HTTP {code}")
    if code in (0, 401):
        print("  SKIP")
        return
    if code not in (400, 422):
        print(f"  WARN: unexpected {code}, expected 400 or 422")
    else:
        print(f"  PASS (got expected {code})")


def main() -> None:
    if not JWT_TOKEN:
        print("WARNING: JWT_TOKEN not set. Set: $env:JWT_TOKEN='Bearer eyJ...'")
        print("Most checks will be skipped.\n")

    health()
    cost = check_estimate_cost()
    job_id, task_id = check_create_text_to_image()
    check_create_image_to_image()
    check_create_multi_image_fusion()
    check_create_edit_image()
    check_get_job(job_id)
    check_list_jobs()
    check_cancel_job(job_id)
    check_cancel_not_found()
    check_get_job_not_found()
    check_validation_prompt_empty()
    check_result_count_too_high()

    banner("All checks completed")
    print("Summary:")
    print(f"  estimate-cost: {'OK' if cost is not None else 'SKIP'}")
    print(f"  text-to-image job created: {job_id or 'SKIP/FAIL'}")
    print(f"  celery_task_id: {task_id or 'SKIP/FAIL'}")


if __name__ == "__main__":
    main()