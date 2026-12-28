# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import threading
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/"tools"),str(Path(__file__).resolve().parent)]
import studio_models as models
import xdna_draft as trial


class Target:
    name = trial.g.DENSE
    backend = "synthetic"
    mismatch = False
    cancel = None

    def complete(self,name,device,messages,budget,*,draft):
        if draft:
            assert draft() == "private draft"
        elif self.cancel:
            self.cancel.set()
        self.audit_ids = ([1,2], [3,4,5,6 if draft and self.mismatch else 7])
        self.timings = dict(ggmlDecisions=4,ggmlReset=False,firstMs=.000001,draftTokens=4,draftWaitMs=.001,
                            ggmlProposed=2,ggmlAccepted=1,specPasses=1,ggmlPasses=2)
        if self.name == trial.g.MOE and draft:
            self.timings.update(replayTokens=4,replayMs=.125)
        return dict(text="verified response",finish_reason="eos",prompt_tokens=2,
                    native_generated_tokens=3,reused_tokens=0,seconds=.000000002)


class Draft(unittest.TestCase):
    def setUp(self):
        self.target = Target()
        self.provider = Mock(spec=models.npu_plugins.Worker)
        self.provider.base = "http://127.0.0.1:13305/v1"
        self.row = dict(id=trial.HELPER,recipe="flm",placement="lemonade:npu",downloaded=True)
        self.info = dict(available=True,family="XDNA2",models=[self.row])
        self.provider.inspect_npu.return_value = self.info
        self.provider.complete.return_value = dict(text="private draft",native_generated_tokens=3)
        self.messages = [dict(role="system",content="Rules"),dict(role="user",content="private prompt")]
        self.events = []
        self.chat = trial.CheckedChat(self.target,self.provider,self.messages)

    def test_exact_placement(self):
        self.assertIsNone(trial.preflight(self.provider))
        for info in (dict(self.info,family="XDNA1"),dict(self.info,available=False),dict(self.info,models=[]),
                     dict(self.info,models=[self.row]*2)):
            self.provider.inspect_npu.return_value = info
            self.assertTrue(trial.preflight(self.provider))
        for change in (dict(id="other"),dict(recipe="ryzenai-llm"),dict(downloaded=1),dict(placement="lemonade:npu|gpu")):
            self.provider.inspect_npu.return_value = dict(self.info,models=[dict(self.row,**change)])
            with self.assertRaises(trial.Unavailable):
                self.chat.stream("chatml",b"",32,self.events.append,threading.Event())
        self.provider.complete.assert_not_called()

    def test_checked_chat(self):
        r = self.chat.stream("chatml",b"",32,self.events.append,threading.Event())
        self.provider.complete.assert_called_once_with(trial.HELPER,"lemonade:npu",self.messages,16)
        self.assertEqual(self.events,[dict(type="completion",text="verified response",generated_tokens=3)])
        self.assertEqual(r["draft"]["accepted"],1)
        self.assertEqual(r["native_generated_tokens"],3)
        self.assertIsNone(self.target.audit_ids)
        self.assertNotIn("private",json.dumps(r))

    def test_different_eos_same_text(self):
        self.target.mismatch = True
        with self.assertRaises(trial.Unavailable):
            self.chat.stream("chatml",b"",32,self.events.append,threading.Event())
        self.assertFalse(self.events)
        self.assertIsNone(self.target.audit_ids)

    def test_stop_before_draft(self):
        self.target.cancel = threading.Event()
        result = self.chat.stream("chatml",b"",32,self.events.append,self.target.cancel)
        self.assertEqual(result["finish_reason"],"cancelled")
        self.assertFalse(self.events[0]["text"])
        self.provider.complete.assert_not_called()

    def test_stop_during_placement_check_avoids_both_models(self):
        cancelled = threading.Event()
        def inspect(**kwargs):
            self.assertIs(kwargs["cancelled"],cancelled)
            cancelled.set()
            return self.info
        self.provider.inspect_npu.side_effect = inspect
        self.target.complete = Mock()
        for _ in range(2):
            result = self.chat.stream("chatml",b"",32,self.events.append,cancelled)
            self.assertEqual(result,dict(finish_reason="cancelled",native_generated_tokens=0,
                                         prompt_tokens=0,seconds=0))
        self.provider.inspect_npu.assert_called_once()
        self.provider.complete.assert_not_called()
        self.target.complete.assert_not_called()
        self.assertFalse(self.events)

    def test_benchmark(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            report, answer = trial.compare(self.target,self.provider,pool,self.messages,32)
        self.assertIsNone(answer)
        self.assertEqual([x["mode"] for x in report["rows"]],list(trial.ORDER))
        self.assertEqual(report["acceptance"],.5)
        for marker in ("private","verified response","outputIds","inputIds"):
            self.assertNotIn(marker,json.dumps(report))

    def benchmark(self,policy="sync"):
        self.target.name = trial.g.MOE
        def open_gpu(stack,moe,*,text_draft):
            self.assertTrue(moe and text_draft)
            if hasattr(self.target,"close"):
                stack.callback(self.target.close)
            return self.target,dict(ready=True,layers=41)
        with patch("pwd.getpwuid",return_value=Mock(pw_name="stratostudio")), \
                patch.object(trial,"sys",Mock(flags=Mock(isolated=1))), \
                patch.object(trial.npu_plugins,"discover",return_value={"lemonade":"fixture"}), \
                patch.object(trial.npu_plugins,"Worker",return_value=self.provider), \
                patch("xdna_pair.open_gpu",side_effect=open_gpu) as gpu:
            report=trial.execute(False,True,policy)
        gpu.assert_called_once()
        for marker in ("private","verified response","outputIds","inputIds"):
            self.assertNotIn(marker,json.dumps(report))
        return report

    def test_moe_workloads(self):
        report=self.benchmark()
        self.assertEqual(report["status"],"matched")
        self.assertNotIn("failure",report)
        self.assertNotIn("stage",report)
        totals=report["summary"]
        self.assertEqual((totals["measured"],totals["tokensPerMode"],totals["replays"]),(48,72,24))
        self.assertEqual((totals["replayTokens"],totals["replayMs"]),(96,3))
        self.assertEqual(report["target"],trial.g.MOE)
        self.assertEqual(list(report["cases"]),list(trial.TASKS)+["moe"])
        for case in report["cases"].values():
            self.assertEqual((len(case["rows"]),case["replays"],case["replayMs"]),(8,4,.5))
        self.assertEqual(self.provider.complete.call_count,30)

    def test_gpu_failure_after_completed_case(self):
        complete=self.target.complete
        def fail(*args,**kwargs):
            if self.target.complete.call_count==11:
                raise trial.g.HipBenchmarkError("generation")
            return complete(*args,**kwargs)
        self.target.complete=Mock(side_effect=fail)
        report=self.benchmark()
        self.assertEqual((report["status"],report["stage"],report["reason"]),
                         ("incomplete","analysis","benchmark-hip-generation"))
        self.assertEqual(list(report["cases"]),["count"])
        self.assertNotIn("summary",report)
        self.assertEqual(report["failure"],dict(phase="warmup",mode="gpu",step="target",bypassed=False))

    def test_measured_helper_error_does_not_publish_partial_samples(self):
        self.provider.complete.side_effect=[self.provider.complete.return_value,trial.Unavailable("private error")]
        report=self.benchmark()
        self.assertEqual((report["status"],report["stage"],report["reason"]),
                         ("incomplete","count","trial-unavailable"))
        self.assertEqual(report["cases"],{})
        self.assertEqual(report["failure"],dict(phase="measured",mode="draft",trial=2,step="flm-poll",bypassed=False))

    def test_late_stream_failure_reports_warmup_and_code(self):
        self.target.draft_protocol=3
        self.target.moe=True
        self.target.helper=Mock()
        self.target.helper.return_value.stream.side_effect=trial.npu_plugins.DraftFailure("flm-stop-timeout")
        complete=self.target.complete
        self.target.complete=lambda *args,draft,policy=None: complete(*args,draft=None)
        report=self.benchmark("stream")
        self.assertEqual((report["status"],report["stage"],report["reason"]),
                         ("incomplete","count","flm-stop-timeout"))
        self.assertEqual(report["failure"],dict(phase="warmup",mode="draft",step="flm-drain",bypassed=False))
        self.target.helper.return_value.stream.assert_called_once()

    def test_bypassed_target_mismatch_is_still_checked(self):
        import time
        self.target.draft_protocol=3
        self.target.moe=True
        self.target.stream_estimate=(100000,time.perf_counter())
        complete=self.target.complete
        def mismatch(*args,draft):
            self.assertIsNone(draft)
            result=complete(*args,draft=None)
            if self.target.complete.call_count==2:
                self.target.audit_ids[1][-1]+=1
            return result
        self.target.complete=Mock(side_effect=mismatch)
        report=self.benchmark("stream")
        self.assertEqual((report["status"],report["stage"]),("different-output","count"))
        self.assertEqual(report["failure"],dict(phase="warmup",mode="draft",step="parity",bypassed=True))
        self.assertNotIn("summary",report)

    def test_bad_evidence_is_separate_from_generation(self):
        complete=self.target.complete
        def reused(*args,**kwargs):
            return dict(complete(*args,**kwargs),reused_tokens=1)
        self.target.complete=reused
        report=self.benchmark()
        self.assertEqual(report["failure"]["step"],"evidence")
        self.assertEqual(report["status"],"incomplete")
        self.provider.complete.assert_not_called()

    def test_worker_close_failure_invalidates_summary(self):
        self.target.close=Mock(side_effect=OSError("private path"))
        report=self.benchmark()
        self.assertEqual((report["status"],report["stage"]),("incomplete","cleanup"))
        self.assertEqual(len(report["cases"]),6)
        self.assertNotIn("summary",report)
        self.assertNotIn("failure",report)
        self.target.close.assert_called_once()

    def test_manifest(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for value in (None,False,1,"true",True):
                (folder/"plugin.json").write_text(json.dumps(dict(textDraft=True,draftReplay=value)))
                self.assertTrue(models.gpu_plugins.draft_capable(folder,False))
                self.assertIs(models.gpu_plugins.draft_capable(folder,True),value is True)

    def test_chat_profile_only(self):
        m = object.__new__(models.StudioModels)
        m.providers = {"lemonade":self.provider}
        m.npu_task = m.adaptive = None
        m.default_device = "cpu"
        spec = dict(model=trial.g.DENSE,device=models.DRAFT_DEVICE,threads=8)
        m.key = (trial.g.DENSE,8,"ggml:hip:gfx1151:0")
        m.llama_devices = lambda:{m.key[2]:trial.g.TARGET}
        m.extra = Mock(alive=True,text_draft=True,sampling="graph",layers=37)
        with patch.dict(os.environ, STRATO_XDNA_DRAFT_CHAT="0"):
            with self.assertRaises(trial.BadRequest):
                m.select(spec,self.messages)
        with patch.dict(os.environ, STRATO_XDNA_DRAFT_CHAT="1"),patch.object(models,"cpu_limit",return_value=8):
            self.assertIsInstance(m.select(spec,self.messages),trial.CheckedChat)
            for device in (models.CONTEXT_DEVICE,models.PREFETCH_DEVICE):
                parallel = dict(spec,device=device)
                live = m.select(parallel,self.messages)
                self.assertEqual(live.context_only,device==models.CONTEXT_DEVICE)
                self.assertEqual(live.prefetch,device==models.PREFETCH_DEVICE)
                with self.assertRaises(trial.BadRequest):
                    m.select(parallel,self.messages,benchmark=True)
                with self.assertRaises(trial.BadRequest):
                    m.select(dict(parallel,threads=7),self.messages)
            for change in (dict(threads=1),dict(model="Qwen4-35B-A3B-Q8_0")):
                with self.assertRaises(trial.BadRequest):
                    m.select(dict(spec,**change),self.messages)
            with self.assertRaises(trial.BadRequest):
                m.select(spec,self.messages,benchmark=True)
            spec["model"] = trial.g.MOE
            m.key = (trial.g.MOE,8,m.key[2])
            m.extra.layers = 41
            self.assertIsInstance(m.select(spec,self.messages),trial.CheckedChat)
            m.extra.layers = 37
            m.primary = None
            with self.assertRaises(trial.Unavailable):
                m.select(spec,self.messages)
            self.assertIsNone(m.extra)
            self.provider.base="http://127.0.0.1:1234/v1"
            with self.assertRaises(trial.BadRequest):
                m.select(spec,self.messages)


if __name__=="__main__":
    unittest.main()
