# SPDX-License-Identifier: EUPL-1.2
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import hip_field as h


class Field(unittest.TestCase):
    def setUp(self):
        self.base=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config=self.base/"studio.conf"
        self.config.write_text("STRATO_GPU_RESERVE_MIB=780\nSTRATO_GPU_MAX_MIB=3500\n")
        self.enterContext(patch.dict(os.environ,{},clear=True))
        self.output=Mock(stdout=json.dumps(dict(device=0,architecture="gfx1151",
            mapped_input=1,mapped_output=1,private="redacted")),
            stderr='{"prefill_tests":10,"prefill_fused":10,"prefill_positions":86}\n'
                   '{"ffn_tests":5,"fused":5,"graphs":5,"equal_within_tolerance":true}\n')
        self.enterContext(patch.object(h.device_memory,"probe",return_value={"budgetMiB":1024}))
        self.enterContext(patch.object(h.subprocess,"run",return_value=self.output))

    def test_quick(self):
        self.assertEqual(h.run("quick",self.base,self.base,self.base)["stage"],"plugin")
        (self.base/"COMMIT").write_text("1"*40)
        with patch.object(h.gpu_plugins,"discover",return_value={("native","hip","gfx1151"):self.base}):
            report=h.run("quick",self.base,self.base,self.base)
            self.assertEqual(report["status"],"kernels-checked")
            self.assertNotIn("redacted",str(report))
            self.output.stderr=self.output.stderr.replace('"graphs":5','"graphs":0')
            report=h.run("quick",self.base,self.base,self.base)
            self.assertEqual(report["stage"],"kernel-check")
            self.assertEqual(report["status"],"incomplete")

    def test_limits_and_scope(self):
        os.environ["STRATO_GPU_MAX_MIB"]="3100"
        with self.assertRaises(RuntimeError),h.options(True,4,self.config):
            self.assertEqual(os.environ["STRATO_GPU_MAX_MIB"],"3100")
            self.assertEqual(os.environ["STRATO_GPU_RESERVE_MIB"],"780")
            self.assertEqual(os.environ["STRATO_HIP_PREFILL_FFN"],"1")
            raise RuntimeError()
        self.assertEqual(dict(os.environ),{"STRATO_GPU_MAX_MIB":"3100"})
        self.config.write_text("STRATO_GPU_MAX_MIB=$(fail)\n")
        with self.assertRaises(ValueError),h.options(False,1,self.config):
            self.fail()

    def test_control_arms_execute_the_same_last_layer(self):
        for initial in (None, "0", "1"):
            if initial is not None:
                os.environ["STRATO_GPU_PRUNE_PREFILL"]=initial
            for tiled,precision in ((False,"accurate"), (True,"accurate"), (False,"prefill")):
                with self.assertRaises(RuntimeError), h.options(tiled,4,self.config,precision):
                    self.assertEqual(os.environ["STRATO_GPU_PRUNE_PREFILL"],"0")
                    raise RuntimeError("interrupt benchmark")
                self.assertEqual(os.getenv("STRATO_GPU_PRUNE_PREFILL"),initial)

    def test_phases(self):
        rows=h.phases([(i,0,"gpu_busy_percent",10*i) for i in range(6)],1,2,4)
        self.assertEqual([x["mean"] for x in rows],[15,35])
        self.assertEqual(h.phases([],1,2,4),[])

    def test_compare(self):
        base=dict(sequence="a"*64,outputDigest="b"*64,tokens=192,finishReason="length",
                  gpuBytes=50,gpuWorkspace=2,runtime=3,driver=4,gpuProjections=304356,
                  gpuLaunches=36912,gpuGraphFailures=0,gpuEventMs=34)
        def row(name):
            tiled=name=="tiled"
            n=2304 if tiled else 0
            return dict(base,profile=name,gpuAttentionThreads=0 if name=="serial" else 8,
                        gpuAttentionTiled=name!="serial",gpuPrefillFused=n,gpuPrefillPositions=36576 if tiled else 0,
                        gpuFused=6876+n,gpuSyncs=30036-n,gpuGraphRuns=6876+n,gpuIntervals=30036-n,
                        callSeconds=3 if tiled else 4,firstMs=50 if tiled else 80)
        for order in h.ORDER.values():
            rows=list(map(row,order))
            self.assertEqual(h.compare(rows,order),"matched")
            self.assertEqual(h.summary(rows)["waitsSaved"],2304)
            self.assertEqual(h.summary(rows)["firstTokenMsSaved"],30)
            self.assertEqual(h.compare(rows[1:],order),"missing-profile")
            for key,bad in (("sequence","c"*64),("gpuGraphFailures",1),("gpuPrefillFused",1),
                            ("gpuWorkspace",1),("tokens",90),("gpuSyncs",10),("gpuAttentionTiled",False)):
                changed=[*rows[:-1],{**rows[-1],key:bad}]
                self.assertNotEqual(h.compare(changed,order),"matched")

    def test_profile_order(self):
        (self.base/"COMMIT").write_text("a"*40)
        model=h.location(self.base,h.NATIVE_QWEN)
        model.mkdir()
        (model/h.LARGE[h.NATIVE_QWEN][1][0][0]).touch()
        seen=[]
        def record(engine,name,frame,devices,reference=None,workload="long"):
            if reference is not None:
                self.assertEqual(os.environ["STRATO_HIP_PRECISION"],name if name in (*h.PRECISION_TRIALS,*h.INPUT_TRIALS,*h.HYBRID_TRIALS,"shared","wide") else "accurate")
            self.assertTrue(frame.startswith(b"STRCHAT1"))
            seen.append((name,os.getenv("STRATO_HIP_ATTENTION_THREADS"),os.getenv("STRATO_HIP_PREFILL_FFN")))
            return dict(profile=name,sequence=name,outputDigest="digest",finishReason="length")
        binary=self.base/"plugins/native-hip/gfx1151"
        binary.mkdir(parents=True)
        (binary.parent/"plugin.json").write_text(json.dumps(dict(id="native-hip",protocol=1,architectures=["gfx1151"])))
        for file in ("decoder","bench"):
            (binary/file).touch(mode=0o755)
        with (patch.object(h,"ResidentModel") as factory,patch.object(h,"cpu_limit",return_value=9),
              patch.object(h,"capture",side_effect=record),patch.object(h,"check_panel_memory"),
              patch.object(h.shutil,"disk_usage",return_value=Mock(free=8*1024**3))):
            report=h.run("long",self.base,self.base,self.base)
            self.assertEqual(report["status"],"different-output")
            self.assertNotIn("observed",report)
            self.assertEqual(factory.call_args_list[0].kwargs["plan"],"qwen16")
            self.assertEqual(factory.call_args.kwargs["gpu_target"],h.TARGET)
            self.assertEqual(seen,[("cpu","8","0"),("serial","0","0"),("control","8","0"),("tiled","8","1")])

            seen.clear()
            with patch.object(h,"precision_comparison",return_value=("partial",{})):
                report=h.run("precision",self.base,self.base,self.base)
            self.assertEqual(report["status"],"partial")
            self.assertEqual(seen,[(name,"8","0") for name in h.PRECISION_ORDER])

            seen.clear()
            with patch.object(h,"check_tiles",return_value={}),patch.object(h,"tile_comparison",return_value=("matched",{})):
                report=h.run("tiles",self.base,self.base,self.base)
            self.assertEqual(report["status"],"matched")
            self.assertEqual([(r["profile"],r["workload"]) for r in report["rows"]],
                             [(name,w) for name in h.TILE_ORDER for w in h.TILE_CASES])

            seen.clear()
            with patch.object(h,"check_tiles",return_value={}) as kernel,patch.object(h,"tile_comparison",return_value=("matched",{})):
                report=h.run("inputs",self.base,self.base,self.base)
            self.assertEqual([x.args[1] for x in kernel.call_args_list],list(h.INPUT_TRIALS))
            self.assertEqual([(r["profile"],r["workload"]) for r in report["rows"]],
                             [(name,w) for name in h.INPUT_ORDER for w in h.TILE_CASES])

            seen.clear()
            with patch.object(h,"check_tiles",return_value={}) as kernel,patch.object(h,"tile_comparison",return_value=("matched",{})):
                report=h.run("hybrid",self.base,self.base,self.base)
            self.assertEqual([x.args[1] for x in kernel.call_args_list],list(h.HYBRID_TRIALS))
            self.assertEqual([(r["profile"],r["workload"]) for r in report["rows"]],
                             [(name,w) for name in h.HYBRID_ORDER for w in h.TILE_CASES])

    def test_input_gate(self):
        for name in (*h.INPUT_TRIALS,*h.HYBRID_TRIALS):
            checks=32 if name in ("stage",*h.HYBRID_TRIALS) else 29
            self.output.stdout=json.dumps(dict(tile_mode=name,cases=16,checks=checks,retained=16))
            self.assertEqual(h.check_tiles("bench",name)["retained"],16)
            self.output.stdout=self.output.stdout.replace("16","15")
            with self.assertRaises(ValueError):
                h.check_tiles("bench",name)

    def test_tile_gate(self):
        for mode in ("wide","shared"):
            self.output.stdout=json.dumps(dict(tile_mode=mode,cases=12,checks=24,retained=12))
            self.assertEqual(h.check_tiles("bench",mode)["retained"],12)
            self.output.stdout=self.output.stdout.replace("12","11")
            with self.assertRaises(ValueError):
                h.check_tiles("bench",mode)

    def test_retained_counters(self):
        row=dict(gpu_launches=10,gpu_syncs=10,gpu_fused=0,gpu_pipelined=0,gpu_graph_runs=0,
                 gpu_graph_failures=0,gpu_intervals=10,gpu_event_seconds=.001,gpu_fp32=9,
                 gpu_int8_dot=0,gpu_wmma=0,gpu_checks=3,gpu_rejected=0,gpu_fast_used=3,
                 gpu_wide_used=2,gpu_shared_used=1)
        self.assertEqual(h.projection_metrics(row)["gpuSharedUsed"],1)
        for value in (8,False,None,-1):
            with self.assertRaises(RuntimeError):
                h.projection_metrics(dict(row,gpu_shared_used=value))

        staged=dict(row,gpu_fp32=10,gpu_stage_used=2,gpu_reuse_used=1,gpu_quad_used=1,gpu_stage_single=1)
        self.assertEqual(h.projection_metrics(staged)["gpuStageSingle"],1)
        for k,v in (("gpu_stage_single",3),("gpu_stage_single",False),("gpu_reuse_used",None),("gpu_quad_used",2)):
            with self.assertRaises(RuntimeError):
                h.projection_metrics({**staged,k:v})

        hybrid=dict(staged,gpu_stage_used=1,gpu_oct_used=1,gpu_stage_quad_used=0,gpu_stage_wide_used=0)
        self.assertEqual(h.projection_metrics(hybrid)["gpuOctUsed"],1)
        for k,v in (("gpu_oct_used",True),("gpu_stage_quad_used",1),("gpu_stage_wide_used",None)):
            with self.assertRaises(RuntimeError):
                h.projection_metrics({**hybrid,k:v})

    @staticmethod
    def input_row(name,w):
        n,t,single,tail,shared,checks,launches={
            "long":(1016,192,27689,0,9204,31,36943),
            "count":(31,32,4496,0,282,12,4796),
            "analysis":(276,192,27696,138,2448,6,30294)}[w]
        used=single+tail+shared
        stage=name=="stage"
        if name in h.INPUT_TRIALS:
            more={"long":7,"count":0,"analysis":6 if stage else 0}[w]
            checks+=more
            launches+=more
        return dict(profile=name,workload=w,promptTokens=n,tokens=t,finishReason="length",
                    sequence="x",outputDigest="y",promptDigest="z",firstDifferentToken=None,
                    gpuBytes=2490539520,gpuProjections=252*(n+t-1)+t,runtime=1,driver=1,
                    gpuAttentionThreads=8,gpuAttentionTiled=True,gpuIntervals=launches,
                    gpuSyncs=launches,gpuLaunches=launches,gpuWorkspace=10346496+622592*stage,
                    gpuEventMs=2000,gpuFused=0,gpuChecks=checks,gpuRejected=0,gpuINT8=0,gpuWMMA=0,
                    gpuFP32=used+checks,gpuFastUsed=0 if stage else tail+single*(name=="shared"),
                    gpuWideUsed=0,gpuSharedUsed=0 if stage else shared,gpuReuseUsed=single*(name=="reuse"),
                    gpuQuadUsed=single*(name=="quad"),gpuStageUsed=used*stage,gpuStageSingle=single*stage,
                    callSeconds=40 if name=="shared" else 32,firstMs=1000,decodeTPS=16 if name=="shared" else 20)

    def test_input_comparison(self):
        row=self.input_row
        rows=[row(name,w) for name in h.INPUT_ORDER for w in h.TILE_CASES]
        status,report=h.tile_comparison(rows,8,h.INPUT_ORDER)
        self.assertEqual(status,"matched")
        for w in h.TILE_CASES:
            self.assertEqual(report[w]["sharedSeconds"],40)
            self.assertEqual(report[w]["candidates"]["quad"]["decodeRateRatio"],1.25)
        for name,change in (("stage",dict(gpuStageSingle=0)),("stage",dict(gpuWorkspace=10346496)),
                            ("quad",dict(gpuReuseUsed=1,gpuQuadUsed=27688)),
                            ("reuse",dict(gpuFastUsed=1,gpuReuseUsed=27688)),
                            ("quad",dict(firstDifferentToken=31)),("stage",dict(gpuLaunches=123))):
            bad=[{**r,**change} if r["profile"]==name and r["workload"]=="long" else r for r in rows]
            status,report=h.tile_comparison(bad,8,h.INPUT_ORDER)
            self.assertEqual(status,"partial")
            self.assertNotIn("decodeRateRatio",report["long"]["candidates"][name])
            self.assertEqual(report["count"]["status"],"matched")
        rows[-1]["sequence"]="different"
        self.assertEqual(h.tile_comparison(rows,8,h.INPUT_ORDER)[1]["analysis"],{"status":"invalid-control"})

    def test_hybrid_comparison(self):
        def sample(name,w):
            hybrid=name in h.HYBRID_TRIALS
            r=self.input_row("stage" if hybrid else name,w)
            r.update(profile=name,gpuOctUsed=0,gpuStageQuadUsed=0,gpuStageWideUsed=0)
            if hybrid:
                single=r["gpuStageSingle"]
                large=self.input_row("quad",w)["gpuSharedUsed"] if name=="stagewide" else 0
                r.update(gpuStageSingle=0,gpuStageUsed=r["gpuStageUsed"]-single-large,
                         gpuStageWideUsed=large,gpuOctUsed=single*(name=="oct"),
                         gpuQuadUsed=single*(name in ("hybrid","stagewide")),
                         gpuStageQuadUsed=single*(name=="stagequad"),callSeconds=20,decodeTPS=28)
            elif name=="quad":
                r.update(callSeconds=28,decodeTPS=25)
            return r
        rows=[sample(name,w) for name in h.HYBRID_ORDER for w in h.TILE_CASES]
        def compare(data):
            return h.tile_comparison(data,8,h.HYBRID_ORDER)
        status,result=compare(rows)
        self.assertEqual(status,"matched")
        for w in h.TILE_CASES:
            item=result[w]["candidates"]["hybrid"]
            self.assertEqual(item["callRatioVsBestControl"],1.4)
            self.assertEqual(item["decodeRatioVsQuad"],1.12)
        self.assertEqual(compare(rows[:-1]),("missing-profile",{}))
        for name,change in (("hybrid",dict(gpuQuadUsed=27688,gpuStageUsed=9205)),
                            ("oct",dict(gpuOctUsed=0,gpuQuadUsed=27689)),
                            ("stagewide",dict(gpuStageWideUsed=9203,gpuStageUsed=1)),
                            ("stagequad",dict(gpuStageQuadUsed=0,gpuStageUsed=36893)),
                            ("hybrid",dict(decodeTPS=None)),("oct",dict(outputDigest="changed"))):
            bad=[{**r,**change} if r["profile"]==name and r["workload"]=="long" else r for r in rows]
            status,report=compare(bad)
            self.assertEqual(status,"partial")
            self.assertNotIn("callRatioVsBestControl",report["long"]["candidates"][name])
            self.assertEqual(report["count"]["status"],"matched")
        for i in (3,6,-6,-3):
            bad=rows.copy()
            bad[i]=dict(bad[i],firstDifferentToken=1)
            self.assertEqual(compare(bad)[1]["long"],{"status":"invalid-control"})

    def test_tile_comparison(self):
        def row(name,w):
            n,output=(1016,192) if w=="long" else (31,11)
            return dict(profile=name,workload=w,promptTokens=n,tokens=output,finishReason="length" if w=="long" else "eos",
                        sequence="x",outputDigest="y",promptDigest="z",firstDifferentToken=None,
                        gpuBytes=2490539520,gpuProjections=252*(n+output-1)+output,runtime=1,driver=1,
                        gpuAttentionThreads=8,gpuAttentionTiled=True,gpuIntervals=30036,
                        gpuSyncs=30036,gpuWorkspace=10346496,gpuEventMs=2000,gpuFused=0,
                        gpuChecks=2,gpuRejected=0,gpuINT8=0,gpuWMMA=0,gpuFP32=12,
                        gpuFastUsed=10 if name=="fast" else 4,gpuWideUsed=6 if name=="wide" else 0,
                        gpuSharedUsed=6 if name in ("shared","auto") else 0,
                        callSeconds=40 if name=="fast" else 32,firstMs=1000)
        rows=[row(name,w) for name in h.TILE_ORDER for w in h.TILE_CASES]
        status,report=h.tile_comparison(rows,8)
        self.assertEqual(status,"matched")
        self.assertEqual(report["long"]["candidates"]["shared"]["callTimeRatio"],1.25)
        self.assertEqual(h.tile_comparison(rows[1:],8),("missing-profile",{}))
        for key,bad in (("outputDigest","changed"),("gpuINT8",1),("gpuWMMA",1),("gpuAttentionThreads",0),
                        ("gpuSharedUsed",0),("gpuRejected",1),("gpuChecks",3),("gpuWorkspace",2)):
            changed=[{**r,key:bad} if r["profile"]=="shared" and r["workload"]=="long" else r for r in rows]
            status,report=h.tile_comparison(changed,8)
            self.assertEqual(status,"partial")
            self.assertNotIn("callTimeRatio",report["long"]["candidates"]["shared"])
            self.assertEqual(report["count"]["status"],"matched")
        rows[-1]["firstDifferentToken"]=1
        self.assertEqual(h.tile_comparison(rows,8)[1]["analysis"],{"status":"invalid-control"})

    def test_first_difference(self):
        for a,b,pos in (([5],[5],None),([1,2],[4,2],1),([1],[1,2],2),([2,4,5],[2,4],3)):
            self.assertEqual(h.first_difference(a,b),pos)

    def test_precision_controls(self):
        def row(name):
            graphs=6876 if name in ("control","prefill") else 0
            return dict(profile=name,sequence="x",outputDigest="y",promptDigest="z",
                        finishReason="length",firstDifferentToken=None,tokens=192,
                        gpuBytes=2490539520,gpuProjections=304356,runtime=1,driver=1,
                        gpuAttentionThreads=8,gpuAttentionTiled=True,gpuIntervals=30036,
                        gpuSyncs=30036,gpuGraphFailures=0,gpuEventMs=2000,gpuPrefillFused=0,
                        gpuFused=graphs,gpuGraphRuns=graphs,gpuChecks=0 if name=="control" else 3,
                        gpuINT8=0,gpuWMMA=0,gpuFP32=0 if name=="control" else 9000,
                        callSeconds=70 if name=="control" else 35,firstMs=34000)
        rows=[row(name) for name in h.PRECISION_ORDER]
        status,report=h.precision_comparison(rows,8)
        self.assertEqual(status,"matched")
        self.assertEqual(report["candidates"]["prefill"]["callTimeRatio"],2)
        for key,value in (("gpuGraphRuns",0),("gpuFP32",3),("gpuBytes",1),("gpuINT8",1),
                          ("sequence","b"),("firstDifferentToken",15),("gpuPrefillFused",1)):
            changed=[*rows[:2],{**rows[2],key:value},*rows[3:]]
            status,report=h.precision_comparison(changed,8)
            self.assertEqual(status,"partial")
            self.assertNotIn("callTimeRatio",report["candidates"]["prefill"])
            self.assertEqual(report["candidates"]["auto"]["status"],"matched")
        rows[-1]["outputDigest"]="changed"
        self.assertEqual(h.precision_comparison(rows,8),("invalid-control",{}))
        self.assertEqual(h.precision_comparison(rows[:-1],8),("missing-profile",{}))

    def test_precision_settings(self):
        for mode in h.PRECISION_TRIALS:
            with h.options(False,8,self.config,mode):
                self.assertEqual(os.environ["STRATO_HIP_PRECISION"],mode)
                self.assertEqual(os.environ["STRATO_HIP_PREFILL_FFN"],"0")
            self.assertNotIn("STRATO_HIP_PRECISION",os.environ)

    def test_capture_is_text_free(self):
        engine=Mock(eos=151645)
        engine.generate.return_value=dict(prompt_token_ids=list(range(1016)),tokens=[17]*192,
            text="private fixture",finish_reason="length",first_token_seconds=.125,
            encode_seconds=.01,decode_seconds=.1)
        with patch.object(h.time,"perf_counter",side_effect=[2,2.4]):
            r=h.capture(engine,"cpu",b"fixture",[])
        self.assertNotIn("private",str(r))
        self.assertEqual(r["firstMs"],135)
        self.assertEqual(r["promptTokens"],1016)


if __name__=="__main__":
    unittest.main()
