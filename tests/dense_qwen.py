# SPDX-License-Identifier: EUPL-1.2
"""Opt-in real Qwen3 8B / 14B regression on the Linux packed pipe."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from chat_messages import pack_messages
from qwen_catalog import LARGE, gguf_plan
from qwen_download import Downloads, verified_path
from reference_service import DENSE_GIB, MAX_MODEL_BYTES, packed_worker

RUST = ROOT / "rust/strato-model/target/release"
DECODER = ROOT / "build/strato-decode"
LAYERS = {"8B": 36, "14B": 40}
CONTEXT = 512
EOS = 151645
EXPECTED = [19, EOS]  # 4, <|im_end|>


def exercise(model, name, layers, ids, plan, threads):
    print(name, "starting", plan, "with", threads, "thread(s)", flush=True)
    export = [RUST / "strato-export-decoder", model, str(CONTEXT), "--packed"]
    options = ["--packed-kernel=avx2", f"--plan={plan}", f"--threads={threads}", f"--eos={EOS}"]
    print(f"Loading {name} with {plan}, {threads} threads", flush=True)
    worker = packed_worker(export, DECODER, options, CONTEXT, 600, DENSE_GIB[name] * MAX_MODEL_BYTES)
    try:
        # The native cache uses FP32 for 8 KV heads of width 128.
        expected = dict(backend="cpu-ggml-packed-reference", packed_kernel="avx2",
                        plan=plan, threads=threads, index_bytes=0,
                        kv_payload_bytes=2 * layers * CONTEXT * 8 * 128 * 4)
        ready = worker.ready_info
        if any(ready.get(k) != v for k, v in expected.items()) or ready["weight_payload_bytes"] <= 2**32:
            raise ValueError(f"unexpected large worker handshake {ready}")
        result = dict(ready=ready)
        if plan == "block":
            cancelled = worker.stream(ids, 8, lambda _: False, EOS)
            if not cancelled["cancelled"] or cancelled["tokens"] != EXPECTED[:1]:
                raise ValueError(f"invalid cancellation {cancelled}")
            result["cancelled"] = cancelled
        # Same process and prompt immediately after cancellation, then a fresh serial baseline.
        row = worker.generate(ids, 8)
        if row["tokens"] != EXPECTED:
            raise ValueError(f"unexpected {plan} answer {row['tokens']}")
        result["generation"] = row
        if plan == "block":
            prefixes = []

            def emit(tokens):
                prefixes.append(tokens)
                return True

            stream = worker.stream(ids, 8, emit, EOS)
            if stream["cancelled"] or prefixes != [EXPECTED[:1], EXPECTED] or stream["tokens"] != row["tokens"]:
                raise ValueError(f"inconsistent streamed answer {stream}")
            result["stream"] = stream
        return result
    finally:
        worker.close()


def measure(state, size):
    name = f"Qwen3-{size}-Q4_K_M"
    job = Downloads(state)
    for attempt in (1, 2):
        print(name, "managed download attempt", attempt, flush=True)
        job.start(name)
        job.thread.join()
        status = job.status()
        if status["status"] == "done":
            break
        if attempt == 2 or status.get("message") != "Download interrupted. Retry to resume.":
            raise RuntimeError(status)
        time.sleep(10)
    model = verified_path(state, name)
    metadata = gguf_plan([model])
    layers = LAYERS[size]
    if metadata != dict(architecture="qwen3", parts=1, weightsBytes=model.stat().st_size,
                        context=4096, layers=layers, experts=0, activeExperts=0, kvMiB=layers * 16):
        raise ValueError(f"unexpected dense GGUF metadata {metadata}")
    tokenizer = [RUST / "strato-tokenize", model]
    frame = pack_messages([dict(role="system", content="You are a helpful assistant."),
                           dict(role="user", content="What is 2 + 2? Reply with only the number.")])
    ids = list(map(int, subprocess.check_output([*tokenizer, "chatml"], input=frame, timeout=60).split()))
    if not 0 < len(ids) <= CONTEXT - 8:
        raise ValueError("invalid ChatML prompt size")
    # Keep one worker live at a time. Both read the pinned model via the exporter pipe.
    block = exercise(model, name, layers, ids, "block", 4)
    serial = exercise(model, name, layers, ids, "serial", 1)
    tokens = block["generation"]["tokens"]
    answer = subprocess.check_output([*tokenizer, "decode"], text=True, timeout=60,
                                     input=" ".join(map(str, tokens[:-1])))
    if answer != "4" or tokens != serial["generation"]["tokens"]:
        raise ValueError("dense Qwen answer or serial parity failed")
    return dict(model=name, sha256=LARGE[name][1][0][1], gguf=metadata, context=CONTEXT,
                prompt_sha256=hashlib.sha256(frame).hexdigest(), prompt_tokens=len(ids),
                answer=answer, eos=EOS, block=block, serial=serial)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=LAYERS)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="strato-dense-") as work:
        result = measure(Path(work), args.size)
    report = json.dumps(result, indent=2, allow_nan=False)
    Path("large-quality.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
