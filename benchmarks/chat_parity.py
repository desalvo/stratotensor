#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Pinned llama.cpp ChatML template/token-ID comparison and one greedy smoke."""
import json
from pathlib import Path
import subprocess
import sys
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "tools"))
from chat_messages import pack_messages

CASES = [
    [{"role":"system","content":"You are a helpful assistant."},
     {"role":"user","content":"Please list three colors in a sentence."}],
    [{"role":"system","content":"Rispondi in italiano."},
     {"role":"user","content":"Il caffè è pronto?"}],
    [{"role":"system","content":"You are a helpful assistant."},
     {"role":"user","content":"What is two plus two?"},
     {"role":"assistant","content":"Four."},
     {"role":"user","content":"And three plus three?"}],
]


def request(path, data):
    req = urllib.request.Request("http://127.0.0.1:8080/" + path,
                                 data=json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=90) as response:
        return json.loads(response.read(4*1024*1024))


def main():
    if len(sys.argv)!=4:
        raise SystemExit("usage: chat_parity.py RUST_BIN_DIR MODEL DECODER")
    rust,model,decoder=map(Path,sys.argv[1:])
    native_path=rust / "strato-tokenize"
    rows=[]
    for messages in CASES:
        frame=pack_messages(messages)
        local=subprocess.run([str(native_path),str(model),"chatml"],input=frame,capture_output=True,timeout=30)
        ids=[int(x) for x in local.stdout.split()] if local.returncode==0 else None
        external_prompt=request("apply-template",{"messages":messages,"add_generation_prompt":True})["prompt"]
        theirs=request("tokenize",{"content":external_prompt,"add_special":True,"parse_special":True})["tokens"]
        row={"messages":messages,"strato":ids,"llama_cpp":theirs,"equal":ids==theirs}
        if local.returncode: row["local_error"]=local.stderr.decode(errors="replace")[:2000]
        rows.append(row)
    report={"classification":"explicit-smollm-chatml-parity","cases":rows,
            "prompt_parity":all(row["equal"] for row in rows),"generation":None}
    if report["prompt_parity"]:
        command=[sys.executable,str(Path(__file__).resolve().parents[1]/"tools/reference_text.py"),
                 str(model),"--rust-bin",str(rust),"--decoder",str(decoder),
                 "--context","128","--new-tokens","4","--packed","--chatml"]
        local=json.loads(subprocess.check_output(command,input=json.dumps(CASES[0]).encode(),timeout=600))
        external=request("completion",{"prompt":rows[0]["strato"],"n_predict":4,
            "temperature":0.0,"top_k":1,"top_p":1.0,"min_p":0.0,"repeat_penalty":1.0,
            "presence_penalty":0.0,"frequency_penalty":0.0,"cache_prompt":False,"stream":False,"return_tokens":True})
        report["generation"]={"strato":local,"llama_cpp":{"tokens":external["tokens"],"text":external["content"]},
            "equal":local["prompt_token_ids"]==rows[0]["strato"] and local["tokens"]==external["tokens"]}
    print(json.dumps(report,indent=2))
    if not (report["prompt_parity"] and report["generation"] and report["generation"]["equal"]):
        raise SystemExit("explicit ChatML parity failed (see chat-parity.json)")


if __name__=="__main__":
    main()
