#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Experimental single-turn verification of local FLM text by a dense or hybrid MoE HIP target."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
import threading

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import benchmark_cases
import ggml_field as g
import npu_plugins
from reference_service import BadRequest, DraftMismatch, Unavailable, pack_messages

HELPER = "qwen3-0.6b-FLM"
TASKS = ("count", "analysis", "italian", "code", "long")
ORDER = ("gpu", "draft", "draft", "gpu", "draft", "gpu", "gpu", "draft")
LIMIT = 16


def preflight(provider):
    info = provider.inspect_npu()
    if info["available"] is not True or info["family"] != "XDNA2":
        return "need-xdna2"
    loaded = [m for m in info["models"] if m["placement"]]
    if not loaded:
        return "load-model"
    if len(loaded) != 1 or loaded[0]["id"] != HELPER or loaded[0]["placement"] != "lemonade:npu":
        return "need-qwen3-0.6b-flm-on-xdna2"
    if loaded[0]["recipe"] != "flm" or loaded[0]["downloaded"] is not True:
        return "need-flm"
    return None


def turn(gpu, provider, pool, messages, budget, mode, *, control_ms=None, failure=None):
    # Both receive the same messages. Each applies its own chat template.
    # Work starts only after bounded ChatML validation. No prefix reuse.
    pack_messages(messages)
    if mode not in ("gpu", "draft") or type(budget) is not int or not 3 <= budget <= 1024:
        raise ValueError("invalid trial")
    start = time.perf_counter()
    metrics = {}

    policy = getattr(gpu,"draft_policy","sync")

    streaming = policy=="stream"
    first_ms,stamp = getattr(gpu,"stream_estimate",(0,0)) if streaming else (0,0)
    # Estimate only from prior observations on the same resident target.
    # A bypass is still a timed GPU call and is never labelled NPU work.
    bypass = (streaming and mode=="draft" and control_ms is not None
              and not getattr(gpu,"force_stream",False)
              and (budget < (7 if gpu.moe else 3)
                   or start-stamp < 60 and control_ms < first_ms))
    lock=threading.Lock()
    stop=threading.Event()
    latest=sent=""
    def piece(delta):
        nonlocal latest
        with lock:
            latest+=delta
        return not stop.is_set()

    def propose():
        client = gpu.helper(provider) if hasattr(gpu,"draft_protocol") else provider
        if streaming:
            receipt=client.stream(messages,min(budget,256),piece)
            metrics.update(receipt)
            metrics["helperMs"]=1000*(time.perf_counter()-start)
            metrics["adapterMs"]=max(0,metrics["helperMs"]-metrics["placementMs"]-metrics["requestMs"])
            return
        reply = client.complete(HELPER, "lemonade:npu", messages, LIMIT)
        metrics.update(helperMs=1000*(time.perf_counter()-start), helperTokens=reply["native_generated_tokens"])
        if "placementMs" in reply:
            metrics.update(requestMs=reply["seconds"]*1000,placementMs=reply["placementMs"])
            metrics["adapterMs"] = max(0,metrics["helperMs"]-metrics["placementMs"]-metrics["requestMs"])
        return reply["text"]

    future = pool.submit(propose) if mode == "draft" and not bypass else None

    def receive(step, timeout=None):
        # Only the caller records the failing operation. The FLM thread can
        # finish after a GPU error and must never overwrite that diagnosis.
        try:
            return future.result(timeout=timeout)
        except Exception:
            if failure is not None:
                failure["step"] = step
            raise

    def available(pos=None):
        nonlocal sent
        if streaming:
            if pos is None:
                stop.set()
                return
            if future.done():
                receive("flm-poll")
            with lock:
                if latest==sent:
                    return None
                sent=latest
                return sent
        if policy == "opportunistic" and not future.done():
            return None
        return receive("flm-poll", 200)

    if failure is not None:
        failure.update(step="target", bypassed=bypass)
    try:
        result = gpu.complete(gpu.name, gpu.backend, messages, budget,
                              draft=available if future else None,
                              **({"policy":policy} if future and policy!="sync" else {}))
        target_done = time.perf_counter()
    finally:
        stop.set()
    if future:
        # Drain even a late reply. This validates placement, isolates the next
        # turn and charges the entire tail to the cooperative measurement.
        receive("flm-drain", 200)
        if streaming:
            gpu.stream_estimate=(metrics["firstContentMs"],time.perf_counter())
    elapsed = time.perf_counter()-start
    if failure is not None:
        failure["step"] = "evidence"
    inputs, outputs = gpu.audit_ids
    gpu.audit_ids = None
    info = gpu.timings
    if (result["reused_tokens"] or len(inputs) != result["prompt_tokens"] or info["ggmlReset"]
            or len(outputs) != info["ggmlDecisions"] or len(outputs) !=
            result["native_generated_tokens"]+int(result["finish_reason"]=="eos")):
        raise ValueError("unmatched evidence")
    row = g.sample(inputs,outputs,result["finish_reason"],budget,elapsed,
                   info["firstMs"],1000*result["seconds"]-info["firstMs"])
    if failure is not None:
        failure["step"] = "metrics"
    if future:
        metrics.update(retokenized=info["draftTokens"], waitMs=info["draftWaitMs"],
                       proposed=info["ggmlProposed"], accepted=info["ggmlAccepted"],
                       blocks=info["specPasses"], passes=info["ggmlPasses"])
        metrics.update(targetMs=1000*(target_done-start), tailMs=1000*max(0,elapsed-(target_done-start)),
                       verifyMs=info.get("specTimeMs",0),after=info.get("draftAfter",0))
        if streaming:
            metrics.update(halted=info["halted"],lastPoll=info["lastPoll"],windows=info["streamWindows"])
        if policy in ("opportunistic","stream"):
            metrics["polls"] = info["draftPolls"]
            metrics["outcome"] = ("too-short" if not metrics["polls"] else "expired" if not metrics["after"] else
                                  "no-offer" if not metrics["proposed"] else
                                  "rejected" if metrics["accepted"] < metrics["proposed"] else "accepted")
        if policy == "snapshot":
            metrics.update({k:info[k] for k in ("saveMs","savedBytes","restoredTokens")})
        if gpu.name == g.MOE:
            metrics.update(replayTokens=info["replayTokens"],replayMs=info["replayMs"])
    if bypass:
        metrics.update(outcome="bypassed",transport="none",proposed=0,accepted=0,blocks=0,waitMs=0,
                       polls=0,after=0,retokenized=0,verifyMs=0,tailMs=0,targetMs=1000*elapsed,
                       requestMs=0,adapterMs=0,placementMs=0,helperMs=0,helperTokens=0,chunks=0,
                       firstContentMs=None,estimateMs=first_ms,stopped=False,windows=[],lastPoll=0,halted=None)
        if gpu.name==g.MOE:
            metrics.update(replayTokens=0,replayMs=0)
    return dict(row,mode=mode,**metrics), result["text"], (inputs,outputs)


