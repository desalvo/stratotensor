# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit", "tools", "benchmarks")]
from test_fieldkit_rc13 import Target, MESSAGES
import campaign
import diagnose
import npu_plugins
import xdna_parallel as parallel


class SeedTarget(Target):
    control = True
    draft_alignment = draft_seed = True
    selection = "34"
    proposal = "outside"
    seeded = 0

    def stream(self, messages, limit, add, *, fast, cancelled):
        if limit == 8:
            value = "2" if "Compare" in messages[-1]["content"] else "3"
            time.sleep(.002)
            add(value)
            return dict(stopped=False, transport="sse", firstContentMs=1)
        if len(messages) >= 4 and messages[-2]["content"] == "Current":
            self.seeded += 1
            assert "Shared answer" not in messages[-1]["content"]
            self.limits.append(limit)
            add(" suffix")
            self.sent.set()
            return dict(stopped=False, transport="sse", firstContentMs=1)
        return super().stream(messages,limit,add,fast=fast,cancelled=cancelled)

    def complete(self,name,device,messages,budget,*,draft,policy="sync"):
        if self.calls in (5,6):  # The two fixed context probes have no polls.
            assert self.sent.wait(2)
        if draft:
            if policy == "seeded":
                self.sent.clear()
                draft.seed(5,b"Current")
                assert self.sent.wait(2)
                assert draft(7) == "Current suffix"
            else:
                assert policy == "aligned" and self.sent.wait(2)
                assert draft(1) == self.proposal
        result = super().complete(name,device,messages,budget,draft=None)
        if self.mismatch and policy=="seeded":
            self.audit_ids[1][-1] += 1
        return result


class Candidate(unittest.TestCase):
    def test_digits_and_compatibility(self):
        for text, value in (("34",[1,3,4]),("2",[1,2]),("0",[1]),("[3,4]",[1,3,4]),
                            ("<think>\n\n</think>\n43",[1,4,3])):
            self.assertEqual(parallel.previous_sources(text,4),(value,None))
        for text in ("3 4", "３４", "02", "333", "1", "22", "5", "34.", "text 2",
                     "<think>secret</think>34", "[3,4", "[true]", "2\n3", "24\nprivate"):
            self.assertIsNone(parallel.previous_sources(text,4)[0])
            self.assertNotIn("private",parallel.selection_format(text))

    def test_timing_validation(self):
        stages = dict(prepareMs=1,sendMs=2,headersMs=3,contentMs=4,tailMs=5,prefillMs=None,
                      reused=False,requestBytes=8)
        row = dict(firstContentMs=10,requestMs=15,placementMs=1,stopped=False,
                   transport="sse",helperTokens=None,chunks=1)
        for extra in ({},dict(stages=stages)):
            npu_plugins.checked_stream_receipt(dict(row,**extra),8,1,False)
        for invalid in (dict(tailMs=4),dict(contentMs=-1),dict(prefillMs=True),
                        dict(prefillMs=float("nan")),dict(raw="private"),dict(requestBytes=False)):
            with self.assertRaises(npu_plugins.Unavailable):
                npu_plugins.checked_stream_receipt(dict(row,stages=dict(stages,**invalid)),8,1,False)

    def test_profiles_and_privacy(self):
        gpu = SeedTarget()
        data = diagnose.compare(gpu,None)
        self.assertEqual(gpu.seeded,2)
        self.assertEqual(gpu.calls,27)
        self.assertEqual(data["contextSelections"],2)
        self.assertEqual(data["recommendation"],"gpu")
        self.assertTrue(data["independent"]["valid"])
        self.assertEqual([r["concurrent"] for r in data["independent"]["rows"]],[False,True,True,False])
        self.assertEqual([r["seedAt"] for r in data["schedules"]["rows"]],[0,5,5,0])
        for r in data["schedules"]["rows"]:
            self.assertGreaterEqual(r["totalMs"],r["leadMs"])
            self.assertEqual(r["targetRuns"],1)
        self.assertTrue(campaign.safe_metrics(data))
        for raw in ("Current", "Shared answer", "suffix", "travel", "outside"):
            self.assertNotIn(raw,json.dumps(data))

    def test_seeded_mismatch_stops_campaign(self):
        gpu = SeedTarget()
        gpu.mismatch = True
        self.assertIsNone(diagnose.compare(gpu,None))

    def test_bad_seed_and_non_diagnostic(self):
        gpu = SeedTarget()
        window = parallel.Window(None,parallel.perf_counter())
        offer = parallel.Offer(window,True)
        offer.seed(5,b"\xff")
        self.assertIsNone(parallel._conditioned_read(gpu,None,MESSAGES,16,window,0,offer))
        self.assertEqual(gpu.limits,[])
        with ThreadPoolExecutor(1) as pool, self.assertRaises(ValueError):
            parallel.run(gpu,None,pool,MESSAGES,192,schedule="advance")

    def test_wrong_job_or_absent_overlap_suppresses_gain(self):
        rows = [dict(correct=True,concurrent=x,totalMs=50 if x else 100,overlapMs=40 if x else 0)
                for x in (False,True,True,False)]
        self.assertEqual(diagnose.throughput(rows)["speedup"],2)
        rows[1]["overlapMs"] = 0
        self.assertIsNone(diagnose.throughput(rows)["speedup"])
        rows[1].update(correct=False,overlapMs=40)
        report = diagnose.throughput(rows)
        self.assertIsNone(report["concurrentPairsPerSecond"])
        self.assertFalse(report["faster"])

    def test_untrusted_classification(self):
        gpu=SeedTarget()
        def invalid(messages,limit,add,**kwargs):
            add("2 plus private content")
            return dict(stopped=False,transport="sse",firstContentMs=1)
        gpu.stream=invalid
        prepared, intent, metrics, *_ = parallel.prepare_next(gpu,None,"Compare A and B")
        self.assertIsNone(prepared)
        self.assertIsNone(intent)
        self.assertFalse(metrics["valid"])
        self.assertNotIn("private",json.dumps(metrics))


if __name__ == "__main__":
    unittest.main()
