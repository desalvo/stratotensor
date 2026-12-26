# SPDX-License-Identifier: EUPL-1.2
"""Run the extracted StratoTensor trial, with no system services."""
import argparse
from contextlib import contextmanager
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import secrets
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser

if sys.version_info < (3, 11):
    sys.exit("Install Python 3.11 or newer and run python3 -IB trial.py")
ROOT = Path(__file__).resolve().parent
BIN = ROOT / "bin" / platform.machine()
sys.path.insert(0, str(ROOT / "tools"))
from activity import Meter, nodes
import device_memory
from autodetect import detect, select as pick_backend
from packed_options import HIP_FIELDS, CUDA_FIELDS
from reference_service import cpu_limit, ResidentModel, create_server, pack_messages, Unavailable

MODEL = "SmolLM2-135M-Instruct-Q4_K_M.gguf"
SHA = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"
URL = ("https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/"
       "70aea55455e563ba7fd0deac27af1c27ee4d8e85/" + MODEL)


def private(path):
    path.mkdir(mode=0o700, exist_ok=True)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError(f"Expected a private directory (0700) owned by you at {path}")


def model_path(state, args):
    if args.model:
        return args.model.expanduser().resolve(strict=True)
    path = state / MODEL
    if path.exists():
        return path
    if not args.download:
        if not sys.stdin.isatty() or input(f"Download {MODEL} from Hugging Face? [y/s/N] ").strip().lower() not in ("y", "s"):
            raise ValueError("Use --download or --model PATH for the pinned GGUF")
    with tempfile.TemporaryDirectory(dir=state) as work:
        tmp = Path(work) / "download"
        subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "2", "--max-time", "300", "--max-filesize", "180000000",
                        "-o", str(tmp), URL], check=True)
        with tmp.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != SHA:
                raise ValueError("Model SHA-256 mismatch. Download discarded.")
        tmp.replace(path)
    return path


def initialize(store, test):
    from accounts import bootstrap
    if store.exists():
        private(store)
        if not (store / "knowledge.sqlite3").is_file():
            raise ValueError(f"Missing database in {store}. Restore the account store before startup.")
        return
    if test:
        password = secrets.token_hex(24)
    else:
        if not sys.stdin.isatty():
            raise ValueError("Use an interactive terminal to create the admin account")
        password = getpass.getpass("New local admin password (12+ characters): ")
        if len(password) < 12 or password != getpass.getpass("Repeat password: "):
            raise ValueError("Short password or confirmation mismatch")
    with tempfile.TemporaryDirectory(dir=store.parent) as temp:
        new = Path(temp) / "store"
        bootstrap(new, "admin", password)
        new.rename(store)
    if test:
        return password


def publish_activity(child, engine, stop, observer, models):
    active = None
    while engine.alive and not stop.is_set():
        try:
            current = models.current if models else engine
            if current is None:
                active = info = meter = None
            elif current is not active:
                meter = Meter(current.worker.process.pid)
                info = receipt(current.worker.ready_info)
                active = current
            startup = Path(MODEL).stem
            frame = dict(modelId=models.resident_id(current) if models else startup,
                         startupModelId=startup, runtime=info, hardware=getattr(engine, "hardware", None),
                         decision=getattr(engine, "decision", ""), worker=meter.sample() if meter else None, nodes=nodes(),
                         last=current.last_generation if current else None,
                         cards=device_memory.cards(), qualified=[d for d in models.devices if d!="cpu"] if models else [],
                         external=observer.sample() if observer else None)
            child.stdin.write(json.dumps(frame) + "\n")
            child.stdin.flush()
        except (OSError, ValueError):
            return
        stop.wait(1)


