#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Compare installed Qwen4 profiles through the local Studio benchmark API."""
import argparse
import getpass
import http.client
import json
import math
import re
import secrets
import statistics
import sys
import time
from datetime import datetime, timezone

MODEL = "Qwen4-35B-A3B-Q4_K_M"
PROFILES = {"llama": "llamaDevices", "ggml": "ggmlDevices",
            "llama:fit": "fitDevices", "llama:experts": "expertDevices"}
TASKS = ("moe", "analysis", "code", "italian", "long", "rag", "mcp")
ROUTE = "/api/v1/server/models"
METRICS = ("gpuLayers", "gpuModelMiB", "totalLayers", "fitLimitMiB", "expertCount",
           "activeExperts", "expertCacheMiB", "hostExpertMiB", "cacheTargetMiB",
           "cacheRequestedMiB", "weightSetMiB", "firstMs", "decodeRate", "promptRate",
           "llamaPromptMs", "llamaDecodeRate", "retrievalMs", "indexMs", "searchMs",
           "factChecks", "repeatedFourGrams")


def number(x):
    return type(x) in (float, int) and 0 <= x < 2**53 and math.isfinite(x)


class Refused(Exception):
    def __init__(self, status, data):
        super().__init__(f"HTTP {status}")
        self.details = {"http": status}
        code = data.get("error")
        if isinstance(code, str) and re.fullmatch(r"benchmark-[a-z-]{1,40}", code):
            self.details["error"] = code
        a = data.get("admission")
        if isinstance(a, dict) and a.get("pool") in ("shared", "host", "gpu"):
            self.details["admission"] = dict(pool=a["pool"], **{k:a[k] for k in
                ("capMiB","reserveMiB","weightsMiB","budgetMiB","cacheMinMiB")
                if type(a.get(k)) is int and 0 <= a[k] <= 2**31})


class Studio:
    token = None

    def __init__(self, port):
        self.port = port

    def post(self, path, body):
        # No proxy discovery or redirect following. Restrict credentials to loopback.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            conn.request("POST", path, json.dumps(body).encode(), headers)
            response = conn.getresponse()
            raw = response.read(1048577)
            if len(raw) > 1048576:
                raise ValueError("oversized reply")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("invalid reply")
            if response.status not in (200, 202):
                raise Refused(response.status, data)
            return data
        finally:
            conn.close()

    def measure(self, spec):
        job = secrets.token_hex(16)
        deadline = time.monotonic() + 630
        data = self.post(ROUTE, dict(action="benchmark-start", id=job, profile=spec))
        while data.get("pending") is True:
            if data.get("id") != job or time.monotonic() >= deadline:
                raise TimeoutError("unconfirmed benchmark")
            time.sleep(0.5)
            data = self.post(ROUTE, dict(action="benchmark-status", id=job))
        return data


