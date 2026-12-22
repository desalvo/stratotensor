# SPDX-License-Identifier: EUPL-1.2
import contextlib
import io
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ggml_field as g
import hip_field as h


class Paired(unittest.TestCase):
    def setUp(self):
        ticks=itertools.count()
        self.enterContext(patch.object(g.time,"perf_counter",side_effect=lambda:next(ticks)))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root/"COMMIT").write_text("a"*40)
        plugins={("llamacpp","hip","gfx1151"):g.HIP_BINARY.parent,("ggml","hip","gfx1151"):self.root}
        self.enterContext(patch.object(g.gpu_plugins,"discover",return_value=plugins))
        self.enterContext(patch.object(g.gpu_plugins,"qwen4_capable",return_value=True))
        self.enterContext(patch.object(g,"installed_bytes",return_value=123))
        self.calls=[]
        self.enterContext(patch.object(g,"Direct",side_effect=self.worker))
        self.enterContext(patch.object(g,"Reference",side_effect=self.worker))

    @staticmethod
    def response(n,limit):
        return dict(tokens=[184793]*limit,tokens_evaluated=n,tokens_predicted=limit,
                    truncated=False,stop=True,stop_type="limit",content="private",
                    timings=dict(cache_n=0,prompt_n=n,predicted_n=limit,prompt_ms=100,predicted_ms=500))

    def worker(self,state,name,threads,**kwargs):
        self.assertTrue(all(c.close.call_count==1 for c in self.calls))
        w=Mock(name="worker",layers=41 if name==g.MOE else 37,buffer_mib=1234.5)
        self.calls.append(w)
        def request(path,body):
            self.assertEqual(path,"/completion")
            self.assertFalse(body["cache_prompt"])
            self.assertEqual(body["temperature"],0)
            self.assertTrue(body["return_tokens"])
            self.assertEqual(body["prompt"],[174793]*1016)
            return self.response(1016,body["n_predict"])
        def complete(model,device,messages,limit):
            tile,vector=kwargs["audit"]
            w.audit_ids=([174793]*1016,[184793]*limit)
            w.timings=dict(ggmlDecisions=limit,ggmlReset=False,ggmlVector=vector,
                           ggmlBlocks=1 if tile==1024 else 2,firstMs=100)
            return dict(reused_tokens=0,finish_reason="length",prompt_tokens=1016,seconds=.6)
        w.request.side_effect=request
        w.complete.side_effect=complete
        return w

    def trial(self,mode="ggml"):
        return h.run(mode,self.root,self.root,self.root)

    def test_orders_and_privacy(self):
        for mode,parts in (("ggml",1),("ggml-moe",3)):
            self.calls.clear()
            report=self.trial(mode)
            self.assertEqual(report["status"],"matched",report.get("stage"))
            self.assertEqual(len(report["rows"]),144)
            self.assertEqual(len(report["parts"]),parts)
            self.assertEqual(len(self.calls),13)
            self.assertEqual(report["observed"]["long"]["vector1024"]["samples"],6)
            self.assertEqual(report["fasterOnEveryTaskAndOrder"],[])
            self.assertEqual(self.calls[0].complete.call_count,3)
            self.assertTrue(all(c.close.call_count==1 for c in self.calls))
            self.assertNotRegex(json.dumps(report),"174793|184793|private|helpful assistant")

    def test_reject_drift(self):
        report=self.trial()
        rows=report["rows"]
        proof=report["proof"]
        self.assertEqual(g.summarize(rows[:-1],proof,37),("missing-samples",{}))
        for change in (dict(layers=36),dict(modelMiB=1240),dict(output="x"),dict(prompt="x"),
                       dict(stop="eos"),dict(tile=1024),dict(vectorDispatched=False),dict(prefillBlocks=1)):
            drift=[dict(r,**change) if i==24 else r for i,r in enumerate(rows)]
            status,obs=g.summarize(drift,proof,37)
            self.assertEqual(status,"partial")
            self.assertNotIn("rateRatio",obs["long"]["vector512"])

    def test_faster_stock_and_order_reversal(self):
        report=self.trial()
        for row in report["rows"]:
            if not row["trial"]:
                row["callMs"]=99999
            elif row["profile"]=="llama1024":
                row["callMs"]=800
            elif row["profile"]=="vector512":
                row["callMs"]=900 if row["round"] else 500
        status,obs=g.summarize(report["rows"],report["proof"],37)
        v=obs["long"]["vector512"]
        self.assertEqual(status,"matched")
        self.assertEqual(v["callMs"],700)
        self.assertEqual(v["vsSameTileScalar"],1000/700)
        self.assertEqual(obs["long"]["vector1024"]["vsSameKernel512"],.7)
        self.assertEqual(v["vsFastestStock"],800/700)
        self.assertTrue(v["winsBothOrders"])
        self.assertFalse(v["beatsBothReferences"])

    def test_cache_counts_and_eos(self):
        w=Mock()
        r=self.response(2,2)
        w.request.return_value=r
        r["stop_type"]="eos"
        self.assertEqual(g.reference(w,[0,1],3)["stop"],"eos")
        for change in (dict(tokens=[1,True]),dict(tokens=[1,-1]),dict(truncated=True),
                       dict(tokens_predicted=1),dict(stop_type="limit"),
                       dict(timings=dict(r["timings"],cache_n=1))):
            w.request.return_value=dict(r,**change)
            with self.assertRaises(ValueError):
                g.reference(w,[0,1],3)

    def test_failure_is_sanitized(self):
        g.installed_bytes.side_effect=FileNotFoundError("secret/path")
        report=self.trial()
        self.assertEqual((report["status"],report["stage"]),("incomplete","weights"))
        self.assertNotIn("secret",json.dumps(report))
        with patch.object(h,"options",side_effect=ValueError("private")):
            self.assertEqual(self.trial()["stage"],"memory-policy")


if __name__=="__main__":
    unittest.main()
