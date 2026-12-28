# SPDX-License-Identifier: EUPL-1.2
"""RPM private provider. Only pinned weights, private Unix socket, no TCP."""
import http.client
import device_memory as memory
from pathlib import Path
import math
import os
import sys
import re
import threading
import socket
import subprocess
import tempfile
import time

from reference_service import HipBenchmarkError, Unavailable, cpu_limit, snapshot_model
from studio_providers import LocalProvider
from qwen_download import LARGE, QWEN_MOE, verified_path, installed_bytes, location, shard_snapshot
from qwen_catalog import CONTEXTS, LOCAL, gguf_plan, gguf_profiles

BINARY = Path(__file__).resolve().parents[1] / "llama-server"
HIP_BINARY = BINARY.parent / "plugins/llamacpp-hip/llama-server-hip"
CUDA_BINARY = BINARY.parent / "plugins/llamacpp-cuda/llama-server-cuda"
CUDA_BACKEND = "llama.cpp-cuda"
HIP_BACKEND = "llama.cpp-hip"
BACKEND = "llama.cpp-cpu"
WEIGHTS = {
    "Qwen2.5-0.5B-Instruct-Q4_K_M": (
        "Qwen/Qwen2.5-0.5B-Instruct-GGUF", "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"),
    "Qwen3-0.6B-Q8_0": (
        "Qwen/Qwen3-0.6B-GGUF", "Qwen3-0.6B-Q8_0.gguf",
        "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"),
}


def hip_failure(line):
    """Classify startup output locally without storing or echoing it."""
    line = line.lower()
    if any(w in line for w in (b"cannot open shared object", b"error while loading shared",
                               b"undefined symbol", b"version `")):
        for lib in ("hipblaslt", "hipblas", "rocblas"):
            if b"lib" + lib.encode() + b".so" in line:
                return lib
        return "runtime"
    if b"rocblas error" in line or b"tensilelibrary" in line:
        return "rocblas"
    if any(w in line for w in (b"out of memory", b"failed to allocate", b"hiperroroutofmemory")):
        return "allocation"
    if any(w in line for w in (b"invalid device", b"no usable gpu", b"no rocm",
                               b"failed to initialize rocm", b"no hip-capable")):
        return "device"


def hip_environment(folder, ordinal):
    # Keep the child isolated. In particular do not inherit API credentials.
    roots = [Path("/opt/rocm")]
    configured = Path(os.environ.get("ROCM_PATH", ""))
    if configured.is_absolute() and configured != roots[0]:
        roots.insert(0, configured)
    roots.extend(sorted(Path("/opt").glob("rocm-7.2.*"), reverse=True))
    libraries = [str(root / name) for root in roots for name in ("lib", "lib64")]
    return dict(PATH="/usr/bin:/bin", HOME=str(folder), LC_ALL="C.UTF-8",
                LD_LIBRARY_PATH=":".join(dict.fromkeys(libraries)), HIP_VISIBLE_DEVICES=str(ordinal))


