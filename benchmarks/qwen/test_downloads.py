# SPDX-License-Identifier: EUPL-1.2
"""Small, offline fixtures for the real multi-file installer."""
import hashlib
import io
from itertools import count
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_gguf import compare, compare_profiles, main, measure, panel, profiles
from compare import long_request, score_long
from qwen_download import LARGE, Downloads, ready, verified_path, Unavailable


class StudioReference(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.script = Path(__file__).resolve().parents[2] / "rpm/verify-studio-input.py"
        self.manifest = self.root / "SHA256SUMS"

    def run_check(self, sequence):
        return subprocess.run([sys.executable, "-IB", str(self.script), str(self.root), sequence],
                              capture_output=True, text=True, timeout=10)

    def prepare(self, version):
        server = self.root / f"stratotensor-studio-server-0.1.0-0.early.{version}.el10.x86_64.rpm"
        server.write_bytes(b"fixture")
        digest = hashlib.sha256(server.read_bytes()).hexdigest()
        self.manifest.write_text(f"{digest}  {server.name}\n")
        return server

    def test_reference_includes_last_green_build(self):
        for version in ("80", "85.rc11", "97.rc19", "98.rc20", "100.rc21"):
            with self.subTest(version=version):
                server = self.prepare(version)
                result = self.run_check(version.split(".")[0])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), server.name)
                server.unlink()

    def test_wrong_version_and_duplicate_or_tampered_reference(self):
        for version in ("98.rc10", "98.rc22", "98.rc20.extra", "99.rc20"):
            server = self.prepare(version)
            self.assertNotEqual(self.run_check("98").returncode, 0)
            server.unlink()
        server = self.prepare("98.rc20")
        self.manifest.write_text(self.manifest.read_text()*2)
        self.assertNotEqual(self.run_check("98").returncode, 0)
        self.prepare("98.rc20")
        server.write_bytes(b"changed")
        self.assertNotEqual(self.run_check("98").returncode, 0)
        self.prepare("98.rc21")
        self.assertNotEqual(self.run_check("98").returncode, 0)


