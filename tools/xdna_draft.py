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
    tools = Path(__file__).resolve().parent
    sys.path.insert(0, str(tools))
    # Installed kits keep xdna_pair next to this file. In a source checkout
    # it lives in benchmarks. Never resolve either from the working directory.
    if not (tools/"xdna_pair.py").exists() and (tools.parent/"CMakeLists.txt").is_file():
        sys.path.insert(1, str(tools.parent/"benchmarks"))

import benchmark_cases
import ggml_field as g
import npu_plugins
from reference_service import (BadRequest, DraftMismatch, Unavailable, PipeCancelled,
                               cancelled_before_generation, pack_messages)

HELPER = "qwen3-0.6b-FLM"
TASKS = ("count", "analysis", "italian", "code", "long")
ORDER = ("gpu", "draft", "draft", "gpu", "draft", "gpu", "gpu", "draft")
LIMIT = 16
# confirm_stop permits a 500 ms busy transition. Leave the live adapter a
# further half-second for IPC and the final binding check after a GPU halt.
DRAIN_GRACE = 1.0


class _StreamGuard:
    """Stop a stalled private FLM pipe even when it sends no further delta."""
    def __init__(self, cancelled):
        self.cancelled = cancelled
        self.deadline = None

    def finish(self):
        # The target can signal an early halt and then finish much later.
        # Its terminal event must never reopen the earlier window.
        if self.deadline is None:
            self.deadline = time.monotonic() + DRAIN_GRACE

    def is_set(self):
        return ((self.cancelled is not None and self.cancelled.is_set())
                or self.deadline is not None and time.monotonic() >= self.deadline)


def preflight(provider, *, cancelled=None):
    info = provider.inspect_npu(cancelled=cancelled) if cancelled is not None else provider.inspect_npu()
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


def adaptive(gpu):
    return (getattr(gpu,"draft_policy","sync")=="stream"
            or getattr(gpu,"adaptive_realign",False) is True)


def retry_window_ms(pos, budget, first_poll, now):
    # ggml_worker.cpp stops an empty stream at the first poll >= 127.
    # Allow for its maximum six-token stride. Measure decode in this pass
    # alone, excluding prefill and the first five MoE decisions.
    remaining = min(132, budget-2) - pos
    if remaining <= 0:
        return 0.0
    if first_poll is None or pos <= 5 or now <= first_poll:
        return None
    return 1000 * (now-first_poll) * remaining / (pos-5)


def poll_deadline_ms(reference, budget, moe):
    """Estimate the last empty-stream poll from the GPU control, in ms.

    The worker polls every other decision up to 15 and every sixth after
    that. At 129 it asks once more before giving up on an empty draft.
    Keep two decisions for a proposed token and a target correction.
    """
    limit = min(129, budget-2, reference["decisions"]-2)
    if limit < (5 if moe else 1):
        return 0.0
    last = limit-(limit-1)%2 if limit < 15 else limit-(limit-15)%6
    rate = reference.get("decodeTPS")
    if not rate:
        return reference["callMs"]
    return min(reference["callMs"], reference["firstMs"] + (last-1)*1000/rate)


def skip_reason(gpu, budget, control_ms, deadline_ms=None):
    if (not adaptive(gpu) or control_ms is None
            or getattr(gpu,"force_stream",False)):
        return None
    if budget < (7 if gpu.moe else 3):
        return "short"
    first_ms,stamp = getattr(gpu,"stream_estimate",(0,0))
    now=time.perf_counter()
    if first_ms > 0 and now-stamp < 60 and (control_ms if deadline_ms is None else deadline_ms) <= first_ms:
        return "late"
    misses,remaining,until=vars(gpu).get("draft_history",(0,0,0))
    if remaining and now < until:
        gpu.draft_history=(misses,remaining-1,until)
        return "cooldown"
    return None


def observe(gpu, metrics, elapsed_ms, control_ms, *, live=False):
    # Per-resident aggregate counters only. No account IDs, prompts or tokens.
    now=time.perf_counter()
    first=metrics.get("firstArrivalMs",metrics["firstContentMs"])
    if first is not None:
        gpu.stream_estimate=(first,now)
    if live:
        # Keep at most two timings from consecutive verified Qwen stream
        # misses. A rejected proposal or even one common token disqualifies
        # the pair. A partial response cannot establish this history.
        history=getattr(gpu,"draft_prefix_history",())
        if (metrics.get("halted")=="prefix" and metrics.get("proposed")==0
                and metrics.get("firstCompared",0)>0 and metrics.get("firstCommon")==0
                and first and first>0 and metrics.get("transport")=="sse"):
            gpu.draft_prefix_history=history[-1:]+((first,now),)
        else:
            gpu.draft_prefix_history=()
    _record_cost(gpu,metrics["accepted"] and elapsed_ms < control_ms,live,now)


