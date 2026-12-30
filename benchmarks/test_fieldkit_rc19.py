# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit","tools","benchmarks","benchmarks/qwen")]
import campaign
import compute
import flm_probe
import xdna_parallel as parallel


class Prefill(unittest.TestCase):
    def test_isolated_prompt_kernel(self):
        def arm(tile):
            return dict(paired=True, pairedPrefill=tile, placement=dict(gpu_cpu_matrices=0),samples=[
                dict(idsSha256=str(i),minPaired=24,minPrefillFused=24,
                     minPairedPrefill=24*tile,maxPairedPrefill=24*tile,
                     medianFirstSeconds=.91 if tile else 1,
                     medianWallSeconds=9 if tile else 10,medianDecodeTps=10)
                for i in range(2)])
        arms = [arm(False),arm(True),arm(False)]
        baseline = arm(False)
        def verdict():
            return compute.prefill_verdict(arms,baseline)
        self.assertEqual(verdict(),"observed-benefit")
        for idx,key,value,reason in (
                (1,"minPairedPrefill",0,"kernel-unconfirmed"),(0,"maxPairedPrefill",1,"kernel-unconfirmed"),
                (2,"minPrefillFused",0,"kernel-unconfirmed"),(1,"minPaired",0,"kernel-unconfirmed"),
                (1,"idsSha256","x","token-mismatch"),(2,"medianFirstSeconds",1.24,"unstable-controls"),
                (1,"medianDecodeTps",9,"keep-original"),(1,"medianFirstSeconds",.99,"keep-original"),
                (1,"medianWallSeconds",10,"keep-original")):
            with patch.dict(arms[idx]["samples"][1],{key:value}):
                self.assertEqual(verdict(),reason)
        with patch.dict(baseline["samples"][0],idsSha256="different"):
            self.assertEqual(verdict(),"token-mismatch")
        with patch.dict(arms[2]["placement"],gpu_cpu_matrices=1):
            self.assertEqual(verdict(),"placement-changed")
        self.assertTrue(campaign.safe_metrics(arms))


class Helper(unittest.TestCase):
    def test_censored_first_content(self):
        gpu = SimpleNamespace(moe=False)
        def miss(count):
            parallel.observe(gpu,dict(accepted=0,proposed=0,generated=count,skipReason="late"),500,None)
        def control(reason):
            self.assertEqual(parallel.admission(gpu,32),reason)
            parallel.observe(gpu,dict(accepted=0,generated=32),500,reason)
        miss(64)
        for _ in range(2):
            control("cooldown")
        self.assertIsNone(parallel.admission(gpu,32))
        miss(48)
        for _ in range(4):
            control("cooldown")
        self.assertIsNone(parallel.admission(gpu,49))
        with patch.object(parallel,"perf_counter",return_value=gpu.parallel_cost["until"]+1):
            self.assertIsNone(parallel.admission(gpu,32))
        for _ in range(4):
            control("late")
        self.assertIsNone(parallel.admission(gpu,32))
        parallel.observe(gpu,dict(accepted=2,proposed=4,generated=32),300,None,first_ms=100)
        self.assertEqual(gpu.parallel_cost["misses"],0)
        self.assertTrue(campaign.safe_metrics(gpu.parallel_cost))

    def test_label_stream(self):
        for label in ("1","2","3"," <think>\n </think>\t2 \n"):
            for i in range(len(label)+1):
                self.assertTrue(parallel.LabelPrefix().publish(label[:i]))
        for bad in ("12","1 x","<think>x","<think></think>0","4"," " * 129,"[2]","２"):
            self.assertFalse(parallel.LabelPrefix().publish(bad))

    def test_stop_requires_receipt_and_does_not_accept_a_prefix(self):
        def stream(messages, limit, add, **kwargs):
            self.assertTrue(messages[-1]["content"].endswith("/no_think"))
            self.assertTrue(add("2"))
            if extra:
                self.assertFalse(add(extra))
            return dict(stopped=ack,transport="sse",firstContentMs=1)
        gpu = SimpleNamespace(helper=lambda _:SimpleNamespace(stream=stream))
        for extra,ack in (("",False),(" private",True)):
            _,intent,timing,*_ = parallel.prepare_next(gpu,None,"Compare A and B",compact=True)
            self.assertEqual(intent,None if extra else "compare")
            self.assertEqual(timing["earlyStop"],bool(extra))
            self.assertNotIn("private",json.dumps(timing))
        ack = False
        with self.assertRaises(parallel.draft.npu_plugins.DraftFailure):
            parallel.prepare_next(gpu,None,"Compare A and B",compact=True)

    def test_two_digit_trial_is_distinct_and_strict(self):
        for value in ("42.","[4,2]","4","4 2","４２","<think>42</think>42","042","42 extra"):
            self.assertNotEqual(flm_probe.extract_digits(value,[4,2]),"correct")
        self.assertEqual(flm_probe.extract_digits(" <think>\n</think>\n42 ",[4,2]),"correct")
        def stream(agent,messages,n,publish,fast):
            query = messages[-1]["content"]
            digits = "Two digits" in query
            order.append(digits)
            pair = [4,2] if "Shelf 4" in query else [3,7]
            publish("private" if bad and digits else "".join(map(str,pair)) if digits else json.dumps(pair))
            ms = 90 if digits else 100
            return dict(transport="sse",firstContentMs=ms,requestMs=ms+1,
                        stages=dict(reused=not cold,prefillMs=8,requestBytes=100))
        with patch.object(flm_probe.flm,"stream_draft",side_effect=stream):
            for bad,cold in ((True,False),(False,True),(False,False)):
                order = []
                data = flm_probe.extraction(None,digits=True)
                self.assertEqual(order,[False,True,True,False]*2)
                self.assertEqual(data["candidateCorrect"],0 if bad else 4)
                self.assertEqual(data["controlCorrect"],4)
                self.assertEqual(data["faster"],not (bad or cold))
                self.assertTrue(campaign.safe_metrics(data))
                self.assertNotIn("private",json.dumps(data))


if __name__=="__main__":
    unittest.main()
