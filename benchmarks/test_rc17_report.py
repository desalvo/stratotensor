# SPDX-License-Identifier: EUPL-1.2
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc17_report as report
from test_fieldkit_rc16 import SeedTarget
import campaign
import diagnose


class FieldReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measured = diagnose.compare(SeedTarget(), None)

    def setUp(self):
        self.data = deepcopy(self.measured)
        self.npu = dict(backend=dict(comparable=False, state="placement"))
        self.doc = dict(schema="stratotensor.fieldkit.v1", commit=report.SOURCE, diagnostic=True,
                        acceleratorsOnly=True, selfTest=False, results=[
                            dict(kind="npu", model=None, status="inconclusive", metrics=self.npu),
                            dict(kind="gpu-npu-draft", model=report.MODELS[0], status="inconclusive",
                                 metrics=self.data)])
        campaign.finish(self.doc, False)

    def summary(self):
        return report.summarize(json.dumps(self.doc).encode())

    def test_worker_trace(self):
        self.data["prompt"] = "never-copy-this"
        self.data["hybrid"].update(valid=True, speedup=50)
        summary = self.summary()
        self.assertNotIn("never-copy-this", json.dumps(summary))
        self.assertNotIn(self.data["outputSha256"], json.dumps(summary))
        m = summary["models"][0]
        self.assertFalse(m["drafts"]["batch"]["clientActivityConfirmed"])
        self.assertEqual(m["hybrid"]["correct"], 8)
        self.assertEqual(m["hybrid"]["corrections"], 2)
        self.assertIsNone(m["hybrid"]["pairSpeedup"])
        self.assertTrue(m["independent"]["valid"])

    def test_no_inherited_credit(self):
        self.data["controlMs"] = [100, 110]
        a, _, _, b = self.data["schedules"]["rows"]
        for row in (a, b):
            row.update(proposed=2, accepted=1, totalMs=97)
        def batch():
            return self.summary()["models"][0]["drafts"]["batch"]
        self.assertTrue(batch()["fasterWithAcceptance"])
        b["totalMs"] = 98
        self.assertFalse(batch()["fasterWithAcceptance"])
        b.update(totalMs=80, accepted=0)
        self.assertFalse(batch()["fasterWithAcceptance"])
        b["accepted"] = 3
        with self.assertRaises(ValueError):
            self.summary()

    def test_parity_and_revision(self):
        self.doc["commit"] = "0"*40
        with self.assertRaises(ValueError):
            self.summary()
        self.doc["commit"] = report.SOURCE
        self.data["rows"][2]["outputSha256"] = "1"*64
        with self.assertRaises(ValueError):
            self.summary()
        self.data = self.doc["results"][1]["metrics"] = deepcopy(self.measured)
        self.data["tokenParity"] = False
        with self.assertRaises(ValueError):
            self.summary()

    def test_unavailable_hardware(self):
        for row in self.doc["results"]:
            row.update(status="skipped", model=None, metrics={})
        campaign.finish(self.doc, False)
        result = self.summary()
        self.assertEqual(result["models"], [dict(model=None, status="skipped")])
        self.assertEqual(result["counts"]["skipped"], 2)
        self.assertFalse(result["backend"]["comparable"])

    def test_prefill_is_optional(self):
        self.npu["backend"] = dict(comparable=True, parity=True, state="complete", rows=[
            dict(route=name, totalMs=ms, prefillMs=pf, reused=index >= 2)
            for index, (name, ms, pf) in enumerate((
                ("proxy", 900, None), ("direct", 700, 500),
                ("direct", 800, 600), ("proxy", 1100, 800)))])
        b = self.summary()["backend"]
        self.assertEqual(b["direct"]["medianMs"], 750)
        self.assertEqual(b["direct"]["prefillMedianMs"], 550)
        self.assertIsNone(b["proxy"]["prefillMedianMs"])
        self.npu["backend"]["parity"] = False
        with self.assertRaises(ValueError):
            self.summary()

    def test_incomplete_or_invalid_pairs(self):
        rows = self.data["independent"]["rows"]
        for row in rows:
            row.update(overlapMs=0, totalMs=50 if row["concurrent"] else 100)
        self.assertIsNone(self.summary()["models"][0]["independent"]["pairSpeedup"])
        for row in rows:
            row["overlapMs"] = 1 if row["concurrent"] else 0
        self.assertEqual(self.summary()["models"][0]["independent"]["pairSpeedup"], 2)
        rows[0]["totalMs"] = float("nan")
        with self.assertRaises(ValueError):
            self.summary()

    def test_stream_and_nonfinite(self):
        self.npu["latency"] = dict(comparable=True, rows=[
            dict(state="complete", transport="sse", firstMs=value, limit=limit)
            for value, limit in zip((110, 30, 50, 90), (32, 16, 16, 32))])
        self.assertEqual(self.summary()["backend"]["sseFirstMs"], {"16":40,"32":100})
        self.npu["latency"]["rows"][2]["transport"] = "buffered"
        with self.assertRaises(ValueError):
            self.summary()
        self.npu["latency"] = dict(comparable=False, unknown=float("inf"))
        with self.assertRaises(ValueError):
            self.summary()

    def test_controlled_output(self):
        self.data["adaptive"]["rows"][0]["outputSha256"] = "0"*64
        with self.assertRaises(ValueError):
            self.summary()

    def test_bad_envelope(self):
        with self.assertRaises(ValueError):
            report.summarize(b'{"x":1,"x":2}')
        with self.assertRaises(ValueError):
            report.summarize(b" "*(report.MAX_BYTES+1))
        self.doc["results"].append(deepcopy(self.doc["results"][1]))
        campaign.finish(self.doc, False)
        with self.assertRaises(ValueError):
            self.summary()
        self.doc["results"][2].update(model=report.MODELS[1], status="failed")
        campaign.finish(self.doc, False)
        with self.assertRaises(ValueError):
            self.summary()


if __name__ == "__main__":
    unittest.main()
