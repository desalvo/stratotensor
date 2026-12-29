#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Summarize an RC17 --diagnose file offline without copying user text or process IDs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

SOURCE = "f0a0eb281a461adb5d6e74f08698cf245a061768"
MODELS = ("Qwen3-4B-Q4_K_M", "Qwen4-35B-A3B-Q4_K_M")
VISIBILITY = ("client-counter", "scope-unavailable", "format-unsupported",
              "device-without-drm-fields", "engine-unreported", "link-unavailable",
              "flm-no-client", "unresolved")
STATUSES = ("ok", "skipped", "failed", "inconclusive")
MAX_BYTES = 4 * 1024 * 1024


def check(ok):
    if not ok:
        raise ValueError("invalid or inconsistent diagnostic")


def invalid_number(_):
    raise ValueError("nonfinite number")


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def milliseconds(value, *, zero=False):
    check(type(value) in (float, int) and math.isfinite(value) and
          (0 <= value if zero else 0 < value) and value <= 86400000)
    return value


def active(row):
    counters = row.get("clientCounters") or {}
    return counters.get("gpu") in ("active", "cycles") and counters.get("npu") == "active"


def draft(rows, control, generated):
    check(len(rows) == 2)
    for row in rows:
        check(all(type(row[k]) is int for k in ("accepted", "proposed", "targetRuns")))
        check(row["targetRuns"] == 1 and 0 <= row["accepted"] <= min(row["proposed"], generated))
    times = [milliseconds(r["totalMs"]) for r in rows]
    faster = all(r["accepted"] > 0 and t < .98 * min(control) for r, t in zip(rows, times))
    clients = all(active(r) for r in rows)
    return dict(medianMs=round(median(times), 3),
                changePct=round(100 * (median(times) / median(control) - 1), 2),
                accepted=sum(r["accepted"] for r in rows),
                proposed=sum(r["proposed"] for r in rows),
                fasterWithAcceptance=faster, clientActivityConfirmed=clients)


