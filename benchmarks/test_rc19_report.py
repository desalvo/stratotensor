# SPDX-License-Identifier: EUPL-1.2
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc19_report as report
from test_rc18_report import fixture,row
import campaign


def read(doc):
    return report.summarize(json.dumps(doc).encode())


class Diagnostic(unittest.TestCase):
    def setUp(self):
        rows = [dict(case=i//4,compact=i%4 in (1,2),state="correct",transport="sse",reused=True,
                     firstMs=10 if i%4 in (1,2) else 20,requestMs=40 if i%4 in (1,2) else 50)
                for i in range(8)]
        extraction = dict(rows=rows,correct=8,comparable=True,faster=True,
                          ratios=[dict(firstRatio=.5,totalRatio=.8) for _ in range(2)])
        self.data = dict(deepcopy(extraction),candidate="two-digits",control="compact-json",
                         candidateCorrect=4,controlCorrect=4)
        self.doc = fixture(row("npu",status="inconclusive",backend=dict(comparable=False),
                               extraction=extraction,digitExtraction=self.data),
                           row("gpu-npu-draft",report.previous.prior.MODELS[0]),diagnostic=True)
        self.doc["commit"] = report.SOURCE

    def test_revision_and_output(self):
        self.data["rows"][0]["message"] = "private"
        result = read(self.doc)
        self.assertNotIn("private",json.dumps(result))
        self.assertTrue(result["digitExtraction"]["digitsFaster"])
        with self.assertRaises(ValueError):
            report.previous.summarize(json.dumps(self.doc).encode())
        self.doc["commit"] = report.previous.SOURCE
        with self.assertRaises(ValueError):
            read(self.doc)

    def test_partial_and_tampered_trials(self):
        self.data["rows"][1]["state"] = "format"
        self.data.update(correct=7,comparable=False,faster=False,candidateCorrect=3)
        self.assertFalse(read(self.doc)["digitExtraction"]["digitsFaster"])
        for k,v in (("candidateCorrect",4),("controlCorrect",True),("faster",True),("candidate","JSON")):
            with patch.dict(self.data,{k:v}),self.assertRaises(ValueError):
                read(self.doc)
        self.data["rows"][1]["state"] = "schema"
        with self.assertRaises(ValueError):
            read(self.doc)


class Campaign(unittest.TestCase):
    def setUp(self):
        def sample(paired,tile):
            return dict(minPaired=24*paired,minFused=24,minPrefillFused=8,minPairedPrefill=8*tile,
                        maxPairedPrefill=8*tile,idsSha256="a"*64,medianDecodeTps=10,
                        medianWallSeconds=3 if tile else 4,medianFirstSeconds=.9 if tile else 1)
        def arm(paired,tile):
            return dict(placement=dict(gpu_cpu_matrices=0),paired=paired,pairedPrefill=tile,
                        samples=[sample(paired,tile),sample(paired,tile)])
        self.arms = [arm(True,b) for b in (False,True,False)]
        name = report.previous.prior.MODELS[0]
        self.doc = fixture(row("cpu-kernel",status="ok"),row("gpu-kernel"),row("npu"),row("cpu",name),
                           row("gpu",name,"ok",samples=[sample(False,False),sample(False,False)],
                               pairedFFN=dict(arms=[arm(b,False) for b in (False,True,False)],verdict="keep-original"),
                               pairedPrefill=dict(arms=self.arms,verdict="observed-benefit")),
                           row("cpu-gpu",name),row("gpu-npu",name),row("cpu-gpu-npu",name),row("gpu-npu-draft",name))
        self.doc["commit"] = report.SOURCE

    def test_independent_verdicts(self):
        item, = read(self.doc)["models"]
        self.assertFalse(item["pairedFFN"]["observedBenefit"])
        self.assertEqual(item["pairedPrefill"]["minimumFirstTokenReductionPct"],10)
        self.doc["results"][4]["status"]="inconclusive"
        campaign.finish(self.doc,False)
        self.assertIsNone(read(self.doc)["models"][0]["pairedPrefill"]["observedBenefit"])

    def test_kernel_identity_and_times(self):
        for i,k,v in ((0,"maxPairedPrefill",1),(1,"minPairedPrefill",False),(1,"idsSha256","b"*64),
                      (1,"medianFirstSeconds",1),(1,"medianDecodeTps",8),(1,"medianWallSeconds",4),
                      (2,"medianFirstSeconds",1.3),(2,"minPaired",0)):
            with patch.dict(self.arms[i]["samples"][1],{k:v}),self.assertRaises(ValueError):
                read(self.doc)


if __name__=="__main__":
    unittest.main()