def same(a,b):
    return all(a[k]==b[k] for k in ("prompt","output","stop","promptTokens","decisions"))


class CheckedChat:
    """Exclusive Studio profile. No text leaves the worker pair until verified."""
    def __init__(self, gpu, provider, messages):
        self.gpu, self.provider, self.messages = gpu, provider, messages

    def stream(self, operation, prompt, n, emit, cancelled):
        if operation != "chatml" or not self.messages or not 3 <= n <= 1024:
            raise BadRequest("unsupported draft request")
        start = time.perf_counter()
        try:
            if preflight(self.provider):
                raise Unavailable("FLM unavailable")
            with ThreadPoolExecutor(max_workers=1) as pool:
                info, answer = compare(self.gpu,self.provider,pool,self.messages,n,chat=True,cancelled=cancelled)
        except (KeyError,TypeError,AttributeError) as error:
            raise Unavailable("invalid draft result") from error
        finally:
            self.gpu.audit_ids = None
        if info["status"] not in ("matched","cancelled"):
            raise DraftMismatch("target decisions differ")
        stop = cancelled.is_set() or info["status"]=="cancelled"
        count = info["generated"]
        emit(dict(type="completion",text="" if stop else answer,generated_tokens=count))
        result = dict(native_generated_tokens=count,prompt_tokens=info["input"],
                      finish_reason="cancelled" if stop else info["finish"],
                      seconds=time.perf_counter()-start)
        if not stop:
            result["draft"] = {k:info[k] for k in ("accepted","proposed","gpuMs","draftMs","expired","bypassed")}
        return result


