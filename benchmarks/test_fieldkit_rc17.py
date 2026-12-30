# SPDX-License-Identifier: EUPL-1.2
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit","tools","benchmarks")]
from test_fieldkit_rc16 import SeedTarget
import accelerators
import campaign
import diagnose
import flm_probe
import lemonade_worker as flm
import meter
import xdna_parallel as parallel


class Hybrid(unittest.TestCase):
    def test_cpu_avoids_helper(self):
        for question,label in [("Compare A and B","compare"),("Riassumi il documento","summary")]:
            prepared,intent,info,left,right = parallel.prepare_hybrid(None,None,question)
            self.assertEqual((intent,info["route"],left),(label,"cpu",right))
            self.assertEqual(prepared[-1]["content"],question)
            self.assertFalse(info["helperRequested"])

    def test_cancellation(self):
        cancelled = Event()
        cancelled.set()
        with self.assertRaises(parallel.PipeCancelled):
            parallel.prepare_hybrid(None,None,"Compare A and B",cancelled=cancelled)

    def test_cpu_guard(self):
        gpu = SeedTarget()
        for digit,source in (("2","agreed"),("1","fallback"),("secret 2","fallback")):
            def stream(messages,limit,add,**kwargs):
                stopped = not add(digit)
                return dict(transport="sse",firstContentMs=1,stopped=stopped)
            gpu.stream = stream
            prepared,label,info,_,_ = parallel.prepare_hybrid(gpu,None,"How do apples and pears differ?")
            self.assertEqual((label,info["route"]),("compare",source))
            self.assertNotIn("secret",json.dumps([info,prepared]))
            self.assertTrue(campaign.safe_metrics(info))

    def test_real_diagnostic_control_flow(self):
        gpu=SeedTarget()
        data=diagnose.compare(gpu,None)
        self.assertTrue(campaign.safe_metrics(data))
        h=data["hybrid"]
        self.assertEqual((h["correctCount"],h["cpuCorrectCount"]),(8,8))
        self.assertEqual(h["fallbackCount"],2)
        self.assertFalse(h["valid"])
        self.assertIsNone(h["speedup"])
        self.assertEqual([r["preparation"]["route"] for r in h["rows"][:4]],["cpu"]*4)
        self.assertNotIn("Condense",json.dumps(h))
        self.assertTrue(all(r["cpuRelevance"]["exact"] for r in data["rows"] if r["mode"]=="context"))
        self.assertEqual([r["schedule"] for r in data["schedules"]["rows"]],["batch","prefix","prefix","batch"])
        self.assertTrue(all(r["targetRuns"]==1 for r in data["schedules"]["rows"]))

    def test_cumulative_groups_and_tail(self):
        offer=parallel.Offer(parallel.Window(None,parallel.perf_counter()),group=4)
        for i in range(1,4):
            self.assertTrue(offer.publish("a"*i))
            self.assertIsNone(offer(i))
        offer.publish("aaaa")
        self.assertEqual(offer(5),"aaaa")
        self.assertIsNone(offer(6))
        offer.publish("aaaaa")
        offer.flush()
        self.assertEqual(offer(7),"aaaaa")
        offer(None)
        self.assertFalse(offer.publish("closed"))
        self.assertEqual(offer.revisions,2)

    def test_context_is_bounded(self):
        self.assertEqual(parallel.previous_sources("3, 4",4),([1,3,4],None))
        for bad in ("3,3","3,,4","3, 4.","1, 2","2, 9","3, 4, 5"):
            self.assertIsNone(parallel.previous_sources(bad,4)[0])
        turns = [dict(role=k,content=t) for k,t in (("user","topic one"),("assistant","topic two"),
                 ("user","football"),("user","summarize topic one"))]
        self.assertEqual(parallel.context_fallback(turns),[1,3])


