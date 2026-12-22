# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ggml_followup as follow


class Synthetic:
    backend = "fixture"
    timings = {"firstMs":0.001}
    last = ""

    def complete(self,name,device,messages,budget,scope):
        previous,self.last=self.last,scope
        if len(messages)==2:
            return dict(text="public input reply",prompt_tokens=1046,native_generated_tokens=64,
                        finish_reason="length",reused_tokens=0)
        assert messages[2]["content"]=="public input reply" and len(messages)==4
        return dict(text="public second reply",prompt_tokens=1150,native_generated_tokens=3,
                    finish_reason="eos",reused_tokens=1109 if previous==scope else 0)


class Followup(unittest.TestCase):
    def setUp(self):
        self.rows=[]
        follow.measure(Synthetic(),self.rows)
        for row in self.rows:
            row["initial"].update(firstMs=20,callMs=100)
            row["reply"].update(firstMs=5 if row["mode"]=="append" else 20,
                                callMs=35 if row["mode"]=="append" else 50)

    def test_schedule(self):
        result=follow.summarize(self.rows)
        self.assertEqual(result["status"],"matched")
        self.assertEqual(result["firstRatio"],4)
        self.assertAlmostEqual(result["callRatio"],50/35)
        self.assertNotIn("public",json.dumps(self.rows))
        self.assertEqual(follow.summarize(self.rows[:-1])["status"],"incomplete")

    def test_mismatch(self):
        for step in ("initial","reply"):
            for key,val,status in [("textSHA256","x","different-output"),("finish","early","different-output"),
                                  ("generated",9,"different-output"),("firstMs",float("nan"),"invalid-clock")]:
                sample=self.rows[1][step]
                original=sample[key]
                sample[key]=val
                self.assertEqual(follow.summarize(self.rows),dict(status=status,**({"step":step} if key!="firstMs" else {})))
                sample[key]=original

    def test_exact(self):
        for r in self.rows:
            r["initial"]["finish"]="eos"
        self.assertEqual(follow.summarize(self.rows),dict(status="prefix-miss"))
        for r in self.rows:
            if r["mode"]=="append":
                r["reply"]["reused"]=1110
        self.assertEqual(follow.summarize(self.rows)["status"],"matched")
        self.rows[0]["reply"]["reused"]=1
        self.assertEqual(follow.summarize(self.rows),dict(status="unexpected-reuse"))
