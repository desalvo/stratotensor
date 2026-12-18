# SPDX-License-Identifier: EUPL-1.2
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from activity import Meter


class TestMeter(unittest.TestCase):
    @patch("activity.time.monotonic", side_effect=[1, 2, 3, 4, 5])
    def test_accounting(self, _):
        with tempfile.TemporaryDirectory() as work:
            proc = Path(work)
            path = proc / "42"
            fd = path / "fdinfo"
            fd.mkdir(parents=True)
            def update(value, start=1):
                (path / "stat").write_text("42 (name ) test) " + "0 " * 19 + str(start))
                for i in ("1", "2"):
                    (fd / i).write_text("drm-driver: amdxdna_accel_driver\ndrm-client-id: 17\n"
                                       f"drm-engine-npu: {value} ns\n")
                (fd / "3").write_text("drm-driver: amdgpu\ndrm-client-id: 17\n"
                                      f"drm-engine-compute: {2*value} ns\ndrm-engine-capacity-gfx: 1\n")
            meter = Meter(42, proc)
            update(100)
            self.assertIsNone(meter.sample()["npu_ms"])
            update(1000100)
            sample = meter.sample()
            self.assertEqual((sample["gpu_ms"], sample["npu_ms"]), (2, 1))
            idle = meter.sample()
            self.assertEqual(idle["npu_ms"], 0)
            self.assertEqual(idle["npu_total_ms"], 1)
            update(1)
            self.assertIsNone(meter.sample()["npu_ms"])
            update(1000001, 2)
            self.assertIsNone(meter.sample()["npu_ms"])
            self.assertIsNone(Meter(99, proc).sample()["gpu_ms"])


if __name__ == "__main__":
    unittest.main()
