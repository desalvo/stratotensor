# SPDX-License-Identifier: EUPL-1.2
"""Opt-in public workloads. One resident model per device. No policy writes."""
from hashlib import sha256
import math
from statistics import median
from threading import Event
from time import perf_counter

import accelerators as accel
import benchmark_cases
import device_memory
import diagnose
import flm_probe
import ggml_field as ggml
import heterogeneous
import lemonade_worker as flm
import xdna_parallel

SAMPLES = 20
HISTORY = (256, 1024, 3072)


def distribution(values):
    seq = list(values)
    if not seq or any(type(v) not in (int,float) or not math.isfinite(v) or v < 0 for v in seq):
        raise ValueError("invalid observations")
    mid = len(seq)//2
    return dict(n=len(seq), median=median(seq), p95=sorted(seq)[math.ceil(.95*len(seq))-1],
                early=median(seq[:mid] or seq), late=median(seq[mid:]))


def wins(control, candidate, metric, guard):
    # Nearest-rank p95. Require the gain in both halves of a balanced run.
    a,b = control[metric],candidate[metric]
    return (a["n"] == b["n"] >= SAMPLES and
            all(0 < b[k] <= .95*a[k] for k in ("median","early","late")) and
            all(0 < candidate[k]["p95"] <= 1.05*control[k]["p95"] for k in guard))