def _record_cost(gpu, useful, live, now):
    misses,_,until=vars(gpu).get("draft_history",(0,0,0))
    level=vars(gpu).get("draft_backoff",0) if live else 0
    if now>=until:
        misses=level=0
    if useful:
        misses=level=0
    else:
        misses+=1
    # Keep the fixed benchmark schedule. In live use, a pair of verified
    # misses earns 4, then 8, then at most 16 GPU-only turns. One useful
    # probe or a minute without a sample restores normal admission.
    if misses>=2:
        gpu.draft_history=(0,4<<level,now+60)
        level=min(2,level+1)
    else:
        gpu.draft_history=(misses,0,now+60)
    if live:
        gpu.draft_backoff=level


def _prefix_window(gpu, text, control_ms):
    """Bound a live first-fragment check by the measured cost of replay."""
    history=getattr(gpu,"draft_prefix_history",())
    if (len(history)!=2 or time.perf_counter()-history[0][1]>=60
            or getattr(gpu,"draft_policy",None)!="stream" or getattr(gpu,"force_stream",False)
            or getattr(gpu,"draft_protocol",None)!=3 or gpu.name not in (g.DENSE,g.MOE)
            or not text[:1].isascii() or not text[:1].isalnum()
            or os.environ.get("STRATO_XDNA_PREFIX_CHECK","1")!="1"):
        return None
    # Reserve room for a valid stop receipt. If either observed arrival
    # would already miss the window, overlap the two workers as usual.
    ceiling=min(2500,control_ms/4,control_ms/2-1000*DRAIN_GRACE)
    expected=max(ms for ms,_ in history)
    if expected>=ceiling:
        return None
    return text[0], min(ceiling,1.25*expected+10)/1000


class _PrefixStop:
    """An acknowledged FLM stop before launching a second GPU execution."""
    def __init__(self, elapsed_ms):
        self.elapsed_ms=elapsed_ms


def continuation(messages, prefix):
    # Only a prefix emitted by the current target. Do not copy any text
    # from the independent reference response or the abandoned FLM draft.
    try:
        text=prefix.decode("utf-8")
        if not text.strip() or len(prefix)>2048:
            return None
        updated=messages+[dict(role="assistant",content=text),
            dict(role="user",content="Continue the previous answer from its last character. Return only the continuation.")]
        pack_messages(updated)
        return text,updated
    except ValueError:
        return None


