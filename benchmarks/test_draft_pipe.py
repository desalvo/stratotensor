# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual isolated FLM pipe with a synthetic loopback provider."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

TOOLS=Path(__file__).resolve().parents[1]/"tools"
WORKER=TOOLS/"lemonade_worker.py"
if __name__=="__main__" and len(sys.argv)>1 and Path(sys.argv[1]).is_dir():
    # Exercise the actual installed RPM files in the Rocky build container.
    TOOLS=Path(sys.argv.pop(1)).resolve()
    WORKER=TOOLS.parent/"plugins/npu-lemonade/worker.py"
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(TOOLS))
import npu_plugins
import xdna_draft as trial

MESSAGES=[dict(role="system",content="test"),dict(role="user",content="small private prompt")]


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,data):
        payload=json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.server.calls.append(self.path)
        if self.path=="/v1/system-info" and hasattr(self.server,"inspect"):
            self.server.inspect.set()
            self.server.resume.wait(8)
            return
        if self.path=="/v1/system-info":
            self.send(dict(devices={"amd_npu":dict(family="XDNA2",available=True)},
                           recipes={"flm":dict(backends={"npu":dict(state="installed")})}))
            return
        if self.path=="/v1/models?show_all=true":
            self.send(dict(data=[dict(id=trial.HELPER,recipe="flm",labels=["chat"],
                                      downloaded=True,user_registered=False)]))
            return
        row=dict(model_name=trial.HELPER,recipe="flm",type="llm",checkpoint="qwen3:0.6b",
                 device=self.server.device,loaded=True,backend_alive=True,watchdog_reset=False,status="ready")
        if self.server.states:
            row.update(self.server.states.pop(0))
        self.send(dict(all_models_loaded=[row]))

    def do_POST(self):
        self.server.calls.append(self.path)
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.body=body
        if body.get("stream") and hasattr(self.server,"stall"):
            self.server.stall.set()
            self.server.resume.wait(8)
            return
        if self.server.change:
            self.server.device="cpu"
        if body.get("stream") and hasattr(self.server,"stream"):
            if self.server.stream=="fallback":
                self.send_error(422)
                return
            if hasattr(self.server,"clients"):
                self.server.clients.append(self.client_address)
                data=b"".join(b"data: "+(json.dumps(part,ensure_ascii=False).encode()
                    if isinstance(part,dict) else part)+b"\r\n\r\n" for part in self.server.stream)
                self.protocol_version="HTTP/1.1"
                self.close_connection=False
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream; charset=utf-8")
            self.end_headers()
            for part in self.server.stream:
                raw=json.dumps(part,ensure_ascii=False).encode() if isinstance(part,dict) else part
                try:
                    self.wfile.write(b"data: "+raw+b"\r\n\r\n")
                    self.wfile.flush()
                except (BrokenPipeError,ConnectionResetError):
                    # An intentional early FLM stop can close the SSE socket.
                    return
            return
        self.send(dict(model="qwen3:0.6b",choices=[dict(message=dict(content="candidate"),finish_reason="length")],
                       usage=dict(prompt_tokens=30,completion_tokens=16)))


@unittest.skipUnless(os.name=="posix","POSIX accelerator pipes")
class AcceleratorFrames(unittest.TestCase):
    def child(self,body):
        pipe=npu_plugins.AcceleratorPipe.__new__(npu_plugins.AcceleratorPipe)
        pipe.process=subprocess.Popen([sys.executable,"-IBc",body],stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,bufsize=0)
        self.addCleanup(pipe.close)
        return pipe

    def test_fragmented_and_coalesced(self):
        pipe=self.child(r"""import sys
assert len(sys.stdin.buffer.readline())==100001
sys.stdout.buffer.write(b'{"x":"'+b'a'*50000+b'"}\n{"n":1}\n')
""")
        self.assertEqual(len(pipe.read(5,b"z"*100000+b"\n",limit=50009)["x"]),50000)
        self.assertEqual(pipe.read(5,limit=8),dict(n=1))

    def test_deadlines_and_rejection(self):
        for body,frame,timeout in [
                ("import time; time.sleep(10)",None,.1),
                ("import time; time.sleep(10)",b"x"*1048576,.1),
                ("print('[]')",None,5),
                ("print('12345678')",None,5),
                ("print('{}',end='')",None,5)]:
            pipe=self.child(body)
            with self.assertRaises(trial.Unavailable):
                pipe.read(timeout,frame,limit=8)
            self.assertFalse(pipe.alive)


