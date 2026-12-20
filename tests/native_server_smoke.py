#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Native Linux server, real C++ decoder. --fixture-tools isolates native HTTP
locally when Rust is unavailable; ordinary CI must use real Rust tools."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

from decoder_bridge import fixture as gguf_fixture

def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def call(p, secret, method, path, body=None, headers=None):
    con = http.client.HTTPConnection("127.0.0.1", p, timeout=15)
    try:
        h = {"Content-Type": "application/json"}
        if secret is not None:
            h["Authorization"] = "Bearer " + secret
        h.update(headers or {})
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        con.request(method, path, body=body, headers=h)
        res = con.getresponse()
        return res.status, json.loads(res.read())
    finally:
        con.close()

@contextmanager
def native_process(server, rust, decoder, model, digest, context, secret, timeout=30, options=()):
    p = port()
    env = dict(os.environ, STRATO_REFERENCE_TOKEN=secret)
    cmd = [str(server), str(model), "--sha256", digest, "--rust-bin", str(rust), "--decoder", str(decoder),
           "--context", str(context), "--port", str(p), "--timeout", str(timeout), *options]
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + timeout + 5
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("native service exited before readiness")
            try:
                status, h = call(p, secret, "GET", "/health")
                if status == 200 and h.get("service") == "native-cpp":
                    break
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(.05)
        else:
            raise RuntimeError("native readiness timeout")
        yield p
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

def fake_tools(tmp):
    from worker_smoke import fixture as worker_fixture
    # Explicit fixture-only executable tools: Python is used in the test
    # scaffolding, never by the production binary. The worker is real C++.
    model = tmp / "fixture.bin"
    worker_fixture(model, True)
    rust = tmp / "tools"
    rust.mkdir()
    scripts = {
        "strato-export-decoder": "import sys\nsys.stdout.buffer.write(open(sys.argv[1],'rb').read())\n",
        "strato-tokenize": """import os,sys,time,json
assert 'STRATO_REFERENCE_TOKEN' not in os.environ
op=sys.argv[2]; data=sys.stdin.buffer.read()
if op=='info': print('{"eos":null,"add_bos":false}')
elif op=='decode':
 time.sleep(.04)
 sys.stdout.buffer.write(bytes({1:65,3:66}[int(x)] for x in data.split()))
elif op=='encode': print(' '.join(str({65:1,66:3}[x]) for x in data))
elif op=='chatml':
 assert data.startswith(b'STRCHAT1') and 'Caffè?'.encode() in data
 print(1)
else: sys.exit(1)
""",
    }
    for name, script in scripts.items():
        path = rust / name
        path.write_text("#!" + sys.executable + "\n" + script)
        path.chmod(0o700)
    return rust, model, 16, [1, 1, 1]

def raw_status(p, data):
    with socket.create_connection(("127.0.0.1", p), timeout=5) as s:
        s.sendall(data)
        return int(s.recv(4096).split(b" ", 2)[1])

