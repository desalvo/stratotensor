# SPDX-License-Identifier: EUPL-1.2
"""Opt-in public workloads. One resident model per device. No policy writes."""
from hashlib import sha256
import math
import re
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
    if hasattr(engine,"field_receipt"):
        row.update(engine.field_receipt)
    return reply["text"], row


def seed(padding):
    return [dict(role="system",content="Read the observation log. Follow the final instruction."),
            dict(role="user",content="Site A. Measurements in order." + " x"*padding +
                 "\nAcknowledge this log with the single word OK.")]


def public_log():
    # A separate, non-padded conversation challenges reuse away from the
    # artificial tile lengths without collecting private user inputs.
    records = [f"Station {i%7}, minute {i}, temperature {15+i%11} C, pressure {990+3*i%37} hPa."
               for i in range(48)]
    return [dict(role="system",content="Read the observation log."),
            dict(role="user",content="Site A. Measurements in order.\n"+"\n".join(records)+
                 "\nAcknowledge this log with the single word OK.")]


def turn(engine, padding, edit, reuse, serial, *, change_scope=False, capture=None, varied=False):
    scope = f"{serial:064x}"
    messages = public_log() if varied else seed(padding)
    answer, initial = chat(engine,messages,8,scope)
    if initial["reused"] or not answer.strip() or "\ufffd" in answer:
        raise ValueError("unclean conversation")
    if edit:
        messages[1]["content"] = messages[1]["content"].replace("Site A","Site B",1)
    question = (dict(role="user",content="Compare the first and last readings and state the differences.")
                if varied else benchmark_cases.task("analysis",None)[0][-1])
    follow = messages + [dict(role="assistant",content=answer),question]
    before = device_memory.available()
    follow_scope = f"{serial+1:064x}" if change_scope else scope
    _, row = chat(engine,follow,192,follow_scope if reuse else "")
    if capture is not None:
        capture.append((tuple(engine.audit_ids[1]), tuple(getattr(engine, "field_margins", ()))))
    after = device_memory.available()
    expected = initial["inputCount"]+initial["generated"]-int(initial["stop"]=="length")
    if (edit or change_scope or not reuse) and row["reused"]:
        raise ValueError("unexpected retained state")
    hit = (row["reused"]==expected if engine.moe else row["reused"]>0)
    if row.get("alignedPrefix"):
        # A full final batch may have produced logits. Only the interior
        # batches have identical shape and output masks in a cold follow-up.
        boundary = (initial["inputCount"]-1)//512*512
        if row["reused"] and (row["reused"]>boundary or row["reused"]%512 or
                engine.moe and (row["reused"]!=boundary or not row["checkpointRestored"]
                    or row["checkpointRestored"]!=initial["checkpointSaved"])):
            raise ValueError("invalid aligned reuse")
        hit = row["reused"]>0
        row.update(seedRequired=initial["checkpointRequired"],seedSaved=initial["checkpointSaved"],
                   seedFailed=initial["checkpointFailed"])
    return dict(row,initialSha256=initial["outputSha256"],history=initial["inputCount"],
                hit=hit,availableBytes=min(before,after) if None not in (before,after) else None)


def divergence(a,b):
    # Zero-based decision index. Never retain real token IDs or prompts.
    left,right = a[0],b[0]
    at = next((i for i,(x,y) in enumerate(zip(left,right)) if x!=y),min(len(left),len(right)))
    if at==len(left)==len(right):
        return None
    def gap(pair):
        if at<len(pair[1]) and math.isfinite(pair[1][at]) and pair[1][at]>=0:
            return pair[1][at]
    return dict(index=at,fullGap=gap(a),scopedGap=gap(b))


def replay_case(engine,size):
    # Independent instrumented replay outside all latency distributions.
    varied = size is None
    pad=0
    if not varied:
        _,probe=chat(engine,seed(16),8)
        pad=max(0,size-probe["inputCount"]+16)
    traces=[]
    rows=[turn(engine,pad,False,i>=2,10000+i,change_scope=i==3,capture=traces,varied=varied)
          for i in range(4)]
    if len({r["inputSha256"] for r in rows})!=1:
        raise ValueError("unmatched diagnostic inputs")
    return dict(target=size,history=rows[0]["history"],coldRepeat=divergence(traces[0],traces[1]),
                aligned=divergence(traces[0],traces[2]),scopeChange=divergence(traces[0],traces[3]),
                reused=rows[2]["reused"],changedScopeReused=rows[3]["reused"])


