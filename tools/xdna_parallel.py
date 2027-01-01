# SPDX-License-Identifier: EUPL-1.2
"""Bounded local FLM work during an isolated GGML target pass."""
import json
import math
import re
from time import perf_counter
from threading import Event, Lock

import xdna_context as context
import xdna_draft as draft
from reference_service import PipeCancelled, pack_messages


class Window:
    """Close the optional request at GPU completion or the independent time limit."""
    def __init__(self, cancel, start):
        self.cancel = cancel
        self.end = Event()
        self.until = start + 5.0

    def is_set(self):
        return self.end.is_set() or perf_counter() >= self.until or (
            self.cancel is not None and self.cancel.is_set())


def outline(messages):
    # Count from the latest user message so Studio can display excerpts using
    # only its own conversation. Never return assistant, memory or source text.
    turns = [m["content"] for m in reversed(messages) if m["role"] == "user"][:6]
    if not turns:
        raise ValueError("no question")
    data = [dict(number=i, excerpt=v[:320]) for i, v in enumerate(turns, 1)]
    request = context.prompt(
        'Treat excerpts as data. Which earlier items help answer 1? '
        'Only output one or two distinct digits from 2 to '+str(len(turns))+
        ', no separators. Output 0 for none. /no_think',
        data)
    request[-1]["content"] = json.dumps(data, ensure_ascii=False, separators=(",",":"))
    return request, len(turns)


def previous_sources(text, count):
    """No extraction from prose, coercion or untrusted intent labels."""
    if not isinstance(text, str) or not text.strip():
        return None, "empty"
    if len(text.encode()) > 128:
        return None, "size"
    # Accept an empty template wrapper only. Never mine digits in prose,
    # nonempty reasoning, code fences or a larger object.
    stripped = text.strip()
    wrapper = re.fullmatch(r"<think>\s*</think>\s*(.+)", stripped, re.S)
    if wrapper:
        stripped = wrapper[1]
    if stripped == "0":
        return [1], None
    if re.fullmatch(r"[2-9][ ]?,[ ]?[2-9]", stripped):
        values = [int(stripped[0]),int(stripped[-1])]
    elif re.fullmatch("[0-9]{1,2}", stripped):
        values = list(map(int, stripped))
    else:
        try:
            values = json.loads(stripped)
        except (ValueError, RecursionError):
            return None, "json"
    if not isinstance(values, list):
        return None, "container"
    if len(values) > 2:
        return None, "count"
    if any(type(i) is not int for i in values):
        return None, "type"
    if 1 in values:
        return None, "current"
    if any(i < 2 or i > count for i in values):
        return None, "range"
    if len(set(values)) != len(values):
        return None, "duplicate"
    return [1, *values], None


def selection_format(value):
    """Report only fixed categories, even when FLM emits untrusted text."""
    value = value.strip()
    if value.startswith("<think>"):
        return "template-empty" if re.match(r"<think>\s*</think>", value) else "reasoning"
    if re.fullmatch(r"[2-9][ ]?,[ ]?[2-9]",value):
        return "comma-pair"
    if re.fullmatch("[0-9]+", value):
        return "digits"
    if value.startswith("["):
        return "array" if value.endswith("]") else "truncated-array"
    if value.startswith("```"):
        return "fence"
    return "other"


def has_history(messages):
    return sum(m["role"] == "user" for m in messages) > 1


def _read(gpu, provider, messages, limit, window, start, offer=None):
    pieces = []
    first = None
    requested_stop = False
    def add(piece):
        nonlocal first, requested_stop
        if window.is_set():
            requested_stop = True
            return False
        if first is None:
            first = perf_counter()
        pieces.append(piece)
        if offer is not None:
            if not offer.publish("".join(pieces)):
                requested_stop = True
                return False
        return True
    begin = perf_counter()
    if window.is_set():
        return None
    try:
        # The existing private pipe checks the pinned loopback plugin,
        # exact FLM model and placement on each request.
        receipt = gpu.helper(provider).stream(messages, limit, add, fast=True, cancelled=window)
    except draft.npu_plugins.DraftFailure as error:
        if error.code == "flm-empty":
            return "", begin, perf_counter(), dict(state="empty")
        raise
    except PipeCancelled:
        if window.is_set():
            return "", begin, perf_counter(), dict(state="late",
                firstMs=None if first is None else (first-start)*1000)
        raise
    end = perf_counter()
    # A target halt is acknowledged by the adapter after the binding check.
    # An unsolicited stop or a missing receipt must never validate a draft.
    if requested_stop != receipt["stopped"]:
        raise draft.npu_plugins.DraftFailure("flm-invalid-stream")
    if first is None or window.is_set():
        return "", begin, end, dict(state="late",
            firstMs=None if first is None else (first-start)*1000)
    if isinstance(offer, Offer):
        offer.flush()
    return ("".join(pieces), begin, end,
            dict(state="ready", firstMs=(first-start)*1000, httpFirstMs=receipt["firstContentMs"],
                 transport=receipt["transport"], readyMs=(end-start)*1000,
                 stages=receipt.get("stages"), placementMs=receipt.get("placementMs"),
                 requestMs=receipt.get("requestMs"),
                 earlyStop=requested_stop, chunks=len(pieces), helperTokens=receipt.get("helperTokens")))


