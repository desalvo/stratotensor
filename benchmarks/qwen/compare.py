# SPDX-License-Identifier: EUPL-1.2
"""Compare serving paths and native CPU candidates on one pinned GGUF in a disposable EL10 guest."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

MODEL = "Qwen3-4B-Q4_K_M"
ALIAS = "qwen3-test:latest"
WEIGHTS = Path("/weights")
STUDIO = Path("/usr/libexec/stratotensor-studio")


def fetch():
    """Only this phase accesses the model host. Keep interrupted bytes for one retry."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    from qwen_download import Downloads, size, verified_path

    root = Path("weights")
    root.mkdir()
    # The GGUF and Ollama's local import coexist. Packed exports use a pipe.
    if shutil.disk_usage(root).free < 2 * size(MODEL) + 1024**3:
        raise RuntimeError("insufficient free space for GGUF and local import")
    job = Downloads(root)
    for attempt in (1, 2):
        job.start(MODEL)
        job.thread.join()
        status = job.status()
        if status["status"] == "done":
            break
        if attempt == 2 or status.get("message") != "Download interrupted. Retry to resume.":
            raise RuntimeError(status)
    # The guest mounts only these public weights, read-only, under a different UID.
    model = verified_path(root, MODEL)
    model.chmod(0o444)
    model.parent.chmod(0o755)
    root.chmod(0o755)


@contextmanager
def process(command, url):
    child = subprocess.Popen(command)
    try:
        for _ in range(120):
            if child.poll() is not None:
                raise RuntimeError(f"{command[0]} exited during startup")
            try:
                with urllib.request.urlopen(url, timeout=3) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise TimeoutError(url)
        yield
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def native_trials(model, threads):
    # A separate interpreter keeps candidate imports independent of the installed RPM.
    sys.path.insert(0, "/candidate")
    from reference_service import cpu_limit, pack_messages, packed_worker
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cpu_scaling import summarize, comparison

    if not 1 <= threads <= min(4, cpu_limit()):
        raise ValueError("invalid native CPU quota")
    messages = [dict(role="system", content="You are a helpful assistant."),
                dict(role="user", content="Count from one to fifty in English.")]
    encoded = subprocess.check_output(["/candidate/strato-tokenize", model, "chatml"],
                                      input=pack_messages(messages), timeout=30)
    ids = list(map(int, encoded.split()))
    trial = dict(context=512, promptIds=ids, scope="resident prefill and generation", plans={})
    baseline = None
    controls = []
    parallel = None
    profiles = [("block", threads), ("digit16", threads)]
    if threads > 1:
        profiles = [profiles[0], ("digit16", 1), profiles[1], ("digit16", 1)]
    for plan, count in profiles:
        export = ["/candidate/strato-export-decoder", model, "512", "--packed"]
        options = ["--plan=" + plan, f"--threads={count}", "--packed-kernel=avx2", "--eos=151645"]
        worker = packed_worker(export, "/candidate/strato-decode", options, 512, 240, 3 * 1024**3)
        try:
            info = worker.ready_info
            if (info["plan"], info["threads"], info["packed_kernel"]) != (plan, count, "avx2"):
                raise RuntimeError("unexpected native execution plan")
            rows = [worker.generate(ids, 32) for _ in range(4)]
            tokens = rows[0]["tokens"]
            if not tokens or any(row["tokens"] != tokens for row in rows):
                raise RuntimeError("inconsistent native output")
            if plan == "digit16" and threads > 1:
                if count == 1:
                    controls.append(summarize(rows))
                    continue
                parallel = summarize(rows)
            if baseline is None:
                baseline = tokens
            median = statistics.median(len(tokens)/r["prefill_and_generate_seconds"] for r in rows[1:])
            trial["plans"][plan] = dict(ready=info, warmup=rows[0], runs=rows[1:],
                                        median=median, equalToBlock=baseline == tokens)
            print("Native median", plan, median, "tokens/s", len(ids), len(tokens),
                  "same IDs", baseline == tokens, "panel bytes", info["index_bytes"], file=sys.stderr)
        finally:
            worker.close()
    if parallel:
        trial["digit16Scaling"] = comparison(controls, parallel, threads)
    return trial