def compare(gpu, provider, pool, messages, budget, *, chat=False, cancelled=None, failure=None):
    def run(mode, trial=None, control_ms=None):
        if failure is not None:
            failure.clear()
            failure.update(phase="warmup" if trial is None else "measured", mode=mode, step="prepare")
            if trial is not None:
                failure["trial"] = trial
        result = turn(gpu,provider,pool,messages,budget,mode,control_ms=control_ms,failure=failure)
        if failure is not None:
            failure["step"] = "parity"
        return result

    # Verify a full target-only answer first, including its terminal decision.
    reference, text, ids = run("gpu")
    summary = dict(input=reference["promptTokens"],finish=reference["stop"],
                   generated=reference["decisions"]-int(reference["stop"]=="eos"))
    if cancelled is not None and cancelled.is_set():
        return dict(status="cancelled",**summary), None
    probe, candidate, candidate_ids = run("draft",control_ms=reference["callMs"])
    if candidate_ids != ids or not same(reference,probe) or candidate != text:
        return dict(status="different-output",stage="initial"), None
    if chat:
        # Never print a helper completion or an unverified target response.
        return dict(status="matched", proposed=probe["proposed"], accepted=probe["accepted"],
                    gpuMs=reference["callMs"], draftMs=probe["callMs"],
                    expired=probe.get("outcome")=="expired",bypassed=probe.get("outcome")=="bypassed",**summary), candidate
    rows = []
    for trial, mode in enumerate(ORDER, 1):
        row, answer, trial_ids = run(mode,trial,reference["callMs"])
        rows.append(row)
        if trial_ids != ids or not same(reference,row) or answer != text:
            return dict(status="different-output",stage="trial",rows=rows), None
    if failure is not None:
        failure.clear()
        failure["step"] = "case-summary"
    base = [r for r in rows if r["mode"]=="gpu"]
    both = [r for r in rows if r["mode"]=="draft"]
    before, after = (median(r["callMs"] for r in group) for group in (base,both))
    proposed = sum(r["proposed"] for r in both)
    accepted = sum(r["accepted"] for r in both)
    recovery = {}
    if gpu.name == g.MOE:
        recovery = dict(replays=sum(bool(r["replayTokens"]) for r in both),
                        replayMs=sum(r["replayMs"] for r in both))
    if getattr(gpu,"draft_policy","sync") in ("opportunistic","stream"):
        recovery["expired"] = sum(r["outcome"]=="expired" for r in both)
    if getattr(gpu,"draft_policy","sync")=="stream":
        recovery.update(stream_stats(both))
        recovery["warmupFirstMs"]=probe["firstContentMs"]
    return dict(status="matched", rows=rows, gpuMs=before, draftMs=after, proposed=proposed,
                accepted=accepted, acceptance=accepted/proposed if proposed else None,
                waitMs=median(r["waitMs"] for r in both), gpuOverDraft=before/after, **recovery), None


def stream_stats(rows):
    used=[r for r in rows if r["transport"]!="none"]
    return dict(helperCalls=len(used),bypassed=len(rows)-len(used),
                firstContentMs=median(r["firstContentMs"] for r in used) if used else None,
                transports={key:sum(r["transport"]==key for r in used) for key in ("sse","json","fallback")},
                stops={key:sum(r["halted"]==key for r in used)
                       for key in ("late","prefix","behind","rejected","cost","limit")},
                interrupted=sum(r["stopped"] for r in used))


def aggregate(cases):
    # Equal outputs and balanced trial counts were checked in compare().
    rows = [r for case in cases.values() for r in case["rows"]]
    gpu = [r for r in rows if r["mode"]=="gpu"]
    both = [r for r in rows if r["mode"]=="draft"]
    before = sum(r["callMs"] for r in gpu)
    after = sum(r["callMs"] for r in both)
    tokens = sum(r["decisions"]-int(r["stop"]=="eos") for r in gpu)
    result = dict(measured=len(rows), tokensPerMode=tokens, gpuMs=before, draftMs=after,
                  latencyChangePct=100*(after/before-1), gpuTPS=1000*tokens/before,
                  draftTPS=1000*tokens/after, replays=sum(bool(r.get("replayTokens")) for r in both))
    for key in ("accepted","proposed","waitMs","targetMs","tailMs","requestMs","placementMs",
                "adapterMs","verifyMs","replayTokens","replayMs","restoredTokens","saveMs"):
        if all(key in r for r in both):
            result[key] = sum(r[key] for r in both)
    if all("transport" in r for r in both):
        result.update(stream_stats(both))
    if all("outcome" in r for r in both):
        result["outcomes"] = {key:sum(r["outcome"]==key for r in both)
                              for key in ("too-short","expired","no-offer","rejected","accepted","bypassed")}
    return result