def paired(rows, hybrid):
    # A pair is a complete GPU response and the preparation of another request.
    # Compare only the four indirect cases that actually requested FLM.
    order = [0, 0, 1, 1] + ([2, 2, 3, 3] if hybrid else [])
    check(all(type(r["case"]) is int for r in rows) and [r["case"] for r in rows] == order)
    for r, concurrent in zip(rows, [False, True, True, False] * (len(rows)//4)):
        check(r["concurrent"] is concurrent and type(r["correct"]) is bool)
        check(milliseconds(r["overlapMs"], zero=True) <= milliseconds(r["totalMs"]))
    tested = rows[4:] if hybrid else rows
    result = dict(correct=sum(r["correct"] for r in rows), trials=len(rows))
    valid = all(r["correct"] for r in tested)
    if hybrid:
        for i, row in enumerate(rows):
            p = row["preparation"]
            check(type(row["cpuCorrect"]) is bool and p["helperRequested"] is (i >= 4))
            if i < 4:
                check(p["route"] == "cpu" and p["helperAgreed"] is None)
            else:
                check(type(p["helperAgreed"]) is bool and
                      p["route"] == ("agreed" if p["helperAgreed"] else "fallback"))
        corrections = sum(r["preparation"]["route"] == "fallback" for r in tested)
        result.update(cpuCorrect=sum(r["cpuCorrect"] for r in rows), corrections=corrections,
                      cpuPreparationMs=round(median(milliseconds(r["cpuOnlyMs"], zero=True)
                                                    for r in tested), 4))
        valid = valid and not corrections
    serial = [r["totalMs"] for r in tested if not r["concurrent"]]
    concurrent = [r["totalMs"] for r in tested if r["concurrent"]]
    overlap = all(r["overlapMs"] > 0 for r in tested if r["concurrent"])
    return dict(**result, valid=valid, overlap=overlap,
                clientActivityConfirmed=all(active(r) for r in tested),
                pairSpeedup=round(median(serial)/median(concurrent), 4) if valid and overlap else None,
                faster=valid and overlap and max(concurrent) < .98 * min(serial))


def visibility(metrics):
    view = metrics.get("clientVisibility", {})
    return {k: view[k] for k in ("gpu", "npu") if view.get(k) in VISIBILITY}


def model(m):
    check(m["tokenParity"] is True and type(m["generated"]) is int and 0 < m["generated"] <= 192)
    control = [milliseconds(t) for t in m["controlMs"]]
    check(len(control) == 2)
    fixed = m["rows"]
    check([r["mode"] for r in fixed] == ["incremental", "context", "context", "incremental"])
    recipes = dict(incremental=[fixed[0], fixed[3]])
    adaptive = m["adaptive"]["rows"]
    check(len(adaptive) == 2 and all(type(r["helperRequested"]) is bool for r in adaptive))
    groups = [fixed, adaptive]
    if "schedules" in m:
        schedule = m["schedules"]
        check(schedule["tokenParity"] is True)
        trials = schedule["rows"]
        check([r["schedule"] for r in trials] == ["batch", "prefix", "prefix", "batch"])
        recipes.update(batch=[trials[0], trials[3]], prefix=trials[1:3])
        groups.append(trials)
    pairs = {}
    for key in ("independent", "hybrid"):
        if key in m:
            rows = m[key]["rows"]
            pairs[key] = paired(rows, key == "hybrid")
            groups.append(rows)
    check(re.fullmatch("[a-f0-9]{64}", m["outputSha256"]) and
          all(r["outputSha256"] == m["outputSha256"] for rows in groups for r in rows))
    return dict(generated=m["generated"], tokenParity=True,
                controlMedianMs=round(median(control), 3), clientVisibility=visibility(m),
                adaptiveBypasses=sum(not r["helperRequested"] for r in adaptive),
                adaptiveMedianMs=round(median(milliseconds(r["totalMs"]) for r in adaptive), 3),
                contextExact=sum(r["relevance"]["exact"] is True for r in fixed[1:3]),
                drafts={k: draft(v, control, m["generated"]) for k, v in recipes.items()}, **pairs)


def backend(metrics):
    probe = metrics.get("backend", {})
    result = dict(comparable=False, clientVisibility=visibility(metrics))
    latency = metrics.get("latency", {})
    if latency.get("comparable") is True:
        rows = latency["rows"]
        check([r["limit"] for r in rows] == [32, 16, 16, 32] and
              all(r["state"] == "complete" and r["transport"] == "sse" for r in rows))
        result["sseFirstMs"] = {str(n): round(median(milliseconds(r["firstMs"], zero=True)
                                                     for r in rows if r["limit"] == n), 3)
                                for n in (16, 32)}
    if probe.get("state") in ("complete", "direct-unverified", "placement", "probe-unavailable"):
        result["state"] = probe["state"]
    if probe.get("comparable") is True:
        rows = probe["rows"]
        check(probe["parity"] is True and result["state"] == "complete" and
              [r["route"] for r in rows] == ["proxy", "direct", "direct", "proxy"])
        result["comparable"] = True
        for path in ("proxy", "direct"):
            a, b = [r for r in rows if r["route"] == path]
            check(a["reused"] is False and type(b["reused"]) is bool)
            samples = [milliseconds(r["prefillMs"], zero=True) for r in (a, b)
                       if r["prefillMs"] is not None]
            result[path] = dict(medianMs=round(median(milliseconds(r["totalMs"]) for r in (a, b)), 3),
                                reused=b["reused"], prefillSamples=len(samples),
                                prefillMedianMs=round(median(samples), 3) if len(samples) == 2 else None)
    return result


def summarize(raw):
    check(len(raw) <= MAX_BYTES)
    doc = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_number)
    check(doc["schema"] == "stratotensor.fieldkit.v1" and doc["commit"] == SOURCE and
          doc["diagnostic"] is True and doc["acceleratorsOnly"] is True and doc["selfTest"] is False)
    rows = doc["results"]
    check(2 <= len(rows) <= 3 and rows[0]["kind"] == "npu" and rows[0]["model"] is None)
    check(all(r["kind"] == "gpu-npu-draft" and r["model"] in (*MODELS, None) for r in rows[1:]))
    check(len({r["model"] for r in rows}) == len(rows) or
          (len(rows) == 2 and rows[1]["model"] is None and rows[1]["status"] == "skipped"))
    check(all(r["status"] in STATUSES for r in rows))
    counts = {s: sum(r["status"] == s for r in rows) for s in STATUSES}
    check(doc["counts"] == counts and not counts["failed"])
    check(all(type(count) is int for count in doc["counts"].values()) and type(doc["exitCode"]) is int)
    check(all(isinstance(r["metrics"], dict) for r in rows))
    partial = counts["ok"] < len(rows)
    check((doc["status"], doc["exitCode"]) == (("partial", 2) if partial else ("ok", 0)))
    check(rows[0]["status"] == "skipped" or "backend" in rows[0]["metrics"])
    result = dict(sourceSha256=hashlib.sha256(raw).hexdigest(), commit=SOURCE, counts=counts,
                  backend=backend(rows[0]["metrics"]) if rows[0]["status"] != "skipped"
                  else dict(comparable=False), models=[])
    for row in rows[1:]:
        item = dict(model=row["model"], status=row["status"])
        if row["status"] != "skipped":
            item.update(model(row["metrics"]))
        result["models"].append(item)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    try:
        with parser.parse_args().report.open("rb") as stream:
            summary = summarize(stream.read(MAX_BYTES + 1))
        print(json.dumps(summary, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError):
        print("Expected an intact RC17 build 95 diagnostic with exit code 0 or 2.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