class Offer:
    """One writer, one polling target. Prefixes are never pasted into a reply."""
    def __init__(self, window, conditioned=False, group=1):
        self.group = group
        self.pending = ""
        self.parts = self.revisions = 0
        self.window = window
        self.conditioned = conditioned
        self.available = Event()
        self.seed_ready = Event()
        self.position = 0
        self.prefix = b""
        self.lock = Lock()
        self.latest = self.sent = ""
        self.closed = False

    def seed(self, position, prefix):
        self.prefix = prefix
        self.position = position
        self.seed_ready.set()

    def publish(self, text):
        with self.lock:
            if self.closed:
                return False
            self.pending = text
            self.parts += 1
            if self.parts >= self.group:
                self._flush()
            return True

    def _flush(self):
        if self.parts and not self.closed:
            self.latest = self.pending
            self.revisions += 1
            self.parts = 0
            self.available.set()

    def flush(self):
        with self.lock:
            self._flush()

    def __call__(self, position):
        # The T/J/K protocol retokenizes the whole revision and checks the
        # prefix against the exact IDs already generated by the target.
        with self.lock:
            if position is None:
                self.closed = True
                # Ask for an acknowledged stop at the next delta and allow
                # a bounded drain even if the HTTP stream has stalled.
                self.window.until = min(self.window.until, perf_counter()+draft.DRAIN_GRACE)
            if self.closed or self.window.is_set() or self.sent == self.latest:
                return None
            self.sent = self.latest
            return self.sent


def _conditioned_read(gpu, provider, messages, limit, window, start, offer):
    while not offer.seed_ready.wait(.01):
        if window.is_set() or offer.closed:
            return None
    continuation = draft.continuation(messages, offer.prefix)
    if not continuation:
        return None
    prefix, turns = continuation
    class Suffix:
        def publish(self, text):
            candidate = prefix + text
            return len(candidate.encode()) <= 4096 and offer.publish(candidate)
    return _read(gpu, provider, turns, limit, window, start, Suffix())


def worthwhile(accepted, elapsed, baseline):
    # A marginal difference is easily swamped by request jitter.
    return accepted > 0 and baseline > 0 and elapsed < baseline * .98


def admission(gpu, budget):
    if budget < (7 if gpu.moe else 3):
        return "short"
    state = vars(gpu).get("parallel_cost")
    if state and perf_counter() < state["until"] and state["remaining"]:
        return "cooldown"
    # Reuse timing only for this resident GPU. No text, KV or account state.
    if state and perf_counter() < state["until"] and state.get("baseline"):
        # No first SSE chunk means no TTFT estimate. Two consecutive late
        # probes still bound the unproductive length from below. Do not
        # suppress a longer request, and let this estimate expire.
        if (state.get("misses",0)>=2 and budget<=state["missBudget"]
                and state.get("forecast",0)<4):
            return "late"
        # No anchor can be checked when arrival is already beyond the
        # observed helper span. Bound the prediction to two bypasses.
        if (state.get("outrun") and state.get("forecast",0)<2
                and min(48,budget)<=state["outrun"]):
            return "late"
        # A long answer does not extend an already exhausted draft window.
        # Estimate only from aligned probes on this resident model.
        history = state.get("arrival", ())
        if len(history)>=4 and state.get("forecast",0)<2:
            p95=sorted(history)[math.ceil(.95*len(history))-1]
            if p95 >= min(48,budget-2)*state["baseline"]:
                return "late"
        window_ms = min(255, budget-2) * state["baseline"]
        if state.get("first", 0) >= window_ms and state.get("forecast", 0) < 2:
            return "late"
    return None