def turn(gpu, provider, pool, messages, budget, mode, *, control_ms=None,
         deadline_ms=None, failure=None, cancelled=None, helper_limit=None, retry_decisions=None,
         prefix_check=None, incremental=None):
    # Both receive the same messages. Each applies its own chat template.
    # Work starts only after bounded ChatML validation. No prefix reuse.
    pack_messages(messages)
    if mode not in ("gpu", "draft") or type(budget) is not int or not 3 <= budget <= 1024:
        raise ValueError("invalid trial")
    start = time.perf_counter()
    metrics = {}

    if incremental is not None and (mode != "gpu" or getattr(gpu,"draft_protocol",0) != 3):
        raise ValueError("incremental audit requires protocol 3")
    policy = getattr(gpu,"draft_policy","sync")

    streaming = policy in ("stream","realign")
    reason=skip_reason(gpu,budget,control_ms,deadline_ms) if mode=="draft" else None
    bypass=bool(reason)
    lock=threading.Lock()
    stop=threading.Event()
    live=helper_limit is not None
    guard=_StreamGuard(cancelled) if live and streaming else None
    # A text difference can veto work, never confirm a token or answer.
    # An ambiguous first byte, a shared first byte or late content leaves
    # all token comparisons to the normal GPU verifier on this same stream.
    checking=prefix_check is not None and live and policy=="stream" and not bypass
    ready=threading.Event() if checking else None
    check_until=time.monotonic()+prefix_check[1] if checking else None
    conflict=False
    latest=sent=""
    replaced=False
    first_poll=None
    # Limit only the helper on a checked Studio turn. A shorter stream
    # avoids spending the full target budget on a late or divergent FLM
    # proposal. Keep ordinary benchmarks and the target budget unchanged.
    fast=(getattr(gpu,"fast_stream",False) is True or
          (live and streaming and getattr(gpu,"draft_protocol",0)==3
           and isinstance(provider,npu_plugins.Worker)))
    cap=min(budget,32 if fast else 256)
    if helper_limit is not None:
        # Bound FLM work by the reference answer in live chat only. The
        # tokenizers can differ, so this is a cost ceiling, never an EOS
        # prediction or a change to the full target verification budget.
        cap=min(cap,max(3,helper_limit))

    def stopping():
        return stop.is_set() or (cancelled is not None and cancelled.is_set())

    def start_stream(client, turns, prefix="", second=False, limit=cap):
        def piece(delta):
            nonlocal latest, conflict
            with lock:
                if not second and not latest:
                    # Measure end-to-end arrival even when already too late.
                    # FLM's own firstContentMs measures HTTP only.
                    metrics["firstArrivalMs"]=1000*(time.perf_counter()-start)
                if stopping() or replaced!=second:
                    return False
                if checking and not latest and time.monotonic()<check_until:
                    initial=delta[:1]
                    conflict=initial.isascii() and initial.isalnum() and initial!=prefix_check[0]
                    if conflict:
                        stop.set()
                        guard.finish()
                    ready.set()
                    if conflict:
                        return False
                candidate=(latest or prefix)+delta
                if len(candidate.encode())>4096:
                    return False
                latest=candidate
                return True
        flags={"fast":True} if fast else {}
        if isinstance(client,npu_plugins.DraftSession) and (guard is not None or cancelled is not None):
            flags["cancelled"]=guard if guard is not None else cancelled
        try:
            receipt=client.stream(turns,limit,piece,**flags)
        except PipeCancelled as error:
            if guard is None or cancelled is not None and cancelled.is_set():
                raise
            # A missing receipt is never a successful bypass. The private
            # process has been retired and no answer can be published.
            raise npu_plugins.DraftFailure("flm-stop-timeout") from error
        if conflict:
            # The first-fragment path requires a receipt for exactly that
            # one chunk, even when the adapter is provided by the caller.
            npu_plugins.checked_stream_receipt(receipt,limit,1,True)
        if second:
            metrics["continuation"]=receipt
        else:
            metrics.update(receipt)
        metrics["helperMs"]=1000*(time.perf_counter()-start)
        calls=[metrics,receipt] if second else [metrics]
        metrics["adapterMs"]=max(0,metrics["helperMs"]-sum(
            r["placementMs"]+r["requestMs"] for r in calls))

    def propose():
        if cancelled is not None and cancelled.is_set():
            raise PipeCancelled("draft cancelled")
        client = gpu.helper(provider) if hasattr(gpu,"draft_protocol") else provider
        if streaming:
            start_stream(client,messages)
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

    def available(pos=None, prefix=None):
        nonlocal latest, sent, future, replaced, first_poll
        if prefix is not None:
            if policy!="realign" or replaced:
                raise ValueError("unexpected continuation")
            with lock:
                replaced=True
                latest=sent=""
            retry=continuation(messages,prefix)
            if retry is not None:
                # Time spent draining the first request consumes the window.
                # It must not inflate the estimated time per target token.
                anchor_time=time.perf_counter()
                def restart(previous):
                    previous.result()
                    limit=cap
                    if getattr(gpu,"adaptive_realign",False) is True and not stopping():
                        # Only the unconsumed portion of the GPU reference
                        # can benefit from a continuation, even on early EOS.
                        end=min(budget,retry_decisions) if retry_decisions is not None else budget
                        limit=min(cap,end-pos)
                        window=retry_window_ms(pos,end,first_poll,anchor_time)
                        if window is not None:
                            window=max(0,window-1000*(time.perf_counter()-anchor_time))
                        first=max(metrics.get("firstArrivalMs",0),metrics.get("firstContentMs") or 0)
                        metrics["retryWindowMs"]=window
                        if window is not None and (window==0 or first is not None and first>=window):
                            metrics["retrySkipped"]="late"
                            return
                        metrics["retryLimit"]=limit
                    if not stopping():
                        start_stream(gpu.helper(provider),retry[1],retry[0],True,limit)
                future=pool.submit(restart,future)
            return None
        if streaming:
            if pos is None or stopping():
                stop.set()
                if guard is not None:
                    guard.finish()
                return
            if pos==5 and getattr(gpu,"adaptive_realign",False) is True:
                first_poll=time.perf_counter()
            # Raising from this callback would terminate the much larger
            # resident GPU worker mid-frame. Send no more proposals and
            # re-raise the helper error at drain, before reading any IDs.
            if future.done() and future.exception() is not None:
                return None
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
        if checking and future is not None:
            # Wake also on failure before the first delta. Serialize the
            # handoff with piece() so a late delta cannot abort a GPU pass.
            future.add_done_callback(lambda _: ready.set())
            ready.wait(max(0,check_until-time.monotonic()))
            with lock:
                checking=False
            if stopping() or (future.done() and future.exception() is not None):
                stop.set()
                guard.finish()
                receive("flm-drain",200)
                if cancelled is not None and cancelled.is_set():
                    raise PipeCancelled("draft cancelled")
                if not conflict:
                    raise Unavailable("invalid prefix stop")
                return _PrefixStop(1000*(time.perf_counter()-start))
        result = gpu.complete(gpu.name, gpu.backend, messages, budget,
                              draft=available if future else incremental,
                              **({"policy":"seeded" if getattr(incremental,"conditioned",False) is True else
                                           "aligned" if getattr(gpu,"draft_alignment",False) else "stream"} if incremental is not None else
                                 {"policy":policy} if future and policy!="sync" else {}))
        target_done = time.perf_counter()
    finally:
        stop.set()
        if guard is not None:
            guard.finish()
    if future:
        # Drain even a late reply. This validates placement, isolates the next
        # turn and charges the entire tail to the cooperative measurement.
        receive("flm-drain", 200)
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
    if incremental is not None:
        offered, kept = info["ggmlProposed"], info["ggmlAccepted"]
        if (type(offered) is not int or type(kept) is not int or
                not 0 <= kept <= min(offered, result["native_generated_tokens"]) or
                offered > budget-2):
            raise ValueError("invalid verified draft counts")
        for key in ("alignedAt","sourceAfter","anchorWidth","sourceTokens","missedAnchors",
                    "lastPoll","draftAfter","halted","firstCommon","firstCompared"):
            if key in info:
                metrics[key] = info[key]
        metrics.update(proposed=offered, accepted=kept, polls=info["draftPolls"],
                       verifyMs=info.get("specTimeMs",0), replayMs=info.get("replayMs",0))
    if failure is not None:
        failure["step"] = "metrics"
    if future:
        metrics.update(retokenized=info["draftTokens"], waitMs=info["draftWaitMs"],
                       proposed=info["ggmlProposed"], accepted=info["ggmlAccepted"],
                       blocks=info["specPasses"], passes=info["ggmlPasses"])
        metrics.update(targetMs=1000*(target_done-start), tailMs=1000*max(0,elapsed-(target_done-start)),
                       verifyMs=info.get("specTimeMs",0),after=info.get("draftAfter",0))
        for key in ("firstCompared","firstCommon","rebasedAt","firstAt","rebaseCompared","rebaseCommon","snapshotLimitBytes"):
            if key in info:
                metrics[key]=info[key]
        if streaming:
            metrics.update(halted=info["halted"],lastPoll=info["lastPoll"],windows=info["streamWindows"])
            if "firstArrivalMs" in metrics:
                metrics["firstArrivalMs"]=max(metrics["firstArrivalMs"],metrics["firstContentMs"])
        if policy in ("opportunistic","stream","realign"):
            metrics["polls"] = info["draftPolls"]
            metrics["outcome"] = ("too-short" if not metrics["polls"] else "expired" if not metrics["after"] else
                                  "no-offer" if not metrics["proposed"] else
                                  "rejected" if metrics["accepted"] < metrics["proposed"] else "accepted")
        if policy == "snapshot":
            metrics.update({k:info[k] for k in ("saveMs","savedBytes","restoredTokens")})
            if "saveStatus" in info:
                metrics.update({k:info[k] for k in ("requiredBytes","writtenBytes","saveStatus","restoreStatus","restoreMs")})
        if (not live and adaptive(gpu) and control_ms is not None and not getattr(gpu,"force_stream",False)
                and not (cancelled is not None and cancelled.is_set())):
            observe(gpu,metrics,1000*elapsed,control_ms)
        if gpu.name == g.MOE:
            metrics.update(replayTokens=info["replayTokens"],replayMs=info["replayMs"])
    if bypass:
        metrics.update(outcome="bypassed",transport="none",proposed=0,accepted=0,blocks=0,waitMs=0,
                       polls=0,after=0,retokenized=0,verifyMs=0,tailMs=0,targetMs=1000*elapsed,
                       requestMs=0,adapterMs=0,placementMs=0,helperMs=0,helperTokens=0,chunks=0,
                       firstContentMs=None,skipReason=reason,estimateMs=getattr(gpu,"stream_estimate",(0,0))[0],stopped=False,windows=[],lastPoll=0,halted=None)
        if gpu.name==g.MOE:
            metrics.update(replayTokens=0,replayMs=0)
    if deadline_ms is not None:
        metrics["lastUsefulPollMs"]=deadline_ms
    return dict(row,mode=mode,**metrics), result["text"], (inputs,outputs)