def execute(chat, moe=False, policy="stream", *, check_stream=False):
    import pwd
    import xdna_pair as pair
    force=policy=="force-stream"
    if force:
        policy="stream"
    report = dict(schema="studio-xdna-draft-3",policy=policy,forceStream=force,status="incomplete",stage="account",
                  target=g.MOE if moe else g.DENSE,helper=HELPER,draftBudget=256 if policy=="stream" else LIMIT)
    if check_stream:
        report=dict(schema="studio-xdna-stream-1",helper=HELPER,status="incomplete",stage="account")
    try:
        if not sys.flags.isolated or pwd.getpwuid(os.getuid()).pw_name != pair.USERS["gpu"]:
            return report
        report["stage"]="plugin"
        plugin = npu_plugins.discover().get("lemonade")
        if not plugin:
            return report
        provider = npu_plugins.Worker("lemonade","http://127.0.0.1:13305/v1",plugin)
        report["stage"]="npu-ready"
        reason = preflight(provider)
        if reason:
            return dict(report,reason=reason)
        if check_stream:
            report["stage"]="stream-stop"
            client=npu_plugins.DraftSession(provider)
            try:
                messages,budget=benchmark_cases.task("count",None)
                for key,stop in (("interrupt",True),("reuse",False)):
                    report["stage"]="stream-"+key
                    receipt=client.stream(messages,budget,lambda piece: not stop)
                    report[key]=receipt
                    if receipt["transport"]!="sse" or receipt["stopped"] is not stop:
                        return dict(report,reason="need-sse")
                report["stage"]="stream-close"
            finally:
                client.close()
            report.pop("stage")
            return dict(report,status="stream-ready")
        if chat:
            report["stage"]="input"
            raw = sys.stdin.buffer.read(16385)
            if not 0 < len(raw) <= 16384:
                return report
            messages = [dict(role="system",content="You are a helpful assistant."),
                        dict(role="user",content=raw.decode("utf-8").strip())]
            pack_messages(messages)
        with ExitStack() as stack:
            report["stage"]="gpu-ready"
            gpu, info = pair.open_gpu(stack,moe,text_draft=True)
            info.pop("workload",None)  # open_gpu defaults to the independent-pair task
            report["gpu"] = info
            if gpu is None:
                return report
            if hasattr(gpu,"draft_protocol"):
                gpu.draft_policy = policy
                gpu.force_stream = force
            pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
            report["stage"]="verification"
            if chat:
                result, answer = compare(gpu,provider,pool,messages,192,chat=True)
                if answer is not None:
                    # Explicit CLI only. JSON-escape control characters for terminal safety.
                    print(json.dumps({"answer":answer},ensure_ascii=True))
                return dict(report,**result)
            report["cases"] = {}
            for task in (TASKS+("moe",) if moe else TASKS):
                print(task,file=sys.stderr,flush=True)
                report["stage"]=task
                # All fields are fixed labels, a bounded index or a flag.
                # Never store a traceback, worker message or generated text.
                report["failure"] = dict(step="prepare")
                result,_ = compare(gpu,provider,pool,*benchmark_cases.task(task,None),failure=report["failure"])
                report["cases"][task]=result
                if result["status"]!="matched":
                    return dict(report,status="different-output")
                report.pop("failure")
            report["stage"]="cleanup"
        # A failed worker shutdown invalidates the run even after all rows
        # matched. Publish a successful summary only after closing the stack.
        report["stage"]="summary"
        report["summary"] = aggregate(report["cases"])
        report.pop("stage")
        report["status"]="matched"
    except npu_plugins.DraftFailure as exc:
        report["reason"]=exc.code
    except g.HipBenchmarkError as exc:
        reason = str(exc).removeprefix("benchmark-hip-")
        report["reason"] = "benchmark-hip-" + reason if reason in g.HipBenchmarkError.reasons else "trial-unavailable"
    except (ValueError,TypeError,RuntimeError,LookupError,ArithmeticError,AttributeError,OSError,subprocess.SubprocessError):
        report["reason"]="trial-unavailable"
    return report


if __name__ == "__main__":
    if (len(sys.argv) not in (2,3) or sys.argv[1] not in ("--check-stream","--bench","--chat","--bench-moe","--chat-moe")
            or len(sys.argv)==3 and (sys.argv[1]!="--bench-moe" or sys.argv[2] not in ("--sync","--snapshot","--opportunistic","--force-stream"))):
        raise SystemExit("Use --check-stream for FLM, --bench, --bench-moe [--opportunistic|--force-stream|--sync|--snapshot], or --chat[-moe] for BOTH local models.")
    chat = sys.argv[1].startswith("--chat")
    report = execute(chat,sys.argv[1].endswith("-moe"),sys.argv[2][2:] if len(sys.argv)==3 else "stream",
                     check_stream=sys.argv[1]=="--check-stream")
    print(json.dumps(report,allow_nan=False),file=sys.stderr if chat else sys.stdout)
    raise SystemExit(0 if report["status"] in ("matched","stream-ready") else 2)
