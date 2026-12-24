# SPDX-License-Identifier: EUPL-1.2
import secrets
import io
import json
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

import studio_moe as bench


TARGET = "hip:gfx1151:0"


class Fake:
    def __init__(self):
        self.calls = []
        self.edit = lambda row: None
        self.entry = dict(id=bench.MODEL, installed=True, digests=[x*64 for x in "abc"])
        for prefix,key in bench.PROFILES.items():
            self.entry[key] = [prefix+":"+TARGET]

    def post(self, path, body):
        assert path==bench.ROUTE and body=={"action":"list"}
        return dict(models=[self.entry],maxThreads=8)

    def measure(self, spec):
        self.calls.append(spec)
        device = spec["device"]
        row = dict(spec, backend="llama.cpp-hip", architecture="MoE", modelParts=3,
            budget=192, workloadVersion=1, gpuLayers=41, gpuModelMiB=19861.5,
            tokens=120, promptTokens=200, finishReason="eos", outputDigest="a"*64,
            repeatedFourGrams=.01, callSeconds=(90,4,8,2)[(len(self.calls)-1)%4], text="private")
        if device.startswith("ggml:"):
            row.update(backend="stratotensor-ggml-hip", activeExperts=8, expertCount=256)
            row["callSeconds"] /= 2
        if device.startswith(("llama:fit:", "llama:experts:")):
            row.update(fitLimitMiB=34350, totalLayers=41)
        if device.startswith("llama:experts:"):
            row.update(expertCacheMiB=2900, cacheTargetMiB=2963, cacheRequestedMiB=3923, hostExpertMiB=16500)
        if spec["workload"] in ("mcp","rag"):
            row.update(retrievalMs=4, factChecks=4, factsPassed=True,hits=3,tool="strato_search_knowledge",
                retrievalVerified=True,evidenceDigest="c"*64,
                sourceChecks=dict(identifier=True,switchTime=True,citation=True,noDistractors=True))
        self.edit(row)
        return row


