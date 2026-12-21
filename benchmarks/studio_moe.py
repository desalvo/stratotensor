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


def compare(client, model, target, threads, tasks, expected=None):
    if not re.fullmatch(r"(hip:gfx[0-9]+|cuda:sm_[0-9]+):[0-9]+",target):
        raise ValueError("invalid GPU target")
    catalog = client.post(ROUTE, {"action":"list"})
    entry = next((r for r in catalog["models"] if r["id"]==model and not r.get("provider")),None)
    if not entry or entry.get("installed") is not True or not 1 <= threads <= catalog["maxThreads"]:
        raise ValueError("install the requested model or check thread count")
    digests = entry["digests"]
    if len(digests)!=3 or not all(isinstance(d,str) and re.fullmatch("[a-f0-9]{64}",d) for d in digests):
        raise ValueError("missing catalog digests")
    if expected is not None and digests != expected:
        raise ValueError("changed catalog")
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


NATIVE = {
    "SmolLM2-135M-Instruct-Q4_K_M": ("cpu", "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"),
    "Qwen3-4B-Q4_K_M": ("native:digit16", "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"),
}
Q4 = ["3541f3a49fa532033534566924d059f408365636fb0bb7e43743e3a1868e972c",
      "5adee87dac6970b651dae0221d822f8ffbe99f3dbd49b9f654c750ae091a0634",
      "70d8ede707bb6c36bdd91c3d728b76378e61a991177cdcc7b65bee70dde5f5e7"]


def native_sample(spec, row):
    api = spec["device"].split(":")[0]
    gpu = api in ("hip", "cuda")
    backend = api+"-ggml-hybrid-reference" if gpu else "cpu-ggml-packed-reference"
    positive = ("promptTokens","tokens") + (("gpuProjections","gpuLaunches","gpuBytes") if gpu else ())
    if (any(row.get(k) != v or type(row.get(k)) is not type(v) for k,v in spec.items())
            or row.get("backend") != backend or row.get("workloadVersion") != 1 or row.get("budget") != 32
            or not re.fullmatch("[0-9a-f]{64}", str(row.get("sequence")))
            or any(type(row.get(k)) is not int or not 1 <= row[k] < 2**53 for k in positive)
            or row["tokens"] > 32
            or any(not number(row.get(k)) or not 1e-9 <= row[k] <= 3600000
                   for k in ("firstMs","seconds","callSeconds"))
            or (not gpu and any(row.get(k) != 0 for k in ("gpuProjections","gpuLaunches","gpuBytes")))):
        raise ValueError("invalid native backend, counters or timing")
    fields = (*positive,"sequence","firstMs","seconds","callSeconds")
    result = {k:row[k] for k in fields}
    result.update({k:row[k] for k in ("decodeRate","waitMs","submitMs","uploadMs","computeReturnMs")
                   if number(row.get(k))})
    return result


def native_pair(client, name, entry, target, threads):
    cpu, digest = NATIVE[name]
    if not entry or entry.get("installed") is not True:
        return {"issue":"not installed"}
    if (entry.get("digests") if name.startswith("Qwen") else [entry.get("sha256")]) != [digest]:
        return {"issue":"unexpected catalog hash"}
    pair = dict(catalogSHA256=digest, matched=False)
    for device in (cpu,target):
        if device not in entry.get("devices",[]):
            pair[device] = {"issue":"unavailable"}
            continue
        spec = dict(model=name, device=device, threads=threads if device==cpu else 0, workload="count")
        print(name,device,file=sys.stderr,flush=True)
        try:
            rows = [native_sample(spec,client.measure(spec)) for _ in range(4)]
        except Refused as exc:
            if exc.details["http"] in (401,403,429) or exc.details.get("error")=="benchmark-uncertain":
                raise
            pair[device] = exc.details
            continue
        except ValueError:
            pair[device] = {"issue":"invalid native result"}
            continue
        pair[device] = dict(initial=rows[0], samples=rows[1:],
                            medianCallTPS=statistics.median(r["tokens"]/r["callSeconds"] for r in rows[1:]),
                            medianFirstMs=statistics.median(r["firstMs"] for r in rows[1:]))
    if all("samples" in pair[d] for d in (cpu,target)):
        signatures = {(r["sequence"],r["promptTokens"],r["tokens"]) for d in (cpu,target)
                      for r in [pair[d]["initial"], *pair[d]["samples"]]}
        if len(signatures)==1:
            pair.update(matched=True,relativeToCPU=pair[target]["medianCallTPS"]/pair[cpu]["medianCallTPS"])
        else:
            pair["issue"]="sequence mismatch"
    return pair


