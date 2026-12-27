# SPDX-License-Identifier: EUPL-1.2
"""Synthetic FLM admission, cancellation and evidence checks. No devices needed."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import xdna_context as context
import xdna_draft as draft


MESSAGES=[dict(role="system",content="Follow instructions."),dict(role="user",content="Private task.")]


class TimingTests(unittest.TestCase):
    def test_finish_never_extends_a_previous_halt(self):
        stop=threading.Event()
        guard=draft._StreamGuard(stop)
        with patch.object(time,"monotonic",return_value=10) as clock:
            self.assertFalse(guard.is_set())
            guard.finish()
            clock.return_value=10.9
            guard.finish()
            self.assertFalse(guard.is_set())
            clock.return_value=11
            self.assertTrue(guard.is_set())
            stop.set()
            self.assertTrue(draft._StreamGuard(stop).is_set())

    def test_checked_chat_backoff_rechecks_and_recovers(self):
        gpu=SimpleNamespace(moe=True,draft_policy="stream")
        reference=dict(promptTokens=2,stop="length",decisions=32,callMs=200,firstMs=100,
                       decodeTPS=40,prompt="p",output="q")
        probe=dict(reference,accepted=0,proposed=1,callMs=210,firstContentMs=5,outcome="rejected")
        def run(*args,**kwargs):
            return (reference if args[5]=="gpu" else probe,"verified",([1],[2]))
        def check(bypass):
            result,text=draft.compare(gpu,None,None,MESSAGES,32,chat=True)
            self.assertEqual((text,result["bypassed"]),("verified",bypass))
            if bypass:
                self.assertEqual(result["skipReason"],"cooldown")
        with patch.object(draft,"turn",side_effect=run) as turn, patch.object(time,"perf_counter",return_value=1) as clock:
            for count in (4,8,16,16):
                check(False)
                check(False)
                for _ in range(count):
                    check(True)
            self.assertEqual(turn.call_count,60)
            with patch.dict(probe,accepted=1,callMs=160,outcome="accepted"):
                check(False)
            self.assertEqual(gpu.draft_backoff,0)
            check(False)
            check(False)
            self.assertEqual(gpu.draft_history[1],4)
            clock.return_value=62
            check(False)
            self.assertEqual(gpu.draft_backoff,0)
            self.assertEqual(gpu.draft_history[1],0)

    def test_mismatch_and_cancel_cannot_enable_later_bypasses(self):
        gpu=SimpleNamespace(moe=False,draft_policy="stream")
        reference=dict(promptTokens=2,stop="length",decisions=12,callMs=200,
                       firstMs=90,decodeTPS=50,prompt="p",output="q")
        probe=dict(reference,accepted=0,proposed=1,callMs=210,firstContentMs=500,outcome="rejected")
        for reason in ("text","tokens","cancel"):
            stop=threading.Event()
            def run(*args,**kwargs):
                if args[5]=="gpu":
                    return reference,"verified",([1],[2])
                if reason=="cancel":
                    stop.set()
                return probe,("wrong" if reason=="text" else "verified"),([1],[3 if reason=="tokens" else 2])
            with patch.object(draft,"turn",side_effect=run):
                result,answer=draft.compare(gpu,None,None,MESSAGES,12,chat=True,cancelled=stop)
            if reason!="cancel":
                self.assertEqual((result["status"],answer),("different-output",None))
            self.assertNotIn("draft_history",vars(gpu))
            self.assertNotIn("stream_estimate",vars(gpu))

    def test_rejected_helper_does_not_break_gpu_handshake(self):
        gpu=SimpleNamespace(moe=True,name=draft.g.MOE,backend="test",draft_policy="stream",
                            draft_protocol=3,helper=Mock())
        gpu.helper.return_value.stream.side_effect=draft.npu_plugins.DraftFailure("flm-placement")
        # A completed failed future must send empty proposals to every poll.
        class Immediate:
            @staticmethod
            def submit(fn):
                from concurrent.futures import Future
                future=Future()
                try:
                    future.set_result(fn())
                except Exception as error:
                    future.set_exception(error)
                return future
        completed=[]
        def target(*args,draft,policy):
            for pos in (5,7,9):
                self.assertIsNone(draft(pos))
            completed.append(True)
        gpu.complete=target
        failure={}
        with self.assertRaisesRegex(draft.npu_plugins.DraftFailure,"flm-placement"):
            draft.turn(gpu,None,Immediate(),MESSAGES,32,"draft",failure=failure,helper_limit=32)
        self.assertEqual(completed,[True])
        self.assertEqual(failure["step"],"flm-drain")

    def test_deadline_matches_empty_worker_poll_sequence(self):
        for moe in (True,False):
            for budget in range(3,1025):
                row=dict(callMs=1e5,decisions=budget,firstMs=100,decodeTPS=50)
                position=5 if moe else 1
                last=0
                while position<budget-1:
                    last=position
                    if position>=127:
                        break
                    position+=6 if position>=15 else 2
                expected=100+20*(last-1) if last else 0
                self.assertEqual(draft.poll_deadline_ms(row,budget,moe),expected)

    def test_first_content_can_precede_completion_but_miss_last_poll(self):
        gpu=SimpleNamespace(moe=True,draft_policy="stream")
        reference=dict(promptTokens=2,stop="length",decisions=192,callMs=4900,firstMs=100,decodeTPS=40)
        deadline=draft.poll_deadline_ms(reference,192,True)
        self.assertEqual(deadline,3300)
        draft.observe(gpu,dict(firstContentMs=3100,firstArrivalMs=3400,accepted=1),4300,4900)
        self.assertIsNone(draft.skip_reason(gpu,192,4900))
        with patch.object(draft,"turn",return_value=(reference,"verified",None)) as turn:
            info,answer=draft.compare(gpu,None,None,MESSAGES,192,chat=True)
        self.assertEqual(turn.call_count,1)
        self.assertTrue(info["bypassed"])
        self.assertEqual(info["skipReason"],"late")
        self.assertEqual(answer,"verified")
        gpu.force_stream=True
        self.assertIsNone(draft.skip_reason(gpu,192,4900,deadline))
        gpu.force_stream=False
        gpu.stream_estimate=(3400,time.perf_counter()-61)
        self.assertIsNone(draft.skip_reason(gpu,192,4900,deadline))

    def test_eos_reduces_window_and_raw_realign_is_unchanged(self):
        gpu=SimpleNamespace(moe=True,draft_policy="realign",stream_estimate=(420,time.perf_counter()))
        deadline=draft.poll_deadline_ms(dict(callMs=600,firstMs=100,decodeTPS=50,decisions=22),1024,True)
        self.assertEqual(deadline,380)
        self.assertIsNone(draft.skip_reason(gpu,1024,600,deadline))
        gpu.adaptive_realign=True
        self.assertEqual(draft.skip_reason(gpu,1024,600,deadline),"late")

    def test_cancel_during_stream_drops_chunks_and_prevents_restart(self):
        gpu=SimpleNamespace(moe=True,name=draft.g.MOE,backend="test",draft_policy="realign",
                            draft_protocol=3,adaptive_realign=True,helper=Mock())
        cancelled=threading.Event()
        ready=threading.Event()
        released=threading.Event()
        def helper(messages,budget,emit):
            self.assertTrue(emit("private proposal"))
            ready.set()
            self.assertTrue(released.wait(3))
            self.assertFalse(emit("ignored"))
            return dict(firstContentMs=1,requestMs=2,placementMs=0,stopped=True,transport="sse")
        def target(*args,draft,policy):
            self.assertTrue(ready.wait(3))
            self.assertEqual(draft(5),"private proposal")
            cancelled.set()
            draft(5,b"prefix")
            released.set()
            self.assertIsNone(draft(7))
            gpu.audit_ids=([1,2],list(range(64)))
            gpu.timings=dict(ggmlDecisions=64,ggmlReset=False,firstMs=.00001,draftTokens=5,
                draftWaitMs=0,ggmlProposed=0,ggmlAccepted=0,specPasses=0,ggmlPasses=63,
                replayTokens=0,replayMs=0,draftAfter=5,draftPolls=2,halted="late",lastPoll=7,
                streamWindows=[],firstCommon=0,firstCompared=4,rebasedAt=5)
            return dict(text="answer",finish_reason="length",prompt_tokens=2,
                        native_generated_tokens=64,reused_tokens=0,seconds=.00000005)
        gpu.helper.return_value.stream.side_effect=helper
        gpu.complete=target
        with ThreadPoolExecutor(max_workers=1) as pool:
            row,_,_=draft.turn(gpu,None,pool,MESSAGES,64,"draft",control_ms=500,cancelled=cancelled)
        gpu.helper.return_value.stream.assert_called_once()
        self.assertNotIn("draft_history",vars(gpu))
        self.assertNotIn("private",json.dumps(row))
        self.assertGreaterEqual(row["firstArrivalMs"],row["firstContentMs"])


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.hits=[dict(id=str(i),text=f"Private sample {i}") for i in range(1,6)]
        self.gpu=Mock()
        self.gpu.complete.return_value=dict(text="local answer")
        self.helper=Mock()

    def test_explicit_sets_do_not_require_ranking_or_planning(self):
        for question,indices in (("Confronta. Usa solo [3] e [1].",[3,1]),
                                 ("Compare. Use only [5], [2] and [4].",[5,2,4])):
            self.gpu.reset_mock()
            report,_=context.assist(self.gpu,self.helper,question,self.hits,direct=True)
            self.gpu.complete.assert_called_once()
            self.helper.complete.assert_not_called()
            self.assertEqual(report["intent"],"compare")
            self.assertEqual(report["chosen"],indices)
            self.assertIsNone(report["rankingValid"])
            sent=json.loads(self.gpu.complete.call_args.args[2][1]["content"])
            self.assertEqual(sent["excerpts"],[self.hits[i-1] for i in indices])

    def test_missing_or_conflicting_constraints_never_widen_access(self):
        for q in ("Use only [8].","Use only [1]. Use only [3].","Question [2]. Use only [1].",
                  "Usa solo [1], [2], [3] e [4]."):
            with self.assertRaises(ValueError):
                context.assist(self.gpu,self.helper,q,self.hits,direct=True)
        self.helper.complete.assert_not_called()
        self.gpu.complete.assert_not_called()
        self.assertEqual(context.source_set("Do not use only [1].",self.hits),[])

    def test_invalid_rankings_are_classified_without_content(self):
        for value,issue in (("private","container"),([],"count"),([True],"type"),([6],"range"),([1,1],"duplicate")):
            self.helper.complete.return_value=dict(text=json.dumps(dict(intent="fact",sources=value)))
            report,_=context.assist(self.gpu,self.helper,"Compare samples",self.hits)
            self.assertEqual(report["rankingStatus"],"indices")
            self.assertEqual(report["rankingIssue"],issue)
            self.assertFalse(report["rankingValid"])
            self.assertNotIn("private",json.dumps(report).lower())

    def test_invalid_worker_reply_and_incorrect_intent(self):
        for reply in (None,dict(text='{"intent":"fact","sources":[1]}')):
            self.helper.complete.return_value=reply
            report,_=context.assist(self.gpu,self.helper,"Confronta [2] e [4]",self.hits)
            self.assertEqual(report["intent"],"compare")
            self.assertTrue({2,4}.issubset(report["chosen"]))
            if reply is None:
                self.assertEqual(report["fallback"],"unavailable")


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.stream=dict(status="stream-ready")
        self.rank=dict(status="context-complete",factsPassed=True,rankingValid=False)
        self.direct=dict(status="context-complete",factsPassed=True,rankingStatus="not-requested",chosen=[1])
        rows=[dict(mode=mode,prompt="test",output="test",stop="length",decisions=64,promptTokens=23)
              for mode in draft.ORDER]
        self.raw=dict(status="matched",tokenAudit=True,draftRevision=2,target=draft.g.MOE,
                      policy="realign",forceStream=False,
                      cases={name:dict(rows=deepcopy(rows)) for name in draft.TASKS+("moe",)},
                      summary=dict(helperCalls=44,latencyChangePct=2.88))
        self.guarded=deepcopy(self.raw)
        self.guarded.update(adaptiveRealign=True,summary=dict(helperCalls=8,latencyChangePct=2.4,
                           bypassed=16,lateRetriesSkipped=6,accepted=0,proposed=0))

    def run_check(self):
        with patch.object(draft,"execute",side_effect=[self.stream,self.rank,self.direct,self.raw,self.guarded]) as exe:
            result=draft.suite(acceleration=True)
        self.assertEqual(exe.call_args.kwargs,dict(policy="adaptive-realign"))
        return result

    def test_comparison_checks_parity_separate_from_ranking_success(self):
        result=self.run_check()
        self.assertEqual(result["status"],"suite-complete")
        self.assertEqual(result["comparison"]["matchedRows"],48)
        self.assertEqual(result["comparison"]["rawCalls"],44)
        self.assertEqual(result["comparison"]["adaptiveCalls"],8)
        self.assertFalse(result["rankingValid"])

    def test_missing_or_altered_decision_blocks_comparison(self):
        rows=self.guarded["cases"]["moe"]["rows"]
        for field in ("prompt","output","stop","decisions","promptTokens","mode"):
            with patch.dict(rows[-1],{field:"changed"}):
                self.assertEqual(self.run_check()["failed"],"control-parity")
        rows.pop()
        self.assertEqual(self.run_check()["failed"],"control-parity")

    def test_citation_checks_are_mandatory(self):
        self.direct["factsPassed"]=False
        result=self.run_check()
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(result["failed"],"source-checks")
        self.assertNotIn("comparison",result)


if __name__=="__main__":
    unittest.main()