def followups(engine):
    # Calibrate with the actual model tokenizer and report actual counts.
    _, probe = chat(engine,seed(16),8)
    serial = 0
    cases = []
    for size in HISTORY:
        padding = max(0,size-probe["inputCount"]+16)
        for edit in (False,True):
            rows = {"full":[],"scoped":[]}
            traces=[]
            for mode in ("full","scoped",*alternate("full","scoped")):
                serial += 1
                row = turn(engine,padding,edit,mode=="scoped",serial,capture=traces)
                rows[mode].append(row)
            signatures = {(r["initialSha256"],r["history"],r["inputSha256"],r["outputSha256"],
                           r["generated"],r["stop"]) for arm in rows.values() for r in arm}
            differences=[divergence(traces[0],t) for t in traces]
            case = dict(target=size,edited=edit,parity=len(signatures)==1,
                        firstDifferences=[d["index"] if d else None for d in differences],
                        firstMismatch=next((d for d in differences if d),None))
            for mode, samples in rows.items():
                measured = samples[1:]
                arm = dict(samples[0])
                arm.update({k:distribution(r[k] for r in measured)
                            for k in ("firstMs","kernelFirstMs","callMs","reused")})
                mem = [r["availableBytes"] for r in measured]
                arm.update(checkpointFailures=sum(bool(r.get("checkpointFailed") or r.get("seedFailed")) for r in measured),
                           restoredBytes=max(r.get("checkpointRestored",0) for r in measured))
                arm.update(hits=sum(r["hit"] for r in measured),
                           availableBytes=min(mem) if None not in mem else None)
                case[mode]=arm
            case["eligible"] = (case["parity"] and not edit and not any(a["checkpointFailures"] for a in (case["full"],case["scoped"])) and case["scoped"]["hits"]==SAMPLES
                                and abs(case["full"]["history"]-size)<=8 and case["full"]["generated"]==192
                                and wins(case["full"],case["scoped"],"callMs",("callMs","firstMs")))
            cases.append(case)
    return dict(cases=cases,parity=all(c["parity"] for c in cases),budget=192,
                aligned=bool(getattr(engine,"canonical",False)),
                measuredPerArm=SAMPLES,modelMiB=engine.buffer_mib,exactAppendOnly=engine.moe)


# Five distinct pairs. For each pair test both classes under both mappings.
# The scheduling trial uses a disjoint second set.
DOCUMENTS = (
    ("Invoice for two camera lenses, payment due Friday.", "Snow tomorrow with a cold wind."),
    ("Please settle the outstanding balance of 78 euros.", "Rain is expected after noon."),
    ("The bill includes 12 euros of tax.", "Cloudy skies and mild temperatures today."),
    ("Remit the total amount by bank transfer.", "A strong storm is approaching tonight."),
    ("The supplier requests payment within thirty days.", "The forecast calls for frost."),
    ("An overdue invoice is attached.", "Snow is likely early in the morning."),
    ("The remaining balance is payable next week.", "Light rain in the afternoon."),
    ("A tax of 5 euros appears on this receipt.", "Cloudy conditions on the coast."),
    ("Please remit the amount shown below.", "The storm will reach the hills."),
    ("Payment is due in June.", "Expect frost after midnight."),
)
VARIANTS=("split","joined","compact","splitHint")
LABELS=("invoice","weather")
FEATURES=({"invoice","payment","balance","bill","tax","remit","receipt"},
          {"snow","wind","rain","cloudy","storm","forecast","frost"})