def hip_device(folder, env, *, api="hip", payload=None, state=None, arch=None, moe=False, binary=None, fit=None,
               diagnostics=None, layout=None):
    # Query the same binary under the exact device mask used for inference.
    try:
        binary = binary or (CUDA_BINARY if api == "cuda" else HIP_BINARY)
        result = subprocess.run([str(binary), "--list-devices"], env=env, cwd=folder,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=20)
    except OSError as exc:
        raise HipBenchmarkError("binary") from exc
    except subprocess.TimeoutExpired as exc:
        raise HipBenchmarkError("timeout") from exc
    if result.returncode:
        reason = hip_failure(result.stdout) or "runtime"
        print(f"llama.cpp GPU device check: {reason}, exit {result.returncode}", file=sys.stderr, flush=True)
        raise HipBenchmarkError(reason)
    prefix = rb"CUDA" if api == "cuda" else rb"(?:ROCm|HIP)"
    devices = re.findall(rb"^[ \t]*(" + prefix + rb"\d+):[ \t]+(.*)$", result.stdout, re.M | re.I)
    if len(devices) != 1:
        raise HipBenchmarkError("device")
    if payload is not None:
        # llama.cpp must also work without the native projection plugin.
        available = re.search(rb"\((\d+) MiB, (\d+) MiB free\)", devices[0][1])
        if not available:
            raise HipBenchmarkError("probe")
        total, free = (int(value) * memory.MIB for value in available.groups())
        shared = memory.unified(arch)
        pool = "shared" if shared else "gpu"
        try:
            host = memory.available()
            if shared and (layout or moe) and host is None:
                raise HipBenchmarkError("budget")
            config = memory.choose_gguf_policy(state, moe, layout, payload, host, free=free,
                                                total=total, shared=shared, fit=fit)
            budget = memory.budget(free, total, host, config, shared=shared)
        except memory.ReserveExhausted:
            budget = 0
        except ValueError as exc:
            raise HipBenchmarkError("probe") from exc
        if diagnostics is not None:
            # Snapshot from this admission decision. No second probe or user data.
            weights = (payload + memory.MIB - 1) // memory.MIB
            diagnostics.update(weightsMiB=weights, budgetMiB=budget,
                               capMiB=config["capMiB"], reserveMiB=config["reserveMiB"],
                               gpuFreeMiB=free//memory.MIB,
                               hostAvailableMiB=host//memory.MIB if host is not None else None,
                               shortfallMiB=max(0,weights-budget))
        if not budget:
            raise HipBenchmarkError("budget", memory.admission(payload, config, pool, 0))
        if fit is not None:
            # llama.cpp optimizes GPU residency. Allow room for the entire
            # model on the host as well, including on cgroup-limited UMA.
            if host is None:
                raise HipBenchmarkError("budget")
            host_limit = max(0, host // memory.MIB - config["reserveMiB"])
            if payload > host_limit * memory.MIB:
                raise HipBenchmarkError("budget", memory.admission(payload, config, "host", host_limit))
            budget = min(fit.get("limit", budget), budget)
            if budget < 1:
                raise HipBenchmarkError("budget", memory.admission(payload, config, pool, 0))
            if fit.get("preferFull") and api == "hip" and not fit.get("experts"):
                # The live budget includes the host/cgroup, persistent cap,
                # operator limit and model-specific context/workspace reserve.
                fit["full"] = payload <= budget * memory.MIB
            if fit.get("experts"):
                # Keep the entire verified GGUF set admissible. Host experts
                # share the UMA pool with GPU weights, but the cache is an
                # additional copy. Round payload up before computing slack.
                weights = (payload + memory.MIB - 1) // memory.MIB
                if not moe or weights > budget:
                    raise HipBenchmarkError("budget", memory.admission(payload, config, pool, budget))
                requested = min(4096, payload // (8 * memory.MIB))
                # On discrete GPUs the host copy does not consume VRAM.
                # Retain the full-model ceiling and verify actual device
                # buffers + cache against the limit in read_placement.
                room = budget - weights if shared else budget
                cache = min(requested, room)
                if cache < 256:
                    raise HipBenchmarkError("cache", memory.admission(payload, config, pool, budget, cache=True))
                fit.update(cache=cache, requested=requested, weights=weights)
            fit.update(limit=budget, margin=free//memory.MIB - budget)
        elif payload > budget * memory.MIB:
            raise HipBenchmarkError("budget", memory.admission(payload, config, pool, budget))
    return devices[0][0].decode("ascii")


def hip_options(device, layers="all"):
    # b13414 common/log.cpp maps LLAMA_LOG_INFO (GGML_LOG_LEVEL_INFO)
    # to LOG_LEVEL_TRACE. Level 3 hides both required load_tensors records.
    return ["--device", device, "--gpu-layers", layers, "--fit", "off",
            "--log-colors", "off", "--log-verbosity", "4"]


def fit_options(device, plan, context=4096):
    if plan.get("experts"):
        return [*hip_options(device),"--cpu-moe","--moe-cache-mib",str(plan["cache"])]
    if plan.get("full"):
        return hip_options(device)
    # The pinned fitter handles expert tensor overrides as well as layers.
    # An explicit --gpu-layers would disable its search.
    return ["--device", device, "--fit", "on", "--fit-target", str(plan["margin"]),
            "--fit-ctx", str(context), "--log-colors", "off", "--log-verbosity", "4"]


def server_command(binary, sock, model, name, threads, options, context=4096, *, batch_threads=None):
    if batch_threads is None:
        batch_threads = threads
    return [str(binary), "--host", sock, "--model", str(model), "--alias", name,
            "--threads", str(threads), "--threads-batch", str(batch_threads), "--ctx-size", str(context),
            "--parallel", "1", "--no-ui", "--no-warmup", "--reasoning", "off",
            "--no-cache-prompt", "--cache-ram", "0", *options]


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def audit_options(tile, no_checkpoints=False):
    if tile not in (512,1024) or type(no_checkpoints) is not bool:
        raise ValueError("invalid reference profile")
    return ["--batch-size",str(tile),"--ubatch-size",str(tile),
            "--flash-attn","on","--cache-type-k","f16","--cache-type-v","f16",
            *(["--ctx-checkpoints","0"] if no_checkpoints else [])]


def admission_layout(state, name, *, audit=False):
    """Use complete file sizes. A model's name or active expert count is not its footprint."""
    payload = installed_bytes(state, name)
    # Pinned recurrent Qwen4 has a separate workspace policy. Use the
    # attention planner only for conventional GQA and MHA architectures.
    context = "4096" if audit else os.environ.get("STRATO_GGUF_CONTEXT", "4096")
    cache = "f16" if audit else os.environ.get("STRATO_GGUF_KV", "f16")
    minimum = None if audit else os.environ.get("STRATO_GGUF_MIN_CONTEXT")
    if name not in LOCAL and (name in QWEN_MOE or
                              (minimum is None and payload < 8 * 1024**3 and context == "4096" and cache == "f16")):
        return None, payload
    folder = location(state, name)
    paths = []
    for filename, _, size in LARGE[name][1]:
        path = folder / filename
        if name in LOCAL and path.stat().st_size != size:
            raise Unavailable("incorrect local GGUF part size")
        paths.append(path)
    try:
        allowed = tuple(map(str, CONTEXTS))
        if context not in allowed or (minimum is not None and minimum not in allowed):
            raise ValueError("invalid GGUF context")
        if minimum is None:
            layout = gguf_plan(paths, context=int(context), cache=cache)
        else:
            layout = gguf_profiles(paths, minimum=int(minimum), maximum=int(context), cache=cache)
    except ValueError as exc:
        raise Unavailable("unsupported GGUF geometry or cache profile") from exc
    if layout["weightsBytes"] != payload:
        raise Unavailable("GGUF size changed during planning")
    return layout, payload


class Bundled(LocalProvider):
    kind = "bundled"
    path = "/v1"

    def __init__(self, state, name, threads, *, target=None, digest=None, payload=None, fit=None, audit_tile=None, audit_no_checkpoints=False):
        cuda = target and target[0] == "cuda"
        self.backend = CUDA_BACKEND if cuda else HIP_BACKEND if target else BACKEND
        self.failure = None
        if fit is not None and (not target or name not in LARGE or not payload):
            raise HipBenchmarkError("device")
        self.fit = fit
        self.total_layers = 0
        self.layers = 0
        self.buffer_mib = 0
        self.reader = None
        self.confirmed = threading.Event()
        self.name = name
        self.batch_threads = threads
        self.explicit_batch = (name in LARGE and audit_tile is None and "STRATO_GGUF_BATCH_THREADS" in os.environ)
        if self.explicit_batch:
            batch = os.environ["STRATO_GGUF_BATCH_THREADS"]
            if not re.fullmatch(r"[1-9][0-9]{0,5}", batch) or int(batch) > cpu_limit():
                raise Unavailable("invalid STRATO_GGUF_BATCH_THREADS for available CPUs")
            self.batch_threads = int(batch)
        self.process = None
        self.tmp = tempfile.TemporaryDirectory(prefix="studio-llm-")
        folder = Path(self.tmp.name)
        self.socket = str(folder / "api.sock")
        try:
            env = {"PATH": "/usr/bin:/bin", "HOME": str(folder), "LC_ALL": "C.UTF-8"}
            options = ["--log-disable"]
            self.layout = None
            self.placement_limit = None
            context = 4096
            original = shard_snapshot(state, name) if name in LOCAL else None
            if name in LARGE:
                # Existing Qwen4 GPU callers have already measured all shards.
                # Preserve the pre-hash GPU budget check for their recurrent layout.
                if target and name in QWEN_MOE and type(payload) is int and payload > 0:
                    measured = payload
                else:
                    self.layout, measured = admission_layout(state, name, audit=audit_tile is not None)
                if target and payload != measured:
                    raise Unavailable("GGUF size changed before admission")
                if not target and (self.layout or name in QWEN_MOE):
                    available = memory.available()
                    config = memory.choose_gguf_policy(state, name in QWEN_MOE, self.layout, measured, available)
                    if available is None or measured + config["reserveMiB"] * memory.MIB > available:
                        raise Unavailable("insufficient host memory for GGUF weights, KV and workspace")
            if target:
                if cuda:
                    env.update(CUDA_VISIBLE_DEVICES=str(target[2]), CUDA_DEVICE_ORDER="PCI_BUS_ID",
                               LD_LIBRARY_PATH="/usr/local/cuda-13.1/lib64:/usr/local/cuda/lib64")
                else:
                    env = hip_environment(folder, target[2])
                diagnostics = {} if self.layout and fit is None else None
                self.device = hip_device(folder, env, api=target[0], payload=payload, state=state, arch=target[1],
                                         moe=name in QWEN_MOE, fit=fit, layout=self.layout, diagnostics=diagnostics)
                if diagnostics is not None:
                    self.placement_limit = diagnostics["budgetMiB"]
            if self.layout:
                context = self.layout["context"]
            if target:
                options = hip_options(self.device) if fit is None else fit_options(self.device, fit, context)
            if name in LARGE:
                # Keep the original numbered names so llama.cpp can map all shards.
                before_hash = time.perf_counter()
                model = verified_path(state, name)
                self.verify_ms = (time.perf_counter()-before_hash)*1000
                if (installed_bytes(state, name) != measured
                        or original is not None and shard_snapshot(state, name) != original):
                    raise Unavailable("GGUF set changed during admission")
            else:
                model = folder / "model.gguf"
                snapshot_model(state / (name + ".gguf"), model, digest or WEIGHTS[name][2])
            if self.layout and audit_tile is None:
                cache = self.layout.get("cache", "f16")
                options.extend(["--cache-type-k", cache, "--cache-type-v", cache])
                if cache == "q8_0":
                    options.extend(["--flash-attn", "on"])
            if audit_tile is not None:
                if not target or fit is not None:
                    raise ValueError("invalid reference profile")
                options.extend(audit_options(audit_tile,audit_no_checkpoints))
            elif audit_no_checkpoints:
                raise ValueError("checkpoint switch requires an audit profile")
            self.context = context
            cmd = server_command(CUDA_BINARY if cuda else HIP_BINARY if target else BINARY, self.socket,
                                 model, name, threads, options, context, batch_threads=self.batch_threads)
            self.process = subprocess.Popen(cmd,
                cwd=folder, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if target else subprocess.DEVNULL,
                stderr=subprocess.STDOUT if target else subprocess.DEVNULL)
            if target:
                self.reader = threading.Thread(target=self.read_placement, daemon=True)
                self.reader.start()
            deadline = time.monotonic() + (300 if name in LARGE else 120 if target else 60)
            while self.alive and time.monotonic() < deadline:
                try:
                    ready = self.request("/health").get("status") == "ok"
                except Unavailable:
                    ready = False
                if ready:
                    if target and (not self.confirmed.wait(3) or self.failure in ("budget", "placement")):
                        raise HipBenchmarkError(self.failure or "placement")
                    return
                time.sleep(0.1)
            if target:
                if not self.alive:
                    self.reader.join(timeout=2)
                reason = self.failure or ("timeout" if self.alive else "startup")
                print(f"llama.cpp GPU startup: {reason}, exit {self.process.poll()}", file=sys.stderr, flush=True)
                raise HipBenchmarkError(reason)
            raise Unavailable("bundled provider did not start")
        except BaseException:
            self.close()
            raise

    def read_placement(self):
        # Drain without persisting server output. Only startup evidence counts.
        buffer = re.compile(rb"\b" + re.escape(self.device.encode("ascii")) +
                            rb"\s+model buffer size\s*=\s*([0-9]{1,9}(?:\.[0-9]+)?) MiB", re.I)
        fit = getattr(self, "fit", None)
        limit = getattr(self, "placement_limit", None)
        cache = re.compile(rb"\b" + re.escape(self.device.encode("ascii")) +
            rb"\s+MoE cache size =\s+([0-9]{1,9}\.[0-9]{2}) MiB for ([0-9]{1,9}\.[0-9]{2}) MiB of host experts")
        with self.process.stdout as stream:
            while line := stream.readline(4096):
                if self.confirmed.is_set():
                    continue
                if self.failure in ("budget", "placement"):
                    continue
                self.failure = hip_failure(line) or self.failure
                if fit is not None:
                    if b"failed to fit params" in line or b"error while trying to fit params" in line:
                        self.failure = "budget"
                        self.confirmed.set()
                        continue
                    if b"fitting params to free memory took" in line:
                        self.layers = self.total_layers = 0
                        self.buffer_mib = 0
                        continue
                match = re.search(rb"offloaded (\d{1,5})/(\d{1,5}) layers to GPU", line)
                if match:
                    actual, total = map(int, match.groups())
                    self.total_layers = total
                    self.layers = actual if actual == total or (fit is not None and not fit.get("full") and 0 < actual < total) else 0
                    if fit is not None:
                        self.buffer_mib = 0
                match = buffer.search(line)
                if match:
                    self.buffer_mib += float(match[1])
                if fit is not None:
                    if fit.get("experts"):
                        evidence = cache.search(line)
                        if evidence:
                            size, host = map(float,evidence.groups())
                            if self.layers != self.total_layers or not self.layers or not self.buffer_mib or not 0 < size < host:
                                self.failure = "placement"
                            elif size > fit["cache"] or self.buffer_mib+size > fit["limit"]:
                                self.failure = "budget"
                            else:
                                fit.update(resident=size,host=host)
                            self.confirmed.set()
                        continue
                    limit = fit["limit"]
                # Count every device buffer, including full placement with
                # an operator profile. Never stop at the first positive line.
                if limit is not None:
                    if b"constructing llama_context" in line:
                        if not self.layers or not self.buffer_mib:
                            self.failure = "placement"
                        elif self.buffer_mib > limit:
                            self.failure = "budget"
                        self.confirmed.set()
                elif self.layers and self.buffer_mib:
                    self.confirmed.set()

    def request(self, suffix, body=None):
        data = super().request(suffix, body)
        if suffix == "/chat/completions":
            self.timings = {}
            if getattr(self, "explicit_batch", False):
                self.timings["llamaBatchThreads"] = self.batch_threads
            timing = data.get("timings")
            if isinstance(timing, dict):
                for key, field in (("prompt_ms", "llamaPromptMs"), ("predicted_per_second", "llamaDecodeRate")):
                    value = timing.get(key)
                    if type(value) in (float, int) and 0 < value < 1e9 and math.isfinite(value):
                        self.timings[field] = value
        return data

    def connection(self, timeout):
        return UnixConnection(self.socket, timeout)

    @property
    def alive(self):
        return self.process is not None and self.process.poll() is None

    def inventory(self):
        if not self.alive or self.request("/health").get("status") != "ok":
            raise Unavailable("bundled provider unavailable")
        return {self.name: self.backend}

    def close(self):
        if self.alive:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.reader and self.reader.is_alive():
            self.reader.join(timeout=2)
        self.tmp.cleanup()