def same(a,b):
    return all(a[k]==b[k] for k in ("prompt","output","stop","promptTokens","decisions"))


class CheckedChat:
    """Exclusive Studio profile. No text leaves the worker pair until verified."""
    def __init__(self, gpu, provider, messages, *, context_only=False, prefetch=False, local_context=False):
        if local_context and (not context_only or prefetch):
            raise BadRequest("invalid CPU context profile")
        self.local_context = local_context
        self.prefetch = prefetch
        self.context_only = context_only
        self.gpu, self.provider, self.messages = gpu, provider, messages

    def stream(self, operation, prompt, n, emit, cancelled):
        if operation != "chatml" or not self.messages or not 3 <= n <= 1024:
            raise BadRequest("unsupported draft request")
        start = time.perf_counter()
        try:
            if cancelled.is_set():
                return cancelled_before_generation()
            try:
                inspector = self.provider
                skip = None
                if self.context_only or self.prefetch:
                    import xdna_parallel
                    if self.context_only and (self.local_context or not xdna_parallel.has_history(self.messages)):
                        skip = "local"
                    if self.prefetch:
                        skip = xdna_parallel.admission(self.gpu, n)
                    if not skip:
                        resident = self.gpu.helper(self.provider)
                        if isinstance(resident, npu_plugins.DraftSession):
                            inspector = resident
                if not skip and preflight(inspector,cancelled=cancelled):
                    raise Unavailable("FLM unavailable")
            except PipeCancelled:
                if not cancelled.is_set():
                    raise
                return cancelled_before_generation()
            if cancelled.is_set():
                return cancelled_before_generation()
            with ThreadPoolExecutor(max_workers=1) as pool:
                ahead = self.prefetch
                if self.context_only or ahead:
                    if getattr(self.gpu,"draft_protocol",0) != 3:
                        raise Unavailable("unsupported parallel profile")
                    import xdna_parallel
                    try:
                        info, answer, timing = xdna_parallel.run(
                            self.gpu, self.provider, pool, self.messages, n,
                            cancelled=cancelled, context_only=self.context_only, local_context=self.local_context,
                            overhead_ms=(time.perf_counter()-start)*1000, bypass=skip)
                    except PipeCancelled:
                        if cancelled.is_set():
                            return cancelled_before_generation()
                        raise
                else:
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
        if not stop and self.context_only:
            result["outline"] = info.get("outline", dict(intent="unavailable", sources=[],
                                                         issue=info.get("selectionIssue","empty")))
        elif not stop:
            result["draft"] = {k:info[k] for k in ("accepted","proposed","gpuMs","draftMs","expired","bypassed")}
            if info["bypassed"] and info.get("skipReason") in ("short","late","cooldown","prefix","empty"):
                result["draft"]["skipReason"]=info["skipReason"]
            if ahead:
                result["draft"]["prefetch"] = True
                result["draft"]["incremental"] = True
                result["draft"]["overlapped"] = timing["overlapMs"] > 0
        return result


