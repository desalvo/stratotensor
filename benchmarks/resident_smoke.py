#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Actual pinned model over authenticated loopback; repeated raw/chat isolation."""
import http.client
import hashlib
import tempfile
import json
from pathlib import Path
import secrets
import os
import socket
import subprocess
import time
import sys
import threading
from contextlib import contextmanager

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import ResidentModel, create_server
from chat_parity import CASES


@contextmanager
def service(rust, model, digest, decoder, secret, native):
    if not native:
        with ResidentModel(model, digest, rust, decoder, context=128, packed=True, timeout=180) as engine:
            with create_server(engine, secret, 0) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    yield server.server_port, engine.worker.ready_info
                finally:
                    server.shutdown()
                    thread.join()
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [native, model, "--sha256", digest, "--rust-bin", rust, "--decoder", decoder,
               "--context", "128", "--timeout", "180", "--port", str(port)]
    proc = subprocess.Popen(command, env=dict(os.environ, STRATO_REFERENCE_TOKEN=secret),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        until = time.monotonic() + 185
        while time.monotonic() < until:
            if proc.poll() is not None:
                raise RuntimeError("native service exited before readiness")
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                c.request("GET", "/health", headers={"Authorization":"Bearer "+secret})
                res = c.getresponse()
                if res.status == 200 and json.loads(res.read()).get("service") == "native-cpp":
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                c.close()
            time.sleep(.1)
        else:
            raise RuntimeError("native service readiness timeout")
        yield port, None  # ordinary responses attest resident payload accounting
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

def main():
    if len(sys.argv) not in (6,7):
        raise SystemExit("usage: resident_smoke.py RUST_BIN_DIR MODEL SHA256 DECODER RESULTS [NATIVE_SERVER]")
    rust,model,digest,decoder,results=sys.argv[1:6]
    native=sys.argv[6] if len(sys.argv)==7 else None
    results=Path(results)
    expected=json.loads((results/"strato-packed-text.json").read_text())
    chat_expected=json.loads((results/"chat-parity.json").read_text())["generation"]["strato"]
    secret=secrets.token_hex(32)
    with service(rust,model,digest,decoder,secret,native) as (port,worker_load):
        def call(method,path,body=None,authenticated=True):
            connection=http.client.HTTPConnection("127.0.0.1",port,timeout=200)
            headers={"Content-Type":"application/json"}
            if authenticated:
                headers["Authorization"]="Bearer "+secret
            try:
                connection.request(method,path,body=None if body is None else json.dumps(body).encode(),headers=headers)
                response=connection.getresponse()
                return response.status,json.loads(response.read())
            finally:
                connection.close()
        unauth=call("GET","/health",authenticated=False)[0]
        health=call("GET","/health")
        prompt={"prompt":"The capital of Italy is","max_new_tokens":8}
        first=call("POST","/v1/generate",prompt)
        chat=call("POST","/v1/generate",{"messages":CASES[0],"max_new_tokens":4})
        repeat=call("POST","/v1/generate",prompt)
        report={"classification":"single-pinned-model-resident-http-smoke",
                "unauthenticated_status":unauth,"health_status":health[0],
                "worker_load":worker_load,"service":"native-cpp" if native else "python-reference","first":first[1],"chat":chat[1],"repeat":repeat[1],
                "statuses":[first[0],chat[0],repeat[0]]}
        report["equal"]=(
            unauth==401 and health[0]==200 and report["statuses"]==[200,200,200]
            and all(x[1].get("resident") and x[1].get("load_seconds")==0 for x in (first,chat,repeat))
            and first[1]["prompt_token_ids"]==repeat[1]["prompt_token_ids"]==expected["prompt_token_ids"]
            and first[1]["tokens"]==repeat[1]["tokens"]==expected["tokens"]
            and chat[1]["prompt_token_ids"]==chat_expected["prompt_token_ids"]
            and chat[1]["tokens"]==chat_expected["tokens"])
        if not report["equal"]:
            raise SystemExit("resident HTTP parity failed")
        # Exercise the actual same-origin control hop with a separate
        # client credential against this already loaded real model.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            control_port=sock.getsockname()[1]
        client_secret=secrets.token_hex(32)
        knowledge_secret=secrets.token_hex(32)
        knowledge_dir=tempfile.TemporaryDirectory()
        env=dict(os.environ, STRATO_PORT=str(control_port), STRATO_STUDIO="1",
                 STRATO_INFERENCE="1", STRATO_REFERENCE_PORT=str(port),
                 STRATO_REFERENCE_TOKEN=secret, STRATO_STUDIO_TOKEN=client_secret,
                 STRATO_RAG="1", STRATO_KNOWLEDGE="1", STRATO_KNOWLEDGE_STORE=str(Path(knowledge_dir.name)/"store"),
                 STRATO_KNOWLEDGE_TOKEN=knowledge_secret, STRATO_KNOWLEDGE_PYTHON=sys.executable)
        control=subprocess.Popen(["node","apps/control/server.mjs"],env=env,
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def proxy_call(method,path,body=None,authenticated=True):
            conn=http.client.HTTPConnection("127.0.0.1",control_port,timeout=255)
            headers={"Origin":f"http://127.0.0.1:{control_port}","Content-Type":"application/json"}
            if authenticated:
                headers["Authorization"]="Bearer "+client_secret
            try:
                conn.request(method,"/api/v1/inference/"+path,
                             body=None if body is None else json.dumps(body).encode(),headers=headers)
                response=conn.getresponse()
                return response.status,json.loads(response.read())
            finally:
                conn.close()
        try:
            for _ in range(60):
                try:
                    proxy_health=proxy_call("GET","health")
                    break
                except OSError:
                    if control.poll() is not None:
                        raise RuntimeError("control proxy exited")
                    time.sleep(.1)
            else:
                raise RuntimeError("control proxy unavailable")
            proxy_unauth=proxy_call("GET","health",authenticated=False)[0]
            proxy_chat=proxy_call("POST","generate",{"messages":CASES[0],"max_new_tokens":4})
            report["control_proxy"]={"health":proxy_health[0],"unauthenticated":proxy_unauth,
                                     "chat_status":proxy_chat[0],"chat":proxy_chat[1]}
            report["control_proxy"]["equal"]=(proxy_health[0]==200 and proxy_unauth==401
                and proxy_chat[0]==200 and proxy_chat[1].get("text")==chat[1]["text"]
                and proxy_chat[1].get("generated_tokens")==len(chat[1]["tokens"])
                and proxy_chat[1].get("prompt_tokens")==chat[1]["prompt_tokens"])
            # Full stream through the bridge, then acknowledged stop and
            # repeat on the same resident worker. Compare IDs and text.
            def proxy_stream(cancel=False):
                rid=secrets.token_hex(16)
                conn=http.client.HTTPConnection("127.0.0.1",control_port,timeout=255)
                headers={"Origin":f"http://127.0.0.1:{control_port}","Content-Type":"application/json",
                         "Authorization":"Bearer "+client_secret}
                conn.request("POST","/api/v1/inference/stream",
                             json.dumps(dict(prompt,request_id=rid)).encode(),headers)
                try:
                    response=conn.getresponse()
                    assert response.status==200,response.status
                    assert response.getheader("Content-Type")=="application/x-ndjson"
                    events=[];cancel_status=None
                    for row in response:
                        event=json.loads(row);events.append(event)
                        if cancel and event["type"]=="token" and cancel_status is None:
                            cancel_status=proxy_call("POST","cancel",{"request_id":rid})[0]
                    assert events[0]["type"]=="start" and events[-1]["type"]=="done"
                    return {"tokens":[x["token_id"] for x in events if x["type"]=="token"],
                            "text":next((x["text"] for x in reversed(events) if x["type"]=="token"),""),
                            "terminal":events[-1],"cancel_status":cancel_status}
                finally: conn.close()
            streamed=proxy_stream()
            stopped=proxy_stream(cancel=True)
            after=proxy_call("POST","generate",prompt)
            report["streaming"]={"full":streamed,"cancelled":stopped,"after_cancel":after[1]}
            report["streaming"]["equal"]=(streamed["tokens"]==first[1]["tokens"]
                and streamed["text"]==first[1]["text"]
                and stopped["cancel_status"]==202 and stopped["terminal"]["finish_reason"]=="cancelled"
                and 1<=len(stopped["tokens"])<len(first[1]["tokens"])
                and stopped["tokens"]==first[1]["tokens"][:len(stopped["tokens"])]
                and after[0]==200 and after[1]["text"]==first[1]["text"]
                and after[1]["generated_tokens"]==len(first[1]["tokens"]))
            if not report["streaming"]["equal"]:
                raise SystemExit("stream/cancel parity failed")
            if native:
                # Actual local index + exact Studio prompt builder + native model.
                # This verifies the transport/retrieval contract, not factual answer quality.
                def knowledge(action, body, authorized=True):
                    conn=http.client.HTTPConnection("127.0.0.1",control_port,timeout=20)
                    headers={"Origin":f"http://127.0.0.1:{control_port}","Content-Type":"application/json",
                             "Authorization":"Bearer "+(knowledge_secret if authorized else client_secret)}
                    try:
                        conn.request("POST","/api/v1/knowledge/"+action,json.dumps(body).encode(),headers)
                        response=conn.getresponse()
                        return response.status,json.loads(response.read())
                    finally:
                        conn.close()
                raw="Rome is the capital of Italy."
                unauthorized=knowledge("list",{},False)[0]
                added=knowledge("ingest",{"id":"test-doc","label":"Test notes","text":raw})
                found=knowledge("search",{"query":"Rome Italy"})
                assert unauthorized==401 and added[0]==200 and found[0]==200
                hits=found[1]["hits"]
                assert len(hits)==1 and hits[0]["text"]==raw and hits[0]["sha256"]==hashlib.sha256(raw.encode()).hexdigest()
                # Run exactly the exported browser functions, without simulating model output.
                node_script=(
                    'import {ragPrompt} from "./apps/web/knowledge-session.mjs";'
                    'import {conversationRequest} from "./apps/web/inference-session.mjs";'
                    'let raw=""; for await (const part of process.stdin) raw+=part;'
                    'const {prompt,citations}=ragPrompt("What is the capital?",JSON.parse(raw));'
                    'console.log(JSON.stringify({body:conversationRequest([],prompt,4),citations}));'
                )
                prepared=json.loads(subprocess.check_output(["node","--input-type=module","-e",node_script],
                                                            input=json.dumps(hits).encode(),timeout=10))
                direct=call("POST","/v1/generate",prepared["body"])
                through=proxy_call("POST","generate",prepared["body"])
                equal=(direct[0]==200 and through[0]==200
                       and direct[1]["text"]==through[1]["text"]
                       and direct[1]["prompt_tokens"]==through[1]["prompt_tokens"]
                       and len(direct[1]["tokens"])==through[1]["generated_tokens"]
                       and prepared["citations"][0]["sha256"]==hits[0]["sha256"])
                report["rag_transport"]={"classification":"retrieval-and-transport-smoke-not-answer-quality",
                                         "equal":equal,"source":prepared["citations"][0],
                                         "statuses":[added[0],found[0],direct[0],through[0]],
                                         "unauthorized_status":unauthorized,
                                         "prompt_tokens":through[1].get("prompt_tokens"),
                                         "generated_tokens":through[1].get("generated_tokens")}
                if not equal:
                    raise SystemExit("RAG retrieval/transport parity failed")
            print(json.dumps(report,indent=2))
            if not report["control_proxy"]["equal"]:
                raise SystemExit("control proxy parity failed")
        finally:
            control.terminate()
            try:
                control.wait(timeout=5)
            except subprocess.TimeoutExpired:
                control.kill();control.wait()
            knowledge_dir.cleanup()



if __name__=="__main__":
    main()