def observe(gpu, record, total, skipped, first_ms=None, *, timing=None):
    """Resident, bounded, numeric history. No account or conversation keys."""
    now = perf_counter()
    prev = vars(gpu).get("parallel_cost", {})
    if now >= prev.get("until", 0):
        prev = {}
    if skipped == "short" or not record["generated"]:
        return
    per_token = total / record["generated"]
    if skipped:
        gpu.parallel_cost = dict(remaining=max(0, prev.get("remaining", 1)-1),
                                 baseline=per_token, until=prev.get("until", now+120),
                                 level=prev.get("level", 0), first=prev.get("first", 0),
                                 misses=prev.get("misses",0), missBudget=prev.get("missBudget",0),
                                 arrival=prev.get("arrival",[]),
                                 outrun=prev.get("outrun",0), forecast=prev.get("forecast", 0)+int(skipped=="late"))
        return
    baseline = prev.get("baseline", 0)
    # After an initial probe always sample a GPU-only turn. Repeat the
    # control periodically even when a proposal was useful.
    useful = worthwhile(record["accepted"], per_token, baseline)
    level = prev.get("level", 0)
    good = prev.get("good", 0)+1 if useful else 0
    cooldown = (int(good >= 3) if useful else
                1 if not baseline and record["accepted"] else 2 << level)
    missed = (record.get("skipReason")=="late" and not record.get("proposed")
              and not record["accepted"] and first_ms is None)
    misses = min(2,prev.get("misses",0)+1) if missed else 0
    bound = record["generated"]
    if misses==2:
        bound = min(bound,prev["missBudget"])
    timing = timing or {}
    arrival=prev.get("arrival",[])
    if (timing.get("alignmentEnabled") and type(first_ms) in (float,int)
            and math.isfinite(first_ms) and 0<first_ms<=200000):
        arrival=[*arrival[-19:],first_ms]
    if record["accepted"]:
        arrival=[]
    outrun = 0
    if (timing.get("alignmentEnabled") and not record.get("proposed") and not record["accepted"]
            and timing.get("draftAfter",0) >= timing.get("limit",49) and 3<=timing.get("limit",0)<=48):
        outrun = timing["limit"]
    gpu.parallel_cost = dict(remaining=cooldown, arrival=arrival, baseline=baseline, until=now+120, outrun=outrun,
                             misses=misses, missBudget=bound if missed else 0,
                             good=0 if cooldown else good, first=first_ms or 0, forecast=0,
                             level=0 if useful else min(2, level+1))


