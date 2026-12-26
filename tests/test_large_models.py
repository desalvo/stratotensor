# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual Studio loader with bounded GGUF directories and projected weights."""
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import device_memory as memory
import qwen_catalog as catalog
import qwen_download as download
import studio_bundled as bundled
import studio_models as studio
from reference_service import BadRequest, HipBenchmarkError, Unavailable

MIB = memory.MIB
NAME = "Local-dense-70B"


def string(value):
    raw = value.encode()
    return struct.pack("<Q", len(raw)) + raw


def gguf(i=0, parts=1, arch="llama", custom=None):
    fields = {"split.no": i, "split.count": parts, "split.tensors.count": parts} if parts > 1 else {}
    if not i:
        fields.update({"general.architecture": arch, arch+".block_count": 80,
                       arch+".embedding_length": 8192, arch+".attention.head_count": 64,
                       arch+".attention.head_count_kv": 8, arch+".context_length": 8192})
    fields.update(custom or {})
    raw = struct.pack("<4sIQQ", b"GGUF", 3, 1, len(fields)+1)
    raw += string("tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 2) + string("a") + string("μ")
    for key, value in fields.items():
        raw += string(key)
        if isinstance(value, str):
            raw += struct.pack("<I", 8) + string(value)
        elif key in ("split.no", "split.count"):
            raw += struct.pack("<IH", 2, value)
        else:
            raw += struct.pack("<II", 4, value)
    # A single FP32 tensor in each part. Only the metadata and file extent
    # are used to size weights and KV. These are not runnable model weights.
    raw += string("tensor"+str(i)) + struct.pack("<IQIQ", 1, 16, 0, 0)
    return raw + bytes((-len(raw)) % 32 + 64)


class LargeModels(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.folder = download.location(self.root, NAME)
        self.folder.mkdir()
        self.manifest = self.root / "pins.json"
        self.entries = []
        self.paths = []
        for i in range(2):
            blob = gguf(i, 2)
            path = self.folder / f"dense-{i+1:05}-of-00002.gguf"
            path.write_bytes(blob)
            self.paths.append(path)
            self.entries.append(dict(file=path.name, bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest()))
        self.manifest.write_text(json.dumps({NAME: self.entries}))
        pins = catalog.local_catalog(self.manifest)
        self.enterContext(patch.dict(catalog.LOCAL, pins))
        self.enterContext(patch.dict(catalog.LARGE, pins))
        self.enterContext(patch.dict(os.environ, STRATO_GPU_RESERVE_MIB="256", STRATO_GPU_MAX_MIB="0"))

    def test_operator_configuration_is_opt_in(self):
        code = ("import sys; sys.path.insert(0,sys.argv[1]); import qwen_catalog as c; "
                "print(','.join(c.LOCAL))")
        for value, expected in ((None, ""), (str(self.manifest), NAME)):
            env = dict(os.environ)
            env.pop("STRATO_LOCAL_GGUF_CATALOG", None)
            if value:
                env["STRATO_LOCAL_GGUF_CATALOG"] = value
            result = subprocess.check_output([sys.executable, "-IB", "-c", code, TOOLS], env=env, text=True)
            self.assertEqual(result.strip(), expected)

    def test_manifest_rejects_bad_names_pins_order_and_sizes(self):
        a,b = self.entries
        for items in ([], [b,a], [a,a], [dict(a, file="../weights.gguf")],
                      [dict(a, sha256="x"*64)], [dict(a, bytes=True)], [dict(a, bytes=2**39)],
                      [a,dict(b,file="other-00002-of-00002.gguf")]):
            self.manifest.write_text(json.dumps({NAME:items}))
            with self.assertRaises(ValueError):
                catalog.local_catalog(self.manifest)
        for name in ("Qwen3-4B-Q4_K_M", "Local-../x", "Local-", "lemonade/name"):
            self.manifest.write_text(json.dumps({name:[a]}))
            with self.assertRaises(ValueError):
                catalog.local_catalog(self.manifest)
        self.manifest.write_text('{"Local-x":[], "Local-x":'+json.dumps([a])+'}')
        with self.assertRaises(ValueError):
            catalog.local_catalog(self.manifest)

    def test_untrusted_or_linked_manifest(self):
        self.manifest.chmod(0o666)
        with self.assertRaises(ValueError):
            catalog.local_catalog(self.manifest)
        self.manifest.chmod(0o600)
        link = self.root / "linked"
        link.symlink_to(self.manifest)
        with self.assertRaises(OSError):
            catalog.local_catalog(link)

    def test_offline_socket_allowance_is_local_to_one_worker(self):
        obj = object.__new__(bundled.Bundled)
        peer = object.__new__(bundled.Bundled)
        with patch.object(bundled.Bundled,"connection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"{}"
            obj.generation_timeout = 600
            obj.request("/chat/completions", {"model":"fixture"})
            connect.assert_called_with(600)
            obj.request("/health")
            connect.assert_called_with(3)
            peer.request("/chat/completions", {"model":"fixture"})
            connect.assert_called_with(180)

    def test_dense_and_moe_cache_bounds(self):
        layout = catalog.gguf_plan(self.paths)
        self.assertEqual(layout["kvMiB"], 1280)
        self.assertEqual(layout["weightsBytes"], sum(p.stat().st_size for p in self.paths))
        self.assertEqual(memory.gguf_policy(self.root, False, layout)["reserveMiB"], 256 + 1024 + 1280)
        self.paths[0].write_bytes(gguf(0, 2, "qwen3moe", {
            "qwen3moe.expert_count":128, "qwen3moe.expert_used_count":4,
            "qwen3moe.attention.key_length":64, "qwen3moe.attention.value_length":128}))
        moe = catalog.gguf_plan(self.paths)
        self.assertEqual(moe["kvMiB"], 960)
        self.assertEqual(memory.gguf_policy(self.root, False, moe)["reserveMiB"], 256 + 4096 + 960)

    def test_quantized_cache_and_long_context(self):
        for context in (1024, 2048, 4096, 8192):
            plan = catalog.gguf_plan(self.paths, context=context, cache="q8_0")
            self.assertEqual((plan["kvMiB"], plan["f16MiB"]), (170*context//1024, 320*context//1024))
        for ctx, cache in ((0,"f16"), (16384,"f16"), (4096.0,"f16"), (1024,"auto")):
            with self.assertRaises(ValueError):
                catalog.gguf_plan(self.paths, context=ctx, cache=cache)
        for key in ("key_length", "value_length"):
            self.paths[0].write_bytes(gguf(0, 2, custom={"llama.attention."+key: 127}))
            with self.assertRaises(ValueError):
                catalog.gguf_plan(self.paths, cache="q8_0")

    def test_cache_opt_in_precedes_hash_and_placement(self):
        # 8192 tokens in Q8_0 fit, while 8192 tokens in F16 exceed the pool.
        process = Mock()
        process.poll.return_value = None
        process.stdout = io.BytesIO(b"offloaded 48/81 layers to GPU\nROCm0 model buffer size = 200.00 MiB\n"
                                    b"constructing llama_context\n")
        with patch.dict(os.environ, STRATO_GGUF_CONTEXT="8192", STRATO_GGUF_KV="f16"), \
                patch("device_memory.available",return_value=3000*MIB), \
                patch("studio_bundled.subprocess.run") as probe, \
                patch("studio_bundled.subprocess.Popen", return_value=process) as launch, \
                patch.object(bundled.Bundled, "request", return_value={"status":"ok"}):
            with patch("studio_bundled.verified_path") as verify:
                with self.assertRaises(Unavailable):
                    bundled.Bundled(self.root, NAME, 1)
                for key, value in (("STRATO_GGUF_CONTEXT", "9000"), ("STRATO_GGUF_KV", "Q4")):
                    with patch.dict(os.environ, {key:value}), self.assertRaises(Unavailable):
                        bundled.Bundled(self.root, NAME, 1)
                verify.assert_not_called()
                launch.assert_not_called()
            os.environ["STRATO_GGUF_KV"] = "q8_0"
            probe.return_value = subprocess.CompletedProcess([], 0, b"ROCm0: GPU (114688 MiB, 110000 MiB free)")
            worker = bundled.Bundled(self.root, NAME, 1, target=("hip","gfx1151",0),
                                     payload=sum(p.stat().st_size for p in self.paths), fit={})
            try:
                cmd = launch.call_args.args[0]
                for arg, expected in (("--ctx-size","8192"), ("--fit-ctx","8192"),
                                      ("--cache-type-k","q8_0"), ("--cache-type-v","q8_0"),
                                      ("--flash-attn","on")):
                    self.assertEqual(cmd.count(arg), 1)
                    self.assertEqual(cmd[cmd.index(arg)+1], expected)
                self.assertEqual(worker.fit["limit"], 3000-256-1024-1360)
                self.assertEqual(worker.layout["cache"], "q8_0")
                audit, _ = bundled.admission_layout(self.root, NAME, audit=True)
                self.assertEqual(audit, catalog.gguf_plan(self.paths))
            finally:
                process.poll.return_value = 0
                worker.close()

    def test_full_offload_requires_sum_of_all_device_buffers(self):
        for layers, limit, failure in ((81, 42000, None), (81, 41999, "budget"), (80, 42000, "placement")):
            worker = object.__new__(bundled.Bundled)
            worker.device = "CUDA0"
            worker.placement_limit = limit
            worker.failure = None
            worker.layers = worker.total_layers = worker.buffer_mib = 0
            worker.confirmed = bundled.threading.Event()
            worker.process = Mock(stdout=io.BytesIO(
                f"offloaded {layers}/81 layers to GPU\nCUDA0 model buffer size = 40000.00 MiB\n"
                "CUDA1 model buffer size = 2000.00 MiB\nCUDA0 model buffer size = 2000.00 MiB\n"
                "constructing llama_context\n".encode()))
            worker.read_placement()
            self.assertTrue(worker.confirmed.is_set())
            self.assertEqual(worker.buffer_mib, 42000)
            self.assertEqual(worker.failure, failure)

    def test_dense_qwen3_single_file_planner(self):
        for layers, heads, width in ((36, 32, 4096), (40, 40, 5120)):
            self.paths[0].write_bytes(gguf(arch="qwen3", custom={
                "qwen3.block_count":layers, "qwen3.attention.head_count":heads,
                "qwen3.embedding_length":width, "qwen3.attention.key_length":128,
                "qwen3.attention.value_length":128}))
            raw = subprocess.check_output([sys.executable, "-IB", TOOLS/"qwen_catalog.py", self.paths[0]])
            data = json.loads(raw)
            self.assertTrue(data["metadataOnly"])
            self.assertEqual(data["kvMiB"], layers*16)

    def test_bound_auto_fit_launch_on_projected_large_payloads(self):
        # Keep real pinned shard checks. Simulate the full file extents and
        # validate actual server arguments and the placement receipt.
        for payload, arch, active in ((42000, "llama", 0), (70000, "qwen3moe", 4)):
            plan, actual = bundled.admission_layout(self.root, NAME)
            plan.update(weightsBytes=payload*MIB, architecture=arch, experts=128 if active else 0,
                        activeExperts=active)
            self.assertLess(actual, MIB)
            process = Mock()
            process.poll.return_value = None
            process.stdout = io.BytesIO(b"offloaded 48/81 layers to GPU\n"
                                         b"ROCm0 model buffer size = 39800.00 MiB\n"
                                         b"constructing llama_context\n")
            with patch("studio_bundled.admission_layout", return_value=(plan, payload*MIB)), \
                    patch("studio_bundled.installed_bytes", return_value=payload*MIB), \
                    patch("device_memory.available",return_value=100000*MIB), \
                    patch.dict(os.environ, STRATO_GPU_MAX_MIB="40960"), \
                    patch("studio_bundled.subprocess.run") as probe, \
                    patch("studio_bundled.subprocess.Popen", return_value=process) as launch, \
                    patch.object(bundled.Bundled, "request", return_value={"status":"ok"}):
                probe.return_value = subprocess.CompletedProcess([], 0, b"ROCm0: GPU (114688 MiB, 110000 MiB free)")
                worker = bundled.Bundled(self.root, NAME, 1, target=("hip","gfx1151",0),
                                         payload=payload*MIB, fit={})
                cmd = launch.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--model")+1], str(self.paths[0]))
                self.assertEqual(cmd[cmd.index("--fit-target")+1], "69040")
                self.assertEqual(cmd[cmd.index("--fit-ctx")+1], "4096")
                self.assertEqual(cmd[cmd.index("--cache-type-v")+1], "f16")
                self.assertNotIn("--gpu-layers", cmd)
                self.assertEqual((worker.layers, worker.total_layers), (48, 81))
                process.poll.return_value = 0
                worker.close()

    def test_bad_geometry_and_truncated_shards(self):
        for paths in (self.paths[:1], self.paths[::-1], self.paths*2):
            with self.assertRaises(ValueError):
                catalog.gguf_plan(paths)
        for fields in ({"llama.attention.head_count_kv": 0}, {"llama.attention.head_count_kv": 7},
                       {"llama.context_length": 2048}, {"llama.block_count": 999999},
                       {"split.tensors.count": 3}, {"general.architecture":"unknown"}):
            self.paths[0].write_bytes(gguf(0, 2, custom=fields))
            with self.assertRaises(ValueError):
                catalog.gguf_plan(self.paths)
        for blob in (gguf(0, 2)[:111], b"GGUF"+bytes(500), gguf(0, 2)[:24]+b"\xff"*128):
            self.paths[0].write_bytes(blob)
            with self.assertRaises(ValueError):
                catalog.gguf_plan(self.paths)

    def test_bounded_cpu_loader_and_fresh_hash(self):
        with patch("device_memory.available", return_value=3000*MIB), \
                patch("studio_bundled.subprocess.Popen") as launch, \
                patch.object(bundled.Bundled, "request", return_value={"status":"ok"}):
            launch.return_value.poll.return_value = None
            model = bundled.Bundled(self.root, NAME, 1)
            cmd = launch.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--model")+1], str(self.paths[0]))
            self.assertEqual(cmd[cmd.index("--cache-type-k")+1], "f16")
            self.assertEqual(model.layout["kvMiB"], 1280)
            launch.return_value.poll.return_value = 0
            model.close()
            # Same length, altered payload.
            data = self.paths[1].read_bytes()
            self.paths[1].write_bytes(data[:-1]+b"x")
            with self.assertRaises(Unavailable):
                bundled.Bundled(self.root, NAME, 1)
            self.assertEqual(launch.call_count, 1)

    def test_reject_undersized_host_and_altered_parts_before_launch(self):
        with patch("studio_bundled.subprocess.Popen") as launch:
            for room in (None, 2560*MIB):
                with patch("device_memory.available", return_value=room), self.assertRaises(Unavailable):
                    bundled.Bundled(self.root, NAME, 1)
            self.paths[1].write_bytes(b"truncated")
            with self.assertRaises(Unavailable):
                bundled.Bundled(self.root, NAME, 1)
            self.paths[1].unlink()
            self.paths[1].symlink_to(self.paths[0])
            with self.assertRaises(OSError):
                bundled.Bundled(self.root, NAME, 1)
            launch.assert_not_called()

    def test_70_and_120b_admission_and_auto_fit(self):
        layout = catalog.gguf_plan(self.paths)
        with patch("studio_bundled.subprocess.run") as probe, patch("device_memory.available") as room:
            probe.return_value = subprocess.CompletedProcess([], 0, b"ROCm0: GPU (114688 MiB, 110000 MiB free)")
            room.return_value = 64000*MIB
            def load(payload, fit=None):
                return bundled.hip_device(self.root, {}, arch="gfx1151", layout=layout,
                                          payload=payload, state=self.root, fit=fit)
            self.assertEqual(load(42000*MIB), "ROCm0")
            with self.assertRaises(HipBenchmarkError) as err:
                load(70000*MIB)
            self.assertEqual(err.exception.admission["budgetMiB"], 61440)
            with self.assertRaises(HipBenchmarkError):
                load(70000*MIB, {})
            room.return_value = 100000*MIB
            with patch.dict(os.environ, STRATO_GPU_MAX_MIB="40960"):
                with self.assertRaises(HipBenchmarkError):
                    load(70000*MIB)
                fit = {}
                load(70000*MIB, fit)
                self.assertEqual(fit, dict(limit=40960, margin=69040))
            room.return_value = None
            with self.assertRaises(HipBenchmarkError):
                load(42000*MIB)

    def test_cgroup_throttle_and_missing_usage(self):
        (self.root/"self").mkdir()
        (self.root/"self/cgroup").write_text("0::/slice")
        group = self.root/"slice"
        group.mkdir()
        (self.root/"meminfo").write_text("MemAvailable: 99999999 kB")
        (group/"memory.max").write_text("max")
        (group/"memory.high").write_text("10000")
        self.assertEqual(memory.available(self.root,self.root), 0)
        (group/"memory.current").write_text("2000")
        self.assertEqual(memory.available(self.root,self.root), 8000)

    def test_server_catalog_protects_local_models(self):
        with patch.object(studio, "BINARY", self.paths[0]), patch("gpu_plugins.discover", return_value={}), \
                patch.object(studio.StudioModels, "llama_devices", return_value={
                    "ggml:hip:gfx1151:0":("hip","gfx1151",0),
                    "llama:hip:gfx1151:0":("hip","gfx1151",0)}):
            runtime = studio.StudioModels(self.root, Mock(memory=None), Mock(), 1)
            runtime.providers = {}
            row = next(item for item in runtime.catalog()["models"] if item["id"] == NAME)
            self.assertTrue(row["operatorManaged"] and row["installed"])
            self.assertFalse(row["removable"] or row["ggmlDevices"])
            self.assertEqual(row["fitDevices"], ["llama:fit:hip:gfx1151:0"])
            with patch.object(studio, "BINARY", self.root/"missing"):
                models = runtime.catalog()["models"]
                self.assertFalse(any(item["id"] == NAME for item in models))
                self.assertTrue(any(item["runtime"] == "stratotensor-native"
                                    for item in models if item["id"]=="Qwen3-8B-Q4_K_M"))
                with self.assertRaises(BadRequest):
                    runtime.select(dict(model=NAME, threads=1, device="llama:hip:gfx1151:0"), [{}])
            for op in (runtime.remove, runtime.download, runtime.downloads.start):
                with self.assertRaises(BadRequest):
                    op(NAME)
            for device in ("native:cpu", "native:digit16", "ggml:hip:gfx1151:0", "llama:experts:hip:gfx1151:0"):
                with self.assertRaises(BadRequest):
                    runtime.select(dict(model=NAME, threads=1, device=device), [{}])


if __name__ == "__main__":
    unittest.main()
