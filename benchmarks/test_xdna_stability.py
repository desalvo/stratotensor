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
            self.assertEqual((result["status"],answer),
                             ("cancelled" if reason=="cancel" else "different-output",None))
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


class PrefixChecks(unittest.TestCase):
    def setUp(self):
        self.enable=patch.dict(draft.os.environ,STRATO_XDNA_PREFIX_CHECK="1")
        self.enable.start()
        self.addCleanup(self.enable.stop)
        self.stop=threading.Event()
        self.answer="Verified by GPU"
        self.fragment="Different first fragment"
        self.sent=threading.Event()
        self.launched=threading.Event()
        self.gpu=SimpleNamespace(name=draft.g.MOE,backend="test",moe=True,draft_policy="stream",
                                 draft_protocol=3,helper=Mock(),complete=Mock(side_effect=self.target))
        self.gpu.helper.return_value.stream.side_effect=self.helper
        self.sample=draft.g.sample

    def prime(self):
        now=time.perf_counter()
        self.gpu.draft_prefix_history=((500,now),(600,now))

    def helper(self,messages,limit,piece):
        self.assertEqual(messages,MESSAGES)
        self.assertNotIn("Verified by GPU",json.dumps(messages))
        stopped=not piece(self.fragment)
        self.sent.set()
        return dict(firstContentMs=500,requestMs=501,placementMs=1,stopped=stopped,
                    chunks=1,helperTokens=None,transport="sse")

    def target(self,name,backend,messages,budget,*,draft,policy=None):
        if draft:
            self.launched.set()
            self.assertTrue(self.sent.wait(3))
            self.assertEqual(draft(5),self.fragment)
            draft()
            self.sent.clear()
        self.gpu.audit_ids=([1,2],list(range(32)))
        self.gpu.timings=dict(ggmlDecisions=32,ggmlReset=False,firstMs=100,draftTokens=5,
            draftWaitMs=0,ggmlProposed=0,ggmlAccepted=0,specPasses=0,ggmlPasses=31,
            replayTokens=0,replayMs=0,draftAfter=5,draftPolls=1,halted="prefix",lastPoll=5,
            streamWindows=[],firstCommon=0,firstCompared=4)
        return dict(text=self.answer,finish_reason="length",prompt_tokens=2,
                    native_generated_tokens=32,reused_tokens=0,seconds=1)

    def check(self):
        def measured(inputs,outputs,stop,budget,elapsed,first,decode):
            return self.sample(inputs,outputs,stop,budget,10,first,decode)
        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(draft.g,"sample",measured):
            return draft.compare(self.gpu,None,pool,MESSAGES,32,chat=True,cancelled=self.stop)

    def test_repeated_disjoint_prefixes_avoid_only_redundant_gpu_passes(self):
        for enabled,passes,conflicts in (("0",60,0),("1",54,6)):
            self.reset_worker()
            with patch.dict(draft.os.environ,STRATO_XDNA_PREFIX_CHECK=enabled):
                skips=[]
                for _ in range(52):
                    info,answer=self.check()
                    self.assertEqual((info["status"],answer),("matched",self.answer))
                    self.assertNotIn(self.fragment,json.dumps(info))
                    if info.get("skipReason")=="prefix":
                        self.assertGreater(info["draftMs"],0)
                        self.assertEqual((info["accepted"],info["proposed"]),(0,0))
                    skips.append(info.get("skipReason"))
                self.assertEqual(skips.count("prefix"),conflicts)
                self.assertEqual(skips.count("cooldown"),44)
                self.assertEqual(self.gpu.helper.call_count,8)
                self.assertEqual(self.gpu.complete.call_count,passes)

    def reset_worker(self):
        for field in ("draft_prefix_history","draft_history","draft_backoff","stream_estimate"):
            vars(self.gpu).pop(field,None)
        self.gpu.complete.reset_mock()
        self.gpu.helper.reset_mock()
        self.sent.clear()

    def test_ambiguous_first_byte_or_shared_initial_preserves_full_token_check(self):
        for fragment in ("V","Vague","Verified by GPU"," Verified by GPU","\tX","?V","È","\u200dV"):
            with self.subTest(fragment=fragment):
                self.reset_worker()
                self.prime()
                self.fragment=fragment
                info,answer=self.check()
                self.assertFalse(info["bypassed"])
                self.assertEqual(answer,self.answer)
                self.assertEqual(self.gpu.helper.call_count,1)
                self.assertEqual(self.gpu.complete.call_count,2)

    def test_split_first_token_can_still_produce_an_accepted_proposal(self):
        self.prime()
        self.fragment="Verified by"
        def helper(messages,limit,piece):
            self.assertTrue(piece("V"))
            self.assertTrue(piece("erified by"))
            self.sent.set()
            return dict(firstContentMs=500,requestMs=501,placementMs=1,stopped=False,
                        chunks=2,helperTokens=3,transport="sse")
        def accepted(*args,**kw):
            result=self.target(*args,**kw)
            if kw["draft"]:
                self.gpu.timings.update(firstCommon=4,ggmlAccepted=1,ggmlProposed=1,
                                        specPasses=1,streamWindows=[[5,1,1]],halted=None)
            return result
        self.gpu.helper.return_value.stream.side_effect=helper
        self.gpu.complete.side_effect=accepted
        info,answer=self.check()
        self.assertEqual((info["accepted"],info["proposed"],answer),(1,1,self.answer))
        self.assertEqual(self.gpu.helper.call_count,1)
        self.assertEqual(self.gpu.draft_prefix_history,())

    def test_full_pass_still_rejects_mismatched_ids_for_identical_text(self):
        self.prime()
        self.fragment=self.answer
        def wrong(*args,**kw):
            result=self.target(*args,**kw)
            if kw["draft"]:
                self.gpu.audit_ids[1][0]=42
            return result
        self.gpu.complete.side_effect=wrong
        result,answer=self.check()
        self.assertEqual((result["status"],answer),("different-output",None))
        self.assertNotIn("draft_history",vars(self.gpu))

    def test_admission_requires_recent_verified_disjoint_streams_and_sufficient_time(self):
        self.prime()
        window=lambda ms=10000: draft._prefix_window(self.gpu,self.answer,ms)
        self.assertEqual(window(),("V",.76))
        self.assertIsNone(window(3000))
        for name,value in (("draft_policy","realign"),("force_stream",True),("draft_protocol",2),
                           ("name","other"),("draft_prefix_history",((500,time.perf_counter()-61),(500,time.perf_counter())))):
            with patch.object(self.gpu,name,value,create=True):
                self.assertIsNone(window())
        for text in (""," Ver","\nVer","<think>","È","\u200dV"):
            self.assertIsNone(draft._prefix_window(self.gpu,text,10000))
        for variant in (dict(firstCommon=1),dict(firstCompared=0),dict(proposed=1),dict(transport="json"),
                        dict(halted="cost"),dict(accepted=1,proposed=1,halted=None)):
            self.prime()
            metrics=dict(firstContentMs=500,accepted=0,proposed=0,halted="prefix",firstCommon=0,
                         firstCompared=1,transport="sse")
            metrics.update(variant)
            draft.observe(self.gpu,metrics,3000,6000,live=True)
            self.assertIsNone(window())

    def test_late_conflict_does_not_abort_started_gpu_pass(self):
        self.prime()
        def late(*args):
            self.assertTrue(self.launched.wait(3))
            return self.helper(*args)
        self.gpu.helper.return_value.stream.side_effect=late
        with patch.object(draft,"_prefix_window",return_value=("V",.001)):
            info,answer=self.check()
        self.assertEqual((info["bypassed"],answer),(False,self.answer))
        self.assertEqual(self.gpu.complete.call_count,2)

    def test_unconfirmed_stop_or_cancellation_releases_no_answer(self):
        for issue in ("stop","chunks","cancel","failure","placement","timing","tokens","extra"):
            self.reset_worker()
            self.stop.clear()
            self.prime()
            history=self.gpu.draft_prefix_history
            def broken(*args):
                if issue=="failure":
                    raise draft.npu_plugins.DraftFailure("flm-placement")
                result=self.helper(*args)
                self.assertTrue(result["stopped"])
                if issue=="cancel":
                    self.stop.set()
                else:
                    result.update({"stop":dict(stopped=False),"chunks":dict(chunks=2),
                                   "placement":dict(placementMs=-1),"timing":dict(requestMs=float("nan")),
                                   "tokens":dict(helperTokens=True),"extra":dict(text="invalid")}[issue])
                return result
            self.gpu.helper.return_value.stream.side_effect=broken
            if issue=="cancel":
                info,answer=self.check()
                self.assertEqual((info["status"],answer),("cancelled",None))
            else:
                with self.assertRaises(draft.Unavailable):
                    self.check()
            self.assertEqual(self.gpu.complete.call_count,1)
            self.assertNotIn("draft_history",vars(self.gpu))
            self.assertEqual(self.gpu.draft_prefix_history,history)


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