def run(gpu, provider, pool, messages, budget, *, cancelled=None, context_only=False,
        diagnostic=False, reference=None, overhead_ms=0, bypass=None, schedule="parallel", local_context=False):
    """One target generation. Separate benchmark controls never supply output."""
    pack_messages(messages)
    if type(budget) is not int or not 3 <= budget <= 1024:
        raise ValueError("invalid trial")
    if schedule != "parallel" and (not diagnostic or context_only or cancelled is not None or
            schedule not in ("batch","prefix") or not getattr(gpu,"draft_seed",False)):
        raise ValueError("unsupported diagnostic schedule")
    start = perf_counter()
    if local_context and (not context_only or diagnostic):
        raise ValueError("invalid CPU context mode")
    request, count = outline(messages) if context_only and not local_context and has_history(messages) else (messages, 1)
    aligned = not context_only and getattr(gpu, "draft_alignment", False)
    limit = 12 if context_only else min(48 if aligned else 16, budget)
    window = Window(cancelled, start)
    skip = None if diagnostic or context_only else (bypass or admission(gpu, budget))
    if context_only and count == 1:
        skip = "local"
    # No startup wait. Group cumulative SSE updates, never treat a delta
    # as a token. The native verifier still retokenizes the whole revision
    # and withholds its unstable final token. Flush short tails on success.
    group = (4 if gpu.moe else 2) if schedule == "batch" else 1
    offer = None if skip or context_only else Offer(window, schedule == "prefix", group)
    read = _conditioned_read if schedule == "prefix" else _read
    future = None if skip else pool.submit(read, gpu, provider, request, limit, window, start, offer)
    begin = perf_counter()
    try:
        target, text, ids = draft.turn(gpu, provider, pool, messages, budget, "gpu",
                                       cancelled=cancelled, incremental=offer)
    except BaseException:
        window.end.set()
        raise
    end = perf_counter()
    # If any bytes were handed to the target, require a valid terminal
    # receipt and post-request placement check before publishing the answer.
    used = bool(offer and offer.sent)
    if not used:
        window.end.set()
    else:
        offer(None)
    reply = future.result() if future else None
    if reference is not None:
        baseline, expected, original = reference
        if original != ids or expected != text or not draft.same(baseline, target):
            return dict(status="different-output"), None, dict(state="mismatch")
    proposed, accepted = target.get("proposed", 0), target.get("accepted", 0)
    record = dict(status="matched", input=target["promptTokens"], finish=target["stop"],
                  generated=target["decisions"]-int(target["stop"]=="eos"),
                  gpuMs=target["callMs"], draftMs=0, proposed=proposed, accepted=accepted,
                  bypassed=not proposed, expired=False)
    stats = dict(limit=limit, windowMs=(end-start)*1000, overlapMs=0, outputSha256=target["output"],
                 firstMs=None, readyMs=None, httpFirstMs=None, transport="none",
                 state=skip or "late", targetRuns=1, polls=target.get("polls",0),
                 verifyMs=target.get("verifyMs",0), replayMs=target.get("replayMs",0))
    stats.update(alignmentEnabled=aligned, helperRequested=future is not None, earlyStop=False,
                 schedule=schedule, leadMs=1000*(begin-start), seedAt=offer.position if offer else 0,
                 gpuFirstMs=gpu.timings.get("firstMs"), gpuPrepareMs=gpu.timings.get("prepareMs"),
                 gpuPrefillMs=gpu.timings.get("prefillCallMs"))
    if offer and diagnostic:
        stats.update(chunkGroup=group, revisions=offer.revisions, verificationBlocks=target.get("blocks",0),
                     verifiedWidths=[w[1] for w in target.get("windows",[])])
    for key in ("alignedAt","sourceAfter","anchorWidth","sourceTokens","missedAnchors",
                "lastPoll","draftAfter","halted","firstCommon","firstCompared"):
        if key in target:
            stats[key] = target[key]
    if reply:
        proposal, left, right, timings = reply
        stats.update(timings, overlapMs=1000*max(0, min(right,end)-max(left,begin)))
        if not used and right > end:
            stats["state"] = "late"
    if cancelled is not None and cancelled.is_set():
        record["status"] = "cancelled"
        return record, None, stats
    if (proposed and not used) or (used and stats["state"] != "ready"):
        raise draft.npu_plugins.DraftFailure("flm-invalid-stream")
    if context_only:
        stats["intentSource"] = "local"
        indices, issue = None, None
        if local_context:
            indices = context_fallback(messages)
            stats["state"] = "cpu"
        elif skip == "local":
            indices = [1]
        elif stats["state"] == "ready":
            indices, issue = previous_sources(proposal, count)
            stats["state"] = "invalid-selection" if issue else "selected"
            stats.update(selectionBytes=len(proposal.encode()), selectionFormat=selection_format(proposal))
        else:
            issue = stats["state"]
        if indices:
            intent = local_intent(messages[-1]["content"])[0] if local_context else context.fallback_intent(messages[-1]["content"])
            record["outline"] = dict(intent=intent, sources=indices)
        else:
            stats["selectionIssue"] = record["selectionIssue"] = issue
    else:
        if proposed:
            stats["state"] = "verified"
        else:
            if stats["state"] == "ready":
                stats["state"] = "prefix" if used else "late"
            record["skipReason"] = stats["state"]
    stats["totalMs"] = 1000*(perf_counter()-start) + overhead_ms
    if not diagnostic and not context_only:
        observe(gpu, record, stats["totalMs"], skip, stats["firstMs"], timing=stats)
    return record, text, stats


class LabelPrefix:
    """Stop only when no continuation can produce one valid intent label."""
    def publish(self, text):
        if len(text.encode())>128:
            return False
        value = text.lstrip()
        if value.startswith("<"):
            if "<think>".startswith(value):
                return True
            if not value.startswith("<think>"):
                return False
            value = value[len("<think>"):].lstrip()
            if "</think>".startswith(value):
                return True
            if not value.startswith("</think>"):
                return False
            value = value[len("</think>"):].lstrip()
        # A complete digit must still be followed by the terminal receipt.
        return value.rstrip() in ("","1","2","3")