def example(index):
    label=index%2
    swap=index%4>=2
    text=DOCUMENTS[index//4][label]
    return text,label,swap


def local_document(text,swap):
    words=set(re.findall("[a-z]+",text.lower()))
    scores=[len(words & words_for_class) for words_for_class in FEATURES]
    if scores[0]==scores[1]:
        return None
    return str(1+int((scores[1]>scores[0])!=swap))


def document(index, variant):
    if variant not in (*VARIANTS,"grammar"):
        raise ValueError("invalid template")
    text,label,swap=example(index)
    labels = "weather=1 invoice=2" if swap else "invoice=1 weather=2"
    rule = "Classify the document. "+labels+". Return a single digit only."
    expected = str(1+int(bool(label)!=swap))
    if variant in ("compact","splitHint"):
        text+="\n/no_think"
    if variant in ("compact","joined"):
        return [dict(role="user",content=rule+"\n"+text)],expected
    return [dict(role="system",content=rule), dict(role="user",content=text)],expected


def classify(provider, index, variant):
    messages,expected=document(index,variant)
    text,label,swap=example(index)
    begin=perf_counter()
    local=local_document(text,swap)
    cpu_ms=1000*(perf_counter()-begin)
    meta=dict(category=LABELS[label],swapped=swap,case=index,cpuCorrect=local==expected,
              cpuMs=cpu_ms,localDigit=int(local) if local else None,expectedDigit=int(expected))
    chunks,trace=[],{}
    before=perf_counter()
    try:
        extra={"binary_choice":True} if variant=="grammar" else {}
        r=flm.stream_draft(provider,messages,16,lambda chunk: chunks.append(chunk) is None,
                           fast=True,trace=trace,**extra)
    except flm._StreamFailure as exc:
        if exc.args not in (("flm-empty",),("grammar-unsupported",)):
            raise
        return dict(valid=False,correct=False,state=exc.args[0],formatIssue=exc.args[0],
                    digit=None,elapsedMs=1000*(perf_counter()-before),**meta)
    answer="".join(chunks).strip()
    valid=answer in ("1","2")
    trace["reasoningObserved"] |= "<think>" in answer or "</think>" in answer
    issue=("none" if valid else "reasoning" if trace["reasoningObserved"] else
           "empty" if not answer else "multiple" if answer.isdigit() else "other")
    return dict(valid=valid,correct=valid and answer==expected,state=r["transport"],stages=r["stages"],
                digit=int(answer) if valid else None,formatIssue=issue,
                firstContentMs=r["firstContentMs"],elapsedMs=1000*(perf_counter()-before),
                placementMs=r["placementMs"],requestMs=r["requestMs"],**trace,**meta)


def candidate(arms):
    options=[(a["elapsedMs"]["median"],name) for name,a in arms.items()
             if len(a["rows"])==SAMPLES and all(r["correct"] and r["valid"]
                 and r["state"]=="sse" and not r.get("reasoningObserved",True) for r in a["rows"])
             and a["digits"]==[SAMPLES//2,SAMPLES//2]]
    return min(options)[1] if options else None


def templates(provider):
    original = flm_probe.endpoint(provider)
    if not original:
        return dict(verified=False,eligible=False)
    aliases, info = original
    # Only identities, hashes and timing data leave this process.
    template = info.get("chat_template")
    digest = lambda s: sha256(s.encode()).hexdigest() if isinstance(s,str) and s else None
    provider.keep_draft_http = True
    capabilities=info.get("supported_parameters")
    modes=VARIANTS
    if info.get("supports_grammar") is True or (isinstance(capabilities,list) and "grammar" in capabilities):
        modes+=("grammar",)
    arms = {k:[] for k in modes}
    try:
        order=tuple(mode for i in range(SAMPLES) for mode in (modes if i%2==0 else modes[::-1]))
        for mode in order:
            rows = arms[mode]
            if len(rows)%2==0:
                cached = vars(provider).pop("_draft_http", None)
                if cached:
                    cached[0].close()
            row = classify(provider,len(rows),mode)
            current=flm_probe.endpoint(provider)
            if (flm_probe.identity(current)!=flm_probe.identity(original)
                    or current[1].get("chat_template")!=template):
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
                            digits=[sum(r["digit"]==v for r in rows) for v in (1,2)],
                            byClass={k:sum(r["correct"] for r in rows if r["category"]==k) for k in LABELS},
                            cpuCorrect=sum(r["cpuCorrect"] for r in rows),
                            cpuMs=distribution(r["cpuMs"] for r in rows),
                            elapsedMs=distribution(r["elapsedMs"] for r in rows),
                            fresh=distribution(r["requestMs"] for r in fresh) if fresh else None,
                            reused=distribution(r["requestMs"] for r in reused) if reused else None)
    winner=candidate(result)
    return dict(verified=True,modelSha256=digest(aliases[0]),backendSha256=digest(aliases[1]),
                templateSha256=digest(template),arms=result,selected=winner,
                grammarAdvertised="grammar" in modes,
                eligible=winner is not None and winner!="split" and result["split"]["correct"]==SAMPLES
                    and wins(result["split"],result[winner],"elapsedMs",("elapsedMs",)))


def binding_matches(provider,proof):
    if not proof or proof.get("selected") not in (*VARIANTS,"grammar"):
        return False
    current=flm_probe.endpoint(provider)
    if not current:
        return False
    aliases,info=current
    def digest(value):
        return sha256(value.encode()).hexdigest() if isinstance(value,str) and value else None
    return (proof["templateSha256"] is not None and proof["modelSha256"]==digest(aliases[0]) and proof["backendSha256"]==digest(aliases[1])
            and proof["templateSha256"]==digest(info.get("chat_template")))


def scheduled(engine,provider,mode,index,variant="split"):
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
        row = classify(provider,index+SAMPLES,variant)
        # A local, independent vote is calculated inside classify. Discard
        # conflicts or malformed output. Ground truth only scores the result.
        row["fallback"]=not row["valid"] or row.get("digit")!=row.get("localDigit")
        row["servedCorrect"]=row.get("cpuCorrect",False) if row["fallback"] else row["correct"]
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
        entry.update(fallback=doc["fallback"],servedCorrect=doc["servedCorrect"],
                     cpuCorrect=doc.get("cpuCorrect",False),cpuMs=doc.get("cpuMs"),
                     case=index+SAMPLES,category=doc.get("category"),digit=doc.get("digit"),
                     correct=doc["correct"],formatValid=doc["valid"],documentMs=1000*(finish-begin),
                     overlapMs=1000*max(0,min(right,finish)-max(left,begin)),
                     submittedMs=1000*(begin-start),transport=doc["state"])
    return entry


def schedule_choice(arms,eligible):
    # First protect interactive latency. Among compliant profiles prefer
    # lower document latency and lower CPU cost when batch times are tied.
    if not eligible:
        return "cpu"
    best=min(arms[k]["batchMs"]["median"] for k in eligible)
    candidates=[k for k in eligible if arms[k]["batchMs"]["median"]<=1.01*best]
    def cost(k):
        a=arms[k]
        cpu=[r["device"].get("serviceCpuUs") for r in a["rows"]]
        contention=median(cpu)/1000 if all(type(t) in (float,int) for t in cpu) else 0
        return (a["documentMs"]["p95"]+contention,a["firstMs"]["p95"])
    return min(candidates,key=cost)


def schedules(engine,provider,proof=None):
    qualified=binding_matches(provider,proof)
    variant=proof["selected"] if qualified else "split"
    modes = ("chat","serial","parallel","staggered")
    rows = {k:[] for k in modes}
    for i in range(-1,SAMPLES):
        order = modes if i%2==0 else modes[::-1]
        for mode in order:
            row = scheduled(engine,provider,mode,max(0,i),variant)
            if i>=0:
                rows[mode].append(row)
    arms = {}
    for mode, samples in rows.items():
        stats = {k:distribution(r[k] for r in samples) for k in ("chatMs","firstMs","batchMs")}
        if mode!="chat":
            stats["documentMs"]=distribution(r["documentMs"] for r in samples)
            stats["correctPerSecond"]=1000*sum(r["correct"] for r in samples)/sum(r["batchMs"] for r in samples)
            stats["fallbacks"]=sum(r["fallback"] for r in samples)
            stats["servedPerSecond"]=1000*sum(r["servedCorrect"] for r in samples)/sum(r["batchMs"] for r in samples)
        arms[mode]=dict(stats,rows=samples)
    parity = len({(r["inputSha256"],r["outputSha256"],r["intentSha256"],r["generated"])
                  for arm in rows.values() for r in arm})==1
    quality = all(r.get("correct",True) for arm in rows.values() for r in arm)
    active = all(r["clients"]["gpu"] in ("active","cycles") and
                 (r["mode"]=="chat" or r["clients"]["npu"]=="active") for arm in rows.values() for r in arm)
    qualified=qualified and binding_matches(provider,proof)
    # A conflict with the CPU control never qualifies an automatic route.
    qualified=qualified and all(not r.get("fallback") for arm in rows.values() for r in arm)
    eligible = [k for k in ("parallel","staggered") if qualified and parity and quality and active and
                all(row["overlapMs"]>0 for row in rows[k]) and
                wins(arms["serial"],arms[k],"batchMs",("chatMs","firstMs")) and
                all(arms[k][t]["p95"]<=1.05*arms["chat"][t]["p95"] for t in ("chatMs","firstMs"))]
    return dict(arms=arms,parity=parity,quality=quality,clientActivity=active,eligible=eligible,
                classification=variant,qualifiedTemplate=qualified,selected=schedule_choice(arms,eligible),
                cpuAuthoritative=True,measuredPerArm=SAMPLES)