def field(client, target, threads, tasks, report):
    catalog = client.post(ROUTE,{"action":"list"})
    threads = min(threads,catalog["maxThreads"])
    if type(threads) is not int or threads < 1:
        raise ValueError("invalid thread count")
    entries = {item["id"]:item for item in catalog["models"] if not item.get("provider")}
    report.update(schema="studio-field-1",utc=datetime.now(timezone.utc).isoformat(),
                  target=target,threads=threads,native={},moe={},complete=False,
                  npuAdapterConfigured=catalog.get("lemonadeConfigured") is True,
                  npuExecutionVerified=False)
    for name in NATIVE:
        report["native"][name] = native_pair(client,name,entries.get(name),target,threads)
    entry = entries.get(MODEL,{})
    if entry.get("installed") is not True:
        report["moe"] = {"issue":"not installed"}
    elif entry.get("digests") != Q4:
        report["moe"] = {"issue":"unexpected catalog hashes"}
    else:
        report["moe"] = compare(client,MODEL,target,threads,tasks,expected=Q4)
    profiles = report["moe"].get("profiles",{})
    report["complete"] = (all(p.get("matched") for p in report["native"].values())
        and all("relativeToLlama" in profiles.get(prefix,{}).get(task,{})
                for task in tasks for prefix in PROFILES if prefix!="llama"))


def amd_busy_samples(stop, result, root):
    # Device-wide sysfs readings. Never infer a DRM index from a HIP ordinal.
    devices = [p for p in sorted(root.glob("card[0-9]*/device"))
               if re.fullmatch("card[0-9]+",p.parent.name) and (p/"gpu_busy_percent").is_file()]
    samples = [{} for _ in devices]
    while not stop.is_set():
        for path,columns in zip(devices,samples):
            for name in ("gpu_busy_percent","mem_busy_percent"):
                try:
                    value = int((path/name).read_text().strip())
                except (ValueError,OSError):
                    continue
                if 0 <= value <= 100:
                    columns.setdefault(name,[]).append(value)
        stop.wait(.25)
    for columns in samples:
        result.append({k:dict(n=len(v),mean=round(statistics.mean(v),2),median=statistics.median(v),
                              p95=sorted(v)[math.ceil(.95*len(v))-1],peak=max(v)) for k,v in columns.items()})