def sample(spec, row):
    """Project a validated response onto a fixed, text-free measurement schema."""
    prefix, api, _, _ = spec["device"].rsplit(":", 3)
    expected = ("stratotensor-ggml-" if prefix=="ggml" else "llama.cpp-") + api
    if (any(row.get(k) != v or type(row.get(k)) is not type(v) for k,v in spec.items())
            or row.get("backend") != expected
            or row.get("architecture") != "MoE" or row.get("modelParts") != 3
            or row.get("workloadVersion") != 1 or row.get("budget") != 192):
        raise ValueError("unexpected workload or backend")
    if (not number(row.get("callSeconds")) or not 1e-9 <= row["callSeconds"] <= 3600
            or any(type(row.get(k)) is not int or row[k] < 1 for k in ("tokens","promptTokens","gpuLayers"))
            or row["tokens"] > 192 or not number(row.get("gpuModelMiB")) or not row["gpuModelMiB"]):
        raise ValueError("invalid timing, placement or token counts")
    if row.get("finishReason") == "length" and row["tokens"] != 192:
        raise ValueError("truncated output")
    if prefix == "ggml" and not (type(row.get("activeExperts")) is int and
            type(row.get("expertCount")) is int and 0 < row["activeExperts"] < row["expertCount"] <= 65536):
        raise ValueError("missing MoE configuration")
    if prefix in ("llama:fit","llama:experts") and not (
            type(row.get("totalLayers")) is int and row["totalLayers"] >= row["gpuLayers"]
            and number(row.get("fitLimitMiB")) and row["fitLimitMiB"] >= row["gpuModelMiB"]):
        raise ValueError("invalid fitted placement")
    if prefix == "llama:experts" and not (
            all(number(row.get(k)) for k in ("expertCacheMiB","cacheTargetMiB","hostExpertMiB","cacheRequestedMiB"))
            and row["totalLayers"] == row["gpuLayers"]
            and 0 < row["expertCacheMiB"] <= row["cacheTargetMiB"] <= row["cacheRequestedMiB"]
            and row["expertCacheMiB"] < row["hostExpertMiB"]
            and row["gpuModelMiB"] + row["expertCacheMiB"] <= row["fitLimitMiB"]):
        raise ValueError("invalid cache evidence")
    digest = row.get("outputDigest")
    stop = row.get("finishReason")
    measured = {k:row[k] for k in METRICS if number(row.get(k))}
    measured.update(tokens=row["tokens"], promptTokens=row["promptTokens"], callSeconds=row["callSeconds"],
                    outputDigest=digest if isinstance(digest,str) and re.fullmatch("[0-9a-f]{64}",digest) else None,
                    finishReason=stop if stop in ("length","eos") else None)
    if spec["workload"] in ("rag","mcp"):
        checks = row.get("sourceChecks")
        keys = ("identifier","switchTime","citation","noDistractors")
        evidence = row.get("evidenceDigest")
        measured["evidenceDigest"] = evidence if isinstance(evidence,str) and re.fullmatch("[a-f0-9]{64}",evidence) else None
        measured["sourceChecks"] = {k:checks.get(k) is True for k in keys} if isinstance(checks,dict) else {}
        measured["sourcesOK"] = (row.get("retrievalVerified") is True and measured["evidenceDigest"] is not None
            and len(measured["sourceChecks"])==4 and all(measured["sourceChecks"].values())
            and row.get("factsPassed") is True and row.get("factChecks")==4
            and number(row.get("retrievalMs")) and row.get("hits")==3 and
            (spec["workload"]!="mcp" or row.get("tool")=="strato_search_knowledge"))
    return measured


def signature(row):
    return tuple(row.get(k) for k in ("promptTokens","tokens","finishReason","outputDigest","evidenceDigest"))


def summarize(rows):
    if len(rows) != 3:
        raise ValueError("expected three timed samples")
    issues = []
    if any(not r["outputDigest"] or not r["finishReason"] or signature(r)!=signature(rows[0]) for r in rows):
        issues.append("unverified or unstable output")
    if any(r["tokens"] < 64 for r in rows):
        issues.append("short answer")
    if any(r.get("repeatedFourGrams",1) > .25 for r in rows):
        issues.append("high or unmeasured repetition")
    if any(not r.get("sourcesOK",True) for r in rows):
        issues.append("source checks incomplete")
    if any(any(r.get(k)!=rows[0].get(k) for k in ("gpuLayers","totalLayers","expertCount",
            "activeExperts","expertCacheMiB","gpuModelMiB")) for r in rows):
        issues.append("placement changed")
    result = dict(samples=rows, issues=issues,
                  medianCallTPS=statistics.median(r["tokens"]/r["callSeconds"] for r in rows))
    if all("retrievalMs" in r for r in rows):
        result["medianCombinedMs"] = statistics.median(r["callSeconds"]*1000+r["retrievalMs"] for r in rows)
    return result


