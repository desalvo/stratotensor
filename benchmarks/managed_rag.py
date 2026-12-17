#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Paired counterfactual RAG smoke with the pinned model. No real user input."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from native_server_smoke import native_process, port

PREPARE = """
import {ragPrompt} from "./apps/web/knowledge-session.mjs";
import {conversationRequest} from "./apps/web/inference-session.mjs";
let raw=""; for await(const part of process.stdin)raw+=part;
const {question,hits,budget}=JSON.parse(raw);
const {prompt}=ragPrompt(question,hits);
console.log(JSON.stringify(conversationRequest([],prompt,budget)));
"""
QUESTION = "How many days does the Aster archive keep backups? Give the number and cite the source."
QUERY = "salvataggi giorni"


def exercise(directory, upstream, secret):
    env = dict(PATH=os.environ["PATH"],STRATO_GRAVATAR="0",STRATO_PORT=str(port()),
               STRATO_ACCOUNTS="1",STRATO_INFERENCE="1",STRATO_REFERENCE_PORT=str(upstream),
               STRATO_REFERENCE_TOKEN=secret,STRATO_KNOWLEDGE_STORE=str(directory/"db"))
    password=secrets.token_urlsafe(24)

    def cli(*args,body=None):
        data=(password+"\n" if "bootstrap" in args else json.dumps(body) if body else "").encode()
        proc=subprocess.run(["node","apps/control/cli.mjs",*args],env=env,input=data,
                            capture_output=True,timeout=260)
        if proc.returncode:
            raise RuntimeError("CLI operation failed: "+" ".join(args))
        if "bootstrap" not in args:
            return json.loads(proc.stdout)

    def generate(hits,budget=24):
        data=json.dumps(dict(question=QUESTION,hits=hits,budget=budget)).encode()
        request=json.loads(subprocess.check_output(["node","--input-type=module","-e",PREPARE],
                                                   input=data,env=env,timeout=10))
        result=cli("server","generate",body=request)
        assert result["generated_tokens"]>0 and result["prompt_format"]=="smollm-chatml"
        if hits:
            assert result["citation_review"]["supplied"]==len(hits)
        if result["text"]:
            stored=cli("sandbox","history",body=dict(id=result["file"]["chat"]))
            assert stored["turns"][0]["question"]==QUESTION
            assert stored["turns"][0].get("excerpts",0)==len(hits)
        return dict(text=result["text"],citation_review=result.get("citation_review"),tokens=result["generated_tokens"],
                    prompt_tokens=result["prompt_tokens"],finish=result["finish_reason"])

    cli("account","bootstrap")
    proc=subprocess.Popen(["node","apps/control/server.mjs"],env=env,stdout=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                if cli("server","status")["accountsConfigured"]:
                    break
            except RuntimeError:
                if proc.poll() is not None:
                    raise
            time.sleep(.1)
        else:
            raise RuntimeError("control unavailable")
        env["STRATO_SESSION"]=cli("account","login",body=dict(name="admin",password=password))["token"]
        assert cli("plugin","enable","rag")["rag"]
        baseline=generate([])
        cli("knowledge","ingest",body=dict(id="noise",label="Lab",text="The lab telescope sits on the roof."))
        samples=[]
        for expected in [17,43]:
            text=f"The Aster archive keeps backups for {expected} days."
            cli("knowledge","ingest",body=dict(id="policy",label="Archive",text=text))
            payload=dict(mode="hybrid",query=QUERY)
            assert not cli("knowledge","rag-search",body=payload)["hits"]
            cli("knowledge","activate",body=dict(ids=["noise","policy"]))
            assert not cli("knowledge","rag-search",body=dict(query=QUERY))["hits"]
            hits=cli("knowledge","rag-search",body=payload)["hits"]
            assert len(hits)==1 and hits[0]["source_id"]=="policy" and hits[0]["text"]==text
            assert hits[0]["sha256"]==hashlib.sha256(text.encode()).hexdigest()
            answer=generate(hits)
            numbers=re.findall(r"\b\d+\b",answer["text"])
            answer.update(expected_days=expected,only_expected_number=numbers==[str(expected)],
                          cites_first="[S1]" in answer["text"],source_sha256=hits[0]["sha256"])
            answer["longer_budget"]=generate(hits,64)
            samples.append(answer)
        return dict(question=QUESTION,query=QUERY,without_context=baseline,with_context=samples,
                    number_matches=sum(a["only_expected_number"] for a in samples),
                    citation_markers=sum(a["cites_first"] for a in samples))
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__=="__main__":
    rust,model,digest,decoder,native=sys.argv[1:]
    secret=secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as temp, native_process(native,rust,decoder,model,digest,512,secret,180,
            options=("--plan","layered","--threads","2","--kernel",
                     "avx2" if json.loads(subprocess.check_output([decoder,"--packed-kernels"]))["avx2"] else "scalar")) as p:
        report=exercise(Path(temp),p,secret)
    print(json.dumps(dict(classification="two-synthetic-facts-observational",model_sha256=digest,**report),
                     ensure_ascii=True,indent=2))
