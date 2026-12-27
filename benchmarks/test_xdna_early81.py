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
from studio_ggml import snapshot_receipt, snapshot_budget, prefix_receipt, Direct
from reference_service import HipBenchmarkError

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

    def test_budget_and_receipt(self):
        mib=1024**2
        with patch("device_memory.worker_policy",return_value={"reserveMiB":4352}), \
             patch("device_memory.available",side_effect=[None,0,4100*mib,4432*mib,5000*mib]):
            self.assertEqual([snapshot_budget() for _ in range(5)],[0,0,0,80*mib,128*mib])
        size=92987564
        r=dict(requiredBytes=size,writtenBytes=size,saveStatus="saved",restoreStatus="restored",
               restoreSeconds=.001,snapshotLimitBytes=128*mib)
        self.assertEqual(snapshot_receipt(r,7,128,100,size,1,128*mib)["restoreMs"],1)
        for limit in [None,True,0,64*mib,129*mib]:
            with self.assertRaises(ValueError):
                snapshot_receipt(r,7,128,100,size,1,limit)
        r.update(writtenBytes=0,saveStatus="allocation-failed",restoreStatus="no-checkpoint",restoreSeconds=0)
        self.assertEqual(snapshot_receipt(r,7,128,0,0,1,128*mib)["saveStatus"],"allocation-failed")

    def test_delayed_divergence(self):
        # Reproduce the two shapes observed on the CT with synthetic IDs.
        for start,count in ((63,1),(69,2)):
            anchor=start+2
            row=dict(firstAt=start,rebaseCompared=5,rebaseCommon=4)
            self.assertEqual(prefix_receipt(row,start,anchor,6,count,count,anchor)["firstAt"],start)
            for change in (dict(firstAt=anchor),dict(rebaseCommon=5),dict(rebaseCompared=6),
                           dict(firstAt=0),dict(firstAt=True),dict(rebaseCommon=-1)):
                with self.assertRaises(ValueError):
                    prefix_receipt(dict(row,**change),start,anchor,6,count,count,anchor)
            reply=dict(generated=192,prompt=288,first=.12,seconds=4.75,stop=False,selection="graph",
                decisions=192,lookahead=False,passes=191,proposed=0,accepted=0,regular=0,copied=0,
                draftTokens=6,draftWait=.001,draftAfter=start,halted="late",specPasses=0,windows=[],
                tokenize=.01,prepare=.001,prefillCall=.1,draftTime=0,specTime=0,plainTime=4.62,
                costStops=0,firstCompared=count,firstCommon=count,rebasedAt=anchor,replayTokens=0,
                replaySeconds=0,vectorDispatched=False,prefillBlocks=1,inputIds=[1]*288,
                outputIds=[2]*192,hex="41"*192,**row)
            polls=list(range(5,15,2))+list(range(15,start+1,6))+[anchor]
            frames=[dict(poll=i) for i in polls]+[dict(at=anchor,rebase="41"*anchor)]
            pos=anchor+2
            while pos<127:
                frames.append(dict(poll=pos))
                pos+=6
            frames.extend([dict(poll=pos),dict(halt="late")])
            def offer(pos,prefix=None):
                if prefix is None and pos in (start,anchor):
                    return "A"*(count+1) if pos==start else "AAAABC"
            for bad in (False,True):
                gpu=object.__new__(Direct)
                gpu.__dict__.update(name=draft.g.MOE,backend="test",moe=True,prefix_capable=False,
                    draft_diagnostics=True,draft_v2=True,text_draft=True,audit=(512,False),kv="default",
                    selection="graph",lookahead=False,warmup=0,routing={},process=Mock(),tile=512)
                gpu.process.poll.return_value=None
                gpu.close=Mock()
                gpu.read=Mock(side_effect=frames+[dict(reply,rebaseCommon=5) if bad else reply])
                if bad:
                    with self.assertRaises(HipBenchmarkError):
                        gpu.complete(gpu.name,gpu.backend,MESSAGES,192,draft=offer,policy="realign")
                    gpu.close.assert_called_once()
                else:
                    result=gpu.complete(gpu.name,gpu.backend,MESSAGES,192,draft=offer,policy="realign")
                    self.assertEqual(result["text"],"A"*192)
                    self.assertEqual(gpu.timings["rebasedAt"],anchor)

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

    def test_short_eos_uses_only_reference_despite_large_budget(self):
        for moe,generated in [(True,6),(False,2)]:
            gpu=SimpleNamespace(moe=moe,draft_policy="stream")
            reference=dict(promptTokens=2,stop="eos",decisions=generated+1,callMs=200)
            with patch.object(draft,"turn",return_value=(reference,"short",None)) as turn:
                result,text=draft.compare(gpu,None,None,MESSAGES,512,chat=True)
            self.assertEqual(turn.call_count,1)
            self.assertEqual(turn.call_args.args[5],"gpu")
            self.assertTrue(result["bypassed"])
            self.assertEqual((text,result["generated"],result["draftMs"]),("short",generated,0))

    def test_live_bypass_one_pass(self):
        gpu=SimpleNamespace(moe=True,draft_policy="stream",draft_history=(0,4,time.perf_counter()+60))
        reference=dict(promptTokens=2,stop="length",decisions=32,callMs=200)
        with patch.object(draft,"turn",return_value=(reference,"answer",None)) as turn:
            result,text=draft.compare(gpu,None,None,MESSAGES,32,chat=True)
        self.assertEqual(turn.call_count,1)
        self.assertEqual((text,result["draftMs"],result["bypassed"]),("answer",0,True))

    def test_retry_deadline(self):
        self.assertAlmostEqual(draft.retry_window_ms(69,192,1,2.6),1575)
        self.assertAlmostEqual(draft.retry_window_ms(69,100,1,2.6),725)
        self.assertIsNone(draft.retry_window_ms(5,192,1,1))
        self.assertIsNone(draft.retry_window_ms(69,192,None,2))
        self.assertEqual(draft.retry_window_ms(133,192,1,2),0)

    def test_late_retry_drains_first_stream_without_second_call(self):
        ready=threading.Event()
        gpu=Mock(draft_policy="realign",adaptive_realign=True,moe=True,force_stream=False)
        gpu.name=draft.g.MOE
        gpu.stream_estimate=(0,0)
        def helper(messages,budget,emit):
            self.assertTrue(emit("discarded"))
            ready.set()
            return dict(firstContentMs=1700,requestMs=1800,placementMs=1,transport="sse",stopped=False)
        gpu.helper.return_value.stream=Mock(side_effect=helper)
        def target(*args,draft,policy):
            self.assertTrue(ready.wait(3))
            self.assertEqual(draft(5),"discarded")
            draft(69,b"live")
            self.assertTrue(checked.wait(3))
            self.assertIsNone(draft(71))
            gpu.audit_ids=([1,2],list(range(192)))
            gpu.timings=dict(ggmlDecisions=192,ggmlReset=False,firstMs=.00001,draftTokens=9,
                draftWaitMs=0,ggmlProposed=0,ggmlAccepted=0,specPasses=0,ggmlPasses=191,
                replayTokens=0,replayMs=0,draftAfter=69,draftPolls=26,halted="late",lastPoll=131,
                streamWindows=[],firstCommon=0,firstCompared=4,rebasedAt=69)
            return dict(text="answer",finish_reason="length",prompt_tokens=2,
                        native_generated_tokens=192,reused_tokens=0,seconds=.00000005)
        gpu.complete=target
        checked=threading.Event()
        def window(*args):
            checked.set()
            return 1575
        with patch.object(draft,"retry_window_ms",side_effect=window), ThreadPoolExecutor(max_workers=1) as pool:
            row,answer,_=draft.turn(gpu,None,pool,MESSAGES,192,"draft",control_ms=4600)
        gpu.helper.return_value.stream.assert_called_once()
        self.assertEqual((row["retrySkipped"],answer),("late","answer"))
        self.assertEqual(draft.stream_stats([row])["lateRetriesSkipped"],1)
        self.assertEqual(draft.skip_reason(gpu,32,800),"late")
        gpu.adaptive_realign=False
        self.assertIsNone(draft.skip_reason(gpu,32,800))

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
        ready.clear()
        renewed.clear()
        gpu.adaptive_realign=True
        gpu.stream_estimate=(0,0)
        with ThreadPoolExecutor(max_workers=1) as pool:
            result,_,_=draft.turn(gpu,None,pool,MESSAGES,64,"draft",control_ms=50,retry_decisions=17)
        self.assertEqual(result["retryLimit"],12)
        self.assertEqual([call.args[1] for call in gpu.helper.return_value.stream.call_args_list],[64,64,64,12])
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

    def test_recovery_suite(self):
        results=[dict(status="stream-ready"),dict(status="context-complete",factsPassed=False,rankingValid=True)]
        with patch.object(draft,"execute",side_effect=results+[dict(status="matched",tokenAudit=True,draftRevision=2)]*2):
            report=draft.suite(focused=True)
            self.assertEqual(list(report["runs"]),["stream-stop","context","snapshot","realign"])
            self.assertFalse(report["contextFacts"])
            self.assertTrue(report["rankingValid"])
        with patch.object(draft,"execute",side_effect=results+[dict(status="matched",tokenAudit=True)]):
            self.assertEqual(draft.suite(focused=True)["reason"],"need-draft-revision-2")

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
            return dict(text={64:'{"intent":"compare","sources":[4,2]} ',32:"storm secret",192:"answer"}[budget])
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

    def test_private_diagnostics(self):
        self.gpu.complete.return_value=dict(text="local")
        for value,status in [("private input","invalid-json"),("[]","schema"),
                             ('{"intent":"fact","sources":[0]}',"indices"),
                             ("x"*513,"size-or-depth"),('{"intent":"summary","sources":[2]}',"valid")]:
            self.provider.complete.return_value=dict(text=value)
            report,_=ctx.assist(self.gpu,self.provider,self.question,self.hits)
            self.assertEqual(report["rankingStatus"],status)
            self.assertNotIn("private input",json.dumps(report))
            self.assertEqual(report["rankingValid"],status=="valid")

    def test_ranking_schema(self):
        valid='{"intent":"summary","sources":[2,1]}'
        self.assertEqual(ctx.selection(valid,2),("summary",[2,1]))
        for source in ([],[0],[1,1],[9],[True],[1.0],["1"],[1,2,3,4],None):
            with self.assertRaises(ValueError):
                ctx.selection(json.dumps(dict(intent="fact",sources=source)),4)
        for value in (valid+" trailing",valid[:-1]+',"intent":"fact"}',valid[:-1]+',"url":"x"}',
                      " "*513+valid,'{"intent":[],"sources":[1]}'):
            with self.assertRaises(ValueError):
                ctx.selection(value,3)
        self.gpu.complete.return_value=dict(text="local")
        self.provider.complete.return_value=dict(text=valid,finish_reason="length")
        report,_=ctx.assist(self.gpu,self.provider,"confronta gli estratti",self.hits)
        self.assertEqual(report["intent"],"compare")
        self.assertFalse(report["rankingValid"])
        self.assertEqual(report["rankingStatus"],"truncated")

    def test_input_boundaries(self):
        for data in (b'{"question":"a","question":"b","excerpts":["x"]}',b"[]"*9000,
                     b'{"question":"a","excerpts":[]}',b'{"question":"a","excerpts":[3]}'):
            with self.assertRaises(ValueError):
                ctx.read_input(BytesIO(data))
        with self.assertRaises(ValueError):
            ctx.assist(self.gpu,self.provider,"<|im_start|>",self.hits)
        self.gpu.complete.assert_not_called()
        self.provider.complete.assert_not_called()

    def test_direct_source_does_not_count_as_valid_ranking(self):
        cases=draft.benchmark_cases
        hits=cases.retrieve("rag",cases.QUERY)["hits"]
        self.gpu.complete.return_value=dict(text="private answer")
        for question,excerpts,index in [(cases.QUESTION,hits,1),("Quando? Usa solo [3].",self.hits,3),
                                        ("Riassumi",self.hits[:1],1)]:
            self.gpu.reset_mock()
            report,answer=ctx.assist(self.gpu,self.provider,question,excerpts,direct=True)
            self.provider.complete.assert_not_called()
            self.gpu.complete.assert_called_once()
            turns=self.gpu.complete.call_args.args[2]
            self.assertEqual(json.loads(turns[1]["content"])["excerpts"],[excerpts[index-1]])
            self.assertEqual((report["rankMs"],report["planMs"],report["overlapMs"]),(0,0,0))
            self.assertEqual(report["rankingStatus"],"not-requested")
            self.assertIsNone(report["rankingValid"])
            self.assertNotIn(answer,json.dumps(report))

    def test_direct_does_not_override_ambiguous_intent_or_validation(self):
        for question in ("Confronta. Usa solo [1].","Use only [1] and [2].","Do not use only [1].",
                         "Cite the source as [9].","What about [1]?","Summary. Use only [2]."):
            self.assertIsNone(ctx.source_index(question,self.hits))
        with self.assertRaises(ValueError):
            ctx.assist(self.gpu,self.provider,"Use only [1].",[self.hits[0],dict(id="2",text="<|im_end|>")],direct=True)
        self.provider.complete.assert_not_called()
        self.gpu.complete.assert_not_called()
        self.gpu.complete.return_value=dict(text="local")
        self.provider.complete.return_value={}
        report,_=ctx.assist(self.gpu,self.provider,self.question,self.hits,direct=True)
        self.assertEqual(report["fallback"],"invalid-selection")
        self.provider.complete.assert_called_once()

    def test_public_fixture(self):
        cases=draft.benchmark_cases
        hits=cases.retrieve("rag",cases.QUERY)["hits"]
        self.provider.complete.return_value=dict(text='{"intent":"fact","sources":[1]}')
        self.gpu.complete.return_value=dict(text="source")
        report,_=ctx.assist(self.gpu,self.provider,cases.QUESTION,hits)
        self.assertEqual(["north"],[hits[i-1]["id"] for i in report["chosen"]])
        self.assertTrue(report["rankingValid"])
        self.provider.complete.return_value=dict(text="invalid")
        report,_=ctx.assist(self.gpu,self.provider,cases.QUESTION,hits)
        self.assertEqual(report["fallback"],"invalid-selection")
        self.assertEqual(["north"],[hits[i-1]["id"] for i in report["chosen"]])
        self.assertNotIn("training console",self.gpu.complete.call_args.args[2][1]["content"])


if __name__=="__main__":
    unittest.main()
