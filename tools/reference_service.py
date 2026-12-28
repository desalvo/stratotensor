#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Opt-in loopback-only single-model inference reference. Not a production API."""
import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import queue
import re
import stat
import sys
import shutil
import signal
import select
import subprocess
import tempfile
import threading
import time

from chat_messages import MAX_JSON, pack_messages, unique_object
from packed_options import TARGETS, CUDA_FIELDS, HIP_FIELDS, packed_args, verify_gpu_result

MAX_MODEL_BYTES = 1024 * 1024 * 1024
MAX_REPLY = 256 * 1024
MAX_NEW = 256
MAX_STREAM = 8 * 1024 * 1024
REQUEST_ID = re.compile(r"[0-9a-f]{32}")


def cpu_limit():
    """Logical CPUs available to the process, including affinity and cgroup quotas."""
    limit = os.cpu_count() or 1
    if hasattr(os, "sched_getaffinity"):
        limit = min(limit, len(os.sched_getaffinity(0)))
    root = Path("/sys/fs/cgroup")
    try:
        group = next(row[3:] for row in Path("/proc/self/cgroup").read_text().splitlines()
                     if row.startswith("0::"))
        folder = (root / group.lstrip("/")).resolve()
        if not folder.is_relative_to(root) or not folder.exists():
            folder = root
        while True:
            if (folder / "cpu.max").is_file():
                quota, period = (folder / "cpu.max").read_text().split()
                if quota != "max" and int(period) > 0:
                    limit = min(limit, (int(quota) + int(period) - 1) // int(period))
            if folder == root:
                break
            folder = folder.parent
    except (OSError, ValueError, StopIteration):
        pass
    return max(1, limit)


class BadRequest(ValueError):
    pass


class Unavailable(RuntimeError):
    pass


class DraftMismatch(Unavailable):
    pass


class HipBenchmarkError(Unavailable):
    """Fixed public error codes. Never forward a worker log or model path."""
    reasons = frozenset(("probe", "budget", "cache", "moeplugin", "weights", "storage", "binary", "runtime",
                         "hipblas", "rocblas", "hipblaslt", "device", "allocation",
                         "placement", "timeout", "startup", "generation"))

    def __init__(self, reason, admission=None):
        self.admission = admission if reason in ("budget", "cache") else None
        super().__init__("benchmark-hip-" + (reason if reason in self.reasons else "startup"))


def parse_request(raw, maximum=MAX_NEW):
    try:
        if len(raw) > MAX_JSON:
            raise ValueError("request too large")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(data, dict):
            raise ValueError("object required")
        n = data.get("max_new_tokens")
        if type(n) is not int or not 1 <= n <= maximum:
            raise ValueError("invalid generation budget")
        if set(data) == {"prompt", "max_new_tokens"} and isinstance(data["prompt"], str):
            prompt = data["prompt"].encode("utf-8")
            if not 1 <= len(prompt) <= 16384:
                raise ValueError("invalid text size")
            return "encode", prompt, n
        if set(data) == {"messages", "max_new_tokens"}:
            return "chatml", pack_messages(data["messages"]), n
        raise ValueError("invalid schema")
    except (ValueError, RecursionError, TypeError) as error:
        raise BadRequest("invalid generation request") from error


def snapshot_model(source, destination, expected, limit=MAX_MODEL_BYTES):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("expected lowercase SHA256 digest")
    digest = hashlib.sha256()
    size = 0
    if not Path(source).is_file():
        raise ValueError("not a regular model file")
    with Path(source).open("rb") as src:
        metadata = os.fstat(src.fileno())
        if not stat.S_ISREG(metadata.st_mode) or not 1 <= metadata.st_size <= limit:
            raise ValueError("invalid model size or format")
        with Path(destination).open("xb") as dst:
            while chunk := src.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise ValueError("model exceeds snapshot limit")
                digest.update(chunk)
                dst.write(chunk)
    if not hmac.compare_digest(digest.hexdigest(), expected):
        raise ValueError("model digest mismatch")
    Path(destination).chmod(0o400)


def valid_ids(ids, max_count, vocab):
    return (isinstance(ids, list) and 1 <= len(ids) <= max_count
            and all(type(i) is int and 0 <= i < vocab for i in ids))


def gpu_host_environment():
    """Limit spill work to the process quota. Attention and spill run in disjoint phases."""
    threads = os.environ.get("STRATO_GPU_CPU_THREADS", "1")
    stride = os.environ.get("STRATO_GPU_CPU_K_STRIDE", "0")
    overlap = os.environ.get("STRATO_GPU_CPU_OVERLAP", "0")
    if (not re.fullmatch("[1-8]", threads) or not re.fullmatch("0|[1-9][0-9]?", stride)
            or int(stride) > 64 or overlap not in ("0", "1")):
        raise ValueError("invalid native GPU cooperation settings")
    available = cpu_limit()
    return dict(os.environ, STRATO_GPU_CPU_THREADS=str(min(available, int(threads))),
                STRATO_GPU_CPU_K_STRIDE=stride, STRATO_GPU_CPU_OVERLAP=overlap)


def hip_host_environment():
    # Keep HIP host work inside the service CPU quota, including the submitter.
    value = os.environ.get("STRATO_HIP_ATTENTION_THREADS", "auto")
    if value != "auto" and not re.fullmatch("[0-8]", value):
        raise ValueError("STRATO_HIP_ATTENTION_THREADS must be auto or 0..8")
    count = min(cpu_limit(), 8 if value == "auto" else int(value))
    return dict(gpu_host_environment(), STRATO_HIP_ATTENTION_THREADS=str(count))


def check_gpu_host(info, env):
    threads, stride = int(env["STRATO_GPU_CPU_THREADS"]), int(env["STRATO_GPU_CPU_K_STRIDE"])
    fields = ("gpu_cpu_threads", "gpu_cpu_key_stride", "gpu_cpu_keys", "gpu_cpu_matrices", "gpu_cpu_payload_bytes")
    # Older plugins may continue using the original default placement.
    if not any(k in info for k in fields) and (threads, stride, env["STRATO_GPU_CPU_OVERLAP"]) == (1, 0, "0"):
        return
    if (any(type(info.get(k)) is not int for k in fields)
            or info["gpu_cpu_threads"] != threads or info["gpu_cpu_key_stride"] != stride
            or not 0 <= info["gpu_cpu_keys"] <= info["gpu_cpu_matrices"]
            or not 0 <= info["gpu_cpu_payload_bytes"] <= info["weight_payload_bytes"]
            or bool(info["gpu_cpu_matrices"]) != bool(info["gpu_cpu_payload_bytes"])):
        raise Unavailable("invalid mixed placement")


class Worker:
    """One native process, one outstanding request; failed transport is terminal."""
    def __init__(self, command, context, timeout, limit=MAX_MODEL_BYTES, *, pass_fds=()):
        self.timeout = timeout
        env = (hip_host_environment() if "--packed-kernel=hip" in command else
               gpu_host_environment() if "--packed-kernel=cuda" in command else None)
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                                        stderr=subprocess.DEVNULL, bufsize=0, pass_fds=pass_fds)
        try:
            self.ready_info = self.read(timeout)
            info = self.ready_info
            if (info.get("protocol") != "STRWORK1" or info.get("ready") is not True
                    or info.get("context") != context or type(info.get("vocab")) is not int
                    or not 1 <= info["vocab"] <= 1_000_000
                    or any(type(info.get(k)) is not int or not 0 <= info[k] <= limit
                           for k in ("kv_payload_bytes", "weight_payload_bytes"))):
                raise Unavailable("invalid worker handshake")
            if env is not None:
                check_gpu_host(info, env)
        except BaseException:
            self.close()
            raise

    @property
    def alive(self):
        return self.process.poll() is None

    def close(self):
        if self.alive:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        for f in (self.process.stdin, self.process.stdout):
            if f:
                f.close()

    def read(self, timeout, frame=None, *, limit=MAX_REPLY):
        result = queue.Queue(maxsize=1)
        def reader():
            try:
                # Deadline covers bounded write as well as read; even a blocked
                # pipe cannot hold the local server indefinitely.
                if frame is not None:
                    view = memoryview(frame)
                    while view:
                        written = self.process.stdin.write(view)
                        if not written:
                            raise OSError("worker write failed")
                        view = view[written:]
                result.put(self.process.stdout.readline(limit + 1))
            except (OSError, ValueError):
                result.put(b"")
        threading.Thread(target=reader, daemon=True).start()
        try:
            line = result.get(timeout=timeout)
            if not line.endswith(b"\n") or len(line) > limit:
                raise ValueError("invalid response frame")
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("invalid response")
            return obj
        except (queue.Empty, ValueError, RecursionError) as error:
            self.close()
            raise Unavailable("worker unavailable") from error

    def validate_result(self, obj, n):
        if (obj.get("resident") is not True or obj.get("load_seconds") != 0
                or not valid_ids(obj.get("tokens"), n, self.ready_info["vocab"])
                or any(obj.get(k) != self.ready_info[k] for k in ("weight_payload_bytes", "kv_payload_bytes"))
                or type(obj.get("prefill_and_generate_seconds")) not in (int, float)
                or not math.isfinite(obj["prefill_and_generate_seconds"])
                or obj["prefill_and_generate_seconds"] < 0):
            raise Unavailable("invalid worker output")
        backend = self.ready_info.get("backend")
        if backend in ("hip-ggml-hybrid-reference", "cuda-ggml-hybrid-reference"):
            if type(obj.get("gpu_projections")) is not int or obj["gpu_projections"] <= 0:
                raise Unavailable("missing completed GPU operations")
            fields = HIP_FIELDS if backend.startswith("hip-") else CUDA_FIELDS
            if any(obj.get(k) != self.ready_info.get(k) for k in (*fields, "device_only_weight_payload_bytes",
                    "gpu_cpu_threads", "gpu_cpu_key_stride", "gpu_cpu_keys", "gpu_cpu_matrices", "gpu_cpu_payload_bytes")):
                raise Unavailable("GPU worker backend changed")
            if "gpu_cpu_threads" in self.ready_info:
                count = obj.get("gpu_cpu_overlap")
                decoded = obj.get("gpu_cpu_overlap_decode")
                if (type(count) is not int or type(decoded) is not int or not 0 <= decoded <= count
                        or count > obj["gpu_projections"]):
                    raise Unavailable("invalid mixed projection counters")
        return obj

    def stream(self, ids, n, on_token, eos=None):
        """Credit-based stream; cancel is acknowledged by the final native frame."""
        if not self.alive or self.ready_info.get("streaming") is not True:
            raise Unavailable("streaming worker unavailable")
        deadline = time.monotonic() + self.timeout
        def read(frame):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Unavailable("stream deadline")
            return self.read(remaining, frame)
        try:
            frame = ("stream " + " ".join(map(str, [n, *ids])) + "\n").encode("ascii")
            tokens = []
            while True:
                obj = read(frame)
                if set(obj) != {"token"} or not valid_ids([obj["token"]], 1, self.ready_info["vocab"]):
                    raise Unavailable("invalid token event")
                tokens.append(obj["token"])
                cancelled = not on_token(tokens.copy())
                frame = b"cancel\n" if cancelled else b"next\n"
                if cancelled or len(tokens) == n or tokens[-1] == eos:
                    result = self.validate_result(read(frame), n)
                    if result.get("cancelled") is not cancelled or result["tokens"] != tokens:
                        raise Unavailable("inconsistent terminal event")
                    return result
        except BaseException:
            self.close()
            raise

    def branches(self, prompts, n, *, share=True):
        """One principal, model and request only. No state persists after return."""
        vocab = self.ready_info["vocab"]
        if (self.ready_info.get("branches") is not True or type(share) is not bool
                or type(n) is not int or not 1 <= n <= 256
                or type(prompts) is not list or not 1 <= len(prompts) <= 16
                or len(prompts)*n > 1024
                or not all(valid_ids(ids, self.ready_info["context"]-n, vocab) for ids in prompts)):
            raise ValueError("invalid branch group")
        fields = ["fork" if share else "separate", n, len(prompts)]
        for ids in prompts:
            fields.extend([len(ids), *ids])
        frame = (" ".join(map(str, fields)) + "\n").encode("ascii")
        if len(frame)>65537:
            raise ValueError("branch frame too large")
        try:
            obj = self.read(self.timeout, frame)
            rows = obj.get("branches")
            if (not isinstance(rows, list) or len(rows)!=len(prompts)
                    or type(obj.get("seconds")) not in (float,int)
                    or not math.isfinite(obj["seconds"]) or obj["seconds"]<0):
                raise Unavailable("invalid branch response")
            for ids, row in zip(prompts, rows):
                if (not isinstance(row, dict) or not valid_ids(row.get("tokens"), n, vocab)
                        or any(type(row.get(k)) is not int or row[k]<0 for k in
                               ("reused","accepted","decode_blocks","prefill_blocks"))
                        or row["reused"]>=len(ids) or (not share and row["reused"])
                        or not 1<=row["prefill_blocks"]<=len(ids)-row["reused"]
                        or row["accepted"]+row["decode_blocks"]!=len(row["tokens"])-1):
                    raise Unavailable("invalid branch result")
            return obj
        except (OSError, Unavailable):
            self.close()
            raise Unavailable("worker unavailable") from None

    def generate(self, ids, n):
        if not self.alive:
            raise Unavailable("worker unavailable")
        try:
            frame = (" ".join(map(str, [n, *ids])) + "\n").encode("ascii")
            obj = self.read(self.timeout, frame)
            if "error" in obj:
                raise Unavailable("native generation failed")
            if obj.get("cancelled", False) is not False:
                raise Unavailable("unexpected cancellation")
            return self.validate_result(obj, n)
        except (OSError, Unavailable):
            self.close()
            raise Unavailable("worker unavailable") from None


