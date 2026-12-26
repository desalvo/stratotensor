# SPDX-License-Identifier: EUPL-1.2
"""Disposable GitHub runner account only. Run inside the extracted Linux kit."""
import hashlib
import http.client
import json
import os
import re
from pathlib import Path
import secrets
import subprocess
import sys
import time

UNIT = "stratotensor-trial.service"


def systemctl(*args):
    return subprocess.check_output(["systemctl", "--user", *args], text=True, timeout=30).strip()


def request(route, body=None, token=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    client = http.client.HTTPConnection("127.0.0.1", 8765, timeout=30)
    try:
        client.request("GET" if body is None else "POST", "/api/v1/" + route,
                       None if body is None else json.dumps(body), headers)
        response = client.getresponse()
        data = response.read()
        if response.status != expected:
            raise RuntimeError(f"{route} returned {response.status}")
        return json.loads(data) if expected == 200 else None
    finally:
        client.close()


def ready():
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            request("devices", expected=401)
            pid = int(systemctl("show", "-p", "MainPID", "--value", UNIT))
            if pid > 0:
                return pid
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(0.5)
    raise RuntimeError("Service did not become ready")


def main():
    home = Path.home()
    state = home / ".stratotensor-trial"
    if (os.getuid() == 0 or os.environ.get("STRATO_DISPOSABLE_USER") != "1"
            or (home / ".local/opt/stratotensor-trial").exists()
            or (home / ".config/systemd/user" / UNIT).exists()
            or (state / "studio").exists()):
        raise RuntimeError("Requires a clean disposable runner account")
    sys.path.insert(0, str(Path("tools").resolve()))
    from accounts import bootstrap
    password = secrets.token_hex(24)
    bootstrap(state / "studio", "admin", password)
    try:
        subprocess.run(["./server.sh", "install", "cpu"], check=True, stdout=sys.stderr, timeout=300)
        first = ready()
        credentials = dict(name="admin", password=password)
        token = request("account/login", credentials)["token"]
        request("sandbox/plugin-set", dict(name="rag", enabled=True), token)
        source = "ultramarine\nStation 11 has 28 sensors."
        request("knowledge/ingest", dict(id="station", label="Station", text=source), token)
        request("knowledge/activate", dict(ids=["station"]), token)
        field = dict(template="Station 11 has {value} sensors")
        before = request("knowledge/rag-quotes", field, token)
        if (before["generated_tokens"] != 0 or before["results"][0]["value"] != 28
                or before["results"][0]["sha256"] != hashlib.sha256(source.encode()).hexdigest()):
            raise RuntimeError("Unverified station field before restart")
        systemctl("restart", UNIT)
        second = ready()
        if second == first or systemctl("is-active", UNIT) != "active":
            raise RuntimeError("No replacement service process")
        token = request("account/login", credentials)["token"]
        if request("knowledge/rag-quotes", field, token) != before:
            raise RuntimeError("Numeric value or citation changed across restart")
        quote = request("knowledge/rag-quotes", dict(queries=["ultramarine", "violet"]), token)
        if (quote["generated_tokens"] != 0 or quote["results"][0]["text"] != "ultramarine"
                or quote["results"][1]["status"] != "missing"):
            raise RuntimeError("Lost authorized knowledge across restart")
        messages = [{"role":"system","content":"You are a helpful assistant."},
                    {"role":"user","content":"What is the capital of Italy?"}]
        answer = request("inference/generate", dict(messages=messages, max_new_tokens=24), token)
        if not re.search(r"\bRome\b", answer["text"], re.I) or not 1 <= answer["generated_tokens"] <= 24:
            raise RuntimeError("Generation after restart failed")
        if subprocess.run(["./server.sh", "install", "cpu"], timeout=30).returncode == 0:
            raise RuntimeError("Installer should reject a second install")
        if ready() != second:
            raise RuntimeError("Reinstall attempt disrupted the existing service")
        print(json.dumps(dict(commit=Path("COMMIT").read_text().strip(), backend="cpu",
                              checks=["user-install", "restart-new-pid", "anonymous-denied", "login",
                                      "persistent-quote", "persistent-field", "missing-quote", "generation", "no-overwrite"],
                              generated_tokens=answer["generated_tokens"])))
    finally:
        subprocess.run(["systemctl", "--user", "disable", "--now", UNIT], timeout=30, check=True)


if __name__ == "__main__":
    main()
