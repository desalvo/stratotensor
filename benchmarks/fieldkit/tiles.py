# SPDX-License-Identifier: EUPL-1.2
"""Compare gfx1151 FFN variants against RC18 paired decode at two prompt lengths."""
from time import perf_counter

import ggml_field
import native_cooperation as coop
import reference_service as service
from sustained import distribution, wins, SAMPLES


def samples(engine,task,width,graphs,capacity,specialized=False):
    prompt = service.pack_messages([dict(role="system",content="You are a helpful assistant."),
                                    dict(role="user",content=task)])
    rows = []
    for _ in range(1+SAMPLES//2):
        before = perf_counter()
        row = engine.generate("chatml",prompt,32)
        row["wallMs"]=1000*(perf_counter()-before)
        if (row["finish_reason"]!="length" or row["cancelled"] or not row["resident"]
                or len(row["tokens"])!=32 or row["gpu_cpu_overlap"] or not row["gpu_projections"]):
            raise ValueError("invalid native sample")
        rows.append(row)
    ids = {ggml_field.digest([r["prompt_token_ids"], r["tokens"]]) for r in rows}
    def verified(r):
        paired = r["gpu_paired_prefill"]
        return (r["gpu_paired"]>0 and r["gpu_tile_width"]==width
                and (0 < paired <= r["gpu_prefill_fused"] if width else paired==r["gpu_prefill_fused"]==0)
                and r["gpu_tile_specialized"]==(paired-r["gpu_tile_tails"] if specialized else 0)
                and (not specialized or r["gpu_tile_specialized"]>0)
                and r["gpu_graph_capacity"]==capacity and r["gpu_graph_entries"]<=capacity
                and not r["gpu_graph_full"] and not r["gpu_graph_failures"] and bool(r["gpu_graph_runs"])==graphs
                and r["gpu_tile_graphs"]==(paired if graphs else 0))
    data = rows[1:]
    return dict(idsSha256=min(ids),stable=len(ids)==1,inputCount=rows[0]["prompt_tokens"],
                confirmed=all(verified(r) for r in rows),
                firstMs=[r["first_token_seconds"]*1000 for r in data],wallMs=[r["wallMs"] for r in data],
                orderEvidence=[dict(firstCallMs=rows[0]["wallMs"],capacity=capacity,
                                    entries=rows[-1]["gpu_graph_entries"],
                                    specialized=min(r["gpu_tile_specialized"] for r in data),
                                    captures=sum(r["gpu_graph_builds"] for r in rows),
                                    full=sum(r["gpu_graph_full"] for r in data),
                                    tailFull=sum(r["gpu_graph_tail_full"] for r in data),
                                    direct=sum(r["gpu_graph_direct"] for r in data))],
                graphRuns=min(r["gpu_graph_runs"] for r in data),
                graphFailures=sum(r["gpu_graph_failures"] for r in rows),
                registers=rows[0]["gpu_tile_registers"] or None,
                localBytes=rows[0]["gpu_tile_local_bytes"] if rows[0]["gpu_tile_registers"] else None,
                maxBlocksPerCU=rows[0]["gpu_tile_blocks_per_cu"] or None,
                tails=rows[0]["gpu_tile_tails"],logicalWeightBytes=rows[0]["gpu_tile_weight_bytes"],
                logicalInputValues=rows[0]["gpu_tile_input_values"])


def select(arms):
    choices = []
    for index in range(len(arms[0]["samples"])):
        base = arms[0]["samples"][index]
        parity = all(r["stable"] and r["idsSha256"]==base["idsSha256"]
                     for r in (a["samples"][index] for a in arms))
        valid = all(a["placement"]==arms[0]["placement"] for a in arms)
        options = [a for a in arms[1:] if parity and valid and base["confirmed"]
                   and a["samples"][index]["confirmed"] and
                   wins(base,a["samples"][index],"wallMs",("firstMs","wallMs"))]
        best = min(options,key=lambda a:a["samples"][index]["wallMs"]["median"],default=arms[0])
        choices.append(dict(inputCount=base["inputCount"],parity=parity,placementMatched=valid,
                            width=best["width"],graphs=best["graphs"],
                            eligible=bool(options)))
        if "capacity" in best:
            choices[-1].update(capacity=best["capacity"],specialized=best["specialized"])
    return choices


def profiles():
    profiles = [(0,False,128,False)] + [(w,g,128,False) for g in (False,True) for w in (2,4,8)]
    profiles += [(4,True,160,False),(4,False,128,True),(4,True,160,True)]
    return profiles


def compare(args,folder,model,digest):
    variants=profiles()
    tasks = (coop.TASKS[0],"Here are the measurements."+" x"*131+"\n"+coop.TASKS[0])
    arms = {}
    for reverse in (False,True):
        for key in (variants[::-1] if reverse else variants):
            width,graphs,capacity,specialized=key
            opts = dict(coop.setting(1,0,False),STRATO_HIP_PRECISION="accurate",
                        STRATO_HIP_FFN="1", STRATO_HIP_PAIRED="1", STRATO_HIP_PAIRED_WIDTH=str(width),
                        STRATO_HIP_GRAPH_CAPACITY=str(capacity),STRATO_HIP_TILE_FULL=str(int(specialized)),
                        STRATO_HIP_GRAPHS=str(int(graphs)), STRATO_HIP_PREFILL_FFN=str(int(bool(width))),
                        STRATO_HIP_PAIRED_PREFILL=str(int(bool(width))))
            with coop.options(opts), service.ResidentModel(
                    model,digest,args.bin_dir,folder/"decoder",context=512,timeout=600,
                    gpu_target=("hip",args.target,args.device),gpu_state=args.state) as engine:
                info = engine.worker.ready_info
                placement = {k:info[k] for k in (*coop.PLACEMENT,"device_budget_bytes")}
                if placement["gpu_cpu_matrices"]:
                    return dict(status="inconclusive",reason="mixed-projections",metrics=dict(placement=placement))
                rows = [samples(engine,task,width,graphs,capacity,specialized)
                        for task in (tasks[::-1] if reverse else tasks)]
                if reverse:
                    rows.reverse()
            if not reverse:
                arms[key]=dict(width=width,graphs=graphs,capacity=capacity,specialized=specialized,
                               placement=placement,samples=rows)
            else:
                arm = arms[key]
                for left,right in zip(arm["samples"],rows,strict=True):
                    left["stable"] &= right["stable"] and left["idsSha256"]==right["idsSha256"]
                    left["confirmed"] &= right["confirmed"] and arm["placement"]==placement
                    left["orderEvidence"].extend(right["orderEvidence"])
                    left["graphFailures"] += right["graphFailures"]
                    left["graphRuns"] = min(left["graphRuns"],right["graphRuns"])
                    for key in ("firstMs","wallMs"):
                        left[key] = distribution(left[key]+right[key])
    trials = list(arms.values())
    choices = select(trials)
    parity = all(c["parity"] for c in choices)
    confirmed = all(c["placementMatched"] for c in choices) and all(
        r["confirmed"] for a in trials for r in a["samples"])
    return dict(status="failed" if not parity else "ok" if confirmed else "inconclusive",
                reason="token-mismatch" if not parity else "matched" if confirmed else "kernel-unconfirmed",
                metrics=dict(arms=trials,choices=choices,measuredPerArm=SAMPLES,sha256=digest,generated=32))
