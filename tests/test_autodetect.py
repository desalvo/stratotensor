# SPDX-License-Identifier: EUPL-1.2
from contextlib import contextmanager
import json
import tempfile
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import autodetect as auto
from packed_options import verify_gpu_result
from reference_service import Unavailable, Worker


class Discovery(unittest.TestCase):
    def test_packaged_hip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "plugins/native-hip/gfx1151"
            folder.mkdir(parents=True)
            manifest = folder.parent / "plugin.json"
            manifest.write_text(json.dumps(dict(id="native-hip", protocol=1, architectures=["gfx1151"])))
            for name in ("bench", "decoder"):
                (folder/name).touch(mode=0o755)
            with patch.object(auto, "require_hip") as access, patch.object(auto, "hip_sdk") as sdk:
                self.assertEqual(auto.compile_device(root, root, "hip", "gfx1151"), folder)
                access.assert_called_once()
                sdk.assert_not_called()
                manifest.unlink()
                with self.assertRaisesRegex(ValueError, "stratotensor-plugin-native-hip"):
                    auto.compile_device(root, root, "hip", "gfx1151")
                sdk.assert_not_called()

    def test_hip_sdk(self):
        with tempfile.TemporaryDirectory() as tmp:
            opt, usr = Path(tmp)/"opt", Path(tmp)/"usr"
            def compiler(root):
                path = root/"bin/hipcc"
                path.parent.mkdir(parents=True)
                path.touch()
                return path
            first = opt/"rocm-7.2.4"
            tool = compiler(first)
            with patch.dict(auto.os.environ, ROCM_PATH=str(opt/"rocm")):
                sdk, report = auto.hip_sdk(opt, usr)
                self.assertIsNone(sdk)
                self.assertIn(str(tool), report["checked"])
                tool.chmod(0o700)
                self.assertEqual(auto.hip_sdk(opt, usr)[0], first)
                other = compiler(usr)
                other.chmod(0o700)
                self.assertIn("multiple", auto.hip_sdk(opt, usr)[1]["error"])
                other.unlink()
                other.symlink_to(tool)
                self.assertEqual(auto.hip_sdk(opt, usr)[0], first)
                (opt/"rocm").symlink_to(first)
                self.assertEqual(auto.hip_sdk(opt, usr)[0], opt/"rocm")
                auto.os.environ["ROCM_PATH"] = str(opt/"missing")
                self.assertIsNone(auto.hip_sdk(opt, usr)[0])
                auto.os.environ["ROCM_PATH"] = str(usr)
                self.assertEqual(auto.hip_sdk(opt, usr)[0], usr)

    def test_accelerator_host_flags(self):
        for machine in ("x86_64", "aarch64"):
            with patch.object(auto.platform, "machine", return_value=machine):
                for main in ("hip_bench", "decode_model"):
                    flags = ["--offload-arch=gfx1151", "-DSTRATO_HAS_HIP"]
                    cmd = auto.host_command(Path("/native"), main, flags)
                    self.assertEqual("-mno-fma" in cmd, machine == "x86_64")
                    self.assertIn("-ffp-contract=off", cmd)
                    self.assertIn(flags[1], cmd)
                    self.assertNotIn(flags[0], cmd)
                    self.assertIn(Path("/native/src/"+main+".cpp"), cmd)

    def test_hip_build_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"COMMIT").write_text("a"*40)
            (root/"native/src").mkdir(parents=True)
            (root/"native/src/hip_matrix.hip").touch()
            sdk = root/"rocm-7.2.4"
            (sdk/"bin").mkdir(parents=True)
            compiler = sdk/"bin/hipcc"
            compiler.touch()
            compiler.chmod(0o700)
            with patch.object(auto, "require_hip"), patch.object(auto, "hip_sdk", return_value=(sdk, {})), \
                    patch.object(auto.shutil, "which", return_value="/usr/bin/g++"), \
                    patch.object(auto.subprocess, "run") as run:
                result = auto.compile_device(root, root, "hip", "gfx1151")
                self.assertEqual(run.call_count, 5)
                for call in run.call_args_list:
                    self.assertEqual(call.kwargs["env"]["ROCM_PATH"], str(sdk))
                    if call.args[0][0] == compiler:
                        self.assertNotIn("-mno-fma", call.args[0])
                self.assertIn(str(sdk/"lib"), run.call_args.args[0])
                self.assertEqual(auto.compile_device(root, root, "hip", "gfx1151"), result)
                self.assertEqual(run.call_count, 5)
                auto.os.utime(compiler, (1234, 1234))
                self.assertNotEqual(auto.compile_device(root, root, "hip", "gfx1151"), result)

    def test_cpu_tuning(self):
        def fake_profile(factory, target, reference):
            count = factory(None)
            self.assertLessEqual(count, 12)
            if count == 8:
                raise ValueError("mismatch")
            return {}, {4: .5, 12: .1}[count], {}
        with patch.object(auto, "profile", side_effect=fake_profile):
            choice, cost, _ = auto.tune_threads(lambda _, threads: threads, {}, 2, .6, 12)
            self.assertEqual((choice, cost), (12, .1))
            self.assertIsNone(auto.choose(cost, [("hip", .4)]))

    def test_accel_sysfs_only(self):
        import activity
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dev = root/"accel/accel0/device"
            dev.mkdir(parents=True)
            (dev/"driver").symlink_to("/drivers/amdxdna")
            (dev/"npu_busy_percent").write_text("17")
            row, = activity.nodes(root/"missing", root)
            self.assertFalse(row["present"])
            self.assertEqual(row["busy"],17)
            (dev/"npu_busy_percent").write_text("102")
            self.assertNotIn("busy", activity.nodes(root/"missing", root)[0])
            p = root/"42"
            (p/"fdinfo").mkdir(parents=True)
            (p/"stat").write_text("42 (fixture) "+"1 "*20)
            (p/"fdinfo/6").write_text("drm-driver: amdxdna_accel_driver\ndrm-client-id: 4\ndrm-engine-amdxdna_accel_driver: 18 ns\n")
            self.assertEqual(list(activity.counters(42,root)[2].values()),[18])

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

    def test_plugin_protocol_and_vendor(self):
        import gpu_plugins
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for api, arch in (("cuda", "sm_89"), ("hip", "gfx1151")):
                folder = root / ("plugins/llamacpp-" + api)
                folder.mkdir(parents=True)
                manifest = folder / "plugin.json"
                worker = folder / ("llama-server-" + api)
                worker.touch(mode=0o755)
                for protocol in (2, 1):
                    manifest.write_text(json.dumps(dict(id=folder.name, protocol=protocol, architectures=[arch])))
                    available = gpu_plugins.discover(root)
                    self.assertEqual(("llamacpp", api, arch) in available, protocol == 1)
                worker.unlink()
                worker.symlink_to(sys.executable)
                self.assertNotIn(("llamacpp", api, arch), gpu_plugins.discover(root))
        report = auto.identify("x86_64", "host", "", "1, NVIDIA GPU, 8.9", [])
        self.assertIn(("cuda", "sm_89", 1), report["candidates"])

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
                    return {"prompt_token_ids":[0], "tokens":[0]}
            yield Ref()
        host = {"candidates":[("hip","gfx1151",0)]}
        with patch.object(auto,"compile_device",side_effect=ValueError("test rejection")):
            self.assertIsNone(auto.select(None,None,host,"auto",factory)[0])
            with self.assertRaises(RuntimeError):
                auto.select(None,None,host,"hip",factory)


