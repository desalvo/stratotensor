# SPDX-License-Identifier: EUPL-1.2
"""Exercise the private provider transport without external models or network."""
import secrets
import hashlib
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1) if __name__ == "__main__" and len(sys.argv)>1 and Path(sys.argv[1]).is_dir()
                else str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import BadRequest
import studio_models
import studio_bundled

FIXTURE = '''#!/usr/bin/env python3
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer
import json
from pathlib import Path
import sys

if "--list-devices" in sys.argv:
    print("Available devices:")
    print("  ROCm0: AMD Radeon (1024 MiB, 800 MiB free)")
    sys.exit(0)

def arg(name):
    return sys.argv[sys.argv.index(name) + 1]

assert arg("--threads") == arg("--threads-batch") == "1"
assert Path(arg("--model")).read_bytes() == b"test"
assert (Path.cwd().stat().st_mode & 0o777) == 0o700
assert "--no-ui" in sys.argv and "--no-cache-prompt" in sys.argv

if "--device" in sys.argv:
    import os
    assert arg("--log-verbosity") == "4"
    assert arg("--device") == "ROCm0" and arg("--gpu-layers") == "all"
    assert os.environ["HIP_VISIBLE_DEVICES"] == "2"
    print("load_tensors: offloaded 37/37 layers to GPU", file=sys.stderr)
    print("load_tensors: ROCm0 model buffer size = 2375.20 MiB", file=sys.stderr)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        assert self.path == "/v1/health"
        self.send({"status": "ok"})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["model"] == arg("--alias")
        self.send(dict(model=body["model"], timings=dict(prompt_ms=23, predicted_per_second=15), choices=[dict(message=dict(content="Hello"), finish_reason="stop")],
                       usage=dict(prompt_tokens=5, completion_tokens=1)))

with UnixStreamServer(arg("--host"), Handler) as server:
    server.serve_forever()
'''


