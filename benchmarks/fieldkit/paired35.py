# SPDX-License-Identifier: EUPL-1.2
"""ABBA, one 35B model in memory, identical input IDs on both backends."""
from contextlib import closing
import http.client
import json
from time import perf_counter

import ggml_field as g
from sustained import distribution, wins, SAMPLES


FIELDS=("callMs","firstMs","prefillMs","decodeMs","decodeTPS")


def direct_turn(engine):
    seen=[]
    engine.on_first=lambda: seen.append(perf_counter())
    try:
        start=perf_counter()
        ids,row=g.direct(engine,"analysis")
        end=perf_counter()
    finally:
        engine.on_first=None
    if len(seen)!=1 or not start<seen[0]<=end or not 0<engine.timings["prefillCallMs"]<=row["firstMs"]:
        raise ValueError("unmatched first decision")
    row.update(firstMs=1000*(seen[0]-start),callMs=1000*(end-start),
               prefillMs=engine.timings["prefillCallMs"],
               decodeMs=1000*(row["decisions"]-1)/row["decodeTPS"] if row["decodeTPS"] else 0)
    return ids,row


def stream_result(response,ids,budget,start):
    if response.status!=200 or response.getheader("Content-Type","").split(";")[0].strip()!="text/event-stream":
        raise ValueError("missing token stream")
    outputs=[]
    first=None
    limit=1048576
    while limit>0 and perf_counter()-start<180:
        line=response.readline(limit+1)
        if not line or len(line)>limit:
            break
        limit-=len(line)
        if not line.strip() or line.startswith(b":"):
            continue
        if not line.startswith(b"data:"):
            raise ValueError("unexpected stream framing")
        event=json.loads(line[5:])
        now=perf_counter()
        if event["tokens_evaluated"]!=len(ids) or event["index"]!=0:
            raise ValueError("wrong stream")
        if event["stop"] is False:
            tokens=event["tokens"]
            if not tokens and not outputs and event["tokens_predicted"]==0:
                continue
            if (not g.valid_ids(tokens,1) or len(outputs)>=budget or
                    event["tokens_predicted"]!=len(outputs)+1):
                raise ValueError("missing or duplicate decision")
            if not outputs:
                first=now
            outputs.extend(tokens)
            continue
        t=event["timings"]
        if (event["stop"] is not True or event["truncated"] is not False or event["tokens"]!=[]
                or first is None or t["cache_n"]!=0 or t["prompt_n"]!=len(ids)
                or event["tokens_predicted"]!=len(outputs) or t["predicted_n"]!=len(outputs)):
            raise ValueError("unmatched reference workload")
        stop={"limit":"length","eos":"eos"}[event["stop_type"]]
        row=g.sample(ids,outputs,stop,budget,now-start,t["prompt_ms"],t["predicted_ms"])
        row.update(firstMs=1000*(first-start),prefillMs=t["prompt_ms"],decodeMs=t["predicted_ms"])
        return row
    raise ValueError("incomplete token stream")


def reference_turn(engine,ids,budget):
    if not g.valid_ids(ids,4096-budget):
        raise ValueError("invalid input")
    start=perf_counter()
    body=dict(prompt=ids,n_predict=budget,temperature=0,repeat_penalty=1.0,
              cache_prompt=False,return_tokens=True,stream=True)
    try:
        with closing(engine.connection(180)) as link:
            link.request("POST","/completion",json.dumps(body).encode(),{"Content-Type":"application/json"})
            with closing(link.getresponse()) as response:
                return stream_result(response,ids,budget,start)
    except http.client.HTTPException as exc:
        raise ValueError("invalid stream") from exc


def measure(factory, cap):
    ids = None
    samples = {"ggml": [], "llama": []}
    starts = []
    signatures = set()
    proof=[]
    for profile in ("ggml", "llama", "llama", "ggml"):
        before = perf_counter()
        with closing(factory(profile)) as engine:
            if engine.layers != 41 or not 0 < engine.buffer_mib <= cap:
                raise g.HipBenchmarkError("placement")
            starts.append(dict(profile=profile, modelMiB=engine.buffer_mib,
                               startupMs=1000*(perf_counter()-before)))
            for n in range(1+SAMPLES//2):
                if profile == "ggml":
                    current, row = direct_turn(engine)
                    if ids is None:
                        ids = current
                    if current != ids:
                        raise ValueError("unstable input")
                else:
                    row = reference_turn(engine, ids, 192)
                if row["prompt"] != g.digest(ids):
                    raise ValueError("unmatched input")
                signatures.add((row["output"], row["decisions"], row["stop"]))
                proof.append(dict(outputSha256=row["output"],decisions=row["decisions"],stop=row["stop"]))
                if n:
                    samples[profile].append(row)
    arms = {}
    for key, rows in samples.items():
        arms[key] = {field:distribution(r[field] for r in rows)
                     for field in FIELDS}
        arms[key]["outputSha256"] = rows[0]["output"]
        arms[key]["rows"]=[{k:r[k] for k in FIELDS} for r in rows]
    parity = len(signatures)==1
    complete = parity and next(iter(signatures))[1:] == (192,"length")
    # Time the first token notification at the harness boundary on both paths.
    return dict(firstSignal="worker-event-vs-sse-token",arms=arms, proof=proof, parity=parity, complete=complete, measuredPerArm=SAMPLES,
                inputSha256=g.digest(ids), inputCount=len(ids), starts=starts,
                budget=192, threads=8, tile=512, layers=41, capMiB=cap,
                eligible=complete and wins(arms["ggml"],arms["llama"],"callMs",("callMs","firstMs")))


def run(plugins,folder,state,name,payload,cap):
    if name != g.MOE or plugins.get(("llamacpp",*g.TARGET[:2])) != g.HIP_BINARY.parent:
        return dict(status="skipped",reason="paired-llama-unavailable",metrics={})
    def factory(profile):
        if profile=="llama":
            return g.Reference(state,name,8,target=g.TARGET,payload=payload,audit_tile=512,
                               audit_no_checkpoints=True)
        return g.Direct(state,name,8,target=g.TARGET,binary=folder/"strato-ggml",
                        digest=None,payload=payload,sampling="graph",audit=(512,False),field_timing=True)
    result=measure(factory,cap)
    if not result["parity"]:
        return dict(status="failed",reason="token-mismatch",metrics=result)
    if not result["complete"]:
        return dict(status="inconclusive",reason="short-reply",metrics=result)
    return dict(status="ok",reason="matched",metrics=result)
