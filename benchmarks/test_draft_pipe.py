# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual isolated FLM pipe with a synthetic loopback provider."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

TOOLS=Path(__file__).resolve().parents[1]/"tools"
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
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.server.calls.append(self.path)
        self.send(dict(all_models_loaded=[dict(model_name=trial.HELPER,recipe="flm",type="llm",
            checkpoint="qwen3:0.6b",device=self.server.device,loaded=True,backend_alive=True)]))

    def do_POST(self):
        self.server.calls.append(self.path)
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.body=body
        if self.server.change:
            self.server.device="cpu"
        self.send(dict(model="qwen3:0.6b",choices=[dict(message=dict(content="candidate"),finish_reason="length")],
                       usage=dict(prompt_tokens=30,completion_tokens=16)))


class DraftPipe(unittest.TestCase):
    def setUp(self):
        server=self.server=HTTPServer(("127.0.0.1",0),Handler)
        server.device,server.change,server.calls="npu",False,[]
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
runpy.run_path({str(TOOLS/'lemonade_worker.py')!r},run_name='__main__')
""")
        discover=patch.object(npu_plugins,"discover",return_value={"lemonade":worker})
        self.discover=discover.start()
        self.addCleanup(discover.stop)
        provider=npu_plugins.Worker("lemonade","http://127.0.0.1:13305/v1",worker)
        self.pipe=npu_plugins.DraftSession(provider)
        self.addCleanup(self.pipe.close)

    def ask(self):
        return self.pipe.complete(trial.HELPER,"lemonade:npu",MESSAGES,16)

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
