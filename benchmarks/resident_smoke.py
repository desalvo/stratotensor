#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Actual pinned model over authenticated loopback; repeated raw/chat isolation."""
import http.client
import json
from pathlib import Path
import secrets
import sys
import threading

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import ResidentModel, create_server
from chat_parity import CASES


def main():
    if len(sys.argv)!=6:
        raise SystemExit("usage: resident_smoke.py RUST_BIN_DIR MODEL SHA256 DECODER RESULTS")
    rust,model,digest,decoder,results=sys.argv[1:]
    results=Path(results)
    expected=json.loads((results/"strato-packed-text.json").read_text())
    chat_expected=json.loads((results/"chat-parity.json").read_text())["generation"]["strato"]
    secret=secrets.token_hex(32)
    with ResidentModel(model,digest,rust,decoder,context=128,packed=True,timeout=180) as engine:
        with create_server(engine,secret,0) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def call(method,path,body=None,authenticated=True):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=200)
                headers={"Content-Type":"application/json"}
                if authenticated:
                    headers["Authorization"]="Bearer "+secret
                try:
                    connection.request(method,path,body=None if body is None else json.dumps(body).encode(),headers=headers)
                    response=connection.getresponse()
                    return response.status,json.loads(response.read())
                finally:
                    connection.close()
            try:
                unauth=call("GET","/health",authenticated=False)[0]
                health=call("GET","/health")
                prompt={"prompt":"The capital of Italy is","max_new_tokens":8}
                first=call("POST","/v1/generate",prompt)
                chat=call("POST","/v1/generate",{"messages":CASES[0],"max_new_tokens":4})
                repeat=call("POST","/v1/generate",prompt)
                report={"classification":"single-pinned-model-resident-http-smoke",
                        "unauthenticated_status":unauth,"health_status":health[0],
                        "worker_load":engine.worker.ready_info,"first":first[1],"chat":chat[1],"repeat":repeat[1],
                        "statuses":[first[0],chat[0],repeat[0]]}
                report["equal"]=(
                    unauth==401 and health[0]==200 and report["statuses"]==[200,200,200]
                    and all(x[1].get("resident") and x[1].get("load_seconds")==0 for x in (first,chat,repeat))
                    and first[1]["prompt_token_ids"]==repeat[1]["prompt_token_ids"]==expected["prompt_token_ids"]
                    and first[1]["tokens"]==repeat[1]["tokens"]==expected["tokens"]
                    and chat[1]["prompt_token_ids"]==chat_expected["prompt_token_ids"]
                    and chat[1]["tokens"]==chat_expected["tokens"])
                print(json.dumps(report,indent=2))
                if not report["equal"]:
                    raise SystemExit("resident HTTP parity failed")
            finally:
                server.shutdown();thread.join()


if __name__=="__main__":
    main()
