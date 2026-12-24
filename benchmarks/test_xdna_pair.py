# SPDX-License-Identifier: EUPL-1.2
from contextlib import contextmanager, redirect_stderr
import io
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import xdna_pair as x


def records():
    def call(offset, length, kind):
        return dict(start=offset*10**6,end=(offset+length)*10**6,input=24,generated=32,
                    engineMs=10,digest=kind*64,stop="eos")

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
        for field,value,status in [("stop","length","different-output"),("input",1,"different-output"),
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
                ("stop","length","different-output"),("input",1,"different-output"),
                ("engineMs",None,"inconclusive"),("engineMs",0,"inconclusive"),
                ("engineMs",float("nan"),"inconclusive")]:
            rows=records()
            rows[1]["npu"][field]=value
            if status=="schedule-mismatch":
                rows[1]["npu"]["end"]=1999*10**6
            result=x.summary(rows)
            self.assertEqual(result["status"],status)
            self.assertNotIn("pairThroughputRatio",result)

    def test_device_counts_do_not_substitute_for_engine_time(self):
        rows=records()
        for row in rows:
            row["npu"].update(engineMs=None,deviceCommands=dict(scope="accel0",submitted=599,completed=599))
        result=x.summary(rows)
        self.assertEqual(result["status"],"inconclusive")
        self.assertEqual(result["engineSamples"],dict(gpu=8,npu=0))
        self.assertNotIn("pairThroughputRatio",result)
        self.assertEqual(result["deviceActivity"],dict(scope="accel0",calls=8,submitted=4792,completed=4792))
        t=result["requestTiming"]
        self.assertEqual((t["serialOverParallel"],t["blockRatios"],t["parallelOverlapMs"]),(1.5,[1.5,1.5],50))
        self.assertEqual(t["npuCallRatio"],1)
        self.assertEqual(t["excludingSerialGaps"],1.5)
        solo=x.single_summary([row["npu"] for row in rows[:3]])
        self.assertEqual(solo["deviceActivity"]["completed"],1797)
        self.assertEqual(solo["requestTiming"]["medianWallTokensPerSecond"],640)
        self.assertEqual(solo["status"],"inconclusive")
        for key,bad in [("scope","service"),("submitted",0),("completed",-1),("submitted",True)]:
            probe=records()
            for row in probe:
                row["npu"]["deviceCommands"]=dict(scope="accel0",submitted=599,completed=599)
            probe[-1]["npu"]["deviceCommands"][key]=bad
            self.assertIsNone(x.summary(probe)["deviceActivity"])

    def test_gap_and_both_order_blocks(self):
        rows=records()
        for i,row in enumerate(rows):
            if row["mode"]=="serial":
                second=row["gpu" if i%2 else "npu"]
                second["start"]+=10**7
                second["end"]+=10**7
            elif i>=4:
                row["gpu"]["end"]+=100*10**6
        timing=x.summary(rows)["requestTiming"]
        self.assertEqual(timing["serialGapMs"],10)
        self.assertEqual(timing["blockRatios"],[1.6,.8])
        self.assertEqual(timing["excludingSerialGaps"],1)
        self.assertAlmostEqual(timing["serialOverParallel"],160/150)

    def test_windows_require_both_devices_inside_intersection(self):
        rows=records()
        for row in rows:
            a=row["gpu"]
            b=row["npu"]
            a["window"]=dict(begin=a["start"]+1,finish=a["start"]+20000000,engineMs=5)
            b["window"]=dict(begin=b["start"]+1,finish=b["start"]+20000000,
                             deviceCommands=dict(scope="accel0",submitted=13,completed=13))
            b["engineMs"]=None
        result=x.summary(rows)
        self.assertEqual(result["status"],"inconclusive")
        self.assertEqual(result["parallelWindowsWithActivity"],4)
        self.assertNotIn("pairThroughputRatio",result)
        rows[1]["gpu"]["window"]["finish"]=rows[1]["npu"]["end"]+1
        rows[2]["npu"]["window"]["deviceCommands"]["completed"]=0
        rows[4]["gpu"]["window"]["engineMs"]=None
        rows[7]["npu"]["window"]["begin"]=rows[7]["npu"]["start"]-1
        self.assertEqual(x.summary(rows)["parallelWindowsWithActivity"],0)

    def test_two_samples_no_identifiers(self):
        from unittest.mock import Mock
        import threading
        first={("private",7):100}
        last={("private",7):1000100}
        done=threading.Event()
        def delta(a,b):
            done.set()
            return x.delta(a,b)
        with x._sample_window("gpu",Mock(side_effect=[first,last]),delta,(0,0)) as detail:
            self.assertTrue(done.wait(2))
        self.assertNotIn("private",str(detail))
        self.assertEqual(detail["engineMs"],1)
        with x._sample_window("gpu",Mock(),delta,(10,10)) as cancelled:
            pass
        self.assertEqual(cancelled,{})

    def test_unique_card_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertIsNone(x._busy(root))
            node=root/"renderD128/device"
            node.mkdir(parents=True)
            (root/"amdgpu").mkdir()
            (node/"driver").symlink_to(root/"amdgpu")
            for bad in ("-1","101","","NaN"):
                (node/"gpu_busy_percent").write_text(bad)
                self.assertIsNone(x._busy(root))
            for pct in (0,53,100):
                (node/"gpu_busy_percent").write_text(str(pct)+"\n")
                self.assertEqual(x._busy(root),dict(scope="renderD128",percent=pct))
            (root/"renderD129").symlink_to(node.parent)
            self.assertIsNone(x._busy(root))

    def test_card_busy_stays_separate(self):
        rows=records()
        for row in rows:
            a,b=row["gpu"],row["npu"]
            a["engineMs"]=b["engineMs"]=None
            a["window"]=dict(begin=a["start"]+1,finish=a["start"]+20000000,engineMs=None,
                             gpuBusy=[dict(scope="renderD128",percent=n) for n in (33,51)])
            b["window"]=dict(begin=b["start"]+1,finish=b["start"]+20000000,
                             deviceCommands=dict(scope="accel0",submitted=13,completed=13))
        result=x.summary(rows)
        self.assertEqual(result["status"],"inconclusive")
        self.assertEqual(result["parallelWindowsWithDeviceActivity"],4)
        self.assertEqual(result["parallelWindowsWithActivity"],0)
        self.assertNotIn("pairThroughputRatio",result)
        for i,bad in zip((1,2,4,7),[dict(scope="renderD129"),dict(percent=0),dict(percent=True),dict(percent=101)]):
            rows[i]["gpu"]["window"]["gpuBusy"][0].update(bad)
        self.assertEqual(x.summary(rows)["parallelWindowsWithDeviceActivity"],0)

    def test_strix_halo_field(self):
        path=Path(__file__).parent/"field"/"strix-halo-xdna-20261223.json"
        with path.open("rb") as stream:
            result=x.analyze(stream)
        self.assertEqual(result["status"],"inconclusive")
        self.assertNotIn("pairThroughputRatio",result)
        self.assertEqual(result["engineSamples"],dict(gpu=0,npu=0))
        self.assertEqual(result["deviceActivity"]["completed"],5560)
        timing=result["requestTiming"]
        self.assertAlmostEqual(timing["serial"]["pairMs"],4511.332602)
        self.assertAlmostEqual(timing["parallel"]["pairMs"],2853.746114)
        self.assertAlmostEqual(timing["serialOverParallel"],1.580846,places=6)
        self.assertAlmostEqual(timing["excludingSerialGaps"],1.580425,places=6)
        self.assertTrue(all(v>1.58 for v in timing["blockRatios"]))
        self.assertNotIn("parallelWindowsWithDeviceActivity",result)

    def test_validate_entire_schedule_before_publishing_times(self):
        rows=records()
        rows[0]["npu"]["engineMs"]=None
        rows[-1]["npu"]["end"]=rows[-1]["npu"]["start"]
        self.assertEqual(x.summary(rows)["status"],"invalid-clock")
        rows=records()
        rows[2]=rows[1].copy()
        self.assertEqual(x.summary(rows)["status"],"invalid-clock")
        for field,bad in (("input",False),("generated",0),("generated",65),("digest","x"*64),("stop","unknown"),("stop","length")):
            rows=records()
            for row in rows:
                row["npu"][field]=bad
            self.assertEqual(x.summary(rows),dict(status="invalid-sample",engine="npu"))

    def test_replay_distrusts_reported_aggregates(self):
        import json
        report=dict(schema="studio-xdna-pair-1",source="c"*40,
                    npu=dict(ready=True,workload="italian",available=True,family="XDNA2",model="test",
                             loaded=[dict(id="test",downloaded=True,placement="lemonade:npu")]),
                    gpu=dict(ready=True,workload="analysis",model="Qwen3-4B-Q4_K_M",layers=37),
                    rows=records(),status="observed",pairThroughputRatio=999)
        def replay(data):
            return x.analyze(io.BytesIO(json.dumps(data).encode()))
        report["rows"][0]["pairMs"]=1
        self.assertEqual(replay(report)["pairThroughputRatio"],1.5)
        for row in report["rows"]:
            row["npu"]["engineMs"]=None
        report["status"]="inconclusive"
        result=replay(report)
        self.assertNotIn("pairThroughputRatio",result)
        self.assertEqual(result["requestTiming"]["serialOverParallel"],1.5)
        self.assertNotIn("digest",json.dumps(result))
        for bad in (dict(stage="incomplete"),dict(schema="unknown"),dict(gpu=dict(report["gpu"],layers=36)),
                    dict(npu=dict(report["npu"],loaded=[])),dict(rows=None),dict(rows=[{}])):
            self.assertEqual(replay(dict(report,**bad))["status"],"invalid-report")
        for raw in (b'{"rows":[],"rows":[]}',b'['*2000,b' '*262145,b'\xff'):
            self.assertEqual(x.analyze(io.BytesIO(raw))["status"],"invalid-report")
        del report["gpu"]
        report["rows"]=[r["npu"] for r in report["rows"][:3]]
        self.assertEqual(replay(report)["requestTiming"]["medianCallMs"],50)

    @unittest.skipUnless(sys.platform=="linux","Linux users")
    def test_root_service_accounts_never_start_workers(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"ROOT",Path(tmp)), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=0)) as lookup, \
                patch.object(x,"child") as child:
            (Path(tmp)/"COMMIT").write_text("a"*40)
            for device in ("npu", "gpu"):
                with self.subTest(device=device):
                    result=x.trial(False, preflight=device=="npu", check_gpu=device=="gpu")
                    lookup.assert_called_with(x.USERS[device])
                    self.assertEqual(result["status"], "incomplete")
                    self.assertEqual(result["stage"], device+"-account")
                    child.assert_not_called()

    @unittest.skipUnless(sys.platform=="linux","Linux users")
    def test_preflight_sends_no_requests(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"ROOT",Path(tmp)), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=1000)), patch.object(x,"child") as child, \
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
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=1000)), patch.object(x,"child",child), \
                patch.object(x,"start",lambda k,sampled=False:events.append("go-"+k)), patch.object(x,"receive",receive), \
                redirect_stderr(io.StringIO()):
            (Path(tmp)/"COMMIT").write_text("a"*40)
            r=x.trial(True,True)
            self.assertEqual(r["status"],"observed")
            self.assertEqual(events[6:12],["go-gpu","done-gpu","go-npu","done-npu","go-npu","go-gpu"])
            self.assertEqual(len(events),38)

    def test_budget_probe_and_real_load_share_ct_admission(self):
        import subprocess
        from contextlib import ExitStack
        with patch.object(sys,"path",[str(Path(__file__).resolve().parents[1]/"tools"),*sys.path]):
            import ggml_field as g
            import hip_field
            real=hip_field.options
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"STATE",Path(tmp)), \
                patch.object(g.gpu_plugins,"discover",return_value={("ggml","hip","gfx1151"):Path(tmp)}), \
                patch.object(g.gpu_plugins,"qwen4_capable",return_value=True), \
                patch.object(g,"installed_bytes",return_value=32897838496), \
                patch.object(hip_field,"options",side_effect=lambda *a,**kw:real(False,8,Path(tmp)/"absent",ceiling=kw["ceiling"])), \
                patch.dict(x.os.environ,{},clear=True),patch("studio_bundled.subprocess.run") as run, \
                patch("device_memory.available") as room,patch("studio_ggml.verified_path") as verify:
            run.return_value=subprocess.CompletedProcess([],0,b"ROCm0: ggml (114688 MiB, 114679 MiB free)")
            for check,host,cap,budget in [(False,30366,0,26014),(True,30366,0,26014),
                                          (True,4352,0,0),(True,35726,0,31374),(True,50000,9000,9000)]:
                room.return_value=host*1048576
                (Path(tmp)/"gpu-limit-mib").write_text(str(cap))
                with ExitStack() as stack:
                    gpu,r=x.open_gpu(stack,True,check)
                self.assertIsNone(gpu)
                self.assertFalse(r["ready"])
                self.assertEqual(r["admission"],dict(weightsMiB=31374,budgetMiB=budget,capMiB=cap or 40960,
                    reserveMiB=4352,gpuFreeMiB=114679,hostAvailableMiB=host,shortfallMiB=31374-budget))
                if budget<31374:
                    self.assertEqual(r["reason"],"budget")
                else:
                    self.assertTrue(r["budgetOK"])
                verify.assert_not_called()
            self.assertEqual(run.call_count,5)

    def test_gpu_refusals_do_not_forward_worker_messages(self):
        from contextlib import ExitStack
        with patch.object(sys,"path",[str(Path(__file__).resolve().parents[1]/"tools"),*sys.path]):
            import ggml_field as g
        with ExitStack() as stack, patch.object(g.gpu_plugins,"discover") as find, \
                patch.object(g.gpu_plugins,"qwen4_capable") as capable, \
                patch.object(g,"installed_bytes",side_effect=FileNotFoundError("/private/weights")), \
                patch.object(g,"Direct") as load:
            find.return_value={}
            self.assertEqual(x.open_gpu(stack,True)[1]["reason"],"binary")
            find.return_value={("ggml","hip","gfx1151"):Path("/private")}
            capable.return_value=False
            self.assertEqual(x.open_gpu(stack,True)[1]["reason"],"moeplugin")
            capable.return_value=True
            r=x.open_gpu(stack,True)[1]
            self.assertEqual(r["reason"],"missing-weights")
            self.assertNotIn("private",str(r))
            load.assert_not_called()

    @unittest.skipUnless(sys.platform=="linux","Linux users")
    def test_check_moe_never_starts_npu_or_generation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(x,"ROOT",Path(tmp)), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=1000)), patch.object(x,"child") as child, \
                patch.object(x,"start") as start, patch.object(x,"receive") as read:
            (Path(tmp)/"COMMIT").write_text("a"*40)
            for ok in (True,False):
                read.return_value=dict(ready=False,budgetOK=ok)
                r=x.trial(False,True,check_gpu=True)
                self.assertEqual(r["status"],"budget-ok" if ok else "incomplete")
                self.assertNotIn("npu",r)
                self.assertEqual(r["rows"],[])
                start.assert_not_called()
                child.assert_called_once_with("gpu",True,check=True)
                child.reset_mock()

    def test_strix_halo_sampled_field(self):
        path=Path(__file__).parent/"field"/"strix-halo-xdna-sampled-20261223.json"
        with path.open("rb") as stream:
            result=x.analyze(stream)
        self.assertEqual(result["status"],"inconclusive")
        self.assertNotIn("pairThroughputRatio",result)
        self.assertEqual(result["engineSamples"],dict(gpu=0,npu=0))
        self.assertEqual(result["deviceActivity"]["completed"],5560)
        self.assertEqual(result["parallelWindowsWithDeviceActivity"],4)
        self.assertEqual(result["parallelWindowsWithActivity"],0)
        timing=result["requestTiming"]
        self.assertAlmostEqual(timing["serial"]["pairMs"],4508.792821)
        self.assertAlmostEqual(timing["parallel"]["pairMs"],2849.0229685)
        self.assertAlmostEqual(timing["serialOverParallel"],1.582575,places=6)
        self.assertTrue(all(v>1.58 for v in timing["blockRatios"]))

    def test_interrupted_replay_preserves_only_public_diagnostics(self):
        import json
        report=dict(schema="studio-xdna-pair-1",source="c"*40,rows=[],status="incomplete",
                    stage="npu-ready",npu=dict(ready=False,reason="load-model",downloaded=["private"]),
                    requestTiming={"serialOverParallel":123})
        def replay(**changes):
            return x.analyze(io.BytesIO(json.dumps(dict(report,**changes)).encode()))
        self.assertEqual(replay(),dict(status="incomplete",stage="npu-ready",reason="load-model",rowsRecorded=0))
        self.assertEqual(replay(stage="gpu-ready",error="ValueError",npu={"ready":True}),
                         dict(status="incomplete",stage="gpu-ready",error="ValueError",rowsRecorded=0))
        self.assertEqual(replay(stage="gpu-ready",gpu=dict(ready=False,reason="budget"))["reason"],"budget")
        self.assertEqual(replay(stage="paired",rows=records()[:3],error="TimeoutError"),
                         dict(status="incomplete",stage="paired",rowsRecorded=3,error="TimeoutError"))
        for changes in (dict(stage="private"),dict(error="private"),dict(rows=records()),dict(status="observed"),
                        dict(npu=dict(ready=False,reason="private")),dict(npu=dict(ready=True,reason="load-model")),
                        dict(stage="paired",rows=records()[1:3],error="TimeoutError")):
            self.assertEqual(replay(**changes),dict(status="invalid-report"))

    def test_strix_halo_moe_wall_rates_and_engine_coverage(self):
        import json
        import subprocess
        path=Path(__file__).parent/"field"/"strix-halo-xdna-moe-20261223.json"
        report=json.loads(path.read_bytes())
        report.update(requestTiming={"serialOverParallel":999},parallelWindowsWithDeviceActivity=0)
        for row in report["rows"]:
            row["npu"]["decodeTps"]=999
        proc=subprocess.run([sys.executable,"-IB",x.__file__,"--analyze"],
                            input=json.dumps(report).encode(),capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,2)
        r=json.loads(proc.stdout)
        self.assertEqual(r["status"],"inconclusive")
        self.assertNotIn("pairThroughputRatio",r)
        self.assertEqual(r["parallelWindowsWithDeviceActivity"],4)
        self.assertEqual(r["engineSamples"],dict(gpu=0,npu=0))
        self.assertEqual(r["deviceActivity"]["completed"],5560)
        t=r["requestTiming"]
        self.assertAlmostEqual(t["serial"]["pairMs"],6569.614077)
        self.assertAlmostEqual(t["parallel"]["pairMs"],4788.5386085)
        self.assertAlmostEqual(t["excludingSerialGaps"],1.3579933)
        self.assertAlmostEqual(t["serial"]["gpuWallDecisionsPerSecond"],40.75189375)
        self.assertAlmostEqual(t["parallel"]["gpuWallDecisionsPerSecond"],40.09591274)
        self.assertAlmostEqual(t["serial"]["npuWallTokensPerSecond"],35.73014033)
        self.assertAlmostEqual(t["parallel"]["npuWallTokensPerSecond"],28.81762095)
        self.assertIn(b"8 pairs complete",proc.stderr)
        self.assertIn(b"4/4 parallel windows",proc.stderr)
        self.assertIn(b"GPU 0/8, NPU 0/8",proc.stderr)
        self.assertNotIn(b"999",proc.stderr)

    def test_pair_notice_omits_interrupted_and_single_calls(self):
        output=io.StringIO()
        with redirect_stderr(output):
            x.pair_notice(dict(status="incomplete"))
            x.pair_notice(dict(status="different-output"))
            x.pair_notice(dict(status="inconclusive",requestTiming={"medianCallMs":12}))
        self.assertEqual(output.getvalue(),"")
        with redirect_stderr(output):
            x.pair_notice(x.summary(records()))
        self.assertIn("8 pairs complete",output.getvalue())
        self.assertNotIn("Exit 2",output.getvalue())
