# SPDX-License-Identifier: EUPL-1.2
from itertools import count
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Barrier, current_thread, main_thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "benchmarks"), str(ROOT / "benchmarks/fieldkit")]
import accelerators as trial


class Trial(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = dict(root=str(self.root), state=str(self.root), threads=4, arch="gfx1151",
                           device=0, budget_mib=40960, repeats=3, model=trial.ggml.DENSE)
        self.model = dict(model_name="private-helper", device="npu", recipe="flm", loaded=True,
                          status="ready", backend_alive=True, type="llm")
        self.generations = 0
        self.responses = ["private completion"] * 10
        self.barrier = None
        self.enterContext(patch.object(trial.os, "geteuid", return_value=1000))
        self.nodes = self.enterContext(patch.object(trial.activity, "nodes", return_value=[
            dict(node="accel0", present=True, rw=False)]))
        self.request = self.enterContext(patch.object(trial.flm.Lemonade, "request", side_effect=self.api))
        self.enterContext(patch.object(trial.flm, "service_memlock", return_value=None))
        self.service = self.enterContext(patch.object(trial.flm, "service_counters",
            side_effect=({"private": n} for n in count())))
        self.enterContext(patch.object(trial.flm, "device_commands",
            side_effect=({(1234, 5): (i, i)} for i in count())))
        self.enterContext(patch.dict(os.environ, STRATO_GPU_MAX_MIB="30000", STRATO_GPU_RESERVE_MIB="256"))

    def sync(self):
        if current_thread() != main_thread():
            self.barrier.wait(timeout=5)

    def api(self, path, body=None):
        if path == "/system-info":
            return dict(devices=dict(amd_npu=dict(available=True, family="XDNA2")),
                        recipes=dict(flm=dict(backends=dict(npu=dict(state="installed")))))
        if path == "/models?show_all=true":
            return dict(data=[dict(id=self.model["model_name"], recipe="flm", downloaded=True,
                                   user_registered=False, labels=["chat"])])
        if path == "/health":
            return dict(all_models_loaded=[self.model])
        self.assertEqual(path, "/chat/completions")  # no administrative requests
        self.assertEqual(body["model"], self.model["model_name"])
        self.assertEqual(body["max_tokens"], 64)
        self.sync()
        self.generations += 1
        return dict(model=body["model"], usage=dict(prompt_tokens=5, completion_tokens=32),
                    choices=[dict(message=dict(content=self.responses.pop(0)), finish_reason="stop")])

    def hybrid(self):
        self.enterContext(patch.object(trial, "_node_ready", return_value=True))
        self.enterContext(patch.object(trial.reference_service, "cpu_limit", return_value=8))
        self.memory = self.enterContext(patch.object(trial.ggml.device_memory, "probe", return_value=dict(
            budgetMiB=30000, reserveMiB=256, hostAvailableBytes=64 << 30)))
        native = self.root / "plugins/native-hip/gfx1151"
        native.mkdir(parents=True)
        for file in ("bench", "decoder"):
            (native / file).touch(mode=0o755)
        (native.parent / "plugin.json").write_text(json.dumps(dict(id="native-hip", protocol=1,
            architectures=["gfx1151"])))
        folder = self.root / "plugins/ggml-hip"
        folder.mkdir(parents=True)
        (folder / "plugin.json").write_text(json.dumps(dict(id="ggml-hip", protocol=1,
            architectures=["gfx1151"], qwen4MoE=True, textDraft=True, draftReplay=True)))
        for file in (folder / "strato-ggml", self.root / "llama-server"):
            file.touch(mode=0o755)
        (self.root / "Qwen3-0.6B-Q8_0.gguf").touch()
        for name in (trial.ggml.MOE, trial.ggml.DENSE):
            weights = self.root / ("weights-" + name)
            weights.mkdir()
            for filename, _, _ in trial.ggml.LARGE[name][1]:
                (weights / filename).write_bytes(b"fixture")
        self.enterContext(patch.object(trial.activity, "counters",
            side_effect=((123, i, {("gpu", "amdgpu"): i}) for i in count())))
        self.gpu = Mock(process=SimpleNamespace(pid=123), layers=37, buffer_mib=2000)
        self.gpu.name = trial.ggml.DENSE
        self.gpu.audit_ids = ([1, 2, 3], [4, 5, 6])
        self.gpu.timings = dict(ggmlDecisions=3, ggmlReset=False, firstMs=.0001, ggmlVector=False, ggmlBlocks=1)
        def gpu(*args):
            self.sync()
            return dict(prompt_tokens=3, reused_tokens=0, finish_reason="eos", seconds=.00001)
        self.gpu.complete.side_effect = gpu
        self.direct = self.enterContext(patch.object(trial.ggml, "Direct", return_value=self.gpu))
        self.cpu = Mock(process=SimpleNamespace(pid=125))
        def cpu(*args):
            self.sync()
            return dict(prompt_tokens=4, text="private answer", native_generated_tokens=12,
                        response_tps=12.3, finish_reason="eos")
        self.cpu.complete.side_effect = cpu
        self.bundled = self.enterContext(patch.object(trial.studio_bundled, "Bundled", return_value=self.cpu))
        original = trial._batch
        def batch(pool, workers, mode, reverse):
            self.barrier = Barrier(2 if mode == "staged" else len(workers))
            return original(pool, workers, mode, reverse)
        self.enterContext(patch.object(trial, "_batch", side_effect=batch))

    def test_device_presence_and_daemon(self):
        with patch.object(trial.os, "geteuid", return_value=0):
            self.assertEqual(trial.run("npu", self.config)["status"], "skipped")
        self.nodes.return_value = []
        self.assertEqual(trial.run("npu", self.config)["reason"], "npu-node-unavailable")
        self.request.assert_not_called()
        self.nodes.return_value = [dict(node="accel0", present=True)]
        self.request.side_effect = OSError("private")
        self.assertEqual(trial.run("npu", self.config)["reason"], "daemon-or-catalog")

    def test_require_healthy_resident_npu(self):
        for changes in (dict(device="gpu|npu"), dict(loaded=False), dict(watchdog_reset=True),
                        dict(status="in_use"), dict(backend_alive=False)):
            with patch.dict(self.model, changes):
                self.assertEqual(trial.run("npu", self.config)["status"], "skipped")
        self.assertEqual(self.generations, 0)

    def test_moved_after_start_is_not_a_valid_npu_result(self):
        def changed(path, body=None):
            reply = self.api(path, body)
            if path == "/chat/completions":
                self.model["device"] = "cpu"
            return reply
        self.request.side_effect = changed
        result = trial.run("npu", self.config)
        self.assertEqual(self.generations, 1)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("private", json.dumps(result))

    def test_serialized_requests_do_not_count_as_overlap(self):
        def call(device, *args):
            start = 1 if device == "gpu" else 10
            return dict(start=start, end=start+5, signature=(5, 2, "eos", "a" * 64),
                        active=True, commands=None, decode=None)
        with patch.object(trial, "_call", side_effect=call):
            result = trial._trial({"gpu": (), "npu": ()}, 3, {})
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["reason"], "no-request-overlap")
        self.assertNotIn("serialOverParallel", result["metrics"])

    def test_service_counters_required_even_with_device_commands(self):
        self.service.side_effect = None
        self.service.return_value = {}
        result = trial.run("npu", self.config)
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(self.generations, 4)
        self.assertEqual(result["metrics"]["serialNPUDeviceSamples"], 3)
        self.assertEqual(result["metrics"]["serialNPUActiveSamples"], 0)
        self.assertGreater(result["metrics"]["serialNPUWallTps"], 0)
        self.assertNotIn("private", json.dumps(result))

    def test_gpu_pair(self):
        self.hybrid()
        result = trial.run("gpu-npu", self.config)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(self.generations, 7)
        self.assertEqual(result["metrics"]["gpuTokens"], 2)
        self.assertGreater(result["metrics"]["parallelRequestOverlapMs"], 0)
        self.assertEqual(os.environ["STRATO_GPU_MAX_MIB"], "30000")
        self.gpu.close.assert_called_once()
        self.bundled.assert_not_called()

    def test_three_independent_jobs_with_staged_control(self):
        self.hybrid()
        self.gpu.layers = 41
        result = trial.run("cpu-gpu-npu", dict(self.config, model=trial.ggml.MOE))
        self.assertEqual(result["status"], "ok")
        metrics = result["metrics"]
        self.assertEqual((self.generations, self.cpu.complete.call_count, self.gpu.complete.call_count),
                         (10, 10, 10))
        self.assertEqual(metrics["gpuHostThreads"], 1)
        self.assertEqual(metrics["cpuThreads"], 3)
        self.assertEqual(metrics["parallelCPUDecodeTps"], 12.3)
        self.assertGreater(metrics["stagedOverParallel"], 0)
        self.assertEqual(metrics["parallelGPUActiveSamples"], 3)
        self.assertNotIn("private", json.dumps(result, allow_nan=False))
        self.assertNotIn(str(self.root), json.dumps(result))
        self.cpu.close.assert_called_once()
        self.gpu.close.assert_called_once()

    def test_guardrails_before_loading(self):
        self.hybrid()
        self.assertEqual(trial.run("cpu-gpu-npu", dict(self.config, threads=1))["reason"], "insufficient-cpus")
        self.memory.return_value["hostAvailableBytes"] = 10
        self.assertEqual(trial.run("gpu-npu", self.config)["reason"], "host-budget")
        self.memory.return_value["hostAvailableBytes"] = 64 << 30
        self.memory.return_value["budgetMiB"] = 0
        self.assertEqual(trial.run("gpu-npu", self.config)["reason"], "gpu-budget")
        for file in (self.root / ("weights-" + trial.ggml.DENSE)).iterdir():
            file.unlink()
        self.assertEqual(trial.run("gpu-npu", self.config)["reason"], "weights-unavailable")
        self.direct.assert_not_called()
        self.bundled.assert_not_called()
        self.assertEqual(self.generations, 0)

    def test_draft_requires_exact_helper_and_eight_threads(self):
        self.hybrid()
        self.assertEqual(trial.run("gpu-npu-draft", self.config)["reason"], "draft-needs-eight-threads")
        self.config["threads"] = 8
        self.assertEqual(trial.run("gpu-npu-draft", self.config)["reason"], "draft-helper-required")
        self.direct.assert_not_called()
        self.assertEqual(self.generations, 0)

    def test_draft_balanced_control_and_id_mismatch(self):
        self.hybrid()
        self.config["threads"] = 8
        self.model["model_name"] = trial.xdna_draft.HELPER
        self.enterContext(patch.object(trial.npu_plugins, "discover", return_value={"lemonade": self.root}))
        info = dict(available=True, family="XDNA2", models=[dict(id=self.model["model_name"],
                    placement="lemonade:npu", recipe="flm", downloaded=True)])
        self.enterContext(patch.object(trial.npu_plugins.Worker, "inspect_npu", return_value=info))
        mismatch = False
        def turn(gpu, provider, pool, messages, budget, mode, **kwargs):
            self.assertEqual(budget, 192)
            row = dict(mode=mode, prompt="p", output="a" * 64, stop="eos", promptTokens=10,
                       decisions=33, callMs=250, firstMs=10, decodeTPS=100)
            if mode == "draft":
                row.update(callMs=200, proposed=4, accepted=3, waitMs=1, firstContentMs=5,
                           outcome="rejected", transport="sse", halted="limit", stopped=True,
                           replayTokens=3, replayMs=1)
            return row, "private text", ([1], [3 if mode == "draft" and mismatch else 2])
        with patch.object(trial.xdna_draft, "turn", side_effect=turn) as generate:
            for moe in (False, True):
                self.gpu.moe = moe
                self.gpu.layers = 41 if moe else 37
                self.gpu.name = trial.ggml.MOE if moe else trial.ggml.DENSE
                config = dict(self.config, model=self.gpu.name)
                result = trial.run("gpu-npu-draft", config)
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["metrics"]["realignment"], moe)
                self.assertEqual(result["metrics"]["draftWallTps"], 160)
                self.assertEqual(result["metrics"]["gpuWallTps"], 128)
                self.assertEqual(result["metrics"]["accepted"], 12)
                self.assertEqual(result["metrics"]["helperCalls"], 4)
                self.assertNotIn("private", json.dumps(result))
                self.assertTrue(self.direct.call_args.kwargs["text_draft"])
            self.assertEqual(generate.call_count, 20)
            focused = trial.run("gpu-npu-draft", dict(config, focused=True))
            self.assertTrue(self.gpu.fast_stream and self.gpu.force_stream)
            self.assertEqual(focused["metrics"]["policy"], "bounded-probe")
            self.assertEqual(focused["metrics"]["adaptive"]["metrics"]["policy"], "adaptive")
            self.assertEqual(generate.call_count,40)
            self.assertEqual(focused["metrics"]["skips"]["late"], 0)
            self.assertEqual(focused["metrics"]["transports"]["sse"], 4)
            self.assertEqual(focused["metrics"]["accepted"], 12)
            mismatch = True
            self.assertEqual(trial.run("gpu-npu-draft", config)["reason"], "different-output")

    def test_drift_and_cleanup(self):
        self.hybrid()
        self.responses[2] = "private mismatch"
        result = trial.run("cpu-gpu-npu", self.config)
        self.assertEqual(result, dict(status="failed", reason="different-output", metrics={}))
        self.cpu.close.assert_called_once()
        self.gpu.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
