#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Read RC20 field reports offline. Export only verified, bounded aggregate fields."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/path) for path in ("benchmarks","tools","benchmarks/fieldkit","benchmarks/qwen")]
import rc19_report
from rc17_report import MAX_BYTES, MODELS, STATUSES, check, invalid_number, milliseconds, unique
from sustained import HISTORY, SAMPLES, distribution, wins
from tiles import select

SOURCE = "b7ed1ee0955ea5562c660885d72b4d92b07169b3"


def integer(n,maximum):
    check(type(n) is int and 0<=n<=maximum)
    return n


def digest(s):
    check(isinstance(s,str) and re.fullmatch("[0-9a-f]{64}",s))
    return s


def times(arm,key,rows=None):
    info = arm[key]
    check(integer(info["n"],SAMPLES)==SAMPLES)
    if rows is not None:
        check(len(rows)==SAMPLES and info==distribution(milliseconds(r[key]) for r in rows))
    return {k:milliseconds(info[k]) for k in ("early","late","median","p95")}


def followups(m,ok):
    cases = m["cases"]
    check(m["parity"] is True and m["budget"]==192 and m["measuredPerArm"]==SAMPLES)
    check(len(cases)==6)
    result = []
    for i,c in enumerate(cases):
        size,edited = HISTORY[i//2],bool(i%2)
        check(c["target"]==size and c["edited"] is edited and c["parity"] is True)
        a,b = c["full"],c["scoped"]
        for key in ("initialSha256","inputSha256","outputSha256"):
            check(digest(a[key])==digest(b[key]))
        check(integer(a["history"],4096)==b["history"] and integer(a["generated"],192)==b["generated"])
        check(a["hits"]==0 and a["reused"]["p95"]==0)
        hits = integer(b["hits"],SAMPLES)
        check((not edited or hits==b["reused"]["p95"]==0) and (not ok or edited or hits==SAMPLES))
        summary = {k:{t:times(c[k],t) for t in ("firstMs","callMs")} for k in ("full","scoped")}
        eligible = (not edited and hits==SAMPLES and abs(a["history"]-size)<=8 and a["generated"]==192
                    and wins(a,b,"callMs",("callMs","firstMs")))
        check(c["eligible"] is eligible)
        result.append(dict(history=a["history"],generated=a["generated"],edited=edited,
                           hits=hits,eligible=eligible,**summary))
    return result


def native(m,ok):
    if "arms" not in m:
        check(not ok and m["placement"]["gpu_cpu_matrices"]>0)
        return dict(mixed=True)
    profiles = [(0,False)] + [(w,g) for g in (False,True) for w in (2,4,8)]
    check(m["measuredPerArm"]==SAMPLES and m["generated"]==32)
    result = []
    for (width,graph),arm in zip(profiles,m["arms"],strict=True):
        check(arm["width"]==width and arm["graphs"] is graph and len(arm["samples"])==2)
        samples = []
        for r in arm["samples"]:
            digest(r["idsSha256"])
            check(r["stable"] is True and type(r["confirmed"]) is bool)
            check(r["confirmed"] or not ok)
            if r["confirmed"]:
                check(not r["graphFailures"] and bool(integer(r["graphRuns"],2**32))==graph)
            samples.append(dict(inputCount=integer(r["inputCount"],480),confirmed=r["confirmed"],
                                firstMs=times(r,"firstMs"),wallMs=times(r,"wallMs")))
        result.append(dict(width=width,graphs=graph,samples=samples))
    choices = select(m["arms"])
    check(choices==m["choices"] and all(c["parity"] for c in choices))
    return dict(choices=choices,arms=result)


def templates(m,ok):
    report=m["templates"]
    if report["verified"] is False:
        check(not ok and report["eligible"] is False)
        return dict(verified=False)
    check(report["verified"] is True)
    digest(report["modelSha256"])
    digest(report["backendSha256"])
    arms=report["arms"]
    result={}
    clean=True
    for name in ("split","compact"):
        arm=arms[name]
        rows=arm["rows"]
        durations=times(arm,"elapsedMs",rows)
        for r in rows:
            check(type(r["valid"]) is bool and type(r["correct"]) is bool and (r["valid"] or not r["correct"]))
            if r["state"]=="sse":
                check(0<=milliseconds(r["firstEventMs"],zero=True)<=milliseconds(r["firstContentMs"])<=milliseconds(r["requestMs"]))
                check(type(r["stages"]["reused"]) is bool)
            clean &= r["correct"] and r["state"]=="sse" and not r["reasoningObserved"]
        valid=sum(r["valid"] for r in rows)
        correct=sum(r["correct"] for r in rows)
        check(arm["valid"]==valid and arm["correct"]==correct and (not ok or correct==SAMPLES and m["npuClient"]=="active"))
        result[name]=dict(correct=correct,valid=valid,elapsedMs=durations,
                          reused=sum(r["state"]=="sse" and r["stages"]["reused"] for r in rows))
    check(report["eligible"] is (clean and wins(arms["split"],arms["compact"],"elapsedMs",("elapsedMs",))))
    return dict(verified=True,eligible=report["eligible"],arms=result)


def schedule(m,ok,*,qualified=True):
    arms=m["arms"]
    result={}
    signatures=set()
    active=quality=True
    check(m["cpuAuthoritative"] is True and m["measuredPerArm"]==SAMPLES)
    for name in ("chat","serial","parallel","staggered"):
        arm=arms[name]
        rows=arm["rows"]
        result[name]={k:times(arm,k,rows) for k in ("chatMs","firstMs","batchMs")}
        if name!="chat":
            result[name]["documentMs"]=times(arm,"documentMs",rows)
        for r in rows:
            check(r["mode"]==name and r["firstMs"]<=r["chatMs"]<=r["batchMs"])
            signatures.add(tuple(digest(r[key]) for key in ("inputSha256","outputSha256","intentSha256"))
                           +(integer(r["generated"],192),))
            active &= r["clients"]["gpu"] in ("active","cycles")
            if name!="chat":
                check(type(r["correct"]) is bool and (not r["correct"] or r["formatValid"] is True))
                quality &= r["correct"]
                active &= r["clients"]["npu"]=="active"
                check(0<=milliseconds(r["overlapMs"],zero=True)<=min(r["documentMs"],r["chatMs"]))
                check(name!="staggered" or milliseconds(r["submittedMs"])>=r["firstMs"])
    check(len(signatures)==1 and m["parity"] is True and m["quality"] is quality
          and m["clientActivity"] is active and (not ok or active and quality))
    eligible=[name for name in ("parallel","staggered") if qualified and quality and active
              and all(r["overlapMs"]>0 for r in arms[name]["rows"])
              and wins(arms["serial"],arms[name],"batchMs",("chatMs","firstMs"))
              and all(arms[name][k]["p95"]<=1.05*arms["chat"][k]["p95"] for k in ("chatMs","firstMs"))]
    check(eligible==m["eligible"])
    return dict(clientActivity=active,quality=quality,eligible=eligible,arms=result)


def summarize(raw):
    check(len(raw)<=MAX_BYTES)
    doc=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_number)
    check(doc["schema"]=="stratotensor.fieldkit.v1" and doc["commit"]==SOURCE and doc["selfTest"] is False)
    if doc["sustained"] is False:
        check(doc["repeats"]==3)
        return rc19_report._summarize(raw,SOURCE)
    check(doc["sustained"] is True and doc["acceleratorsOnly"] is True and doc["diagnostic"] is False
          and doc["repeats"]==SAMPLES and doc["architecture"]=="gfx1151" and doc["device"]==0)
    rows=doc["results"]
    check(3<=len(rows)<=6)
    counts={k:sum(r["status"]==k for r in rows) for k in STATUSES}
    check(counts==doc["counts"] and all(type(v) is int for v in doc["counts"].values())
          and sum(counts.values())==len(rows) and not counts["failed"])
    check(type(doc["exitCode"]) is int and (doc["status"],doc["exitCode"])==
          (("ok",0) if counts["ok"]==len(rows) else ("partial",2)))
    names=[r["model"] for r in rows if r["kind"]=="gpu-followup"]
    check(names==[None] or names and len(names)==len(set(names)) and all(n in MODELS for n in names))
    expected=[("npu",None)]
    for name in names:
        if name==MODELS[0]:
            expected.append(("gpu",name))
        expected.extend([("gpu-followup",name),("gpu-npu",name)])
    result=[]
    for (kind,name),r in zip(expected,rows,strict=True):
        check((kind,name)==(r["kind"],r["model"]) and isinstance(r["metrics"],dict))
        entry=dict(kind=kind,model=name,status=r["status"])
        if r["status"]!="skipped":
            check(name is not None or kind=="npu")
            reader={"npu":templates,"gpu":native,"gpu-followup":followups,"gpu-npu":schedule}[kind]
            entry["summary"]=reader(r["metrics"],r["status"]=="ok")
        result.append(entry)
    return dict(commit=SOURCE,sourceSha256=hashlib.sha256(raw).hexdigest(),
                counts=counts,sustained=True,models=result)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report",type=Path)
    try:
        with cli.parse_args().report.open("rb") as source:
            print(json.dumps(summarize(source.read(MAX_BYTES+1)),indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,LookupError,AttributeError,ArithmeticError,RecursionError):
        sys.exit("Expected a consistent RC20 field report with exit code 0 or 2.")