class Shards(unittest.TestCase):
    def test_local_replay_releases_workers_and_compares_every_answer(self):
        runtime = Mock()
        worker = runtime.select.return_value
        worker.backend = "llama.cpp-hip"
        worker.provider.configure_mock(layout={"context":4096,"kvMiB":680}, layers=40, buffer_mib=42000,
                                       verify_ms=12, alive=True)
        device = "llama:fit:hip:gfx1151:0"
        def trial(answers):
            worker.complete.side_effect = [dict(text=reply,prompt_tokens=254,native_generated_tokens=2,
                                                finish_reason="eos",seconds=3) for reply in answers]
            return measure(runtime, "Local-run", device, 4, 1)
        a = trial(["28","43"]*2)
        b = trial(["28","43","28","13"])
        self.assertEqual(worker.provider.generation_timeout, 600)
        self.assertEqual((a["count"],a["exact"],b["exact"]),(2,2,1))
        self.assertNotIn("text", a["samples"][0])
        self.assertTrue(compare([a,a])["sameReplies"])
        self.assertFalse(compare([a,b])["sameReplies"])
        self.assertFalse(compare([b])["sameReplies"])
        self.assertFalse(compare([a,b])["allExact"])
        worker.provider.layers = 0
        with self.assertRaises(RuntimeError):
            trial([])
        self.assertEqual(runtime.close.call_count,3)

    def test_thread_profiles_have_two_controls_and_respect_cpu_limits(self):
        self.assertEqual(profiles(["2:4", "4:4"], 1, 4), [(1,1),(2,4),(4,4),(1,1)])
        for bad in ([], ["0:2"], ["1:1"], ["2:3", "2:3"], ["1:5"], ["5:1"], ["1:2:3"],
                    ["2:4","1:3","1:4","2:2","3:3"], ["02:1"], ["1:2 "], ["1:"+"2"*5000]):
            with self.assertRaises(ValueError):
                profiles(bad, 1, 4)

    def test_cpu_cooperation_needs_matching_placement_quality_and_sustained_advantage(self):
        runtime, worker = Mock(), Mock()
        worker.backend = "llama.cpp-hip"
        worker.provider.configure_mock(layout=None, context=4096, layers=40, total_layers=40,
                                       fit={"resident":2000,"host":18000}, buffer_mib=14000,
                                       verify_ms=12, alive=True, explicit_batch=True)
        def select(profile, *, benchmark):
            self.assertTrue(benchmark)
            worker.provider.batch_threads = int(os.environ["STRATO_GGUF_BATCH_THREADS"])
            return worker
        runtime.select.side_effect = select
        def trial(pair=(1,1), speed=10, seconds=7, answer="28", panel_time=1, **changes):
            rows = [dict(text=reply,prompt_tokens=254,native_generated_tokens=2,
                         finish_reason="eos",seconds=panel_time,prompt_tps=254) for reply in [answer,"43"]*4]
            sample = dict(text=" ".join(map(str, range(1,33))),prompt_tokens=35,native_generated_tokens=64,
                          finish_reason="length",seconds=seconds,prompt_tps=150,response_tps=speed)
            sample.update(changes)
            worker.complete.side_effect = rows + [dict(sample,response_tps=1,seconds=300)] + [sample]*3
            with patch.dict(os.environ, STRATO_GGUF_BATCH_THREADS="7"):
                try:
                    return measure(runtime, "Qwen4-35B-A3B-Q4_K_M", "llama:experts:hip:gfx1151:0",
                                   pair[0], 3, batch_threads=pair[1])
                finally:
                    self.assertEqual(os.environ["STRATO_GGUF_BATCH_THREADS"], "7")
        baseline = trial()
        fast = trial((2,4), 12, 6)
        report = compare_profiles([baseline,fast,trial()])
        self.assertTrue(report["stableControls"] and report["matchedTrials"])
        self.assertAlmostEqual(report["recommendation"]["decodeGainPercent"],20)
        self.assertEqual(report["recommendation"]["batchThreads"], 4)
        self.assertEqual(fast["medianDecodeTokensPerSecond"],12)
        self.assertEqual(fast["medianPromptTokensPerSecond"],150)
        self.assertEqual(fast["medianPanelPromptTokensPerSecond"],254)
        self.assertEqual(fast["medianSustainedSeconds"],6)
        self.assertEqual(fast["medianSeconds"],1)
        self.assertNotIn("text", fast["sustained"][0])
        self.assertEqual(runtime.close.call_count,3)
        for bad in (dict(fast, hostExpertMiB=17000), dict(fast, gpuLayers=31), dict(fast, gpuModelMiB=14001),
                    trial((2,4), 12, 7.1), trial((2,4), 10.1, 6), trial((2,4), 12, 6, answer="29"),
                    trial((2,4), 12, 6, panel_time=1.2), trial((2,4), 12, 6, text="1 2 3 4 5 6 7 9"),
                    trial((2,4), 12, 6, text="1 2 3 4 5 6 7 8"), trial((2,4),12,6,prompt_tokens=39)):
            self.assertIsNone(compare_profiles([baseline,bad,baseline])["recommendation"])
        for drift in (trial(speed=9), trial(seconds=8)):
            report = compare_profiles([baseline,fast,drift])
            self.assertFalse(report["stableControls"])
            self.assertIsNone(report["recommendation"])
        with self.assertRaises(ValueError):
            compare_profiles([baseline,fast])
        with self.assertRaises(ValueError):
            compare_profiles([baseline,dict(fast,sustained=fast["sustained"][:-1]),baseline])
        for bad in (dict(native_generated_tokens=63),dict(response_tps=None),dict(prompt_tps=float("nan")),
                    dict(finish_reason="eos"),dict(text=""),dict(text="\ufffd"),dict(response_tps=True)):
            with self.assertRaises(RuntimeError):
                trial(**bad)
        runtime.select.side_effect = RuntimeError("failed launch")
        before = runtime.close.call_count
        with self.assertRaisesRegex(RuntimeError, "failed launch"):
            trial()
        self.assertEqual(runtime.close.call_count,before+1)

    @unittest.skipUnless(sys.flags.isolated, "offline CLI requires isolated Python")
    def test_cpu_profile_cli_uses_real_catalog_selection_and_checked_worker_arguments(self):
        name = "Qwen4-35B-A3B-Q4_K_M"
        parts = [(f,hashlib.sha256(f.encode()).hexdigest(),len(f)) for f,_,_ in LARGE[name][1]]
        def reply(suffix, body=None):
            if suffix == "/health":
                return {"status":"ok"}
            self.assertEqual(suffix,"/chat/completions")
            sustained = body["max_tokens"] == 64
            text = " ".join(map(str, range(1,33))) if sustained else (
                "43" if body["messages"][-1]["content"].startswith("Quanti") else "28")
            return dict(model=name, choices=[dict(message=dict(content=text),
                        finish_reason="length" if sustained else "stop")],
                        usage=dict(prompt_tokens=30 if sustained else 260, completion_tokens=64 if sustained else 2),
                        timings=dict(prompt_per_second=125, predicted_per_second=16))
        with tempfile.TemporaryDirectory() as state:
            folder = Path(state) / ("weights-" + name)
            folder.mkdir()
            for filename,_,_ in parts:
                (folder / filename).write_bytes(filename.encode())
            args = ["local_gguf.py","--state",state,"--model",name,"--device","cpu",
                    "--threads","1","--cpu-profile","1:2"]
            process = Mock()
            process.poll.return_value = None
            with (patch.dict(LARGE,{name:("test/test",parts)}), patch.object(sys, "argv", args),
                  patch.object(sys, "stdout", io.StringIO()) as output,
                  patch("studio_models.cpu_limit", return_value=2),
                  patch("studio_models.BINARY", Path(__file__)),
                  patch("studio_bundled.cpu_limit", return_value=2),
                  patch("device_memory.available",return_value=64*1024**3),
                  patch("studio_bundled.subprocess.Popen", return_value=process) as launch,
                  patch("studio_providers.time") as clock,
                  patch("studio_providers.LocalProvider.request", side_effect=reply)):
                clock.monotonic.side_effect = count()
                self.assertEqual(main(), 0)
                data = json.loads(output.getvalue())
                self.assertTrue(data["matchedTrials"])
                self.assertIsNone(data["recommendation"])
                commands = [call.args[0] for call in launch.call_args_list]
                self.assertEqual([cmd[cmd.index("--threads-batch")+1] for cmd in commands], ["1","2","1"])
                self.assertEqual(process.terminate.call_count,3)

    def test_context_cli_refuses_incompatible_settings_before_loading(self):
        with tempfile.TemporaryDirectory() as state:
            catalog = Path(state) / "catalog.json"
            catalog.write_text(json.dumps({"Local-run": [{"file":"test.gguf","bytes":1024,"sha256":"0"*64}]}))
            catalog.chmod(0o600)
            env = dict(os.environ, STRATO_LOCAL_GGUF_CATALOG=str(catalog), STRATO_GGUF_CONTEXT="4096")
            env.pop("STRATO_GGUF_MIN_CONTEXT", None)
            for flag, expected in (("--long", b"STRATO_GGUF_CONTEXT"), ("--allow-context-fit", b"STRATO_GGUF_MIN_CONTEXT")):
                args = [sys.executable, "-IB", Path(__file__).with_name("local_gguf.py"),
                        "--state", state, "--model", "Local-run", "--threads", "1", "--device", "cpu", flag]
                result = subprocess.run(args, env=env, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(expected, result.stderr)

    def test_auto_context_evidence_and_long_bilingual_panel(self):
        for lang,answer,messages in panel(True):
            self.assertEqual(messages[1]["content"].count(" sensors."),450)
            self.assertIn(f"Station 11 has {answer} sensors.",messages[1]["content"])
            target = messages[1]["content"].index("Station 11 has")
            self.assertEqual(messages[1]["content"][:target].count(" sensors."), 10 if lang=="en" else 225)
            self.assertEqual(messages[2]["content"],"503")
            self.assertNotIn(answer,messages[3]["content"])
        runtime=Mock()
        worker=runtime.select.return_value
        layout=dict(context=8192,contextMin=4096,contextMax=16384,kvMiB=2560,architecture="llama")
        worker.provider.layout=layout
        def run(tokens=5330,seconds=1.0):
            worker.complete.side_effect=[dict(text=n,prompt_tokens=tokens,native_generated_tokens=3,
                                              seconds=seconds,finish_reason="eos") for n in ("28","43")*2]
            return measure(runtime,"Local-run","cpu",4,1,long=True)
        a=run()
        self.assertEqual(a["medianByLanguage"],{"en":1,"it":1})
        b=dict(a,layout=dict(layout,context=16384,kvMiB=5120))
        with self.assertRaises(ValueError):
            compare([a,b])
        report=compare([a,b],allow_context_fit=True)
        self.assertTrue(report["allExact"] and report["sameReplies"])
        self.assertFalse(report["sameContext"])
        # Smaller rounded estimates must correspond to the same KV geometry.
        qa = dict(a, layout=dict(a["layout"], cache="q8_0", kvMiB=1361, f16MiB=2561))
        qb = dict(b, layout=dict(b["layout"], cache="q8_0", kvMiB=2721, f16MiB=5121))
        self.assertTrue(compare([qa,qb],allow_context_fit=True)["allExact"])
        with self.assertRaises(ValueError):
            compare([qa,dict(qb,layout=dict(qb["layout"],f16MiB=5120))],allow_context_fit=True)
        for bad in (dict(cache="q8_0"),dict(context=32768),dict(context=True),dict(contextMax=8192),
                    dict(kvMiB=True),dict(kvMiB=2560),dict(kvMiB=5121),dict(f16MiB=5120)):
            with self.assertRaises(ValueError):
                compare([a,dict(b,layout=dict(b["layout"],**bad))],allow_context_fit=True)
        for kwargs in (dict(tokens=4096),dict(tokens=8190),dict(seconds=float("nan")),dict(seconds=0)):
            with self.assertRaises(RuntimeError):
                run(**kwargs)
        worker.provider.layout=dict(layout,context=4096)
        with self.assertRaises(RuntimeError):
            run()
        self.assertEqual(runtime.close.call_count,6)
        a["samples"][0]["warmup"]=False
        with self.assertRaises(ValueError):
            compare([a])

    def test_cache_report_requires_real_long_prompt_and_complete_numeric_reply(self):
        prompt = long_request()["messages"][-1]["content"]
        self.assertEqual(prompt.count("Station 211 has 28 sensors."), 1)
        self.assertEqual(prompt.count(" has "), 450)
        data = dict(usage=dict(prompt_tokens=4970,completion_tokens=3),
                    choices=[dict(message=dict(content="28"),finish_reason="stop")])
        self.assertTrue(score_long(data)["exact"])
        data["choices"][0]["finish_reason"]="length"
        self.assertFalse(score_long(data)["exact"])
        for n in (1,4096,8185,True):
            data["usage"]["prompt_tokens"]=n
            with self.assertRaises(RuntimeError):
                score_long(data)

    def test_catalog(self):
        for name, (_, parts) in LARGE.items():
            self.assertEqual(len(parts), 3 if name.startswith("Qwen4-") else 1)
            for i, (filename, digest, size) in enumerate(parts, 1):
                suffix = f"-{i:05}-of-00003" if len(parts) == 3 else ""
                self.assertEqual(filename, name + suffix + ".gguf")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertGreater(size, 0)

    def test_resume_and_reject(self):
        name = "Qwen4-35B-A3B-Q4_K_M"
        files = {f: f.encode() for f, _, _ in LARGE[name][1]}
        parts = [(f, hashlib.sha256(b).hexdigest(), len(b)) for f, b in files.items()]
        calls = []

        def fetch(cmd, **kwargs):
            path = Path(cmd[cmd.index("--output") + 1])
            calls.append(path.name)
            body = files[path.name]
            if len(calls) == 2:
                path.write_bytes(body[:5])
                return subprocess.CompletedProcess(cmd, 18)
            if len(calls) == 3:
                self.assertIn("--continue-at", cmd)
                self.assertEqual(path.read_bytes(), body[:5])
            path.write_bytes(b"bad" if len(calls) == 4 else body)
            return subprocess.CompletedProcess(cmd, 0)

        with tempfile.TemporaryDirectory() as tmp, patch.dict(LARGE, {name: ("test/test", parts)}), \
                patch("qwen_download.subprocess.run", side_effect=fetch):
            root = Path(tmp)
            for expected in ["failed", "failed", "done"]:
                downloads = Downloads(root)
                downloads.start(name)
                downloads.thread.join(timeout=3)
                self.assertEqual(downloads.status()["status"], expected)
                self.assertEqual(ready(root, name), expected == "done")
            self.assertEqual(len(calls), 5)
            first = verified_path(root, name)
            self.assertEqual(first.name, parts[0][0])
            first.chmod(0o600)
            first.write_bytes(b"altered")
            with self.assertRaises(Unavailable):
                verified_path(root, name)


if __name__ == "__main__":
    unittest.main()
