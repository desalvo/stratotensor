# SPDX-License-Identifier: EUPL-1.2
"""Short, local A/B probes for service latency and same-chat FLM scheduling."""
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from threading import Event, Thread
from time import perf_counter

import xdna_pair
import benchmark_cases
import lemonade_worker as flm
import xdna_draft
import xdna_parallel


def latency(agent):
    # Same prompt, placement, endpoint, template and transport request.
    # ABBA allows for provider warm-up drift. Report actual transports.
    messages, _ = benchmark_cases.task("analysis", None)
    rows = []
    for limit in (32, 16, 16, 32):
        before = flm.device_commands()
        try:
            receipt = flm.stream_draft(agent, messages, limit, lambda _: True, fast=True)
        except flm._StreamFailure as error:
            if error.args != ("flm-empty",):
                raise
            rows.append(dict(limit=limit, state="empty"))
        else:
            commands = flm.command_delta(before, flm.device_commands())
            rows.append(dict(limit=limit, state="complete", firstMs=receipt["firstContentMs"],
                             deviceCommands=commands, stages=receipt.get("stages"),
                             requestMs=receipt["requestMs"], placementMs=receipt["placementMs"],
                             transport=receipt["transport"]))
    result = dict(rows=rows, comparable=False)
    if all(r["state"] == "complete" and r["transport"] == "sse" for r in rows):
        result.update(comparable=True, first32Ms=median(r["firstMs"] for r in (rows[0], rows[3])),
                      first16Ms=median(r["firstMs"] for r in rows[1:3]))
    return result


class DeviceWindow:
    """Fixed-rate sampling inside one call, independent of client DRM records."""
    def __init__(self, snapshot=None):
        self.snapshot = snapshot
        self.client = None
        self.stop = Event()
        self.thread = Thread(target=self._sample, daemon=True)
        self.samples = self.busy = self.command_intervals = self.both = self.ticks = 0
        self.submitted = self.completed = 0
        self.previous = None
        self.scope = None
        self.changed = False
        self.service_us = None

    def add(self, card, commands):
        self.ticks += 1
        busy = False
        if card is not None:
            if self.scope and card["scope"] != self.scope:
                self.changed = True
            self.scope = card["scope"]
            self.samples += 1
            busy = card["percent"] > 0
            self.busy += int(busy)
        delta = flm.command_delta(self.previous, commands) if self.previous else None
        self.previous = commands
        if delta:
            self.command_intervals += 1
            self.submitted += delta["submitted"]
            self.completed += delta["completed"]
            if busy and delta["submitted"] and delta["completed"]:
                self.both += 1

    def _sample(self):
        while self.ticks < 1200 and not self.stop.wait(.1):
            self.add(xdna_pair._busy(), flm.device_commands())

    def __enter__(self):
        import accelerators
        self.service_start = accelerators.service_cpu()
        if self.snapshot:
            self.before = self.snapshot()
        self.add(xdna_pair._busy(), flm.device_commands())
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.add(xdna_pair._busy(), flm.device_commands())
        import accelerators
        self.service_us = accelerators.service_delta(self.service_start,accelerators.service_cpu())
        if self.snapshot:
            # Snapshot outside the timed request. Identities stay in this process.
            after = self.snapshot()
            self.client = {key: accelerators._counter_state(self.before[key], after[key])
                           for key in ("gpu", "npu")}
            self.before = None

    def report(self):
        return dict(scope="device-only", serviceCpuUs=self.service_us, intervalMs=100, samples=self.ticks, endpoints=True,
                    missingIntervals=max(0,self.ticks-1-self.command_intervals),
                    gpuReadings=self.samples, gpuBusyReadings=self.busy if not self.changed else None,
                    xdnaIntervals=self.command_intervals,
                    submitted=self.submitted if self.command_intervals else None,
                    completed=self.completed if self.command_intervals else None,
                    coincidentIntervals=self.both if not self.changed and self.command_intervals else None)


def score(record):
    # Latest user question is 1. Only 3 and 4 carry the observatory details.
    # Measure relevance over earlier messages, excluding the mandatory 1.
    selection = record.get("outline")
    if not selection:
        return dict(valid=False, exact=False)
    previous = set(selection["sources"]) - {1}
    hits = len(previous & {3, 4})
    return dict(valid=True, intentCorrect=selection["intent"] == "summary",
                relevant=hits, irrelevant=len(previous)-hits, recall=hits/2,
                precision=hits/max(1,len(previous)), exact=previous=={3,4})


