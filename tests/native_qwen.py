# SPDX-License-Identifier: EUPL-1.2
"""Opt-in real dense 4B smoke, no inference provider or API required."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import statistics
from reference_service import Tokenizer

from chat_messages import pack_messages
from qwen_download import Downloads, verified_path


def replay_attention(tools, model, ref, tokenizer, binary):
    from benchmark_cases import task
    from reference_service import Worker

    messages, budget = task("long", None)
    frame = pack_messages(messages)
    prompt = list(map(int, subprocess.check_output(
        [*tokenizer, "chatml"], input=frame, timeout=30).split()))
    if len(prompt) != 1016 or budget != 192:
        raise ValueError("unexpected long workload")
    # Keep the existing 512-position quality suite unchanged. Reuse its
    # temporary path only after all of its native workers are closed.
    with ref.open("wb") as stream:
        subprocess.run([tools / "strato-export-decoder", model, "1536", "--packed"],
                       check=True, stdout=stream, timeout=150)
    cmd = ["build/strato-decode", ref, "--worker", "--plan=digit16", "--threads=4",
           "--packed-kernel=avx2", "--eos=151645"]
    engine = Worker(cmd, 1536, 480, 3*1024**3)
    try:
        row = engine.generate(prompt, budget)
    finally:
        engine.close()
    tokens = row["tokens"]
    if len(tokens) != budget or 151645 in tokens[:-1]:
        raise ValueError("incomplete long continuation")
    # The last decision is never fed back to the decoder.
    digest = hashlib.sha256(str([prompt, tokens]).encode()).hexdigest()
    print("Qwen3 CPU digit16 long sequence", digest, flush=True)
    subprocess.run([binary, ref], input=" ".join(map(str, prompt + tokens[:-1])),
                   text=True, timeout=300, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--grounding", action="store_true")
    args = parser.parse_args()
    name = "Qwen3-4B-Q4_K_M"
    tools = Path("rust/strato-model/target/release")
    with tempfile.TemporaryDirectory() as work:
        state = Path(work)
        job = Downloads(state)
        job.start(name)
        job.thread.join()
        assert job.status()["status"] == "done", job.status()
        model = verified_path(state, name)
        ref = state / "packed"
        with ref.open("wb") as stream:
            subprocess.run([tools / "strato-export-decoder", model, "512", "--packed"],
                           check=True, stdout=stream)
        tokenizer = [tools / "strato-tokenize", model]
        frame = pack_messages([dict(role="system", content="You are a helpful assistant."),
                               dict(role="user", content="What is 2 + 2? Reply with only the number.")])
        ids = subprocess.check_output(tokenizer + ["chatml"], input=frame).decode().split()
        print("prompt", ids)
        hot = Tokenizer(*tokenizer,30)
        try:
            timings = [[],[]]
            for i in range(6):
                for path in (i%2,1-i%2):
                    start=time.perf_counter()
                    def run(op,data):
                        return hot.request(op,data) if path else subprocess.check_output(tokenizer+[op],input=data,timeout=30)
                    encoded=run("chatml",frame)
                    decoded=run("decode",b"19")
                    elapsed=time.perf_counter()-start
                    assert encoded.decode().split()==ids and decoded==b"4"
                    if i:
                        timings[path].append(elapsed*1000)
            print("Qwen3 encode and decode median ms, one-shot / resident",*[round(statistics.median(t),3) for t in timings])
        finally:
            hot.close()
        outputs = []
        for plan, threads in [("block", 4), ("serial", 1)]:
            cmd = ["build/strato-decode", ref, "8", "--packed-kernel=avx2",
                   "--plan=" + plan, f"--threads={threads}", "--eos=151645", *ids]
            result = json.loads(subprocess.check_output(cmd))
            print(result)
            tokens = [t for t in result["tokens"] if t != 151645]
            answer = subprocess.check_output(tokenizer + ["decode"], text=True,
                                             input=" ".join(map(str, tokens)))
            print(plan, answer)
            outputs.append(tokens)
            assert answer.strip() == "4"
        assert outputs[0] == outputs[1]
        from qwen_quality import measure
        measure(name, ref, tokenizer)
        if args.grounding:
            from grounded_qwen import measure as measure_grounding
            measure_grounding(name,ref,tokenizer)
        if args.replay is not None:
            replay_attention(tools, model, ref, tokenizer, args.replay)


if __name__ == "__main__":
    main()
