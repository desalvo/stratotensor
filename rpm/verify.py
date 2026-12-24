# SPDX-License-Identifier: EUPL-1.2
"""Exercise the installed launcher as its service user with model selection and benchmark checks."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import tempfile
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
# Compile the installed host units as the service user, without a GPU SDK.
# Syntax-only checks miss GCC's always_inline failures during optimization.
root = Path("/usr/libexec/stratotensor-studio")
# Check the actual shipped module under the service account. A partial
# placement record must not suppress the rest of the benchmark result.
subprocess.run(["node","--input-type=module","-e","""
import assert from 'node:assert/strict';
import {admissionMessage,placement} from './apps/web/server-models.mjs';
import {replayPair} from './apps/web/xdna-report.mjs';
import {readFileSync} from 'node:fs';
const stats=replayPair(JSON.parse(readFileSync('/src/benchmarks/field/strix-halo-xdna-20261223.json')));
assert.equal(stats.pair.parallel.toFixed(3),'2.854');
assert.equal(stats.gpuSamples+stats.npuSamples,0);
assert.match(admissionMessage("benchmark-hip-cache",{pool:"shared",weightsMiB:31387,
  reserveMiB:4352,budgetMiB:31642,cacheMinMiB:256,capMiB:0}), /short by 1 MiB/);
