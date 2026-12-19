# SPDX-License-Identifier: EUPL-1.2
"""RPM private provider. Only pinned weights, private Unix socket, no TCP."""
import http.client
from pathlib import Path
import math
import re
import threading
import socket
import subprocess
import tempfile
import time

from reference_service import Unavailable, snapshot_model
from studio_providers import LocalProvider
from qwen_download import LARGE, verified_path

BINARY = Path(__file__).resolve().parents[1] / "llama-server"
HIP_BINARY = BINARY.parent / "gfx1151" / "llama-server-hip"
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


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Bundled(LocalProvider):
    kind = "bundled"
    path = "/v1"

    def __init__(self, state, name, threads, *, target=None, digest=None):
        self.backend = HIP_BACKEND if target else BACKEND
        self.layers = 0
        self.buffer_mib = 0
        self.reader = None
        self.confirmed = threading.Event()
        self.name = name
        self.process = None
        self.tmp = tempfile.TemporaryDirectory(prefix="studio-llm-")
        folder = Path(self.tmp.name)
        self.socket = str(folder / "api.sock")
        try:
            if name in LARGE:
                # Keep the original numbered names so llama.cpp can map all shards.
                model = verified_path(state, name)
            else:
                model = folder / "model.gguf"
                snapshot_model(state / (name + ".gguf"), model, digest or WEIGHTS[name][2])
            env = {"PATH": "/usr/bin:/bin", "HOME": str(folder), "LC_ALL": "C.UTF-8"}
            options = ["--log-disable"]
            if target:
                env["LD_LIBRARY_PATH"] = "/opt/rocm/lib:/opt/rocm/lib64"
                env["HIP_VISIBLE_DEVICES"] = str(target[2])
                options = ["--device", "ROCm0", "--gpu-layers", "all", "--fit", "off",
                           "--log-colors", "off"]
            self.process = subprocess.Popen([
                str(HIP_BINARY if target else BINARY), "--host", self.socket, "--model", str(model), "--alias", name,
                "--threads", str(threads), "--threads-batch", str(threads), "--ctx-size", "4096",
                "--parallel", "1", "--no-ui", "--no-warmup", "--reasoning", "off",
                "--no-cache-prompt", "--cache-ram", "0", *options],
                cwd=folder, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if target else subprocess.DEVNULL,
                stderr=subprocess.STDOUT if target else subprocess.DEVNULL)
            if target:
                self.reader = threading.Thread(target=self.read_placement, daemon=True)
                self.reader.start()
            deadline = time.monotonic() + 60
            while self.alive and time.monotonic() < deadline:
                try:
                    if self.request("/health").get("status") == "ok":
                        if target and not self.confirmed.wait(1):
                            break
                        return
                except Unavailable:
                    pass
                time.sleep(0.1)
            raise Unavailable("bundled provider did not start")
        except BaseException:
            self.close()
            raise

    def read_placement(self):
        # Drain without persisting server output. Only startup evidence counts.
        with self.process.stdout as stream:
            while line := stream.readline(4096):
                if self.confirmed.is_set():
                    continue
                match = re.search(rb"offloaded (\d{1,5})/(\d{1,5}) layers to GPU", line)
                if match and match[1] == match[2]:
                    self.layers = int(match[1])
                match = re.search(rb"\bROCm0 model buffer size\s*=\s*([0-9]{1,9}\.[0-9]+) MiB", line)
                if match:
                    self.buffer_mib += float(match[1])
                if self.layers and self.buffer_mib:
                    self.confirmed.set()

    def request(self, suffix, body=None):
        data = super().request(suffix, body)
        if suffix == "/chat/completions":
            self.timings = {}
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