def long_request():
    # Hundreds of distinct records. Require a provider-measured prompt that
    # actually crosses the old 4096-token boundary, regardless of template.
    records = "\n".join(f"Station {i} has {28 if i==211 else 500+i} sensors." for i in range(1,451))
    return dict(model=MODEL, temperature=0, max_tokens=8, stream=False,
                chat_template_kwargs={"enable_thinking": False},
                messages=[dict(role="system", content="Use the station report. Reply with just the number."),
                          dict(role="user", content=records+"\nHow many sensors does station 211 have?")])


def score_long(data):
    usage = data["usage"]
    prompt, count = usage["prompt_tokens"], usage["completion_tokens"]
    choice = data["choices"][0]
    text, reason = choice["message"]["content"], choice["finish_reason"]
    if (type(prompt) is not int or not 4096 < prompt <= 8192-8 or type(count) is not int or not 1<=count<=8
            or reason not in ("stop","length") or not isinstance(text,str) or not text.strip()):
        raise RuntimeError("missing long context generation or invalid token counts")
    return dict(promptTokens=prompt, generated=count, eos=reason=="stop",
                exact=reason=="stop" and text.strip()=="28")


def cache_trials(binary, model, threads):
    """Exercise the packaged backend with both long-context cache profiles."""
    url = "http://127.0.0.1:18088"
    request = dict(model=MODEL, temperature=0, max_tokens=8, stream=False,
                   chat_template_kwargs={"enable_thinking": False},
                   messages=[dict(role="system", content="Reply with just the number."),
                             dict(role="user", content="What is 2 + 2?")])
    profiles = {}
    for cache in ("f16", "q8_0"):
        command = [str(binary), "--model", str(model), "--alias", MODEL,
                   "--host", "127.0.0.1", "--port", "18088", "--ctx-size", "8192",
                   "--parallel", "1", "--threads", str(threads), "--threads-batch", str(threads),
                   "--reasoning", "off", "--no-cache-prompt", "--cache-ram", "0", "--no-ui",
                   "--flash-attn", "on", "--cache-type-k", cache, "--cache-type-v", cache]
        with process(command, url+"/health"):
            query = urllib.request.Request(url+"/v1/chat/completions", data=json.dumps(request).encode(),
                                           headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(query, timeout=180) as response:
                data = json.load(response)
            choice = data["choices"][0]
            text = choice["message"]["content"].strip()
            if text != "4" or choice["finish_reason"] != "stop":
                raise RuntimeError(f"incomplete or incorrect {cache} cache reply")
            expanded = urllib.request.Request(url+"/v1/chat/completions", data=json.dumps(long_request()).encode(),
                                              headers={"Content-Type": "application/json"})
            # Time the identical long request after the short health trial.
            # Report a single warm API observation separately from decode rate.
            start = time.perf_counter()
            with urllib.request.urlopen(expanded, timeout=720) as response:
                score = score_long(json.load(response))
            elapsed = time.perf_counter() - start
            if not score["exact"]:
                raise RuntimeError(f"incomplete or incorrect {cache} long reply")
            profiles[cache] = dict(context=8192, answer=text, usage=data["usage"], longReport=score,
                                   longSeconds=elapsed)
            print("CPU KV profile", cache, profiles[cache], flush=True)
    if profiles["f16"]["longReport"]["promptTokens"] != profiles["q8_0"]["longReport"]["promptTokens"]:
        raise RuntimeError("inconsistent long prompt lengths")
    return profiles


def main(state):
    sys.path.insert(0, str(STUDIO / "tools"))
    from reference_service import cpu_limit
    from studio_bundled import BINARY
    from studio_models import StudioModels
    from qwen_download import LARGE, verified_path

    threads = min(4, cpu_limit())
    os.environ.update(STRATO_OLLAMA_BASE="http://127.0.0.1:11434/v1",
                      STRATO_LLAMACPP_BASE="http://127.0.0.1:18088/v1",
                      OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1",
                      OLLAMA_MODELS=str(state / "ollama"), OLLAMA_NUM_PARALLEL="1")
    # Verify again against the installed package's pin before either provider opens the file.
    path = verified_path(WEIGHTS, MODEL)
    studio = StudioModels(WEIGHTS, None, None, threads)
    results = dict(model=MODEL, sha256=LARGE[MODEL][1][0][1], threads=threads,
                   serverRPM=os.environ["SERVER_RPM"], serverCommit=(STUDIO / "COMMIT").read_text().strip(),
                   candidateCommit=os.environ["GITHUB_SHA"],
                   context=4096, maxTokens=32, warmups=1, runs={}, median={}, ratioToStudio={})
    with ExitStack() as stack:
        stack.callback(studio.close)
        stack.enter_context(process([str(BINARY), "--model", str(path), "--alias", MODEL,
                                     "--host", "127.0.0.1", "--port", "18088",
                                     "--ctx-size", "4096", "--parallel", "1",
                                     "--threads", str(threads), "--threads-batch", str(threads),
                                     "--reasoning", "off", "--no-cache-prompt", "--cache-ram", "0",
                                     "--no-ui", "--log-disable"], "http://127.0.0.1:18088/health"))
        stack.enter_context(process(["ollama", "serve"], "http://127.0.0.1:11434/api/tags"))
        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=5) as response:
            results["ollamaVersion"] = json.load(response)["version"]
        if results["ollamaVersion"] != "0.40.24":
            raise RuntimeError("unexpected Ollama version")
        modelfile = state / "Modelfile"
        modelfile.write_text(f"FROM {path}\nPARAMETER num_ctx 4096\nPARAMETER num_thread {threads}\n")
        subprocess.run(["ollama", "create", ALIAS, "-f", str(modelfile)], check=True,
                       stdout=subprocess.DEVNULL, timeout=300)
        profiles = dict(studio=dict(model=MODEL, threads=threads, device="cpu"),
                        llamacpp=dict(model="llamacpp/" + MODEL, threads=0, device="llamacpp:provider"),
                        ollama=dict(model="ollama/" + ALIAS, threads=0, device="ollama:provider"))
        print("Catalog", [m["id"] for m in studio.catalog()["models"] if m.get("provider")], flush=True)
        for i in range(4):
            order = list(profiles)
            offset = max(i - 1, 0)
            for label in order[offset:] + order[:offset]:
                result = studio.run(dict(action="benchmark", profile=profiles[label]))
                print("Qwen", i, label, result["promptTokens"], result["tokens"], result["rate"], flush=True)
                if i:
                    results["runs"].setdefault(label, []).append(result)
    # Stop all providers before measuring resident workers. Their rates have a separate scope.
    results["cacheTrial"] = cache_trials(BINARY, path, threads)
    results["native"] = json.loads(subprocess.check_output(
        [sys.executable, "-IB", __file__, "--native", str(path), str(threads)], timeout=1200))
    for label, rows in results["runs"].items():
        results["median"][label] = statistics.median(r["rate"] for r in rows)
    first = results["runs"]["studio"]
    for label, rows in results["runs"].items():
        if all(r["tokens"] == 32 and r["promptTokens"] == first[0]["promptTokens"] for r in first + rows):
            results["ratioToStudio"][label] = results["median"][label] / results["median"]["studio"]
    results["scope"] = "One host, local API elapsed time after startup. Templates and engine caches may differ."
    print("Medians", results["median"], "relative to Studio", results["ratioToStudio"], flush=True)
    Path("/tmp/qwen.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        fetch()
    elif len(sys.argv) == 4 and sys.argv[1] == "--native":
        print(json.dumps(native_trials(sys.argv[2], int(sys.argv[3])), allow_nan=False))
    elif len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as tmp:
            main(Path(tmp))
    else:
        raise SystemExit("unexpected comparison arguments")
