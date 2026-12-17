#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Opt-in real-model parity; physical runner only, no speedup threshold."""
import argparse
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chat_messages import pack_messages
from packed_options import verify_hip_result
from reference_service import ResidentModel

CASES = (
    ("encode", b"The capital of Italy is", 8),
    ("chatml", pack_messages([{"role": "system", "content": "You are a helpful assistant."},
                              {"role": "user", "content": "Please list three colors in a sentence."}]), 4),
)


def run(args, decoder, kernel):
    kwargs = {} if kernel == "scalar" else dict(hip_device=args.device, hip_budget_mib=args.budget_mib)
    with ResidentModel(args.model, args.sha256, args.rust_bin, decoder, context=128,
                       packed=True, kernel=kernel, timeout=600, **kwargs) as engine:
        ready = engine.worker.ready_info
        attestation = verify_hip_result(ready, args.device, args.budget_mib) if kwargs else None
        rows = []
        for operation, prompt, n in CASES:
            start = time.monotonic()
            result = engine.generate(operation, prompt, n)
            ordinary_seconds = time.monotonic() - start
            events = []
            terminal = engine.stream(operation, prompt, n, events.append, threading.Event())
            ids = [e["token_id"] for e in events]
            stream_equal = bool(events) and ids == result["tokens"] and events[-1]["text"] == result["text"]
            stream_equal = stream_equal and terminal["finish_reason"] == result["finish_reason"]
            rows.append(dict(operation=operation, ids=result["tokens"], prompt_ids=result["prompt_token_ids"],
                             text=result["text"], ordinary_seconds=ordinary_seconds, stream_equal=stream_equal))
        operation, prompt, n = CASES[0]
        events = []
        cancelled = threading.Event()

        def stop(event):
            events.append(event)
            cancelled.set()

        terminal = engine.stream(operation, prompt, n, stop, cancelled)
        repeated = engine.generate(operation, prompt, n)
        cancel_equal = (len(events) == 1 and events[0]["token_id"] == rows[0]["ids"][0]
                        and terminal["finish_reason"] == "cancelled"
                        and repeated["tokens"] == rows[0]["ids"]
                        and repeated["text"] == rows[0]["text"] and engine.alive)
        return dict(backend=ready.get("backend"), attestation=attestation, cases=rows,
                    cancel_equal=cancel_equal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--rust-bin", required=True, type=Path)
    parser.add_argument("--cpu-decoder", required=True, type=Path)
    parser.add_argument("--hip-decoder", required=True, type=Path)
    parser.add_argument("--device", required=True, type=int)
    parser.add_argument("--budget-mib", required=True, type=int)
    args = parser.parse_args()
    cpu = run(args, args.cpu_decoder, "scalar")
    hip = run(args, args.hip_decoder, "hip")
    equal = all(all(a[k] == b[k] for k in ("ids", "prompt_ids", "text")) and
                a["stream_equal"] and b["stream_equal"] for a, b in zip(cpu["cases"], hip["cases"], strict=True))
    passed = equal and cpu["cancel_equal"] and hip["cancel_equal"]
    print(json.dumps(dict(classification="physical-hybrid-hip-real-model-parity",
                          model_sha256=args.sha256, equal=equal, passed=passed, cpu=cpu, hip=hip),
                     indent=2, allow_nan=False))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
