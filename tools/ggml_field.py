# SPDX-License-Identifier: EUPL-1.2
"""Paired offline measurements. No user messages or generated IDs in the report."""
from contextlib import closing
import hashlib
import json
import math
import re
from statistics import median
import subprocess
import sys
import time

import benchmark_cases
import device_memory
import gpu_plugins
from qwen_download import LARGE, installed_bytes
from reference_service import HipBenchmarkError
from studio_bundled import Bundled, HIP_BINARY
from studio_ggml import Direct

TARGET=("hip","gfx1151",0)
DENSE="Qwen3-4B-Q4_K_M"
MOE="Qwen4-35B-A3B-Q4_K_M"
WORK=("long","analysis","count")
# One discarded warm call per task per worker, then three measured calls.
PROFILES=("llama512","graph512","vector512","vector1024","graph1024","llama1024")
ROUNDS=(PROFILES,PROFILES[::-1])
REPEATS=3


class Reference(Bundled):
    # The stock native completion route accepts exact token arrays. Avoid
    # applying a second template or reasoning policy to the same input.
    path=""


def valid_ids(ids,limit):
    return (isinstance(ids,list) and 0<len(ids)<=limit and
            all(type(t) is int and 0<=t<2**31 for t in ids))


def digest(ids):
    return hashlib.sha256(json.dumps(ids,separators=(",",":")).encode("ascii")).hexdigest()


def sample(inputs,outputs,stop,budget,elapsed,first,decode):
    # Counts include the terminal decision on both sides.
    if (not valid_ids(inputs,4096-budget) or not valid_ids(outputs,budget)
            or stop not in ("eos","length") or (stop=="length" and len(outputs)!=budget)
            or any(type(t) not in (int,float) or not math.isfinite(t) or t<0
                   for t in (elapsed,first,decode)) or elapsed<=0 or not 0<first<=elapsed*1000+5
            or first+decode>elapsed*1000+5 or (len(outputs)>1 and not decode)):
        raise ValueError("invalid generation evidence")
    return dict(prompt=digest(inputs),output=digest(outputs),stop=stop,
                promptTokens=len(inputs),decisions=len(outputs),callMs=elapsed*1000,
                firstMs=first,decodeTPS=(len(outputs)-1)*1000/decode if decode else 0)


def reference(engine,inputs,budget):
    if not valid_ids(inputs,4096-budget):
        raise ValueError("invalid reference input")
    start=time.perf_counter()
    r=engine.request("/completion",dict(prompt=inputs,n_predict=budget,temperature=0,
                     repeat_penalty=1.0,cache_prompt=False,return_tokens=True,stream=False))
    elapsed=time.perf_counter()-start
    t=r["timings"]
    if (r["truncated"] is not False or r["stop"] is not True or t["cache_n"]!=0 or
            t["prompt_n"]!=len(inputs) or r["tokens_evaluated"]!=len(inputs) or
            t["predicted_n"]!=len(r["tokens"]) or r["tokens_predicted"]!=len(r["tokens"])):
        raise ValueError("unmatched reference workload")
    stop={"limit":"length","eos":"eos"}[r["stop_type"]]
    return sample(inputs,r["tokens"],stop,budget,elapsed,t["prompt_ms"],t["predicted_ms"])


def direct(engine,task):
    messages,budget=benchmark_cases.task(task,None)
    start=time.perf_counter()
    result=engine.complete(engine.name,engine.backend,messages,budget)
    elapsed=time.perf_counter()-start
    inputs,outputs=engine.audit_ids
    info=engine.timings
    if (result["reused_tokens"] or len(inputs)!=result["prompt_tokens"] or
            len(outputs)!=info["ggmlDecisions"] or info["ggmlReset"]):
        raise ValueError("unmatched direct workload")
    first=info["firstMs"]
    row=sample(inputs,outputs,result["finish_reason"],budget,elapsed,first,result["seconds"]*1000-first)
    row.update(prefillBlocks=info["ggmlBlocks"],vectorDispatched=info["ggmlVector"])
    return inputs,row


