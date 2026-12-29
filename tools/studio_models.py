# SPDX-License-Identifier: EUPL-1.2
"""Pinned Studio downloads and one extra resident worker under the inference lock."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import hashlib
import math
import sys
import os
import benchmark_cases as cases
import device_memory as memory
from qwen_catalog import LOCAL
import gpu_plugins
import npu_plugins
from studio_ggml import Direct, PAIRED_MOE, PAIRED_TARGET, paired_profile
import shutil
import subprocess
import tempfile
from pathlib import Path

from reference_service import BadRequest, HipBenchmarkError, Unavailable, pack_messages, cpu_limit, DENSE_GIB

def projection_metrics(report):
    """Counters from one serial decoder request. CPU and stream intervals overlap."""
    if "gpu_syncs" not in report:
        return {}
    values = [report.get("gpu_"+key) for key in
              ("launches","syncs","fused","pipelined","graph_runs","graph_failures","intervals")]
    if any(type(x) is not int or x < 0 for x in values):
        raise Unavailable("invalid projection counts")
    launches,syncs,fused,pipeline,runs,failures,intervals = values
    elapsed = report.get("gpu_event_seconds")
    if (syncs+fused != launches or not 2*fused <= pipeline <= launches
            or runs+failures > fused or intervals not in (0,syncs)
            or type(elapsed) not in (int,float) or not 0 <= elapsed <= 86400
            or not math.isfinite(elapsed) or (not intervals and elapsed)):
        raise Unavailable("invalid projection evidence")
    precision = {}
    if "gpu_prefill_fused" in report or "gpu_prefill_positions" in report:
        tiles = report.get("gpu_prefill_fused")
        positions = report.get("gpu_prefill_positions")
        if (type(tiles) is not int or type(positions) is not int or not 0 <= tiles <= fused
                or not 2*tiles <= positions <= 16*tiles):
            raise Unavailable("invalid fused prefill evidence")
        precision.update(gpuPrefillFused=tiles,gpuPrefillPositions=positions)
    if "gpu_attention_threads" in report:
        threads = report["gpu_attention_threads"]
        tiled = report.get("gpu_attention_tiled")
        prefill = report.get("gpu_attention_prefill_seconds")
        decode = report.get("gpu_attention_decode_seconds")
        if (type(threads) is not int or not 0 <= threads <= 8 or type(tiled) is not bool
                or (not threads and tiled) or any(type(t) not in (int,float) or not 0 <= t <= 86400
                                                  for t in (prefill,decode))):
            raise Unavailable("invalid host attention timing")
        precision.update(gpuAttentionThreads=threads,gpuAttentionTiled=tiled,
                         gpuAttentionPrefillMs=1000*prefill,gpuAttentionDecodeMs=1000*decode,
                         gpuAttentionMs=1000*(prefill+decode))
    if "gpu_fp32" in report:
        extra = [report.get("gpu_"+key) for key in ("fp32","int8_dot","wmma","checks","rejected")]
        if (any(type(x) is not int or x < 0 for x in extra) or sum(extra[:3]) > launches
                or max(extra[3:]) > sum(extra[:3])):
            raise Unavailable("invalid precision evidence")
        precision.update(zip(("gpuFP32","gpuINT8","gpuWMMA","gpuChecks","gpuRejected"),extra))
    used_keys=("gpu_fast_used","gpu_wide_used","gpu_shared_used")
    labels=("gpuFastUsed","gpuWideUsed","gpuSharedUsed")
    if any(k in report for k in ("gpu_reuse_used","gpu_quad_used","gpu_stage_used","gpu_stage_single")):
        single=report.get("gpu_stage_single")
        staged=report.get("gpu_stage_used")
        if type(single) is not int or type(staged) is not int or not 0<=single<=staged:
            raise Unavailable("invalid staged activations")
        precision.update(gpuStageSingle=single)
        used_keys+=("gpu_reuse_used","gpu_quad_used","gpu_stage_used")
        labels+=("gpuReuseUsed","gpuQuadUsed","gpuStageUsed")
    hybrid=("gpu_oct_used","gpu_stage_quad_used","gpu_stage_wide_used")
    if any(k in report for k in hybrid):
        if "gpuStageSingle" not in precision:
            raise Unavailable("missing staged activation evidence")
        used_keys+=hybrid
        labels+=("gpuOctUsed","gpuStageQuadUsed","gpuStageWideUsed")
    if any(key in report for key in used_keys):
        used=[report.get(key) for key in used_keys]
        if (any(type(x) is not int or x<0 for x in used) or "gpuFP32" not in precision
                or sum(used)>precision["gpuFP32"]):
            raise Unavailable("invalid retained FP32 calls")
        precision.update(zip(labels,used))
    return dict(**precision,gpuSyncs=syncs,gpuFused=fused,gpuPipeline=pipeline,gpuGraphRuns=runs,
                gpuGraphFailures=failures,gpuIntervals=intervals,gpuEventMs=1000*elapsed)


NATIVE_QWEN = "Qwen3-4B-Q4_K_M"
PAIRED_FLM = "lemonade/qwen3-0.6b-FLM"
DRAFT_DEVICE = "draft:hip:gfx1151:0"
PREFETCH_DEVICE = "prefetch:hip:gfx1151:0"
CONTEXT_DEVICE = "context:hip:gfx1151:0"
CPU_CONTEXT_DEVICE = "cpucontext:hip:gfx1151:0"
DEFAULT = "SmolLM2-135M-Instruct-Q4_K_M"
MODELS = {
    DEFAULT: ("135M", "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"),
    "SmolLM2-135M-Instruct-Q8_0": ("135M", "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83"),
    "SmolLM2-360M-Instruct-Q4_K_M": ("360M", "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2"),
}


from studio_import import install, installed
from studio_providers import configured, ProviderModel, capabilities, LocalProvider
from qwen_download import Downloads, LARGE, QWEN_MOE, ready, size, location, installed_bytes
from studio_bundled import CUDA_BACKEND, HIP_BACKEND, BACKEND, BINARY, WEIGHTS, Bundled


def check_panel_memory():
    # Conservative guard against a hard limit below weights + panels + KV.
    # Headroom and other workloads can still change after selection.
    room = memory.available()
    if room is not None and room < 6*1024**3 + memory.policy()["reserveMiB"]*memory.MIB:
        raise Unavailable("insufficient host memory for native Qwen workspaces")


def label(target):
    return ":".join(map(str, target[:3])) if target else "cpu"


class StudioModels:
    def __init__(self, state, primary, factory, threads, selected=None, qualified=(), hardware=None, *, auto=False):
        self.devices = {"cpu": None, **{label(t): t for t in qualified}}
        self.default_device = label(selected)
        self.adaptive = memory.Adaptive() if auto and selected and selected[0] == "hip" else None
        self.auto = auto
        self.hardware = hardware or {}
        self.providers = configured()
        self.npus = npu_plugins.discover()
        self.providers.update(npu_plugins.configured(self.npus))
        self.plugins = gpu_plugins.discover()
        self.npu_task = None
        self.npu_result = dict(status="idle")
        self.downloads = Downloads(state)
        self.state, self.primary, self.factory = state, primary, factory
        self.threads = threads
        self.extra = self.key = None
        self.current = primary

    def npu_busy(self):
        return self.npu_task is not None and self.npu_task.is_alive()

    def npu_admin(self, data):
        if data=={"action":"npu-status"}:
            return dict(status="running") if self.npu_busy() else self.npu_result
        self.refresh_plugins()
        provider = self.providers.get("lemonade")
        if not provider or self.npu_busy():
            raise Unavailable("Lemonade unavailable or busy")
        if data=={"action":"npu-inspect"}:
            return provider.inspect_npu()
        if (set(data)!={"action","operation","name"} or data["operation"] not in ("load","unload","download","install","verify","delete")
                or not isinstance(data["name"],str) or not 1<=len(data["name"])<=160):
            raise BadRequest("invalid NPU request")

        def run():
            try:
                # Portable Studio calls the adapter directly. RPM Studio uses the isolated worker.
                handler = provider.admin_result if isinstance(provider, LocalProvider) else provider.manage_npu
                self.npu_result = handler(data["operation"],data["name"])
            except (Unavailable,OSError,ValueError,TypeError,KeyError,AttributeError):
                self.npu_result = dict(status="failed",reason="worker")

        self.npu_result = dict(status="failed")
        self.npu_task = threading.Thread(target=run, daemon=True)
        self.npu_task.start()
        return dict(status="running")

    def resident_id(self, worker):
        # Bind identity to the sampled object, never a later selection or file size.
        if worker is None:
            return None
        return DEFAULT if worker is self.primary else getattr(worker, "studio_model_id", None)

    def close(self):
        if self.extra:
            self.extra.close()
        self.extra = self.key = None
        self.current = self.primary

    def pressure(self):
        pids = []
        loads = []
        for engine in (self.primary, self.extra):
            if getattr(engine, "memory", None) and engine.alive:
                pids.append(engine.worker.process.pid)
                info = engine.worker.ready_info
                loads.append(dict(engine.memory, model=self.resident_id(engine),
                                  device=self.default_device if engine is self.primary else self.key[2],
                                  weights=info["device_weight_payload_bytes"], workspace=info["device_workspace_bytes"]))
            elif isinstance(engine, (Bundled, Direct)) and engine.alive and engine.layers:
                loads.append(dict(model=engine.name, device=self.key[2], bufferMiB=engine.buffer_mib))
        return dict(**memory.policy(self.state), moeExtraMiB=memory.MOE_RESERVE_MIB, cards=memory.cards(pids), loads=loads,
                    pools=[dict(device=label(t), unified=memory.unified(t[1]))
                           for t in self.hardware.get("candidates", [])],
                    hostAvailableBytes=memory.available())

    def automatic(self):
        if self.adaptive:
            host = memory.available()
            if self.adaptive.prefer_cpu(memory.cards(), host, memory.policy()["reserveMiB"]):
                # Do not allocate a second CPU worker if the container is already full.
                if host is not None and host < 512*memory.MIB and self.key != (DEFAULT, self.threads, "cpu"):
                    raise Unavailable("insufficient memory for CPU fallback")
                return self.select(dict(model=DEFAULT, device="cpu", threads=self.threads))
        self.current = self.primary
        return self.primary

    def set_gpu_limit(self, value):
        if type(value) is not int or not 0 <= value <= memory.MAX_MIB:
            raise BadRequest("invalid GPU limit")
        with tempfile.TemporaryDirectory(dir=self.state) as tmp:
            new = Path(tmp)/"limit"
            new.write_text(str(value), encoding="ascii")
            new.chmod(0o600)
            os.replace(new, self.state/"gpu-limit-mib")
        # No model unload during a request. The server serializes model
        # operations. The primary startup worker is owned by the launcher.
        if self.key and self.key[2].startswith(("llama:", "ggml:", "hip:", "cuda:")):
            self.close()
        return memory.policy(self.state)

    def options(self, value=None):
        path = self.state / "chat-output-tokens"
        if value is not None:
            if type(value) is not int or not 1 <= value <= 1024:
                raise BadRequest("invalid output limit")
            with tempfile.TemporaryDirectory(dir=self.state) as tmp:
                new = Path(tmp) / "limit"
                new.write_text(str(value), encoding="ascii")
                new.chmod(0o600)
                os.replace(new, path)
        try:
            n = int(path.read_text(encoding="ascii"))
        except FileNotFoundError:
            n = 512
        if not 1 <= n <= 1024:
            raise Unavailable("invalid stored chat limit")
        return {"outputTokens": n}

    def llama_devices(self):
        found = gpu_plugins.discover()
        targets = {label(t): tuple(t) for t in self.hardware.get("candidates", [])}
        targets.update({key: target for key, target in self.devices.items() if target})
        return {prefix + key: t for prefix, engine in (("ggml:", "ggml"), ("llama:", "llamacpp"))
                for key, t in targets.items() if (engine, t[0], t[1]) in found}

    def refresh_plugins(self):
        npus = npu_plugins.discover()
        if self.npus != npus:
            enabled = npu_plugins.configured(npus)
            for name in self.npus:
                self.providers.pop(name, None)
            self.providers.update(enabled)
            self.npus = npus
        found = gpu_plugins.discover()
        if found == self.plugins:
            return
        previous, self.plugins = self.plugins, found
        if self.key and self.key[2].startswith(("llama:", "ggml:")) and self.key[2].replace("llama:fit:", "llama:", 1).replace("llama:experts:", "llama:", 1) not in self.llama_devices():
            self.close()
        for key, target in list(self.devices.items()):
            if target and ("native", *target[:2]) in previous and ("native", *target[:2]) not in found:
                if key != self.default_device:
                    if self.key and self.key[2] == key:
                        self.close()
                    del self.devices[key]
        candidates = [t for t in self.hardware.get("candidates", [])
                      if ("native", *t[:2]) in found and label(t) not in self.devices]
        if self.auto and candidates:
            import autodetect
            qualified = []
            autodetect.select(gpu_plugins.ROOT, self.state, {"candidates": candidates},
                              "auto", self.factory, qualified=qualified)
            self.devices.update({label(t): t for t in qualified})

    def chat_preference(self, item):
        # A visible default for a fresh Studio chat, never an override of a
        # manual device or a benchmark. Worker launch still probes the GPU.
        device = "ggml:" + label(PAIRED_TARGET)
        if (not self.auto or not item["installed"] or device not in item.get("ggmlDevices", ())
                or not paired_profile(item["id"], PAIRED_TARGET, 8) or cpu_limit() < 8):
            return None
        payload = item["installedBytes"]
        config = memory.worker_policy(self.state, True)
        if config["capMiB"] and payload > config["capMiB"] * memory.MIB:
            return None
        # Do not charge a live matching worker its weights again.
        if self.key != (item["id"], 8, device) or not self.extra.alive:
            room = memory.available()
            if room is None or room < payload + config["reserveMiB"] * memory.MIB:
                return None
        return dict(device=device, threads=8)

    def catalog(self):
        self.refresh_plugins()
        # Transfer publishes the directory before setting "done". Capture
        # status first and keep a running transfer pending for this entire
        # response, even if a slow provider call overlaps the final rename.
        download = self.downloads.status()
        pending = download.get("model") if download.get("status") == "running" else None
        llama = self.llama_devices()
        native = [dict(id=name, installed=name == DEFAULT or (self.state / (name + ".gguf")).is_file(),
                       sha256=digest, source="bartowski/SmolLM2-" + size + "-Instruct-GGUF")
                  for name, (size, digest) in MODELS.items()]
        native.extend(dict(meta, installed=True) for meta in installed(self.state))
        for item in native:
            item["devices"] = list(self.devices)
        if BINARY.is_file():
            native.extend(dict(id=name, installed=(self.state / (name + ".gguf")).is_file(),
                               source=source, sha256=digest, devices=["cpu"], runtime=BACKEND)
                          for name, (source, _, digest) in WEIGHTS.items())
        bundled = BINARY.is_file()
        for name, (repo, parts) in LARGE.items():
            if not bundled and name not in DENSE_GIB:
                continue
            devices = ["cpu"] if bundled else []
            if name in DENSE_GIB:
                devices.append("native:cpu")
                if name == NATIVE_QWEN:
                    devices.append("native:digit16")
                devices.extend(d for d in self.devices if d != "cpu")
            native.append(dict(id=name, installed=name != pending and ready(self.state, name), source=repo,
                               devices=devices, runtime=BACKEND if bundled else "stratotensor-native",
                               downloadBytes=size(name), parts=len(parts), digests=[part[1] for part in parts]))
        direct = [d for d in llama if d.startswith("ggml:")]
        plugins = gpu_plugins.discover()
        sparse = [d for d in direct if (folder := plugins.get(("ggml", *llama[d][:2])))
                  and gpu_plugins.qwen4_capable(folder)]
        for item in native:
            name = item["id"]
            if name in QWEN_MOE:
                item["architecture"] = "MoE"
            if name in LARGE:
                item["capMiB"] = memory.policy(self.state)["capMiB"]
                if item["installed"]:
                    item["installedBytes"] = installed_bytes(self.state,name)
            if (name in MODELS or name == NATIVE_QWEN or name in WEIGHTS or name in LARGE) and llama:
                item["llamaDevices"] = [d for d in llama if d.startswith("llama:")]
                if name in LARGE:
                    item["fitDevices"] = [d.replace("llama:", "llama:fit:", 1) for d in item["llamaDevices"]]
                over_limit = name in LARGE and item["capMiB"] and item.get("installedBytes",item["downloadBytes"]) > item["capMiB"]*memory.MIB
                if over_limit:
                    item["llamaDevices"] = []
                if name in QWEN_MOE:
                    item["expertDevices"] = [d.replace("llama:","llama:experts:",1) for d in item["llamaDevices"]]
                    item["ggmlDevices"] = [] if over_limit else sparse
                    preference = self.chat_preference(item)
                    if preference:
                        item["chatPreference"] = preference
                else:
                    item["ggmlDevices"] = [] if over_limit or (name in LARGE and name != NATIVE_QWEN) else direct
            if name in LOCAL:
                item.update(operatorManaged=True, removable=False)
                continue
            item["removable"] = name != DEFAULT and item["installed"]
            if name in LARGE and not item["installed"]:
                item["partial"] = name != pending and (self.state / (".partial-" + name)).is_dir() and not self.busy(name)
                item["removable"] = item["partial"]
        warnings = []
        for kind, provider in self.providers.items():
            if kind=="lemonade" and self.npu_busy():
                warnings.append("Lemonade · updating")
                continue
            try:
                rows = provider.inventory()
                if not rows:
                    warnings.append(kind + " · no eligible models")
                native.extend(dict(id=kind + "/" + name, installed=True, provider=kind,
                                   devices=[device], inputs=capabilities(kind, name)) for name, device in rows.items())
            except Unavailable:
                warnings.append(kind + " · unavailable")
        if cpu_limit() >= 8:
            for item in native:
                if (item["id"] in (NATIVE_QWEN, PAIRED_MOE) and item["installed"]
                        and "ggml:" + label(PAIRED_TARGET) in item.get("ggmlDevices", ())
                        and gpu_plugins.draft_capable(plugins.get(("ggml", *PAIRED_TARGET[:2])), item["id"] == PAIRED_MOE)):
                    item["cpuContextDevice"] = CPU_CONTEXT_DEVICE
        if self.draft_enabled() and cpu_limit() >= 8 and any(
                row["id"] == PAIRED_FLM and row["devices"] == ["lemonade:npu"] for row in native):
            for item in native:
                if (item["id"] in (NATIVE_QWEN, PAIRED_MOE) and item["installed"]
                        and gpu_plugins.draft_capable(plugins.get(("ggml", *PAIRED_TARGET[:2])), item["id"] == PAIRED_MOE)
                        and "ggml:" + label(PAIRED_TARGET) in item.get("ggmlDevices", ())):
                    item["draftDevice"] = DRAFT_DEVICE
                    item["contextDevice"] = CONTEXT_DEVICE
                    item["prefetchDevice"] = PREFETCH_DEVICE
        return dict(default=DEFAULT, **self.options(), threads=self.threads, maxThreads=cpu_limit(), models=native,
                    pairedChat=self.paired_status(native), lemonadeConfigured="lemonade" in self.providers,
                    npuPlugins=sorted(self.npus), pluginRPM=(gpu_plugins.ROOT / "plugins").is_dir(),
                    pluginVendors=sorted({api for api, arch, _ in self.hardware.get("candidates", [])
                                          if arch in gpu_plugins.ARCHES.get(api, ())})
                                  if (gpu_plugins.ROOT / "plugins").is_dir() else [],
                    gpuPlugins=sorted({engine + "-" + api for engine, api, _ in self.plugins}),
                    memory=self.pressure(), adaptive=self.auto,
                    defaultDevice=self.default_device, warnings=warnings, download=download,
                    detected=self.hardware.get("gpus", []) + self.hardware.get("npus", []))

    def download(self, name):
        if not isinstance(name, str) or name == DEFAULT or name in LOCAL:
            raise BadRequest("unknown model")
        if name in DENSE_GIB or name in LARGE and BINARY.is_file():
            self.downloads.start(name)
            return self.catalog()
        if name in WEIGHTS and BINARY.is_file():
            source, filename, expected = WEIGHTS[name]
            maximum = 1024**3
        elif name in MODELS:
            size, expected = MODELS[name]
            source, filename = f"bartowski/SmolLM2-{size}-Instruct-GGUF", name + ".gguf"
            maximum = 300000000
        else:
            raise BadRequest("unknown model")
        dest = self.state / (name + ".gguf")
        url = f"https://huggingface.co/{source}/resolve/main/{filename}"
        with tempfile.TemporaryDirectory(dir=self.state) as tmp:
            path = Path(tmp) / "download"
            subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                            "--max-time", "180", "--max-filesize", str(maximum), "-o", str(path), url],
                           check=True, timeout=190)
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise Unavailable("digest mismatch")
            path.chmod(0o600)
            path.replace(dest)
        return self.catalog()

    def busy(self, name):
        job = self.downloads
        return job.job.get("model") == name and job.thread and job.thread.is_alive()

    def remove(self, name):
        # Serialized with selection and generation. Never accept a client path.
        if not isinstance(name, str) or name == DEFAULT or name in LOCAL or self.busy(name):
            raise BadRequest("protected or busy model")
        files = None
        if name in WEIGHTS or name in MODELS:
            path = self.state / (name + ".gguf")
        elif name in LARGE:
            path = location(self.state, name)
            if not path.exists():
                path = self.state / (".partial-" + name)
            files = {f for f, _, _ in LARGE[name][1]}
        else:
            meta = next((m for m in installed(self.state) if m["id"] == name), None)
            if not meta:
                raise BadRequest("unknown local model")
            path = self.state / ("hf-" + meta["sha256"])
            files = {"model.gguf", "manifest.json"}
        if path.is_symlink() or not (path.is_dir() if files else path.is_file()):
            raise BadRequest("invalid model storage")
        if files and any(p.name not in files or p.is_symlink() or not p.is_file() for p in path.iterdir()):
            raise BadRequest("unexpected model contents")
        if self.key and self.key[0] == name:
            self.close()
        if files:
            shutil.rmtree(path)
        else:
            path.unlink()
        if self.downloads.job.get("model") == name:
            self.downloads.job = {}
        return self.catalog()

    def draft_enabled(self):
        provider = self.providers.get("lemonade")
        return (os.environ.get("STRATO_XDNA_DRAFT_CHAT") == "1" and not self.npu_busy()
                and isinstance(provider, npu_plugins.Worker)
                and provider.base == "http://127.0.0.1:13305/v1")

    def paired_status(self, rows):
        # Reuse the catalog snapshot. Never poll Lemonade under the admission lock.
        if os.environ.get("STRATO_PAIRED_CHAT") != "1":
            return "off"
        if not isinstance(self.providers.get("lemonade"), npu_plugins.Worker):
            return "plugin"
        if self.npu_busy():
            return "maintenance"
        if not any(row["id"] == PAIRED_FLM and row["devices"] == ["lemonade:npu"] for row in rows):
            return "check-flm"
        device = "ggml:" + label(PAIRED_TARGET)
        if cpu_limit() < 8 or not any(row["id"] in (NATIVE_QWEN, PAIRED_MOE) and row["installed"]
                                      and device in row.get("ggmlDevices", ()) for row in rows):
            return "check-hip"
        for name, status in ((NATIVE_QWEN, "dense"), (PAIRED_MOE, "moe")):
            if self.paired_lane(dict(model=name, device=device, threads=8)) == "gpu":
                return status
        return "warm"

    def paired_lane(self, profile):
        # Called under the server admission lock. Only a warm direct worker
        # may share the machine with the independently isolated FLM adapter.
        if (os.environ.get("STRATO_PAIRED_CHAT") != "1" or self.npu_busy()
                or not isinstance(self.providers.get("lemonade"), npu_plugins.Worker)
                or set(profile) != {"device", "model", "threads"} or type(profile["threads"]) is not int):
            return None
        if profile == dict(device="lemonade:npu", model=PAIRED_FLM, threads=0):
            return "npu"
        name = profile["model"]
        device = "ggml:" + label(PAIRED_TARGET)
        if (name in (NATIVE_QWEN, PAIRED_MOE) and profile["threads"] == 8 and profile["device"] == device
                and self.key == (name, 8, device) and isinstance(self.extra, Direct)
                and self.extra.alive and self.extra.sampling is None
                and self.extra.layers == (37 if name == NATIVE_QWEN else 41)):
            return "gpu"
        return None

    def select(self, profile, messages=None, *, benchmark=False, resident_only=False):
        sampling = None
        if benchmark and isinstance(profile, dict) and "ggmlMode" in profile:
            profile = profile.copy()
            sampling = profile.pop("ggmlMode")
            if (sampling not in ("host", "graph", "verify", "lookahead") or not isinstance(profile.get("device"), str)
                    or not profile["device"].startswith("ggml:")):
                raise BadRequest("invalid ggml benchmark mode")
        if not isinstance(profile, dict) or set(profile) not in ({"model", "threads"}, {"model", "threads", "device"}):
            raise BadRequest("invalid profile")
        name, threads = profile["model"], profile["threads"]
        device = profile.get("device", self.default_device)
        if not isinstance(name, str) or type(threads) is not int or not isinstance(device, str):
            raise BadRequest("invalid model")
        if name in LOCAL and not BINARY.is_file():
            raise BadRequest("operator-managed models require bundled llama.cpp")
        local_context = device == CPU_CONTEXT_DEVICE
        context_only = local_context or device == CONTEXT_DEVICE
        prefetch = device == PREFETCH_DEVICE
        draft = device == DRAFT_DEVICE or context_only or prefetch
        if draft:
            if benchmark or resident_only or name not in (NATIVE_QWEN, PAIRED_MOE) or threads != 8 or (not local_context and not self.draft_enabled()):
                raise BadRequest("unsupported draft profile")
            device, sampling = "ggml:" + label(PAIRED_TARGET), "graph"
        if device == "auto" and self.auto and name == DEFAULT and threads == 0:
            return self.automatic()
        if device.startswith(("llama:", "ggml:")):
            fit = device.startswith("llama:fit:")
            if fit and name not in LARGE:
                raise BadRequest("adaptive placement requires catalog GGUF")
            experts = device.startswith("llama:experts:")
            if experts and name not in QWEN_MOE:
                raise BadRequest("expert cache requires a catalog MoE")
            if name in QWEN_MOE and sampling == "lookahead":
                raise BadRequest("invalid ggml benchmark mode")
            prefix = "llama:experts:" if experts else "llama:fit:"
            target = self.llama_devices().get(device.replace(prefix, "llama:", 1))
            if ((not benchmark and not messages) or not target or not 1 <= threads <= cpu_limit()
                    or (name not in MODELS and name not in WEIGHTS and name != NATIVE_QWEN
                        and name not in QWEN_MOE and not (name in LARGE and device.startswith("llama:")))):
                raise BadRequest("invalid llama.cpp GPU profile")
            if (self.key != (name, threads, device) or not self.extra.alive
                    or getattr(self.extra, "sampling", None) != sampling
                    or getattr(self.extra, "text_draft", False) is not draft):
                if resident_only:
                    raise Unavailable("paired worker stopped")
                self.close()
                try:
                    payload = installed_bytes(self.state,name) if name in LARGE else (self.state / (name + ".gguf")).stat().st_size
                except FileNotFoundError as exc:
                    raise HipBenchmarkError("weights") from exc
                except OSError as exc:
                    raise HipBenchmarkError("storage") from exc
                pool = "shared" if memory.unified(target[1]) else "gpu"
                try:
                    info = (memory.probe(Path(target[3]).with_name("bench"), target[2],
                                         state=self.state, arch=target[1], moe=name in QWEN_MOE) if len(target) == 4 else None)
                except memory.ReserveExhausted as exc:
                    raise HipBenchmarkError("budget", memory.admission(payload, exc.config, pool, 0)) from exc
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    raise HipBenchmarkError("probe") from exc
                try:
                    if info and not fit and payload > info["budgetMiB"] * memory.MIB:
                        raise HipBenchmarkError("budget", memory.admission(payload, info, pool, info["budgetMiB"]))
                    args = dict(target=target, payload=payload, digest=MODELS[name][1] if name in MODELS else None)
                    if fit or experts:
                        args["fit"] = {"limit":info["budgetMiB"]} if info else {}
                        if experts:
                            args["fit"]["experts"] = True
                        elif target[0] == "hip" and not benchmark:
                            args["fit"]["preferFull"] = True
                    if device.startswith("ggml:"):
                        folder = gpu_plugins.discover().get(("ggml", *target[:2]))
                        if not folder:
                            raise HipBenchmarkError("binary")
                        if name in QWEN_MOE and not gpu_plugins.qwen4_capable(folder):
                            raise HipBenchmarkError("moeplugin")
                        if draft:
                            args.update(text_draft=True, audit=(512,False))
                        self.extra = Direct(self.state, name, threads, binary=folder / "strato-ggml", sampling=sampling, **args)
                    else:
                        self.extra = Bundled(self.state, name, threads, **args)
                except HipBenchmarkError:
                    raise
                except (Unavailable, ValueError, FileNotFoundError) as exc:
                    raise HipBenchmarkError("weights") from exc
                except OSError as exc:
                    raise HipBenchmarkError("storage") from exc
                self.key = (name, threads, device)
            self.current = None
            if draft:
                from xdna_draft import CheckedChat
                if self.extra.layers != (41 if name == PAIRED_MOE else 37) or self.extra.text_draft is not True:
                    self.close()
                    raise Unavailable("invalid draft placement")
                return CheckedChat(self.extra,None if local_context else self.providers["lemonade"],messages,
                                   local_context=local_context,
                                   context_only=context_only, prefetch=prefetch)
            return ProviderModel(self.extra, name, self.extra.backend, messages)
        if not (1 <= threads <= cpu_limit() if device in ("cpu", "native:cpu", "native:digit16") else threads == 0):
            raise BadRequest("invalid threads")
        if name in DENSE_GIB and (device in ("native:cpu", "native:digit16") or self.devices.get(device)):
            if name != NATIVE_QWEN and device == "native:digit16":
                raise BadRequest("digit panels require Qwen3 4B")
            folder = location(self.state, name)
            filename, digest, _ = LARGE[name][1][0]
            path = folder / filename
            if folder.is_symlink() or path.is_symlink() or not path.is_file():
                raise BadRequest("install Qwen3 first")
            if self.key != (name, threads, device) or not self.extra.alive:
                self.close()
                try:
                    fast = device == "native:digit16"
                    if fast:
                        check_panel_memory()
                    target = self.devices.get(device)
                    if target:
                        check_panel_memory()  # Host weights, KV and bounded accelerator allocation on UMA.
                    self.extra = self.factory(target, path, digest, threads, panels=fast)
                    self.extra.studio_model_id = name
                except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
                    raise Unavailable("native Qwen3 load failed") from exc
                self.key = (name, threads, device)
            self.current = self.extra
            return self.extra
        if (name in WEIGHTS or name in LARGE) and BINARY.is_file():
            installed_cpu = ready(self.state, name) if name in LARGE else (self.state / (name + ".gguf")).is_file()
            if device != "cpu" or not installed_cpu:
                raise BadRequest("requires installed CPU model")
            if self.key != (name, threads, device) or not self.extra.alive:
                self.close()
                self.extra = Bundled(self.state, name, threads)
                self.key = (name, threads, device)
            self.current = None
            return ProviderModel(self.extra, name, BACKEND, messages)
        kind, _, model = name.partition("/")
        if kind=="lemonade" and self.npu_busy():
            raise Unavailable("NPU maintenance in progress")
        if kind in self.providers and device.startswith(kind + ":"):
            if not resident_only:
                self.current = None
            return ProviderModel(self.providers[kind], model, device, messages)
        if device not in self.devices:
            raise BadRequest("device unavailable")
        if name == DEFAULT and device == self.default_device and threads == (self.threads if device == "cpu" else 0):
            self.current = self.primary
            return self.primary
        if self.key != (name, threads, device) or not self.extra.alive:
            if name in MODELS:
                digest = MODELS[name][1]
                path = self.primary.model if name == DEFAULT else self.state / (name + ".gguf")
            else:
                meta = next((m for m in installed(self.state) if m["id"] == name), None)
                if not meta:
                    raise BadRequest("unknown model")
                digest = meta["sha256"]
                path = self.state / ("hf-" + digest) / "model.gguf"
            if not path.is_file():
                raise BadRequest("install model first")
            self.close()
            try:
                self.extra = self.factory(self.devices[device], path, digest, threads)
                self.extra.studio_model_id = name
            except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
                raise Unavailable("model load failed") from exc
            self.key = (name, threads, device)
        self.current = self.extra
        return self.extra

    def simultaneous(self, gpu, npu):
        # The caller owns the generation lock. Reuse the primary and one extra
        # worker. Never send user data to the external provider.
        kind, _, model = npu.partition("/") if isinstance(npu, str) else ("", "", "")
        provider = self.providers.get(kind)
        device = kind + ":npu"
        if (self.npu_busy() or not isinstance(gpu, str) or not self.devices.get(gpu)
                or self.default_device not in ("cpu", gpu) or not provider
                or not model or (kind != "lemonade" and kind not in self.npus)
                or provider.inventory().get(model) != device):
            raise BadRequest("qualified GPU and loaded NPU required")
        cpu = self.select(dict(model=DEFAULT, device="cpu", threads=self.threads))
        accelerator = self.select(dict(model=DEFAULT, device=gpu, threads=0))
        messages = [dict(role="system", content="You are a helpful assistant."),
                    dict(role="user", content="Count from one to fifty in English.")]
        ids = [w.prepare("chatml", pack_messages(messages), 32) for w in (cpu, accelerator)]
        if ids[0] != ids[1]:
            raise Unavailable("different input tokens")
        barrier = threading.Barrier(3, timeout=10)

        def measure(i):
            barrier.wait()
            start = time.monotonic()
            if i == 2:
                r = provider.complete(model, device, messages, 32)
                if provider.inventory().get(model) != device:
                    raise Unavailable("NPU placement changed")
                count = r["native_generated_tokens"]
            else:
                w = (cpu, accelerator)[i]
                r = w.worker.generate(ids[i], 32)
                w.record_generation(r)
                count = len(r["tokens"])
            return start, time.monotonic(), count, r

        with ThreadPoolExecutor(max_workers=3) as pool:
            rows = list(pool.map(measure, range(3)))
        projections = rows[1][3].get("gpu_projections", 0)
        if not projections or rows[0][3]["tokens"] != rows[1][3]["tokens"]:
            raise Unavailable("GPU execution or parity check failed")
        span = max(r[1] for r in rows) - min(r[0] for r in rows)
        overlap = max(0, min(r[1] for r in rows) - max(r[0] for r in rows))
        return dict(seconds=span, overlapSeconds=overlap, gpuProjections=projections,
                    requestsPerSecond=3/span, results=[
                        dict(device=device, model=name, tokens=r[2], seconds=r[1]-r[0])
                        for r, device, name in zip(rows, ("cpu", gpu, device), (DEFAULT, DEFAULT, npu))])

    def run(self, data):
        if not isinstance(data, dict):
            raise BadRequest("invalid model request")
        if data.get("action") in ("npu-status","npu-inspect","npu-manage"):
            if data["action"] != "npu-manage" and len(data)!=1:
                raise BadRequest("invalid NPU request")
            return self.npu_admin(data)
        if data.get("action") == "set-gpu-limit" and set(data) == {"action", "limitMiB"}:
            return self.set_gpu_limit(data["limitMiB"])
        if data == {"action": "chat-options"}:
            return self.options()
        if data.get("action") == "set-chat-options" and set(data) == {"action", "outputTokens"}:
            if type(data["outputTokens"]) is not int:
                raise BadRequest("integer required")
            return self.options(data["outputTokens"])
        if data == {"action": "list"}:
            return self.catalog()
        if data.get("action") == "simultaneous" and set(data) == {"action", "gpu", "npu"}:
            return self.simultaneous(data["gpu"], data["npu"])
        if data.get("action") == "import" and set(data) == {"action", "repo", "revision", "file"}:
            install(self.state, self.factory, data["repo"], data["revision"], data["file"])
            return self.catalog()
        if data.get("action") == "remove" and set(data) == {"action", "model"}:
            return self.remove(data["model"])
        if data.get("action") == "download" and set(data) == {"action", "model"}:
            return self.download(data["model"])
        # Only the private control bridge can issue a fixed fixture search.
        if data.get("action")=="benchmark-evidence" and set(data)=={"action","workload","query"}:
            return cases.retrieve(data["workload"],data["query"])
        if data.get("action") != "benchmark":
            raise BadRequest("invalid model operation")
        if (set(data) not in ({"action","profile"},{"action","profile","evidence"})
                or not isinstance(data.get("profile"),dict)):
            raise BadRequest("benchmark-profile")
        spec=data["profile"].copy()
        workload=spec.pop("workload","count")
        messages,budget=cases.task(workload,data.get("evidence"))
        if spec.get("device")=="auto":
            raise BadRequest("benchmark-device")
        if workload=="moe" and (not isinstance(spec.get("model"),str) or spec["model"] not in QWEN_MOE):
            raise BadRequest("benchmark-moe")
        try:
            worker = self.select(spec, benchmark=True)
        except HipBenchmarkError as error:
            print(f"llama.cpp GPU benchmark: {error}", file=sys.stderr, flush=True)
            raise
        except BadRequest as error:
            reasons={"invalid threads":"threads","device unavailable":"device",
                     "install Qwen3 first":"missing","requires installed CPU model":"missing",
                     "install model first":"missing","unknown model":"missing",
                     "invalid ggml benchmark mode":"device","invalid llama.cpp GPU profile":"device",
                     "expert cache requires a catalog MoE":"moe","invalid profile":"profile"}
            raise BadRequest("benchmark-"+reasons.get(str(error),"load")) from error
        except Unavailable as error:
            raise Unavailable("benchmark-load") from error
        profile = dict(device=self.default_device)
        profile.update(spec)
        # One wall clock around tokenization, inference and detokenization.
        # Exclude model selection, hashing, cold load and browser polling.
        call_start = time.perf_counter()
        if isinstance(worker, ProviderModel):
            try:
                result = worker.complete(messages, budget)
            except BadRequest as error:
                raise BadRequest("benchmark-context" if "context" in str(error) else "benchmark-generation") from error
            except Unavailable as exc:
                if worker.backend in (HIP_BACKEND, CUDA_BACKEND) or isinstance(worker.provider, Direct):
                    self.close()
                    raise HipBenchmarkError("generation") from exc
                raise
            tokens, seconds = result["native_generated_tokens"], result["seconds"]
            backend = worker.backend
            timing = "llama.cpp CPU + local API" if backend == BACKEND else "provider round trip"
        else:
            try:
                result = worker.generate("chatml", pack_messages(messages), budget)
            except (BadRequest, Unavailable) as error:
                raise type(error)("benchmark-context" if "context" in str(error) else "benchmark-generation") from error
            tokens, seconds = len(result["tokens"]), result["prefill_and_generate_seconds"]
            backend, timing = worker.worker.ready_info["backend"], "native prefill + generation"
            if profile["device"] not in ("cpu", "native:cpu", "native:digit16") and not result.get("gpu_projections", 0) > 0:
                raise Unavailable("no GPU execution evidence")
        call_seconds = time.perf_counter()-call_start
        if not seconds > 0 or not call_seconds > 0:
            raise Unavailable("timer unavailable")
        details = dict(callSeconds=call_seconds,workload=workload,budget=budget,workloadVersion=1,
                       callRate=tokens/call_seconds,shortSample=tokens<64)
        ratio=cases.repetition(result.get("text",""))
        if ratio is not None:
            details.update(repeatedFourGrams=ratio)
        if profile["model"] in QWEN_MOE:
            details.update(architecture="MoE",modelParts=len(LARGE[profile["model"]][1]))
        if workload in ("rag","mcp"):
            # task() already checked every public source against the fixed corpus.
            # Bind comparisons to the ordered excerpts, without exporting prompt text.
            details.update(cases.evidence_score(result.get("text","")),
                           evidenceDigest=hashlib.sha256(messages[-1]["content"].encode()).hexdigest(),
                           retrievalVerified=True)
        if "prompt_tps" in result:
            details.update(promptRate=result["prompt_tps"])
        if "response_tps" in result:
            details.update(responseRate=result["response_tps"])
        # Only the fixed public workload on local catalog weights. Do not
        # transmit model output, fingerprint private chat or enroll remote APIs.
        if (profile["model"] in MODELS or profile["model"] in LARGE or profile["model"] in WEIGHTS):
            text = result.get("text")
            if isinstance(text,str) and text.strip() and "\ufffd" not in text and result.get("finish_reason") in ("length","eos"):
                details.update(outputDigest=hashlib.sha256(text.encode()).hexdigest(),
                               finishReason=result["finish_reason"])
        if isinstance(worker, ProviderModel) and isinstance(worker.provider, Direct):
            timing = "StratoTensor ggml " + backend.split("-")[-1].upper() + " · prefill + generation"
            details.update(gpuLayers=worker.provider.layers, gpuModelMiB=worker.provider.buffer_mib,
                           **worker.provider.timings)
        if backend in (HIP_BACKEND, CUDA_BACKEND, BACKEND):
            details.update(getattr(worker.provider, "timings", {}))
            if isinstance(worker.provider, Bundled) and worker.provider.layout:
                details["ggufPlan"] = worker.provider.layout
        if backend in (HIP_BACKEND, CUDA_BACKEND):
            timing = "llama.cpp " + backend.split("-")[-1].upper() + " + local API"
            details.update(gpuLayers=worker.provider.layers, gpuModelMiB=worker.provider.buffer_mib)
            if getattr(worker.provider, "fit", None) is not None:
                details.update(fitLimitMiB=worker.provider.fit["limit"], totalLayers=worker.provider.total_layers)
                if worker.provider.fit.get("experts"):
                    plan = worker.provider.fit
                    details.update(expertCacheMiB=plan["resident"],hostExpertMiB=plan["host"],
                                   cacheTargetMiB=plan["cache"],cacheRequestedMiB=plan["requested"],
                                   weightSetMiB=plan["weights"])
        if not isinstance(worker, ProviderModel):
            info = worker.worker.ready_info
            details.update(projection_metrics(result))
            if "resident_bpe" in result:
                details.update(nativeBpe=result["resident_bpe"], encodeMs=1000*result["encode_seconds"],
                               detokenizeMs=1000*result["detokenize_seconds"])
            details["gpuLaunches"] = result.get("gpu_launches", 0)
            if details["gpuLaunches"] and "gpu_compute_return_seconds" in result:
                details["uploadMs"] = result["gpu_upload_seconds"] * 1000
                if "gpu_wave_launches" in result:
                    details["waveLaunches"] = result["gpu_wave_launches"]
                    details["mappedInput"] = bool(result.get("gpu_mapped_input"))
                    details["mappedOutput"] = bool(result["gpu_mapped_output"])
                    details["waitMs"] = result["gpu_wait_seconds"] * 1000
                    if "gpu_submit_seconds" in result:
                        details["submitMs"] = result["gpu_submit_seconds"] * 1000
                        details["lane8Launches"] = result["gpu_lane8_launches"]
                details["computeReturnMs"] = result["gpu_compute_return_seconds"] * 1000
            details["gpuBytes"] = info.get("device_weight_payload_bytes", 0)
            if "device_only_weight_payload_bytes" in info:
                details["deviceOnlyWeightBytes"] = info["device_only_weight_payload_bytes"]
            details["firstMs"] = result["first_token_seconds"]*1000
            decode = result["decode_seconds"]
            if tokens > 1 and decode > 0:
                details["decodeRate"] = (tokens-1)/decode
            # Fixed public benchmark only. Never fingerprint user turns.
            ids = [result["prompt_token_ids"], result["tokens"]]
            details["sequence"] = hashlib.sha256(str(ids).encode()).hexdigest()
        if "promptRate" not in details and details.get("firstMs",0)>0:
            details.update(promptRate=result["prompt_tokens"]*1000/details["firstMs"],estimatedPrompt=True)
        return dict(**profile, **details, backend=backend, timing=timing, tokens=tokens,
                    indexBytes=worker.worker.ready_info.get("index_bytes", 0) if not isinstance(worker, ProviderModel) else 0,
                    gpuProjections=result.get("gpu_projections", 0),
                    promptTokens=result["prompt_tokens"], seconds=seconds, rate=tokens / seconds)
