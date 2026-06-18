"""Live HTTP integration smoke check against localhost:8000.

Run from backend directory:
    python scripts/integration_smoke.py
"""

import json
import os
import subprocess
import sys
import uuid

_backend_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _backend_root)

BASE = "http://localhost:8000"
TEST_USER_ID = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")
JWT_SECRET = "test-jwt-secret-key-for-local-development-only"


def make_token(user_id: uuid.UUID) -> str:
    from jose import jwt

    payload = {
        "sub": str(user_id),
        "email": "integration@test.com",
        "user_metadata": {"name": "Test"},
        "token_type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


TOKEN = make_token(TEST_USER_ID)
AUTH_HEADER = {"Authorization": f"Bearer {TOKEN}"}


def curl(method, path, json_body=None, headers=None, timeout=10):
    url = f"{BASE}{path}"
    cmd = ["curl.exe", "-s", "-w", "\n%{http_code}", "-X", method, url, "-o", "-"]
    request_headers = dict(headers) if headers else {}
    request_headers["Content-Type"] = "application/json"
    for key, value in request_headers.items():
        cmd += ["-H", f"{key}: {value}"]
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
            return status, {"raw": body}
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
    print(f"Test user: {TEST_USER_ID}\n")

    status, body = curl("GET", "/health")
    results["health"] = check("GET /health", (status, body), 200)
    if status == 200:
        print(f"        {body}")

    status, body = curl("GET", "/api/demo/success")
    results["demo_success"] = check("GET /api/demo/success", (status, body), 200)

    status, body = curl("GET", "/api/demo/error?code=UNKNOWN")
    results["demo_error"] = check("GET /api/demo/error (unknown) -> 400", (status, body), 400)

    status, body = curl("GET", "/api/demo/validation?required_field=ab")
    results["demo_validation"] = check("GET /api/demo/validation 422", (status, body), 422)

    status, body = curl("GET", "/v1/me")
    results["auth_no_header"] = check("GET /v1/me (no auth) -> 403", (status, body), 403)

    status, body = curl("GET", "/v1/me", headers={"Authorization": "Bearer invalid"})
    results["auth_bad_token"] = check("GET /v1/me (bad token) -> 401", (status, body), 401)

    status, body = curl("GET", "/v1/me", headers=AUTH_HEADER)
    results["me_get"] = check("GET /v1/me", (status, body), 200)
    if status == 200:
        print(f"        {body}")

    status, body = curl("GET", "/v1/me/entitlements", headers=AUTH_HEADER)
    results["me_entitlements"] = check("GET /v1/me/entitlements", (status, body), 200)
    if status == 200:
        print(f"        {body}")

    upload_headers = AUTH_HEADER
    status, body = curl(
        "POST",
        "/v1/assets/upload-url",
        json_body={"type": "original", "mime_type": "image/gif", "file_size": 1024, "filename": "x.gif"},
        headers=upload_headers,
    )
    results["asset_bad_mime"] = check("POST /v1/assets/upload-url (gif) -> 422", (status, body), 422)

    status, body = curl(
        "POST",
        "/v1/assets/upload-url",
        json_body={"type": "thumbnail", "mime_type": "image/png", "file_size": 1024, "filename": "x.png"},
        headers=upload_headers,
    )
    results["asset_bad_type"] = check("POST /v1/assets/upload-url (bad type) -> 422", (status, body), 422)

    status, body = curl(
        "POST",
        "/v1/assets/upload-url",
        json_body={"type": "original", "mime_type": "image/png", "file_size": 25_000_000, "filename": "x.png"},
        headers=upload_headers,
    )
    results["asset_too_large"] = check("POST /v1/assets/upload-url (>20MB) -> 422", (status, body), 422)

    status, body = curl(
        "POST",
        "/v1/assets/upload-url",
        json_body={"type": "original"},
        headers=upload_headers,
    )
    results["asset_missing_fields"] = check("POST /v1/assets/upload-url (missing) -> 422", (status, body), 422)

    status, body = curl(
        "POST",
        "/v1/assets/upload-url",
        json_body={"type": "original", "mime_type": "image/png", "file_size": 2048000, "filename": "test.png"},
        headers=upload_headers,
    )
    results["asset_create"] = check("POST /v1/assets/upload-url", (status, body), 200)
    asset_id = None
    if status == 200:
        data = body.get("data", body)
        print(f"        asset_id={data.get('asset_id')}")
        print(f"        storage_key={data.get('storage_key')}")
        print(f"        upload_url={str(data.get('upload_url', ''))[:80]}...")
        asset_id = data.get("asset_id")

    if asset_id:
        status, body = curl("GET", f"/v1/assets/{asset_id}", headers=AUTH_HEADER)
        results["asset_get"] = check(f"GET /v1/assets/{asset_id}", (status, body), 200)
        if status == 200:
            print(f"        {body}")

        fake_id = str(uuid.uuid4())
        status, body = curl("GET", f"/v1/assets/{fake_id}", headers=AUTH_HEADER)
        results["asset_not_found"] = check("GET /v1/assets/{nonexistent} -> 404", (status, body), 404)

        status, body = curl(
            "POST",
            "/v1/assets/confirm",
            json_body={"asset_id": fake_id, "width": 100, "height": 100},
            headers=AUTH_HEADER,
        )
        results["asset_confirm_not_found"] = check("POST /v1/assets/confirm (not found) -> 404", (status, body), 404)

    print("\n-- Summary --")
    passed = sum(1 for value in results.values() if value)
    total = len(results)
    print(f"  {passed}/{total} passed")
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'FAIL'}  {name}")

    if passed == total:
        print("\n  All checks passed!")
        return 0
    print("\n  Some checks failed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())