def long_probe(client, target, threads, report, root=None):
    from pathlib import Path
    from threading import Event, Thread
    catalog = client.post(ROUTE,{"action":"list"})
    name="Qwen3-4B-Q4_K_M"
    model=next((m for m in catalog["models"] if m["id"]==name and not m.get("provider")), {})
    threads=min(threads,catalog["maxThreads"])
    if (model.get("installed") is not True or model.get("digests")!=[NATIVE[name][1]]
            or type(threads) is not int or threads<1):
        raise ValueError("missing pinned Qwen3 or invalid thread count")
    rows={}
    report.update(schema="studio-hip-long-1",utc=datetime.now(timezone.utc).isoformat(),
                  model=name,sha256=NATIVE[name][1],target=target,threads=threads,
                  rows=rows,matchedNative=False,measurement="one call per profile, no ranking")
    api=target.split(":")[0]
    for device,backend in (("native:digit16","cpu-ggml-packed-reference"),(target,api+"-ggml-hybrid-reference"),
                           ("ggml:"+target,"stratotensor-ggml-"+api)):
        direct=device.startswith("ggml:")
        if device not in model.get("ggmlDevices" if direct else "devices",[]):
            rows[device]={"issue":"unavailable"}
            continue
        spec=dict(model=name,device=device,threads=0 if device==target else threads,workload="long")
        print(device,"long",file=sys.stderr,flush=True)
        counters=[]
        stop=Event()
        meter=Thread(target=amd_busy_samples,args=(stop,counters,root or Path("/sys/class/drm")),daemon=True)
        meter.start()
        try:
            row=client.measure(spec)
        except Refused as exc:
            rows[device]=exc.details
            if exc.details["http"] in (401,403,429) or exc.details.get("error")=="benchmark-uncertain":
                raise
            continue
        finally:
            stop.set()
            meter.join(2)
        positive=["promptTokens","tokens","callSeconds","firstMs"]
        if device==target:
            positive.extend(("gpuBytes","gpuProjections","gpuLaunches"))
        if direct:
            positive.extend(("gpuLayers","gpuModelMiB"))
        if (any(row.get(k)!=v or type(row.get(k)) is not type(v) for k,v in spec.items())
                or row.get("backend")!=backend or row.get("workloadVersion")!=1 or row.get("budget")!=192
                or any(not number(row.get(k)) or row[k]<=0 for k in positive)
                or row["tokens"]>192 or row.get("finishReason") not in ("eos","length")
                or (row["finishReason"]=="length" and row["tokens"]!=192)
                or not re.fullmatch("[a-f0-9]{64}",str(row.get("outputDigest")))
                or (not direct and not re.fullmatch("[a-f0-9]{64}",str(row.get("sequence"))))):
            rows[device]={"issue":"invalid execution evidence"}
            continue
        keys=(*METRICS,*positive,"gpuSyncs","gpuFused","gpuPrefillFused","gpuPrefillPositions","gpuPipeline","gpuGraphRuns","gpuGraphFailures",
              "gpuIntervals","gpuEventMs","waveLaunches","lane8Launches","gpuFP32","gpuINT8","gpuWMMA",
              "gpuChecks","gpuRejected","uploadMs","submitMs","waitMs","computeReturnMs","encodeMs",
              "detokenizeMs","prefillCallMs","firstDecisionMs","gpuAttentionMs","gpuAttentionThreads",
              "gpuAttentionPrefillMs","gpuAttentionDecodeMs")
        item=rows[device]={k:row[k] for k in keys if number(row.get(k))}
        item.update(outputDigest=row["outputDigest"],finishReason=row["finishReason"],
                    callTPS=row["tokens"]/row["callSeconds"],drmDuringRequest=counters)
        if type(row.get("gpuAttentionTiled")) is bool:
            item["gpuAttentionTiled"]=row["gpuAttentionTiled"]
        if not direct:
            item["sequence"]=row["sequence"]
        if item.get("gpuIntervals") and item["gpuIntervals"]==item.get("gpuSyncs") and item.get("gpuEventMs"):
            item["eventToCallRatio"]=item["gpuEventMs"]/(item["callSeconds"]*1000)
    cpu,gpu=rows["native:digit16"],rows[target]
    report["matchedNative"]=("sequence" in cpu and cpu["sequence"]==gpu.get("sequence")
                             and signature(cpu)==signature(gpu))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", required=True)
    parser.add_argument("--otp",action="store_true",help="prompt for the second factor")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--target",default="hip:gfx1151:0")
    parser.add_argument("--threads",type=int,default=8)
    parser.add_argument("--model",choices=["Qwen4-35B-A3B-"+q for q in ("Q2_K","Q4_K_M","Q8_0")],default=MODEL)
    parser.add_argument("--suite",action="store_true",help="include the full mixed suite")
    parser.add_argument("--field",action="store_true",help="native CPU/GPU parity and Qwen4 Q4 MoE")
    parser.add_argument("--hip-long",action="store_true",help="Qwen3 long CPU, native GPU and ggml diagnosis")
    args = parser.parse_args()
    if args.hip_long and (args.suite or args.field or args.model!=MODEL or not re.fullmatch(r"hip:gfx[0-9]+:[0-9]+",args.target)):
        parser.error("--hip-long requires a HIP target and no other suite")
    if args.field and (args.model != MODEL or not re.fullmatch(r"(hip:gfx[0-9]+|cuda:sm_[0-9]+):[0-9]+",args.target)):
        parser.error("field mode requires Q4_K_M and an explicit HIP/CUDA target")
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
            if args.hip_long:
                report = {}
                try:
                    long_probe(client,args.target,args.threads,report)
                finally:
                    print(json.dumps(report,indent=2,allow_nan=False))
                return 0 if report["matchedNative"] else 2
            if args.field:
                report = {}
                try:
                    field(client,args.target,args.threads,TASKS if args.suite else ("moe",),report)
                finally:
                    print(json.dumps(report,indent=2,allow_nan=False))
                return 0 if report["complete"] else 2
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