@contextmanager
def studio(engine, node, store, port, observer=None, models=None):
    secret = secrets.token_hex(32)
    with create_server(engine, secret, 0, models) as backend:
        thread = threading.Thread(target=backend.serve_forever, daemon=True)
        thread.start()
        env = dict(PATH=os.environ["PATH"], STRATO_PORT=str(port), STRATO_INFERENCE="1",
                   STRATO_REFERENCE_PORT=str(backend.server_port), STRATO_REFERENCE_TOKEN=secret,
                   STRATO_STUDIO="1", STRATO_ACCOUNTS="1", STRATO_ACTIVITY_PIPE="1", STRATO_KNOWLEDGE_PYTHON=sys.executable,
                   STRATO_KNOWLEDGE_STORE=str(store), STRATO_GRAVATAR="0",
                   STRATO_DEVICE_BINARY=str(BIN / "strato-devices"))
        for name in ("STRATO_PAIRED_CHAT", "STRATO_BIND", "STRATO_TRUSTED_PROXIES", "STRATO_ALLOWED_CLIENTS",
                     "STRATO_EXTERNAL_URL", "STRATO_TLS_CERT", "STRATO_TLS_KEY"):
            if name in os.environ:
                env[name] = os.environ[name]
        address = env.get("STRATO_BIND") or "127.0.0.1"
        label = "loopback" if address == "127.0.0.1" else address
        try:
            with subprocess.Popen([node, "apps/control/server.mjs"], env=env, cwd=ROOT,
                                  stderr=subprocess.PIPE, stdin=subprocess.PIPE, text=True) as child:
                stop = threading.Event()
                publisher = threading.Thread(target=publish_activity, args=(child, engine, stop, observer, models), daemon=True)
                try:
                    ready = select.select([child.stderr], [], [], 15)[0]
                    if not ready or child.stderr.readline().strip() != f"StratoTensor control preview on {label}:{port}":
                        raise RuntimeError(f"Studio startup failed. Check network settings, TLS files and Node.js or try --port {port+1}")
                    publisher.start()
                    yield child
                finally:
                    stop.set()
                    if child.poll() is None:
                        child.terminate()
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            child.kill()
                    if publisher.is_alive():
                        publisher.join(timeout=2)
        finally:
            backend.shutdown()
            thread.join()
            if models:
                models.close()


