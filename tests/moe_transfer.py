# SPDX-License-Identifier: EUPL-1.2
"""Bounded bilingual CPU transfer and decoder comparison. Uses only repository documents."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import moe_pretrain as model


def run(*args):
    raw=subprocess.check_output([sys.executable,"-IB",str(ROOT/"tools/moe_pretrain.py"),*args],
                                text=True,timeout=240)
    return [json.loads(row) for row in raw.splitlines()]


def benchmark(state, prompt):
    # Alternate reference and cached generation. Omit one warm-up per mode.
    samples=[[],[]]
    reference=None
    for i in range(8):
        for cached in (i%2,1-i%2):
            start=time.perf_counter()
            result=model.generate(state,prompt,80,cached=cached)
            seconds=time.perf_counter()-start
            if reference is None:
                reference=result
            if reference!=result:
                raise ValueError("cached generation diverged")
            if i:
                samples[cached].append(seconds)
    return dict(prompt=prompt,referenceBytesPerSecond=80/statistics.median(samples[0]),
                cachedBytesPerSecond=80/statistics.median(samples[1]),sameDecodedText=True)


def experiment(work):
    docs=ROOT/"docs"
    training=work/"train.txt"
    training.write_bytes(b"".join((docs/(name+".md")).read_bytes() for name in
        ("accounts","personal-memory","recovery","rag","workspaces","knowledge-index","decoder")))
    evaluation=[docs/"it/README.md",docs/"architecture.md"]
    base=work/"base.npz"
    records={}
    for name,source in (("base",training),("continued",training),("adapted",docs/"accelerators.md")):
        path=work/(name+".npz")
        options=["--context","96","--steps","350"] if name=="base" else [
            "--base",base,"--steps","125","--lr","0.0008"]
        rows=run(path,"--train",source,"--accumulate","4",*options)
        metrics=run(path,"--evaluate",*evaluation)[0]
        if not all(sum(layer)==2*doc["targetBytes"] for doc in metrics["documents"] for layer in doc["routes"]):
            raise ValueError("incomplete external expert assignments")
        state=model.load(path)
        records[name]=dict(training=rows[0],last=rows[-1],evaluation=metrics,
                           decode=[benchmark(state,p) for p in ("Il server ","Model training ")])
    return records


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(experiment(Path(tmp)),allow_nan=False,indent=2))
