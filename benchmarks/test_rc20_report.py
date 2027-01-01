# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc20_report as report
from test_rc18_report import fixture, row
import sustained as s


def read(d):
    return report.summarize(json.dumps(d).encode())


def report_for(*rows):
    data=fixture(*rows)
    data.update(sustained=True,acceleratorsOnly=True,commit=report.SOURCE,architecture="gfx1151",
                device=0,repeats=20)
    return data


class Reader(unittest.TestCase):
    def test_version_and_workload(self):
        doc=report_for(row("npu"),row("gpu-followup"),row("gpu-npu"))
        self.assertEqual(read(doc)["counts"]["skipped"],3)
        for field,value in (("commit",report.rc19_report.SOURCE),("diagnostic",True),
                            ("repeats",3),("status","ok"),("exitCode",0)):
            with patch.dict(doc,{field:value}), self.assertRaises(ValueError):
                read(doc)
        with self.assertRaises(ValueError):
            report.summarize(b'{"sustained":true,"sustained":false}')
        other=fixture(row("npu"),row("gpu-npu-draft"),diagnostic=True)
        other.update(sustained=False,repeats=3,commit=report.SOURCE)
        self.assertEqual(read(other)["commit"],report.SOURCE)
        with self.assertRaises(ValueError):
            report.rc19_report.summarize(json.dumps(other).encode())

    def test_queue_recomputed(self):
        def sample(engine,worker,mode,index,variant):
            return dict(device={},fallback=False,servedCorrect=True,mode=mode,chatMs=10,firstMs=2,batchMs=21 if mode=="serial" else 15,generated=192,
                        inputSha256="a"*64,outputSha256="b"*64,intentSha256="c"*64,
                        documentMs=8,submittedMs=3,overlapMs=0 if mode=="serial" else 7,
                        clients=dict(gpu="active",npu="active"),correct=True,formatValid=True)
        with patch.object(s,"scheduled",side_effect=sample), patch.object(s,"binding_matches",return_value=True):
            trial=s.schedules(None,None,dict(selected="split"))
        self.assertEqual(report.schedule(trial,True)["eligible"],["parallel","staggered"])
        for field,value in (("submittedMs",1),("correct",False),("clients",dict(gpu="active",npu="idle")),
                            ("outputSha256","d"*64),("overlapMs",0)):
            with patch.dict(trial["arms"]["staggered"]["rows"][0],{field:value}), self.assertRaises(ValueError):
                report.schedule(trial,True)
        with patch.dict(trial["arms"]["chat"]["chatMs"],p95=100), self.assertRaises(ValueError):
            report.schedule(trial,True)

    def test_no_invented_gain(self):
        data=dict(history=256,generated=192,hits=0,initialSha256="a"*64,inputSha256="b"*64,
                  outputSha256="c"*64,firstMs=s.distribution([2]*20),callMs=s.distribution([5]*20),
                  reused=s.distribution([0]*20))
        cases=[]
        for target in s.HISTORY:
            for edited in (False,True):
                a=dict(data,history=target)
                b=dict(a,hits=0 if edited else 20,reused=s.distribution([0 if edited else target]*20))
                cases.append(dict(target=target,edited=edited,full=a,scoped=b,eligible=False,parity=True))
        history=dict(cases=cases,parity=True,budget=192,measuredPerArm=20)
        name=report.MODELS[1]
        doc=report_for(row("npu"),row("gpu-followup",name,status="ok",**history),row("gpu-npu",name))
        self.assertEqual(len(read(doc)["models"][1]["summary"]),6)
        with patch.dict(cases[2],eligible=True), self.assertRaises(ValueError):
            read(doc)
        with patch.dict(cases[3]["scoped"],hits=1), self.assertRaises(ValueError):
            read(doc)

    def test_templates_redact_extra_data(self):
        def classify(provider,index,variant):
            return dict(state="sse",elapsedMs=3,firstEventMs=1,firstContentMs=1.5,requestMs=2,
                        stages=dict(reused=False),reasoningObserved=False,correct=bool(index%2),valid=True,
                        digit=1,category="invoice",cpuMs=1,cpuCorrect=True,message="not-for-export")
        with patch.object(s.flm_probe,"endpoint",return_value=(("helper","model"),{})), \
             patch.object(s,"classify",side_effect=classify):
            trial=s.templates(SimpleNamespace())
        data=dict(templates=trial,npuClient="missing")
        self.assertNotIn("not-for-export",json.dumps(report.templates(data,False)))
        with self.assertRaises(ValueError):
            report.templates(data,True)
        trial["arms"]["compact"]["correct"]=20
        with self.assertRaises(ValueError):
            report.templates(data,False)

    def test_native_recognizes_graph_fallback(self):
        arms=[]
        for graphs in (False,True):
            for width in ((2,4,8) if graphs else (0,2,4,8)):
                rows=[dict(idsSha256="a"*64,stable=True,confirmed=True,inputCount=n,graphFailures=0,
                           firstMs=s.distribution([1]*20),wallMs=s.distribution([9 if width else 10]*20),
                           graphRuns=int(graphs)*24) for n in (30,160)]
                arms.append(dict(samples=rows,placement={},graphs=graphs,width=width))
        trial=dict(arms=arms,measuredPerArm=20,generated=32,choices=report.select(arms))
        self.assertEqual(report.native(trial,True)["choices"][0]["width"],2)
        with patch.dict(arms[-1]["samples"][1],graphRuns=0),self.assertRaises(ValueError):
            report.native(trial,True)


if __name__=="__main__":
    unittest.main()