class Evidence(unittest.TestCase):
    def setUp(self):
        self.client = Fake()
        self.enterContext(redirect_stderr(io.StringIO()))

    def run_suite(self, tasks=("moe",)):
        return bench.compare(self.client,bench.MODEL,TARGET,8,tasks)["profiles"]

    def test_fixed_workloads_and_medians(self):
        report = self.run_suite(bench.TASKS)
        self.assertEqual(len(self.client.calls),4*4*7)
        self.assertEqual(report["llama"]["moe"]["medianCallTPS"],30)
        self.assertEqual(report["ggml"]["moe"]["relativeToLlama"],2)
        self.assertEqual(report["llama:fit"]["rag"]["medianCombinedMs"],4004)
        self.assertNotIn("private",json.dumps(report))

    def test_no_ratio_without_equivalent_evidence(self):
        for change in (dict(outputDigest="b"*64),dict(outputDigest="bad"),dict(promptTokens=199),
                       dict(tokens=60),dict(finishReason="length"),dict(repeatedFourGrams=.4),
                       dict(factsPassed=False),dict(retrievalVerified=False),dict(evidenceDigest="f"*64),
                       dict(sourceChecks={}),dict(tool="other"),dict(hits=1),dict(activeExperts=0),
                       dict(gpuLayers=0),dict(callSeconds=float("nan")),dict(backend="llama.cpp-cpu")):
            with self.subTest(change=change):
                def edit(r):
                    if r["device"].startswith("ggml:"):
                        r.update(change)
                self.client.edit=edit
                result=self.run_suite(("mcp",))["ggml"]["mcp"]
                self.assertTrue(result["issues"])
                self.assertNotIn("relativeToLlama",result)

    def test_cache_placement_and_unsupported_baseline(self):
        self.client.edit=lambda r:r.update(expertCacheMiB=3000)
        self.client.entry["llamaDevices"]=[]
        report=self.run_suite()
        self.assertTrue(report["llama"]["unavailable"])
        self.assertNotIn("relativeToLlama",report["ggml"]["moe"])
        self.assertTrue(report["llama:experts"]["moe"]["issues"])

    def test_cache_error_is_scoped_and_redacted(self):
        def edit(r):
            if r["device"].startswith("llama:experts:"):
                raise bench.Refused(503,dict(error="benchmark-hip-cache",detail="private",
                    admission=dict(pool="shared",budgetMiB=31642,path="private")))
        self.client.edit=edit
        report=self.run_suite(("moe","code"))
        self.assertEqual(report["llama:experts"],{"moe":{"http":503,"error":"benchmark-hip-cache",
            "admission":{"pool":"shared","budgetMiB":31642}}})
        self.assertEqual(report["ggml"]["code"]["relativeToLlama"],2)

    def test_unstable_placement_or_baseline(self):
        def edit(r):
            if len(self.client.calls)==3:
                r["gpuLayers"]=31
        self.client.edit=edit
        report=self.run_suite()
        self.assertIn("placement changed",report["llama"]["moe"]["issues"])
        self.assertNotIn("relativeToLlama",report["ggml"]["moe"])

    def test_session_polling_never_restarts(self):
        studio=bench.Studio(8765)
        with patch.object(bench.secrets,"token_hex",return_value="a"*32),patch.object(bench.time,"sleep"):
            studio.post=Mock(side_effect=[dict(id="a"*32,pending=True),{"tokens":120}])
            self.assertEqual(studio.measure({"model":"id"}),{"tokens":120})
            self.assertEqual([x.args[1]["action"] for x in studio.post.call_args_list],
                             ["benchmark-start","benchmark-status"])
            studio.post=Mock(return_value=dict(id="b"*32,pending=True))
            with self.assertRaises(TimeoutError):
                studio.measure({})
            self.assertEqual(studio.post.call_count,1)

    def test_interactive_flow_uses_catalog_and_logs_out_after_failure(self):
        for fail in (True,False):
            with self.subTest(fail=fail):
                calls = []
                password=secrets.token_hex(20)
                otp=f"{secrets.randbelow(1000000):06d}"
                session=secrets.token_hex(32)
                def post(path,body):
                    calls.append(path)
                    if path=="/api/v1/account/login":
                        self.assertTrue(body==dict(name="user",password=password,otp=otp),"Unexpected login fields")
                        return {"token":session}
                    if path=="/api/v1/account/logout":
                        return {}
                    if body["action"]=="list":
                        return self.client.post(path,body)
                    if fail:
                        raise TimeoutError
                    return self.client.measure(body["profile"])
                output = io.StringIO()
                with patch.object(bench.sys,"argv",["test","--user","user","--otp"]), \
                        patch.object(bench.sys.stdin,"isatty",return_value=True), \
                        patch.object(bench.getpass,"getpass",side_effect=[password,otp]), \
                        patch.object(bench.Studio,"post",side_effect=post),patch.object(bench.sys,"stdout",output):
                    if fail:
                        with self.assertRaises(SystemExit):
                            bench.main()
                    else:
                        self.assertEqual(bench.main(),0)
                        self.assertEqual(json.loads(output.getvalue())["profiles"]["ggml"]["moe"]["relativeToLlama"],2)
                    self.assertEqual(calls[-1],"/api/v1/account/logout")
                    for value in (password,otp,session):
                        self.assertFalse(value in output.getvalue(),"Credential in report")
                    self.assertNotIn("private",output.getvalue())

    def test_no_redirect_or_credentials_in_report(self):
        with patch.object(bench.http.client,"HTTPConnection") as conn:
            response=conn.return_value.getresponse.return_value
            response.status=302
            response.read.return_value=b'{"error":"private"}'
            studio=bench.Studio(8765)
            studio.token=secrets.token_hex(32)
            with self.assertRaises(bench.Refused) as exc:
                studio.post(bench.ROUTE,{"action":"list"})
            self.assertEqual(exc.exception.details,{"http":302})
            conn.assert_called_once_with("127.0.0.1",8765,timeout=30)
            conn.return_value.request.assert_called_once()