class PipeCancelled(Unavailable):
    """A cancelled private exchange cannot safely reuse a partial frame."""


def cancelled_before_generation():
    """Zero counters are reserved for a request stopped before any inference."""
    return dict(finish_reason="cancelled", native_generated_tokens=0, prompt_tokens=0, seconds=0)


class AcceleratorPipe(Worker):
    """Serial ggml and FLM pipes. Keep one deadline across a whole exchange."""

    def read(self, timeout, frame=None, *, limit=MAX_REPLY, cancelled=None):
        if not hasattr(select, "poll") or os.name != "posix":
            return super().read(timeout, frame, limit=limit)
        deadline = time.monotonic() + timeout
        try:
            if not hasattr(self, "_pending"):
                self._in_fd = self.process.stdin.fileno()
                self._out_fd = self.process.stdout.fileno()
                os.set_blocking(self._in_fd, False)
                os.set_blocking(self._out_fd, False)
                self._pending = bytearray()

            def wait(fd, event):
                poller = select.poll()
                poller.register(fd, event)
                while True:
                    if cancelled is not None and cancelled.is_set():
                        raise PipeCancelled("accelerator exchange cancelled")
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError
                    # Check Stop even before a slow FLM server sends its
                    # first byte. Keep uninterruptible reads at one poll.
                    ms = math.ceil(left * 1000)
                    if poller.poll(ms if cancelled is None else min(50, ms)):
                        return

            if frame is not None:
                view = memoryview(frame)
                while view:
                    wait(self._in_fd, select.POLLOUT)
                    try:
                        size = os.write(self._in_fd, view)
                    except BlockingIOError:
                        continue
                    if not size:
                        raise OSError("pipe closed")
                    view = view[size:]

            buf = self._pending
            end = buf.find(b"\n")
            while end < 0 and len(buf) < limit:
                wait(self._out_fd, select.POLLIN)
                try:
                    chunk = os.read(self._out_fd, min(16384, limit - len(buf)))
                except BlockingIOError:
                    continue
                if not chunk:
                    raise OSError("pipe closed")
                start = len(buf)
                buf.extend(chunk)
                end = buf.find(b"\n", start)
            if end < 0 or end >= limit or time.monotonic() >= deadline:
                raise ValueError("invalid response frame")
            obj = json.loads(buf[:end])
            del buf[:end+1]
            if not isinstance(obj, dict):
                raise ValueError("invalid response")
            return obj
        except PipeCancelled:
            self.close()
            raise
        except (OSError, ValueError, RecursionError, OverflowError) as error:
            self.close()
            raise Unavailable("worker unavailable") from error