def summarize(rows,proof,layers):
    order=[(i,p,w,j) for i,profiles in enumerate(ROUNDS) for p in profiles
           for w in WORK for j in range(REPEATS+1)]
    if [(r["round"],r["profile"],r["workload"],r["trial"]) for r in rows]!=order:
        return "missing-samples",{}
    result={}
    matched=True
    for w in WORK:
        base=proof[w]
        metrics={}
        for p in PROFILES:
            group=[r for r in rows if r["workload"]==w and r["profile"]==p]
            expected=1024 if p.endswith("1024") else 512
            if any(r["layers"]!=layers or abs(r["modelMiB"]-base["modelMiB"])>.05
                   or r["tile"]!=expected or (not p.startswith("llama") and
                       (r["vectorDispatched"] is not p.startswith("vector") or
                        r["prefillBlocks"]!=(r["promptTokens"]+expected-1)//expected)) for r in group):
                metrics[p]=dict(status="placement-or-path")
                matched=False
                continue
            if any(r[k]!=base[k] for r in group for k in ("prompt","output","stop","promptTokens","decisions")):
                metrics[p]=dict(status="different-tokens")
                matched=False
                continue
            warm=[r for r in group if r["trial"]]
            metrics[p]=dict(status="matched",samples=len(warm),
                callMs=median(r["callMs"] for r in warm),firstMs=median(r["firstMs"] for r in warm),
                decodeTPS=median(r["decodeTPS"] for r in warm),
                roundMs=[median(r["callMs"] for r in warm if r["round"]==i) for i in range(2)])
        for p in PROFILES[1:-1]:
            candidate=metrics[p]
            control=metrics["llama"+str(1024 if p.endswith("1024") else 512)]
            if candidate["status"]==control["status"]=="matched":
                candidate["rateRatio"]=control["callMs"]/candidate["callMs"]
                candidate["winsBothOrders"]=all(x<y for x,y in zip(candidate["roundMs"],control["roundMs"]))
                controls=[metrics["llama512"],metrics["llama1024"]]
                if all(c["status"]=="matched" for c in controls):
                    candidate["vsFastestStock"]=min(c["callMs"] for c in controls)/candidate["callMs"]
                    candidate["beatsBothReferences"]=all(
                        x<min(c["roundMs"][i] for c in controls) for i,x in enumerate(candidate["roundMs"]))
                scalar=metrics["graph"+p[6:]] if p.startswith("vector") else None
                if scalar and scalar["status"]=="matched":
                    candidate["vsSameTileScalar"]=scalar["callMs"]/candidate["callMs"]
                if p.endswith("1024"):
                    small=metrics[p[:-4]+"512"]
                    if small["status"]=="matched":
                        candidate["vsSameKernel512"]=small["callMs"]/candidate["callMs"]
        result[w]=metrics
    return ("matched" if matched else "partial"),result


def compare_workers(report,root,state):
    name=MOE if report["mode"]=="ggml-moe" else DENSE
    layers=41 if name==MOE else 37
    report.update(schema="studio-ggml-pair-1",model=name,kv="f16",flashRequested=True,
                  context=4096,clock="full local call",startup=[],proof={})
    stage="plugin"
    try:
        folders=gpu_plugins.discover(root)
        direct_dir=folders.get(("ggml",*TARGET[:2]))
        if (not direct_dir or folders.get(("llamacpp",*TARGET[:2]))!=HIP_BINARY.parent
                or (name==MOE and not gpu_plugins.qwen4_capable(direct_dir))):
            raise HipBenchmarkError("binary")
        report["source"]=(root/"COMMIT").read_text().strip()
        if not re.fullmatch("[a-f0-9]{40}",report["source"]):
            raise ValueError("invalid source")
        stage="weights"
        payload=installed_bytes(state,name)
        report.update(memoryPolicy=device_memory.worker_policy(state,name==MOE),
                      parts=[sha for _,sha,_ in LARGE[name][1]])
        prompts={}
        for i,profiles in [(-1,("verify512",)),*enumerate(ROUNDS)]:
            for profile in profiles:
                stage=profile+"-load"
                print(name,i,profile,file=sys.stderr,flush=True)
                tile=1024 if profile.endswith("1024") else 512
                stock=profile.startswith("llama")
                args=(state,name,report["threads"])
                begin=time.perf_counter()
                if stock:
                    worker=Reference(*args,target=TARGET,payload=payload,audit_tile=tile)
                else:
                    worker=Direct(*args,target=TARGET,binary=direct_dir/"strato-ggml",
                                  digest=None,payload=payload,sampling="verify" if i<0 else "graph",
                                  audit=(tile,profile.startswith("vector")))
                with closing(worker) as engine:
                    if engine.layers!=layers or not math.isfinite(engine.buffer_mib) or engine.buffer_mib<=0:
                        raise HipBenchmarkError("placement")
                    report["startup"].append(dict(round=i,profile=profile,loadAndVerifyMs=(time.perf_counter()-begin)*1000))
                    for w in WORK:
                        stage=profile+"-"+w
                        budget=benchmark_cases.task(w,None)[1]
                        for j in range(1 if i<0 else REPEATS+1):
                            if stock:
                                row=reference(engine,prompts[w],budget)
                            else:
                                ids,row=direct(engine,w)
                                if i<0:
                                    prompts[w]=ids
                            row.update(round=i,profile=profile,trial=j,workload=w,tile=tile,
                                       layers=engine.layers,modelMiB=engine.buffer_mib)
                            if i<0:
                                report["proof"][w]=row
                            else:
                                report["rows"].append(row)
        stage="comparison"
        report["status"],report["observed"]=summarize(report["rows"],report["proof"],layers)
        if report["status"]=="matched":
            report["fasterOnEveryTaskAndOrder"]=[p for p in PROFILES[1:-1] if all(
                report["observed"][w][p]["beatsBothReferences"] for w in WORK)]
    except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError,subprocess.SubprocessError) as exc:
        report.update(stage=stage,error=str(exc) if isinstance(exc,HipBenchmarkError) else type(exc).__name__)
    return report
