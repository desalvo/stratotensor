# SPDX-License-Identifier: EUPL-1.2
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc18_report as report
from test_fieldkit_rc16 import SeedTarget
import campaign
import diagnose


def row(kind,model=None,status="skipped",**metrics):
    return dict(kind=kind,model=model,status=status,metrics=metrics)


def fixture(*rows, diagnostic=False):
    doc=dict(schema="stratotensor.fieldkit.v1",commit=report.SOURCE,results=list(rows),
             diagnostic=diagnostic,acceleratorsOnly=diagnostic,selfTest=False)
    campaign.finish(doc, False)
    return doc


def read(doc):
    return report.summarize(json.dumps(doc).encode())


class Diagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measured=diagnose.compare(SeedTarget(),None)

    def setUp(self):
        self.rows=[dict(case=i//4,compact=i%4 in (1,2),state="correct",transport="sse",reused=True,
                        firstMs=10 if i%4 in (1,2) else 20,requestMs=40 if i%4 in (1,2) else 50)
                   for i in range(8)]
        self.extract=dict(rows=self.rows,correct=8,comparable=True,faster=True,
                          ratios=[dict(firstRatio=.5,totalRatio=.8) for _ in range(2)])
        self.doc=fixture(row("npu",status="inconclusive",extraction=self.extract,backend=dict(comparable=False)),
                         row("gpu-npu-draft",report.prior.MODELS[0],"inconclusive",**deepcopy(self.measured)),
                         diagnostic=True)

    def test_control_and_privacy(self):
        self.rows[0]["extra"]="private"
        out=read(self.doc)
        self.assertTrue(out["extraction"]["compactFaster"])
        self.assertEqual(out["models"][0]["cpuExact"],2)
        self.assertNotIn("private",json.dumps(out))

    def test_distinct_source(self):
        self.doc["commit"]=report.prior.SOURCE
        with self.assertRaises(ValueError):
            read(self.doc)

    def test_bad_extraction(self):
        for key,value in (("compact",1),("reused",False),("transport","json"),("state","wrong"),
                          ("case",True),("firstMs",float("inf")),("requestMs",3)):
            before=self.rows[0][key]
            self.rows[0][key]=value
            with self.assertRaises(ValueError):
                read(self.doc)
            self.rows[0][key]=before

    def test_service_is_separate_from_client(self):
        m=self.doc["results"][1]["metrics"]
        for window in m["controlWindows"]:
            window["serviceCpuUs"]=1
        for r in m["rows"]:
            r["deviceWindow"]["serviceCpuUs"]=8000
        m["activityEvidence"]["serviceCpuAboveControls"]=True
        data=read(self.doc)["models"][0]["service"]
        self.assertTrue(data["serviceCpuAboveControls"])
        self.assertFalse(data["clientActivityConfirmed"])
        m["controlWindows"][0]["serviceCpuUs"]=None
        with self.assertRaises(ValueError):
            read(self.doc)

    def test_partial(self):
        self.rows[0]=dict(case=0,compact=False,state="empty")
        self.extract.update(correct=7,comparable=False,faster=False)
        self.assertFalse(read(self.doc)["extraction"]["compactFaster"])

    def test_count_and_trial_order(self):
        self.doc["counts"]["ok"]=True
        with self.assertRaises(ValueError):
            read(self.doc)
        campaign.finish(self.doc,False)
        self.doc["results"].reverse()
        with self.assertRaises(ValueError):
            read(self.doc)


class Campaign(unittest.TestCase):
    def setUp(self):
        def sample(fast):
            return dict(minPaired=32*fast,minFused=32,idsSha256="a"*64,medianFirstSeconds=1,
                        medianDecodeTps=12 if fast else 10,medianWallSeconds=3 if fast else 4)
        self.arms=[dict(paired=b,placement=dict(gpu_cpu_matrices=0),samples=[sample(b),sample(b)])
                   for b in (False,True,False)]
        self.q=dict(jobsPerBatch=4,clientsConfirmed=True,overlap=True,outputParity=True,
                    recommended=True,medianSpeedup=1.5,samples=[
            dict(serial=dict(peakRequests=1,clientsConfirmed=True,wallMs=9,requestMs=dict(gpu=5,npu=4)),
                 scheduled=dict(peakRequests=2,clientsConfirmed=True,wallMs=6,requestMs=dict(gpu=5,npu=5)),
                 speedup=1.5,withoutGaps=1.5,gpuCost=1) for _ in range(3)])
        name=report.prior.MODELS[0]
        self.doc=fixture(row("cpu-kernel",status="ok"),row("gpu-kernel"),row("npu"),row("cpu",name),
                         row("gpu",name,"ok",samples=[sample(False),sample(False)],
                             pairedFFN=dict(arms=self.arms,verdict="observed-benefit")),
                         row("cpu-gpu",name),row("gpu-npu",name,"ok",queue=self.q),
                         row("cpu-gpu-npu",name),row("gpu-npu-draft",name))

    def test_rates(self):
        paired,queue=read(self.doc)["models"]
        self.assertEqual(paired["pairedFFN"]["minimumDecodeGainPct"],20)
        self.assertEqual(queue["queue"]["medianSpeedup"],1.5)
        self.assertTrue(queue["queue"]["recommended"])

    def test_no_client_or_overlap_claim(self):
        self.q["samples"][2]["scheduled"]["clientsConfirmed"]=False
        with self.assertRaises(ValueError):
            read(self.doc)
        self.q.update(clientsConfirmed=False,recommended=False)
        self.doc["results"][6]["status"]="inconclusive"
        campaign.finish(self.doc,False)
        self.assertFalse(read(self.doc)["models"][1]["queue"]["recommended"])
        self.q["samples"][2]["scheduled"]["peakRequests"]=1
        with self.assertRaises(ValueError):
            read(self.doc)

    def test_no_gain_from_gaps(self):
        self.q["samples"][1]["serial"]["requestMs"]["npu"]=1
        self.q["samples"][1]["withoutGaps"]=1
        with self.assertRaises(ValueError):
            read(self.doc)

    def test_output_mismatch(self):
        for key,value in (("idsSha256","b"*64),("minPaired",0),("medianFirstSeconds",2)):
            sample=self.arms[1]["samples"][1]
            before=sample[key]
            sample[key]=value
            with self.assertRaises(ValueError):
                read(self.doc)
            sample[key]=before

    def test_duplicates_and_truncation(self):
        with self.assertRaises(ValueError):
            report.summarize(b'{"commit":0,"commit":1}')
        self.doc["results"].pop()
        campaign.finish(self.doc,False)
        with self.assertRaises(ValueError):
            read(self.doc)


if __name__=="__main__":
    unittest.main()