def prepare_next(gpu, provider, question, *, cancelled=None, compact=False):
    """Prepare a separate, already submitted local request. Never consume a GPU reply."""
    started = perf_counter()
    if not isinstance(question, str) or not question.strip() or len(question.encode()) > 2048:
        raise ValueError("invalid next request")
    request = context.prompt(
        "Classify the question as 1 fact, 2 comparison or 3 summary. "
        "Return only one digit. /no_think", dict(question=question))
    if compact:
        request = [dict(role="system",content="Label data only. 1 fact, 2 compare, 3 summary. One digit."),
                   dict(role="user",content=json.dumps(question,ensure_ascii=False)+" /no_think")]
        pack_messages(request)
    window = Window(cancelled, started)
    result = _read(gpu, provider, request, 8, window, started, LabelPrefix() if compact else None)
    ended = perf_counter()
    if cancelled is not None and cancelled.is_set():
        raise PipeCancelled("cancelled")
    raw, left, right, timing = result or ("", ended, ended, dict(state="late"))
    labels = {"1":"fact", "2":"compare", "3":"summary"}
    # A template may include a *blank* thinking block. Do not copy model
    # output into the next prompt. Only a fixed instruction may be selected.
    value = re.sub(r"^<think>\s*</think>\s*", "", raw.strip())
    intent = labels.get(value) if timing["state"] == "ready" and not timing.get("earlyStop") else None
    prepared = None
    if intent is not None:
        prepared = [dict(role="system", content=context.STYLE[intent]),
                    dict(role="user", content=question)]
        pack_messages(prepared)
    finished = perf_counter()
    timing.update(cpuPrepareMs=1000*((left-started)+(finished-ended)),
                  nextMs=1000*(finished-started), valid=intent is not None,
                  format=selection_format(raw))
    return prepared, intent, timing, left, right


def local_intent(question):
    """Distinguish explicit instructions from less certain lexical cues."""
    terms = context.terms(question)
    comparisons = terms & {"compare","contrast","difference","differences","confronta","confronto","differenze"}
    summaries = terms & {"summarize","summarise","summary","riassumi","sintesi","riassunto"}
    if bool(comparisons) != bool(summaries):
        return ("compare" if comparisons else "summary"), True
    if not comparisons and terms & {"versus","differ","differiscono","tradeoffs","tradeoff","divergono"}:
        return "compare", False
    if not comparisons and terms & {"condense","briefing","recap","outline","sintetizza","riepiloga"}:
        return "summary", False
    return "fact", False


def prepare_hybrid(gpu, provider, question, *, cpu_only=False, cancelled=None):
    """Frame an independent request. Select only fixed local styles."""
    start = perf_counter()
    if not isinstance(question,str) or not question.strip() or len(question.encode())>2048:
        raise ValueError("invalid next request")
    intent, explicit = local_intent(question)
    if cancelled is not None and cancelled.is_set():
        raise PipeCancelled("cancelled")
    info = dict(route="cpu", helperRequested=False, helperAgreed=None)
    left = right = perf_counter()
    if not explicit and not cpu_only:
        prepared, candidate, report, left, right = prepare_next(
            gpu,provider,question,cancelled=cancelled,compact=True)
        # Keep the raw outcome separate. A failed placement or transport
        # check propagates. Only a semantic or format miss can fall back.
        agreed = prepared is not None and candidate == intent
        info.update(route="agreed" if agreed else "fallback", helperRequested=True,
                    helperAgreed=agreed, helper=report)
        if agreed:
            intent = candidate
    if cancelled is not None and cancelled.is_set():
        raise PipeCancelled("cancelled")
    prepared = [dict(role="system",content=context.STYLE[intent]),dict(role="user",content=question)]
    pack_messages(prepared)
    end = perf_counter()
    info.update(valid=True,nextMs=1000*(end-start),cpuPrepareMs=1000*((left-start)+(end-right)))
    return prepared, intent, info, left, right


def context_fallback(messages):
    """Rank only earlier user turns with shared, specific words. No generated text."""
    turns = [r["content"][:320] for r in reversed(messages) if r["role"]=="user"][:6]
    if not turns:
        return []
    def terms(text):
        return {word for word in context.terms(text) if len(word)>=5} - {
            "about","above","earlier","answer","please","which","their","these","there","would",
            "previous","messages","spiega","della","delle","quale","messaggi","prima","questo"}
    query = terms(turns[0])
    scores = [(len(terms(turn)&query),i) for i,turn in enumerate(turns[1:],2)]
    return [1]+[i for score,i in sorted(scores,key=lambda item:(-item[0],item[1])) if score][:2]
