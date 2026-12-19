import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request


ROOT = os.path.dirname(__file__)
PYTHON = sys.executable
PORT = 3101


def request(path, method="GET", payload=None, headers=None):
    data = None
    request_headers = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (PORT, path),
        data=data,
        headers=request_headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        body = response.read()
        content_type = response.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return response.status, json.loads(body.decode("utf-8"))
        return response.status, body.decode("utf-8")


server = subprocess.Popen(
    [PYTHON, "server.py"],
    cwd=ROOT,
    env=dict(os.environ, PORT=str(PORT), TALENT_FINDER_DEMO_MODE="1"),
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
)

try:
    for _ in range(30):
        try:
            status, data = request("/api/session")
            assert status == 200
            break
        except Exception:
            time.sleep(0.1)
    else:
        raise AssertionError("Server did not start")

    status, homepage = request("/", "GET")
    assert status == 200
    assert "Talent Finder" in homepage
    status, health = request("/health")
    assert status == 200 and health["status"] == "ok"
    status, readiness = request("/api/readiness")
    assert status == 200
    assert "ready" in readiness and readiness["ready"] is False
except Exception:
    raise
finally:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()

print("Smoke test passed")