def compare(client, model, target, threads, tasks):
    if not re.fullmatch(r"(hip:gfx[0-9]+|cuda:sm_[0-9]+):[0-9]+",target):
        raise ValueError("invalid GPU target")
    catalog = client.post(ROUTE, {"action":"list"})
    entry = next((r for r in catalog["models"] if r["id"]==model and not r.get("provider")),None)
    if not entry or entry.get("installed") is not True or not 1 <= threads <= catalog["maxThreads"]:
        raise ValueError("install the requested model or check thread count")
    digests = entry["digests"]
    if len(digests)!=3 or not all(isinstance(d,str) and re.fullmatch("[a-f0-9]{64}",d) for d in digests):
        raise ValueError("missing catalog digests")
    reports = {}
    report = dict(schema=1, utc=datetime.now(timezone.utc).isoformat(), model=model,
                  catalogSHA256=digests, target=target, threads=threads, profiles=reports)
    policy = catalog.get("memory", {})
    report["memory"] = {key:policy[key] for key in ("capMiB","requestedMiB","operatorMiB","reserveMiB","moeExtraMiB")
                        if type(policy.get(key)) is int and 0 <= policy[key] <= 2**31}
    for prefix,key in PROFILES.items():
        device = prefix+":"+target
        measurements = reports[prefix] = {}
        if device not in entry.get(key,[]):
            measurements["unavailable"] = True
            continue
        for task in tasks:
            spec = dict(model=model,device=device,threads=threads,workload=task)
            print(device,task, file=sys.stderr,flush=True)
            try:
                sample(spec,client.measure(spec))  # discard warmup
                result = summarize([sample(spec,client.measure(spec)) for _ in range(3)])
            except Refused as exc:
                if exc.details["http"] in (401,403,429) or exc.details.get("error")=="benchmark-uncertain":
                    raise
                measurements[task] = exc.details
                if exc.details.get("error","").startswith("benchmark-hip-"):
                    break
                continue
            except ValueError:
                measurements[task] = {"issues":["invalid benchmark response"]}
                continue
            measurements[task] = result
            base = reports["llama"].get(task,{})
            if prefix != "llama" and not result["issues"] and base.get("issues")==[]:
                if signature(base["samples"][0]) == signature(result["samples"][0]):
                    result["relativeToLlama"] = result["medianCallTPS"]/base["medianCallTPS"]
                else:
                    result["issues"].append("different sources, output or token counts from llama.cpp")
    if all(r.get("unavailable") for r in reports.values()):
        print("No matching profiles. Check the target, installed plugins and effective GPU cap.",file=sys.stderr)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", required=True)
    parser.add_argument("--otp",action="store_true",help="prompt for the second factor")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--target",default="hip:gfx1151:0")
    parser.add_argument("--threads",type=int,default=8)
    parser.add_argument("--model",choices=["Qwen4-35B-A3B-"+q for q in ("Q2_K","Q4_K_M","Q8_0")],default=MODEL)
    parser.add_argument("--suite",action="store_true",help="include the full mixed suite")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not 1<=args.threads<=4096 or not 1<=args.port<=65535:
        parser.error("use an interactive terminal and valid port and thread counts")
    client = Studio(args.port)
    login = dict(name=args.user,password=getpass.getpass("Studio password: "))
    if args.otp:
        login["otp"] = getpass.getpass("Studio OTP: ")
    try:
        token = client.post("/api/v1/account/login",login)["token"]
        login.clear()
        if not isinstance(token,str) or not re.fullmatch("[a-f0-9]{64}",token):
            raise ValueError("invalid session")
        client.token = token
        try:
            report = compare(client,args.model,args.target,args.threads,TASKS if args.suite else ("moe",))
            print(json.dumps(report,indent=2,allow_nan=False))
        finally:
            client.post("/api/v1/account/logout",{})
    except (OSError,http.client.HTTPException,ValueError,TypeError,KeyError,Refused) as exc:
        sys.exit(f"Studio comparison interrupted ({type(exc).__name__}). Check the local service, account, model and GPU settings.")
    return 0 if any("relativeToLlama" in r for p in report["profiles"].values()
                    for r in p.values() if isinstance(r,dict)) else 2


if __name__ == "__main__":
    sys.exit(main())