def bench(api="hip", arch="gfx1151"):
    return [dict(classification=f"physical-{api}-projector-candidate", architecture=arch,
                 device=0, device_budget_bytes=512*1024**2)] + [
        dict(classification=f"physical-{api}-synthetic-projection", ggml_type=i, equal=True)
        for i in (0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14)]


class Panel(unittest.TestCase):
    def run_probe(self, requested="auto", duration=0.5, fault=None, rows=None, free_mib=768):
        clock = [0]
        self.evidence = {}
        self.calls = []
        calls = self.calls

        @contextmanager
        def factory(target):
            class Engine:
                def generate(self, op, prompt, n):
                    calls.append((bool(target), op, prompt))
                    clock[0] += duration if target else 1.0
                    result = dict(prompt_token_ids=[len(prompt)], tokens=[1, 2], gpu_projections=3)
                    if target and op == "chatml" and fault:
                        result.update(fault)
                    return result
            yield Engine()
        with patch.object(auto, "compile_device", return_value=Path("/fixture")), \
             patch.object(auto.memory, "available", return_value=2**32), \
             patch.object(auto.memory, "policy", return_value=dict(capMiB=1024, reserveMiB=256)), \
             patch.object(auto.subprocess, "check_output", return_value=json.dumps(
                 dict(device=0, free=free_mib*1024**2, total=2**32))), \
             patch.object(auto.subprocess, "run") as proc, \
             patch.object(auto.time, "perf_counter", side_effect=lambda: clock[0]):
            proc.return_value.stdout = "\n".join(map(json.dumps, bench() if rows is None else rows))
            return auto.select(None, None, {"candidates":[("hip","gfx1151",0)]}, requested,
                               factory, evidence=self.evidence)[0]

    def test_dynamic_memory(self):
        self.assertIsNone(self.run_probe(free_mib=256))
        self.assertEqual(self.evidence["candidates"][0]["stage"], "memory")
        self.assertIsNone(self.run_probe(free_mib=640))
        self.assertEqual(self.evidence["candidates"][0]["stage"], "projections")
        rows = bench()
        rows[0]["device_budget_bytes"] = 384 * 1024**2
        self.assertEqual(self.run_probe(rows=rows, free_mib=640)[0], "hip")
        self.assertEqual(self.evidence["candidates"][0]["memory"]["budgetMiB"], 384)

    def test_select_and_measure(self):
        self.assertEqual(self.run_probe()[:3], ("hip", "gfx1151", 0))
        self.assertEqual(len(self.calls), 24)
        self.assertEqual(len({prompt for _, _, prompt in self.calls}), 3)
        self.assertEqual(sum(op == "chatml" for _, op, _ in self.calls), 8)
        row, = self.evidence["candidates"]
        self.assertEqual(row["gpu_projections"], 36)
        self.assertEqual(row["verified_formats"], 11)
        self.assertEqual(row["reduction_percent"], 50)
        self.assertEqual(set(row["median_ms"]), {"short","unicode","records"})
        self.assertEqual(self.evidence["selected"]["device"], 0)

    def test_refuse_divergence_or_missing_receipt_on_long_prompt(self):
        for fault in (dict(tokens=[1, 9]), dict(prompt_token_ids=[99]), dict(gpu_projections=0)):
            self.assertIsNone(self.run_probe(fault=fault))
            self.assertEqual(self.evidence["candidates"][0]["stage"], "generation")
            self.assertEqual(self.evidence["selected"], "cpu")
            with self.assertRaises(RuntimeError):
                self.run_probe("hip", fault=fault)

    def test_reject_incomplete_or_wrong_projection_receipts(self):
        for row in (None, {}, dict(bench()[1], ggml_type=False), bench()[2], dict(bench()[1], equal=1)):
            rows = bench()
            rows[1] = row
            self.assertIsNone(self.run_probe(rows=rows))
            self.assertEqual(len(self.calls), 12)
        auto.check_projection(bench("cuda", "sm_121"), "cuda", "sm_121", 0)
        with self.assertRaises(ValueError):
            auto.check_projection(bench(), "cuda", "sm_121", 0)

    def test_cpu_and_explicit_modes(self):
        self.assertIsNone(self.run_probe("cpu"))
        self.assertEqual(len(self.calls), 12)
        self.assertIsNone(self.run_probe(duration=1.1))
        self.assertEqual(self.run_probe("hip", duration=1.1)[0], "hip")
        self.assertIsNone(auto.choose(100, [("hip",95)]))
        with self.assertRaises(ValueError):
            self.run_probe("cuda")

    def test_no_probing_for_normal_cpu_start(self):
        for requested in ("auto", "cpu"):
            self.assertIsNone(auto.select(None, None, {"candidates":[]}, requested, None)[0])


if __name__ == "__main__":
    unittest.main()