def conversation(gpu, provider, pool):
    # Real target replies, no pasted assistant turns, no external histories.
    turns = [dict(role="system",content="You are a helpful assistant.")]
    for question in ("Our observatory has two 4 TB disks and a 300 W power limit.",
                     "The observatory must retain each night's images for 15 days.",
                     "Unrelated topic: the cafeteria closes at 14:00."):
        turns.append(dict(role="user",content=question+" Acknowledge briefly."))
        _, text, _ = xdna_draft.turn(gpu, provider, pool, turns, 32, "gpu")
        if not text.strip():
            raise ValueError("empty history")
        turns.append(dict(role="assistant",content=text))
    turns.append(dict(role="user",content=(
        "Summarize only the observatory hardware, power and retention constraints from our "
        "earlier messages. Explain how to estimate the maximum daily volume and give a "
        "detailed plan for verifying that the storage and power limits are respected.")))
    return turns, 192


def evidence(rows, controls):
    # A quiet control makes correlated activity more informative but never
    # substitutes for a DRM client counter. Missing samples are not zeroes.
    windows = [row["deviceWindow"] for row in rows]
    def measured(w):
        return (w["submitted"] is not None and w["completed"] is not None
                and w["coincidentIntervals"] is not None and not w["missingIntervals"]
                and w["gpuReadings"] == w["samples"])
    coverage = all(measured(w) for w in windows + controls)
    clients = all(row["clientCounters"] and row["clientCounters"]["gpu"] in ("active","cycles")
                  and row["clientCounters"]["npu"] == "active" for row in rows)
    quiet = all(not (w["submitted"] or w["completed"]) for w in controls) if coverage else None
    correlated = all(w["coincidentIntervals"] > 0 for w in windows) if coverage else None
    measured_service = all(w.get("serviceCpuUs") is not None for w in windows+controls)
    separated = (min(w["serviceCpuUs"] for w in windows)>max(w["serviceCpuUs"] for w in controls)
                 if measured_service and controls and windows else None)
    return dict(serviceCpuAboveControls=separated, completeDeviceWindows=coverage, controlsQuiet=quiet, coincidentInEveryProbe=correlated,
                clientActivityConfirmed=clients,
                gpuBusyObserved=any((w["gpuBusyReadings"] or 0)>0 for w in windows),
                npuProgressObserved=any((w["completed"] or 0)>0 for w in windows))


def schedules(gpu, provider, pool, messages, budget, reference, controls, snapshot):
    rows = []
    for schedule in ("batch", "prefix", "prefix", "batch"):
        with DeviceWindow(snapshot) as window:
            record, answer, stats = xdna_parallel.run(
                gpu, provider, pool, messages, budget, reference=reference,
                diagnostic=True, schedule=schedule)
        if record["status"] != "matched" or answer != reference[1]:
            return None
        rows.append(dict(proposed=record["proposed"], accepted=record["accepted"],
                         deviceWindow=window.report(), clientCounters=window.client, **stats))
    result = dict(rows=rows, tokenParity=True)
    for schedule in ("batch", "prefix"):
        trials = [r for r in rows if r["schedule"] == schedule]
        result[schedule] = dict(
            medianMs=median(r["totalMs"] for r in trials),
            accepted=sum(r["accepted"] for r in trials),
            proposed=sum(r["proposed"] for r in trials),
            fasterWithAcceptance=all(xdna_parallel.worthwhile(
                r["accepted"],r["totalMs"],min(controls)) for r in trials))
    return result


def throughput(rows):
    # The unit is a matched pair (one generation plus one preparation).
    # No generated-token rate or accelerator attribution is inferred here.
    valid = len(rows)==4 and all(r["correct"] and r["totalMs"]>0 for r in rows)
    serial = [r["totalMs"] for r in rows if not r["concurrent"]]
    concurrent = [r["totalMs"] for r in rows if r["concurrent"]]
    valid = valid and len(serial)==len(concurrent)==2
    measured = valid and all(r["overlapMs"]>0 for r in rows if r["concurrent"])
    return dict(rows=rows, valid=valid, overlapObserved=measured,
                serialPairsPerSecond=1000/median(serial) if valid else None,
                concurrentPairsPerSecond=1000/median(concurrent) if valid else None,
                speedup=median(serial)/median(concurrent) if measured else None,
                faster=measured and max(concurrent)<.98*min(serial))


