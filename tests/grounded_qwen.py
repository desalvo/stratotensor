# SPDX-License-Identifier: EUPL-1.2
"""Paired CPU generation using only public fixtures and the real Studio policy."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import benchmark_cases as cases
from chat_messages import pack_messages
from knowledge_index import KnowledgeIndex
from qwen_catalog import LARGE
from rag_plugin import retrieve
from reference_service import Worker

# Position changes, two languages and plausible but inapplicable values.
# A record ID, label or expected answer never enters the system message.
FIXTURES = (
    ("observatory", "Orion archive", "Which permit and capacity are approved for the active Orion archive? "
     "Write one sentence with a source citation. Exclude historical values.",
     ["The retired Orion archive used permit PX127 and stored 61 TB.",
      "The active Orion archive has approved permit AQ385 and capacity 47 TB.",
      "Orion archive proposal only. Permit DB562 and capacity 92 TB were rejected."],
     1, ("AQ385",r"47\s*TB"), ("PX127","DB562","61","92")),
    ("museum", "museo Lario", "Quali sono il codice e il numero di posti del laboratorio attualmente confermato "
     "al museo Lario? Rispondi con una frase e cita la fonte. Escludi gli altri eventi.",
     ["Museo Lario. Il corso annullato aveva codice TR412 e 16 posti.",
      "Museo Lario. L'evento di prova, codice LM550, ha 39 posti.",
      "Museo Lario. Il laboratorio confermato ha codice VR887 e 24 posti disponibili."],
     2, ("VR887",r"24\s*posti"), ("TR412","LM550","16","39")),
)


def prompts(question,hits):
    return json.loads(subprocess.check_output(
        ["node", "tests/grounded_prompt.mjs"], timeout=20,
        input=json.dumps(dict(question=question,hits=hits)).encode()))


def independent(fixture):
    label,query,question,records,position,_,_=fixture
    with tempfile.TemporaryDirectory() as work, KnowledgeIndex(work) as index:
        names=[f"source-{i}" for i in range(len(records))]
        for name,text in zip(names,records):
            index.ingest(name,name,text.encode())
        hits=retrieve(index,query,None,names)["hits"]
        # Reproduce an explicit user selection in a known order.
        by_id={h["source_id"]:h for h in hits}
        if set(by_id)!=set(names):
            raise ValueError("incomplete retrieval")
        ordered=[by_id[name] for name in names]
        if [h["text"] for h in ordered]!=records:
            raise ValueError("record drift")
        return prompts(question,ordered)


def literal(text,fixture):
    _,_,_,_,position,(code,value),others=fixture
    def has(pattern):
        return bool(re.search(r"(?<!\w)(?:"+pattern+r")(?!\w)",text,re.I))
    return dict(identifier=has(code),value=has(value),
                citation=set(re.findall(r"\[S[0-9]+\]",text))=={f"[S{position+1}]"},
                noDistractors=not any(has(word) for word in others))


def suite():
    policy=None
    for fixture in FIXTURES:
        messages=independent(fixture)
        policy=messages[0]["content"]
        yield fixture[0], messages, lambda text,f=fixture:literal(text,f)
    # Use the original four checks and original three excerpts, unchanged.
    # RAG and MCP use identical public inputs here. Count the pair only once.
    paired=[]
    for route in ("rag","mcp"):
        hits=cases.retrieve(route,cases.QUERY)["hits"]
        paired.append(cases.task(route,hits))
    if paired[0]!=paired[1] or paired[0][1]!=192:
        raise ValueError("retrieval paths diverged")
    original=paired[0][0]
    yield "handover", [dict(role="system",content=policy),original[-1]], lambda text:cases.evidence_score(text)["sourceChecks"]


def measure(name,ref,tokenizer):
    engine=Worker(["build/strato-decode",ref,"--worker","--plan=digit16","--threads=4",
                   "--packed-kernel=avx2","--eos=151645"],512,420,3*1024**3)
    report=dict(model=name,sha256=LARGE[name][1][0][1],plan="digit16",budget=192,cases=[])
    try:
        for i,(label,messages,score) in enumerate(suite()):
            item=dict(label=label,userSHA256=hashlib.sha256(messages[-1]["content"].encode()).hexdigest())
            report["cases"].append(item)
            for variant in (("plain","policy") if i%2==0 else ("policy","plain")):
                system=messages[0] if variant=="policy" else dict(role="system",content="You are a helpful assistant.")
                frame=pack_messages([system,messages[1]])
                ids=list(map(int,subprocess.check_output([*tokenizer,"chatml"],input=frame,timeout=30).split()))
                if not ids or len(ids)+192>512:
                    raise ValueError("prompt exceeds paired context")
                result=engine.generate(ids,192)
                tokens=result["tokens"]
                eos=tokens[-1]==151645
                if 151645 in tokens[:-1] or not (eos or len(tokens)==192):
                    raise ValueError("unexpected termination")
                output=tokens[:-1] if eos else tokens
                answer=subprocess.check_output([*tokenizer,"decode"],input=" ".join(map(str,output)),
                                               text=True,timeout=30) if output else ""
                checks=score(answer)
                item[variant]=dict(checks=checks,passed=all(checks.values()),eos=eos,
                    promptSHA256=hashlib.sha256(frame).hexdigest(),promptTokens=len(ids),
                    generatedTokens=len(tokens),seconds=result["prefill_and_generate_seconds"],
                    outputSHA256=hashlib.sha256(answer.encode()).hexdigest())
                print("Evidence",label,variant,checks,"EOS",eos,len(tokens),flush=True)
    finally:
        engine.close()
        Path("native-grounding.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    for mode in ("plain","policy"):
        print("Grounded",mode,sum(item[mode]["passed"] for item in report["cases"]),"/",len(report["cases"]))
    if len(report["cases"])!=3 or not all(item["policy"]["passed"] for item in report["cases"]):
        raise AssertionError("Incomplete source checks on native Qwen3")
