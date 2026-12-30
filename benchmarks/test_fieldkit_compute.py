# SPDX-License-Identifier: EUPL-1.2
"""Fixture GGUF pins and resident workers, without downloads or accelerator hardware."""
from contextlib import ExitStack
from hashlib import sha256
from itertools import count
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / folder) for folder in ("tools", "benchmarks/qwen", "benchmarks/fieldkit")]
import compute

DENSE = "Qwen3-4B-Q4_K_M"
MOE = "Qwen4-35B-A3B-Q4_K_M"


class Trials(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.config = dict(root=str(self.root), state=str(self.root), model=DENSE, threads=4,
                           repeats=3, arch="gfx1151", device=0, budget_mib=8192)
        pins = {}
        for name in (DENSE, MOE):
            folder = self.root / ("weights-" + name)
            folder.mkdir()
            pins[name] = ("fixture", [])
            for filename, _, _ in compute.weights.LARGE[name][1]:
                content = filename.encode()
                (folder / filename).write_bytes(content)
                pins[name][1].append((filename, sha256(content).hexdigest(), len(content)))
        stack.enter_context(patch.dict(compute.weights.LARGE, pins))
        stack.enter_context(patch.object(compute.service, "cpu_limit", return_value=2))
        self.available = stack.enter_context(patch.object(compute.memory, "available", return_value=16*1024**3))
        stack.enter_context(patch.object(compute, "scratch_room", return_value=0))
        plugins = {(k, "hip", "gfx1151"): self.root for k in ("native", "llamacpp")}
        self.plugins = stack.enter_context(patch.object(compute.gpu_plugins, "discover", return_value=plugins))
        self.resident = stack.enter_context(patch.object(compute.service, "ResidentModel", side_effect=self.worker))
        timer = stack.enter_context(patch.object(compute.cooperation,"time"))
        timer.perf_counter.side_effect = count()
        self.spill = 0
        self.launches = []

    def worker(self, model, digest, rust, decoder, **options):
        self.assertEqual(rust, self.root / "bin/x86_64")
        self.assertLessEqual(options["timeout"], 600)
        gpu = "gpu_target" in options
        threads = int(os.environ.get("STRATO_GPU_CPU_THREADS", 1)) if gpu else options["threads"]
        stride = int(os.environ.get("STRATO_GPU_CPU_K_STRIDE", 0))
        overlap = int(os.environ.get("STRATO_GPU_CPU_OVERLAP", 0))
        budget = int(os.environ["STRATO_GPU_MAX_MIB"])
        if gpu:
            self.assertEqual(os.environ["STRATO_HIP_ATTENTION_THREADS"], "1")
        self.launches.append((threads, stride, overlap, budget))
        info = dict(packed_kernel="hip-gfx1151" if gpu else "avx2",
                    hip_device=0, hip_driver_version=1, hip_runtime_version=1,
                    device_budget_bytes=budget*1024**2, device_weight_payload_bytes=1024, device_workspace_bytes=16,
                    gpu_cpu_matrices=self.spill+stride, gpu_cpu_payload_bytes=16*(self.spill+stride),
                    gpu_cpu_keys=stride, gpu_cpu_threads=threads, gpu_cpu_key_stride=stride)
        def generate(op, prompt, n):
            return dict(text="private", tokens=list(range(n)), prompt_token_ids=[10],
                        finish_reason="length", resident=True, cancelled=False, gpu_projections=int(gpu)*64,
                        gpu_fused=32*int(os.environ.get("STRATO_HIP_FFN","0")),
                        gpu_paired=32*int(os.environ.get("STRATO_HIP_PAIRED","0")),
                        gpu_prefill_fused=2*int(os.environ.get("STRATO_HIP_PREFILL_FFN","0")),
                        gpu_paired_prefill=2*int(os.environ.get("STRATO_HIP_PAIRED_PREFILL","0")),
                        gpu_cpu_overlap=overlap*32, gpu_cpu_overlap_decode=overlap*31,
                        first_token_seconds=1, decode_seconds=3.1/threads,
                        prefill_and_generate_seconds=1+3.1/threads)
        engine = Mock()
        engine.__enter__ = Mock(return_value=SimpleNamespace(worker=SimpleNamespace(ready_info=info),
                                                             generate=generate))
        engine.__exit__ = Mock(return_value=False)
        return engine

    def test_native_cpu_two_controls_cgroup_limit_and_private_output(self):
        report = compute.run("cpu", self.config)
        self.assertEqual(report["reason"], "observed-benefit")
        trials = report["metrics"]["trials"]
        self.assertEqual([r["threads"] for r in trials], [1, 2, 1])
        self.assertEqual(trials[1]["samples"][0]["medianDecodeTps"], 20)
        self.assertEqual(len(trials[1]["samples"][0]["idsSha256"]), 64)
        for secret in ("private", str(self.root), '"tokens"', "prompt_token_ids", "Count from"):
            self.assertNotIn(secret, json.dumps(report, allow_nan=False))

    def test_hip_budget_placement_and_cooperation(self):
        cap = self.root / "gpu-limit-mib"
        cap.write_text("1200")
        with patch.dict(os.environ, STRATO_GPU_MAX_MIB="1600", STRATO_GPU_CPU_K_STRIDE="8"):
            gpu = compute.run("gpu", self.config)
            self.assertEqual(gpu["reason"], "gpu-projections")
            self.assertEqual(self.launches, [(1, 0, 0, 1200)]*7)
            self.assertEqual(gpu["metrics"]["pairedPrefill"]["verdict"],"keep-original")
            self.assertEqual(gpu["metrics"]["pairedFFN"]["verdict"],"keep-original")
            self.spill = 1
            mixed = compute.run("gpu", self.config)
            self.assertEqual(mixed["status"], "inconclusive")
            self.assertTrue(mixed["metrics"]["mixed"])
            report = compute.run("cpu-gpu", self.config)
            arms = report["metrics"]["arms"]
            self.assertEqual(set(arms), {"original","threaded","overlap","keys","mixed","replay"})
            self.assertEqual(arms["mixed"]["samples"][0]["minDecodeOverlaps"], 31)
            self.assertEqual(self.launches[-2], (2, 4, 1, 1200))
            self.assertEqual(os.environ["STRATO_GPU_CPU_K_STRIDE"], "8")
            self.assertEqual(os.environ["STRATO_GPU_MAX_MIB"], "1600")
        self.assertEqual(cap.read_text(), "1200")

    def test_unavailable_or_unverified_weights_fail_before_worker(self):
        self.available.return_value = 1024**3
        self.assertEqual(compute.run("cpu", self.config)["reason"], "host-memory")
        self.available.return_value = 16*1024**3
        self.assertEqual(compute.run("cpu-gpu", dict(self.config, threads=1))["reason"], "insufficient-cpus")
        path = self.root / ("weights-" + DENSE) / (DENSE + ".gguf")
        path.write_text("invalid")
        self.assertEqual(compute.run("cpu", self.config)["status"], "failed")
        path.unlink()
        self.assertEqual(compute.run("cpu", self.config)["reason"], "weights-unavailable")
        self.assertFalse(path.exists())
        self.resident.assert_not_called()

    def test_uma_cap_accounts_for_snapshots_and_scratch_failure(self):
        self.available.return_value = 4096 * compute.memory.MIB
        with patch.object(compute, "scratch_room", return_value=1024 * compute.memory.MIB):
            report = compute.run("gpu", self.config)
            self.assertEqual(report["status"], "ok")
            self.assertLessEqual(self.launches[-1][-1], 4096 - 1024 - 1536)
        with patch.object(compute, "scratch_room", return_value=None):
            self.assertEqual(compute.run("gpu", self.config)["reason"], "scratch-space")
        self.assertEqual(len(self.launches), 7)

    def test_invalid_requests_and_unavailable_plugin_do_not_launch(self):
        for changes in (dict(threads=False), dict(budget_mib=0), dict(device=-1), dict(repeats=5),
                        dict(root="relative"), dict(arch="unrequested")):
            report = compute.run("cpu-gpu", dict(self.config, **changes))
            self.assertEqual(report["reason"], "invalid-config")
        self.plugins.return_value = {}
        self.assertEqual(compute.run("gpu", self.config)["reason"], "hip-plugin-unavailable")
        self.resident.assert_not_called()

    def test_moe_on_cpu_full_hip_and_fitted_layers(self):
        (self.root / "llama-server").touch()
        config = dict(self.config, model=MOE)
        runtime = Mock()
        def select(profile, *, benchmark):
            self.assertTrue(benchmark)
            device = profile["device"]
            if "experts" in device:
                raise compute.service.HipBenchmarkError("cache")
            layers = 0 if device == "cpu" else 20 if "fit" in device else 40
            n = profile["threads"]
            worker = Mock(backend="llama.cpp-hip" if layers else "llama.cpp-cpu")
            worker.provider.configure_mock(layout=None, context=4096, layers=layers, total_layers=40,
                                           fit={}, buffer_mib=layers*10, alive=True, explicit_batch=True,
                                           batch_threads=n, verify_ms=1)
            rows = [dict(text=r, prompt_tokens=260, native_generated_tokens=2,
                         finish_reason="eos", seconds=1, prompt_tps=130) for r in ["28","43"]*4]
            sample = dict(text=" ".join(map(str, range(1,33))), prompt_tokens=35, native_generated_tokens=64,
                          finish_reason="length", seconds=8/n, prompt_tps=150, response_tps=10*n)
            worker.complete.side_effect = rows + [sample]*4
            return worker
        runtime.select.side_effect = select
        with patch.object(compute, "StudioModels", return_value=runtime):
            for kind, policy, count in (("cpu", "cpu", 3), ("gpu", "full", 1), ("cpu-gpu", "fit", 3)):
                report = compute.run(kind, config)
                self.assertEqual(report["status"], "ok", report)
                self.assertEqual(report["metrics"]["placementPolicy"], policy)
                trials = report["metrics"]["trials"]
                self.assertEqual(len(trials), count)
                self.assertEqual(trials[0]["mixed"], kind == "cpu-gpu")
                if count > 1:
                    self.assertTrue(report["metrics"]["observedBenefit"])
                    self.assertEqual([t["threads"] for t in trials], [1, 2, 1])
                self.assertNotIn("1 2 3 4", json.dumps(report))
            self.assertEqual(runtime.close.call_count, 8)


if __name__ == "__main__":
    unittest.main()