class MemoryPolicy(unittest.TestCase):
    def test_fit_admission(self):
        import subprocess
        mib = studio_bundled.memory.MIB
        with patch("studio_bundled.subprocess.run") as run, patch("device_memory.available") as room, \
                patch("device_memory.worker_policy",return_value=dict(reserveMiB=4352,capMiB=8192)):
            run.return_value = subprocess.CompletedProcess([],0,b"  CUDA0: test (24576 MiB, 16384 MiB free)")
            room.return_value = 40*1024*mib
            plan={}
            def admit(fit):
                return studio_bundled.hip_device(Path("/tmp"),{},api="cuda",arch="sm_89",
                    payload=32*1024*mib, moe=True, fit=fit)
            self.assertEqual(admit(plan),"CUDA0")
            self.assertEqual(plan,dict(limit=8192,margin=8192))
            args=studio_bundled.fit_options("CUDA0",plan)
            self.assertNotIn("--gpu-layers",args)
            self.assertEqual(args[args.index("--fit-target")+1],"8192")
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"budget"):
                admit(None)
            for room.return_value in (None,32*1024*mib):
                with self.assertRaisesRegex(studio_models.HipBenchmarkError,"budget"):
                    admit({})

    def test_expert_cache(self):
        import subprocess
        import io
        from unittest.mock import Mock
        mib = studio_bundled.memory.MIB
        plan = dict(experts=True)
        with patch("studio_bundled.subprocess.run") as run, patch("device_memory.available",return_value=60*1024*mib), \
                patch("device_memory.worker_policy",return_value=dict(reserveMiB=4352,capMiB=0)):
            run.return_value = subprocess.CompletedProcess([],0,b"  ROCm0: test (65536 MiB, 60000 MiB free)")
            device = studio_bundled.hip_device(Path("/tmp"),{},api="hip",arch="gfx1151",
                    payload=24*1024*mib, moe=True, fit=plan)
            args = studio_bundled.fit_options(device,plan)
            self.assertIn("--cpu-moe",args)
            self.assertEqual(args[args.index("--moe-cache-mib")+1],"3072")
            self.assertEqual(args[args.index("--fit")+1],"off")
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"budget"):
                studio_bundled.hip_device(Path("/tmp"),{},api="hip",arch="gfx1151",
                    payload=24*1024*mib, moe=True, fit=dict(experts=True,limit=8000))
        def evidence(name, amount):
            obj=object.__new__(studio_bundled.Bundled)
            obj.device="ROCm0"
            obj.confirmed=threading.Event()
            obj.failure=None
            obj.layers=obj.buffer_mib=0
            obj.fit=plan.copy()
            obj.process=Mock(stdout=io.BytesIO((
                "load_tensors: offloaded 37/37 layers to GPU\n"
                "load_tensors: ROCm0 model buffer size = 1400 MiB\n"
                "llama_context: constructing llama_context\n"
                f"cache: {name} MoE cache size =  {amount}.00 MiB for 19000.00 MiB of host experts, 0% of the misses on the CPU\n").encode()))
            obj.read_placement()
            return obj
        self.assertFalse(evidence("ROCm1",3000).confirmed.is_set())
        self.assertEqual(evidence("ROCm0",3073).failure,"budget")
        self.assertEqual(evidence("ROCm0",0).failure,"placement")
        self.assertEqual(evidence("ROCm0",3000).fit["resident"],3000)

    def test_uma_cache_headroom(self):
        import subprocess
        mib = studio_bundled.memory.MIB
        # The model-buffer measurement excludes host-resident tensors.
        payload = studio_models.size("Qwen4-35B-A3B-Q4_K_M")
        weights = (payload+mib-1)//mib
        with patch("studio_bundled.subprocess.run") as run, patch("device_memory.available") as room, \
                patch("device_memory.worker_policy",return_value=dict(reserveMiB=4352,capMiB=0)):
            run.return_value = subprocess.CompletedProcess([],0,b"ROCm0: test (65536 MiB, 60000 MiB free)")
            def plan(limit, arch="gfx1151"):
                fit = dict(experts=True)
                room.return_value = (limit+4352)*mib
                studio_bundled.hip_device(Path("/tmp"),{},arch=arch,payload=payload,moe=True,fit=fit)
                return fit
            result = plan(34350)
            self.assertEqual(result["cache"],34350-weights)
            self.assertLess(result["cache"],result["requested"])
            self.assertEqual(plan(weights+256)["cache"],256)
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"hip-cache") as refusal:
                plan(weights+255)
            self.assertEqual(refusal.exception.admission, dict(pool="shared", capMiB=0, reserveMiB=4352,
                budgetMiB=weights+255, weightsMiB=weights, cacheMinMiB=256))
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"hip-budget") as refusal:
                plan(weights-1)
            self.assertEqual(refusal.exception.admission["pool"],"host")
            self.assertEqual(refusal.exception.admission["budgetMiB"],weights-1)
            self.assertEqual(plan(weights,"sm_89")["cache"],payload//(8*mib))

    def test_memory_refusal_is_distinct_from_an_invalid_probe(self):
        import subprocess
        mib = studio_bundled.memory.MIB
        cfg = dict(capMiB=0,reserveMiB=4352)
        with patch("studio_bundled.subprocess.run") as run, patch("device_memory.available",return_value=64000*mib), \
                patch("device_memory.worker_policy",return_value=cfg):
            for arch,pool in (("sm_89","gpu"),("gfx1151","shared")):
                for free,limit,expected in ((4352,0,0),(4353,0,1),(64000,123,123)):
                    cfg["capMiB"]=limit
                    run.return_value=subprocess.CompletedProcess([],0,f"ROCm0: test (65536 MiB, {free} MiB free)".encode())
                    with self.assertRaisesRegex(studio_models.HipBenchmarkError,"hip-budget") as refusal:
                        studio_bundled.hip_device(Path("/tmp"),{},arch=arch,payload=123*mib+1,moe=True)
                    self.assertEqual(refusal.exception.admission,dict(pool=pool,capMiB=limit,reserveMiB=4352,
                        budgetMiB=expected,weightsMiB=124,cacheMinMiB=0))
            run.return_value=subprocess.CompletedProcess([],0,b"ROCm0: test (1024 MiB, 10000 MiB free)")
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"hip-probe") as invalid:
                studio_bundled.hip_device(Path("/tmp"),{},arch="gfx1151",payload=mib,moe=True)
            self.assertIsNone(invalid.exception.admission)

    def test_benchmark_admission_response(self):
        import reference_service as service
        from unittest.mock import Mock
        # Run the real request handler with an in-memory transport.
        models = Mock()
        with patch.object(service.ThreadingHTTPServer,"__init__",return_value=None) as start:
            service.create_server(None,secrets.token_hex(32),0,models)
        handler = start.call_args.args[1]
        http = Mock(path="/v1/models")
        http.read_body.return_value = b'{"action":"benchmark"}'
        report = dict(pool="shared",reserveMiB=4352,capMiB=0,weightsMiB=31387,budgetMiB=31642,cacheMinMiB=256)
        models.run.side_effect = service.HipBenchmarkError("cache",report)
        handler.do_POST(http)
        http.reply.assert_called_once_with(503,{"error":"benchmark-hip-cache","admission":report})
        models.run.side_effect = service.HipBenchmarkError("private path",report)
        handler.do_POST(http)
        http.reply.assert_called_with(503,{"error":"benchmark-hip-startup"})

    def test_fit_evidence(self):
        from unittest.mock import Mock
        import io
        def read(n,second,fit=True):
            obj=object.__new__(studio_bundled.Bundled)
            obj.device="ROCm0"
            obj.confirmed=threading.Event()
            obj.failure=None
            obj.layers=obj.buffer_mib=0
            obj.fit={"limit":2000} if fit else None
            obj.process=Mock(stdout=io.BytesIO((
                f"load_tensors: offloaded {n}/37 layers to GPU\n"
                "load_tensors: CPU_Mapped model buffer size = 13000 MiB\n"
                "load_tensors: ROCm0 model buffer size = 1400 MiB\n"
                f"load_tensors: ROCm0 model buffer size = {second} MiB\n"
                "llama_context: constructing llama_context\n").encode()))
            obj.read_placement()
            return obj
        obj=read(9,600)
        self.assertTrue(obj.confirmed.is_set())
        self.assertIsNone(obj.failure)
        self.assertEqual((obj.layers,obj.total_layers,obj.buffer_mib),(9,37,2000))
        self.assertEqual(read(9,601).failure,"budget")
        self.assertEqual(read(0,600).failure,"placement")
        self.assertEqual(read(38,600).failure,"placement")
        self.assertFalse(read(9,600,False).confirmed.is_set())

    def test_npu_service_limits(self):
        from lemonade_worker import service_memlock
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertIsNone(service_memlock(root,root))
            (root/"cgroup.procs").write_text("1\n2\n")
            for pid,cmd in (("1","flm"),("2","lemond")):
                (root/pid).mkdir()
                (root/pid/"comm").write_text(cmd+"\n")
            limits=root/"2/limits"
            for value,low in ((8388608,True),(104857600,False),(4294967296,False),("unlimited",False)):
                limits.write_text(f"Header\nMax locked memory   {value}   {value}    bytes  \n")
                self.assertEqual(service_memlock(root,root),dict(soft=value,hard=value,low=low))
            limits.write_text("invalid")
            self.assertIsNone(service_memlock(root,root))

    def test_npu_flm_binding(self):
        from lemonade_worker import Lemonade
        import npu_plugins
        agent = Lemonade("lemonade","http://127.0.0.1:13305/v1")
        name,device="tiny-1b-FLM","lemonade:npu"
        row=dict(model_name=name,recipe="flm",type="llm",device="npu",loaded=True,
                 backend_alive=True,checkpoint="tiny:1b")
        answer=dict(model="tiny:1b",choices=[dict(message=dict(content="Hello"),finish_reason="stop")],
                    usage=dict(prompt_tokens=5,completion_tokens=1,prefill_speed_tps=80,decoding_speed_tps=11))
        def generate(before,after,reply=answer):
            with patch.object(agent,"request",side_effect=[dict(all_models_loaded=before),reply,
                                                          dict(all_models_loaded=after)]) as call:
                result=agent.complete(name,device,[],16)
                self.assertEqual(call.call_args_list[1].args[1]["model"],name)
                return result
        r=generate([row],[row])
        self.assertEqual((r["prompt_tps"],r["response_tps"]),(80,11))
        self.assertEqual(generate([row],[row],dict(answer,model=name))["text"],"Hello")
        plugin=npu_plugins.Worker("lemonade","http://127.0.0.1:13305/v1",Path("unused"))
        with patch.object(plugin,"invoke",side_effect=[{name:device},dict(r,prompt_tps=True),{name:device}]):
            out=plugin.complete(name,device,[],16)
            self.assertNotIn("prompt_tps",out)
            self.assertEqual(out["response_tps"],11)
        for changed in (dict(checkpoint="other"),dict(recipe="other"),dict(device="gpu"),
                        dict(status="starting"),dict(watchdog_reset=True)):
            with self.assertRaises(studio_models.Unavailable):
                generate([row],[dict(row,**changed)])
        for rows in ([row,row],[row,dict(row,model_name="other")],[dict(row,recipe="ryzenai-llm")]):
            with self.assertRaises(studio_models.Unavailable):
                generate(rows,rows)
        with self.assertRaises(studio_models.Unavailable):
            generate([row],[row],dict(answer,model="wrong"))

    def test_npu_flm_xdna2_catalog(self):
        from lemonade_worker import Lemonade
        agent=Lemonade("lemonade","http://127.0.0.1:13305/v1")
        backend=dict(state="installable",action="ignored")
        recipe=dict(default_backend="npu",backends=dict(npu=backend))
        info=dict(devices=dict(amd_npu=dict(family="XDNA2",available=True)),recipes=dict(flm=recipe))
        def request(path,body=None):
            if path=="/system-info":
                return info
            if path=="/install":
                self.assertEqual(body,dict(recipe="flm",backend="npu",stream=False))
                backend["state"]="installed"
                return {}
            if path=="/models?show_all=true":
                return dict(data=[])
            if path=="/health":
                return dict(all_models_loaded=[])
            self.fail(path)
        with patch.object(agent,"request",side_effect=request):
            self.assertEqual(agent.manage_npu("install","flm"),dict(status="installed"))
            recipe.update(default_backend="gpu",backends=dict(gpu=dict(state="installable")))
            with self.assertRaises(studio_models.Unavailable):
                agent.manage_npu("install","flm")

    def test_npu_early62_qwen_checkpoint(self):
        from lemonade_worker import Lemonade
        agent=Lemonade("lemonade","http://127.0.0.1:13305/v1")
        name="qwen3-0.6b-FLM"
        health=dict(all_models_loaded=[dict(type="llm",recipe="flm",model_name=name,
            checkpoint="qwen3:0.6b",status="ready",device="npu",loaded=True,backend_alive=True)])
        catalog=dict(data=[dict(id=name,recipe="flm",checkpoint="qwen3:0.6b",labels=["chat"],
                                user_registered=False,downloaded=True)])
        state=dict(devices=dict(amd_npu=dict(available=True,family="XDNA2")),
                   recipes=dict(flm=dict(default_backend="npu",backends=dict(npu=dict(state="installed")))))
        answer=dict(model="qwen3:0.6b",choices=[dict(message=dict(content="x"*112),finish_reason="length")],
                    usage=dict(prompt_tokens=21,completion_tokens=32))
        def request(path,body=None):
            if path=="/chat/completions":
                self.assertEqual(body["model"],name)
                self.assertEqual(body["max_tokens"],32)
                self.assertNotIn("think",body)
                return answer
            return {"/system-info":state,"/health":health,"/models?show_all=true":catalog}[path]
        with patch.object(agent,"request",side_effect=request), patch("lemonade_worker.device_commands",return_value={}):
            with patch("lemonade_worker.device_commands",side_effect=[
                    {(777,i):(10,10) for i in range(4)},
                    {(777,i):(10+n,10+n) for i,n in enumerate([150,150,150,149])}]):
                result=agent.admin_result("verify",name)
            self.assertEqual(result["deviceCommands"],dict(scope="accel0",submitted=599,completed=599))
            self.assertEqual((result["status"],result["device"],result["tokens"]),("responded","lemonade:npu",32))
            self.assertNotIn("text",result)
            answer["model"]="unrelated"
            self.assertEqual(agent.admin_result("verify",name),dict(status="failed",reason="identity"))
            answer["model"]=name
            answer["usage"]["completion_tokens"]=33
            self.assertEqual(agent.admin_result("verify",name),dict(status="failed",reason="usage"))
            answer["choices"][0]["message"]["content"]=""
            self.assertEqual(agent.admin_result("verify",name),dict(status="failed",reason="empty"))
        with patch.object(agent,"request",side_effect=studio_models.Unavailable("private error")):
            self.assertEqual(agent.admin_result("verify",name),dict(status="failed",reason="operation"))

    def test_npu_delete_only_unloaded_local_flm(self):
        from lemonade_worker import Lemonade
        agent=Lemonade("lemonade","http://127.0.0.1:13305/v1")
        name="qwen3-0.6b-FLM"
        entry=dict(id=name,recipe="flm",labels=["chat"],user_registered=False,
                   downloaded=True,checkpoint="qwen3:0.6b")
        state=dict(devices=dict(amd_npu=dict(available=True,family="XDNA2")),
                   recipes=dict(flm=dict(default_backend="npu",backends=dict(npu=dict(state="installed")))))
        rows=[entry]
        loaded=[]
        calls=[]
        remove=False
        def request(path,body=None):
            if path=="/delete":
                calls.append(body)
                if remove:
                    entry["downloaded"]=False
                return dict(status="success")
            return {"/system-info":state,"/models?show_all=true":dict(data=rows),
                    "/health":dict(all_models_loaded=loaded)}[path]
        with patch.object(agent,"request",side_effect=request):
            for bad in (dict(downloaded=False),dict(user_registered=True),dict(recipe="cloud"),
                        dict(checkpoint="../file"),dict(id="../test"),dict(cloud_provider="cloud")):
                rows[:]=[dict(entry,**bad)]
                self.assertEqual(agent.admin_result("delete",rows[0]["id"])["status"],"failed")
            rows[:]=[entry,dict(entry,user_registered=True)]
            self.assertEqual(agent.admin_result("delete",name)["status"],"failed")
            rows[:]=[entry]
            for record in (dict(model_name=name,status="loading"),dict(model_name=name,status="in_use"),
                           dict(model_name="alias",checkpoint="qwen3:0.6b"),
                           dict(model_name=name,type="llm",loaded=True,backend_alive=True,device="npu")):
                loaded[:]=[record]
                self.assertEqual(agent.admin_result("delete",name),dict(status="failed",reason="resident"))
            self.assertEqual(calls,[])
            loaded.clear()
            self.assertEqual(agent.admin_result("delete",name),dict(status="failed",reason="unconfirmed"))
            remove=True
            self.assertEqual(agent.admin_result("delete",name),dict(status="deleted",model=name))
            self.assertEqual(agent.admin_result("delete",name)["status"],"failed")
            self.assertEqual(calls,[dict(model_name=name)]*2)

    def test_npu_command_evidence(self):
        import ctypes
        import struct
        from lemonade_worker import _command_snapshot,command_delta,measure
        from unittest.mock import Mock
        def snapshot(rows, stride=64, count=None):
            def query(fd,op,req,mutate):
                self.assertEqual((fd,op,mutate),(5,0xc018644a,True))
                param,size,n,pad,ptr=struct.unpack("=IIIIQ",req)
                self.assertEqual((param,size,n,pad),(0,64,256,0))
                for i,(pid,ctx,submit,done,errors) in enumerate(rows):
                    ctypes.memmove(ptr+i*size,struct.pack("=4Iq5Q",ctx,0,4,0,pid,submit,done,0,0,errors),size)
                struct.pack_into("=II",req,4,stride,len(rows) if count is None else count)
            return _command_snapshot(5,query)
        row=(23456,1,80,70,0)
        a=snapshot([row])
        b=snapshot([(23456,1,90,81,0)])
        self.assertEqual(command_delta(a,b),dict(scope="accel0",submitted=10,completed=11))
        for bad in (snapshot([row,row]),snapshot([row],stride=40),snapshot([row],count=256),
                    snapshot([(23456,1,80,70,1)]),snapshot([(0,1,80,70,0)])):
            self.assertEqual(bad,{})
        for x,y in ((a,{}),(b,a),(a,snapshot([(34567,1,90,81,0)]))):
            self.assertIsNone(command_delta(x,y))
        agent=Mock()
        agent.verify_npu.return_value=dict(device="lemonade:npu",tokens=32,seconds=1.4)
        result=measure(agent,"fixture",lambda:{},Mock(side_effect=[a,b]*3))
        self.assertEqual(result["activity"],"inconclusive")
        self.assertIsNone(result["runs"][0]["npuEngineMs"])
        self.assertEqual(result["runs"][0]["deviceCommands"]["completed"],11)
        self.assertNotIn("23456",str(result))

    def test_npu_engine_evidence(self):
        from lemonade_worker import measure, service_counters
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"cgroup.procs").write_text("1\n2\n")
            for pid in ("1","2"):
                folder=root/pid/"fdinfo"
                folder.mkdir(parents=True)
                (folder.parent/"stat").write_text(f"{pid} (client) S "+"1 "*20)
                (folder/"10").write_text("drm-driver: amdxdna\ndrm-client-id: 88\ndrm-engine-npu: 153 ns\n")
            self.assertEqual(list(service_counters(root,root).values()),[153])
        agent=Mock()
        value=dict(device="lemonade:gpu|npu",tokens=6,seconds=0.1)
        agent.verify_npu.return_value=value
        for seq,expected in [([{"k":500},{"k":1000500}],"observed"),
                             ([{},{}],"inconclusive"),([{"k":5},{"k":1}],"inconclusive"),
                             ([{"k":5},{"k":6,"new":1}],"inconclusive"),
                             ([{"k":5},{"k":5}],"inconclusive")]:
            result=measure(agent,"fixture",Mock(side_effect=seq*3),lambda:{})
            self.assertEqual(result["activity"],expected)
            self.assertEqual(len(result["runs"]),3)
        agent.verify_npu.side_effect=[value,dict(value, device="lemonade:npu")]
        with self.assertRaises(studio_models.Unavailable):
            measure(agent,"fixture",lambda:{},lambda:{})

    def test_projection_evidence(self):
        r = dict(gpu_launches=9,gpu_syncs=7,gpu_fused=2,gpu_pipelined=6,gpu_graph_runs=1,
                 gpu_graph_failures=0,gpu_intervals=7,gpu_event_seconds=.003)
        self.assertEqual(studio_models.projection_metrics({}),{})
        self.assertEqual(studio_models.projection_metrics(r)["gpuEventMs"],3)
        tiles = dict(r,gpu_prefill_fused=2,gpu_prefill_positions=17)
        self.assertEqual(studio_models.projection_metrics(tiles)["gpuPrefillPositions"],17)
        for t,n in ((0,1),(3,20),(True,8),(2,33),(2,3),(1,None),(1,3.0)):
            with self.assertRaises(studio_models.Unavailable):
                studio_models.projection_metrics(dict(r,gpu_prefill_fused=t,gpu_prefill_positions=n))
        trial=dict(r,gpu_fp32=2,gpu_int8_dot=1,gpu_wmma=2,gpu_checks=3,gpu_rejected=1)
        self.assertEqual(studio_models.projection_metrics(trial)["gpuINT8"],1)
        host = dict(trial,gpu_attention_threads=4,gpu_attention_tiled=True,
                    gpu_attention_prefill_seconds=.1,gpu_attention_decode_seconds=.025)
        metrics = studio_models.projection_metrics(host)
        self.assertEqual((metrics["gpuINT8"],metrics["gpuAttentionMs"]),(1,125))
        for key,bad in (("threads",0),("threads",True),("threads",9),("tiled",1),
                        ("prefill_seconds",-1),("decode_seconds",float("nan"))):
            with self.assertRaises(studio_models.Unavailable):
                studio_models.projection_metrics({**host,"gpu_attention_"+key:bad})
        for key,bad in (("checks",6),("wmma",10),("int8_dot",True),("rejected",-1)):
            with self.assertRaises(studio_models.Unavailable):
                studio_models.projection_metrics({**trial,"gpu_"+key:bad})
        for key,bad in (("syncs",6),("intervals",True),("pipelined",3),("graph_runs",3),
                        ("event_seconds",float("nan")),("graph_failures",-1)):
            with self.assertRaises(studio_models.Unavailable):
                studio_models.projection_metrics({**r,"gpu_"+key:bad})

    def test_hip_device_probe(self):
        import subprocess
        env = studio_bundled.hip_environment(Path("/tmp"), 3)
        self.assertEqual(env["HIP_VISIBLE_DEVICES"], "3")
        with patch("studio_bundled.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"Available devices:\n  ROCm0: AMD Radeon\n")
            self.assertEqual(studio_bundled.hip_device(Path("/tmp"), env), "ROCm0")
            for output, reason in [(b"Available devices:\n  (none)", "device"),
                                   (b"  ROCm0: A\n  ROCm1: B", "device"),
                                   (b"libhipblas.so.3: cannot open shared object file: private path", "hipblas"),
                                   (b"libhipblaslt.so.1: cannot open shared object file", "hipblaslt"),
                                   (b"librocblas.so.5: cannot open shared object file", "rocblas"),
                                   (b"libamdhip64.so.7: cannot open shared object file", "runtime")]:
                run.return_value = subprocess.CompletedProcess([], 0 if reason == "device" else 127, output)
                with self.assertRaisesRegex(studio_models.HipBenchmarkError, "^benchmark-hip-" + reason + "$"):
                    studio_bundled.hip_device(Path("/tmp"), env)

    def test_npu_discovery_and_fail_closed(self):
        import npu_plugins
        from lemonade_worker import Lemonade
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "plugins/npu-lemonade"
            folder.mkdir(parents=True)
            meta = folder / "plugin.json"
            meta.write_text('{"id":"npu-lemonade","protocol":2}')
            worker = folder / "worker.py"
            worker.touch()
            with patch.object(Path, "stat", autospec=True, side_effect=self.root_stat()):
                self.assertFalse(npu_plugins.discover(root))
                meta.write_text('{"id":"npu-lemonade","protocol":1}')
                self.assertEqual(npu_plugins.discover(root), {"lemonade": worker})
                self.assertFalse(npu_plugins.discover(root,checked_only=True))
                meta.write_text('{"id":"npu-lemonade","protocol":1,"completion":"bound-v1"}')
                self.assertEqual(npu_plugins.discover(root,checked_only=True), {"lemonade":worker})
                self.assertEqual(npu_plugins.discover(root), {"lemonade":worker})
                worker.unlink()
                self.assertFalse(npu_plugins.discover(root))
        agent = Lemonade("lemonade", "http://127.0.0.1:8000/v1")
        item = dict(model_name="demo", loaded=True, type="llm", backend_alive=True)
        with patch.object(agent, "request") as req:
            req.return_value = dict(all_models_loaded=[dict(item, device="gpu|npu")])
            self.assertEqual(agent.inventory(), {"demo": "lemonade:gpu|npu"})
            req.return_value["all_models_loaded"].append(dict(item, device="npu"))
            with self.assertRaises(studio_models.Unavailable):
                agent.inventory()
        plugin = npu_plugins.Worker("lemonade", "http://127.0.0.1:8000/v1", worker)
        with patch.object(plugin, "invoke", side_effect=[{"demo": "lemonade:npu"}, {}, {"demo": "lemonade:cpu"}]):
            with self.assertRaisesRegex(studio_models.Unavailable, "placement changed"):
                plugin.complete("demo", "lemonade:npu", [], 32)

    @staticmethod
    def root_stat():
        from types import SimpleNamespace
        stat = Path.stat
        def owned(path, **kw):
            value = stat(path, **kw)
            return SimpleNamespace(st_mode=value.st_mode & ~0o022, st_uid=0, st_size=value.st_size)
        return owned

    def test_npu_management(self):
        from lemonade_worker import Lemonade
        agent = Lemonade("lemonade","http://127.0.0.1:13305/v1")
        backend = dict(state="installable")
        state = dict(devices=dict(amd_npu=dict(available=True,family="XDNA2")),
                     recipes=dict(flm=dict(default_backend="default",backends=dict(default=backend))))
        model = dict(id="Tiny-FLM",recipe="flm",labels=["chat"],downloaded=False,user_registered=False)
        loaded = []
        calls = []
        def request(path,body=None):
            if path=="/system-info":
                return state
            if path=="/health":
                return dict(all_models_loaded=loaded)
            if path=="/models?show_all=true":
                return dict(data=[model,dict(model,recipe="cloud"),dict(model,user_registered=True),
                                  dict(model,id="../other"),dict(model,labels=["embedding"])])
            calls.append((path,body))
            if path=="/install":
                backend["state"]="installed"
            elif path=="/load":
                loaded.append(dict(model_name=model["id"],type="llm",device="gpu|npu",
                                   loaded=True,backend_alive=True))
            elif path=="/unload":
                loaded.clear()
            else:
                self.fail(path)
            return {}
        with patch.object(agent,"request",side_effect=request):
            self.assertEqual(agent.inspect_npu()["models"],[])
            agent.manage_npu("install","flm")
            self.assertEqual(calls.pop(),("/install",dict(recipe="flm",backend="default",stream=False)))
            self.assertEqual(len(agent.inspect_npu()["models"]),1)
            for op,key in (("load","Tiny-FLM"),("load","../other"),("download","unknown"),
                           ("install","cloud"),("unload","Tiny-FLM")):
                with self.assertRaises(studio_models.Unavailable):
                    agent.manage_npu(op,key)
            self.assertEqual(calls,[])
            self.assertEqual(agent.manage_npu("download","Tiny-FLM")["device"],"lemonade:gpu|npu")
            with patch.object(agent,"complete",return_value=dict(text="one",native_generated_tokens=1,seconds=.1)):
                self.assertEqual(agent.manage_npu("verify","Tiny-FLM"),dict(status="responded",device="lemonade:gpu|npu",
                    tokens=1,seconds=.1,model="Tiny-FLM"))
            self.assertEqual(agent.manage_npu("unload","Tiny-FLM")["status"],"unloaded")
            self.assertEqual(calls,[("/load",dict(model_name="Tiny-FLM")),("/unload",dict(model_name="Tiny-FLM"))])
            state["devices"]["amd_npu"]["available"]=False
            self.assertEqual(agent.inspect_npu()["models"],[])
            with self.assertRaises(studio_models.Unavailable):
                agent.manage_npu("download","Tiny-FLM")

    def test_npu_wrong_placement_and_watchdog(self):
        from lemonade_worker import Lemonade
        agent = Lemonade("lemonade","http://127.0.0.1:13305/v1")
        model = dict(id="fixture",placement=None,downloaded=True)
        with patch.object(agent,"inspect_npu",return_value=dict(models=[model])), patch.object(agent,"request") as req:
            req.return_value=dict(all_models_loaded=[dict(model_name="fixture",loaded=True,type="llm",
                                                          backend_alive=True,device="cpu")])
            with self.assertRaisesRegex(studio_models.Unavailable,"placement"):
                agent.manage_npu("load","fixture")
            req.return_value["all_models_loaded"][0].update(device="npu",watchdog_reset=True)
            self.assertEqual(agent.inventory(),{})

    def test_driver_and_uma_budget(self):
        import device_memory as m
        cfg = dict(capMiB=1024, reserveMiB=256)
        self.assertEqual(m.budget(900*m.MIB, 2**32, 800*m.MIB, cfg), 544)
        self.assertEqual(m.budget(2**32, 2**32, None, cfg), 1024)
        for free in (-1, 200*m.MIB, 2**33, None, True):
            with self.assertRaises(ValueError):
                m.budget(free, 2**32, None, cfg)
        with patch.dict(m.os.environ, STRATO_GPU_MAX_MIB="1048577"):
            with self.assertRaises(ValueError):
                m.policy()
        with patch.object(m.subprocess, "check_output", return_value='{"device":1,"free":1048576000,"total":2097152000}'), patch.object(m, "available", return_value=None), patch.object(m, "policy", return_value=cfg):
            self.assertEqual(m.probe("bench", 1)["budgetMiB"], 744)
            with self.assertRaises(ValueError):
                m.probe("bench", 0)

    def test_cgroup_and_drm(self):
        import device_memory as m
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"self").mkdir()
            (root/"self/cgroup").write_text("0::/slice/service")
            (root/"meminfo").write_text("MemAvailable: 9999 kB")
            (root/"slice/service").mkdir(parents=True)
            (root/"slice/memory.current").write_text("4000")
            (root/"slice/memory.max").write_text("6000")
            self.assertEqual(m.available(root, root), 2000)
            card = root/"renderD128"
            card.mkdir()
            gpu = root/"0000:01:00.0"
            gpu.mkdir()
            (card/"device").symlink_to(gpu)
            (gpu/"mem_info_vram_used").write_text("8192")
            fds = root/"4/fdinfo"
            fds.mkdir(parents=True)
            for fd in ("3", "7"):
                (fds/fd).write_text("drm-pdev: 0000:01:00.0\ndrm-driver: amdgpu\ndrm-client-id: 9\ndrm-memory-vram: 2 KiB\n")
            self.assertEqual(m.cards([4], root, root)[0]["vramOutsideWorkers"], 6144)
            self.assertIsNone(m.cards([5], root, root)[0]["vramOutsideWorkers"])

    def test_adaptive_hysteresis(self):
        import device_memory as m
        control = m.Adaptive()
        self.assertTrue(control.prefer_cpu([dict(busy=92)], None, 256, 1))
        self.assertTrue(control.prefer_cpu([dict(busy=7)], None, 256, 10))
        self.assertTrue(control.prefer_cpu([dict(busy=75)], None, 256, 17))
        self.assertFalse(control.prefer_cpu([dict(busy=40)], None, 256, 23))
        self.assertFalse(control.prefer_cpu([dict(busy=95)]*2, None, 256, 24))
        self.assertTrue(control.prefer_cpu([], 128*m.MIB, 256, 25))

    def test_auto_routes_only_default(self):
        import device_memory as m
        from unittest.mock import Mock
        gpu = ("hip", "gfx1151", 0, "test")
        with tempfile.TemporaryDirectory() as tmp:
            primary, factory = Mock(), Mock()
            primary.model = Path(tmp)/"default"
            primary.model.touch()
            runtime = studio_models.StudioModels(Path(tmp), primary, factory, 1, gpu, [gpu], auto=True)
            with patch.object(m, "cards", return_value=[dict(busy=99)]), patch.object(m, "available", return_value=2**31):
                profile = dict(model=studio_models.DEFAULT, device="auto", threads=0)
                self.assertIs(runtime.select(profile), factory.return_value)
                self.assertIs(runtime.select(dict(profile, device="hip:gfx1151:0")), primary)
                with self.assertRaises(BadRequest):
                    runtime.run(dict(action="benchmark", profile=profile))
                runtime.close()


class PrivateProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        binary = self.root / "fixture"
        binary.write_text(FIXTURE)
        binary.chmod(0o700)
        for module in (studio_models, studio_bundled):
            swap = patch.object(module, "BINARY", binary)
            swap.start()
            self.addCleanup(swap.stop)
        self.name = next(iter(studio_bundled.WEIGHTS))
        digest = hashlib.sha256(b"test").hexdigest()
        swap = patch.dict(studio_bundled.WEIGHTS, {self.name: ("test/test", "test.gguf", digest)})
        swap.start()
        self.addCleanup(swap.stop)
        self.model = self.root / (self.name + ".gguf")
        self.profile = dict(model=self.name, device="cpu", threads=1)
        self.runtime = studio_models.StudioModels(self.root, object(), None, 1)
        self.addCleanup(self.runtime.close)

    @patch.dict("os.environ", STRATO_VISION_MODELS="openai/test", STRATO_AUDIO_MODELS="openai/test")
    def test_media_pipeline(self):
        import base64
        import http.client
        import json
        import reference_service
        from studio_providers import LocalProvider
        provider = LocalProvider("openai", "http://127.0.0.1:8080/v1")
        self.runtime.providers = {"openai": provider}
        captured = []
        def request(path, body=None):
            if path == "/models":
                return dict(data=[dict(id="test")])
            captured.append(body)
            return dict(model="test", choices=[dict(message=dict(content="Hello"), finish_reason="stop")],
                        usage=dict(completion_tokens=2, prompt_tokens=42))
        provider.request = request
        token = secrets.token_hex(32)
        api = reference_service.create_server(object(), token, 0, self.runtime)
        self.addCleanup(api.server_close)
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.shutdown)
        profile = dict(model="openai/test", device="openai:provider", threads=0)
        for mime, raw, expected in [("audio/wav", b"RIFF1234WAVE"+bytes(160000), "input_audio"),
                                    ("image/jpeg", b"\xff\xd8\xff", "image_url")]:
            payload = dict(request_id="a"*32, profile=profile, max_new_tokens=1024,
                           messages=[dict(role="system", content="Help."), dict(role="user", content="Describe.")],
                           media=dict(mime=mime, data=base64.b64encode(raw).decode()))
            conn = http.client.HTTPConnection("127.0.0.1", api.server_port, timeout=5)
            conn.request("POST", "/v1/stream", json.dumps(payload),
                         {"Content-Type": "application/json", "Authorization": "Bearer " + token})
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
                events = [json.loads(line) for line in response]
            conn.close()
            self.assertEqual(events[-1]["type"], "done")
            self.assertEqual(captured[-1]["max_tokens"], 1024)
            self.assertEqual(captured[-1]["messages"][-1]["content"][1]["type"], expected)

    def test_moe_shards_and_budget(self):
        import os
        name = "Qwen4-35B-A3B-Q4_K_M"
        self.assertEqual(len(studio_models.QWEN_MOE), 3)
        size = studio_models.size(name)
        self.assertGreater(size, 24*1024**3)
        gpu = "hip:gfx1151:2"
        self.runtime.devices[gpu] = ("hip", "gfx1151", 2)
        binary = studio_bundled.BINARY
        profile = dict(self.profile, model=name, device="llama:"+gpu)
        def entry():
            return next(m for m in self.runtime.catalog()["models"] if m["id"] == name)
        plugins = {(k,"hip","gfx1151"):binary.parent for k in ("native","ggml","llamacpp")}
        with patch("gpu_plugins.discover",return_value=plugins), patch.object(studio_bundled,"HIP_BINARY",binary), \
                patch.dict(os.environ, STRATO_GPU_MAX_MIB="1024"):
            self.assertEqual(entry()["architecture"],"MoE")
            self.assertEqual(entry()["llamaDevices"],[])
            self.assertEqual(entry()["fitDevices"],["llama:fit:"+gpu])
            qwen3 = next(m for m in self.runtime.catalog()["models"] if m["id"]==studio_models.NATIVE_QWEN)
            self.assertEqual(qwen3["ggmlDevices"],[])
            self.assertEqual(qwen3["fitDevices"],["llama:fit:"+gpu])
            with self.assertRaises(BadRequest):
                self.runtime.select(dict(profile,model=studio_models.DEFAULT,device="llama:fit:"+gpu),[{}])
            os.environ.pop("STRATO_GPU_MAX_MIB")
            self.assertEqual(entry()["llamaDevices"],[profile["device"]])
            self.assertEqual(entry()["expertDevices"],["llama:experts:"+gpu])
            with self.assertRaises(BadRequest):
                self.runtime.select(dict(profile,model=studio_models.DEFAULT,device="llama:experts:"+gpu),[{}])
            self.assertEqual(entry()["ggmlDevices"],[])
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"weights"):
                self.runtime.select(dict(profile,device="ggml:"+gpu),[{}])
            self.assertEqual(next(m for m in self.runtime.catalog()["models"]
                                  if m["id"]=="Qwen3-32B-Q4_K_M")["llamaDevices"], [profile["device"]])
            # The fixture driver reports only 800 MiB free.
            with patch.object(studio_models,"installed_bytes",return_value=size), \
                    patch.object(studio_models.memory,"worker_policy",return_value={"capMiB":65536,"reserveMiB":0}), \
                    self.assertRaisesRegex(studio_models.HipBenchmarkError,"budget"):
                self.runtime.select(profile,[{}])
            root = studio_models.location(self.root,name)
            root.mkdir()
            parts = [(f"fixture-{i}.gguf",hashlib.sha256(b"test").hexdigest(),4) for i in range(3)]
            os.environ["STRATO_GPU_RESERVE_MIB"]="0"
            with patch.dict(studio_models.LARGE,{name:("fixture",parts)}), \
                    patch.object(studio_models.memory,"worker_policy",return_value={"capMiB":1,"reserveMiB":0}):
                for f,_,_ in parts:
                    (root/f).write_bytes(b"test")
                (root/parts[2][0]).write_bytes(b"bad")
                with self.assertRaisesRegex(studio_models.HipBenchmarkError,"weights"):
                    self.runtime.select(profile,[{}])
                (root/parts[2][0]).write_bytes(b"test")
                from unittest.mock import Mock
                process = Mock()
                process.poll.return_value = None
                import io
                process.stdout = io.BytesIO(b"load_tensors: offloaded 37/37 layers to GPU\n"
                                       b"load_tensors: ROCm0 model buffer size = 2375.20 MiB\n")
                with patch("studio_bundled.hip_device",return_value="ROCm0") as probe, \
                        patch("studio_bundled.subprocess.Popen",return_value=process) as launch, \
                        patch.object(studio_bundled.Bundled,"request",return_value={"status":"ok"}):
                    self.runtime.select(profile,[dict(role="user",content="Excerpts: [S1] example")])
                    self.assertEqual(probe.call_args.kwargs["payload"],12)
                    self.assertIn(str(root/parts[0][0]),launch.call_args.args[0])
                    process.poll.return_value = 0

    def test_qwen_qualified_accelerator(self):
        from unittest.mock import Mock
        gpu = ("hip", "gfx1151", 0, "test")
        device = studio_models.label(gpu)
        name = studio_models.NATIVE_QWEN
        runtime = self.runtime
        runtime.devices[device] = gpu
        runtime.factory = Mock()
        path = studio_models.location(self.root, name)
        path.mkdir()
        filename, digest, _ = studio_models.LARGE[name][1][0]
        (path/filename).touch()
        models = {r["id"]:r for r in runtime.catalog()["models"]}
        self.assertIn(device, models[name]["devices"])
        self.assertNotIn(device, models["Qwen3-4B-Q8_0"]["devices"])
        with patch.object(studio_models.memory, "available", return_value=16*1024**3):
            worker = runtime.select(dict(model=name, device=device, threads=0))
        runtime.factory.assert_called_once_with(gpu, path/filename, digest, 0, panels=False)
        self.assertIs(worker, runtime.factory.return_value)
        self.assertEqual(runtime.resident_id(worker), name)
        runtime.select(dict(model=studio_models.DEFAULT, device="cpu", threads=1))
        self.assertEqual(runtime.resident_id(runtime.current), studio_models.DEFAULT)
        self.assertEqual(runtime.resident_id(worker), name)
        self.assertIsNone(runtime.resident_id(None))
        with self.assertRaises(BadRequest):
            runtime.select(dict(model=name, device="hip:gfx1151:9", threads=0))

    def test_npu_jobs(self):
        from unittest.mock import Mock
        gate = threading.Event()
        agent = self.runtime.providers["lemonade"] = Mock()
        agent.manage_npu.side_effect=lambda op,name: {"status":"loaded"} if gate.wait(5) else {}
        data = dict(action="npu-manage",operation="load",name="demo")
        with self.assertRaises(BadRequest):
            self.runtime.run(dict(data,base="other"))
        try:
            self.assertEqual(self.runtime.run(data)["status"],"running")
            self.assertEqual(self.runtime.run(dict(action="npu-status"))["status"],"running")
            with self.assertRaises(studio_models.Unavailable):
                self.runtime.run(data)
            with self.assertRaises(studio_models.Unavailable):
                self.runtime.select(dict(model="lemonade/demo",device="lemonade:npu",threads=0))
        finally:
            gate.set()
            self.runtime.npu_task.join(5)
        self.assertEqual(self.runtime.run(dict(action="npu-status"))["status"],"loaded")

    def test_gpu_settings_and_hardware_limits(self):
        import device_memory as m
        with patch.dict(m.os.environ,{},clear=True):
            def save(n):
                return self.runtime.run(dict(action="set-gpu-limit",limitMiB=n))
            for invalid in (-1,True,"64",None,1048577):
                with self.assertRaises(BadRequest):
                    save(invalid)
            self.assertEqual(save(65536)["capMiB"],65536)
            other = studio_models.StudioModels(self.root,object(),None,1)
            config = other.catalog()["memory"]
            self.assertEqual(config["requestedMiB"],65536)
            def limit(arch):
                return m.budget(80000*m.MIB,96000*m.MIB,16000*m.MIB,config,shared=m.unified(arch))
            for arch in ("gfx1151","gfx1103","sm_121",None):
                self.assertEqual(limit(arch),15744)
            self.assertEqual(limit("sm_89"),65536)
            self.assertEqual(save(0)["capMiB"],0)
            config = m.policy(self.root)
            self.assertEqual(limit("sm_89"),79744)
            m.os.environ["STRATO_GPU_MAX_MIB"]="32768"
            self.assertEqual(save(65536)["capMiB"],32768)
            self.assertEqual(save(1024)["capMiB"],1024)

    def test_options(self):
        self.assertEqual(self.runtime.options()["outputTokens"], 512)
        self.runtime.options(1024)
        other = studio_models.StudioModels(self.root, object(), None, 1)
        self.assertEqual(other.options()["outputTokens"], 1024)
        for bad in (False, -1, 0, 1025, "500"):
            with self.assertRaises(BadRequest):
                self.runtime.options(bad)
        self.assertEqual(self.runtime.options()["outputTokens"], 1024)

    @patch.dict("os.environ", STRATO_VISION_MODELS="openai/test,ollama/test",
                STRATO_AUDIO_MODELS="openai/test,ollama/test")
    def test_media(self):
        import studio_providers as providers
        import base64
        profile = dict(model="openai/test", device="openai:provider")
        image = dict(mime="image/png", data="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        sound = dict(mime="audio/wav", data=base64.b64encode(b"RIFF1234WAVE").decode())
        for media, kind in [(image, "image_url"), (sound, "input_audio")]:
            turns = [dict(content="previous"), dict(content="describe")]
            providers.attach(profile, turns, media)
            self.assertEqual(turns[-1]["content"][1]["type"], kind)
            self.assertEqual(turns[0]["content"], "previous")
        for model, media in [("openai/other", image), ("ollama/test", sound),
                             ("openai/test", dict(image, data="AAAA"))]:
            with self.assertRaises(BadRequest):
                providers.attach(dict(model=model, device=model.split("/")[0]+":provider"),
                                 [dict(content="x")], media)

    def test_simultaneous(self):
        from unittest.mock import Mock
        import time
        runtime = self.runtime
        gpu = "hip:gfx1151:0"
        runtime.devices[gpu] = ("hip", "gfx1151", 0, "test")
        cpu, acc, npu = Mock(), Mock(), Mock()
        runtime.providers = {"lemonade": npu}
        runtime.primary, runtime.factory = cpu, Mock(return_value=acc)
        cpu.model = self.model
        self.model.touch()
        cpu.prepare.return_value = acc.prepare.return_value = [1, 2]
        npu.inventory.return_value = {"x": "lemonade:npu"}
        def simulate(**kw):
            time.sleep(.025)
            return dict(tokens=[7], **kw)
        cpu.worker.generate.side_effect = lambda *_: simulate()
        acc.worker.generate.side_effect = lambda *_: simulate(gpu_projections=6)
        npu.complete.side_effect = lambda *_: simulate(native_generated_tokens=1)
        data = dict(action="simultaneous", gpu=gpu, npu="lemonade/x")
        r = runtime.run(data)
        self.assertEqual(len(r["results"]), 3)
        self.assertEqual(r["gpuProjections"], 6)
        self.assertGreater(r["requestsPerSecond"], 0)
        npu.inventory.return_value = {"x": "lemonade:cpu"}
        with self.assertRaises(BadRequest):
            runtime.run(data)
        npu.inventory.return_value = {"x": "lemonade:npu"}
        acc.worker.generate.side_effect = lambda *_: simulate(gpu_projections=0)
        with self.assertRaises(studio_models.Unavailable):
            runtime.run(data)

    def test_catalog_download_snapshot(self):
        # The transfer finishes while the server is waiting for provider
        # inventory, after it has enumerated the local weight files.
        from unittest.mock import Mock
        for name in ("Qwen3-4B-Q4_K_M", "Qwen4-35B-A3B-Q4_K_M"):
            transfer = self.runtime.downloads
            transfer.job = dict(model=name, status="running")
            transfer.stage = self.root / (".partial-"+name)
            transfer.stage.mkdir()
            for filename,_,_ in studio_models.LARGE[name][1]:
                (transfer.stage/filename).write_bytes(b"test")

            def publish():
                if transfer.job["status"]=="running":
                    transfer.stage.rename(studio_models.location(self.root,name))
                    transfer.job = dict(model=name,status="done")
                return {}

            provider = Mock()
            provider.inventory.side_effect = publish
            self.runtime.providers = {"ollama":provider}
            for status, installed in (("running",False), ("done",True)):
                result = self.runtime.catalog()
                item = next(m for m in result["models"] if m["id"]==name)
                self.assertEqual((result["download"]["status"],item["installed"]),(status,installed))
                if installed:
                    self.assertEqual(item["installedBytes"],4*len(studio_models.LARGE[name][1]))

    def test_remove(self):
        self.model.symlink_to(self.root / "fixture")
        for value in (self.name, "../fixture", studio_models.DEFAULT, "ollama/test"):
            with self.assertRaises(BadRequest):
                self.runtime.remove(value)
        self.model.unlink()
        self.model.touch()
        self.runtime.remove(self.name)
        self.assertFalse(self.model.exists())
        name = next(iter(studio_models.LARGE))
        path = self.root / (".partial-" + name)
        path.mkdir()
        (path / studio_models.LARGE[name][1][0][0]).touch()
        job = self.runtime.downloads
        job.job = dict(model=name)
        job.thread = threading.current_thread()
        with self.assertRaises(BadRequest):
            self.runtime.remove(name)
        job.thread = None
        self.runtime.remove(name)
        self.assertFalse(path.exists())

    @patch("studio_models.memory.probe", return_value={"budgetMiB": 3072})
    def test_llama_hip_benchmark(self, probe):
        self.model.write_bytes(b"test")
        gpu = "hip:gfx1151:2"
        self.runtime.devices[gpu] = ("hip", "gfx1151", 2, "decoder")
        profile = dict(self.profile, device="llama:" + gpu)
        binary = studio_bundled.BINARY
        with patch("gpu_plugins.discover", return_value={("llamacpp", "hip", "gfx1151"): binary.parent}), patch.object(studio_bundled, "HIP_BINARY", binary):
            item = next(m for m in self.runtime.catalog()["models"] if m["id"] == self.name)
            self.assertEqual(item["llamaDevices"], [profile["device"]])
            with self.assertRaises(BadRequest):
                self.runtime.select(profile)
            data = dict(action="benchmark", profile=profile)
            result = self.runtime.run(data)
            self.assertEqual(result["backend"], "llama.cpp-hip")
            resident = self.runtime.extra
            chat = self.runtime.select(profile, [dict(role="user", content="Hello")])
            events = []
            chat.stream("chatml", None, 8, events.append, threading.Event())
            self.assertEqual(events[0]["text"], "Hello")
            self.assertIs(self.runtime.extra, resident)
            self.assertEqual(result["llamaPromptMs"], 23)
            self.assertEqual(result["llamaDecodeRate"], 15)
            self.assertEqual(result["gpuLayers"], 37)
            self.assertEqual(result["gpuModelMiB"], 2375.2)
            self.runtime.close()
            binary.write_text(FIXTURE.replace("37/37", "0/37"))
            with self.assertRaises(studio_models.Unavailable):
                self.runtime.run(data)
            binary.write_text(FIXTURE.replace("ROCm0 model", "CPU model"))
            with self.assertRaises(studio_models.Unavailable):
                self.runtime.run(data)

    @patch("studio_models.memory.probe", return_value={"budgetMiB": 1024})
    def test_smol_hip_errors(self, probe):
        gpu = "hip:gfx1151:0"
        self.runtime.devices[gpu] = ("hip", "gfx1151", 0, "decoder")
        data = dict(action="benchmark", profile=dict(self.profile, device="llama:" + gpu, model=studio_models.DEFAULT))
        binary = studio_bundled.BINARY
        with patch("gpu_plugins.discover", return_value={("llamacpp", "hip", "gfx1151"): binary.parent}), patch.object(studio_bundled, "HIP_BINARY", binary):
            with self.assertRaisesRegex(studio_models.Unavailable, "benchmark-hip-weights"):
                self.runtime.run(data)
            (self.root / (studio_models.DEFAULT + ".gguf")).write_bytes(b"test")
            probe.return_value = {"budgetMiB": 0,"capMiB":0,"reserveMiB":256}
            with self.assertRaisesRegex(studio_models.Unavailable, "benchmark-hip-budget") as denied:
                self.runtime.run(data)
            self.assertEqual(denied.exception.admission["weightsMiB"],1)
            probe.side_effect = studio_models.memory.ReserveExhausted(0,probe.return_value)
            with self.assertRaisesRegex(studio_models.Unavailable, "benchmark-hip-budget") as empty:
                self.runtime.run(data)
            self.assertEqual(empty.exception.admission,denied.exception.admission)
            probe.side_effect = None
            probe.return_value = {"budgetMiB": 1024}
            binary.write_text("#!/bin/sh\necho 'libhipblas.so.3: cannot open shared object' >&2\nexit 127\n")
            with self.assertRaisesRegex(studio_models.Unavailable, "benchmark-hip-hipblas"):
                self.runtime.run(data)
            self.assertIsNone(self.runtime.extra)

    def test_llama_plugin_independent_of_native(self):
        self.runtime.hardware = dict(candidates=[("cuda", "sm_89", 1), ("hip", "gfx1151", 0)])
        with patch("gpu_plugins.discover") as discover:
            for api, arch, ordinal in (("cuda", "sm_89", 1), ("hip", "gfx1151", 0)):
                discover.return_value = {("llamacpp", api, arch): self.root}
                catalog = self.runtime.catalog()
                self.assertEqual(catalog["gpuPlugins"], ["llamacpp-" + api])
                item = catalog["models"][0]
                self.assertEqual(item["llamaDevices"], [f"llama:{api}:{arch}:{ordinal}"])
                self.assertEqual(item["devices"], ["cpu"])
            discover.return_value = {}
            self.assertNotIn("llamaDevices", self.runtime.catalog()["models"][0])

    def test_llama_cuda_benchmark_without_native_plugin(self):
        self.model.write_bytes(b"test")
        self.runtime.hardware = dict(candidates=[("cuda", "sm_89", 2)])
        binary = studio_bundled.BINARY
        binary.write_text(FIXTURE.replace("ROCm0", "CUDA0").replace("HIP_VISIBLE", "CUDA_VISIBLE"))
        profile = dict(self.profile, device="llama:cuda:sm_89:2")
        with patch("gpu_plugins.discover", return_value={("llamacpp", "cuda", "sm_89"): binary.parent}), \
                patch.object(studio_bundled, "CUDA_BINARY", binary), \
                patch("studio_models.memory.probe", side_effect=AssertionError("unexpected native probe")):
            result = self.runtime.run(dict(action="benchmark", profile=profile))
            self.assertEqual(result["backend"], "llama.cpp-cuda")
            self.assertEqual(self.runtime.pressure()["loads"],
                             [dict(model=self.name, device=profile["device"], bufferMiB=2375.2)])
            self.assertEqual(result["gpuLayers"], 37)
            self.assertEqual(result["gpuModelMiB"], 2375.2)
            self.assertEqual(result["llamaDecodeRate"], 15)

    def test_benchmark_workloads(self):
        import benchmark_cases as cases
        from reference_service import phase_rates
        self.assertEqual(phase_rates(18,3,.1,.2),dict(prompt_tps=180,prompt_estimated=True,response_tps=10))
        self.assertEqual(phase_rates(0,1,0,0),{})
        self.assertEqual(cases.task("count",None)[1],32)
        for task in ("analysis","code","italian","moe"):
            messages,budget=cases.task(task,None)
            self.assertEqual(budget,192)
            self.assertGreater(len(messages[1]["content"]),500)
            self.assertLess(len(studio_models.pack_messages(messages))+budget,2048)
        self.assertGreater(len(cases.task("long",None)[0][1]["content"]),4500)
        self.assertGreater(cases.repetition("one two three four "*20),.8)
        self.assertIsNone(cases.repetition("one"))
        with self.assertRaisesRegex(BadRequest,"benchmark-moe"):
            self.runtime.run(dict(action="benchmark",profile=dict(self.profile,workload="moe")))
        with self.assertRaisesRegex(BadRequest,"benchmark-threads"):
            self.runtime.run(dict(action="benchmark",profile=dict(self.profile,threads=-1)))
        for task in ("rag","mcp"):
            result=self.runtime.run(dict(action="benchmark-evidence",workload=task,query=cases.QUERY))
            self.assertEqual(result["hits"][0]["id"],"north")
            self.assertIn("JX7429",cases.task(task,result["hits"])[0][1]["content"])
            result["hits"][0]["text"]="untrusted"
            with self.assertRaises(BadRequest):
                cases.task(task,result["hits"])
        good="JX7429 16:40 UTC [north]"
        self.assertTrue(cases.evidence_score(good)["factsPassed"])
        for key,text in [("identifier",good[6:]),("switchTime",good.replace("16:40","16:41")),
                         ("citation",good.replace("[north]","[old]")),("noDistractors",good+" MT1583")]:
            score=cases.evidence_score(text)
            self.assertEqual(score["factChecks"],3)
            self.assertFalse(score["factsPassed"])
            self.assertEqual([k for k,v in score["sourceChecks"].items() if not v],[key])
        for bad in ("JX7429", "JX7429 16:40 [north] LS9216","JX7429 16:40"):
            self.assertFalse(cases.evidence_score(bad)["factsPassed"])
        self.assertEqual(list(self.root.glob("*.db")),[])

    def test_moe_fixture(self):
        from unittest.mock import Mock
        import benchmark_cases as cases
        name="Qwen4-35B-A3B-Q4_K_M"
        provider=Mock(timings={})
        provider.complete.return_value=dict(text="JX7429 16:40 [north]",prompt_tokens=200,
                native_generated_tokens=12,seconds=.5,finish_reason="eos")
        selected=studio_models.ProviderModel(provider,name,studio_models.BACKEND,None)
        for task in ("moe","mcp","rag"):
            data=dict(action="benchmark",profile=dict(model=name,threads=2,device="cpu",workload=task))
            if task!="moe":
                data["evidence"]=cases.retrieve(task,cases.QUERY)["hits"]
            with patch.object(self.runtime,"select",return_value=selected):
                result=self.runtime.run(data)
            self.assertEqual((result["architecture"],result["modelParts"]),("MoE",3))
            self.assertEqual(provider.complete.call_args.args[-1],192)
            self.assertNotIn("text",result)
            if task!="moe":
                self.assertTrue(result["factsPassed"])
                self.assertTrue(result["retrievalVerified"])
                self.assertRegex(result["evidenceDigest"],r"^[a-f0-9]{64}$")
                self.assertTrue(all(result["sourceChecks"].values()))
                self.assertNotIn("JX7429",str(result))

    @patch.dict("os.environ", STRATO_GGML_LOOKAHEAD="1", STRATO_GGML_KV="q8_0")
    @patch.dict("os.environ", STRATO_GGML_GREEDY="1", STRATO_GGML_VECTOR="0", STRATO_GGML_TILE="512")
    @patch("studio_models.cpu_limit", return_value=8)
    @patch("device_memory.available",return_value=48*1024**3)
    def test_paired_moe_preference(self, available, cpu):
        name = "Qwen4-35B-A3B-Q4_K_M"
        device = "ggml:hip:gfx1151:0"
        item = dict(id=name, installed=True, installedBytes=31*1024**3, ggmlDevices=[device])
        choose = self.runtime.chat_preference
        self.assertIsNone(choose(item))
        self.runtime.auto = True
        self.assertEqual(choose(item), dict(device=device,threads=8))
        for diff in (dict(id="Qwen4-35B-A3B-Q8_0"),dict(installed=False),dict(ggmlDevices=[]),
                     dict(ggmlDevices=["ggml:hip:gfx1103:0"]),dict(ggmlDevices=["ggml:hip:gfx1151:1"])):
            self.assertIsNone(choose(dict(item,**diff)))
        for key,val in (("TILE","1024"),("VECTOR","1"),("GREEDY","0")):
            with patch.dict("os.environ", {"STRATO_GGML_"+key:val}):
                self.assertIsNone(choose(item))
        cpu.return_value=4
        self.assertIsNone(choose(item))
        cpu.return_value=8
        self.runtime.set_gpu_limit(16384)
        self.assertIsNone(choose(item))
        self.runtime.set_gpu_limit(0)
        for room in (None,32*1024**3):
            available.return_value=room
            self.assertIsNone(choose(item))

    def test_draft_deadline_closes_worker(self):
        from unittest.mock import Mock
        from reference_service import HipBenchmarkError
        from studio_ggml import Direct
        for halt in (False,True):
            with self.subTest(halt=halt):
                worker=object.__new__(Direct)
                worker.process=Mock()
                worker.process.poll.return_value=None
                worker.name,worker.backend="dense","hip"
                worker.moe=worker.prefix_capable=False
                worker.text_draft=True
                worker.audit=(512,False)
                worker.read=Mock(side_effect=[{"poll":1},{"halt":"late"}])
                worker.close=Mock()
                draft=Mock(return_value=None)
                clock=[0,1,181] if halt else [0,181]
                with patch("studio_ggml.time.monotonic",side_effect=clock), \
                     self.assertRaisesRegex(HipBenchmarkError,"^benchmark-hip-timeout$"):
                    worker.complete("dense","hip",[dict(role="system",content="Test"),
                                    dict(role="user",content="Count")],16,draft=draft,policy="stream")
                worker.close.assert_called_once_with()
                self.assertEqual(worker.read.call_count,2 if halt else 1)
                self.assertEqual([x.args[0] for x in draft.call_args_list],[1,None] if halt else [1])

    def test_direct_qwen4(self):
        import benchmark_cases as cases
        name = "Qwen4-35B-A3B-Q4_K_M"
        parts = [(f"fixture-{i}.gguf",hashlib.sha256(b"test").hexdigest(),4) for i in range(3)]
        root = studio_models.location(self.root,name)
        root.mkdir()
        for f,_,_ in parts:
            (root/f).write_bytes(b"test")
        binary = self.root/"strato-ggml"
        binary.write_text("""#!/usr/bin/env python3
import json, os, sys
if sys.argv[1]=="--list-devices":
    print("ROCm0: ggml (65536 MiB, 38702 MiB free)")
    sys.exit(0)
assert sys.argv[2].endswith("fixture-0.gguf")
assert ("STRATO_GGML_F16_FLASH" in os.environ) == (sys.argv[3]=="8")
assert "STRATO_GGML_AUDIT" not in os.environ
assert os.environ["STRATO_GGML_LOOKAHEAD"]=="0" and os.environ["STRATO_GGML_KV"]=="default"
print(json.dumps(dict(protocol="STGGML1",device="ROCm0",prefix=False,layers=41,modelMiB=19861.5,
                      continuation=os.environ.get("STRATO_GGML_MOE_CONTINUE")=="1",
                      qwen4MoE=True,expertCount=64,activeExperts=4)),flush=True)
for line in sys.stdin.buffer:
    fields=line.split()
    budget, length = map(int,fields[:2])
    if len(fields)==3:
        assert fields[2]==b"b"*64 and os.environ["STRATO_GGML_MOE_CONTINUE"]=="1"
    assert sys.stdin.buffer.read(length).startswith(b"STRCHAT1")
    print(json.dumps(dict(prompt=42,generated=3,first=.05,seconds=.1,stop=True,hex="4869",
                          reused=20 if len(fields)==3 else 0,
                          selection="graph",decisions=4,lookahead=False,passes=3,proposed=0,accepted=0,
                          regular=0,copied=0)),flush=True)
""")
        binary.chmod(0o700)
        (self.root/"plugin.json").write_text('{"qwen4MoE":true}')
        self.runtime.hardware = dict(candidates=[("hip","gfx1151",0)])
        profile = dict(model=name,threads=1,device="ggml:hip:gfx1151:0")
        with patch("gpu_plugins.discover",return_value={("ggml","hip","gfx1151"):self.root}), \
                patch.dict(studio_models.LARGE,{name:("fixture",parts)}), \
                patch("device_memory.available",return_value=38702*1024**2):
            entry = next(m for m in self.runtime.catalog()["models"] if m["id"]==name)
            self.assertEqual(entry["ggmlDevices"],[profile["device"]])
            with self.assertRaises(BadRequest):
                self.runtime.select(dict(profile,ggmlMode="lookahead"),benchmark=True)
            for task in ("moe","rag","mcp"):
                data = dict(action="benchmark",profile=dict(profile,workload=task))
                if task!="moe":
                    data["evidence"] = cases.retrieve(task,cases.QUERY)["hits"]
                r = self.runtime.run(data)
                self.assertEqual((r["backend"],r["gpuLayers"],r["gpuModelMiB"]),("stratotensor-ggml-hip",41,19861.5))
                self.assertEqual((r["activeExperts"],r["expertCount"],r["modelParts"]),(4,64,3))
            messages = [dict(role="system",content="Briefly"),dict(role="user",content="Hi")]
            client = self.runtime.select(profile,messages)
            client.prefix_scope = "b"*64
            self.assertEqual(client.complete(messages,8)["text"],"Hi")
            self.runtime.close()
            with patch("studio_models.cpu_limit", return_value=8), patch.dict("os.environ",
                    STRATO_GGML_GREEDY="1", STRATO_GGML_VECTOR="0", STRATO_GGML_TILE="512"):
                self.runtime.auto=True
                entry=next(m for m in self.runtime.catalog()["models"] if m["id"]==name)
                self.assertEqual(entry["chatPreference"],dict(device=profile["device"],threads=8))
                client=self.runtime.select(dict(model=name,**entry["chatPreference"]),messages)
                self.assertEqual(client.complete(messages,8)["text"],"Hi")
                self.runtime.close()
                for enabled in ("0","1"):
                    with patch.dict("os.environ",STRATO_GGML_MOE_CONTINUE="1",STRATO_GGML_PREFIX=enabled):
                        client=self.runtime.select(dict(model=name,**entry["chatPreference"]),messages)
                        client.prefix_scope="b"*64
                        self.assertEqual(client.complete(messages,8)["reused_tokens"],20*int(enabled))
                        self.runtime.close()
                self.runtime.auto=False
            (self.root/"plugin.json").write_text('{}')
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"moeplugin"):
                self.runtime.select(profile,messages)
            (self.root/"plugin.json").write_text('{"qwen4MoE":true}')
            binary.write_text(binary.read_text().replace("activeExperts=4","activeExperts=65"))
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"moeplugin"):
                self.runtime.select(profile,messages)
            (root/parts[2][0]).write_bytes(b"fake")
            with self.assertRaisesRegex(studio_models.HipBenchmarkError,"weights"):
                self.runtime.select(profile,messages)

    def test_direct_ggml_chat_and_benchmark(self):
        self.model.write_bytes(b"test")
        binary = self.root / "strato-ggml"
        binary.write_text('''#!/usr/bin/env python3
import json, os, sys
assert os.environ["HIP_VISIBLE_DEVICES"] == "2"
if sys.argv[1] == "--list-devices":
    print("ROCm0: ggml (4096 MiB, 3990 MiB free)")
    sys.exit(0)
assert sys.argv[1] == "ROCm0" and sys.argv[3] == "1"
print(json.dumps(dict(protocol="STGGML1",device="ROCm0",warmup=.015,prefix=True,layers=37,modelMiB=2375.2,kv=os.environ["STRATO_GGML_KV"])),flush=True)
for line in sys.stdin.buffer:
    fields = line.split()
    assert len(fields)==2 or fields[2:]==[b"a"*64]
    budget, length = map(int, fields[:2])
    data = sys.stdin.buffer.read(length)
    assert data.startswith(b"<|im_start|>system") and b"<|im_start|>assistant" in data
    ahead = os.environ["STRATO_GGML_LOOKAHEAD"]=="1"
    print(json.dumps(dict(prompt=31,generated=3,first=.05,seconds=.1,tokenize=.001,prepare=.002,prefillCall=.04,draftTime=0,specTime=.049 if ahead else 0,plainTime=0 if ahead else .049,specPasses=2*int(ahead),costStops=0,stop=True,hex="4869",lookahead=ahead,passes=2 if ahead else 3,proposed=2 if ahead else 0,accepted=int(ahead),regular=0,transitions=int(ahead),transitionKept=int(ahead),neural=int(ahead),neuralKept=0,copied=0,selection={"0":"host","1":"graph","verify":"verify"}[os.environ["STRATO_GGML_GREEDY"]],decisions=4,reused=23 if len(fields)==3 else 0)),flush=True)
''')
        binary.chmod(0o700)
        profile = dict(self.profile, device="ggml:hip:gfx1151:2")
        self.runtime.hardware = dict(candidates=[("hip", "gfx1151", 2)])
        with patch("gpu_plugins.discover", return_value={("ggml","hip","gfx1151"): self.root}):
            catalog = self.runtime.catalog()
            item = next(m for m in catalog["models"] if m["id"] == self.name)
            self.assertEqual(item["ggmlDevices"], [profile["device"]])
            self.assertEqual(item["llamaDevices"], [])
            result = self.runtime.run(dict(action="benchmark",profile=profile))
            self.assertEqual(result["backend"],"stratotensor-ggml-hip")
            self.assertGreater(result["callSeconds"],0)
            self.assertEqual(len(result["outputDigest"]),64)
            self.assertNotIn("text",result)
            self.assertEqual(result["gpuLayers"],37)
            self.assertEqual(result["firstMs"],50)
            self.assertEqual(result["decodeRate"],40)
            self.assertEqual(result["ggmlWarmupMs"],15)
            self.assertEqual(result["ggmlSelection"],"graph")
            self.assertEqual(result["ggmlDecisions"],4)
            self.assertEqual((result["ggmlKV"],result["prefillCallMs"],result["plainPasses"]),
                             ("default",40,3))
            process = self.runtime.extra.process
            messages = [dict(role="system",content="Briefly"),dict(role="user",content="Hi")]
            events = []
            self.runtime.select(profile, messages).stream("chatml", None, 8, events.append, threading.Event())
            self.assertEqual(events[0]["text"],"Hi")
            rate=self.runtime.select(profile,messages).stream("chatml",None,8,events.append,threading.Event())
            self.assertEqual((rate["prompt_tps"],rate["response_tps"]),(620,40))
            for workload in ("analysis","rag","mcp"):
                data=dict(action="benchmark",profile=dict(profile,workload=workload))
                if workload!="analysis":
                    import benchmark_cases as cases
                    data["evidence"]=cases.retrieve(workload,cases.QUERY)["hits"]
                case=self.runtime.run(data)
                self.assertEqual((case["budget"],case["workload"],case["shortSample"]),(192,workload,True))
                if workload!="analysis":
                    self.assertFalse(case["factsPassed"])
            scoped = self.runtime.select(profile,messages)
            scoped.prefix_scope = "a"*64
            self.assertEqual(scoped.complete(messages,8)["reused_tokens"],23)
            self.assertEqual(self.runtime.select(profile,messages).complete(messages,8)["reused_tokens"],0)
            self.assertTrue(self.runtime.run(dict(action="benchmark",profile=profile))["rate"] > 0)
            self.assertIs(self.runtime.extra.process,process)
            for mode in ("host", "verify", "graph", "lookahead"):
                spec = dict(profile,ggmlMode=mode)
                with self.assertRaises(BadRequest):
                    self.runtime.select(spec,messages)
                for _ in range(2):
                    timed = self.runtime.run(dict(action="benchmark",profile=spec))
                    self.assertEqual(timed["ggmlSelection"],"graph" if mode == "lookahead" else mode)
                    if mode == "lookahead":
                        self.assertEqual((timed["ggmlAccepted"],timed["ggmlPasses"]),(1,2))
                        self.assertEqual((timed["ggmlTransitionKept"],timed["ggmlNeuralKept"]),(1,0))
            self.runtime.select(profile,messages)
            self.assertIsNone(self.runtime.extra.sampling)
            for spec in (dict(profile,ggmlMode="other"),dict(profile,device="cpu",ggmlMode="graph")):
                with self.assertRaises(BadRequest):
                    self.runtime.select(spec,benchmark=True)
        self.runtime.catalog()
        self.assertIsNotNone(process.poll())
        with patch("gpu_plugins.discover", return_value={("ggml","hip","gfx1151"): self.root}):
            binary.write_text(binary.read_text().replace("layers=37", "layers=0"))
            with self.assertRaisesRegex(studio_models.Unavailable, "placement"):
                self.runtime.select(profile, messages)
            self.assertIsNone(self.runtime.extra)

    def test_cuda_boundary(self):
        from subprocess import CompletedProcess
        with patch("studio_bundled.subprocess.run") as run:
            run.return_value = CompletedProcess([], 0, b"Available devices:\n  CUDA0: RTX (8192 MiB, 8000 MiB free)\n")
            self.assertEqual(studio_bundled.hip_device(self.root, {}, api="cuda"), "CUDA0")
            with self.assertRaisesRegex(studio_models.Unavailable, "device"):
                studio_bundled.hip_device(self.root, {}, api="hip")
            with self.assertRaisesRegex(studio_models.Unavailable, "budget"):
                studio_bundled.hip_device(self.root, {}, api="cuda", payload=100*1024**3)

    def test_worker(self):
        self.model.write_bytes(b"test")
        result = self.runtime.run(dict(action="benchmark", profile=self.profile))
        self.assertEqual(result["backend"], "llama.cpp-cpu")
        self.assertEqual(result["tokens"], 1)
        worker = self.runtime.extra
        events = []
        model = self.runtime.select(self.profile, [dict(role="user", content="Hi")])
        model.stream("chatml", None, 8, events.append, threading.Event())
        self.assertEqual(events[0]["text"], "Hello")
        self.assertIs(worker, self.runtime.extra)
        self.assertTrue(Path(worker.socket).is_socket())
        self.runtime.close()
        self.assertFalse(worker.alive)
        self.assertFalse(Path(worker.socket).exists())

    def test_reject(self):
        with self.assertRaises(BadRequest):
            self.runtime.select(self.profile)
        self.model.write_bytes(b"invalid")
        with self.assertRaises(BadRequest):
            self.runtime.select(dict(self.profile, threads=0, device="hip:gfx1151:0"))
        with self.assertRaises(ValueError):
            self.runtime.select(self.profile)
        self.assertIsNone(self.runtime.extra)


