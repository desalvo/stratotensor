#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Read an RC21 field report offline against a separately verified Studio COMMIT."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc20_report as old
from rc20_report import MODELS, MAX_BYTES, SAMPLES, STATUSES, digest, check, integer, times, wins
import sustained as s
import tiles
import paired35

SOURCE = "3579e3cb4647560b12ffd379692047bbb620337f"


def paired(m,ok):
    check(m["threads"]==8 and m["budget"]==192 and m["layers"]==41 and m["tile"]==512)
    check(m["measuredPerArm"]==SAMPLES and 0<integer(m["capMiB"],40960))
    check(integer(m["inputCount"],4096-192)>0)
    digest(m["inputSha256"])
    check([r["profile"] for r in m["starts"]]==["ggml","llama","llama","ggml"])
    for r in m["starts"]:
        check(0<old.milliseconds(r["modelMiB"])<=m["capMiB"])
        old.milliseconds(r["startupMs"])
    a,b=(m["arms"][k] for k in ("ggml","llama"))
    check(m["parity"] is True and digest(a["outputSha256"])==digest(b["outputSha256"]))
    check(len(m["proof"])==2*SAMPLES+4)
    signatures={(digest(r["outputSha256"]),integer(r["decisions"],192),r["stop"]) for r in m["proof"]}
    check(len(signatures)==1 and next(iter(signatures))[0]==a["outputSha256"])
    check(m["complete"] is ok and ok==((a["outputSha256"],192,"length") in signatures))
    check(m["firstSignal"]=="worker-event-vs-sse-token")
    for arm in (a,b):
        for r in arm["rows"]:
            check(0<r["firstMs"]<=r["callMs"] and 0<r["prefillMs"]<=r["callMs"]+5)
            check(r["prefillMs"]+r["decodeMs"]<=r["callMs"]+5)
            check(abs(r["decodeMs"]*r["decodeTPS"]-1000*(next(iter(signatures))[1]-1))<.001)
    result={k:{field:times(m["arms"][k],field,m["arms"][k]["rows"]) for field in paired35.FIELDS}
            for k in ("ggml","llama")}
    check(m["eligible"] is (ok and wins(a,b,"callMs",("callMs","firstMs"))))
    return dict(eligible=m["eligible"],arms=result)


def native(m,ok):
    if "arms" not in m:
        return old.native(m,ok)
    check(m["measuredPerArm"]==20 and m["generated"]==32)
    rows=[]
    for arm,profile in zip(m["arms"],tiles.profiles(),strict=True):
        check(tuple(arm[k] for k in ("width","graphs","capacity","specialized"))==profile)
        check(len(arm["samples"])==2 and arm["placement"]["gpu_cpu_matrices"]==0)
        samples=[]
        for r in arm["samples"]:
            digest(r["idsSha256"])
            check(r["stable"] is True and type(r["confirmed"]) is bool and (r["confirmed"] or not ok))
            check(len(r["orderEvidence"])==2)
            for o in r["orderEvidence"]:
                check(o["capacity"]==profile[2] and integer(o["entries"],profile[2])<=profile[2])
                check(integer(o["tailFull"],2**31)<=integer(o["full"],2**31)<=integer(o["direct"],2**31))
                check(not r["confirmed"] or not o["full"])
                check(not r["confirmed"] or bool(integer(o["specialized"],2**31))==profile[3])
                old.milliseconds(o["firstCallMs"])
            if r["confirmed"]:
                check(not r["graphFailures"] and bool(integer(r["graphRuns"],2**32))==profile[1])
            samples.append(dict(inputCount=integer(r["inputCount"],480),confirmed=r["confirmed"],
                                full=sum(o["full"] for o in r["orderEvidence"]),
                                firstMs=times(r,"firstMs"),wallMs=times(r,"wallMs")))
        rows.append(dict(width=profile[0],graphs=profile[1],capacity=profile[2],specialized=profile[3],samples=samples))
    choices=tiles.select(m["arms"])
    check(choices==m["choices"] and all(c["parity"] for c in choices))
    return dict(choices=choices,arms=rows)


