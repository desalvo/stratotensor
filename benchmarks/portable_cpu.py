#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Alternate two portable digit16 decoders on one host. Use only fixed inputs."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from autodetect import panel
from chat_messages import pack_messages
from reference_service import ResidentModel
from knowledge_index import KnowledgeIndex
from rag_plugin import integer

MODEL_SHA = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measure(engines, rounds=4):
    results = {}
    for name, operation, prompt in panel():
        inputs = [engine.prepare(operation, prompt, 8) for engine in engines]
        if inputs[0] != inputs[1]:
            raise ValueError("input ID mismatch")
        ids = inputs[0]
        expected = None
        rows = [[], []]
        for i in range(rounds + 1):
            # One warmup per case, then AB, BA, AB, BA.
            for index in ((0, 1) if i % 2 else (1, 0)):
                start = time.perf_counter()
                response = engines[index].worker.generate(ids, 8)
                ms = (time.perf_counter() - start) * 1000
                if expected is None:
                    expected = response["tokens"]
                if response["tokens"] != expected:
                    raise RuntimeError(f"generated ID mismatch for {name}")
                if i:
                    rows[index].append(ms)
        medians = [statistics.median(samples) for samples in rows]
        results[name] = dict(input_tokens=len(ids), output_ids=expected, baseline_ms=rows[0],
                             candidate_ms=rows[1], median_ms=medians, speedup=medians[0]/medians[1])
    return results


def quality(engines, *, crossover=False, focused=False, example=False):
    # Preserve the historical pair. The two crossed controls allow comparison
    # at constant record order or constant target value in the same run.
    values = (43, 28) if crossover else (28, 43)
    orders = (range(1, 21), [*range(10, 21), *range(1, 10)])
    results = []
    for value, order in zip(values, orders):
        facts = " ".join(f"Station {i} has {value if i == 11 else 50+i} sensors." for i in order)
        if focused:
            # Exercise the real exact-field reader without interpolating
            # expected answers in the question or replacing model output.
            with tempfile.TemporaryDirectory() as root, KnowledgeIndex(Path(root)) as index:
                index.ingest("report", "Stations", facts.encode())
                hit = integer(index, "Station 11 has {value} sensors", {"report"})["results"][0]
                if hit["status"] != "unique":
                    raise RuntimeError("no unique record")
                facts = hit["text"] + "."
        messages = [{"role":"system","content":"Reply with the number only."}]
        if example:
            messages.extend([{"role":"user","content":"Station 7 has 19 sensors. How many sensors does station 7 have?"},
                             {"role":"assistant","content":"19"}])
        messages.append({"role":"user","content":facts+" How many sensors does station 11 have?"})
        frame = pack_messages(messages)
        left, right = [e.generate("chatml", frame, 48) for e in engines]
        if any(left[k] != right[k] for k in ("prompt_token_ids", "tokens", "text", "finish_reason")):
            raise RuntimeError("answer parity failure")
        complete = right["finish_reason"] == "eos"
        answer = right["text"].strip()
        # A first mention is diagnostic only. Contradictions or missing EOS
        # never count as an exact answer, even with a correct first mention.
        first = re.match(r"(?:Station 11 has )?([0-9]{1,15})\b", answer, re.I)
        results.append(dict(expected=value, station_position=order.index(11)+1,
                            prompt_frame_sha256=hashlib.sha256(frame).hexdigest(),
                            first_count=int(first[1]) if first else None, text=answer, eos=complete,
                            prompt_tokens=right["prompt_tokens"], generated_tokens=len(right["tokens"]),
                            full_statement=complete and answer==f"Station 11 has {value} sensors.",
                            exact=complete and bool(re.fullmatch(str(value)+r"[.]?", answer))))
    return results


def paired_exact(before, after):
    """Compare the same four source cases without losing opposite changes."""
    counts = dict(gained=0, lost=0, both_exact=0, neither_exact=0)
    seen = set()
    for left, right in zip(before, after, strict=True):
        case = left["expected"], left["station_position"]
        if case in seen or case != (right["expected"], right["station_position"]):
            raise RuntimeError("unpaired quality cases")
        seen.add(case)
        if left["exact"]:
            key = "both_exact" if right["exact"] else "lost"
        else:
            key = "gained" if right["exact"] else "neither_exact"
        counts[key] += 1
    if seen != {(28, 11), (43, 2), (43, 11), (28, 2)}:
        raise RuntimeError("incomplete quality matrix")
    return counts


def quality_matrix(engines):
    # Keep the original calls and order. The extra full-context example
    # isolates the effect of demonstrating the format from that of retrieval.
    def crossed(**options):
        return quality(engines, **options) + quality(engines, crossover=True, **options)

    answers = quality(engines)
    crossover = quality(engines, crossover=True)
    raw = answers + crossover
    focused = crossed(focused=True)
    with_example = crossed(focused=True, example=True)
    full_example = crossed(example=True)
    return dict(answers=answers, crossover=crossover, focused=focused,
                with_example=with_example, full_example=full_example,
                paired_exact=dict(example_on_full=paired_exact(raw, full_example),
                                  example_on_focused=paired_exact(focused, with_example),
                                  focus_without_example=paired_exact(raw, focused),
                                  focus_with_example=paired_exact(full_example, with_example)))


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: portable_cpu.py MODEL PREVIOUS_CHECKOUT PREVIOUS_DECODER")
    model, base, old = map(lambda arg: Path(arg).resolve(strict=True), sys.argv[1:])
    binaries = [old, ROOT / "build/strato-decode"]
    commits = [subprocess.check_output(["git","rev-parse","HEAD"], cwd=d, text=True).strip()
               for d in (base, ROOT)]
    with ExitStack() as stack:
        engines = [stack.enter_context(ResidentModel(model, MODEL_SHA, ROOT / "rust/strato-model/target/release",
                                                   path, context=512, plan="digit16", kernel="scalar",
                                                   threads=2, timeout=180)) for path in binaries]
        report = dict(machine=platform.machine(), commits=commits, binaries=list(map(digest, binaries)),
                      model_sha256=MODEL_SHA, plan="digit16", kernel="scalar", threads=2,
                      metric="resident pipe wall time including prefill, excluding tokenizer and load",
                      cases=measure(engines), **quality_matrix(engines))
        print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