class Backend(unittest.TestCase):
    def setUp(self):
        self.agent = flm.Lemonade("lemonade","http://127.0.0.1:13305/v1")
        self.row = dict(model_name=flm_probe.MODEL,status="ready",backend_alive=True,device="npu",
                        loaded=True,type="llm",recipe="flm",pid=404,backend_url="http://127.0.0.1:18500",
                        checkpoint="qwen3:0.6b")
        self.agent.request=lambda _:dict(all_models_loaded=[self.row])

    def test_only_service_loopback(self):
        with patch.object(flm_probe,"listener",return_value=True) as check:
            for url in ("http://127.0.0.1:13305","http://127.0.0.1:65536","http://remote:18500",
                        "http://127.0.0.1:1234/x","http://guest@127.0.0.1:18500","http://localhost:80"):
                self.row.update(backend_url=url)
                self.assertIsNone(flm_probe.direct_port(flm_probe.endpoint(self.agent)))
            check.assert_not_called()
        self.row.update(device="cpu")
        self.assertEqual(flm_probe.compare(self.agent)["state"],"placement")

    def test_exclusive_listener(self):
        with tempfile.TemporaryDirectory() as work, patch.object(flm_probe.pwd,"getpwnam",
                                                                 return_value=SimpleNamespace(pw_uid=os.getuid())):
            proc=Path(work)
            (proc/"404").mkdir()
            (proc/"net").mkdir()
            (proc/"cgroup.procs").write_text("404\n")
            record = f"0: 0100007F:4844 0 0A 0 0 0 {os.getuid()} 0 123\n"
            table=proc/"net/tcp"
            table.write_text(record)
            self.assertEqual(flm_probe.listener(18500,404,proc,proc),os.getuid()!=0)
            table.write_text(record*2)
            self.assertFalse(flm_probe.listener(18500,404,proc,proc))
            self.assertFalse(flm_probe.listener(18500,405,proc,proc))

    def test_prefill_is_request_scoped(self):
        self.assertEqual(flm._prefill_ms(dict(usage=dict(prefill_duration_ttft=.35))),350)
        for bad in (-1,True,float("inf"),201,"10",None):
            self.assertIsNone(flm._prefill_ms(dict(usage=dict(prefill_duration_ttft=bad))))

    def test_buffered_keepalive_on_loopback(self):
        import http.client
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def log_message(self,*args):
                pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((body["model"],self.client_address[1]))
                row=dict(model="qwen3:0.6b",choices=[dict(message=dict(content="4"),finish_reason="stop")],
                         usage=dict(prefill_duration_ttft=0.25,prompt_tokens=22,prompt_tokens_details=dict(cached_tokens=17)))
                data=json.dumps(row).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread=Thread(target=server.serve_forever,args=(.02,),daemon=True)
            thread.start()
            try:
                original=http.client.HTTPConnection
                def factory(host,port,**kw):
                    self.assertEqual(host,"127.0.0.1")
                    self.assertIn(port,(13305,18500))
                    return original(host,server.server_port,**kw)
                with patch.object(flm_probe,"listener",return_value=True), patch.object(
                        http.client,"HTTPConnection",side_effect=factory):
                    result=flm_probe.compare(self.agent)
                self.assertTrue(result["comparable"])
                self.assertEqual([r["reused"] for r in result["rows"]],[False,False,True,True])
                self.assertEqual(calls[0],calls[3])
                self.assertEqual(calls[1],calls[2])
                self.assertNotEqual(calls[0][1],calls[1][1])
                self.assertTrue(all(r["cachedTokens"]==17 and r["prefillMs"]==250 for r in result["rows"]))
            finally:
                server.shutdown()
                thread.join()

    def test_sessions_and_privacy(self):
        with patch.object(flm_probe,"listener",return_value=True), patch.object(
                flm_probe.http.client,"HTTPConnection") as ctor, patch.object(flm_probe,"sample",
                return_value=("private",dict(prefillMs=3))) as call:
            row=flm_probe.compare(self.agent)
            self.assertEqual(ctor.call_count,2)
            self.assertEqual([x.args[1] for x in call.call_args_list],
                             [flm_probe.MODEL,"qwen3:0.6b","qwen3:0.6b",flm_probe.MODEL])
            self.assertTrue(row["comparable"])
            self.assertTrue(campaign.safe_metrics(row))
            self.assertNotIn("private",json.dumps(row))
            self.assertNotIn("18500",json.dumps(row))

    def test_changed_placement(self):
        def changed(*args):
            self.row["pid"]=405
            return "answer",dict(prefillMs=None)
        with patch.object(flm_probe,"listener",return_value=True), patch.object(
                flm_probe,"sample",side_effect=changed) as query:
            self.assertFalse(flm_probe.compare(self.agent)["comparable"])
            self.assertEqual(query.call_count,1)

    def test_no_retry_after_transport_failure(self):
        with patch.object(flm_probe,"listener",return_value=False), patch.object(
                flm_probe,"sample",side_effect=OSError("private")) as query:
            row=flm_probe.compare(self.agent)
            self.assertFalse(row["comparable"])
            self.assertNotIn("private",json.dumps(row))
            self.assertEqual(query.call_count,1)


class Scope(unittest.TestCase):
    def test_open_device_is_not_work(self):
        with tempfile.TemporaryDirectory() as work:
            proc=Path(work)
            (proc/"cgroup.procs").write_text("4123")
            root=proc/"4123"
            (root/"fdinfo").mkdir(parents=True)
            (root/"fd").mkdir()
            (root/"stat").write_text("4123 (flm) "+"0 "*19+"101")
            (root/"comm").write_text("flm\n")
            (root/"fd"/"4").symlink_to("/dev/accel/accel0")
            (root/"fdinfo"/"4").write_text("pos: 0\n")
            flags=set()
            self.assertFalse(flm.service_counters(proc,proc,diagnostics=flags))
            self.assertTrue({"accel-no-drm","flm-process","accel-open"}<=flags)
            self.assertEqual(accelerators.visibility("npu",flags),"device-without-drm-fields")
            self.assertLessEqual(len(meter.FLAGS),32)
            self.assertTrue(flags.issubset(meter.FLAGS))
            self.assertEqual(accelerators.visibility("gpu",{"drm-no-engine"}),"engine-unreported")
            self.assertEqual(accelerators.visibility("npu",{"proc-denied"}),"scope-unavailable")


if __name__=="__main__":
    unittest.main()