def compare(gpu, provider, pool, messages, budget, *, chat=False, cancelled=None, failure=None):
    deadline_ms = retry_decisions = prefix_check = None

    def run(mode, trial=None, control_ms=None, helper_limit=None):
        if failure is not None:
            failure.clear()
            failure.update(phase="warmup" if trial is None else "measured", mode=mode, step="prepare")
            if trial is not None:
                failure["trial"] = trial
        result = turn(gpu,provider,pool,messages,budget,mode,control_ms=control_ms,failure=failure,
                      deadline_ms=deadline_ms if mode=="draft" else None,cancelled=cancelled,
                      helper_limit=helper_limit,retry_decisions=retry_decisions,prefix_check=prefix_check)
        if failure is not None:
            failure["step"] = "parity"
        return result

    # Verify a full target-only answer first, including its terminal decision.
    reference, text, ids = run("gpu")
    retry_decisions = reference["decisions"]
    summary = dict(input=reference["promptTokens"],finish=reference["stop"],
                   generated=reference["decisions"]-int(reference["stop"]=="eos"))
    if cancelled is not None and cancelled.is_set():
        return dict(status="cancelled",**summary), None
    # A bypass in live chat returns the deterministic target result once.
    # Timed benchmarks still execute and compare both passes on every row.
    # A short EOS answer cannot benefit from the minimum streaming window,
    # even when the caller supplied a large upper limit. Keep the actual
    # reference text private and leave all measured benchmark passes intact.
    if adaptive(gpu) and not getattr(gpu,"force_stream",False):
        deadline_ms=poll_deadline_ms(reference,budget,gpu.moe)
    reason=skip_reason(gpu,min(budget,summary["generated"]),reference["callMs"],deadline_ms) if chat else None
    if reason:
        return dict(status="matched",proposed=0,accepted=0,gpuMs=reference["callMs"],
                    draftMs=0,expired=False,bypassed=True,skipReason=reason,**summary), text
    if chat:
        prefix_check=_prefix_window(gpu,text,reference["callMs"])
    try:
        trial=run("draft",control_ms=reference["callMs"],
                  helper_limit=summary["generated"] if chat else None)
    except PipeCancelled:
        if not chat or cancelled is None or not cancelled.is_set():
            raise
        return dict(status="cancelled",**summary), None
    if chat and cancelled is not None and cancelled.is_set():
        return dict(status="cancelled",**summary), None
    if chat and prefix_check and isinstance(trial,_PrefixStop):
        # Charge this unsuccessful helper attempt to cooldown. Do not
        # refresh the two verified timings with an unpaired observation.
        _record_cost(gpu,False,True,time.perf_counter())
        return dict(status="matched",proposed=0,accepted=0,gpuMs=reference["callMs"],
                    draftMs=trial.elapsed_ms,expired=False,bypassed=True,skipReason="prefix",**summary), text
    probe, candidate, candidate_ids=trial
    if candidate_ids != ids or not same(reference,probe) or candidate != text:
        return dict(status="different-output",stage="initial"), None
    if chat:
        # Mismatched, interrupted and failed trials must not train the
        # bypass policy used by later conversations on this worker.
        if (adaptive(gpu) and not getattr(gpu,"force_stream",False)
                and probe.get("outcome")!="bypassed" and not (cancelled is not None and cancelled.is_set())):
            observe(gpu,probe,probe["callMs"],reference["callMs"],live=True)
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
    if getattr(gpu,"draft_policy","sync") in ("opportunistic","stream","realign"):
        recovery["expired"] = sum(r["outcome"]=="expired" for r in both)
    if getattr(gpu,"draft_policy","sync") in ("stream","realign"):
        recovery.update(stream_stats(both))
        recovery["warmupFirstMs"]=probe["firstContentMs"]
    return dict(status="matched", rows=rows, gpuMs=before, draftMs=after, proposed=proposed,
                accepted=accepted, acceptance=accepted/proposed if proposed else None,
                waitMs=median(r["waitMs"] for r in both), gpuOverDraft=before/after, **recovery), None


