# SPDX-License-Identifier: EUPL-1.2
from contextlib import contextmanager, redirect_stderr
import io
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import xdna_pair as x


def records():
    def call(offset, length, kind):
        return dict(start=offset*10**6,end=(offset+length)*10**6,input=24,generated=32,
                    engineMs=10,digest=kind*20,stop="length")

    rows = []
    for i,mode in enumerate(x.ORDER):
        base = 1000*(i+1)
        gpu,npu = ((0,0) if mode=="parallel" else (50,0) if i%2 else (0,100))
        rows.append(dict(mode=mode,gpu=call(base+gpu,100,"a"),npu=call(base+npu,50,"b")))
    return rows


class XdnaPair(unittest.TestCase):
    def test_strict_placement(self):
        row = dict(id="fixture",downloaded=True,placement="lemonade:npu")
        info = dict(available=True,family="XDNA2",models=[row])
        self.assertEqual(x.select_model(info),"fixture")
        for placement in [None,"lemonade:cpu","lemonade:npu|gpu","lemonade:gpu"]:
            self.assertIsNone(x.select_model(dict(info,models=[dict(row,placement=placement)])))
        for override in [dict(available=False),dict(family="XDNA"),dict(models=[row,row]),
                         dict(models=[dict(row,downloaded=False)])]:
            self.assertIsNone(x.select_model(dict(info,**override)))

    def test_standalone(self):
        rows=[r["npu"] for r in records()[:3]]
        self.assertEqual(x.single_summary(rows),dict(status="observed",medianCallMs=50,
                                                    medianWallTokensPerSecond=640))
        for field,value,status in [("stop","eos","different-output"),("input",1,"different-output"),
                                  ("generated",1,"different-output"),("digest","other","different-output"),
                                  ("engineMs",None,"inconclusive"),("engineMs",float("inf"),"inconclusive"),
                                  ("engineMs",True,"inconclusive"),("start",1,"invalid-clock")]:
            result=x.single_summary([rows[0],dict(rows[1],**{field:value}),rows[2]])
            self.assertEqual(result["status"],status)
            self.assertNotIn("medianWallTokensPerSecond",result)
        self.assertEqual(x.single_summary(rows[:2]),dict(status="incomplete"))

    def test_readiness(self):
        info=dict(available=True,family="XDNA2",recipes=dict(flm=dict(backend="npu",state="installable")),models=[])
        self.assertEqual(x.readiness(info),"install-flm")
        self.assertEqual(x.readiness(dict(info,available=False)),"npu-unavailable")
        self.assertEqual(x.readiness(dict(info,family="XDNA")),"need-xdna2")
        info["recipes"]["flm"]["state"]="installed"
        self.assertEqual(x.readiness(info),"no-eligible-model")
        row=dict(id="demo",downloaded=False,placement=None)
        info["models"].append(row)
        self.assertEqual(x.readiness(info),"download-model")
        row["downloaded"]=True
        self.assertEqual(x.readiness(info),"load-model")
        row["placement"]="lemonade:gpu|npu"
        self.assertEqual(x.readiness(info),"need-one-local-xdna2-npu-model")

    def test_delta(self):
        self.assertEqual(x.delta({"a":100},{"a":1000100}),1.0)
        for before,after in [({},{}),({"a":5},{"a":2}),({"a":1},{"a":3,"b":1})]:
            self.assertIsNone(x.delta(before,after))

    def test_matched(self):
        r=x.summary(records())
        self.assertEqual(r["status"],"observed")
        self.assertEqual(r["pairThroughputRatio"],1.5)
        self.assertEqual(r["gpuCallRatio"],1)
        self.assertEqual(x.summary(records()[1:]),dict(status="incomplete"))

    def test_reject(self):
        for field,value,status in [("start",0,"invalid-clock"),("start",2100*10**6,"invalid-clock"),
                ("start",1899*10**6,"schedule-mismatch"),("digest","other","different-output"),
                ("stop","eos","different-output"),("input",1,"different-output"),
                ("engineMs",None,"inconclusive"),("engineMs",0,"inconclusive"),
                ("engineMs",float("nan"),"inconclusive")]:
            rows=records()
            rows[1]["npu"][field]=value
            if status=="schedule-mismatch":
                rows[1]["npu"]["end"]=1999*10**6
            result=x.summary(rows)
            self.assertEqual(result["status"],status)
            self.assertNotIn("pairThroughputRatio",result)

    @unittest.skipUnless(sys.platform=="linux","Linux users")
    def test_preflight_sends_no_requests(self):
        import pwd
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"ROOT",Path(tmp)), \
                patch.object(pwd,"getpwnam"), patch.object(x,"child") as child, \
                patch.object(x,"start") as start, patch.object(x,"receive") as read:
            (Path(tmp)/"COMMIT").write_text("a"*40)
            for ready in (True,False):
                read.return_value=dict(ready=ready,memlock=dict(low=True))
                r=x.trial(False,preflight=True)
                self.assertEqual(r["status"],"catalog-ready" if ready else "incomplete")
                self.assertTrue(r["npu"]["memlock"]["low"])
                self.assertEqual(r["rows"],[])
                start.assert_not_called()
                child.assert_called_with("npu",False)

    @unittest.skipUnless(sys.platform=="linux","Linux users")
    def test_coordinator(self):
        from unittest.mock import Mock
        import pwd
        events=[]
        @contextmanager
        def child(kind,moe):
            self.assertTrue(moe)
            yield kind
        data={kind:iter([dict(ready=True),{},*(r[kind] for r in records())]) for kind in x.USERS}
        def receive(kind):
            events.append("done-"+kind)
            return next(data[kind])
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"ROOT",Path(tmp)), \
                patch.object(pwd,"getpwnam",Mock()), patch.object(x,"child",child), \
                patch.object(x,"start",lambda k:events.append("go-"+k)), patch.object(x,"receive",receive), \
                redirect_stderr(io.StringIO()):
            (Path(tmp)/"COMMIT").write_text("a"*40)
            r=x.trial(True,True)
            self.assertEqual(r["status"],"observed")
            self.assertEqual(events[6:12],["go-gpu","done-gpu","go-npu","done-npu","go-npu","go-gpu"])
            self.assertEqual(len(events),38)