class Field(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stderr(io.StringIO()))
        self.client = Fake()
        self.client.entry["digests"] = list(bench.Q4)
        self.native = [dict(id=name,installed=True,devices=[cpu,TARGET],sha256=sha,digests=[sha])
                       for name,(cpu,sha) in bench.NATIVE.items()]
        self.client.post = lambda *_: dict(models=[self.client.entry,*self.native],maxThreads=6)
        self.other = self.client.measure
        self.client.measure = self.measure
        self.change = lambda row: None

    def measure(self,spec):
        if spec["model"]==bench.MODEL:
            return self.other(spec)
        gpu = spec["device"]==TARGET
        row = dict(spec, backend="hip-ggml-hybrid-reference" if gpu else "cpu-ggml-packed-reference",
                   workloadVersion=1,budget=32,seconds=1,callSeconds=1 if gpu else 2,
                   promptTokens=28,tokens=9,sequence="f"*64,firstMs=30,gpuBytes=100 if gpu else 0,
                   gpuLaunches=23 if gpu else 0,gpuProjections=50 if gpu else 0,text="private")
        self.change(row)
        return row

    def report(self):
        result = {}
        bench.field(self.client,TARGET,8,("moe",),result)
        self.assertNotIn("private",json.dumps(result))
        return result

    def test_paired_results(self):
        report = self.report()
        self.assertTrue(report["complete"])
        self.assertEqual(report["threads"],6)
        self.assertEqual(report["native"][self.native[0]["id"]]["relativeToCPU"],2)
        self.assertFalse(report["npuExecutionVerified"])

    def test_reject_fallback_drift_and_missing_gpu_counters(self):
        for changes in (dict(backend="cpu-ggml-packed-reference"),dict(sequence="a"*64),
                        dict(gpuLaunches=0),dict(firstMs=float("nan")),dict(threads=False)):
            self.change = lambda row: row.update(changes) if row["device"]==TARGET else None
            report = self.report()
            self.assertFalse(report["complete"])
            for pair in report["native"].values():
                self.assertNotIn("relativeToCPU",pair)

    def test_changed_hashes_unavailable_plugins_and_uninstalled(self):
        self.native[0]["devices"]=["cpu"]
        self.native[1]["installed"]=False
        self.client.entry["digests"].reverse()
        report = self.report()
        self.assertFalse(report["complete"])
        self.assertFalse(self.client.calls)


class LongProbe(unittest.TestCase):
    def test_native_long(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        self.enterContext(redirect_stderr(io.StringIO()))
        root=Path(self.enterContext(TemporaryDirectory()))
        device=root/"card2/device"
        device.mkdir(parents=True)
        (device/"gpu_busy_percent").write_text("40")
        model="Qwen3-4B-Q4_K_M"
        client=Mock()
        client.post.return_value=dict(models=[dict(id=model,installed=True,digests=[bench.NATIVE[model][1]],
            devices=["native:digit16",TARGET],ggmlDevices=["ggml:"+TARGET])],maxThreads=8)
        overrides={}
        def sample(spec):
            key=spec["device"]
            backend={"native:digit16":"cpu-ggml-packed-reference",TARGET:"hip-ggml-hybrid-reference",
                     "ggml:"+TARGET:"stratotensor-ggml-hip"}[key]
            row=dict(spec,backend=backend,workloadVersion=1,budget=192,promptTokens=1016,tokens=192,
                     callSeconds=160,firstMs=109000,gpuProjections=1000,gpuBytes=21000,gpuLaunches=50,
                     gpuLayers=37,gpuModelMiB=2100,finishReason="length",outputDigest="b"*64,
                     sequence="a"*64,gpuIntervals=40,gpuSyncs=40,gpuEventMs=64000,text="private")
            if key==TARGET:
                row.update(overrides)
            return row
        client.measure.side_effect=sample
        result={}
        bench.long_probe(client,TARGET,8,result,root)
        self.assertTrue(result["matchedNative"])
        self.assertEqual(result["rows"][TARGET]["eventToCallRatio"],.4)
        self.assertNotIn("private",json.dumps(result))
        self.assertIn("ggml:"+TARGET,result["rows"])
        for bad in (dict(gpuProjections=0),dict(sequence="d"*64),dict(outputDigest="c"*64),dict(tokens=91)):
            overrides=bad
            bench.long_probe(client,TARGET,8,result,root)
            self.assertFalse(result["matchedNative"])


if __name__=="__main__":
    unittest.main()