def stream_stats(rows):
    used=[r for r in rows if r["transport"]!="none"]
    calls=used+[r["continuation"] for r in used if "continuation" in r]
    return dict(helperCalls=len(calls),bypassed=len(rows)-len(used),
                lateRetriesSkipped=sum(r.get("retrySkipped")=="late" for r in used),
                continuations=len(calls)-len(used),
                skips={k:sum(r.get("skipReason")==k for r in rows) for k in ("short","late","cooldown")},
                firstContentMs=median(r["firstContentMs"] for r in used) if used else None,
                transports={key:sum(r["transport"]==key for r in calls) for key in ("sse","json","fallback")},
                stops={key:sum(r["halted"]==key for r in used)
                       for key in ("late","prefix","behind","rejected","cost","limit")},
                interrupted=sum(r["stopped"] for r in calls))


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
    checked=[r for r in both if r.get("firstCompared")]
    if checked:
        result.update(prefixChecks=len(checked),firstMismatch=sum(r["firstCommon"]<r["firstCompared"] for r in checked),
                      initialCommonTokens=sum(r["firstCommon"] for r in checked),
                      initialComparedTokens=sum(r["firstCompared"] for r in checked))
    if all("snapshotLimitBytes" in r for r in both):
        result.update(minLimitBytes=min(r["snapshotLimitBytes"] for r in both),
                      maxLimitBytes=max(r["snapshotLimitBytes"] for r in both))
    if any("firstAt" in r for r in both):
        result.update(realigned=sum(bool(r.get("rebasedAt")) for r in both),
                      delayedMismatch=sum(r.get("rebasedAt",0)>r.get("firstAt",0) for r in both))
    if all("saveStatus" in r for r in both):
        result.update(saveReasons={v:sum(r["saveStatus"]==v for r in both) for v in sorted({r["saveStatus"] for r in both})},
                      restoreReasons={v:sum(r["restoreStatus"]==v for r in both) for v in sorted({r["restoreStatus"] for r in both})},
                      maxRequiredBytes=max(r["requiredBytes"] for r in both),
                      restoreMs=sum(r["restoreMs"] for r in both))
    if all("transport" in r for r in both):
        for key in ("requestMs","placementMs"):
            if key in result:
                result[key]+=sum(r["continuation"][key] for r in both if "continuation" in r)
        result.update(stream_stats(both))
    if all("outcome" in r for r in both):
        result["outcomes"] = {key:sum(r["outcome"]==key for r in both)
                              for key in ("too-short","expired","no-offer","rejected","accepted","bypassed")}
    return result


