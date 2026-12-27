# SPDX-License-Identifier: EUPL-1.2
"""Opt-in real Qwen3 8B / 14B / 32B regression on the Linux packed pipe."""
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
from reference_service import DENSE_GIB, MAX_MODEL_BYTES, packed_worker, cpu_limit

sys.path.insert(0, str(ROOT / "benchmarks/qwen"))
from cpu_scaling import summarize, comparison

RUST = ROOT / "rust/strato-model/target/release"
DECODER = ROOT / "build/strato-decode"
LAYERS = {"8B": 36, "14B": 40, "32B": 64}
CONTEXT = 512
EOS = 151645
EXPECTED = [19, EOS]  # 4, <|im_end|>


def records(tokenizer):
    """Fixed public bilingual follow-ups spanning multiple prefill windows."""
    result = []
    for language, value, order in (("en", 28, range(1, 21)), ("it", 43, [*range(10, 21), *range(1, 10)])):
        facts = " ".join(f"Station {i} has {value if i == 11 else 50+i} sensors." for i in order)
        question = ("How many sensors does station 11 have? Reply with only the number."
                    if language == "en" else "Quanti sensori ha la stazione 11? Rispondi solo con il numero.")
        frame = pack_messages([dict(role="system", content="Use only the supplied station report."),
                               dict(role="user", content=facts + " How many sensors does station 3 have?"),
                               dict(role="assistant", content="53"), dict(role="user", content=question)])
        ids = list(map(int, subprocess.check_output([*tokenizer, "chatml"], input=frame, timeout=60).split()))
        if not 128 < len(ids) <= CONTEXT - 8:
            raise ValueError("unexpected record panel length")
        result.append((ids, dict(language=language, expected=str(value), prompt_tokens=len(ids),
                                 station_position=order.index(11)+1, prompt_sha256=hashlib.sha256(frame).hexdigest())))
    return result


def followups(worker, tokenizer, panel):
    results = []
    for ids, meta in panel:
        row = worker.generate(ids, 8)
        width = worker.ready_info["prefill_width"]
        if row["prefill_blocks"] != (len(ids)+width-1)//width:
            raise ValueError("unexpected prefill traversal count")
        tokens = row["tokens"]
        eos = tokens[-1] == EOS
        answer = subprocess.check_output([*tokenizer, "decode"], text=True, timeout=60,
                                         input=" ".join(map(str, tokens[:-1] if eos else tokens)))
        # Do not silently substitute direct lookup for model accuracy.
        result = dict(meta, generation=row, answer=answer, eos=eos,
                      exact=eos and answer.strip() == meta["expected"])
        print("station follow-up", meta["language"], "tokens", len(ids), "exact", result["exact"],
              "seconds", row["prefill_and_generate_seconds"], flush=True)
        results.append(result)
    return results


def exercise(model, name, layers, ids, plan, threads, *, mapped=False, panel=()):
    print(name, "starting", plan, "with", threads, "thread(s)", flush=True)
    export = [RUST / "strato-export-decoder", model, str(CONTEXT), "--packed"]
    options = ["--packed-kernel=avx2", f"--plan={plan}", f"--threads={threads}", f"--eos={EOS}"]
    baseline = name == "Qwen3-8B-Q4_K_M" and plan == "block" and not mapped
    if baseline:
        options.append("--prefill-width=4")
    if mapped:
        export[-1] = "--packed-index"
    worker = packed_worker(export, DECODER, options, CONTEXT, 1200 if mapped else 600,
                           DENSE_GIB[name] * MAX_MODEL_BYTES, mapped_path=model if mapped else None)
    try:
        # The native cache uses FP32 for 8 KV heads of width 128.
        expected = dict(backend="cpu-ggml-packed-reference", packed_kernel="avx2",
                        plan=plan, threads=threads, index_bytes=0,
                        kv_payload_bytes=2 * layers * CONTEXT * 8 * 128 * 4)
        expected["prefill_width"] = 1 if plan == "serial" else 4 if baseline else 256 if mapped else 64
        if mapped:
            expected.update(file_backed=True)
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
            result["followups"] = followups(worker, [RUST / "strato-tokenize", model], panel)
        if mapped:
            status = Path(f"/proc/{worker.process.pid}/status").read_text()
            result["peakRssKiB"] = int(next(line.split()[1] for line in status.splitlines()
                                            if line.startswith("VmHWM:")))
        return result
    finally:
        worker.close()


def thread_trial(model, tokenizer, name):
    """Same 8B weights, AVX2, prefill width and prompt. Only the row team changes."""
    threads = min(4, cpu_limit())
    if threads < 2:
        return None
    ids = list(map(int, subprocess.check_output([*tokenizer, "encode"], input=b"1, 2, 3, 4,", timeout=60).split()))
    if not 1 <= len(ids) <= CONTEXT - 16:
        raise ValueError("invalid scaling prompt")
    trials = []
    for count in (1, threads, 1):
        export = [RUST / "strato-export-decoder", model, str(CONTEXT), "--packed"]
        options = ["--packed-kernel=avx2", "--plan=block", f"--threads={count}", "--prefill-width=4", f"--eos={EOS}"]
        worker = packed_worker(export, DECODER, options, CONTEXT, 600, DENSE_GIB[name] * MAX_MODEL_BYTES)
        try:
            expected = dict(plan="block", packed_kernel="avx2", threads=count, prefill_width=4)
            if any(worker.ready_info.get(k) != v for k, v in expected.items()):
                raise ValueError("CPU timing profile mismatch")
            trial = summarize([worker.generate(ids, 16) for _ in range(4)])
            trials.append(trial)
            print("8B block", count, "threads", trial["medianDecodeTps"], "decode tokens/s", flush=True)
        finally:
            worker.close()
    return dict(promptIds=ids, **comparison([trials[0], trials[2]], trials[1], threads))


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
    # Keep only one worker alive. The 32B weights exceed the hosted runner's
    # RAM. Compare mapped and resident modes on 8B, then validate 32B in place.
    panel = records(tokenizer)
    block = exercise(model, name, layers, ids, "block", 4, mapped=size == "32B", panel=panel)
    serial = None if size == "32B" else exercise(model, name, layers, ids, "serial", 1)
    replay = exercise(model, name, layers, ids, "block", 4, mapped=True, panel=panel) if size == "8B" else None
    if replay:
        for left, right in zip(block["followups"], replay["followups"], strict=True):
            if left["generation"]["tokens"] != right["generation"]["tokens"]:
                raise ValueError("resident and mapped follow-up tokens differ")
    for run in (block, replay):
        if run and (len(run["followups"]) != 2 or not all(item["exact"] for item in run["followups"])):
            raise ValueError("incorrect or unterminated bilingual follow-up")
    tokens = block["generation"]["tokens"]
    answer = subprocess.check_output([*tokenizer, "decode"], text=True, timeout=60,
                                     input=" ".join(map(str, tokens[:-1])))
    if answer != "4" or any(row and tokens != row["generation"]["tokens"] for row in (serial, replay)):
        raise ValueError("dense Qwen answer or serial parity failed")
    return dict(model=name, sha256=LARGE[name][1][0][1], gguf=metadata, context=CONTEXT,
                prompt_sha256=hashlib.sha256(frame).hexdigest(), prompt_tokens=len(ids),
                answer=answer, eos=EOS, block=block, serial=serial, mappedReplay=replay,
                blockScaling=thread_trial(model, tokenizer, name) if size == "8B" else None)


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
