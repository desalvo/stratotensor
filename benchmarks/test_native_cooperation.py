# SPDX-License-Identifier: EUPL-1.2
from copy import deepcopy
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "qwen"))
import native_cooperation as trial
import cpu_scaling


def arm(speed, threads=1, stride=0, overlap=False):
    row = dict(idsSha256="a", medianDecodeTps=speed, medianFirstSeconds=1,
               medianTotalSeconds=1+31/speed, medianWallSeconds=1.1+31/speed,
               minDecodeOverlaps=31 if overlap else 0)
    return dict(samples=[row, dict(row, idsSha256="b")], device={"device_budget_bytes": 1},
                placement={"gpu_cpu_matrices": 1+stride}, settings=trial.setting(threads, stride, overlap))


class Cooperation(unittest.TestCase):
    def setUp(self):
        self.arms = dict(original=arm(10), replay=arm(10.2), keys=arm(10.4, 4, 4), mixed=arm(12, 4, 4, True))

    def test_require_matched_controls(self):
        self.assertEqual(trial.decide(self.arms), ("observed-benefit", "mixed"))
        for key, value in (("idsSha256", "d"), ("medianDecodeTps", 10.8), ("minDecodeOverlaps", 0),
                           ("medianTotalSeconds", 6), ("medianWallSeconds", 5), ("medianFirstSeconds", 1.08)):
            bad = deepcopy(self.arms)
            bad["mixed"]["samples"][1][key] = value
            self.assertEqual(trial.decide(bad), ("keep-original", None))
        self.arms["mixed"]["placement"]["gpu_cpu_matrices"] += 1
        self.assertIsNone(trial.decide(self.arms)[1])

    def test_drift_and_existing_spill(self):
        self.arms.update(threaded=arm(12.1, 3), overlap=arm(14, 3, 0, True))
        self.assertEqual(trial.decide(self.arms)[1], "overlap")
        self.arms["replay"] = arm(15)
        self.assertEqual(trial.decide(self.arms), ("unstable-controls", None))
        self.arms["replay"]["device"]["device_budget_bytes"] += 1
        self.assertEqual(trial.decide(self.arms), ("device-or-budget-changed", None))

    def test_no_device_access_or_mutation_when_limited(self):
        with patch.object(trial.service, "cpu_limit", return_value=1), patch.object(trial.gpu_plugins, "discover") as scan:
            self.assertEqual(trial.run(type("Args", (), dict(threads=4)))["status"], "insufficient-cpus")
            scan.assert_not_called()
        before = dict(os.environ)
        with self.assertRaises(RuntimeError), trial.options(trial.setting(4, 2, True)):
            self.assertEqual(os.environ["STRATO_GPU_CPU_THREADS"], "4")
            raise RuntimeError
        self.assertEqual(dict(os.environ), before)

    def test_digests_only(self):
        class Engine:
            def generate(self, op, prompt, n):
                return dict(tokens=list(range(n)), prompt_token_ids=[10], text="private",
                            resident=True, cancelled=False, finish_reason="length", gpu_projections=100,
                            gpu_cpu_overlap=32, gpu_cpu_overlap_decode=31, decode_seconds=3.1,
                            first_token_seconds=1, prefill_and_generate_seconds=4.1)
        result = trial.sample(Engine(), trial.TASKS[0], True)
        self.assertNotIn("private", str(result))
        self.assertNotIn("tokens", result)
        self.assertEqual(result["medianDecodeTps"], 10)
        with self.assertRaises(ValueError):
            trial.sample(Engine(), trial.TASKS[0], False)

    def test_warmup_and_first_token_excluded(self):
        row = dict(tokens=list(range(16)), cancelled=False, resident=True, first_token_seconds=0.1,
                   decode_seconds=3, prefill_and_generate_seconds=3.1)
        base = cpu_scaling.summarize([dict(row, decode_seconds=100), row, row, row])
        self.assertEqual(base["medianDecodeTps"], 5)
        fast = dict(base, medianDecodeTps=7, medianTotalSeconds=2.3)
        self.assertTrue(cpu_scaling.comparison([base, base], fast, 4)["observedBenefit"])
        self.assertFalse(cpu_scaling.comparison([base, fast], fast, 4)["observedBenefit"])
        with self.assertRaises(ValueError):
            cpu_scaling.comparison([base, base], dict(fast, tokens=[0]), 4)
        with self.assertRaises(ValueError):
            cpu_scaling.summarize([row, row, row, dict(row, decode_seconds=float("inf"))])


if __name__ == "__main__":
    unittest.main()
