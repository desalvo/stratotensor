#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Paired resident runs. Same input IDs, token budget, CPU host and verified GGUF."""
from contextlib import ExitStack
from pathlib import Path
from statistics import median
import argparse
import hashlib
import os
import json
import subprocess
import sys
import struct
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from reference_service import Worker, snapshot_model
from chat_messages import pack_messages
from chat_parity import request
import long_decode
import prefix_groups
import field_trial

CASES = {
    "open": "Explain why leaves are green in simple terms.",
    "excerpt": ("Copy the following sentence exactly. The Aster research archive keeps encrypted backups "
                "for seventeen days after each observation and checks their integrity every Friday morning."),
    "pattern": "Continue this sequence in the same format: A=1, B=2, C=3, D=4, E=5, F=6,",
}
PLANS = [("serial",1),("block",1),("block",2),("draft",2),("layered",2),("digit8",2),("digit16",2)]
EXTRA_CASES = {
    "italian": "Perché il mare è salato? Rispondi in italiano.",
    "code": "Write a short Python function to return the sum of squares of a list.",
    "policy": "Source [S1]: Aster retains backups for 43 days. How long are backups kept? Cite the source.",
}
BUDGET = 24


def inventory(path):
    """Count matrix elements and compiled bytes by original GGML storage."""
    layout={0:(1,4),1:(1,2),30:(1,2),2:(32,18),3:(32,20),6:(32,22),7:(32,24),
            8:(32,34),12:(256,144),13:(256,176),14:(256,210)}
    names={2:"Q4_0",3:"Q4_1",6:"Q5_0",7:"Q5_1",8:"Q8_0",12:"Q4_K",13:"Q5_K",14:"Q6_K"}
    groups={2:20,3:24,6:24,7:28,8:36,12:24,13:28,14:32}
    totals={}
    with path.open("rb") as f:
        magic,v,h,q,k,ff,n,_,_,_,tied=struct.unpack("<8s7I2fI", f.read(48))
        if magic!=b"STRDEC2\0" or not 1<=n<=256 or not q or h%q or tied not in (0,1):
            raise ValueError("invalid STRDEC2")
        def take(rows,cols,project=True):
            kind,=struct.unpack("<I",f.read(4))
            width,size=layout[kind]
            if cols%width:
                raise ValueError("block shape")
            payload=rows*(cols//width)*size
            f.seek(payload,1)
            if project:
                stats=totals.setdefault(names.get(kind,str(kind)),dict(matrices=0,elements=0,packed=0,panel=0))
                stats["matrices"]+=1
                stats["elements"]+=rows*cols
                stats["packed"]+=payload
                stats["panel"]+=((rows+7)//8)*8*(cols//32)*groups.get(kind,0)
        take(v,h,bool(tied))
        take(1,h,False)
        if not tied:
            take(v,h)
        for _ in range(n):
            take(1,h,False)
            for rows in [h,k*(h//q),k*(h//q),h]:
                take(rows,h)
            take(1,h,False)
            take(ff,h)
            take(ff,h)
            take(h,ff)
        if f.tell()!=path.stat().st_size:
            raise ValueError("truncated or trailing data")
    return totals


def llama(ids,limit=BUDGET,cache=False):
    start=time.perf_counter()
    row=request("completion",{"prompt":ids,"n_predict":limit,"temperature":0.0,"top_k":1,
        "top_p":1.0,"min_p":0.0,"repeat_penalty":1.0,"presence_penalty":0.0,
        "frequency_penalty":0.0,"cache_prompt":cache,"stream":False,"return_tokens":True})
    elapsed=time.perf_counter()-start
    return dict(tokens=row["tokens"],wall_seconds=elapsed,timings=row.get("timings",{}))


def single_token(workers,cases,repeats,external=True):
    """Client-side wall time for one returned token. Includes pipe or HTTP overhead."""
    keys = ["digit16-2","previous-digit16-2"] + (["llama.cpp"] if external else [])
    measurements = {}
    for name,ids in cases.items():
        rows = {k:[] for k in keys}
        for rep in range(repeats):
            offset = rep%len(keys)
            for key in keys[offset:]+keys[:offset]:
                if key=="llama.cpp":
                    sample = llama(ids,1)
                    t = sample["timings"]
                    if t["cache_n"] or t["prompt_n"]!=len(ids):
                        raise RuntimeError("single-token prompt mismatch")
                else:
                    start = time.perf_counter()
                    response = workers[key].generate(ids,1)
                    sample = dict(wall_seconds=time.perf_counter()-start,tokens=response["tokens"],
                                  prefill_blocks=response["prefill_blocks"])
                if len(sample["tokens"])!=1 or sample["wall_seconds"]<=0:
                    raise RuntimeError("expected one token")
                rows[key].append(sample)
        first = rows[keys[0]][0]["tokens"]
        if any(s["tokens"]!=first for k in keys[:2] for s in rows[k]):
            raise RuntimeError("changed first ID")
        measurements[name] = dict(prompt_ids=ids,runs=rows,
            external_same_tokens=all(s["tokens"]==first for s in rows["llama.cpp"]) if external else None,
            median_ms={k:median(s["wall_seconds"]*1000 for s in rows[k]) for k in keys})
    return measurements


def measure(workers,cases,external,repeats):
    results={}
    for name,ids in cases.items():
        samples={k:[] for k in workers}
        comparison=[]
        reference=None
        order=list(workers)+(["llama.cpp"] if external else [])
        for rep in range(repeats):
            offset=(rep*len(order)//repeats)%len(order)
            rotated=order[offset:]+order[:offset]
            for k in rotated:
                if k=="llama.cpp":
                    comparison.append(llama(ids))
                    continue
                begin=time.perf_counter()
                row=workers[k].generate(ids,BUDGET)
                row["wall_seconds"]=time.perf_counter()-begin
                approx=workers[k].ready_info["plan"] in ("digit8","digit16")
                if approx and not row["index_bytes"]:
                    raise RuntimeError("missing digit panels")
                if samples[k] and row["tokens"]!=samples[k][0]["tokens"]:
                    raise RuntimeError(f"nondeterministic output on {name} with {k}")
                if not approx and reference is None:
                    reference=row["tokens"]
                if not approx and row["tokens"]!=reference:
                    raise RuntimeError(f"token mismatch on {name} with {k}")
                if row["accepted"]>row["proposed"] or row["refined_rows"]>row["screened_rows"]:
                    raise RuntimeError("counter mismatch")
                if len(row["tokens"])>1:
                    row["decode_tps"]=(len(row["tokens"])-1)/row["decode_seconds"]
                samples[k].append(row)

        summary={}
        for key,rows in samples.items():
            summary[key]={f:median(r[f] for r in rows) for f in (
                "wall_seconds","first_token_seconds","decode_seconds","prefill_and_generate_seconds",
                "proposed","accepted","decode_blocks","prefill_blocks","bridges","bridge_accepts",
                "probe_rejections","pruned_heads","screened_rows","refined_rows","index_bytes")}
            actual=rows[0]["tokens"]
            prefix=next((i for i,(a,b) in enumerate(zip(actual,reference)) if a!=b),min(len(actual),len(reference)))
            summary[key].update(generated=len(actual),same_tokens=actual==reference,common_prefix=prefix,
                                approximate=workers[key].ready_info["plan"] in ("digit8","digit16"),
                                wall_tps=median(len(actual)/r["wall_seconds"] for r in rows))
            if len(actual)>1:
                summary[key]["decode_tps"]=median(r["decode_tps"] for r in rows)
        for key,stats in summary.items():
            if stats["same_tokens"] and "decode_tps" in stats:
                stats["same_output_ratio_to_block2"]=stats["decode_tps"]/summary["block2"]["decode_tps"]
        for key in ("digit8-2","digit16-2"):
            old="previous-"+key
            if old in samples:
                if samples[old][0]["tokens"]!=samples[key][0]["tokens"]:
                    raise RuntimeError(f"changed digit tokens on {name} with {key}")
                if "decode_tps" in summary[key]:
                    summary[key]["paired_gain"]=median(a["decode_tps"]/b["decode_tps"]
                        for a,b in zip(samples[key],samples[old]))
        results[name]=dict(prompt_ids=ids,output_ids=reference,summary=summary,runs=samples,
            llama_cpp=comparison,external_same_tokens=all(r["tokens"]==reference for r in comparison) if external else None)
        print(name,len(ids),len(reference),[(k,round(v.get("decode_tps",0),2)) for k,v in summary.items()],
              "external parity",results[name]["external_same_tokens"],file=sys.stderr,flush=True)
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("sha256")
    parser.add_argument("rust_bin",type=Path)
    parser.add_argument("decoder",type=Path)
    parser.add_argument("--llama",action="store_true",help="also measure pinned loopback llama.cpp on port 8080")
    parser.add_argument("--repeats",type=int,default=3,choices=range(3,21))
    parser.add_argument("--panels-only",action="store_true",help="compare block and digit plans on six prompts")
    parser.add_argument("--forks",action="store_true",help="measure request-local prefix groups instead of extended prompts")
    parser.add_argument("--previous",type=Path,help="paired regression against the previous resident executable")
    args=parser.parse_args()
    context=256 if args.previous else 128
    plans=[("block",2),("digit8",2),("digit16",2)] if args.panels_only else PLANS
    prompts={**CASES,**EXTRA_CASES} if args.panels_only else CASES
    caps=json.loads(subprocess.check_output([args.decoder,"--packed-kernels"],timeout=20))
    kernel="avx2" if caps["avx2"] else "scalar"
    with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
        model=Path(tmp)/"snapshot.gguf"
        snapshot_model(args.model,model,args.sha256)
        def tokenizer(op,raw=b""):
            return subprocess.check_output([args.rust_bin/"strato-tokenize",model,op],input=raw,timeout=60)
        cases={}
        for name,text in prompts.items():
            prompt=pack_messages([{"role":"system","content":"You are a helpful assistant."},
                                  {"role":"user","content":text}])
            ids=list(map(int,tokenizer("chatml",prompt).split()))
            if not ids or len(ids)+BUDGET>context:
                raise RuntimeError("prompt length")
            cases[name]=ids
        ref=Path(tmp)/"decoder.bin"
        with ref.open("xb") as out:
            subprocess.run([args.rust_bin/"strato-export-decoder",model,str(context),"--packed"],
                           stdout=out,timeout=180,check=True)
        eos=json.loads(tokenizer("info"))["eos"]
        profile=inventory(ref)
        workers={}
        runs=[("",args.decoder,plan,n) for plan,n in plans]
        if args.previous:
            runs.extend(("previous-",args.previous,p,n) for p,n in plans if p.startswith("digit"))
        for prefix,executable,plan,n in runs:
            cmd=[executable,ref,"--worker","--packed-kernel="+kernel,"--plan="+plan,"--threads="+str(n)]
            if eos is not None:
                cmd.append("--eos="+str(eos))
            worker=Worker(cmd,context,180)
            stack.callback(worker.close)
            ready=worker.ready_info
            if (ready["plan"],ready["threads"],ready["packed_kernel"])!=(plan,n,kernel):
                raise RuntimeError("plan mismatch")
            if not prefix and plan.startswith("digit") and ready["index_bytes"]!=sum(v["panel"] for v in profile.values()):
                raise RuntimeError("compiled storage mismatch")
            workers[prefix+plan+("-" if plan.startswith("digit") else "")+str(n)]=worker
            worker.generate(cases["open"][:4],2)
        if args.llama:
            llama(cases["open"][:4])
        results=measure(workers,cases,args.llama,args.repeats)
        latency = {}
        if args.previous:
            # One longer, fixed prompt from the same existing IDs. No prefix cache.
            longer = (cases["policy"]*6)[:192]
            latency = single_token(workers,dict(cases,long192=longer),args.repeats,args.llama)
        extended = None
        branches = None
        fields = None
        if args.forks:
            if not args.previous or not args.panels_only:
                raise ValueError("use --previous and --panels-only for fork comparisons")
            def encode(text):
                packed=pack_messages([{"role":"system","content":"You are a helpful assistant."},
                                      {"role":"user","content":text}])
                return list(map(int,tokenizer("chatml",packed).split()))
            inputs=prefix_groups.groups(encode)
            if any(not ids or len(ids)+n>context for prompts,n in inputs.values() for ids in prompts):
                raise ValueError("branch prompt length")
            branches=prefix_groups.compare(workers["digit16-2"],workers["previous-digit16-2"],
                                           inputs,llama if args.llama else None)
            def visible_text(ids):
                visible=[t for t in ids if t!=eos]
                raw=" ".join(map(str,visible)).encode("ascii")
                return tokenizer("decode",raw).decode("utf8","replace") if visible else ""
            fields=field_trial.trial(workers["digit16-2"],encode,visible_text)
        elif args.previous:
            extra = {}
            for name,text in long_decode.PROMPTS.items():
                prompt=pack_messages([{"role":"system","content":"You are a helpful assistant."},
                                      {"role":"user","content":text}])
                ids=list(map(int,tokenizer("chatml",prompt).split()))
                if not ids or len(ids)+long_decode.LIMIT>context:
                    raise RuntimeError("extended prompt length")
                extra[name]=ids
            group=dict(workers)
            for key,exe,plan in ((long_decode.DRAFT,args.decoder,"digit16-draft"),
                                 (long_decode.PRIOR_DRAFT,args.previous,"digit16-draft"),
                                 (long_decode.ACT,args.decoder,"digit16-activation")):
                cmd=[exe,ref,"--worker","--packed-kernel="+kernel,"--plan="+plan,"--threads=2"]
                if eos is not None:
                    cmd.append("--eos="+str(eos))
                worker=Worker(cmd,context,180)
                stack.callback(worker.close)
                if (worker.ready_info["plan"],worker.ready_info["threads"])!=(plan,2):
                    raise RuntimeError("draft plan mismatch")
                worker.generate(cases["open"][:4],2)
                group[key]=worker
            extended=long_decode.compare(group,extra,llama if args.llama else None,eos)
            extended["draft_init"]=group[long_decode.DRAFT].ready_info
            extended["activation_init"]=group[long_decode.ACT].ready_info
            for name,row in extended["cases"].items():
                row["diagnostics"]={}
                for key in (long_decode.ACT,"llama.cpp"):
                    if key not in row["runs"]:
                        continue
                    tokens=row["runs"][key][0]["tokens"]
                    visible=tokens[:-1] if tokens[-1]==eos else tokens
                    text=tokenizer("decode"," ".join(map(str,visible)).encode("ascii")).decode("utf8","replace") if visible else ""
                    row["diagnostics"][key]=dict(text=text,**long_decode.diagnostics(name,row["prompt_ids"],tokens,text))
        for row in results.values():
            for k,summary in row["summary"].items():
                ids=row["runs"][k][0]["tokens"]
                summary["text"]=tokenizer("decode"," ".join(map(str,ids)).encode("ascii")).decode("utf8","replace")
            row["text"]=tokenizer("decode"," ".join(map(str,row["output_ids"])).encode("ascii")).decode("utf8","replace")
        print(json.dumps(dict(classification="exploratory-verified-decode",ranking_eligible=False,
            model_sha256=args.sha256,decoder_sha256=hashlib.sha256(args.decoder.read_bytes()).hexdigest(),
            base_commit=os.getenv("STRATO_COMPARE_BASE"),head_commit=os.getenv("STRATO_COMPARE_HEAD"),
            inventory=profile,context=context,single_token=latency,extended=extended,branches=branches,fields=fields,previous_sha256=hashlib.sha256(args.previous.read_bytes()).hexdigest() if args.previous else None,
            prompts=prompts,max_new_tokens=BUDGET,repeats=args.repeats,kernel=kernel,
            initialization={k:w.ready_info for k,w in workers.items()},cases=results),indent=2))


if __name__=="__main__":
    main()
