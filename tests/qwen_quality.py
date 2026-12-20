# SPDX-License-Identifier: EUPL-1.2
"""Synthetic public fixtures only. Compare native plans on identical ChatML token IDs."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from benchmark_cases import QUERY, retrieve, task
from chat_messages import pack_messages, unique_object
from qwen_catalog import LARGE
from reference_service import Worker


def inputs():
    # Keep both numeric questions byte-for-byte compatible with portable_cpu.quality.
    for value, order in [(28, range(1,21)), (43, [*range(10,21),*range(1,10)])]:
        facts = " ".join(f"Station {i} has {value if i==11 else 50+i} sensors." for i in order)
        yield "station-"+str(value), pack_messages([
            dict(role="system",content="Reply with the number only."),
            dict(role="user",content=facts+" How many sensors does station 11 have?")]), value
    hits = retrieve("rag", QUERY)["hits"]
    task("rag", hits)  # Validate the unmodified ranked excerpts.
    for i, (identifier, clock) in enumerate([("JX7429","16:40"),("PT6832","08:25"),("RQ1205","21:05")]):
        # Change the source facts and move the relevant record. No answer key in the instructions.
        rows = [dict(h) for h in hits]
        rows[0]["text"] = rows[0]["text"].replace("JX7429",identifier).replace("16:40",clock)
        relevant=rows.pop(0)
        rows.insert(i,relevant)
        context="\n".join("["+r["id"]+"] "+r["text"] for r in rows)
        yield "handover-"+str(i), pack_messages([
            dict(role="system",content="Answer from the supplied records. Return one JSON object only."),
            dict(role="user",content=context+"\nWhat is the production north link handover? "
                 "Use exactly three string fields: identifier (signed release code), time (HH:MM in UTC), "
                 "source (the cited record label without brackets).")]), dict(identifier=identifier,time=clock,source="north")


def correct(text, expected, eos):
    if not eos:
        return False
    if isinstance(expected,int):
        return bool(re.fullmatch(str(expected)+r"[.]?", text.strip()))
    try:
        return json.loads(text,object_pairs_hook=unique_object)==expected
    except (ValueError,RecursionError):
        return False


def measure(name, ref, tokenizer):
    cases=[]
    for label,frame,expected in inputs():
        ids=list(map(int,subprocess.check_output([*tokenizer,"chatml"],input=frame,timeout=30).split()))
        assert ids and len(ids)+48<=512
        cases.append(dict(label=label,promptSHA256=hashlib.sha256(frame).hexdigest(),
                          promptIds=ids,expected=expected,plans={}))
    for plan in ("block","digit16"):
        cmd=["build/strato-decode",ref,"--worker","--plan="+plan,"--threads=4",
             "--packed-kernel=avx2","--eos=151645"]
        engine=Worker(cmd,512,240,3*1024**3)
        try:
            for case in cases:
                row=engine.generate(case["promptIds"],48)
                ids=row["tokens"]
                eos=ids[-1]==151645
                assert 151645 not in ids[:-1] and (eos or len(ids)==48)
                body=ids[:-1] if eos else ids
                answer=subprocess.check_output([*tokenizer,"decode"],input=" ".join(map(str,body)),
                                               text=True,timeout=30) if body else ""
                ok=correct(answer,case["expected"],eos)
                case["plans"][plan]=dict(tokens=ids,text=answer,eos=eos,correct=ok,
                                        seconds=row["prefill_and_generate_seconds"])
                print("Quality",case["label"],plan,"exact",ok,"EOS",eos,flush=True)
        finally:
            engine.close()
    for case in cases:
        a,b=case["plans"].values()
        case["parity"]=a["tokens"]==b["tokens"] and a["text"]==b["text"]
        case["passed"]=case["parity"] and a["correct"] and b["correct"]
    report=dict(schema=1,model=name,sha256=LARGE[name][1][0][1],context=512,budget=48,
                passed=sum(c["passed"] for c in cases),cases=cases)
    Path("native-quality.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Native exact and token parity",report["passed"],"/",len(cases),flush=True)
    if report["passed"]!=len(cases):
        raise AssertionError("Native factual quality or sequence parity failed")
