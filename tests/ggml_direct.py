#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual strato-ggml protocol using synthetic Q4_0 weights."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decoder_bridge import fixture


def run(binary, device, model, mode, frames):
    data = b"".join(f"8 {len(prompt)}{(' ' + scope) if scope else ''}\n".encode() + prompt
                    for prompt, scope in frames)
    proc = subprocess.run([binary, device, model, "2"], input=data, capture_output=True,
                          env=dict(os.environ, STRATO_GGML_GREEDY=mode), timeout=120, check=True)
    ready, *results = map(json.loads, proc.stdout.splitlines())
    assert ready["prefix"] and len(results) == len(frames)
    return results


def main():
    a, b = "a"*64, "b"*64
    frames = [(b"A"*n, key) for n, key in [(511,a),(512,a),(513,a),(1024,b),(1025,b),(1026,""),
                                          (1027,b),(1028,b),(1028,b),(4088,a),(4089,a),(15,a)]]
    frames.extend([(b"B"+b"A"*40,a), (b"B"+b"A"*39+b"B"*10,a)])
    with tempfile.TemporaryDirectory() as work:
        model = Path(work) / "tiny.gguf"
        fixture(model, True, True)
        binary = sys.argv[1]
        baseline = run(binary, "--cpu-check", model, "0", [(p,"") for p,_ in frames])
        assert all(not x.get("reused") for x in baseline)
        for mode in ("verify","1"):
            result = run(binary, "--cpu-check", model, mode, frames)
            for x, y in zip(result, baseline):
                assert all(x.get(k) == y.get(k) for k in ("hex","prompt","generated","stop","error"))
                if not x.get("error"):
                    assert x["decisions"] == x["generated"] + int(x["stop"])
                    assert x["selection"] == ("verify" if mode == "verify" else "graph")
            assert [x.get("reused") for x in result] == [0,511,512,0,1024,0,0,1027,0,0,None,0,0,0]
            assert result[10]["error"] == "context" and result[11]["hex"]
        # Interleave full calls and continuations. Same measured text and budget.
        experiments = [(b"A"*1024,a), (b"A"*1056,a), (b"A"*1056,"")] * 8
        runs = run(binary, "--cpu-check", model, "1", experiments)
        saved, full = runs[4::3], runs[5::3]
        assert all(x["reused"] == 1031 and not y["reused"] and x["hex"] == y["hex"] for x,y in zip(saved,full))
        print("Private prefix, context recovery and greedy parity passed. Synthetic CPU median seconds",
              {k:statistics.median(r["seconds"] for r in v) for k,v in (("continuation",saved),("full",full))})


if __name__ == "__main__":
    main()
