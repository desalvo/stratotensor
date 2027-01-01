# SPDX-License-Identifier: EUPL-1.2
"""Compare warm full prefill and exact recurrent continuation on a public conversation."""
from contextlib import closing
import hashlib
import math
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import time

import ggml_field as g
import hip_field

ORDER = ("full", "append", "append", "full", "append", "full", "full", "append")
QUESTION = "Which record takes precedence? Give one reason in a single sentence."


def summarize(rows):
    if [r["mode"] for r in rows] != list(ORDER):
        return dict(status="incomplete")
    for step in ("initial","reply"):
        samples = [r[step] for r in rows]
        if len({(r["textSHA256"],r["prompt"],r["generated"],r["finish"]) for r in samples}) != 1:
            return dict(status="different-output",step=step)
        for r in samples:
            if any(type(r[k]) not in (int,float) or not math.isfinite(r[k]) or r[k]<=0
                   for k in ("firstMs","callMs")) or r["firstMs"] > r["callMs"]+1:
                return dict(status="invalid-clock")
    for r in rows:
        a,b = r["initial"],r["reply"]
        expected = a["prompt"]+a["generated"]-int(a["finish"]=="length")
        if a.get("canonical"):
            expected = (a["prompt"]-1)//512*512
            if not expected:
                return dict(status="prefix-miss")
        if a["reused"] or b["reused"]>=b["prompt"] or (r["mode"]=="full" and b["reused"]):
            return dict(status="unexpected-reuse")
        if r["mode"]=="append" and b["reused"]!=expected:
            return dict(status="prefix-miss")
    def medians(mode):
        return {key:median(r["reply"][key] for r in rows if r["mode"]==mode)
                for key in ("firstMs","callMs","reused")}
    full,append = medians("full"),medians("append")
    return dict(status="matched",full=full,append=append,firstRatio=full["firstMs"]/append["firstMs"],
                callRatio=full["callMs"]/append["callMs"])


def measure(engine,rows):
    def generate(messages,scope):
        start = time.perf_counter()
        r = engine.complete(g.MOE,engine.backend,messages,64,scope=scope)
        elapsed = (time.perf_counter()-start)*1000
        if "\ufffd" in r["text"] or not r["text"].strip():
            raise ValueError("unusable text")
        return r["text"],dict(canonical=getattr(engine,"canonical",False),textSHA256=hashlib.sha256(r["text"].encode()).hexdigest(),
                               prompt=r["prompt_tokens"],generated=r["native_generated_tokens"],
                               finish=r["finish_reason"],reused=r["reused_tokens"],
                               firstMs=engine.timings["firstMs"],callMs=elapsed)
    messages,_ = g.benchmark_cases.task("long",None)
    for i,mode in enumerate(("full","append",*ORDER)):
        scope = f"{i+1:064x}"
        answer,a = generate(messages,scope)
        follow = [*messages,dict(role="assistant",content=answer),dict(role="user",content=QUESTION)]
        _,b = generate(follow,scope if mode=="append" else "")
        if i>=2:
            rows.append(dict(mode=mode,initial=a,reply=b))


def run(root,state):
    report = dict(schema="studio-moe-followup-1",stage="installation",status="incomplete",
                  model=g.MOE,device="hip:gfx1151:0",threads=8,tile=512,rows=[])
    try:
        report["source"] = (root/"COMMIT").read_text().strip()
        if not re.fullmatch("[0-9a-f]{40}",report["source"]):
            raise ValueError("build")
        folder = g.gpu_plugins.discover(root)[("ggml",*g.TARGET[:2])]
        if not g.gpu_plugins.qwen4_capable(folder) or hip_field.cpu_limit()<8:
            raise ValueError("profile")
        report["stage"]="worker"
        # This offline CLI owns its process. Never change service configuration.
        os.environ.update(STRATO_GGML_TILE="512",STRATO_GGML_VECTOR="0",STRATO_GGML_GREEDY="1",
                          STRATO_GGML_MOE_CONTINUE="1",STRATO_GGML_PREFIX="1")
        with hip_field.options(False,8,Path("/etc/sysconfig/stratotensor-studio"),ceiling=40960), \
                closing(g.Direct(state,g.MOE,8,target=g.TARGET,binary=folder/"strato-ggml",
                                 digest=None,payload=g.installed_bytes(state,g.MOE))) as engine:
            if not engine.continuation or engine.layers!=41 or engine.tile!=512:
                raise ValueError("missing capability")
            report.update(stage="conversation",layers=engine.layers)
            measure(engine,report["rows"])
            report.update(summarize(report["rows"]))
            report.pop("stage")
    except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError,subprocess.SubprocessError) as exc:
        report["error"]=type(exc).__name__
    return report