class PairedChat(unittest.TestCase):
    gpu = dict(model="Qwen3-4B-Q4_K_M", device="ggml:hip:gfx1151:0", threads=8)
    npu = dict(model="lemonade/qwen3-0.6b-FLM", device="lemonade:npu", threads=0)

    def setUp(self):
        from unittest.mock import Mock
        import os
        import reference_service
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for override in (patch.dict(os.environ, STRATO_PAIRED_CHAT="1"),
                         patch.object(studio_models, "cpu_limit", return_value=8)):
            override.start()
            self.addCleanup(override.stop)
        self.models = m = studio_models.StudioModels(Path(tmp.name), Mock(alive=True), None, 8)
        m.extra = Mock(spec=studio_models.Direct, layers=37, sampling=None, alive=True,
                       backend="stratotensor-ggml-hip", timings={})
        m.key = (self.gpu["model"], 8, self.gpu["device"])
        m.llama_devices = lambda: {self.gpu["device"]: studio_models.PAIRED_TARGET}
        npu = Mock(spec=studio_models.npu_plugins.Worker)
        m.providers = {"lemonade": npu}
        self.hold = {}
        def complete(name, device, messages, budget):
            if not self.hold[name].wait(5):
                raise AssertionError("stream did not drain")
            return dict(text=name, native_generated_tokens=1, prompt_tokens=4, seconds=1, finish_reason="length")
        for worker, name in ((m.extra, self.gpu["model"]), (npu, "qwen3-0.6b-FLM")):
            worker.complete.side_effect = complete
            self.hold[name] = threading.Event()
        self.upstream_token = secrets.token_hex(32)
        self.server = reference_service.create_server(m.primary, self.upstream_token, 0, m)
        self.port = self.server.server_port
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        for event in self.hold.values():
            self.addCleanup(event.set)

    def post(self, path, body, scope=""):
        import http.client
        import json
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        self.addCleanup(conn.close)
        headers = {"Authorization": "Bearer " + self.upstream_token, "Content-Type": "application/json"}
        if scope:
            headers["X-Strato-Pair"] = scope
        conn.request("POST", "/v1/"+path, json.dumps(body), headers)
        response = conn.getresponse()
        self.addCleanup(response.close)
        return response

    def stream(self, profile, rid, scope):
        return self.post("stream", dict(profile=profile, request_id=rid*32, max_new_tokens=1,
            messages=[dict(role="system", content="Be brief"), dict(role="user", content="Hello")]), scope*64)

    def test_both_orders_and_cancel(self):
        import json
        for first, second in [(self.gpu, self.npu), (self.npu, self.gpu)]:
            for event in self.hold.values():
                event.clear()
            a = self.stream(first, "a", "1")
            self.assertEqual(a.status, 200)
            for profile, rid, scope in [(first,"b","2"), (second,"a","2"), (second,"b","1"),
                                        (second,"b",""), (second,"b","z"), (dict(second,threads=7),"b","2")]:
                self.assertEqual(self.stream(profile,rid,scope).status, 429)
            self.assertEqual(self.post("models", {"action":"chat-options"}).status, 200)
            b = self.stream(second, "b", "2")
            self.assertEqual(b.status, 200)
            self.assertEqual(self.post("models", {"action":"list"}).status, 429)
            self.assertEqual(self.post("generate", dict(prompt="Hello",max_new_tokens=1)).status, 429)
            self.assertEqual(self.post("cancel", {"request_id":"a"*32}).status, 202)
            self.hold[first["model"].split("/")[-1]].set()
            rows = list(map(json.loads, a.read().splitlines()))
            self.assertEqual((rows[-2]["text"],rows[-1]["finish_reason"]), ("","cancelled"))
            self.assertEqual(self.post("cancel", {"request_id":"a"*32}).status, 409)
            self.assertEqual(self.post("models", {"action":"list"}).status, 429)
            name = second["model"].split("/")[-1]
            self.hold[name].set()
            rows = list(map(json.loads, b.read().splitlines()))
            self.assertEqual((rows[-2]["text"],rows[-1]["finish_reason"]), (name,"length"))

    def test_control_slot_handoff(self):
        # Hold the two control slots as if previous replies were still closing.
        # Release one only once the server starts accepting the stop request.
        import http.client
        import json
        from concurrent.futures import ThreadPoolExecutor
        a = self.stream(self.gpu, "a", "1")
        b = self.stream(self.npu, "b", "2")
        self.assertEqual((a.status,b.status), (200,200))
        slots = self.server.slots
        self.assertTrue(slots.acquire(blocking=False))
        self.assertTrue(slots.acquire(blocking=False))
        self.assertFalse(slots.acquire(blocking=False))
        # A sustained overload still closes excess connections.
        with self.assertRaises((http.client.RemoteDisconnected, ConnectionResetError)):
            self.post("cancel", {"request_id":"a"*32})
        waiting = threading.Event()
        original = slots.acquire

        def observe(*args, **kwargs):
            waiting.set()
            return original(*args, **kwargs)

        with patch.object(slots, "acquire", observe), ThreadPoolExecutor(max_workers=1) as pool:
            cancel = pool.submit(self.post, "cancel", {"request_id":"a"*32})
            self.assertTrue(waiting.wait(2))
            slots.release()
            self.assertEqual(cancel.result(timeout=3).status, 202)
        slots.release()
        for event in self.hold.values():
            event.set()
        self.assertEqual(json.loads(a.read().splitlines()[-1])["finish_reason"], "cancelled")
        self.assertEqual(json.loads(b.read().splitlines()[-1])["finish_reason"], "length")

    def test_proxy_to_resident(self):
        # Exercise the actual two HTTP hops, including the default chat limit.
        # Only the authenticated session and the two accelerator calls are fixtures.
        import json
        import subprocess
        import select
        root = Path(studio_models.__file__).resolve().parents[1]
        script = """
import {createServer} from "node:http";
import {createInferenceProxy} from "./apps/control/inference-proxy.mjs";
import {randomBytes} from "node:crypto";
import {readFileSync} from "node:fs";
const proxy=createInferenceProxy({port:Number(process.argv[1]),token:readFileSync(0,"utf8"),
 clientToken:randomBytes(32).toString("hex"),pairedChat:true});
const server=createServer((req,res)=>{
 const reply=(status,data)=>{res.writeHead(status,{"Content-Type":"application/json"});res.end(JSON.stringify(data));};
 if(req.url==="/v1/models")return proxy.models({action:"chat-options"},reply);
 req.url="/api/v1/inference/"+req.url.split("/").pop();
 proxy.handle(req,res,reply,"test-session");
});
server.listen(0,"127.0.0.1",()=>console.log(server.address().port));
"""
        proc = subprocess.Popen(["node","--input-type=module","-e",script,str(self.server.server_port)],
                                cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        with proc.stdin:
            proc.stdin.write(self.upstream_token.encode("ascii"))
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait, 5)
        self.addCleanup(proc.terminate)
        self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
        self.port = int(proc.stdout.readline())
        left = self.stream(self.gpu, "a", "")
        self.assertEqual(left.status, 200)
        self.assertEqual(json.load(self.post("models", {"action":"chat-options"}))["outputTokens"], 512)
        self.hold["qwen3-0.6b-FLM"].set()
        right = self.stream(self.npu, "b", "")
        self.assertEqual(right.status, 200)
        self.assertEqual(json.loads(right.read().splitlines()[-2])["text"], "qwen3-0.6b-FLM")
        self.assertEqual(self.post("cancel", {"request_id":"a"*32}).status, 202)
        self.hold[self.gpu["model"]].set()
        self.assertEqual(json.loads(left.read().splitlines()[-1])["finish_reason"], "cancelled")

    def test_pair_catalog(self):
        m = self.models
        rows = [dict(id=self.npu["model"], devices=["lemonade:npu"])]
        self.assertEqual(m.paired_status([]), "check-flm")
        self.assertEqual(m.paired_status(rows), "check-hip")
        rows.append(dict(id=self.gpu["model"], installed=True, ggmlDevices=[self.gpu["device"]]))
        self.assertEqual(m.paired_status(rows), "dense")
        m.extra.alive = False
        self.assertEqual(m.paired_status(rows), "warm")
        m.providers.clear()
        self.assertEqual(m.paired_status(rows), "plugin")

    def test_policy_requires_warm_worker_and_plugin(self):
        m = self.models
        self.assertEqual(m.paired_lane(self.gpu), "gpu")
        self.assertEqual(m.paired_lane(self.npu), "npu")
        for profile in (dict(self.npu,threads=False), dict(self.gpu, threads=8.0), dict(self.gpu, device="cpu"),
                        dict(self.npu, model="lemonade/other"), dict(self.npu, extra=True)):
            self.assertIsNone(m.paired_lane(profile))
        moe = dict(self.gpu, model="Qwen4-35B-A3B-Q4_K_M")
        self.assertIsNone(m.paired_lane(moe))
        m.key = (moe["model"], 8, moe["device"])
        self.assertIsNone(m.paired_lane(moe))
        m.extra.layers = 41
        self.assertEqual(m.paired_lane(moe), "gpu")
        m.extra.alive = False
        self.assertIsNone(m.paired_lane(moe))
        with self.assertRaises(studio_models.Unavailable):
            m.select(moe, ["hello"], resident_only=True)
        m.extra.close.assert_not_called()
        m.extra.alive = True
        with patch.object(m,"npu_busy",return_value=True):
            self.assertIsNone(m.paired_lane(moe))
            self.assertIsNone(m.paired_lane(self.npu))
        m.providers.clear()
        self.assertIsNone(m.paired_lane(moe))

    def test_serial_default(self):
        import os
        with patch.dict(os.environ, STRATO_PAIRED_CHAT="0"):
            a = self.stream(self.npu, "a", "1")
            self.assertEqual(a.status, 200)
            self.assertEqual(self.stream(self.gpu, "b", "2").status, 429)
            self.hold["qwen3-0.6b-FLM"].set()
            self.assertIn(b'"done"', a.read())


if __name__ == "__main__":
    unittest.main()
