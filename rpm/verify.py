# SPDX-License-Identifier: EUPL-1.2
"""Exercise the installed launcher as its service user without a benchmark."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

assert os.getuid() != 0
home = Path("/var/lib/stratotensor-studio")
assert home.stat().st_uid == os.getuid() and home.stat().st_mode & 0o777 == 0o700
sys.path.insert(0, "/usr/libexec/stratotensor-studio/tools")
from accounts import bootstrap

state = home / ".stratotensor-trial"
state.mkdir(mode=0o700)
password = secrets.token_hex(24)
bootstrap(state / "studio", "admin", password)
base = "http://127.0.0.1:8765"
token = None


def post(url, body):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=100) as response:
        return json.load(response)


server = subprocess.Popen(["/usr/bin/stratotensor-studio", "--download", "--backend", "cpu", "--port", "8765"])
try:
    for _ in range(180):
        assert server.poll() is None
        try:
            with urllib.request.urlopen(base + "/web/", timeout=5) as response:
                assert response.status == 200
            break
        except urllib.error.URLError:
            time.sleep(1)
    else:
        raise TimeoutError("Studio not ready")
    body = dict(model="stratotensor", messages=[dict(role="user", content="Hello")],
                stream=False, options=dict(num_predict=8))
    try:
        post("/api/chat", body)
        raise AssertionError("Anonymous chat accepted")
    except urllib.error.HTTPError as error:
        assert error.code == 401
    token = post("/api/v1/account/login", dict(name="admin", password=password))["token"]
    answer = post("/api/chat", body)
    assert answer["done"] and answer["message"]["content"] and answer["eval_count"] > 0
    print("Installed Studio, authentication and CPU chat passed")
finally:
    server.terminate()
    server.wait(timeout=15)