class DraftPipe(unittest.TestCase):
    def setUp(self):
        server=self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.device,server.change,server.calls="npu",False,[]
        server.states=[]
        thread=threading.Thread(target=server.serve_forever,args=(.01,),daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join,2)
        self.addCleanup(server.shutdown)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Keep production endpoint validation unchanged. Only redirect the
        # transport inside the fixture to the server's ephemeral port.
        worker=Path(tmp.name)/"worker.py"
        worker.write_text(f"""import sys,http.client,runpy
sys.path.insert(0,{str(TOOLS)!r})
from studio_providers import LocalProvider
LocalProvider.connection=lambda self,t:http.client.HTTPConnection('127.0.0.1',{server.server_port},timeout=t)
runpy.run_path({str(WORKER)!r},run_name='__main__')
""")
        discover=patch.object(npu_plugins,"discover",return_value={"lemonade":worker})
        self.discover=discover.start()
        self.addCleanup(discover.stop)
        self.provider=provider=npu_plugins.Worker("lemonade","http://127.0.0.1:13305/v1",worker)
        self.pipe=npu_plugins.DraftSession(provider)
        self.addCleanup(self.pipe.close)

    def ask(self):
        return self.pipe.complete(trial.HELPER,"lemonade:npu",MESSAGES,16)

    def test_bound_completion_uses_one_process_and_checks_both_placements(self):
        def complete():
            return self.provider.complete(trial.HELPER,"lemonade:npu",MESSAGES,16)
        with patch.object(self.provider,"invoke",wraps=self.provider.invoke) as call:
            self.assertEqual(complete()["text"],"candidate")
            self.assertEqual(call.call_count,1)
            self.assertEqual(call.call_args.args[0],"bound-complete")
        self.assertEqual(self.server.calls,["/v1/health","/v1/chat/completions","/v1/health"])
        self.server.change=True
        with self.assertRaises(trial.Unavailable):
            complete()
        self.server.calls.clear()
        with self.assertRaises(trial.Unavailable):
            complete()
        self.assertEqual(self.server.calls,["/v1/health"])

    def test_persistent_session_and_binding(self):
        pid=self.pipe.process.pid
        for _ in range(2):
            r=self.ask()
            self.assertEqual(self.pipe.process.pid,pid)
            self.assertEqual(r["text"],"candidate")
            self.assertGreaterEqual(r["placementMs"],0)
            self.assertGreater(r["seconds"],0)
        self.assertEqual(self.server.calls,["/v1/health","/v1/chat/completions","/v1/health"]*2)
        self.assertEqual(self.server.body["messages"],MESSAGES)
        self.server.change=True
        with self.assertRaises(trial.Unavailable):
            self.ask()
        self.assertFalse(self.pipe.alive)

    @staticmethod
    def chunks():
        return [dict(model="qwen3:0.6b",choices=[dict(index=0,delta=delta,finish_reason=reason)])
                for delta,reason in ((dict(role="assistant",content=""),None),
                                     (dict(content="è"),None),(dict(content=" pronto"),None),
                                     (dict(content=""),"length"))]+[b"[DONE]"]

    def test_warm_transport_rechecks_binding_on_the_same_helper(self):
        self.server.clients=[]
        self.server.stream=self.chunks()
        for _ in range(2):
            self.assertIsNone(trial.preflight(self.pipe,cancelled=threading.Event()))
            self.pipe.stream(MESSAGES,16,lambda chunk: True,fast=True)
        self.assertEqual(len(self.server.clients),2)
        self.assertEqual(self.server.clients[0],self.server.clients[1])
        self.assertEqual(self.server.calls.count("/v1/system-info"),2)
        self.assertEqual(self.server.calls.count("/v1/health"),6)
        self.server.device="cpu"
        self.assertIsNotNone(trial.preflight(self.pipe))
        self.assertEqual(len(self.server.clients),2)

    def test_parallel_prefetch_verified_with_real_pipe(self):
        self.server.stream=self.chunks()
        ready=threading.Event()
        client=self.pipe
        class Gateway:
            def stream(_, *args, **kwargs):
                try:
                    return client.stream(*args, **kwargs)
                finally:
                    ready.set()
        gpu=SimpleNamespace(name=trial.g.DENSE, backend="test", moe=False, draft_policy="stream",
                            draft_protocol=3, helper=lambda provider: Gateway())
        def target(name,backend,messages,budget,*,draft,policy):
            self.assertEqual(policy,"stream")
            self.assertTrue(ready.wait(4))
            self.assertEqual(draft(1),"è pronto")
            self.assertIsNone(draft(3))
            gpu.audit_ids=([1,2],list(range(13)))
            gpu.timings=dict(ggmlDecisions=13,ggmlReset=False,firstMs=.01,draftTokens=3,draftWaitMs=.001,
                             draftPolls=2,ggmlProposed=2,ggmlAccepted=2,specPasses=1,ggmlPasses=10)
            return dict(text="è pronto e verificato",finish_reason="eos",prompt_tokens=2,
                        native_generated_tokens=12,reused_tokens=0,seconds=.0001)
        gpu.complete=target
        events=[]
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES,prefetch=True)
        with patch.object(trial,"preflight",return_value=None):
            result=chat.stream("chatml",b"",192,events.append,threading.Event())
        self.assertEqual(result["draft"]["accepted"],2)
        self.assertTrue(result["draft"]["overlapped"])
        self.assertTrue(result["draft"]["incremental"])
        self.assertEqual(self.server.body["max_tokens"],16)
        self.assertEqual(self.server.body["messages"],MESSAGES)
        self.assertEqual(self.server.calls.count("/v1/chat/completions"),1)
        self.assertEqual(events[0]["text"],"è pronto e verificato")
        self.assertNotIn("è pronto",json.dumps(result,ensure_ascii=False))
        self.assertIsNone(gpu.audit_ids)

    def test_parallel_timeout_retires_stalled_pipe(self):
        self.server.stall=threading.Event()
        self.server.resume=threading.Event()
        gpu=SimpleNamespace(name=trial.g.DENSE, backend="test", moe=False, draft_policy="stream",
                            draft_protocol=3, helper=lambda provider: self.pipe)
        def target(name,backend,messages,budget,*,draft,policy):
            self.assertEqual(policy,"stream")
            self.assertIsNone(draft(1))
            self.assertTrue(self.server.stall.wait(4))
            gpu.audit_ids=([1,2],list(range(13)))
            gpu.timings=dict(ggmlDecisions=13,ggmlReset=False,firstMs=.01,draftPolls=1,ggmlProposed=0,ggmlAccepted=0)
            return dict(text="GPU only",finish_reason="eos",prompt_tokens=2,
                        native_generated_tokens=12,reused_tokens=0,seconds=.0001)
        gpu.complete=target
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES,prefetch=True)
        events=[]
        try:
            with patch.object(trial,"preflight",return_value=None):
                result=chat.stream("chatml",b"",192,events.append,threading.Event())
        finally:
            self.server.resume.set()
        self.assertEqual(result["draft"]["skipReason"],"late")
        self.assertFalse(self.pipe.alive)
        self.assertEqual(events[0]["text"],"GPU only")
        self.assertIsNone(gpu.audit_ids)

    def test_real_format_without_usage(self):
        self.server.stream=self.chunks()
        pieces=[]
        r=self.pipe.stream(MESSAGES,16,lambda t:pieces.append(t) is None)
        self.assertEqual(pieces,["è"," pronto"])
        self.assertIsNone(r["helperTokens"])
        self.assertEqual((r["transport"],r["chunks"],r["stopped"]),("sse",2,False))
        self.assertTrue(0<r["firstContentMs"]<=r["requestMs"])
        self.assertEqual(self.server.calls,["/v1/health","/v1/chat/completions","/v1/health"])
        self.assertNotIn("pronto",json.dumps(r))

    def test_flm_usage_after_stop(self):
        self.server.stream=self.chunks()
        self.server.stream.insert(-1,dict(model="qwen3:0.6b",choices=[],
            usage=dict(prefill_duration_ttft=.125,completion_tokens=2)))
        receipt=self.pipe.stream(MESSAGES,16,lambda t:True,fast=True)
        self.assertEqual(self.server.body["stream_options"],{"include_usage":True})
        self.assertEqual(receipt["stages"]["prefillMs"],125)
        self.assertEqual(receipt["helperTokens"],2)

    def test_local_timeline(self):
        self.server.stream=self.chunks()
        self.server.stream[1]["timings"]={"prompt_ms":2.5,"untrusted":"private"}
        r=self.pipe.stream(MESSAGES,16,lambda t:True,fast=True)
        s=r["stages"]
        self.assertEqual(s["prefillMs"],2.5)
        self.assertNotIn("private",json.dumps(r))
        self.assertAlmostEqual(sum(s[k] for k in ("prepareMs","sendMs","headersMs","contentMs")),
                               r["firstContentMs"])
        self.assertAlmostEqual(s["tailMs"]+r["firstContentMs"],r["requestMs"])
        self.server.stream[1]["timings"]={"prompt_ms":True}
        self.assertIsNone(self.pipe.stream(MESSAGES,16,lambda t:True)["stages"]["prefillMs"])

    def test_early_close_and_reuse(self):
        self.server.stream=self.chunks()
        r=self.pipe.stream(MESSAGES,192,lambda t:False)
        self.assertTrue(r["stopped"])
        self.assertEqual(r["chunks"],1)
        self.assertEqual(self.ask()["text"],"candidate")

    @unittest.skipUnless(os.name=="posix","POSIX accelerator pipes")
    def test_checked_chat_stop_before_first_chunk_retires_only_flm_pipe(self):
        # A real local adapter process is blocked waiting for HTTP headers.
        # Stop must reach it even if the provider never sends an SSE delta.
        self.server.stall=threading.Event()
        self.server.resume=threading.Event()
        cancelled=threading.Event()
        gpu=SimpleNamespace(name=trial.g.MOE,backend="test",moe=True,draft_policy="stream",
                            draft_protocol=3,helper=lambda provider:self.pipe)
        budgets=[]
        def target(name,backend,messages,budget,*,draft,policy=None):
            budgets.append(budget)
            if draft:
                self.assertTrue(self.server.stall.wait(3))
                cancelled.set()
                self.assertIsNone(draft(5))
            gpu.audit_ids=([1,2],list(range(13)))
            gpu.timings=dict(ggmlDecisions=13,ggmlReset=False,firstMs=.01)
            return dict(text="private answer",finish_reason="eos",prompt_tokens=2,
                        native_generated_tokens=12,reused_tokens=0,seconds=.0001)
        gpu.complete=target
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES)
        events=[]
        with patch.object(trial,"preflight",return_value=None), ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(chat.stream,"chatml",b"",512,events.append,cancelled)
            try:
                receipt=result.result(timeout=5)
            finally:
                self.server.resume.set()
        self.assertEqual(receipt["finish_reason"],"cancelled")
        self.assertNotIn("draft",receipt)
        self.assertIsNone(gpu.audit_ids)
        self.assertEqual(events,[dict(type="completion",text="",generated_tokens=12)])
        self.assertEqual(budgets,[512,512])
        self.assertEqual(self.server.body["max_tokens"],12)
        self.assertFalse(self.pipe.alive)
        self.pipe=npu_plugins.DraftSession(self.provider)
        self.addCleanup(self.pipe.close)
        self.assertEqual(self.ask()["text"],"candidate")

    def test_stop_during_live_preflight_reaps_inspector(self):
        self.server.inspect=threading.Event()
        self.server.resume=threading.Event()
        cancelled=threading.Event()
        gpu=Mock()
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES)
        events=[]
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(chat.stream,"chatml",b"",32,events.append,cancelled)
            try:
                self.assertTrue(self.server.inspect.wait(4))
                cancelled.set()
                self.assertEqual(result.result(timeout=3),trial.cancelled_before_generation())
            finally:
                self.server.resume.set()
        self.assertFalse(events)
        gpu.complete.assert_not_called()
        self.assertIsNone(gpu.audit_ids)
        self.assertEqual(self.server.calls,["/v1/system-info"])
        self.assertTrue(self.pipe.alive)

    def test_slow_inspector_runs_once_and_returns_checked_result(self):
        with tempfile.TemporaryDirectory() as work:
            script=Path(work)/"worker.py"
            script.write_text("import json,sys,time\n"
                              "req=json.load(sys.stdin)\n"
                              "time.sleep(.15)\n"
                              "print(json.dumps({'operation':req['op']}))\n")
            self.discover.return_value={"lemonade":script}
            probe=npu_plugins.Worker("lemonade",self.provider.base,script)
            with patch.object(subprocess,"Popen",wraps=subprocess.Popen) as run:
                self.assertEqual(probe.inspect_npu(cancelled=threading.Event()),dict(operation="inspect_npu"))
            self.assertEqual(run.call_count,1)

    @unittest.skipUnless(os.name=="posix","POSIX accelerator pipes")
    def test_stalled_helper_after_gpu_completion_fails_closed(self):
        self.server.stall=threading.Event()
        self.server.resume=threading.Event()
        gpu=SimpleNamespace(name=trial.g.MOE,backend="test",moe=True,draft_policy="stream",
                            draft_protocol=3,helper=lambda provider:self.pipe)
        calls=[]
        def target(name,backend,messages,budget,*,draft,policy=None):
            calls.append(budget)
            if draft:
                self.assertTrue(self.server.stall.wait(3))
                self.assertIsNone(draft(5))
            gpu.audit_ids=([1,2],list(range(13)))
            gpu.timings=dict(ggmlDecisions=13,ggmlReset=False,firstMs=.01)
            return dict(text="unverified answer",finish_reason="eos",prompt_tokens=2,
                        native_generated_tokens=12,reused_tokens=0,seconds=.0001)
        gpu.complete=target
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES)
        events=[]
        with patch.object(trial,"preflight",return_value=None), ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(chat.stream,"chatml",b"",512,events.append,threading.Event())
            try:
                with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-stop-timeout"):
                    result.result(timeout=5)
            finally:
                self.server.resume.set()
        self.assertFalse(self.pipe.alive)
        self.assertFalse(events)
        self.assertEqual(calls,[512,512])
        self.assertIsNone(gpu.audit_ids)
        self.assertNotIn("draft_history",vars(gpu))
        self.pipe=npu_plugins.DraftSession(self.provider)
        self.addCleanup(self.pipe.close)
        self.assertEqual(self.ask()["text"],"candidate")

    def prefix_chat(self, stop, events):
        now=time.perf_counter()
        gpu=SimpleNamespace(name=trial.g.DENSE,backend="test",moe=False,draft_policy="stream",
                            draft_protocol=3,helper=lambda provider:self.pipe,
                            draft_prefix_history=((1700,now),(1800,now)))
        def target(name,backend,messages,budget,*,draft):
            self.assertIsNone(draft)
            gpu.audit_ids=([1,2],list(range(32)))
            gpu.timings=dict(ggmlDecisions=32,ggmlReset=False,firstMs=100)
            return dict(text="Verified GPU response",finish_reason="length",prompt_tokens=2,
                        native_generated_tokens=32,reused_tokens=0,seconds=4)
        gpu.complete=target
        chat=trial.CheckedChat(gpu,self.provider,MESSAGES)
        self.server.stream=self.chunks()
        self.server.stream[1]["choices"][0]["delta"]["content"]="Other"
        sample=trial.g.sample
        def measured(inputs,outputs,reason,budget,elapsed,first,decode):
            return sample(inputs,outputs,reason,budget,12,first,decode)
        with patch.object(trial,"preflight",return_value=None), patch.object(trial.g,"sample",measured), \
                patch.dict(os.environ,STRATO_XDNA_PREFIX_CHECK="1"):
            return chat.stream("chatml",b"",32,events.append,stop)

    def test_live_prefix_stop_requires_receipt_and_keeps_pipe_reusable(self):
        events=[]
        self.server.states=[{},dict(status="in_use"),{}]
        result=self.prefix_chat(threading.Event(),events)
        self.assertEqual(events,[dict(type="completion",text="Verified GPU response",generated_tokens=32)])
        self.assertNotIn("Verified GPU response",json.dumps(self.server.body))
        self.assertEqual(result["draft"]["skipReason"],"prefix")
        self.assertGreater(result["draft"]["draftMs"],0)
        self.assertFalse(self.server.states)
        self.assertEqual(self.server.calls.count("/v1/chat/completions"),1)
        self.assertTrue(self.pipe.alive)
        self.assertFalse(self.pipe.stream(MESSAGES,32,lambda text:True)["stopped"])

    def test_live_prefix_stop_rejects_changed_placement(self):
        self.server.change=True
        events=[]
        with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-placement"):
            self.prefix_chat(threading.Event(),events)
        self.assertFalse(events)
        self.assertFalse(self.pipe.alive)

    @unittest.skipUnless(os.name=="posix","POSIX accelerator pipes")
    def test_cancel_before_first_prefix_retires_stalled_pipe(self):
        stop=threading.Event()
        self.server.stall=threading.Event()
        self.server.resume=threading.Event()
        events=[]
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(self.prefix_chat,stop,events)
            try:
                self.assertTrue(self.server.stall.wait(3))
                stop.set()
                receipt=result.result(timeout=3)
            finally:
                self.server.resume.set()
        self.assertEqual(receipt["finish_reason"],"cancelled")
        self.assertNotIn("draft",receipt)
        self.assertEqual(events,[dict(type="completion",text="",generated_tokens=32)])
        self.assertFalse(self.pipe.alive)

    def test_releasing_after_stop(self):
        self.server.stream=self.chunks()
        self.server.states=[{}]+[dict(status="in_use")]*3+[{}]
        r=self.pipe.stream(MESSAGES,32,lambda t:False)
        self.assertEqual((r["chunks"],r["stopped"],r["helperTokens"]),(1,True,None))
        self.assertGreaterEqual(r["placementMs"],65)
        self.assertFalse(self.server.states)
        self.assertEqual(self.server.calls.count("/v1/chat/completions"),1)
        self.assertFalse(self.pipe.stream(MESSAGES,32,lambda t:True)["stopped"])

    def test_occupied_never_ready(self):
        self.server.stream=self.chunks()
        self.server.states=[{}]+[dict(status="in_use")]*20
        with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-stop-timeout"):
            self.pipe.stream(MESSAGES,32,lambda t:False)
        self.assertLessEqual(self.server.calls.count("/v1/health"),9)
        self.assertFalse(self.pipe.alive)

    def test_reject_change_during_stop(self):
        self.server.stream=self.chunks()
        for change in (dict(device="cpu"),dict(checkpoint="other"),dict(recipe="other"),
                       dict(loaded=False),dict(backend_alive=False),dict(watchdog_reset=True),
                       dict(status="loading"),dict(model_name="other"),dict(status="ready",device="gpu")):
            with self.subTest(change=change):
                self.server.states=[{},dict(dict(status="in_use"),**change),{}]
                with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-placement"):
                    self.pipe.stream(MESSAGES,32,lambda t:False)
                self.assertEqual(self.server.states,[{}])
                self.pipe=npu_plugins.DraftSession(self.provider)
                self.addCleanup(self.pipe.close)

    def test_busy_before_request_or_after_done_fails(self):
        self.server.stream=self.chunks()
        self.server.states=[dict(status="in_use"),{}]
        with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-unavailable"):
            self.pipe.stream(MESSAGES,32,lambda t:False)
        self.assertEqual(self.server.calls,["/v1/health"])
        self.pipe=npu_plugins.DraftSession(self.provider)
        self.addCleanup(self.pipe.close)
        self.server.states=[{},dict(status="in_use"),{}]
        with self.assertRaisesRegex(npu_plugins.DraftFailure,"flm-placement"):
            self.pipe.stream(MESSAGES,32,lambda t:True)
        self.assertEqual(self.server.states,[{}])

    def check_stream(self):
        with patch("pwd.getpwuid",return_value=Mock(pw_name="stratostudio")), \
                patch.object(trial,"sys",Mock(flags=Mock(isolated=1))), \
                patch.object(trial,"preflight",return_value=None), \
                patch("xdna_pair.open_gpu",side_effect=AssertionError):
            return trial.execute(False,check_stream=True)

    def test_probe_reuse_without_gpu(self):
        self.server.stream=self.chunks()
        self.server.states=[{},dict(status="in_use"),{}]
        report=self.check_stream()
        self.assertEqual(report["status"],"stream-ready")
        self.assertEqual(report["interrupt"]["chunks"],1)
        self.assertEqual(report["reuse"]["chunks"],2)
        self.assertNotIn("pronto",json.dumps(report))
        self.assertEqual(self.server.calls.count("/v1/chat/completions"),2)

    def test_probe_reports_sanitized_failure(self):
        self.server.stream=self.chunks()
        self.server.stream[1]["model"]="SECRET"
        report=self.check_stream()
        self.assertEqual((report["stage"],report["reason"]),("stream-interrupt","flm-invalid-stream"))
        self.assertNotIn("SECRET",json.dumps(report))
        self.assertEqual(npu_plugins.DraftFailure("SECRET").code,"flm-pipe")

    def test_stream_binding_change(self):
        self.server.stream=self.chunks()
        self.server.change=True
        with self.assertRaises(trial.Unavailable):
            self.pipe.stream(MESSAGES,16,lambda t:True)
        self.assertFalse(self.pipe.alive)

    def test_template_probe_and_reset(self):
        self.server.stream=self.chunks()
        self.pipe.stream(MESSAGES,32,lambda piece:True,fast=True)
        self.assertEqual(self.server.body["chat_template_kwargs"],{"enable_thinking":False})
        receipt=trial.template_probe(self.pipe)
        self.assertNotIn("chat_template_kwargs",self.server.body)
        self.assertTrue(receipt["comparable"] and receipt["sameOutput"])
        self.assertEqual(self.server.body["max_tokens"],32)
        self.assertEqual(len(receipt["rows"]),4)

    def test_stream_wrong_alias(self):
        self.server.stream=self.chunks()
        self.server.stream[1]["model"]="other"
        with self.assertRaises(trial.Unavailable):
            self.pipe.stream(MESSAGES,16,lambda t:True)
        self.assertFalse(self.pipe.alive)

    def test_stream_truncation(self):
        self.server.stream=self.chunks()[:-1]
        with self.assertRaises(trial.Unavailable):
            self.pipe.stream(MESSAGES,16,lambda t:True)
        self.assertFalse(self.pipe.alive)

    def test_buffered_and_explicit_refusal(self):
        r=self.pipe.stream(MESSAGES,16,lambda t:True)
        self.assertEqual((r["transport"],r["helperTokens"]),("json",16))
        self.server.stream="fallback"
        r=self.pipe.stream(MESSAGES,192,lambda t:True)
        self.assertEqual((r["transport"],r["helperTokens"]),("fallback",16))
        self.assertFalse(self.server.body["stream"])
        self.assertEqual(self.server.body["max_tokens"],16)

    def test_plugin_removal(self):
        self.discover.return_value={}
        with self.assertRaises(trial.Unavailable):
            self.ask()
        self.assertFalse(self.pipe.alive)
        self.assertEqual(self.server.calls,[])

    def test_frame_is_never_an_admin_request(self):
        with self.assertRaises(trial.Unavailable):
            self.pipe.complete(trial.HELPER,"lemonade:npu",{"op":"manage_npu"},16)
        self.assertFalse(self.pipe.alive)
        self.assertEqual(self.server.calls,[])


