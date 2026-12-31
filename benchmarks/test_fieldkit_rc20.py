# SPDX-License-Identifier: EUPL-1.2
from io import BytesIO
import json
from pathlib import Path
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit","tools","benchmarks","benchmarks/qwen")]
import campaign
import heterogeneous
import lemonade_worker as flm
import sustained as s
import tiles
import xdna_parallel


class Timing(unittest.TestCase):
    def test_schedule_only_after_signal(self):
        for failure in ("missing","exception",None):
            seen = []
            gate = Event()
            def gpu():
                if failure=="exception":
                    raise RuntimeError("gpu")
                if not failure:
                    seen.append(1)
                    gate.set()
                return 1
            def background():
                seen.append(2)
                return 2
            jobs = [("npu",background),("gpu",gpu)]
            if failure:
                with self.assertRaises(RuntimeError):
                    heterogeneous.execute(jobs,first_gpu=gate)
                self.assertEqual(seen,[])
            else:
                self.assertEqual(heterogeneous.execute(jobs,first_gpu=gate),[2,1])
                self.assertEqual(seen,[1,2])
                with self.assertRaises(ValueError):
                    heterogeneous.execute(jobs,first_gpu=gate)

    def test_prediction_expires(self):
        gpu = SimpleNamespace(moe=True)
        record = dict(generated=192,proposed=0,accepted=0)
        xdna_parallel.observe(gpu,record,4000,None,1000,timing=dict(alignmentEnabled=True,limit=48,draftAfter=63))
        for reason in ("cooldown","cooldown","late","late",None):
            self.assertEqual(xdna_parallel.admission(gpu,192),reason)
            if reason:
                xdna_parallel.observe(gpu,record,4000,reason)
        gpu.parallel_cost.update(until=0,remaining=9)
        self.assertIsNone(xdna_parallel.admission(gpu,192))

    def test_sse_events_are_distinct(self):
        provider = Mock(path="/v1",keep_draft_http=False)
        provider.binding.return_value=("lemonade:npu",("model",))
        link = provider.connection.return_value
        link.sock=None
        response = link.getresponse.return_value
        response.status=200
        response.getheader.return_value="text/event-stream"
        frames = [dict(choices=[dict(delta=dict(role="assistant"))]),
                  dict(choices=[dict(delta=dict(content=" "))]),
                  dict(choices=[dict(delta=dict(content="2"),finish_reason="stop")]),
                  dict(choices=[],usage=dict(completion_tokens=2,prompt_tokens=19,
                      prompt_tokens_details=dict(cached_tokens=4),prefill_duration_ttft=.1))]
        data = b"".join(b"data: "+json.dumps(dict(r,model="model")).encode()+b"\n\n" for r in frames)
        response.readline.side_effect=BytesIO(data+b"data: [DONE]\n").readline
        trace={}
        receipt = flm.stream_draft(provider,[],16,lambda chunk: True,fast=True,trace=trace)
        self.assertLessEqual(trace["firstEventMs"],receipt["firstContentMs"])
        self.assertLessEqual(receipt["firstContentMs"],trace["firstUsefulMs"])
        self.assertEqual(receipt["stages"]["prefillMs"],100)
        self.assertEqual((trace["promptTokens"],trace["cachedTokens"]),(19,4))
        self.assertIsNone(trace["internalFirstMs"])
        self.assertIsNone(trace["prefillEndMs"])
        self.assertTrue(campaign.safe_metrics(trace))
        flm._trace_frame(trace,dict(usage=dict(prompt_tokens=5,prompt_tokens_details=dict(cached_tokens=6))))
        self.assertIsNone(trace["cachedTokens"])

    def test_constant_output_rejected(self):
        def answer(provider,messages,limit,deliver,*,fast,trace):
            deliver("1")
            trace.update(reasoningObserved=False)
            return dict(transport="sse",stages=dict(reused=False),firstContentMs=1,requestMs=2,placementMs=1)
        with patch.object(s.flm_probe,"endpoint",return_value=(("helper","model"),{})), \
             patch.object(flm,"stream_draft",side_effect=answer):
            report = s.templates(SimpleNamespace())
        self.assertFalse(report["eligible"])
        for arm in report["arms"].values():
            self.assertEqual(arm["valid"],20)
            self.assertEqual(arm["correct"],10)
            self.assertIsNone(arm["reused"])
        self.assertTrue(campaign.safe_metrics(report))

    def test_p95_and_halves(self):
        base = dict(w=s.distribution([100]*20))
        self.assertEqual(s.distribution(range(1,21))["p95"],19)
        for series,ok in (([95]*20,True),([90]*10+[96]*10,False),([90]*18+[106]*2,False),([90]*19,False)):
            self.assertEqual(s.wins(base,dict(w=s.distribution(series)),"w",("w",)),ok)
        with self.assertRaises(ValueError):
            s.distribution([float("nan")])

    def test_selection_rejects_mismatch_and_unconfirmed_graph(self):
        def arm(width,v):
            row=dict(stable=True,idsSha256="a",inputCount=130,confirmed=True,
                     wallMs=s.distribution([v]*20),firstMs=s.distribution([v]*20))
            return dict(width=width,graphs=bool(width),placement={},samples=[row])
        trials = [arm(0,100),arm(2,94),arm(8,92)]
        self.assertEqual(tiles.select(trials)[0]["width"],8)
        trials[2]["samples"][0]["confirmed"]=False
        self.assertEqual(tiles.select(trials)[0]["width"],2)
        trials[2]["samples"][0]["idsSha256"]="b"
        self.assertFalse(tiles.select(trials)[0]["eligible"])

    def test_history_and_edit(self):
        engine=SimpleNamespace(name=s.ggml.MOE,backend="hip",moe=True,buffer_mib=100)
        def complete(name,backend,messages,budget,scope):
            engine.on_first()
            n=40+messages[1]["content"].count(" x")
            reuse=0
            if len(messages)==4:
                if scope and "Site A" in messages[1]["content"]:
                    reuse=n+7
                n+=250
            engine.audit_ids=([1]*n,[2]*budget)
            engine.timings=dict(firstMs=.1,ggmlReset=False)
            return dict(native_generated_tokens=budget,prompt_tokens=n,finish_reason="length",
                        text="OK",reused_tokens=reuse)
        engine.complete=complete
        with patch.object(s.device_memory,"available",return_value=2000):
            report=s.followups(engine)
        self.assertTrue(report["parity"] and campaign.safe_metrics(report))
        self.assertEqual([c["scoped"]["hits"] for c in report["cases"]],[20,0]*3)
        self.assertTrue(all(c["target"]==c["full"]["history"] for c in report["cases"]))
        self.assertLess(len(json.dumps(report)),campaign.MAX_RESULT)

    def test_actual_request_boundaries(self):
        engine=SimpleNamespace(name=s.ggml.DENSE,backend="hip")
        def complete(name,backend,messages,budget,scope):
            engine.on_first()
            engine.audit_ids=([1],[2]*budget)
            engine.timings=dict(firstMs=.1,ggmlReset=False)
            return dict(native_generated_tokens=budget,prompt_tokens=1,finish_reason="length",
                        text="OK",reused_tokens=0)
        engine.complete=complete
        with patch.object(s.accel,"_sample",return_value=({},{})), \
             patch.object(s,"classify",return_value=dict(correct=True,valid=True,state="sse")), \
             patch.object(s.diagnose,"DeviceWindow") as window:
            window.return_value.__enter__.return_value.report.return_value=dict(scope="device-only")
            row=s.scheduled(engine,SimpleNamespace(),"staggered",0)
            report=s.schedules(engine,SimpleNamespace())
        self.assertGreaterEqual(row["submittedMs"],row["firstMs"])
        self.assertTrue(report["parity"] and report["quality"] and campaign.safe_metrics(report))
        self.assertFalse(report["clientActivity"])
        self.assertEqual(report["eligible"],[])
        self.assertLess(len(json.dumps(report)),campaign.MAX_RESULT)


if __name__=="__main__":
    unittest.main()
