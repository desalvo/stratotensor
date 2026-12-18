# SPDX-License-Identifier: EUPL-1.2
from contextlib import contextmanager
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import autodetect as auto
from packed_options import verify_gpu_result
from reference_service import Unavailable, Worker


class Discovery(unittest.TestCase):
    def test_phoenix(self):
        node = dict(node="accel0", driver="amdxdna", rw=True)
        host = auto.identify("x86_64", "AMD Ryzen 9 7940HS w/ Radeon 780M Graphics",
                             " Name: gfx1103\n", "", [node])
        self.assertIn("780M", host["gpus"][0])
        self.assertEqual(host["candidates"], [("hip", "gfx1103", 0)])
        self.assertIn("XDNA", host["npus"][0])
        hidden = auto.identify("x86_64", host["cpu"], "", "", [])
        self.assertFalse(hidden["candidates"] or hidden["npus"])

    def test_strix_and_ordinal(self):
        item = auto.identify("x86_64", "Ryzen AI Max+ 395", "Name: gfx1030\n Name: gfx1151", "", [])
        self.assertEqual(item["candidates"], [("hip", "gfx1151", 1)])
        self.assertEqual(auto.identify("x86_64", "", "", "", [], ["gfx1151"])["candidates"][0][1], "gfx1151")

    def test_spark(self):
        item = auto.identify("aarch64", "Arm", "", "0, NVIDIA GB10, 12.1", [])
        self.assertEqual(item["candidates"], [("cuda", "sm_121", 0)])
        self.assertFalse(item["npus"])
        self.assertFalse(auto.identify("aarch64", "Arm", "", "0, NVIDIA GB10, 12.0", [])["candidates"])

    def test_receipt(self):
        for api, arch in (("cuda","sm_121"), ("hip","gfx1103"), ("hip","gfx1151")):
            info = {"backend":api+"-ggml-hybrid-reference","packed_kernel":api+"-"+arch,
                    api+"_architecture":arch,api+"_device":0,api+"_runtime_version":10,
                    api+"_driver_version":11,"device_weight_payload_bytes":100,
                    "device_workspace_bytes":10,"device_budget_bytes":512*1024**2,
                    "weight_payload_bytes":100,"kv_payload_bytes":8,"vocab":32}
            verify_gpu_result(info,api,arch,0,512)
            with self.assertRaises(ValueError):
                verify_gpu_result(info,api,arch,1,512)
            worker = Worker.__new__(Worker)
            worker.ready_info=info
            row=dict(info,resident=True,load_seconds=0,tokens=[1],prefill_and_generate_seconds=1.0)
            for value in (0,False,None):
                with self.assertRaises(Unavailable):
                    worker.validate_result(dict(row,gpu_projections=value),1)
            worker.validate_result(dict(row,gpu_projections=12),1)

    def test_selection(self):
        self.assertIsNone(auto.choose(1, [("cuda", 1.5), ("hip", 0.96)]))
        self.assertEqual(auto.choose(1, [("cuda", .7), ("hip", .6)]), "hip")

    def test_failure_modes(self):
        @contextmanager
        def factory(_):
            class Ref:
                def generate(self,*args):
                    return {"tokens":[0]}
            yield Ref()
        host = {"candidates":[("hip","gfx1151",0)]}
        with patch.object(auto,"compile_device",side_effect=ValueError("test rejection")):
            self.assertIsNone(auto.select(None,None,host,"auto",factory)[0])
            with self.assertRaises(RuntimeError):
                auto.select(None,None,host,"hip",factory)


if __name__ == "__main__":
    unittest.main()
