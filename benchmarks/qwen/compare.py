# SPDX-License-Identifier: EUPL-1.2
"""Compare three local serving paths on one pinned GGUF in a disposable EL10 guest."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "/usr/libexec/stratotensor-studio/tools")
from reference_service import cpu_limit
from studio_bundled import BINARY
from studio_models import StudioModels
from qwen_download import LARGE, verified_path

MODEL = "Qwen3-4B-Q4_K_M"
ALIAS = "qwen3-test:latest"
THREADS = min(4, cpu_limit())


@contextmanager
def process(command, url):
    import urllib.request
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


def main(state):
    os.environ.update(STRATO_OLLAMA_BASE="http://127.0.0.1:11434/v1",
                      STRATO_LLAMACPP_BASE="http://127.0.0.1:18088/v1",
                      OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1",
                      OLLAMA_MODELS=str(state / "ollama"), OLLAMA_NUM_PARALLEL="1")
    studio = StudioModels(state, None, None, THREADS)
    studio.downloads.start(MODEL)
    studio.downloads.thread.join()
    assert studio.downloads.status()["status"] == "done", studio.downloads.status()
    path = verified_path(state, MODEL)
    results = dict(model=MODEL, sha256=LARGE[MODEL][1][0][1], threads=THREADS,
                   context=4096, maxTokens=32, warmups=1, runs={}, median={}, ratioToStudio={})
    with ExitStack() as stack:
        stack.callback(studio.close)
        stack.enter_context(process([str(BINARY), "--model", str(path), "--alias", MODEL,
                                     "--host", "127.0.0.1", "--port", "18088",
                                     "--ctx-size", "4096", "--parallel", "1",
                                     "--threads", str(THREADS), "--threads-batch", str(THREADS),
                                     "--reasoning", "off", "--no-cache-prompt", "--cache-ram", "0",
                                     "--no-ui", "--log-disable"], "http://127.0.0.1:18088/health"))
        stack.enter_context(process(["ollama", "serve"], "http://127.0.0.1:11434/api/tags"))
        modelfile = state / "Modelfile"
        modelfile.write_text(f"FROM {path}\nPARAMETER num_ctx 4096\nPARAMETER num_thread {THREADS}\n")
        subprocess.run(["ollama", "create", ALIAS, "-f", str(modelfile)], check=True,
                       stdout=subprocess.DEVNULL, timeout=300)
        profiles = dict(studio=dict(model=MODEL, threads=THREADS, device="cpu"),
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
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp))