class Tokenizer(Worker):
    """One bounded, serial byte-BPE process for a verified model snapshot."""
    def __init__(self, binary, model, timeout):
        self.timeout = min(30,timeout)
        import io
        self.lock = threading.Lock()
        self.process = subprocess.Popen([binary,str(model),"worker"],stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        self.process.stdout = io.BufferedReader(self.process.stdout)
        try:
            if self.read(self.timeout).get("protocol") != "STBPE1":
                raise Unavailable("invalid tokenizer handshake")
        except BaseException:
            self.close()
            raise

    def request(self, operation, payload):
        if operation not in ("encode","decode","chatml") or len(payload)>262144:
            raise ValueError("invalid tokenizer request")
        with self.lock:
            reply = self.read(self.timeout,f"{operation} {len(payload)}\n".encode()+payload,
                              limit=8*1024*1024+64 if operation=="decode" else 3*1024*1024)
            if reply.get("rejected") is True:
                raise subprocess.CalledProcessError(1,"strato-tokenize")
            if operation=="decode" and isinstance(reply.get("hex"),str):
                try:
                    return bytes.fromhex(reply["hex"])
                except ValueError:
                    pass
            elif operation!="decode":
                ids = reply.get("ids")
                if isinstance(ids,list) and all(type(i) is int and 0<=i<1000000 for i in ids):
                    return " ".join(map(str,ids)).encode()
            self.close()
            raise Unavailable("bad tokenizer frame")


def phase_rates(prompt, generated, first, decode):
    """Approximate prefill through first decision. Count only later decode steps."""
    out = {}
    if type(first) in (int,float) and 0 < first < 86400 and prompt > 0:
        out.update(prompt_tps=prompt/first, prompt_estimated=True)
    if type(decode) in (int,float) and 0 < decode < 86400 and generated > 1:
        out["response_tps"]=(generated-1)/decode
    return out


# Only these pinned dense Q4_K_M layouts use the larger native budgets.
# Keep the independent 4B digit-panel cap, and all small-model caps, unchanged.
DENSE_GIB = {"Qwen3-4B-Q4_K_M": 3, "Qwen3-8B-Q4_K_M": 6,
             "Qwen3-14B-Q4_K_M": 10, "Qwen3-32B-Q4_K_M": 22}


def dense_name(digest):
    from qwen_catalog import LARGE
    return next((name for name in DENSE_GIB if LARGE[name][1][0][1] == digest), None)


def check_dense_room(model, context, path, scratch, piped, *, mapped=False):
    from device_memory import available, policy, MIB
    payload = path.stat().st_size
    layers = {"Qwen3-8B-Q4_K_M": 36, "Qwen3-14B-Q4_K_M": 40, "Qwen3-32B-Q4_K_M": 64}[model]
    # The native decoder uses FP32 keys and values at 8 heads x 128 lanes.
    required = payload + 2 * layers * context * 8 * 128 * 4
    if payload <= 0 or required > DENSE_GIB[model] * MAX_MODEL_BYTES:
        raise ValueError("dense model size or context exceeds limit")
    # File-backed weight pages are evictable. Always budget the full native
    # KV, workspace, configured reserve and at least 4 GiB for page residency.
    if mapped:
        if not piped:
            raise ValueError("mapped weights require a Linux pipe")
        required -= max(0, payload - 4096*MIB)
    room = available()
    if room is None and sys.platform.startswith("linux"):
        raise ValueError("cannot measure native model headroom")
    if room is not None and room < required + (1024 + policy()["reserveMiB"]) * MIB:
        raise ValueError("insufficient memory for dense weights, cache and workspace")
    if shutil.disk_usage(scratch).free < (1 if piped else 2) * payload + 256 * MIB:
        raise ValueError("insufficient scratch space for native model")


def packed_worker(export, decoder, options, context, timeout, limit, *, mapped_path=None):
    if mapped_path is None:
        return _packed_worker(export, decoder, options, context, timeout, limit)
    if not sys.platform.startswith("linux") or export[-1] != "--packed-index":
        raise ValueError("mapped weights require a Linux index")
    fd = os.open(mapped_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        # The Rust reader and native worker must use exactly the same inode.
        source = [export[0], f"/proc/self/fd/{fd}", *export[2:]]
        return _packed_worker(source, decoder, [*options, f"--mapped-gguf-fd={fd}"],
                              context, timeout, limit, (fd,))
    finally:
        os.close(fd)


def _packed_worker(export, decoder, options, context, timeout, limit, snapshot=()):
    """Stream a verified Linux model over a private pipe, never the control channel."""
    deadline = time.monotonic() + timeout
    worker = None
    with subprocess.Popen(export, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, bufsize=0, pass_fds=snapshot) as writer:
        try:
            fd = writer.stdout.fileno()
            worker = AcceleratorPipe([decoder, f"--packed-fd={fd}", "--worker", *options],
                                     context, timeout, limit, pass_fds=(fd, *snapshot))
            info = worker.ready_info
            if info.get("file_backed", False) is not bool(snapshot):
                raise Unavailable("storage mode mismatch")
            if info["weight_payload_bytes"] + info["kv_payload_bytes"] > limit:
                raise Unavailable("aggregate worker payload exceeds budget")
            writer.stdout.close()
            if writer.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                raise Unavailable("model export failed")
            return worker
        except BaseException:
            if writer.poll() is None:
                writer.kill()
            if worker is not None:
                worker.close()
            raise


class ResidentModel:
    """Snapshot and verify a single operator-selected model; export/load once."""
    def __init__(self, model, expected_sha, rust_bin, decoder, context=128,
                 packed=True, kernel="scalar", timeout=120, hip_device=None, hip_budget_mib=None,
                 *, plan=None, threads=1, gpu_target=None, gpu_state=None):
        if not 2 <= context <= 4096:
            raise ValueError("invalid resident model options")
        if gpu_target is not None:
            if kernel != "scalar" or not packed or hip_device is not None or hip_budget_mib is not None or plan:
                raise ValueError("GPU target conflicts with backend options")
            kernel, arch, ordinal = gpu_target
            if ((kernel, arch) not in TARGETS
                    or type(ordinal) is not int or not 0 <= ordinal <= 255):
                raise ValueError("invalid GPU target")
            backend_args = [f"--packed-kernel={kernel}", f"--{kernel}-device={ordinal}"]
        else:
            backend_args = packed_args(packed, kernel, hip_device, hip_budget_mib)
        if type(threads) is not int or not 1 <= threads <= max(8, cpu_limit()):
            raise ValueError("invalid CPU thread count")
        limit = MAX_MODEL_BYTES
        self.qwen = plan in ("block", "qwen16")
        dense = dense_name(expected_sha) if self.qwen or gpu_target is not None else None
        if self.qwen and not dense:
            raise ValueError("large CPU plans restricted to pinned Qwen3")
        self.qwen = bool(dense)
        if dense:
            limit *= DENSE_GIB[dense]
            if plan == "qwen16":
                if DENSE_GIB[dense] != 3:
                    raise ValueError("digit panels require pinned Qwen3 4B")
                plan = "digit16"
        large = limit > 3 * MAX_MODEL_BYTES
        piped = large and sys.platform.startswith("linux") and Path("/proc/self/fd").is_dir()
        mapped = (large and piped and plan == "block" and gpu_target is None
                  and os.environ.get("STRATO_NATIVE_MMAP", "0") == "1")
        if large and kernel == "avx2" and plan == "block" and gpu_target is None:
            width = os.environ.get("STRATO_NATIVE_PREFILL_WIDTH", "auto")
            if width not in ("auto", "4", "64", "256"):
                raise ValueError("invalid native prefill width")
            if width != "auto":
                backend_args.append("--prefill-width=" + width)
        if plan is not None:
            if plan not in ("block", "digit16") or not packed or kernel == "hip":
                raise ValueError("requested plan requires packed CPU")
            backend_args.extend([f"--plan={plan}", f"--threads={threads}"])
        elif threads != 1:
            raise ValueError("threads require an explicit CPU plan")
        if not 1 <= timeout <= 600:
            raise ValueError("invalid timeout")
        self.last_generation = None
        self.context, self.timeout = context, timeout
        self.bpe = None
        self.tmp = tempfile.TemporaryDirectory(prefix="strato-resident-")
        self.worker = None
        try:
            base = Path(self.tmp.name)
            self.model = base / "model.gguf"
            if large:
                check_dense_room(dense, context, Path(model), base, piped, mapped=mapped)
            snapshot_model(Path(model).resolve(strict=True), self.model, expected_sha, limit)
            self.tokenizer = str((Path(rust_bin) / "strato-tokenize").resolve(strict=True))
            exporter = str((Path(rust_bin) / "strato-export-decoder").resolve(strict=True))
            decoder = str(Path(decoder).resolve(strict=True))
            meta = json.loads(self.tokenize("info"))
            if meta.get("protocol")=="STBPE1" and os.environ.get("STRATO_RESIDENT_BPE","1")!="0":
                self.bpe = Tokenizer(self.tokenizer,self.model,timeout)
            eos = meta["eos"]
            if eos is not None and (type(eos) is not int or eos < 0):
                raise ValueError("invalid EOS")
            reference = base / "reference.bin"
            export = [exporter, str(self.model), str(context), *(["--packed"] if packed else [])]
            if mapped:
                export[-1] = "--packed-index"
            if not piped:
                with reference.open("xb") as out:
                    subprocess.run(export, stdout=out, stderr=subprocess.DEVNULL, check=True, timeout=timeout)
                if not 1 <= reference.stat().st_size <= limit + 65536:
                    raise ValueError("invalid reference size")
            if gpu_target is not None:
                from device_memory import probe
                self.memory = probe(Path(decoder).with_name("bench"), ordinal, state=gpu_state, arch=arch)
                limit_mib = self.memory["budgetMiB"]
                backend_args.append(f"--{kernel}-budget-mib={limit_mib}")
            command = [decoder, str(reference), "--worker"]
            if eos is not None:
                command.append("--eos=" + str(eos))
            command.extend(backend_args)
            if piped:
                self.worker = packed_worker(export, decoder, command[3:], context, timeout, limit,
                                            mapped_path=self.model if mapped else None)
            else:
                self.worker = Worker(command, context, timeout, limit)
            if self.qwen and plan == "digit16":
                panel = self.worker.ready_info.get("index_bytes")
                if type(panel) is not int or not 0 < panel <= 4 * MAX_MODEL_BYTES:
                    raise ValueError("missing Qwen digit panel")
            if plan is not None and (self.worker.ready_info.get("plan") != plan
                                     or self.worker.ready_info.get("threads") != threads):
                raise ValueError("worker CPU configuration mismatch")
            if gpu_target is not None:
                verify_gpu_result(self.worker.ready_info, kernel, arch, ordinal, limit_mib)
            elif kernel == "hip":
                verify_gpu_result(self.worker.ready_info, "hip", "gfx1151", hip_device, hip_budget_mib)
            self.eos = eos
            if not piped:
                reference.unlink()  # The native decoder closed its input.
        except BaseException:
            self.close()
            raise

    def tokenize(self, operation, prompt=b""):
        if self.bpe is not None and operation!="info":
            return self.bpe.request(operation,prompt)
        return subprocess.check_output([self.tokenizer, str(self.model), operation],
                                       input=prompt, stderr=subprocess.DEVNULL, timeout=min(30, self.timeout))

    @property
    def alive(self):
        return self.worker is not None and self.worker.alive and (self.bpe is None or self.bpe.alive)

    def prepare(self, operation, prompt, n):
        if not self.alive:
            raise Unavailable("worker unavailable")
        if not 1 <= n <= MAX_NEW or n >= self.context:
            raise BadRequest("generation exceeds context")
        try:
            ids = [int(x) for x in self.tokenize(operation, prompt).split()]
        except (ValueError, subprocess.SubprocessError) as error:
            raise BadRequest("tokenizer refused prompt") from error
        if not valid_ids(ids, self.context - n, self.worker.ready_info["vocab"]):
            raise BadRequest("prompt exceeds context or vocabulary")
        return ids

    def record_generation(self, response):
        seconds = response["prefill_and_generate_seconds"]
        self.last_generation = {"tokens": len(response["tokens"]), "seconds": seconds,
                                "gpu_projections": response.get("gpu_projections", 0),
                                "cancelled": bool(response.get("cancelled"))}

    def generate(self, operation, prompt, n):
        before_tokens = time.perf_counter()
        ids = self.prepare(operation, prompt, n)
        encode_seconds = time.perf_counter()-before_tokens
        response = self.worker.generate(ids, n)
        self.record_generation(response)
        tokens = response["tokens"]
        before_decode = time.perf_counter()
        try:
            text = self.tokenize("decode", " ".join(map(str, tokens)).encode("ascii"))
        except subprocess.SubprocessError:
            raise Unavailable("output decoding failed") from None
        return dict(response, resident_bpe=self.bpe is not None, encode_seconds=encode_seconds,
                    detokenize_seconds=time.perf_counter()-before_decode, prompt_format=("qwen3-chatml" if self.qwen else "smollm-chatml") if operation == "chatml" else "raw-text",
                    prompt_tokens=len(ids), prompt_token_ids=ids,
                    text=text.decode("utf-8", errors="replace"),
                    finish_reason="eos" if tokens[-1] == self.eos else "length",
                    classification="unqualified-resident-reference")

    def stream(self, operation, prompt, n, emit, cancelled):
        ids = self.prepare(operation, prompt, 1)
        requested = n
        n = min(n, self.context - len(ids))
        def on_token(tokens):
            if cancelled.is_set():
                return False
            text = self.tokenize("decode", " ".join(map(str, tokens)).encode("ascii"))
            if len(text) > MAX_REPLY // 2:
                raise Unavailable("decoded text exceeds stream limit")
            emit({"type": "token", "token_id": tokens[-1], "generated_tokens": len(tokens),
                  "text": text.decode("utf-8", errors="replace")})
            return not cancelled.is_set()
        response = self.worker.stream(ids, n, on_token, self.eos)
        self.record_generation(response)
        # A cancelled token might not have been emitted if cancellation preceded
        # its callback; report emitted counts separately at the HTTP layer.
        return {"context_limited": n < requested and len(response["tokens"]) == n,
                "finish_reason": "cancelled" if response["cancelled"] else
                ("eos" if response["tokens"][-1] == self.eos else "length"),
                "prompt_tokens": len(ids), "native_generated_tokens": len(response["tokens"]),
                "seconds": response["prefill_and_generate_seconds"],
                **phase_rates(len(ids),len(response["tokens"]),response.get("first_token_seconds"),
                              response.get("decode_seconds"))}

    def close(self):
        if self.worker is not None:
            self.worker.close()
        if self.bpe is not None:
            self.bpe.close()
        self.tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def create_server(engine, token, port, models=None):
    # Explicit high-entropy secret, no browser/CORS or unauthenticated routes.
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("require a 32-byte token encoded as lowercase hex")
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("invalid port")

    state_lock = threading.Lock()
    # One exclusive operation or two independent managed chats. Keep the
    # cancellation event in the same reservation so no handler can clear a peer.
    active = {}

    def claim(rid=None, event=None, profile=None, scope=None):
        with state_lock:
            if rid in active or len(active) >= 2:
                return False
            other, chat, _ = next(iter(active.values()), (None, None, None))
            if active and (not other or not scope or scope == chat):
                return False
            lane = models.paired_lane(profile) if scope and profile and hasattr(models, "paired_lane") else None
            if active and {other, lane} != {"gpu", "npu"}:
                return False
            active[rid] = (lane, scope, event)
            return lane or "exclusive"

    def release(rid=None):
        with state_lock:
            del active[rid]

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_):
            pass  # Never include paths, prompts, credentials or response text in logs.

        def reply(self, status, value):
            data = json.dumps(value, ensure_ascii=True, allow_nan=False).encode("ascii")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                self.wfile.write(data)
            except OSError:
                pass

        def authorized(self):
            allowed = ["127.0.0.1:" + str(self.server.server_port), "localhost:" + str(self.server.server_port)]
            host = self.headers.get_all("Host") or []
            auth = self.headers.get_all("Authorization") or []
            if len(host) != 1 or host[0] not in allowed or "Origin" in self.headers:
                self.reply(403, {"error": "loopback API only"})
                return False
            if len(auth) != 1 or not hmac.compare_digest(auth[0].encode("latin-1"), ("Bearer " + token).encode()):
                self.reply(401, {"error": "unauthorized"})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path != "/health":
                self.reply(404, {"error": "not found"})
                return
            with state_lock:
                busy = bool(active)
            info = getattr(getattr(engine, "worker", None), "ready_info", {})
            backend = info.get("backend")
            status = {"ready": engine.alive and not busy, "mode": "resident-reference"}
            if backend in ("cpu-ggml-packed-reference", "cpu-fp32-reference", "hip-ggml-hybrid-reference", "cuda-ggml-hybrid-reference"):
                status["backend"] = backend
            self.reply(429 if busy else (200 if engine.alive else 503), status)

        def read_body(self):
            lengths = self.headers.get_all("Content-Length") or []
            if ("Transfer-Encoding" in self.headers or "Expect" in self.headers
                    or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,7}", lengths[0])
                    or not 1 <= int(lengths[0]) <= (6*1024**2 if self.path == "/v1/stream" and models is not None else MAX_JSON)
                    or len(self.headers.get_all("Content-Type") or []) != 1
                    or self.headers.get_content_type() != "application/json"):
                raise BadRequest("invalid framing")
            remaining = int(lengths[0])
            chunks = []
            deadline = time.monotonic() + 10
            while remaining:
                duration = deadline - time.monotonic()
                if duration <= 0:
                    raise TimeoutError
                self.connection.settimeout(duration)
                chunk = self.rfile.read1(min(remaining, 8192))
                if not chunk:
                    raise BadRequest("truncated request")
                chunks.append(chunk)
                remaining -= len(chunk)
            self.connection.settimeout(10)
            return b"".join(chunks)

        def request_id(self, raw):
            try:
                data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
                if not isinstance(data, dict):
                    raise ValueError
                rid = data.pop("request_id", None)
                if not isinstance(rid, str) or not REQUEST_ID.fullmatch(rid):
                    raise ValueError
                return rid, data
            except (ValueError, RecursionError, TypeError) as error:
                raise BadRequest("invalid request ID") from error

        def stream_response(self, rid, args, cancelled, selected):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            size = count = 0
            disconnected = False
            def emit(event):
                nonlocal size, count, disconnected
                if disconnected:
                    return
                try:
                    # Any additional incoming bytes or closed peer are invalid:
                    # this HTTP/1.0 connection has exactly one request.
                    if select.select([self.connection], [], [], 0)[0]:
                        raise OSError("stream peer closed or extra input")
                    if event["type"] in ("completion", "done", "error"):
                        # Managed providers and the exclusive GPU+NPU profile
                        # both publish one aggregate answer. End the Stop
                        # window on its release or the first terminal event.
                        # Serialize the decision to expose it with /v1/cancel,
                        # without holding the admission lock during socket I/O.
                        # Keep the reservation until the terminal event drains.
                        with state_lock:
                            lane, scope, _ = active[rid]
                            active[rid] = (lane, scope, None)
                            if cancelled.is_set() and event["type"] == "completion":
                                event = dict(event, text="")
                            elif cancelled.is_set() and event["type"] == "done":
                                event = dict(event, finish_reason="cancelled")
                                event.pop("draft", None)
                                event.pop("outline", None)
                    data = json.dumps(event, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
                    size += len(data)
                    if len(data) > MAX_REPLY or size > MAX_STREAM:
                        raise Unavailable("stream limit")
                    self.wfile.write(data)
                    self.wfile.flush()
                    if event["type"] in ("token", "completion"):
                        count = event["generated_tokens"]
                except OSError:
                    disconnected = True
                    cancelled.set()
            stopped_at_load = cancelled.is_set()
            emit({"type": "start", "request_id": rid})
            # A disconnect before the first token should not start work.
            if disconnected:
                return
            try:
                result = (cancelled_before_generation() if stopped_at_load else
                          selected.stream(*args, emit, cancelled))
                emit({"type": "done", **result, "generated_tokens": count})
            except BadRequest:
                emit({"type": "error", "error": "invalid or unsupported generation request"})
            except DraftMismatch:
                emit({"type": "error", "error": "draft verification failed"})
            except (Unavailable, OSError, subprocess.SubprocessError, ValueError):
                try:
                    emit({"type": "error", "error": "inference unavailable"})
                except Unavailable:
                    pass  # closed/truncated stream is explicitly not successful

        def do_POST(self):
            if not self.authorized():
                return
            if models is not None and self.path == "/v1/models":
                try:
                    data = json.loads(self.read_body(), object_pairs_hook=unique_object)
                    if data == {"action": "chat-options"} and os.environ.get("STRATO_PAIRED_CHAT") == "1":
                        self.reply(200, models.options())
                        return
                    if not claim():
                        self.reply(429, {"error": "inference busy"})
                        return
                    try:
                        self.reply(200, models.run(data))
                    finally:
                        release()
                except (BadRequest, Unavailable) as error:
                    code = str(error)
                    if not isinstance(error, HipBenchmarkError) and code not in (
                            "benchmark-load","benchmark-generation","benchmark-context","benchmark-workload",
                            "benchmark-profile","benchmark-missing","benchmark-device","benchmark-threads",
                            "benchmark-moe","benchmark-evidence"):
                        code = "model operation failed"
                    result = {"error":code}
                    if isinstance(error, HipBenchmarkError) and error.admission:
                        result["admission"] = error.admission
                    self.reply(400 if isinstance(error,BadRequest) else 503, result)
                except (ValueError, RecursionError):
                    self.reply(400, {"error": "invalid model request"})
                except (OSError, Unavailable, subprocess.SubprocessError):
                    self.reply(503, {"error": "model operation failed"})
                return
            if self.path not in ("/v1/generate", "/v1/stream", "/v1/cancel"):
                self.reply(404, {"error": "not found"})
                return
            try:
                raw = self.read_body()
                rid = cancelled = profile = pair = None
                if self.path == "/v1/generate":
                    args = parse_request(raw)
                else:
                    rid, data = self.request_id(raw)
                    if self.path == "/v1/cancel":
                        if data:
                            raise BadRequest("unknown cancellation fields")
                        with state_lock:
                            event = active[rid][2] if rid in active else None
                            if event is not None:
                                event.set()
                        self.reply(202 if event is not None else 409,
                                   {"accepted": event is not None})
                        return
                    media = data.pop("media", None)
                    profile = None
                    if models is not None and "profile" in data:
                        profile = data.pop("profile")
                        if not isinstance(profile, dict):
                            raise BadRequest("invalid profile")
                    args = parse_request(json.dumps(data, ensure_ascii=True).encode("ascii"), 1024 if models is not None else MAX_NEW)
                    if media is not None:
                        if not profile or "messages" not in data:
                            raise BadRequest("media requires provider")
                        from studio_providers import attach
                        attach(profile, data["messages"], media)
                    cancelled = threading.Event()
                    scopes = self.headers.get_all("X-Strato-Pair") or []
                    if (media is None and args[0] == "chatml" and len(scopes) == 1
                            and re.fullmatch(r"[a-f0-9]{64}", scopes[0])):
                        pair = scopes[0]
                lane = claim(rid, cancelled, profile, pair)
                if not lane:
                    self.reply(429, {"error": "inference busy"})
                    return
                try:
                    if self.path == "/v1/generate":
                        default = models.automatic() if models is not None and models.adaptive else engine
                        self.reply(200, default.generate(*args))
                    else:
                        try:
                            if lane != "exclusive":
                                selected = models.select(profile, data["messages"], resident_only=True)
                            else:
                                selected = models.select(profile, data.get("messages")) if profile is not None else engine
                            if profile and hasattr(selected, "prefix_scope"):
                                scope = self.headers.get("X-Strato-Prefix", "")
                                if re.fullmatch(r"[a-f0-9]{64}", scope):
                                    selected.prefix_scope = scope
                            if models is not None and profile is None:
                                if models.adaptive:
                                    selected = models.automatic()
                                models.current = selected
                            self.stream_response(rid, args, cancelled, selected)
                        except OSError:
                            cancelled.set()
                finally:
                    release(rid)
            except BadRequest:
                self.reply(400, {"error": "invalid or unsupported generation request"})
            except TimeoutError:
                self.reply(408, {"error": "request timeout"})
            except (Unavailable, OSError, subprocess.SubprocessError):
                self.reply(503, {"error": "inference unavailable"})

    class BoundedServer(ThreadingHTTPServer):
        # A separate bounded control lane permits cancellation during generation.
        # No unbounded handler threads/queue; excess connections are closed.
        daemon_threads = False
        slots = threading.BoundedSemaphore(4)
        # With both streams running, the next control request can arrive
        # while two previous replies are still closing their sockets. Wait
        # in the accept thread only, before creating any handler.
        slot_timeout = .05 if models is not None and os.environ.get("STRATO_PAIRED_CHAT") == "1" else 0

        def process_request(self, request, client_address):
            if not self.slots.acquire(timeout=self.slot_timeout):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                self.slots.release()

    return BoundedServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--sha256", required=True, help="reviewed model digest")
    parser.add_argument("--rust-bin", type=Path, required=True)
    parser.add_argument("--decoder", type=Path, required=True)
    parser.add_argument("--context", type=int, default=128)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--fp32", action="store_true", help="use expanded FP32 reference instead of packed")
    parser.add_argument("--kernel", choices=["scalar", "avx2", "hip"], default="scalar")
    parser.add_argument("--hip-device", type=int)
    parser.add_argument("--hip-budget-mib", type=int)
    parser.add_argument("--timeout", type=int, default=120)
    a = parser.parse_args()
    # Do not place the secret on the command line or pass it to subprocesses.
    token = os.environ.pop("STRATO_REFERENCE_TOKEN", "")
    if not re.fullmatch(r"[0-9a-f]{64}", token) or not 1024 <= a.port <= 65535:
        parser.error("set STRATO_REFERENCE_TOKEN to 64 lowercase hex digits; use port 1024..65535")
    def stop(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        with ResidentModel(a.model, a.sha256, a.rust_bin, a.decoder, a.context,
                           not a.fp32, a.kernel, a.timeout, a.hip_device, a.hip_budget_mib) as model:
            with create_server(model, token, a.port) as server:
                print(f"StratoTensor resident reference on 127.0.0.1:{a.port}", flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