def conversation(prompt):
    return [{"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}]


def check_station_fields(request):
    """Test direct extraction separately from free generation in portable_cpu."""
    route = "/api/v1/knowledge/"
    templates = ["Station 11 has {value} sensors", "Station 111 has {value} sensors"]

    def lookup():
        report = request(route + "rag-quotes", dict(templates=templates))
        if (report.get("mode") != "exact-integer-v1" or report.get("generated_tokens") != 0
                or len(report["results"]) != 2 or report["results"][1] != {"status": "missing"}):
            raise RuntimeError("Invalid direct lookup or missing-field response")
        return report["results"][0]

    def observe(doc, value, order):
        facts = " ".join(f"Station {i} has {value if i == 11 else 50+i} sensors." for i in order)
        # Non-ASCII prefix distinguishes byte offsets from Unicode positions.
        source = "Città 🗺\n" + facts
        request(route + "ingest", dict(id=doc, label="Station report", text=source))
        request(route + "activate", dict(ids=[doc]))
        hit = lookup()
        phrase = f"Station 11 has {value} sensors"
        start = source.index(phrase)
        number = start + phrase.index(str(value))
        digest = hashlib.sha256(source.encode()).hexdigest()
        expected = dict(status="unique", source_id=doc, sha256=digest, text=phrase, value=value,
                        offset_unit="unicode-code-points", start=start, end=start+len(phrase),
                        value_start=number, value_end=number+len(str(value)))
        if any(hit.get(k) != v for k, v in expected.items()):
            raise RuntimeError("Direct lookup value, document or citation mismatch")
        return {key: hit[key] for key in expected}

    # Keep the original pair and cross the counts without changing either list order.
    ordered, rotated = range(1, 21), [*range(10, 21), *range(1, 10)]
    observations = [observe("ordered", 28, ordered), observe("rotated", 43, rotated)]
    crossover = [observe("ordered-cross", 43, ordered), observe("rotated-cross", 28, rotated)]
    for pair in (observations, crossover):
        request(route + "activate", dict(ids=[hit["source_id"] for hit in pair]))
        if lookup() != {"status": "ambiguous"}:
            raise RuntimeError("Conflicting active sources should yield no value")
    request(route + "activate", dict(ids=["sample"]))
    if lookup() != {"status": "missing"}:
        raise RuntimeError("Inactive sources should yield no value")
    return dict(mode="exact-integer-v1", generated_tokens=0, results=observations,
                crossover=crossover, conflict="ambiguous", inactive="missing")


def native_inventory(inventory):
    machine = platform.machine()
    arch = "arm64" if machine == "aarch64" else machine
    if inventory.get("available") is not True or dict(id="cpu:0", name=arch, state="ready") not in inventory["devices"]:
        raise RuntimeError("Missing or incompatible native device inventory")
    binaries = {}
    for name in ("strato-devices", "strato-decode", "strato-tokenize", "strato-export-decoder"):
        with (BIN / name).open("rb") as stream:
            binaries[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(machine=machine, binaries=binaries)


def smoke(port, password, info, probe):
    token = None

    def request(path, data=None, expected=200):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=100)
        try:
            conn.request("GET" if data is None else "POST", path,
                         None if data is None else json.dumps(data), headers)
            response = conn.getresponse()
            body = response.read()
            if response.status != expected:
                raise RuntimeError(f"{path} returned {response.status}")
            return body if data is None or expected != 200 else json.loads(body)
        finally:
            conn.close()

    if b"data-login" not in request("/web/"):
        raise RuntimeError("Login page missing")
    request("/web/assets/cover-lab.jpg")
    api = "/api/v1/"
    payload = dict(messages=conversation("What is the capital of Italy?"), max_new_tokens=24)
    request(api + "inference/generate", payload, 401)
    request(api + "devices", expected=401)
    token = request(api + "account/login", dict(name="admin", password=password))["token"]
    request(api + "sandbox/plugin-set", dict(name="rag", enabled=True))
    request(api + "knowledge/ingest", dict(id="sample", label="Example", text="turquoise"))
    request(api + "knowledge/activate", dict(ids=["sample"]))
    quote = request(api + "knowledge/rag-quotes", dict(queries=["turquoise", "purple"]))
    if (quote["generated_tokens"] != 0 or quote["results"][0]["text"] != "turquoise"
            or quote["results"][1]["status"] != "missing"):
        raise RuntimeError("Quote or abstention failed")
    station_fields = check_station_fields(request)
    result = request(api + "inference/generate", payload)
    answer = result["text"]
    if (not any(c.isalnum() for c in answer)
            or any(not c.isprintable() and c not in "\n\r\t" for c in answer)
            or "\ufffd" in answer or not 1 <= result["generated_tokens"] <= 24):
        raise RuntimeError("Invalid generated answer")
    for _ in range(10):
        inventory = json.loads(request(api + "devices"))
        activity = inventory.get("activity")
        if activity and activity.get("last"):
            break
        time.sleep(0.3)
    if (not activity or activity.get("runtime") != receipt(info)
            or activity.get("modelId") != Path(MODEL).stem or activity.get("startupModelId") != Path(MODEL).stem
            or (activity.get("last") or {}).get("tokens") != result["generated_tokens"]):
        raise RuntimeError("Decoder activity mismatch")
    print(json.dumps(dict(commit=(ROOT / "COMMIT").read_text().strip(), sha256=SHA,
                          platform=platform.platform(), python=platform.python_version(),
                          checks=["login-page", "anonymous-denied", "login", "ingestion",
                                  "exact-quote", "missing-quote", "station-fields", "conflict",
                                  "inactive-source", "chatml", "authenticated-activity", "native-inventory"],
                          direct_lookup=station_fields, native=native_inventory(inventory),
                          runtime=receipt(info), backend_probe=probe, gpu_projections=activity["last"]["gpu_projections"],
                          hardware=activity["hardware"], decision=activity["decision"],
                          answer={k: result[k] for k in ("text", "generated_tokens", "prompt_tokens",
                                                         "seconds", "finish_reason")}), indent=2))


def receipt(info):
    fields = ("backend", "packed_kernel", "plan", "threads", "context")
    if info["backend"] == "hip-ggml-hybrid-reference":
        fields += HIP_FIELDS
    elif info["backend"] == "cuda-ggml-hybrid-reference":
        fields += CUDA_FIELDS
    return {key: info[key] for key in fields}


def load_selected(factory, selected, reason, requested, probe, qualified):
    try:
        return factory(selected), selected, reason
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if not selected or requested != "auto":
            raise
        print(f"GPU became unavailable after qualification: {exc}", file=sys.stderr)
        # Preserve the measured probe results but report what actually loaded.
        if probe is not None:
            probe.update(failed_load=probe["selected"], selected="cpu")
        qualified[:] = [target for target in qualified if target != selected]
        return factory(None), None, reason + " · CPU after GPU load failure"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--model", type=Path, help="Local copy of " + MODEL)
    source.add_argument("--download", action="store_true", help="Fetch pinned GGUF if missing")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--self-test", action="store_true", help="Test Studio in an isolated store")
    mode.add_argument("--initialize", action="store_true", help="Prepare the admin account")
    mode.add_argument("--hip-check", choices=("quick","long","repeat","precision","tiles","inputs","hybrid","ggml","ggml-moe","ggml-moe-512","ggml-moe-1024","ggml-followup"), help="Offline check on packaged gfx1151 device 0")
    mode.add_argument("--detect", action="store_true", help="Inspect hardware without downloading weights")
    parser.add_argument("--backend", choices=("auto", "cpu", "hip", "cuda"), default="auto")
    mode.add_argument("--ask", help="Generate one answer in the terminal without Studio")
    parser.add_argument("--observe-pid", type=int, help="Show separate counters for your own Linux process")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--threads", type=int, choices=range(1, cpu_limit() + 1))
    args = parser.parse_args()
    if args.hip_check:
        if args.model or args.download or args.observe_pid is not None or args.threads or args.backend!="auto":
            parser.error("--hip-check requires the local catalog and automatic thread limits")
        from hip_field import run
        os.umask(0o077)
        state=Path.home()/".stratotensor-trial"
        if args.hip_check == "ggml-followup":
            from ggml_followup import run as followup
            report=followup(ROOT,state)
        elif args.hip_check in ("ggml-moe-512","ggml-moe-1024"):
            from ggml_moe_probe import run as compare_checkpoints
            report=compare_checkpoints(int(args.hip_check.rsplit("-",1)[1]),ROOT,state)
        else:
            report=run(args.hip_check,ROOT,BIN,state)
        print(json.dumps(report,indent=2,allow_nan=False))
        raise SystemExit(0 if report["status"] in ("matched","kernels-checked") or report.get("alignedMatch") is True else 2)
    if args.detect:
        print(json.dumps(detect(), indent=2))
        return
    if not 1024 <= args.port <= 65535:
        parser.error("Use port 1024..65535")
    observer = None
    if args.observe_pid is not None:
        if args.ask is not None or args.self_test or args.initialize or args.observe_pid <= 0:
            parser.error("--observe-pid requires Studio and a positive PID")
        if Path(f"/proc/{args.observe_pid}").stat().st_uid != os.getuid():
            parser.error("Choose a process owned by your account")
        observer = Meter(args.observe_pid)
        observer.sample()
        if observer.identity is None:
            parser.error("Process counters inaccessible")
    os.umask(0o077)
    state = Path.home() / ".stratotensor-trial"
    private(state)
    if args.ask is None:
        node = shutil.which("node")
        if not node or int(subprocess.check_output([node, "-p", "process.versions.node.split('.')[0]"])) < 20:
            parser.error("Studio needs Node.js 20+ (or use --ask)")
        if not hasattr(hashlib, "scrypt"):
            parser.error("Studio requires Python with OpenSSL scrypt support")
    if args.initialize:
        initialize(state / "studio", False)
        return
    if args.threads is not None and args.backend in ("hip", "cuda"):
        parser.error("--threads applies to CPU only")
    os.environ.setdefault("STRATO_GPU_RESERVE_MIB", "256")
    hardware = detect()
    decoder = BIN / "strato-decode"
    kernels = json.loads(subprocess.check_output([decoder, "--packed-kernels"]))
    model = model_path(state, args)
    tuning = dict(threads=args.threads or min(2, cpu_limit()), limit=cpu_limit())
    def factory(target, path=model, digest=SHA, threads=None, *, panels=False):
        from reference_service import dense_name
        native_qwen = dense_name(digest)
        binary = target[3] if target else decoder
        options = dict(gpu_target=target[:3], gpu_state=state) if target else dict(
            kernel="avx2" if kernels["avx2"] else "scalar", plan=("qwen16" if panels else "block") if native_qwen else "digit16", threads=threads or tuning["threads"])
        return ResidentModel(path, digest, BIN, binary, context=2048, timeout=480 if native_qwen else 180, **options)
    probe = {} if args.self_test else None
    qualified = []
    selected, reason = pick_backend(ROOT, state, hardware, args.backend, factory, evidence=probe,
                                    qualified=qualified, tuning=tuning if not args.threads and not args.self_test else None)
    resident, selected, reason = load_selected(factory, selected, reason, args.backend, probe, qualified)
    with resident as engine:
        engine.hardware, engine.decision = hardware, reason
        if not args.self_test:
            print(json.dumps(dict(runtime=receipt(engine.worker.ready_info), hardware=hardware,
                                  decision=reason)), file=sys.stderr, flush=True)
        if args.ask is not None:
            result = engine.generate("chatml", pack_messages(conversation(args.ask)), 96)
            print("".join(c for c in result["text"] if c.isprintable() or c in "\n\t"))
            return
        with tempfile.TemporaryDirectory(dir=state) as temp:
            store = (Path(temp) if args.self_test else state) / "studio"
            password = initialize(store, args.self_test)
            from studio_models import StudioModels
            models = StudioModels(state, engine, factory, tuning["threads"],
                                  selected, qualified, hardware, auto=args.backend == "auto" and not args.self_test)
            with studio(engine, node, store, args.port, observer, models) as child:
                if args.self_test:
                    smoke(args.port, password, engine.worker.ready_info, probe)
                    return
                scheme = "https" if os.environ.get("STRATO_TLS_CERT") else "http"
                url = (os.environ.get("STRATO_EXTERNAL_URL") or f"{scheme}://127.0.0.1:{args.port}").rstrip("/") + "/web/"
                print(f"StratoTensor Studio • {url} • admin • Ctrl+C to stop", flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
                while engine.alive:
                    try:
                        child.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        continue
                    raise RuntimeError("Studio stopped unexpectedly")
                raise RuntimeError("Decoder stopped unexpectedly")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, Unavailable) as exc:
        sys.exit(f"StratoTensor: {exc}")
