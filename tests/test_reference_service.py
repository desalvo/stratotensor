#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import secrets
import hashlib
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import parse_request, snapshot_model, create_server, BadRequest, Unavailable, Worker

from packed_options import packed_args, verify_hip_result

TOKEN=secrets.token_hex(32)


class Fake:
    alive=True
    def generate(self, operation, prompt, n):
        if prompt==b"fail":
            raise Unavailable("private error")
        return {"operation":operation,"n":n,"bytes":len(prompt)}


class ServiceTests(unittest.TestCase):
    def test_gpu_cpu_cooperation(self):
        import reference_service as service
        from unittest.mock import patch
        with patch.dict(service.os.environ, STRATO_GPU_CPU_THREADS="8", STRATO_GPU_CPU_K_STRIDE="4",
                        STRATO_GPU_CPU_OVERLAP="1"), patch.object(service,"cpu_limit",return_value=3):
            self.assertEqual(service.gpu_host_environment()["STRATO_GPU_CPU_THREADS"], "3")
            self.assertEqual(service.hip_host_environment()["STRATO_GPU_CPU_THREADS"], "3")
            for key, value in (("THREADS", "0"), ("K_STRIDE", "65"), ("OVERLAP", "2")):
                with patch.dict(service.os.environ, {"STRATO_GPU_CPU_" + key: value}), self.assertRaises(ValueError):
                    service.gpu_host_environment()
        env = dict(STRATO_GPU_CPU_THREADS="1", STRATO_GPU_CPU_K_STRIDE="0", STRATO_GPU_CPU_OVERLAP="0")
        service.check_gpu_host({}, env)
        with self.assertRaises(service.Unavailable):
            service.check_gpu_host({}, dict(env, STRATO_GPU_CPU_OVERLAP="1"))
        worker = object.__new__(service.Worker)
        for api in ("hip", "cuda"):
            worker.ready_info = dict(backend=api+"-ggml-hybrid-reference", vocab=100, weight_payload_bytes=120,
                                     kv_payload_bytes=20, gpu_cpu_threads=3, gpu_cpu_key_stride=4, gpu_cpu_keys=1,
                                     gpu_cpu_matrices=1, gpu_cpu_payload_bytes=40)
            settings = dict(env, STRATO_GPU_CPU_THREADS="3", STRATO_GPU_CPU_K_STRIDE="4")
            service.check_gpu_host(worker.ready_info, settings)
            for key, value in (("gpu_cpu_threads", True), ("gpu_cpu_matrices", 0), ("gpu_cpu_payload_bytes", 121)):
                with self.assertRaises(service.Unavailable):
                    service.check_gpu_host(dict(worker.ready_info, **{key: value}), settings)
            row = dict(worker.ready_info, tokens=[1, 2], resident=True, load_seconds=0, gpu_projections=8,
                       gpu_cpu_overlap=2, gpu_cpu_overlap_decode=1, prefill_and_generate_seconds=0.1)
            self.assertIs(worker.validate_result(row, 2), row)
            for key, value in (("gpu_cpu_threads", 1), ("gpu_cpu_overlap_decode", 3),
                               ("gpu_cpu_overlap", 9), ("gpu_cpu_overlap", True)):
                with self.assertRaises(service.Unavailable):
                    worker.validate_result(dict(row, **{key: value}), 2)

    def test_hip_host_quota(self):
        import reference_service as service
        from unittest.mock import patch
        for request,limit,expected in [("auto",32,8),("auto",2,2),("0",4,0),("1",4,1),("8",3,3)]:
            with patch.dict(service.os.environ,STRATO_HIP_ATTENTION_THREADS=request), patch.object(service,"cpu_limit",return_value=limit):
                self.assertEqual(service.hip_host_environment()["STRATO_HIP_ATTENTION_THREADS"],str(expected))
        with patch.dict(service.os.environ,STRATO_HIP_ATTENTION_THREADS="9"),self.assertRaises(ValueError):
            service.hip_host_environment()

    def test_explicit_hip_options_and_backend_attestation(self):
        self.assertEqual(packed_args(True,"hip",0,256),["--packed-kernel=hip","--hip-device=0","--hip-budget-mib=256"])
        for args in [(False,"hip",0,256),(True,"hip",None,256),(True,"hip",0,0),
                     (True,"hip",0,1048577),(True,"hip",True,256),(True,"avx2",0,256)]:
            with self.assertRaises(ValueError): packed_args(*args)
        info={"backend":"hip-ggml-hybrid-reference","packed_kernel":"hip-gfx1151","hip_architecture":"gfx1151",
              "hip_device":0,"device_budget_bytes":256*1024**2,"device_weight_payload_bytes":120,
              "device_workspace_bytes":20,"weight_payload_bytes":130,"hip_runtime_version":70000000,
              "hip_driver_version":70000000}
        self.assertEqual(verify_hip_result(info,0,256)["hip_device"],0)
        verify_hip_result(dict(info, device_only_weight_payload_bytes=120),0,256)
        for key,value in [("backend","cpu-ggml-packed-reference"),("device_weight_payload_bytes",131),
                          ("device_only_weight_payload_bytes",121),("device_only_weight_payload_bytes",True),
                          ("device_only_weight_payload_bytes",-1),
                          ("hip_device",False),("device_workspace_bytes",256*1024**2),("hip_architecture","gfx1100")]:
            with self.assertRaises(ValueError): verify_hip_result(dict(info,**{key:value}),0,256)

    def test_request_schema(self):
        self.assertEqual(parse_request(b'{"prompt":"abc","max_new_tokens":2}'),("encode",b"abc",2))
        chat={"messages":[{"role":"system","content":"rules"},{"role":"user","content":"Caffè?"}],"max_new_tokens":4}
        self.assertEqual(parse_request(json.dumps(chat).encode())[0],"chatml")
        for raw in [b"{}",b'{"prompt":"a","max_new_tokens":true}',b'{"prompt":"a","max_new_tokens":257}',
                    b'{"prompt":"a","prompt":"b","max_new_tokens":2}',
                    b'{"prompt":"a","max_new_tokens":2,"model":"/tmp/path"}',b'{"prompt":"\\ud800","max_new_tokens":1}',
                    b'{"prompt":"a","max_new_tokens":NaN}',b" " * 131073]:
            with self.subTest(raw=raw[:80]),self.assertRaises(BadRequest):
                parse_request(raw)

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            src,dst=Path(tmp)/"model",Path(tmp)/"snapshot"
            src.write_bytes(b"reviewed")
            expected=hashlib.sha256(src.read_bytes()).hexdigest()
            snapshot_model(src,dst,expected)
            src.write_bytes(b"changed")
            self.assertEqual(dst.read_bytes(),b"reviewed")
            with self.assertRaises(ValueError):
                snapshot_model(src,Path(tmp)/"bad",expected)

    def test_http(self):
        with self.assertRaises(ValueError):
            create_server(Fake(),"weak",0)
        with create_server(Fake(),TOKEN,0) as server:
            port=server.server_port
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def call(method,path,body=None,headers=None):
                connection=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    connection.request(method,path,body=body,headers=headers or {})
                    response=connection.getresponse()
                    return response.status,json.loads(response.read())
                finally:
                    connection.close()
            auth={"Authorization":"Bearer "+TOKEN}
            req={**auth,"Content-Type":"application/json"}
            try:
                self.assertEqual(call("GET","/health")[0],401)
                self.assertEqual(call("GET","/health",headers=auth)[0],200)
                self.assertEqual(call("GET","/health",headers={**auth,"Origin":"http://127.0.0.1"})[0],403)
                self.assertEqual(call("GET","/health",headers={**auth,"Host":"evil.example"})[0],403)
                self.assertEqual(call("GET","/unknown",headers=auth)[0],404)
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"hi","max_new_tokens":3}',req),
                                 (200,{"operation":"encode","n":3,"bytes":2}))
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"hi","max_new_tokens":3}',auth)[0],400)
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"hi","max_new_tokens":3}',{**req,"Transfer-Encoding":"chunked"})[0],400)
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"fail","max_new_tokens":3}',req),
                                 (503,{"error":"inference unavailable"}))
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"hi","max_new_tokens":0}',req)[0],400)
                self.assertEqual(call("POST","/v1/generate",b'{"prompt":"hi","max_new_tokens":3}',req)[0],200)
                self.assertEqual(call("GET","/health",headers=auth)[0],200)
            finally:
                server.shutdown();thread.join()

    def test_stream_cancel_and_reuse(self):
        entered=threading.Event()
        class StreamingFake(Fake):
            def stream(self, operation, prompt, n, emit, cancelled):
                emit({"type":"token","token_id":5,"generated_tokens":1,"text":"Caffè"})
                entered.set()
                if not cancelled.wait(4):
                    raise AssertionError("missing cancellation")
                return {"finish_reason":"cancelled","prompt_tokens":2,"native_generated_tokens":1,"seconds":.5}
        with create_server(StreamingFake(),TOKEN,0) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def call(path,body,auth=True,origin=None):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                headers={"Content-Type":"application/json"}
                if auth: headers["Authorization"]="Bearer "+TOKEN
                if origin: headers["Origin"]=origin
                connection.request("POST",path,json.dumps(body),headers)
                return connection,connection.getresponse()
            def status(path,body,**opts):
                conn,res=call(path,body,**opts)
                try:
                    res.read()
                    return res.status
                finally: conn.close()
            rid="1"*32
            try:
                self.assertEqual(status("/v1/stream",{"prompt":"x","max_new_tokens":2,"request_id":"bad"}),400)
                conn,res=call("/v1/stream",{"prompt":"hi","max_new_tokens":3,"request_id":rid})
                try:
                    self.assertEqual(res.status,200)
                    self.assertEqual(json.loads(res.readline()),{"type":"start","request_id":rid})
                    self.assertTrue(entered.wait(2))
                    self.assertEqual(json.loads(res.readline())["text"],"Caffè")
                    self.assertEqual(status("/v1/generate",{"prompt":"test","max_new_tokens":2}),429)
                    self.assertEqual(status("/v1/cancel",{"request_id":rid},auth=False),401)
                    self.assertEqual(status("/v1/cancel",{"request_id":rid},origin="https://bad.example"),403)
                    self.assertEqual(status("/v1/cancel",{"request_id":"2"*32}),409)
                    self.assertEqual(status("/v1/cancel",{"request_id":rid}),202)
                    end=json.loads(res.readline())
                    self.assertEqual(end["finish_reason"],"cancelled")
                    self.assertEqual(end["generated_tokens"],1)
                    self.assertEqual(res.read(),b"")
                finally: conn.close()
                self.assertEqual(status("/v1/cancel",{"request_id":rid}),409)
                self.assertEqual(status("/v1/generate",{"prompt":"test","max_new_tokens":2}),200)
            finally: server.shutdown();thread.join()

    def test_worker_timeout(self):
        code=("import sys,time; print('{\"protocol\":\"STRWORK1\",\"ready\":true,\"context\":16,"
              "\"vocab\":8,\"kv_payload_bytes\":0,\"weight_payload_bytes\":0}',flush=True);"
              "sys.stdin.readline();time.sleep(20)")
        w=Worker([sys.executable,"-c",code],16,2)
        try:
            w.timeout=.1
            with self.assertRaises(Unavailable):
                w.generate([1],1)
            self.assertFalse(w.alive)
        finally:
            w.close()


if __name__=="__main__":
    unittest.main()