def independent(gpu, provider, pool, messages, budget, reference, snapshot, *, hybrid=False):
    tasks = (("Compare the advantages of rail and bus travel.", "compare"),
             ("Summarize this note: the library opens at nine and closes at five.", "summary"))
    rows = []
    if hybrid:
        # Keep the explicit controls on CPU. Exercise a separate pair of
        # less explicit questions through FLM, with a CPU-only comparator.
        tasks += (("How do rail and bus travel differ in cost?", "compare"),
                  ("Condense this note into a line: the store closes at five.", "summary"))
    def prepare(question):
        if hybrid:
            return xdna_parallel.prepare_hybrid(gpu,provider,question)
        return xdna_parallel.prepare_next(gpu,provider,question)
    # ABBA, fresh CPU framing and FLM classification on each pass. No speculative
    # access to a user's next message, queue or previous model output.
    order = [(False,0),(True,0),(True,1),(False,1)]
    if hybrid:
        order += [(False,2),(True,2),(True,3),(False,3)]
    for concurrent, index in order:
        question, expected = tasks[index]
        with DeviceWindow(snapshot) as window:
            begin = perf_counter()
            future = pool.submit(prepare, question) if concurrent else None
            left = perf_counter()
            row, answer, tokens = xdna_draft.turn(gpu, provider, pool, messages, budget, "gpu")
            right = perf_counter()
            pair = future.result() if concurrent else prepare(question)
            prepared, intent, timing, start, end = pair
            total = 1000*(perf_counter()-begin)
        if not (tokens == reference[2] and answer == reference[1] and xdna_draft.same(reference[0], row)):
            return None
        extra = {}
        if hybrid:
            cpu, label, timing_cpu, _, _ = xdna_parallel.prepare_hybrid(gpu,provider,question,cpu_only=True)
            extra.update(cpuOnlyMs=timing_cpu["nextMs"],cpuCorrect=bool(cpu) and label==expected)
        rows.append(dict(case=index, concurrent=concurrent, **extra, totalMs=total, gpuMs=row["callMs"],
                         outputSha256=row["output"], correct=bool(prepared) and intent == expected,
                         overlapMs=1000*max(0,min(right,end)-max(left,start)), preparation=timing,
                         clientCounters=window.client, deviceWindow=window.report()))
    if not hybrid:
        return throughput(rows)
    assisted = rows[4:]
    # Never award an NPU speedup for labels corrected locally. The CPU
    # baseline measures preparation alone, outside the two-job stopwatch.
    paired = [dict(row,correct=row["correct"] and row["preparation"]["helperAgreed"] is True)
              for row in assisted]
    result = throughput(paired)
    result.pop("rows")
    result.update(rows=rows, correctCount=sum(row["correct"] for row in rows),
                  cpuCorrectCount=sum(row["cpuCorrect"] for row in rows),
                  fallbackCount=sum(row["preparation"]["route"]=="fallback" for row in rows),
                  cpuMedianMs=median(row["cpuOnlyMs"] for row in assisted))
    return result