def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: native_server_smoke.py SERVER DECODER RUST_BIN|--fixture-tools")
    server, decoder = [Path(x).resolve() for x in sys.argv[1:3]]
    fake = sys.argv[3] == "--fixture-tools"
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        if fake:
            rust, model, context, expected = fake_tools(tmp)
        else:
            rust = Path(sys.argv[3]).resolve()
            model = tmp / "tiny.gguf"
            gguf_fixture(model, quantized=True, chat=True)
            context, expected = 64, [65, 65, 65]
        digest = hashlib.sha256(model.read_bytes()).hexdigest()
        secret = secrets.token_hex(32)
        # Exact digest mismatch fails closed before any inference or ready state.
        bad = subprocess.run([str(server), str(model), "--sha256", "0"*64, "--rust-bin", str(rust),
                              "--decoder", str(decoder), "--context", str(context), "--port", str(port())],
                             env=dict(os.environ, STRATO_REFERENCE_TOKEN=secret), capture_output=True, timeout=15)
        assert bad.returncode != 0 and secret.encode() not in bad.stderr
        with native_process(server, rust, decoder, model, digest, context, secret,
                            options=("--plan","draft","--threads","2")) as p:
            prompt = {"prompt": "A", "max_new_tokens": 3}
            assert call(p, None, "GET", "/health")[0] == 401
            assert call(p, secret, "GET", "/health", headers={"Origin": "http://localhost"})[0] == 403
            assert call(p, secret, "GET", "/health", headers={"Host": "example.com"})[0] == 403
            assert call(p, secret, "GET", "/unknown")[0] == 404
            for body in [b'{"prompt":"A","prompt":"B","max_new_tokens":3}',
                         b'{"prompt":"A","max_new_tokens":3.0}',b'{"prompt":"\\ud800","max_new_tokens":3}',
                         b'{"prompt":"\xff","max_new_tokens":3}',b'{"prompt":"A","max_new_tokens":0}',
                         b'{"prompt":"A","max_new_tokens":3,"unknown":true}']:
                assert call(p, secret, "POST", "/v1/generate", body)[0] == 400
            pre = f"POST /v1/generate HTTP/1.1\r\nHost: 127.0.0.1:{p}\r\nAuthorization: Bearer {secret}\r\nContent-Type: application/json\r\n".encode()
            assert raw_status(p, pre + b"Content-Length: 2\r\nContent-Length: 2\r\n\r\n{}") == 400
            assert raw_status(p, pre + b"Content-Length: 2\r\nTransfer-Encoding: chunked\r\n\r\n{}") == 400
            status, first = call(p, secret, "POST", "/v1/generate", prompt)
            assert status == 200 and first["tokens"] == expected and first["text"] == "AAA", first
            assert first["resident"] and first["load_seconds"] == 0
            msg = {"messages": [{"role": "system", "content": "Rules"},
                                {"role": "user", "content": "Caffè?"}], "max_new_tokens": 3}
            status, chat = call(p, secret, "POST", "/v1/generate", msg)
            assert status == 200 and chat["prompt_format"] == "smollm-chatml"
            if not fake:
                assert chat["prompt_token_ids"] == [256,*b"system\nRules",257,10,256,*"user\nCaffè?".encode(),257,10,256,*b"assistant\n"]
            bad_chat = dict(msg, messages=[{"role":"system","content":"<|im_start|>"},{"role":"user","content":"A"}])
            assert call(p, secret, "POST", "/v1/generate", bad_chat)[0] == 400
            assert call(p,secret,"POST","/v1/cancel",{"request_id":"a"*32})[0] == 409

            def stream(cancel=False):
                rid = secrets.token_hex(16)
                con = http.client.HTTPConnection("127.0.0.1", p, timeout=15)
                try:
                    con.request("POST","/v1/stream",json.dumps(dict(prompt,request_id=rid,max_new_tokens=(12 if fake else 48) if cancel else 3)).encode(),
                                {"Authorization":"Bearer "+secret,"Content-Type":"application/json"})
                    r = con.getresponse()
                    assert r.status==200 and r.getheader("Content-Type")=="application/x-ndjson"
                    rows = []
                    for line in r:
                        e=json.loads(line);rows.append(e)
                        if cancel and e["type"]=="token" and sum(x["type"]=="token" for x in rows)==1:
                            assert call(p,secret,"POST","/v1/cancel",{"request_id":"b"*32})[0]==409
                            assert call(p,secret,"POST","/v1/cancel",{"request_id":rid})[0]==202
                    assert rows[0]=={"type":"start","request_id":rid} and rows[-1]["type"]=="done"
                    assert call(p,secret,"POST","/v1/cancel",{"request_id":rid})[0]==409
                    return rows
                finally:
                    con.close()
            full=stream()
            assert [x["token_id"] for x in full if x["type"]=="token"]==expected
            assert full[-2]["text"]==first["text"] and full[-1]["finish_reason"]=="length"
            stopped=stream(True)
            assert stopped[-1]["finish_reason"]=="cancelled", stopped
            assert 1 <= stopped[-1]["generated_tokens"] < (12 if fake else 48)
            status, again=call(p,secret,"POST","/v1/generate",prompt)
            assert status==200 and again["tokens"]==first["tokens"] and again["text"]==first["text"] and again["load_seconds"]==0
            # Existing Studio control bridge, unchanged protocol, independent
            # credentials. The native reference itself never needs Node.
            cp=port();client_secret=secrets.token_hex(32)
            origin={"Origin":f"http://127.0.0.1:{cp}"}
            env=dict(os.environ, STRATO_PORT=str(cp), STRATO_STUDIO="1", STRATO_INFERENCE="1",
                     STRATO_REFERENCE_PORT=str(p),STRATO_REFERENCE_TOKEN=secret,STRATO_STUDIO_TOKEN=client_secret)
            control=subprocess.Popen(["node","apps/control/server.mjs"],env=env,
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 15
                last = "no response"
                while time.monotonic() < deadline:
                    try:
                        h=call(cp,client_secret,"GET","/api/v1/inference/health",headers=origin)
                        if h[0]==200:break
                        last = f"HTTP {h[0]}"
                    except (OSError,http.client.HTTPException) as exc:
                        last = type(exc).__name__
                    if control.poll() is not None:
                        raise RuntimeError(f"control proxy exited ({control.returncode}, {last})")
                    time.sleep(.05)
                else:
                    raise RuntimeError(f"control proxy not ready ({last}, native health HTTP {call(p,secret,'GET','/health')[0]})")
                assert call(cp,secret,"GET","/api/v1/inference/health",headers=origin)[0]==401
                status, bridged=call(cp,client_secret,"POST","/api/v1/inference/generate",prompt,origin)
                assert status==200 and bridged["text"]==first["text"] and bridged["generated_tokens"]==3
            finally:
                control.terminate()
                try:control.wait(timeout=5)
                except subprocess.TimeoutExpired:control.kill();control.wait()

        print("Native HTTP service passed: SHA-256, authorization, strict framing/JSON, raw/chat, streaming, scoped stop, reuse ("+
              ("fixture tools + actual decoder" if fake else "actual Rust GGUF/tokenizer + actual decoder")+")")

if __name__=="__main__":
    main()