def history(m,ok):
    check(m["aligned"] is True and m["parity"] is True and m["budget"]==192 and m["measuredPerArm"]==20)
    check(len(m["cases"])==6 and len(m["checks"])==4)
    for n,c in zip((*s.HISTORY,None),m["checks"],strict=True):
        check(c["target"]==n and c["changedScopeReused"]==0)
        check(integer(c["history"],4096)>0 and integer(c["reused"],4096)<c["history"] and c["reused"]%512==0)
        check(not ok or c["history"]<=512 or c["reused"]>0)
        check(all(c[k] is None for k in ("coldRepeat","aligned","scopeChange")))
    result=[]
    for i,c in enumerate(m["cases"]):
        n=s.HISTORY[i//2]
        edited=bool(i%2)
        check(c["target"]==n and c["edited"] is edited and c["parity"] is True)
        check(c["firstDifferences"]==[None]*(2*SAMPLES+2) and c["firstMismatch"] is None)
        a,b=c["full"],c["scoped"]
        for k in ("inputSha256","outputSha256","initialSha256"):
            check(digest(a[k])==digest(b[k]))
        check(a["history"]==b["history"] and abs(integer(a["history"],4096)-n)<=8)
        check(a["generated"]==b["generated"] and integer(a["generated"],192)>0)
        check(a["hits"]==0 and a["reused"]["p95"]==0)
        hits=integer(b["hits"],SAMPLES)
        if edited or n<=512:
            check(hits==0 and b["reused"]["p95"]==0)
        elif ok:
            check(hits==SAMPLES)
        for k in ("median","early","late","p95"):
            reuse=b["reused"][k]
            # Medians of even samples may be half a tile. Nearest-rank
            # percentiles always correspond to an actual observation.
            check(type(reuse) in (float,int) and 0<=reuse<a["history"] and reuse%(512 if k=="p95" else 256)==0)
        if hits==SAMPLES:
            check(b["reused"]["median"]>0)
            if m["exactAppendOnly"]:
                check(integer(b["restoredBytes"],128*1024**2)>0)
        clean=all(integer(arm["checkpointFailures"],SAMPLES)==0 for arm in (a,b))
        check(clean or not ok)
        timing={k:{t:times(c[k],t) for t in ("firstMs","callMs")} for k in ("full","scoped")}
        eligible=clean and not edited and hits==20 and a["generated"]==192 and wins(a,b,"callMs",("callMs","firstMs"))
        check(c["eligible"] is eligible)
        result.append(dict(history=n,edited=edited,hits=hits,eligible=eligible,**timing))
    return result


def labels(m,ok):
    report=m["templates"]
    if report["verified"] is False:
        check(not ok and report["eligible"] is False)
        return dict(verified=False)
    check(report["verified"] is True)
    digest(report["modelSha256"])
    digest(report["backendSha256"])
    if report["templateSha256"] is not None:
        digest(report["templateSha256"])
    arms=report["arms"]
    check(set(arms)==set(s.VARIANTS) | ({"grammar"} if report["grammarAdvertised"] else set()))
    result={}
    for mode,a in arms.items():
        rows=a["rows"]
        durations=times(a,"elapsedMs",rows)
        for i,r in enumerate(rows):
            expected=int(s.document(i,mode)[1])
            check(r["case"]==i and r["expectedDigit"]==expected and r["category"]==s.LABELS[i%2])
            check(r["digit"] is None or integer(r["digit"],2)>0)
            check(r["valid"] is (r["digit"] is not None) and r["correct"] is (r["digit"]==expected))
        valid=sum(r["valid"] for r in rows)
        correct=sum(r["correct"] for r in rows)
        digits=[sum(r["digit"]==v for r in rows) for v in (1,2)]
        check(a["valid"]==valid and a["correct"]==correct and a["digits"]==digits)
        result[mode]=dict(valid=valid,correct=correct,digits=digits,elapsedMs=durations)
    winner=s.candidate(arms)
    check(report["selected"]==winner and (not ok or winner and report["templateSha256"] and m["npuClient"]=="active"))
    eligible=(m["npuClient"]=="active" and report["templateSha256"] is not None and winner is not None and winner!="split"
              and arms["split"]["correct"]==20 and wins(arms["split"],arms[winner],"elapsedMs",("elapsedMs",)))
    check(report["eligible"] is eligible)
    return dict(verified=True,selected=winner,arms=result,eligible=eligible)


def schedule(m,ok,winner):
    qualified=m["qualifiedTemplate"]
    check(type(qualified) is bool and (qualified or not ok))
    if qualified:
        check(winner is not None and m["classification"]==winner)
    for mode in ("serial","parallel","staggered"):
        for i,r in enumerate(m["arms"][mode]["rows"],SAMPLES):
            check(r["case"]==i and r["correct"] is (r["digit"]==int(s.document(i,"split")[1])))
            check(not qualified or r["fallback"] is False)
    result=old.schedule(m,ok,qualified=qualified)
    selected=s.schedule_choice(m["arms"],result["eligible"])
    check(m["selected"]==selected)
    return dict(result,selected=selected)


def summarize(raw,source=SOURCE):
    check(len(raw)<=MAX_BYTES and re.fullmatch("[0-9a-f]{40}",source) and source!=old.SOURCE)
    doc=json.loads(raw,object_pairs_hook=old.unique,parse_constant=old.invalid_number)
    check(doc["schema"]=="stratotensor.fieldkit.v1" and doc["commit"]==source and doc["selfTest"] is False)
    if doc["sustained"] is False:
        check(doc["repeats"]==3)
        return old.rc19_report._summarize(raw,source)
    check(doc["sustained"] is True and doc["acceleratorsOnly"] is True and doc["diagnostic"] is False
          and doc["repeats"]==SAMPLES and doc["architecture"]=="gfx1151" and doc["device"]==0)
    rows=doc["results"]
    counts={k:sum(r["status"]==k for r in rows) for k in STATUSES}
    check(counts==doc["counts"] and all(type(v) is int for v in doc["counts"].values())
          and sum(counts.values())==len(rows) and not counts["failed"] and type(doc["exitCode"]) is int)
    check((doc["status"],doc["exitCode"])==(("ok",0) if counts["ok"]==len(rows) else ("partial",2)))
    names=[r["model"] for r in rows if r["kind"]=="gpu-followup"]
    check(names==[None] or names and len(names)==len(set(names)) and all(n in MODELS for n in names))
    expected=[("npu",None)]
    for name in names:
        if name:
            expected.append(("gpu" if name==MODELS[0] else "gpu-paired",name))
        expected.extend([("gpu-followup",name),("gpu-npu",name)])
    result=[]
    winner=None
    for (kind,name),r in zip(expected,rows,strict=True):
        check((kind,name)==(r["kind"],r["model"]))
        entry=dict(kind=kind,model=name,status=r["status"])
        if r["status"]!="skipped":
            check(name is not None or kind=="npu")
            m,ok=r["metrics"],r["status"]=="ok"
            if kind=="gpu-npu":
                entry["summary"]=schedule(m,ok,winner)
            else:
                fn={"npu":labels,"gpu":native,"gpu-followup":history,"gpu-paired":paired}[kind]
                entry["summary"]=fn(m,ok)
                if kind=="npu" and ok:
                    winner=entry["summary"].get("selected")
        result.append(entry)
    return dict(commit=source,sourceSha256=hashlib.sha256(raw).hexdigest(),
                counts=counts,sustained=True,models=result)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report",type=Path)
    cli.add_argument("--source",choices=(SOURCE,),default=SOURCE,
                     help="Cross-check the installed Studio COMMIT against the verified RC21 build")
    args=cli.parse_args()
    try:
        with args.report.open("rb") as f:
            print(json.dumps(summarize(f.read(MAX_BYTES+1),args.source),indent=2,allow_nan=False))
    except (ValueError,TypeError,LookupError,AttributeError,ArithmeticError,OSError,RecursionError):
        sys.exit("Expected a consistent RC21 report from the specified build with exit 0 or 2.")
