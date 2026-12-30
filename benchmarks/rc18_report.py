#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Read an RC18 field kit report offline. No model loads, raw replies or system identifiers."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc17_report as prior
from rc17_report import check, milliseconds

SOURCE = "5164383a82416324675c21794bfcc6514ca8afdc"
KINDS = ("cpu-kernel","gpu-kernel","npu","cpu","gpu","cpu-gpu","gpu-npu","cpu-gpu-npu","gpu-npu-draft")


def positive(value):
    check(type(value) in (float,int) and math.isfinite(value) and value>0)
    return value


def matches(actual, expected):
    check(math.isclose(positive(actual),positive(expected),rel_tol=1e-8))


def extraction(e, *, digits=False):
    rows = e["rows"]
    check(len(rows)==8)
    for i,r in enumerate(rows):
        check(type(r["case"]) is int and r["case"]==i//4 and r["compact"] is (i%4 in (1,2)))
        invalid = ("format",) if digits and r["compact"] else ("json","schema")
        check(r["state"] in ("size","correct","wrong","empty",*invalid))
        if r["state"]!="empty":
            check(type(r["reused"]) is bool and r["transport"] in ("sse","json","fallback"))
            check(milliseconds(r["firstMs"],zero=True)<=milliseconds(r["requestMs"]))
    correct = sum(r["state"]=="correct" for r in rows)
    check(type(e["correct"]) is int and e["correct"]==correct)
    valid = correct==8 and all(r["reused"] and r["transport"]=="sse" and r["firstMs"]>0 for r in rows)
    check(e["comparable"] is valid)
    faster = False
    if valid:
        ratios = e["ratios"]
        check(len(ratios)==2)
        for i,pair in enumerate(ratios):
            for key,metric in (("firstRatio","firstMs"),("totalRatio","requestMs")):
                control,a,b,replay = [r[metric] for r in rows[4*i:4*i+4]]
                matches(pair[key],(a+b)/(control+replay))
        faster = all(p["firstRatio"]<=.95 and p["totalRatio"]<1 for p in ratios)
    check(e["faster"] is faster)
    return dict(correct=correct,trials=8,comparable=valid,compactFaster=faster)


def queue(q, devices):
    lanes = {"gpu","npu"} if devices==2 else {"cpu","gpu","npu"}
    check(q["outputParity"] is True and type(q["jobsPerBatch"]) is int and q["jobsPerBatch"]==2*devices)
    samples = q["samples"]
    check(len(samples)==3)
    confirmed = overlap = gain = True
    rates, costs = [], []
    for row in samples:
        a,b = row["serial"],row["scheduled"]
        for measurement in (a,b):
            wall = milliseconds(measurement["wallMs"])
            check(set(measurement["requestMs"])==lanes)
            check(all(milliseconds(t)<=wall for t in measurement["requestMs"].values()))
            check(type(measurement["peakRequests"]) is int and 1<=measurement["peakRequests"]<=devices)
            check(type(measurement["clientsConfirmed"]) is bool)
            confirmed &= measurement["clientsConfirmed"]
        check(a["peakRequests"]==1 and sum(a["requestMs"].values())<=a["wallMs"]+1e-6)
        overlap &= b["peakRequests"]==devices
        rate = a["wallMs"]/b["wallMs"]
        clean = sum(a["requestMs"].values())/b["wallMs"]
        cost = b["requestMs"]["gpu"]/a["requestMs"]["gpu"]
        for name,value in (("speedup",rate),("withoutGaps",clean),("gpuCost",cost)):
            matches(row[name],value)
        rates.append(rate)
        costs.append(cost)
        gain &= min(rate,clean)>=1.05 and cost<=1.10
    matches(q["medianSpeedup"],median(rates))
    eligible = overlap and confirmed and gain
    check(q["recommended"] is eligible and q["clientsConfirmed"] is confirmed and q["overlap"] is overlap)
    return dict(jobs=2*devices,medianSpeedup=round(median(rates),4),maxGpuCostPct=round(100*(max(costs)-1),2),
                overlap=overlap,clientsConfirmed=confirmed,recommended=eligible)


def paired(m):
    arms = m["pairedFFN"]["arms"]
    check(len(arms)==3 and all(a["paired"] is (i==1) for i,a in enumerate(arms)))
    for a in arms:
        check(len(a["samples"])==2 and a["placement"]==arms[0]["placement"])
        check(a["placement"]["gpu_cpu_matrices"]==0)
    check(len(m["samples"])==2)
    gains = []
    benefit = True
    for i,base in enumerate(m["samples"]):
        left,run,right = [a["samples"][i] for a in arms]
        check(re.fullmatch(r"[a-f0-9]{64}",base["idsSha256"]))
        check(all(s["idsSha256"]==base["idsSha256"] for s in (left,run,right)))
        for s in (left,run,right):
            for key in ("medianDecodeTps","medianWallSeconds","medianFirstSeconds"):
                positive(s[key])
            check(all(type(s[k]) is int for k in ("minPaired","minFused")))
            check(0<=s["minPaired"]<=s["minFused"] and s["minFused"]>0)
        check(left["minPaired"]==right["minPaired"]==0 and run["minPaired"]>0)
        for key in ("medianDecodeTps","medianWallSeconds"):
            check(max(left[key],right[key])<=1.1*min(left[key],right[key]))
        gains.append(run["medianDecodeTps"]/max(left["medianDecodeTps"],right["medianDecodeTps"]))
        benefit &= all(run["medianDecodeTps"]>=1.05*c["medianDecodeTps"]
                       and run["medianWallSeconds"]<c["medianWallSeconds"]
                       and run["medianFirstSeconds"]<=1.05*c["medianFirstSeconds"] for c in (left,right))
    check(m["pairedFFN"]["verdict"]==("observed-benefit" if benefit else "keep-original"))
    return dict(observedBenefit=benefit,minimumDecodeGainPct=round(100*(min(gains)-1),2))


def service(m):
    # Compare like-for-like host CPU intervals. Preserve missing data,
    # including a service restart, without inferring accelerator placement.
    controls=m["controlWindows"]
    probes=[r["deviceWindow"] for r in m["rows"]]
    check(len(controls)==2 and len(probes)==4)
    readings=[w["serviceCpuUs"] for w in controls+probes]
    check(all(v is None or type(v) is int and 0<=v<2**64 for v in readings))
    separated=None
    if None not in readings:
        separated=min(readings[2:])>max(readings[:2])
    check(m["activityEvidence"]["serviceCpuAboveControls"] is separated)
    confirmed=all(prior.active(r) for r in m["rows"])
    check(m["activityEvidence"]["clientActivityConfirmed"] is confirmed)
    return dict(validWindows=sum(v is not None for v in readings),serviceCpuAboveControls=separated,
                clientActivityConfirmed=confirmed)


def summarize(raw):
    return _summarize(raw,SOURCE)[1]


def _summarize(raw,source):
    check(len(raw)<=prior.MAX_BYTES)
    doc=json.loads(raw,object_pairs_hook=prior.unique,parse_constant=prior.invalid_number)
    check(doc["schema"]=="stratotensor.fieldkit.v1" and doc["commit"]==source and doc["selfTest"] is False)
    check(type(doc["diagnostic"]) is bool and type(doc["acceleratorsOnly"]) is bool)
    rows=doc["results"]
    check(1<=len(rows)<=512 and all(r["kind"] in KINDS and r["status"] in prior.STATUSES
                                  and isinstance(r["metrics"],dict) for r in rows))
    counts={s:sum(r["status"]==s for r in rows) for s in prior.STATUSES}
    check(doc["counts"]==counts and all(type(n) is int for n in doc["counts"].values()) and not counts["failed"])
    check(type(doc["exitCode"]) is int and (doc["status"],doc["exitCode"])==
          (("ok",0) if counts["ok"]==len(rows) else ("partial",2)))
    focus,diagnostic=doc["acceleratorsOnly"],doc["diagnostic"]
    check(not diagnostic or focus)
    prefix=["npu"] if focus else list(KINDS[:3])
    check([r["kind"] for r in rows[:len(prefix)]]==prefix and all(r["model"] is None for r in rows[:len(prefix)]))
    check(len({(r["kind"],r["model"]) for r in rows})==len(rows))
    rest=rows[len(prefix):]
    check(bool(rest))
    if diagnostic:
        check(len(rest)<=2 and all(r["kind"]=="gpu-npu-draft" and r["model"] in (*prior.MODELS,None) for r in rest))
    else:
        check(len(rest)%3==0)
        types=[]
        for i in range(0,len(rest),3):
            block=rest[i:i+3]
            kinds=tuple(r["kind"] for r in block)
            check(kinds==KINDS[6:] or (not focus and kinds==KINDS[3:6]))
            check(len({r["model"] for r in block})==1)
            types.append(kinds[0])
        check("gpu-npu" in types and (focus or "cpu" in types))
        check(types==sorted(types) and types.count("gpu-npu")<=2)
        if not focus:
            selected=[r["model"] for r in rest if r["kind"]=="cpu" and r["model"] in prior.MODELS]
            check([r["model"] for r in rest if r["kind"]=="gpu-npu"]==(selected or [None]))
    out=dict(commit=source,sourceSha256=hashlib.sha256(raw).hexdigest(),counts=counts,diagnostic=diagnostic,models=[])
    for r in rows:
        kind,m,name=r["kind"],r["metrics"],r["model"]
        if kind in KINDS[6:]:
            check(name in (*prior.MODELS,None))
        if r["status"]=="skipped":
            continue
        if kind=="npu" and diagnostic:
            out.update(backend=prior.backend(m),extraction=extraction(m["extraction"]))
        if kind in KINDS[6:]:
            check(name in prior.MODELS)
        if name not in prior.MODELS:
            continue
        item=dict(model=name,kind=kind,status=r["status"])
        if diagnostic:
            item.update(prior.model(m),service=service(m))
            item["cpuExact"]=sum(x["cpuRelevance"]["exact"] is True for x in m["rows"] if x["mode"]=="context")
        elif kind in ("gpu-npu","cpu-gpu-npu"):
            if "queue" not in m:
                check(r["status"]=="inconclusive")
                item["queue"]=None
            else:
                q=queue(m["queue"],2 if kind=="gpu-npu" else 3)
                check(r["status"]!="ok" or q["clientsConfirmed"] and q["overlap"])
                q["recommended"] &= r["status"]=="ok"
                item["queue"]=q
        elif kind=="gpu" and name==prior.MODELS[0]:
            if r["status"]=="ok":
                item["pairedFFN"]=paired(m)
            else:
                item["pairedFFN"]=dict(observedBenefit=None)
        else:
            continue
        out["models"].append(item)
    return doc,out


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report",type=Path)
    try:
        with cli.parse_args().report.open("rb") as source:
            print(json.dumps(summarize(source.read(prior.MAX_BYTES+1)),indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,LookupError,AttributeError,ArithmeticError,RecursionError):
        sys.exit("Expected a consistent RC18 field report with exit code 0 or 2.")