def compare(gpu, provider, snapshot=None):
    rows = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        messages, budget = conversation(gpu, provider, pool)
        control_windows, control_clients = [], []
        def control():
            with DeviceWindow(snapshot) as window:
                result = xdna_draft.turn(gpu, provider, pool, messages, budget, "gpu")
            control_windows.append(window.report())
            control_clients.append(window.client)
            return result
        # Warm the verified private session on a neutral request. No user
        # input, model load, administrative command or saved conversation.
        start = perf_counter()
        warm = xdna_parallel._read(gpu, provider, [dict(role="system",content="You are a helpful assistant."),
                                                    dict(role="user", content="Reply OK.")],
                                   4, xdna_parallel.Window(None,start), start)
        warmup = dict(ms=(perf_counter()-start)*1000, state=warm[-1]["state"] if warm else "late")
        baseline, expected, reference = control()
        for context_only in (False, True, True, False):
            with DeviceWindow(snapshot) as window:
                record, answer, stats = xdna_parallel.run(
                    gpu, provider, pool, messages, budget, context_only=context_only, diagnostic=True,
                    reference=(baseline, expected, reference))
            if record["status"] != "matched" or answer != expected:
                return None
            row = dict(mode="context" if context_only else "incremental",
                       proposed=record["proposed"], accepted=record["accepted"],
                       gpuMs=record["gpuMs"], deviceWindow=window.report(), clientCounters=window.client, **stats)
            if context_only:
                row["relevance"] = score(record)
                local = xdna_parallel.context_fallback(messages)
                row["cpuRelevance"] = score(dict(outline=dict(sources=local,
                    intent=xdna_parallel.context.fallback_intent(messages[-1]["content"]))))
                row["selectionAgreed"] = set((record.get("outline") or {}).get("sources",())) == set(local)
            rows.append(row)
        last, text, ids = control()
        if reference != ids or text != expected or not xdna_draft.same(baseline, last):
            return None
        # Exercise live admission after the fixed comparison. Seed with
        # measured costs only, never pass control output into the helper.
        generated = baseline["decisions"]-int(baseline["stop"]=="eos")
        if not generated:
            return None
        gpu.parallel_cost = dict(remaining=0, baseline=min(baseline["callMs"], last["callMs"])/generated,
                                 until=perf_counter()+120)
        xdna_parallel.observe(gpu, record, stats["totalMs"], None, stats["firstMs"])
        adaptive = []
        for _ in range(2):
            with DeviceWindow(snapshot) as window:
                current, reply, timings = xdna_parallel.run(
                    gpu, provider, pool, messages, budget, reference=(baseline, expected, reference))
            if current["status"] != "matched" or reply != expected:
                return None
            adaptive.append(dict(proposed=current["proposed"], accepted=current["accepted"],
                                 deviceWindow=window.report(), clientCounters=window.client, **timings))
        experiments = {}
        if getattr(gpu, "draft_seed", False) is True:
            ref = (baseline, expected, reference)
            experiments["schedules"] = schedules(gpu, provider, pool, messages, budget, ref,
                                                   [baseline["callMs"],last["callMs"]], snapshot)
            if experiments["schedules"] is None:
                return None
            experiments["independent"] = independent(gpu, provider, pool, messages, budget, ref, snapshot)
            if experiments["independent"] is None:
                return None
            experiments["hybrid"] = independent(gpu, provider, pool, messages, budget, ref, snapshot, hybrid=True)
            if experiments["hybrid"] is None:
                return None
    prepared = [r for r in rows if r["mode"] == "incremental"]
    summaries = [r for r in rows if r["mode"] == "context"]
    controls = [baseline["callMs"], last["callMs"]]
    accepted = sum(r["accepted"] for r in prepared)
    elapsed = median(r["totalMs"] for r in prepared)
    useful = all(xdna_parallel.worthwhile(r["accepted"], r["totalMs"], min(controls))
                 for r in prepared)
    adaptive_ms = median(row["totalMs"] for row in adaptive)
    return dict(**experiments, controlMs=controls, controlWindows=control_windows, controlClients=control_clients,
                rows=rows, warmup=warmup, userTurns=4, activityEvidence=evidence(rows,control_windows),
                adaptive=dict(rows=adaptive, medianMs=adaptive_ms, ratio=adaptive_ms/median(controls),
                              bypasses=sum(not r["helperRequested"] for r in adaptive)),
                performance=dict(fasterWithAcceptance=useful, changePct=100*(elapsed/median(controls)-1),
                                 acceptanceRate=accepted/sum(r["proposed"] for r in prepared)
                                 if any(r["proposed"] for r in prepared) else None),
                outputSha256=baseline["output"], generated=baseline["decisions"]-int(baseline["stop"]=="eos"),
                tokenParity=True, proposed=sum(r["proposed"] for r in prepared),
                accepted=accepted, recommendation="incremental" if useful else "gpu",
                contextSelections=sum(r["state"] == "selected" for r in summaries),
                relevantSelections=sum(r["relevance"]["exact"] for r in summaries),
                correctIntents=sum(r["relevance"].get("intentCorrect",False) for r in summaries),
                incrementalMedianMs=elapsed, incrementalRatio=elapsed/median(controls),
                contextMedianMs=median(r["totalMs"] for r in summaries))