def template_probe(client):
    """Same question, limit and session. A request option does not prove support."""
    messages,_=benchmark_cases.task("count",None)
    rows=[]
    outputs=[]
    for fast in (False,True,True,False):
        pieces=[]
        def collect(piece):
            pieces.append(piece)
            return True
        row=client.stream(messages,32,collect,fast=fast)
        rows.append(dict(row,disableThinkingRequested=fast))
        outputs.append("".join(pieces))
    valid=all(row["transport"]=="sse" and not row["stopped"] for row in rows)
    return dict(rows=rows,comparable=valid,
                defaultFirstMs=median(rows[i]["firstContentMs"] for i in (0,3)) if valid else None,
                requestedFirstMs=median(rows[i]["firstContentMs"] for i in (1,2)) if valid else None,
                defaultRepeat=outputs[0]==outputs[3],requestedRepeat=outputs[1]==outputs[2],
                sameOutput=len(set(outputs))==1)


def execute(chat, moe=False, policy="stream", *, check_stream=False, assist=None):
    import pwd
    import xdna_pair as pair
    fast=policy=="fast-stream"
    guard=policy=="adaptive-realign"
    if guard:
        policy="realign"
    force=fast or policy=="force-stream"
    if force:
        policy="stream"
    report = dict(schema="studio-xdna-draft-3",policy=policy,forceStream=force,status="incomplete",stage="account",
                  target=g.MOE if moe else g.DENSE,helper=HELPER,fastStream=fast,draftBudget=32 if fast else 256 if policy in ("stream","realign") else LIMIT)
    if guard:
        report["adaptiveRealign"]=True
    if check_stream:
        report=dict(schema="studio-xdna-stream-1",helper=HELPER,status="incomplete",stage="account")
    if check_stream=="template":
        report.update(schema="studio-xdna-template-1",budget=32)
    if assist:
        report=dict(schema="studio-xdna-context-1",helper=HELPER,target=g.MOE,status="incomplete",stage="account")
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
                if check_stream=="template":
                    report["stage"]="template"
                    report.update(template_probe(client))
                    report.pop("stage")
                    return dict(report,status="template-checked")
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
        if assist:
            import xdna_context
            report["stage"]="context-input"
            if assist in ("check","source"):
                evidence=benchmark_cases.retrieve("rag",benchmark_cases.QUERY)
                question=benchmark_cases.QUESTION
                hits=evidence["hits"]
            else:
                question,hits=xdna_context.read_input(sys.stdin.buffer)
        elif chat:
            report["stage"]="input"
            raw = sys.stdin.buffer.read(16385)
            if not 0 < len(raw) <= 16384:
                return report
            messages = [dict(role="system",content="You are a helpful assistant."),
                        dict(role="user",content=raw.decode("utf-8").strip())]
            pack_messages(messages)
        with ExitStack() as stack:
            report["stage"]="gpu-ready"
            gpu, info = pair.open_gpu(stack,moe,text_draft=not assist)
            info.pop("workload",None)  # open_gpu defaults to the independent-pair task
            report["gpu"] = info
            if gpu is None:
                return report
            if assist:
                report["stage"]="context"
                stats,answer=xdna_context.assist(gpu,provider,question,hits,direct=assist in ("source","input"))
                report.update(stats)
                if assist in ("check","source"):
                    report.update(benchmark_cases.evidence_score(answer))
                else:
                    print(json.dumps({"answer":answer},ensure_ascii=True))
                report.pop("stage")
                return dict(report,status="context-complete")
            if hasattr(gpu,"draft_protocol"):
                report["targetTemplate"]="qwen4-reasoning-off" if moe else "qwen3-empty-think"
                report["helperTemplate"]="request-no-thinking" if fast else "provider-default"
                gpu.draft_policy = policy
                gpu.adaptive_realign = guard
                gpu.force_stream = force
                gpu.fast_stream = fast
                report["tokenAudit"]=getattr(gpu,"draft_diagnostics",False) is True
                report["draftRevision"]=2 if getattr(gpu,"draft_v2",False) is True else 1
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


def acceleration_comparison(raw, guarded):
    """Compare completed, internally validated trials, never private text."""
    for data in (raw,guarded):
        if (data["target"]!=g.MOE or data["policy"]!="realign" or data["forceStream"]
                or set(data["cases"])!=set(TASKS+("moe",))):
            raise ValueError("unexpected accelerated workload")
    if raw.get("adaptiveRealign") or guarded.get("adaptiveRealign") is not True:
        raise ValueError("missing adaptive control")
    matches=0
    for name in raw["cases"]:
        a,b=(r["cases"][name]["rows"] for r in (raw,guarded))
        if len(a)!=len(ORDER) or len(b)!=len(ORDER):
            raise ValueError("incomplete trials")
        for mode,left,right in zip(ORDER,a,b):
            if mode!=left["mode"] or mode!=right["mode"] or not same(left,right):
                raise ValueError("inconsistent trials")
            matches+=1
    before,after=(r["summary"] for r in (raw,guarded))
    return dict(matchedRows=matches,rawCalls=before["helperCalls"],adaptiveCalls=after["helperCalls"],
                rawLatencyChangePct=before["latencyChangePct"],adaptiveLatencyChangePct=after["latencyChangePct"],
                adaptiveBypasses=after["bypassed"],lateRetriesSkipped=after["lateRetriesSkipped"],
                adaptiveAccepted=after["accepted"],adaptiveProposed=after["proposed"])