assert.equal(placement({gpuLayers:31}), ' · 31 layers on GPU');
assert.match(placement({gpuLayers:31,gpuModelMiB:98.92}), /98[.]9 MiB model buffer/);
"""], cwd=root,check=True,timeout=20)
# Replay captured, time-rebased data offline. Raw engine times were unavailable.
field = Path("/src/benchmarks/field/strix-halo-xdna-20261223.json")
replayed = subprocess.run([sys.executable,"-IB",str(root/"tools/xdna_pair.py"),"--analyze"],
                          input=field.read_bytes(),stdout=subprocess.PIPE,timeout=20)
stats = json.loads(replayed.stdout)
assert replayed.returncode==2 and stats["status"]=="inconclusive" and "pairThroughputRatio" not in stats
assert round(stats["requestTiming"]["serialOverParallel"],3)==1.581
assert stats["deviceActivity"]["completed"]==5560
sys.path.insert(0, str(root / "tools"))
from autodetect import host_command
from ggml_moe_probe import divergence
assert divergence([1, 2], [1, 3]) == 2
with tempfile.TemporaryDirectory() as work:
    for unit in ("hip_bench", "decode_model"):
        cmd = host_command(root / "native", unit, ["-DSTRATO_HAS_HIP"])
        cmd.insert(1, "-march=x86-64-v3")
        subprocess.run(cmd, cwd=work, check=True, timeout=300)
        (Path(work) / "main.o").unlink()
        print("Verified EL10 HIP host compilation", unit, flush=True)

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


class Fixture(BaseHTTPRequestHandler):
    def send(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/v1/system-info":
            self.send(dict(devices=dict(amd_npu=dict(available=True,family="XDNA2")),
                           recipes=dict(flm=dict(default_backend="npu",backends=dict(npu=dict(state="installed"))))))
        elif self.path == "/v1/models?show_all=true":
            self.send(dict(data=[dict(id="test",recipe="flm",downloaded=self.server.downloaded,checkpoint="qwen3:0.6b",user_registered=False,labels=["chat"])]))
        elif self.path == "/v1/models":
            self.send(dict(data=[dict(id="text")]))
        else:
            assert self.path == "/v1/health"
            self.send(dict(all_models_loaded=[] if not self.server.loaded else [dict(type="llm", model_name="test", device=self.server.device,
                                                   recipe="flm", checkpoint="qwen3:0.6b",
                                                   loaded=True, backend_alive=True)]))

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path in ("/v1/unload","/v1/delete"):
            assert data=={"model_name":"test"}
            if self.path=="/v1/unload":
                self.server.loaded=False
            else:
                assert not self.server.loaded
                self.server.downloaded=False
            self.send(dict(status="success"))
            return
        assert self.path in ("/v1/chat/completions", "/api/chat")
        assert data["messages"][-1]["role"] == "user"
        if self.path == "/api/chat":
            self.send(dict(model=data["model"], message=dict(content="Hello"), done=True,
                           done_reason="stop", eval_count=2, prompt_eval_count=7))
            return
        if self.server.switch:
            self.server.device = "cpu"
        flm=data["model"]=="test"
        usage=dict(prompt_tokens=7,completion_tokens=2)
        if flm:
            usage.update(prefill_speed_tps=80,decoding_speed_tps=11)
        self.send(dict(model="qwen3:0.6b" if flm else data["model"],
                       choices=[dict(message=dict(content="Hello"), finish_reason="stop")], usage=usage))


fixture = HTTPServer(("127.0.0.1", 0), Fixture)
fixture.device, fixture.switch = "npu", False
fixture.loaded=fixture.downloaded=True
provider = f"http://127.0.0.1:{fixture.server_port}/v1"
threading.Thread(target=fixture.serve_forever, daemon=True).start()
server = subprocess.Popen(["/usr/bin/stratotensor-studio", "--download", "--backend", "cpu", "--port", "8765"],
                          env=dict(os.environ, STRATO_PAIRED_CHAT="1", STRATO_LEMONADE_BASE=provider, STRATO_OPENAI_BASE=provider,
                                   STRATO_OLLAMA_BASE=provider, STRATO_LLAMACPP_BASE=provider,
                                   STRATO_VLLM_BASE=provider, STRATO_BIND="0.0.0.0", STRATO_TRUSTED_PROXIES="127.0.0.1"))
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
    # Exercise same-tab restore against the installed Node bridge and Python
    # adapter, without opting in to cross-tab storage.
    def browser_request(action, data, extra=None):
        headers={"Origin":base.rstrip("/"),"Content-Type":"application/json","X-Studio-Tab":"1"}
        headers.update(extra or {})
        req=urllib.request.Request(base+"/api/v1/account/"+action,json.dumps(data).encode(),headers)
        with urllib.request.urlopen(req,timeout=15) as result:
            return json.load(result),result.headers.get("Set-Cookie","")
    session,proof=browser_request("login",dict(name="admin",password=password))
    assert 86000<session["remaining"]<=86400 and "HttpOnly" in proof and "Max-Age" not in proof
    restored,_=browser_request("resume",dict(tab=session["tab"]),{"Cookie":proof.split(";")[0]})
    assert restored["token"]==session["token"] and restored["expires"]==session["expires"]
    browser_request("logout",{},{"Authorization":"Bearer "+restored["token"],"X-Studio-Handle":session["tab"]})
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
    assert catalog["npuPlugins"] == ["lemonade"]
    assert catalog["lemonadeConfigured"]
    # The simulated NPU loads "test", never the measured FLM model.
    assert catalog["pairedChat"] == "check-flm"
    assert post(route,{"action":"npu-inspect"})["models"] == [
        dict(id="test",recipe="flm",downloaded=True,placement="lemonade:npu")]
    subprocess.run([sys.executable,"-IB",str(root/"plugins/npu-lemonade/worker.py"),"--help"],check=True)
    assert post(route,dict(action="npu-manage",operation="verify",name="test"))["status"]=="running"
    for _ in range(100):
        checked=post(route,dict(action="npu-status"))
        if checked["status"]!="running":
            break
        time.sleep(.1)
    assert checked["status"]=="responded" and checked["device"]=="lemonade:npu" and checked["tokens"]==2
    assert "text" not in checked
    print("Verified packaged NPU control flow with simulated service")
    assert catalog["gpuPlugins"] == ["ggml-hip", "llamacpp-hip", "native-hip"]
    def check_resident(expected):
        request = urllib.request.Request(base + "/api/v1/devices", headers={"Authorization": "Bearer " + token})
        for _ in range(20):
            with urllib.request.urlopen(request, timeout=5) as response:
                sample = json.load(response).get("activity") or {}
            if sample.get("modelId") == expected and sample.get("startupModelId") == catalog["default"]:
                print("Verified resident and startup identity", expected, sample["startupModelId"], flush=True)
                return
            time.sleep(.25)
        raise AssertionError("Missing or stale resident model telemetry")

    # Exercise the actual HIP-linked binary, model, options and socket on a
    # CPU-only runner. This verifies startup, never GPU placement or speed.
    import studio_bundled as bundled
    from studio_models import DEFAULT, MODELS
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        env = bundled.hip_environment(folder, 0)
        weights = folder / "model.gguf"
        bundled.snapshot_model(home / ".stratotensor-trial" / (DEFAULT + ".gguf"), weights, MODELS[DEFAULT][1])
        # Exercise the actual direct C++ loop twice. A test-only CPU device
        # must never be accepted as evidence by the Studio GPU selector.
        direct = root / "plugins/ggml-hip/strato-ggml"
        import gpu_plugins
        assert gpu_plugins.qwen4_capable(direct.parent)
        prompt = b"<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n<|im_start|>user\nCount from one to fifty in English.<|im_end|>\n<|im_start|>assistant\n"
        frame = f"8 {len(prompt)}\n".encode() + prompt
        test = subprocess.run([direct, "--cpu-check", weights, "2"], cwd=folder, env=env,
                              input=frame*2, stdout=subprocess.PIPE, timeout=90, check=True)
        ready, first, second = map(json.loads, test.stdout.splitlines())
        assert ready["protocol"] == "STGGML1" and ready["device"] == "CPU" and not ready["layers"]
        assert first["hex"] and first["hex"] == second["hex"] and first["generated"] == second["generated"]
        assert first["seconds"] >= first["first"] > 0 and first["prompt"] > 0
        for mode in ("1","verify"):
            check = subprocess.run([direct, "--cpu-check", weights, "2"], cwd=folder,
                                   env=dict(env, STRATO_GGML_GREEDY=mode), input=frame*2,
                                   stdout=subprocess.PIPE, timeout=90, check=True)
            for record in map(json.loads, check.stdout.splitlines()[1:]):
                assert record["hex"] == first["hex"] and record["generated"] == first["generated"]
                assert record["selection"] == ("verify" if mode == "verify" else "graph")
                assert not record["reused"]
        print("Verified direct ggml loop, host, graph and verified SmolLM2 requests on CPU", first["generated"], flush=True)
        # Compare actual fixed-budget outputs. Never report speed on disagreement.
        reference = None
        for ahead in ("0","1"):
            payload = f"32 {len(prompt)}\n".encode() + prompt
            trial = subprocess.run([direct, "--cpu-check", weights, "2"], cwd=folder,
                                   env=dict(env, STRATO_GGML_GREEDY="1", STRATO_GGML_LOOKAHEAD=ahead),
                                   input=payload*4, stdout=subprocess.PIPE, timeout=180, check=True)
            samples = list(map(json.loads,trial.stdout.splitlines()[1:]))
            assert len(samples)==4 and all(s["passes"]+s["accepted"]==s["decisions"]-1 for s in samples)
            signature = [(s["hex"],s["generated"],s["stop"],s["prompt"]) for s in samples]
            assert len(set(signature))==1 and samples[0]["hex"]
            median = sorted(s["seconds"] for s in samples[1:])[1]
            if reference is None:
                reference = (signature,median)
            else:
                print("SmolLM2 CPU 32-token cap",samples[0]["generated"],"generated",
                      samples[0]["accepted"],"accepted of",samples[0]["proposed"],
                      "warm worker speedup",reference[1]/median if reference[0]==signature else "excluded: differing output",
                      flush=True)
        # Keep a regression check against the actual pinned logger. The CPU
        # model buffer comes from the same LLAMA_LOG_INFO site as the ROCm one.
        for legacy in (True, False):
            trace = folder / "startup.log"
            sock = str(folder / ("legacy.sock" if legacy else "current.sock"))
            cmd = bundled.server_command(bundled.HIP_BINARY, sock, weights, DEFAULT, 2,
                                         bundled.hip_options("none", "0"))
            if legacy:
                cmd[cmd.index("--log-verbosity") + 1] = "3"
            with trace.open("wb") as stream, subprocess.Popen(
                    cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT) as proc:
                try:
                    for _ in range(300):
                        assert proc.poll() is None, "HIP executable exited before health check"
                        conn = bundled.UnixConnection(sock, 2)
                        try:
                            conn.request("GET", "/v1/health")
                            response = conn.getresponse()
                            if response.status == 200 and json.load(response)["status"] == "ok":
                                break
                        except OSError:
                            pass
                        finally:
                            conn.close()
                        time.sleep(.1)
                    else:
                        raise TimeoutError("HIP executable failed to load pinned SmolLM2")
                    if not legacy:
                        from ggml_field import Reference, reference
                        client = Reference.__new__(Reference)
                        client.socket = sock
                        ids = client.request("/tokenize",dict(content="Count from one to fifty in English."))["tokens"]
                        for _ in range(2):
                            sample = reference(client,ids,8)
                            assert sample["promptTokens"] == len(ids) and 0 < sample["decisions"] <= 8
                        print("Verified uncached raw token comparison on packaged llama-server",flush=True)
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
            evidence = b"model buffer size" in trace.read_bytes()
            print(f"HIP binary legacy={legacy} model buffer record visible={evidence}", flush=True)
            if not legacy:
                assert evidence, "llama.cpp model buffer evidence suppressed"
    print("Verified HIP binary loads pinned SmolLM2 over a private socket (no offload)", flush=True)

    check_resident(catalog["default"])
    assert catalog["memory"]["reserveMiB"] == 256 and catalog["memory"]["capMiB"] == 0
    assert catalog["threads"] == min(2, catalog["maxThreads"]) and len(catalog["models"]) == 22
    assert sum(m.get("runtime") == "llama.cpp-cpu" for m in catalog["models"]) == 14
    def reject(data, status, reason=None):
        try:
            post(route, data)
        except urllib.error.HTTPError as error:
            assert error.code == status, error.code
            if reason:
                assert json.load(error)["error"]==reason
        else:
            raise AssertionError("invalid operation accepted")
    for limit in (65536,0):
        assert post(route, dict(action="set-gpu-limit",limitMiB=limit))["capMiB"]==limit
    assert catalog["outputTokens"] == 512
    for invalid in [True, 0, 1025, "12"]:
        reject(dict(action="set-chat-options", outputTokens=invalid), 400)
    for count in [768, 512]:
        assert post(route, dict(action="set-chat-options", outputTokens=count))["outputTokens"] == count
        assert post(route, dict(action="chat-options"))["outputTokens"] == count
    reject(dict(action="benchmark",profile=dict(model=catalog["default"],device="cpu",
                                                threads=catalog["maxThreads"]+1)),400,"benchmark-threads")
    reject(dict(action="benchmark",profile=dict(model=catalog["default"],device="cpu",
                                                threads=1,workload="moe")),400,"benchmark-moe")
    reject(dict(action="import", repo="org/model", revision="a"*40, file="../invalid.gguf"), 400)
    for i, item in enumerate(catalog["models"]):
        name = item["id"]
        if item.get("downloadBytes") and name != "Qwen3-4B-Q4_K_M":
            if name.startswith("Qwen4-"):
                assert item["parts"] == 3 and len(item["digests"]) == 3 and item["architecture"]=="MoE"
            continue
        if not item["installed"]:
            print("Installing", name, flush=True)
            result = post(route, dict(action="download", model=name))
            if item.get("downloadBytes"):
                for _ in range(600):
                    job = result["download"]
                    assert job["model"] == name, job
                    if job["status"] != "running":
                        break
                    assert not result["models"][i]["installed"], (name, job["status"])
                    time.sleep(2)
                    result = post(route, {"action":"list"})
                assert job["status"] == "done", job
            selected = result["models"][i]
            assert selected["id"] == name and selected["installed"], (name, selected["id"], selected["installed"])
            if item.get("downloadBytes"):
                assert selected["installedBytes"] > 0
        device = item["devices"][0]
        threads = (catalog["maxThreads"] if i == 0 else min(i+1, catalog["maxThreads"])) if device == "cpu" else 0
        profile = dict(model=name, threads=threads, device=device)
        if name == "Qwen3-4B-Q4_K_M":
            # Run through the same short requests as Studio, retaining the
            # existing synchronous path for other profiles and API clients.
            job = os.urandom(16).hex()
            result = post(route, dict(action="benchmark-start", id=job, profile=profile))
            for _ in range(245):
                if not result.get("pending"):
                    break
                time.sleep(1)
                result = post(route, dict(action="benchmark-status", id=job))
            assert not result.get("pending")
        else:
            result = post(route, dict(action="benchmark", profile=profile))
        assert result["threads"] == threads and result["device"] == device and result["model"] == name
        assert result["tokens"] > 0 and result["rate"] == result["tokens"] / result["seconds"]
        if name=="lemonade/test":
            assert result["promptRate"]==80 and result["responseRate"]==11
        if name == catalog["default"]:
            assert len(result["sequence"]) == 64 and result["firstMs"] > 0
            assert result["gpuBytes"] == 0
        if name in (catalog["default"], "Qwen3-4B-Q4_K_M"):
            workloads = ("rag","mcp") if name != catalog["default"] else ("analysis","code","italian","long","rag","mcp")
            for workload in workloads:
                # Isolated package-test database. Restore disabled plugins afterwards.
                if workload in ("rag","mcp"):
                    post("/api/v1/sandbox/plugin-set",dict(name=workload,enabled=True))
                try:
                    task_id=os.urandom(16).hex()
                    sample=post(route,dict(action="benchmark-start",id=task_id,profile=dict(profile,workload=workload)))
                    for _ in range(245):
                        if not sample.get("pending"):
                            break
                        time.sleep(1)
                        sample=post(route,dict(action="benchmark-status",id=task_id))
                    assert sample["budget"]==192 and sample["workload"]==workload and sample["promptTokens"]>100
                    assert sample["tokens"]>0 and sample["callRate"]>0
                    if workload in ("rag","mcp"):
                        assert sample["hits"]==3 and sample["retrievalVerified"] is True and sample["retrievalMs"]>0
                        checks=sample["sourceChecks"]
                        assert set(checks)=={"identifier","switchTime","citation","noDistractors"}
                        assert all(type(v) is bool for v in checks.values()) and len(sample["evidenceDigest"])==64
                        assert sum(checks.values())==sample["factChecks"] and all(checks.values())==sample["factsPassed"]
                        assert not any(key in sample for key in ("text","evidence","messages"))
                        print("Grounding",name,workload,sample["evidenceDigest"],json.dumps(checks,sort_keys=True),flush=True)
                        assert workload!="mcp" or sample["tool"]=="strato_search_knowledge"
                    print("Studio workload",workload,sample["promptTokens"],sample["tokens"],sample.get("factChecks"),flush=True)
                finally:
                    if workload in ("rag","mcp"):
                        post("/api/v1/sandbox/plugin-set",dict(name=workload,enabled=False))
        if name == catalog["default"]:
            assert "uploadMs" not in result and "computeReturnMs" not in result
            if result["tokens"] > 1:
                assert result["decodeRate"] > 0
        payload = dict(messages=[{"role": "system", "content": "Be concise."}] + body["messages"], max_new_tokens=8, profile=profile,
                       request_id="1" * 32)
        req = urllib.request.Request(base + "/api/v1/inference/stream", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=245) as stream:
            events = [json.loads(line) for line in stream]
        assert events[-1]["type"] == "done" and events[-1]["generated_tokens"] > 0
        if item.get("runtime") == "llama.cpp-cpu":
            assert events[1]["type"] == "completion" and events[1]["text"].strip()
            assert result["backend"] == "llama.cpp-cpu" and result["gpuProjections"] == 0
            print("Real Qwen CPU run", name, result["tokens"], "tokens", result["rate"], "tokens/s", flush=True)
        if name == "Qwen3-4B-Q4_K_M":
            for choice in ("native:cpu", "native:digit16"):
                assert choice in item["devices"]
                native = dict(profile, device=choice)
                trial = post(route, dict(action="benchmark", profile=native))
                check_resident(name)
                assert trial["tokens"] > 0 and trial["backend"] == "cpu-ggml-packed-reference"
                assert trial["nativeBpe"] and trial["encodeMs"]>=0 and trial["detokenizeMs"]>=0
                assert (trial["indexBytes"] > 0) == (choice == "native:digit16")
                print("Native Qwen3 4B CPU", choice, trial["tokens"], trial["rate"], "tokens/s", trial, flush=True)
                req.data = json.dumps(dict(payload, profile=native, request_id=("2" if choice=="native:cpu" else "3")*32)).encode()
                with urllib.request.urlopen(req, timeout=245) as stream:
                    native_events = [json.loads(line) for line in stream]
                assert native_events[-1]["type"] == "done" and native_events[-1]["generated_tokens"] > 0
                assert native_events[-1]["prompt_tps"]>0 and native_events[-1]["prompt_estimated"]
                if native_events[-1]["generated_tokens"]>1:
                    assert native_events[-1]["response_tps"]>0
        if item.get("provider"):
            assert events[1] == dict(type="completion", text="Hello", generated_tokens=2)
        print("Verified benchmark and streamed chat", name, device, threads, "threads", flush=True)
    imported = post(route, dict(action="import", repo="bartowski/SmolLM2-135M-Instruct-GGUF",
                                revision="70aea55455e563ba7fd0deac27af1c27ee4d8e85",
                                file=catalog["default"] + ".gguf"))
    model = next(m for m in imported["models"] if m["id"].startswith("hf/"))
    assert model["sha256"] == catalog["models"][0]["sha256"]
    assert post(route, dict(action="benchmark", profile=dict(model=model["id"], device="cpu", threads=1)))["rate"] > 0
    print("Verified revision-pinned Hugging Face import and benchmark", flush=True)
    for protected in (catalog["default"], "lemonade/test", "../invalid"):
        reject(dict(action="remove", model=protected), 400)
    for local in (model["id"], "Qwen3-4B-Q4_K_M", catalog["models"][1]["id"]):
        after = post(route, dict(action="remove", model=local))
        assert not any(m["id"] == local and m["installed"] for m in after["models"])
        reject(dict(action="remove", model=local), 400)
    print("Verified local model removal and protected models", flush=True)
    fixture.switch = True
    reject(dict(action="benchmark", profile=dict(model="lemonade/test", device="lemonade:npu", threads=0)), 503)
    print("Rejected simulated NPU to CPU switch", flush=True)
    fixture.device,fixture.switch="npu",False
    for op,expected in (("delete","failed"),("unload","unloaded"),("delete","deleted")):
        assert post(route,dict(action="npu-manage",operation=op,name="test"))["status"]=="running"
        for _ in range(100):
            checked=post(route,dict(action="npu-status"))
            if checked["status"]!="running":
                break
            time.sleep(.1)
        assert checked["status"]==expected,checked
        assert fixture.downloaded==(expected!="deleted")
    print("Verified isolated FLM unload and disk deletion against simulated Lemonade")
    answer = post("/api/chat", body)
    assert answer["done"] and answer["message"]["content"] and answer["eval_count"] > 0
    print("Installed Studio, authentication and CPU chat passed")
finally:
    server.terminate()
    server.wait(timeout=15)
