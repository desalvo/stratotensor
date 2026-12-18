# SPDX-License-Identifier: EUPL-1.2
"""Exercise the installed launcher as its service user with model selection and benchmark checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

assert os.getuid() != 0
home = Path("/var/lib/stratotensor-studio")
assert home.stat().st_uid == os.getuid() and home.stat().st_mode & 0o777 == 0o700
password = sys.stdin.readline().strip()
assert len(password) == 48
base = "http://127.0.0.1:8765"
token = None


def post(url, body):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=250) as response:
        return json.load(response)


server = subprocess.Popen(["/usr/bin/stratotensor-studio", "--download", "--backend", "cpu", "--port", "8765"],
                          env=dict(os.environ, STRATO_BIND="0.0.0.0", STRATO_TRUSTED_PROXIES="127.0.0.1"))
try:
    for _ in range(180):
        assert server.poll() is None
        try:
            with urllib.request.urlopen(base + "/", timeout=5) as response:
                assert response.status == 200 and response.geturl() == base + "/web/"
            break
        except urllib.error.URLError:
            time.sleep(1)
    else:
        raise TimeoutError("Studio not ready")
    # Resolve the Node child of this launcher, not another Studio instance.
    children = Path(f"/proc/{server.pid}/task/{server.pid}/children").read_text().split()
    for pid in children:
        try:
            if Path(f"/proc/{pid}/comm").read_text().strip() == "stratotensor":
                break
        except FileNotFoundError:
            continue
    else:
        raise AssertionError("Studio process title missing")
    with urllib.request.urlopen(base + "/api/v1/status", timeout=5) as response:
        status = json.load(response)
        assert status["studioEnabled"] and status["accountsConfigured"]
    print("stratotensor serves Studio and the status API on port 8765")
    body = dict(model="stratotensor", messages=[dict(role="user", content="Hello")],
                stream=False, options=dict(num_predict=8))
    try:
        post("/api/chat", body)
        raise AssertionError("Anonymous chat accepted")
    except urllib.error.HTTPError as error:
        assert error.code == 401
    token = post("/api/v1/account/login", dict(name="admin", password=password))["token"]
    endpoint = "/api/v1/server/network"
    origin = "https://studio.example.org"
    assert post(endpoint, {})["bind"] == "0.0.0.0"
    assert post(endpoint, dict(origin=origin))["origin"] == origin
    headers = {"Host": "studio.example.org", "X-Forwarded-Proto": "https", "Origin": origin}
    req = urllib.request.Request(base + "/", headers=headers)
    with urllib.request.urlopen(req, timeout=5) as response:
        assert response.geturl() == base + "/web/"
        assert b'id="external-origin"' in response.read()
    req.add_header("Origin", "https://wrong.example.org")
    try:
        urllib.request.urlopen(req, timeout=5)
        raise AssertionError("Unexpected cross-origin access")
    except urllib.error.HTTPError as error:
        assert error.code == 403
    assert post(endpoint, dict(origin=""))["origin"] == ""
    print("Administrator external name, TLS offload and origin rejection passed")
    route = "/api/v1/server/models"
    catalog = post(route, {"action": "list"})
    assert catalog["threads"] == 2 and len(catalog["models"]) == 3
    for i, item in enumerate(catalog["models"]):
        name = item["id"]
        if not item["installed"]:
            print("Installing", name, flush=True)
            result = post(route, dict(action="download", model=name))
            assert result["models"][i]["installed"]
        profile = dict(model=name, threads=i+1)
        result = post(route, dict(action="benchmark", profile=profile))
        assert result["threads"] == i+1 and result["model"] == name
        assert result["tokens"] > 0 and result["rate"] == result["tokens"] / result["seconds"]
        payload = dict(messages=[{"role": "system", "content": "Be concise."}] + body["messages"], max_new_tokens=8, profile=profile,
                       request_id="1" * 32)
        req = urllib.request.Request(base + "/api/v1/inference/stream", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=245) as stream:
            events = [json.loads(line) for line in stream]
        assert events[-1]["type"] == "done" and events[-1]["generated_tokens"] > 0
        print("Verified benchmark and streamed chat", name, i+1, "threads", flush=True)
    answer = post("/api/chat", body)
    assert answer["done"] and answer["message"]["content"] and answer["eval_count"] > 0
    print("Installed Studio, authentication and CPU chat passed")
finally:
    server.terminate()
    server.wait(timeout=15)