def suite(*, focused=False, acceleration=False):
    """Fixed public cases, fresh worker per policy, no management operations."""
    report=dict(schema="studio-xdna-suite-1",status="incomplete",runs={})
    if acceleration:
        report["schema"]="studio-xdna-acceleration-1"
    for key,options,expected in (
            ("stream-stop",dict(check_stream=True),"stream-ready"),
            ("template",dict(check_stream="template"),"template-checked"),
            ("context",dict(assist="check"),"context-complete"),
            ("source",dict(assist="source"),"context-complete"),
            ("snapshot",dict(policy="snapshot"),"matched"),
            ("stream",dict(policy="stream"),"matched"),
            ("fast-stream",dict(policy="fast-stream"),"matched"),
            ("realign",dict(policy="realign"),"matched"),
            ("adaptive",dict(policy="adaptive-realign"),"matched")):
        if acceleration and key in ("template","snapshot","stream","fast-stream"):
            continue
        if not acceleration and key in ("source","adaptive"):
            continue
        if focused and key in ("template","stream","fast-stream"):
            continue
        print(key,file=sys.stderr,flush=True)
        result=execute(False,True,**options)
        report["runs"][key]=result
        if result["status"]!=expected:
            report["failed"]=key
            return report
        if expected=="matched" and not result.get("tokenAudit"):
            report.update(failed=key,reason="need-draft-diagnostics")
            return report
        if expected=="matched" and (focused or acceleration) and result.get("draftRevision")!=2:
            report.update(failed=key,reason="need-draft-revision-2")
            return report
    context=report["runs"]["context"]
    if acceleration:
        source=report["runs"]["source"]
        if (context.get("factsPassed") is not True or source.get("factsPassed") is not True
                or source.get("rankingStatus")!="not-requested" or source.get("chosen")!=[1]):
            return dict(report,failed="source-checks")
        try:
            report["comparison"]=acceleration_comparison(report["runs"]["realign"],report["runs"]["adaptive"])
        except (KeyError,ValueError,TypeError):
            return dict(report,failed="control-parity")
    return dict(report,status="suite-complete",contextFacts=context.get("factsPassed") is True,
                rankingValid=context.get("rankingValid") is True)


if __name__ == "__main__":
    if sys.argv[1:] in (["--suite-moe"],["--check-moe-recovery"],["--check-acceleration"]):
        result=suite(focused=sys.argv[1]=="--check-moe-recovery",acceleration=sys.argv[1]=="--check-acceleration")
        print(json.dumps(result,allow_nan=False))
        raise SystemExit(0 if result["status"]=="suite-complete" else 2)
    if (len(sys.argv) not in (2,3) or sys.argv[1] not in ("--check-stream","--check-template","--bench","--chat","--bench-moe","--chat-moe","--assist-moe","--check-assist","--check-source")
            or len(sys.argv)==3 and (sys.argv[1]!="--bench-moe" or sys.argv[2] not in ("--sync","--snapshot","--opportunistic","--force-stream","--realign","--adaptive-realign","--fast-stream"))):
        raise SystemExit("Use --check-acceleration for adaptive comparisons, --check-moe-recovery for context and recovery, --suite-moe for the full check, --check-stream or --check-template for FLM, --check-assist, --check-source or --assist-moe for context, --bench, --bench-moe [--opportunistic|--force-stream|--sync|--snapshot|--fast-stream|--realign|--adaptive-realign], or --chat[-moe] for BOTH local models.")
    assist={"--check-assist":"check","--check-source":"source","--assist-moe":"input"}.get(sys.argv[1])
    chat = sys.argv[1].startswith("--chat") or assist=="input"
    report = execute(chat,sys.argv[1].endswith("-moe") or bool(assist),sys.argv[2][2:] if len(sys.argv)==3 else "stream",
                     assist=assist,check_stream="template" if sys.argv[1]=="--check-template" else sys.argv[1]=="--check-stream")
    print(json.dumps(report,allow_nan=False),file=sys.stderr if chat else sys.stdout)
    raise SystemExit(0 if report["status"] in ("matched","stream-ready","template-checked","context-complete") else 2)