class Overlap(unittest.TestCase):
    def test_stream_polls_and_bypass(self):
        import time
        gpu=Mock(name="target",draft_policy="stream",stream_estimate=(0,0),moe=True,force_stream=False)
        gpu.name=trial.g.MOE
        ready=threading.Event()
        stopped=threading.Event()
        def helper(msg,budget,emit):
            self.assertTrue(emit("private"))
            ready.set()
            self.assertTrue(stopped.wait(3))
            self.assertFalse(emit(" tail"))
            return dict(firstContentMs=1400,transport="sse",stopped=True,chunks=2,
                        requestMs=1500,placementMs=2,helperTokens=None)
        gpu.helper.return_value.stream=Mock(side_effect=helper)
        def target(*args,draft,policy=None):
            if draft:
                self.assertEqual(policy,"stream")
                self.assertTrue(ready.wait(3))
                self.assertEqual(draft(5),"private")
                self.assertIsNone(draft(7))
                draft(None)
                stopped.set()
            gpu.audit_ids=([1,2],list(range(32)))
            gpu.timings=dict(ggmlDecisions=32,ggmlReset=False,firstMs=.00001,draftTokens=1,
                    draftWaitMs=0,ggmlProposed=0,ggmlAccepted=0,specPasses=0,ggmlPasses=31,
                    replayTokens=0,replayMs=0,draftAfter=5,draftPolls=2,halted="prefix",lastPoll=7,streamWindows=[])
            return dict(text="answer",finish_reason="length",prompt_tokens=2,
                        native_generated_tokens=32,reused_tokens=0,seconds=.00000005)
        gpu.complete=target
        with ThreadPoolExecutor(max_workers=1) as pool:
            result,_=trial.compare(gpu,None,pool,MESSAGES,32)
            self.assertEqual(result["status"],"matched")
            self.assertEqual((result["bypassed"],result["helperCalls"]),(4,0))
            self.assertEqual(trial.aggregate({"short":result})["outcomes"]["bypassed"],4)
            self.assertEqual(gpu.helper.return_value.stream.call_count,1)
            self.assertNotIn("private",json.dumps(result))
            ready.clear()
            stopped.clear()
            gpu.stream_estimate=(1400,time.perf_counter()-61)
            row,_,_=trial.turn(gpu,None,pool,MESSAGES,32,"draft",control_ms=800)
            self.assertEqual(row["outcome"],"no-offer")
            self.assertEqual(row["halted"],"prefix")

    def test_late_draft(self):
        # The target must finish before the helper can return. Test both a
        # late success and an invalid placement after the last GPU token.
        for fail,polls in ((False,0),(False,1),(True,1)):
            done=threading.Event()
            gpu=Mock(name="target",draft_policy="opportunistic")
            gpu.name=trial.g.MOE
            def complete(*args,draft,policy):
                self.assertEqual(policy,"opportunistic")
                if polls:
                    self.assertIsNone(draft())
                gpu.audit_ids=([1,2],[4,5,6])
                gpu.timings=dict(ggmlDecisions=3,ggmlReset=False,firstMs=.00001,draftTokens=0,
                    draftWaitMs=0,ggmlProposed=0,ggmlAccepted=0,specPasses=0,ggmlPasses=2,
                    replayTokens=0,replayMs=0,draftAfter=0,draftPolls=polls)
                done.set()
                return dict(text="answer",finish_reason="length",prompt_tokens=2,
                            native_generated_tokens=3,reused_tokens=0,seconds=.00000005)
            def helper(*args):
                self.assertTrue(done.wait(2))
                if fail:
                    raise trial.Unavailable("binding changed")
                return dict(text="late",native_generated_tokens=16,placementMs=.001,seconds=.000001)
            gpu.complete=complete
            gpu.helper.return_value.complete=helper
            with ThreadPoolExecutor(max_workers=1) as pool:
                if fail:
                    with self.assertRaises(trial.Unavailable):
                        trial.turn(gpu,None,pool,MESSAGES,3,"draft")
                else:
                    row,answer,_=trial.turn(gpu,None,pool,MESSAGES,3,"draft")
                    self.assertEqual((row["outcome"],answer),("expired" if polls else "too-short","answer"))
                    self.assertAlmostEqual(row["targetMs"]+row["tailMs"],row["callMs"])
                    self.assertNotIn("late",json.dumps(row))


if __name__=="__main__":
    unittest.main()
