#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Verify an Early.97 report offline and export aggregates only."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc18_report as previous
from rc18_report import check, positive

SOURCE = "e3fac6882a2ccb2aff0706bf91b558354e4957c7"


def digits(data):
    check(data["control"]=="compact-json" and data["candidate"]=="two-digits")
    result = previous.extraction(data,digits=True)
    for trial,key in ((True,"candidateCorrect"),(False,"controlCorrect")):
        total = sum(row["state"]=="correct" and row["compact"] is trial for row in data["rows"])
        check(type(data[key]) is int and data[key]==total)
        result[key] = total
    result["digitsFaster"] = result.pop("compactFaster")
    return result


def prefill(metrics):
    probe = metrics["pairedPrefill"]
    arms = probe["arms"]
    check(len(arms)==3 and len(metrics["samples"])==2)
    for i,arm in enumerate(arms):
        check(arm["paired"] is True and arm["pairedPrefill"] is (i==1))
        check(arm["placement"]==arms[0]["placement"] and len(arm["samples"])==2)
        check(arm["placement"]["gpu_cpu_matrices"]==0)
        for t,s in enumerate(arm["samples"]):
            check(s["idsSha256"]==metrics["samples"][t]["idsSha256"])
            for key in ("medianDecodeTps","medianWallSeconds","medianFirstSeconds"):
                positive(s[key])
            for key in ("minPaired","minFused","minPrefillFused","minPairedPrefill","maxPairedPrefill"):
                check(type(s[key]) is int)
            check(0<s["minPaired"]<=s["minFused"] and s["minPrefillFused"]>0)
            check(0<=s["minPairedPrefill"]<=s["maxPairedPrefill"])
            check(s["minPairedPrefill"]<=s["minPrefillFused"])
            check(s["minPairedPrefill"]>0 if i==1 else s["maxPairedPrefill"]==0)
    benefit = True
    improvements = []
    for left,run,right in zip(*(arm["samples"] for arm in arms),strict=True):
        for key in ("medianDecodeTps","medianWallSeconds","medianFirstSeconds"):
            check(max(left[key],right[key])<=1.1*min(left[key],right[key]))
        best = min(left["medianFirstSeconds"],right["medianFirstSeconds"])
        improvements.append(1-run["medianFirstSeconds"]/best)
        benefit &= all(run["medianFirstSeconds"]<=.95*c["medianFirstSeconds"]
                       and run["medianWallSeconds"]<c["medianWallSeconds"]
                       and run["medianDecodeTps"]>=.95*c["medianDecodeTps"] for c in (left,right))
    check(probe["verdict"]==("observed-benefit" if benefit else "keep-original"))
    return dict(observedBenefit=benefit,minimumFirstTokenReductionPct=round(100*min(improvements),2))


def summarize(raw):
    return _summarize(raw,SOURCE)


def _summarize(raw,source):
    doc,out = previous._summarize(raw,source)
    for row in doc["results"]:
        if row["status"]=="skipped":
            continue
        metrics = row["metrics"]
        if row["kind"]=="npu" and doc["diagnostic"]:
            out["digitExtraction"] = digits(metrics["digitExtraction"])
            if row["status"]=="ok":
                check(out["extraction"]["correct"]==out["digitExtraction"]["correct"]==8)
        if row["kind"]=="gpu" and row["model"]==previous.prior.MODELS[0]:
            result, = [v for v in out["models"] if v["kind"]=="gpu"]
            if row["status"]=="ok":
                for arm in metrics["pairedFFN"]["arms"]:
                    check(arm["pairedPrefill"] is False)
                    check(all(s["maxPairedPrefill"]==0 for s in arm["samples"]))
                result["pairedPrefill"] = prefill(metrics)
            else:
                result["pairedPrefill"] = dict(observedBenefit=None)
    return out


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report",type=Path)
    try:
        with cli.parse_args().report.open("rb") as source:
            print(json.dumps(summarize(source.read(previous.prior.MAX_BYTES+1)),indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,LookupError,AttributeError,ArithmeticError,RecursionError):
        sys.exit("Expected a consistent RC19 field report with exit code 0 or 2.")
