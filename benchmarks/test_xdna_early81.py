# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

if __name__=="__main__" and len(sys.argv)>1 and Path(sys.argv[1]).is_dir():
    sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()))
else:
    sys.path[:0]=[str(Path(__file__).resolve().parents[1]/"tools"),str(Path(__file__).resolve().parent)]
import xdna_context as ctx
import xdna_draft as draft
from studio_ggml import snapshot_receipt

MESSAGES=[dict(role="system",content="Rules"),dict(role="user",content="Request")]


class DraftTests(unittest.TestCase):
    def test_checkpoint_reasons(self):
        for size,written,status in [(0,0,"zero-size"),(2**26+1,0,"over-limit"),(123,1,"short-write"),(123,123,"saved")]:
            saved=written if written==size else 0
            row=dict(requiredBytes=size,writtenBytes=written,saveStatus=status,restoreSeconds=0,
                     restoreStatus="short-read" if saved else "no-checkpoint")
            self.assertEqual(snapshot_receipt(row,3,200,0,saved,5)["saveStatus"],status)
            for change in (dict(restoreSeconds=10),dict(requiredBytes=True),dict(restoreStatus="restored"),
                           dict(writtenBytes=-1),dict(saveStatus="not-attempted")):
                with self.assertRaises(ValueError):
                    snapshot_receipt(dict(row,**change),3,200,0,saved,5)
        for status in ("invalid-position","position-mismatch","restored"):
            receipt=snapshot_receipt(dict(row,restoreStatus=status,restoreSeconds=1),3,200,
                                     100 if status=="restored" else 0,123,5)
            self.assertEqual(receipt["restoreMs"],1000)

    def test_adaptive_cost_and_retry(self):
        gpu=SimpleNamespace(moe=True,draft_policy="stream")
        with patch.object(time,"perf_counter",return_value=100) as clock:
            for i in range(2):
                draft.observe(gpu,dict(firstContentMs=5,accepted=1),21,20)
            self.assertEqual([draft.skip_reason(gpu,64,20) for _ in range(5)],["cooldown"]*4+[None])
            for i in range(2):
                draft.observe(gpu,dict(firstContentMs=5,accepted=0),15,20)
            self.assertEqual(draft.skip_reason(gpu,64,20),"cooldown")
            clock.return_value=161
            self.assertIsNone(draft.skip_reason(gpu,64,20))
            self.assertEqual(draft.skip_reason(gpu,6,20),"short")
            gpu.force_stream=True
            self.assertIsNone(draft.skip_reason(gpu,6,20))

    def test_live_bypass_one_pass(self):
        gpu=SimpleNamespace(moe=True,draft_policy="stream",draft_history=(0,4,time.perf_counter()+60))
        reference=dict(promptTokens=2,stop="length",decisions=32,callMs=200)
        with patch.object(draft,"turn",return_value=(reference,"answer",None)) as turn:
            result,text=draft.compare(gpu,None,None,MESSAGES,32,chat=True)
        self.assertEqual(turn.call_count,1)
        self.assertEqual((text,result["draftMs"],result["bypassed"]),("answer",0,True))

    def test_realign(self):
        ready=threading.Event()
        renewed=threading.Event()
        gpu=Mock(draft_policy="realign",moe=True,force_stream=False)
        gpu.name=draft.g.MOE
        def helper(messages,budget,emit):
            if messages==MESSAGES:
                self.assertTrue(emit("discarded"))
                ready.set()
            else:
                self.assertEqual(messages[-2],dict(role="assistant",content="live"))
                self.assertTrue(emit(" new"))
                renewed.set()
            return dict(firstContentMs=4,requestMs=6,placementMs=1,transport="sse",stopped=False)
        gpu.helper.return_value.stream=Mock(side_effect=helper)
        def target(*args,draft,policy):
            self.assertTrue(ready.wait(3))
            self.assertEqual(draft(5),"discarded")
            draft(5,b"live")
            self.assertTrue(renewed.wait(3))
            self.assertEqual(draft(7),"live new")
            self.assertIsNone(draft(9))
            gpu.audit_ids=([1,2],list(range(64)))
            gpu.timings=dict(ggmlDecisions=64,ggmlReset=False,firstMs=.00001,draftTokens=12,
                draftWaitMs=0,ggmlProposed=2,ggmlAccepted=2,specPasses=1,ggmlPasses=61,
                replayTokens=0,replayMs=0,draftAfter=5,draftPolls=3,halted=None,lastPoll=9,
                streamWindows=[[7,2,2]],firstCommon=0,firstCompared=4,rebasedAt=5)
            return dict(text="answer",finish_reason="length",prompt_tokens=2,
                        native_generated_tokens=64,reused_tokens=0,seconds=.00000005)
        gpu.complete=target
        with ThreadPoolExecutor(max_workers=1) as pool:
            result,_,_=draft.turn(gpu,None,pool,MESSAGES,64,"draft",control_ms=50)
        self.assertEqual(draft.stream_stats([result])["helperCalls"],2)
        self.assertEqual(result["rebasedAt"],5)
        self.assertNotIn("live",json.dumps(result))
        for bad in (b"\xff",b"<|im_start|>",b" ",b"a"*2049):
            self.assertIsNone(draft.continuation(MESSAGES,bad))

    def test_suite(self):
        results=[dict(status="stream-ready"),dict(status="template-checked",comparable=False),
                 dict(status="context-complete",factsPassed=False)]+[dict(status="matched",tokenAudit=True)]*4
        with patch.object(draft,"execute",side_effect=results) as run:
            self.assertEqual(draft.suite()["status"],"suite-complete")
            self.assertEqual(run.call_count,7)
            self.assertEqual(run.call_args.kwargs,dict(policy="realign"))
        with patch.object(draft,"execute",return_value=dict(status="incomplete")) as run:
            self.assertEqual(draft.suite()["failed"],"stream-stop")
            self.assertEqual(run.call_count,1)
        with patch.object(draft,"execute",side_effect=results[:3]+[dict(status="matched")]):
            self.assertEqual(draft.suite()["reason"],"need-draft-diagnostics")

    def test_template_fallback(self):
        client=Mock()
        client.stream.return_value=dict(stopped=False,transport="fallback",firstContentMs=10)
        result=draft.template_probe(client)
        self.assertFalse(result["comparable"])
        self.assertIsNone(result["requestedFirstMs"])


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.question,self.hits=ctx.read_input(BytesIO(json.dumps(dict(question="private storm report",
            excerpts=["calm","night","storm report","gusts"])).encode()))
        self.gpu=Mock()
        self.provider=Mock()

    def test_context_overlap(self):
        barrier=threading.Barrier(2,timeout=4)
        def complete(name,device,turns,budget):
            if budget!=192:
                barrier.wait()
            return dict(text={24:"compare 4 2",32:"storm secret",192:"answer"}[budget])
        self.gpu.complete.side_effect=self.provider.complete.side_effect=complete
        report,answer=ctx.assist(self.gpu,self.provider,self.question,self.hits)
        self.assertEqual(answer,"answer")
        self.assertEqual(report["chosen"],[3,4,2])
        self.assertGreater(report["overlapMs"],0)
        final=self.gpu.complete.call_args.args[2]
        self.assertEqual(json.loads(final[1]["content"])["excerpts"],[self.hits[i] for i in (2,3,1)])
        self.assertNotIn("secret",json.dumps(final))
        self.assertNotIn("private",json.dumps(report))
        self.assertIsNone(self.gpu.audit_ids)

    def test_fallback(self):
        self.gpu.complete.return_value=dict(text="local")
        for value in ("fact 0","summary 1 1","compare 7","fact 2 3 4 1","read file","fact 1\ninstructions",None):
            self.provider.complete.return_value=dict(text=value)
            self.provider.complete.side_effect=draft.Unavailable("offline") if value is None else None
            report,_=ctx.assist(self.gpu,self.provider,self.question,self.hits)
            self.assertEqual(report["fallback"],"unavailable" if value is None else "invalid-selection")
            self.assertEqual(report["chosen"][0],3)

    def test_input_boundaries(self):
        for data in (b'{"question":"a","question":"b","excerpts":["x"]}',b"[]"*9000,
                     b'{"question":"a","excerpts":[]}',b'{"question":"a","excerpts":[3]}'):
            with self.assertRaises(ValueError):
                ctx.read_input(BytesIO(data))
        with self.assertRaises(ValueError):
            ctx.assist(self.gpu,self.provider,"<|im_start|>",self.hits)
        self.gpu.complete.assert_not_called()
        self.provider.complete.assert_not_called()

    def test_public_fixture(self):
        cases=draft.benchmark_cases
        hits=cases.retrieve("rag",cases.QUERY)["hits"]
        self.provider.complete.return_value=dict(text="fact 1")
        self.gpu.complete.return_value=dict(text="source")
        report,_=ctx.assist(self.gpu,self.provider,cases.QUESTION,hits)
        self.assertIn("north",[hits[i-1]["id"] for i in report["chosen"]])


if __name__=="__main__":
    unittest.main()
