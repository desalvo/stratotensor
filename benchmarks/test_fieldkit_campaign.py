# SPDX-License-Identifier: EUPL-1.2
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks/fieldkit"))
import campaign as kit
import qwen_download


class Campaign(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(patch.dict(os.environ, STRATO_GPU_MAX_MIB="0", STRATO_GPU_RESERVE_MIB="256"))
        (self.home / "COMMIT").write_text("a" * 40)
        self.args = SimpleNamespace(model=None, state=self.home, threads=8, budget_mib=40960,
                                    self_test=False, timeout=60, catalog=None)

    def test_inventory(self):
        for names in ([], [kit.PAIRED[0]], ["Qwen3-32B-Q4_K_M"], list(kit.PAIRED)):
            plan = list(kit.plan(names, names, False))
            self.assertTrue(set(kit.KINDS) <= {kind for kind, *_ in plan})
            self.assertEqual(len(plan), len(set(plan)))
            self.assertEqual(sum(kind == "npu" for kind, *_ in plan), 1)
            for kind, model, reason in plan:
                if "gpu-npu" in kind and not reason:
                    self.assertIn(model, kit.PAIRED)
        self.assertEqual(list(kit.plan([], [], True)), [("cpu-kernel", None, None)])

    def test_operator_and_stored_limits_are_never_relaxed(self):
        path = self.home / "config"
        path.write_text("STRATO_GPU_RESERVE_MIB=1024\nSTRATO_GPU_MAX_MIB=8000\nOTHER=$(exit 1)\n")
        self.assertEqual(kit.limits(9000, self.home, path), (8000, 1024))
        (self.home / "gpu-limit-mib").write_text("3000")
        self.assertEqual(kit.limits(9000, self.home, path), (3000, 1024))
        self.assertEqual(kit.limits(100, self.home, path), (100, 1024))
        path.write_text("STRATO_GPU_MAX_MIB=invalid")
        with self.assertRaises(ValueError):
            kit.limits(9000, self.home, path)

    def test_untrusted_or_private_output(self):
        clean = kit.result("ok", "matched", idsSha256="a"*64, rate=1.5)
        self.assertEqual(kit.validated(json.dumps(clean)), clean)
        for obj in [dict(clean, log="bad"), dict(clean, status="impossible"),
                    dict(clean, reason="user input"), dict(clean, metrics={"dd": "/root/log"}),
                    dict(clean, metrics={"raw": float("inf")}), dict(clean, metrics={"tokens": [10]})]:
            with self.assertRaises(ValueError):
                kit.validated(json.dumps(obj))

    def test_failure_does_not_stop_later_trials(self):
        self.args.model = [kit.PAIRED[0]] * 2
        def fake(kind, config, timeout, sensors):
            if kind == "gpu-kernel":
                raise ValueError("private message")
            if kind == "cpu-gpu":
                return kit.result("inconclusive", "unstable-controls")
            return kit.result("ok", "matched")
        with patch.object(kit, "ROOT", self.home), patch.object(kit, "isolated", fake), \
                patch.object(qwen_download, "ready", return_value=True):
            report, code = kit.campaign(self.args)
        self.assertEqual(code, 1)
        self.assertEqual(report["counts"], dict(ok=7, inconclusive=1, skipped=0, failed=1))
        self.assertEqual(report["results"][-1]["status"], "ok")
        self.assertNotIn("private message", json.dumps(report))

    def test_empty_and_interrupted(self):
        with patch.object(kit, "ROOT", self.home), patch.object(kit, "isolated") as runner:
            runner.return_value = kit.result("skipped", "missing-device")
            report, code = kit.campaign(self.args)
            self.assertEqual(code, 2)
            self.assertEqual(report["counts"]["skipped"], 9)
            runner.side_effect = [kit.result("ok", "passed"), KeyboardInterrupt]
            report, code = kit.campaign(self.args)
            self.assertEqual(code, 130)
            self.assertEqual(len(report["results"]), 2)
            self.assertEqual(report["results"][0]["status"], "ok")

    @unittest.skipUnless(sys.platform == "linux" and os.geteuid() != 0, "EL10 user worker")
    def test_kill_slow_trial_and_read_next_result(self):
        folder = self.home / "bin/x86_64"
        folder.mkdir(parents=True)
        slow = folder / "strato-packed-bench"
        slow.write_text("#!/bin/sh\nsleep 60\n")
        slow.chmod(0o700)
        config = dict(reserve_mib=256, budget_mib=64, catalog=None, root=str(self.home))
        timed = kit.isolated("cpu-kernel", config, 0.3, kit.Sensors(self.home))
        self.assertEqual(timed["reason"], "timeout")
        slow.write_text("""#!/bin/sh
echo '{"avx2_supported":false}'
""")
        row = kit.isolated("cpu-kernel", config, 10, kit.Sensors(self.home))
        self.assertEqual(row["reason"], "avx2-unavailable")

    def test_optional_peaks_are_filtered(self):
        hw = self.home / "hwmon/hwmon0"
        hw.mkdir(parents=True)
        (hw / "name").write_text("amdgpu")
        temp = hw / "temp1_input"
        temp.write_text("52000")
        sensors = kit.Sensors(self.home)
        for value in ("52000", "65000", "invalid", "900000", "53000"):
            temp.write_text(value)
            sensors.sample()
        self.assertEqual(sensors.peaks, {"amdgpuMilliCelsius": 65000})

    def test_real_hip_protocol_requires_all_formats_and_checks(self):
        identity = dict(architecture="gfx1151", device=0)
        rows = [dict(ggml_type=t, equal=True) for t in (0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14)]
        import gpu_plugins
        with patch.object(gpu_plugins, "discover", return_value={("native","hip","gfx1151"):self.home}), \
                patch.object(kit.device_memory, "probe", return_value={"budgetMiB":16}), \
                patch.object(subprocess, "run") as process:
            for n, expected in ((11, "ok"), (10, "failed")):
                data = b"\n".join(json.dumps(r).encode() for r in [identity] + rows[:n])
                process.return_value = SimpleNamespace(stdout=data, stderr=b"")
                report = kit.gpu_kernel(dict(root=str(self.home), state=str(self.home),
                                             arch="gfx1151", device=0, threads=4))
                self.assertEqual(report["status"], expected)
                self.assertEqual(process.call_args.kwargs["env"]["STRATO_GPU_CPU_OVERLAP"], "1")


if __name__ == "__main__":
    unittest.main()