def alternate(a,b):
    return (a,b,b,a)*(SAMPLES//2)


def chat(engine, messages, budget, scope="", signal=None):
    seen = []
    def first():
        seen.append(perf_counter())
        if signal is not None:
            signal.set()
    engine.on_first = first
    try:
        start = perf_counter()
        reply = engine.complete(engine.name,engine.backend,messages,budget,scope=scope)
        end = perf_counter()
    finally:
        engine.on_first = None
    ids, out = engine.audit_ids
    count = reply["native_generated_tokens"]
    stop = reply["finish_reason"]
    if (len(seen)!=1 or not start < seen[0] <= end or not ggml.valid_ids(ids,4096-budget)
            or not ggml.valid_ids(out,budget) or len(ids)!=reply["prompt_tokens"]
            or len(out)!=count+int(stop=="eos") or engine.timings["ggmlReset"]):
        raise ValueError("generation evidence")
    row = dict(inputSha256=ggml.digest(ids),outputSha256=ggml.digest(out),inputCount=len(ids),
               generated=count,stop=stop,reused=reply["reused_tokens"],firstMs=1000*(seen[0]-start),
               callMs=1000*(end-start),kernelFirstMs=engine.timings["firstMs"])
    return reply["text"], row


def seed(padding):
    return [dict(role="system",content="Read the observation log. Follow the final instruction."),
            dict(role="user",content="Site A. Measurements in order." + " x"*padding +
                 "\nAcknowledge this log with the single word OK.")]


def turn(engine, padding, edit, reuse, serial):
    scope = f"{serial:064x}"
    messages = seed(padding)
    answer, initial = chat(engine,messages,8,scope)
    if initial["reused"] or not answer.strip() or "\ufffd" in answer:
        raise ValueError("unclean conversation")
    if edit:
        messages[1]["content"] = messages[1]["content"].replace("Site A","Site B",1)
    follow = messages + [dict(role="assistant",content=answer),benchmark_cases.task("analysis",None)[0][-1]]
    before = device_memory.available()
    _, row = chat(engine,follow,192,scope if reuse else "")
    after = device_memory.available()
    expected = initial["inputCount"]+initial["generated"]-int(initial["stop"]=="length")
    if (edit or not reuse) and row["reused"]:
        raise ValueError("unexpected retained state")
    hit = (row["reused"]==expected if engine.moe else row["reused"]>0)
    return dict(row,initialSha256=initial["outputSha256"],history=initial["inputCount"],
                hit=hit,availableBytes=min(before,after) if None not in (before,after) else None)


def followups(engine):
    # Calibrate with the actual model tokenizer and report actual counts.
    _, probe = chat(engine,seed(16),8)
    serial = 0
    cases = []
    for size in HISTORY:
        padding = max(0,size-probe["inputCount"]+16)
        for edit in (False,True):
            rows = {"full":[],"scoped":[]}
            for mode in ("full","scoped",*alternate("full","scoped")):
                serial += 1
                row = turn(engine,padding,edit,mode=="scoped",serial)
                rows[mode].append(row)
            signatures = {(r["initialSha256"],r["history"],r["inputSha256"],r["outputSha256"],
                           r["generated"],r["stop"]) for arm in rows.values() for r in arm}
            case = dict(target=size,edited=edit,parity=len(signatures)==1)
            for mode, samples in rows.items():
                measured = samples[1:]
                arm = dict(samples[0])
                arm.update({k:distribution(r[k] for r in measured)
                            for k in ("firstMs","kernelFirstMs","callMs","reused")})
                mem = [r["availableBytes"] for r in measured]
                arm.update(hits=sum(r["hit"] for r in measured),
                           availableBytes=min(mem) if None not in mem else None)
                case[mode]=arm
            case["eligible"] = (case["parity"] and not edit and case["scoped"]["hits"]==SAMPLES
                                and abs(case["full"]["history"]-size)<=8 and case["full"]["generated"]==192
                                and wins(case["full"],case["scoped"],"callMs",("callMs","firstMs")))
            cases.append(case)
    return dict(cases=cases,parity=all(c["parity"] for c in cases),budget=192,
                measuredPerArm=SAMPLES,modelMiB=engine.buffer_mib,exactAppendOnly=engine.moe)


def document(index, variant):
    # Cross both documents with both label mappings. Neither class nor
    # position predicts a valid response. Never put the expected label in a hint.
    invoice = index%2==0
    swap = index%4>=2
    text = "Invoice for two camera lenses, payment due Friday." if invoice else "Snow tomorrow with a cold wind."
    labels = "weather=1 invoice=2" if swap else "invoice=1 weather=2"
    rule = "Classify the document. "+labels+". Return a single digit only."
    expected = "1" if invoice != swap else "2"
    if variant=="compact":
        return [dict(role="user",content=rule+"\n"+text+"\n/no_think")],expected
    return [dict(role="system",content=rule), dict(role="user",content=text)],expected


def classify(provider, index, variant):
    messages, expected = document(index,variant)
    chunks, trace = [], {}
    before = perf_counter()
    try:
        r = flm.stream_draft(provider,messages,16,lambda chunk: chunks.append(chunk) is None,
                             fast=True,trace=trace)
    except flm._StreamFailure as exc:
        if exc.args != ("flm-empty",):
            raise
        return dict(valid=False,correct=False,state="empty",elapsedMs=1000*(perf_counter()-before))
    text = "".join(chunks).strip()
    valid = text in ("1","2")
    trace["reasoningObserved"] |= "<think>" in text or "</think>" in text
    return dict(valid=valid,correct=valid and text==expected,state=r["transport"],stages=r["stages"],
                firstContentMs=r["firstContentMs"],elapsedMs=1000*(perf_counter()-before),
                placementMs=r["placementMs"],requestMs=r["requestMs"],**trace)


def templates(provider):
    original = flm_probe.endpoint(provider)
    if not original:
        return dict(verified=False,eligible=False)
    aliases, info = original
    # Only identities, hashes and timing data leave this process.
    template = info.get("chat_template")
    digest = lambda s: sha256(s.encode()).hexdigest() if isinstance(s,str) and s else None
    provider.keep_draft_http = True
    arms = {"split":[],"compact":[]}
    try:
        for mode in alternate("split","compact"):
            rows = arms[mode]
            if len(rows)%2==0:
                cached = vars(provider).pop("_draft_http", None)
                if cached:
                    cached[0].close()
            row = classify(provider,len(rows),mode)
            if flm_probe.identity(flm_probe.endpoint(provider))!=flm_probe.identity(original):
                return dict(verified=False,eligible=False)
            rows.append(row)
    finally:
        provider.keep_draft_http = False
        cached = vars(provider).pop("_draft_http",None)
        if cached:
            cached[0].close()
    result = {}
    for mode, rows in arms.items():
        fresh = [r for r in rows if r["state"]=="sse" and not r["stages"]["reused"]]
        reused = [r for r in rows if r["state"]=="sse" and r["stages"]["reused"]]
        result[mode] = dict(rows=rows,correct=sum(r["correct"] for r in rows),valid=sum(r["valid"] for r in rows),
                            elapsedMs=distribution(r["elapsedMs"] for r in rows),
                            fresh=distribution(r["requestMs"] for r in fresh) if fresh else None,
                            reused=distribution(r["requestMs"] for r in reused) if reused else None)
    return dict(verified=True,modelSha256=digest(aliases[0]),backendSha256=digest(aliases[1]),
                templateSha256=digest(template),arms=result,
                eligible=all(r["correct"] and r["state"]=="sse" and not r["reasoningObserved"]
                             for arm in arms.values() for r in arm)
                and wins(result["split"],result["compact"],"elapsedMs",("elapsedMs",)))


def scheduled(engine,provider,mode,index):
    gate = Event() if mode=="staggered" else None
    messages, budget = benchmark_cases.task("analysis",None)
    clients = {}
    def gpu():
        before = accel._sample(engine,"gpu")[0]
        begin = perf_counter()
        row = chat(engine,messages,budget,signal=gate)[1]
        finish = perf_counter()
        clients["gpu"] = accel._counter_state(before,accel._sample(engine,"gpu")[0])
        return row,begin,finish
    def npu():
        before = accel._sample(provider,"npu")[0]
        begin = perf_counter()
        row = classify(provider,index,"compact")
        finish = perf_counter()
        clients["npu"] = accel._counter_state(before,accel._sample(provider,"npu")[0])
        return row,begin,finish
    with diagnose.DeviceWindow() as window:
        start = perf_counter()
        # The local intent is always authoritative. The document is independent.
        local = xdna_parallel.local_intent(messages[-1]["content"])[0]
        jobs = [("gpu",gpu)] if mode=="chat" else [("gpu",gpu),("npu",npu)]
        result = heterogeneous.execute(jobs,first_gpu=gate,serial=mode=="serial")
        end = perf_counter()
    row,left,right = result[0]
    if row["reused"]:
        raise ValueError("unmatched chat")
    entry = dict(mode=mode,chatMs=1000*(right-start),firstMs=1000*(left-start)+row["firstMs"],
                 batchMs=1000*(end-start),
                 outputSha256=row["outputSha256"],inputSha256=row["inputSha256"],generated=row["generated"],
                 intentSha256=sha256(local.encode()).hexdigest(),device=window.report(),clients=clients)
    if mode!="chat":
        doc,begin,finish = result[1]
        entry.update(correct=doc["correct"],formatValid=doc["valid"],documentMs=1000*(finish-begin),
                     overlapMs=1000*max(0,min(right,finish)-max(left,begin)),
                     submittedMs=1000*(begin-start),transport=doc["state"])
    return entry


def schedules(engine,provider):
    modes = ("chat","serial","parallel","staggered")
    rows = {k:[] for k in modes}
    for i in range(-1,SAMPLES):
        order = modes if i%2==0 else modes[::-1]
        for mode in order:
            row = scheduled(engine,provider,mode,max(0,i))
            if i>=0:
                rows[mode].append(row)
    arms = {}
    for mode, samples in rows.items():
        stats = {k:distribution(r[k] for r in samples) for k in ("chatMs","firstMs","batchMs")}
        if mode!="chat":
            stats["documentMs"]=distribution(r["documentMs"] for r in samples)
        arms[mode]=dict(stats,rows=samples)
    parity = len({(r["inputSha256"],r["outputSha256"],r["intentSha256"],r["generated"])
                  for arm in rows.values() for r in arm})==1
    quality = all(r.get("correct",True) for arm in rows.values() for r in arm)
    active = all(r["clients"]["gpu"] in ("active","cycles") and
                 (r["mode"]=="chat" or r["clients"]["npu"]=="active") for arm in rows.values() for r in arm)
    eligible = [k for k in ("parallel","staggered") if parity and quality and active and
                all(row["overlapMs"]>0 for row in rows[k]) and
                wins(arms["serial"],arms[k],"batchMs",("chatMs","firstMs")) and
                all(arms[k][t]["p95"]<=1.05*arms["chat"][t]["p95"] for t in ("chatMs","firstMs"))]
    return dict(arms=arms,parity=parity,quality=quality,clientActivity=active,eligible=eligible,
                cpuAuthoritative=True,measuredPerArm=SAMPLES)
