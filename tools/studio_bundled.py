# SPDX-License-Identifier: EUPL-1.2
"""RPM private provider. Only pinned weights, private Unix socket, no TCP."""
import http.client
from pathlib import Path
import socket
import subprocess
import tempfile
import time

from reference_service import Unavailable, snapshot_model
from studio_providers import LocalProvider
from qwen_download import LARGE, verified_path

BINARY = Path(__file__).resolve().parents[1] / "llama-server"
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

    def __init__(self, state, name, threads):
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
                snapshot_model(state / (name + ".gguf"), model, WEIGHTS[name][2])
            self.process = subprocess.Popen([
                str(BINARY), "--host", self.socket, "--model", str(model), "--alias", name,
                "--threads", str(threads), "--threads-batch", str(threads), "--ctx-size", "4096",
                "--parallel", "1", "--no-ui", "--no-warmup", "--reasoning", "off",
                "--no-cache-prompt", "--cache-ram", "0", "--log-disable"],
                cwd=folder, env={"PATH": "/usr/bin:/bin", "HOME": str(folder), "LC_ALL": "C.UTF-8"},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            deadline = time.monotonic() + 60
            while self.alive and time.monotonic() < deadline:
                try:
                    if self.request("/health").get("status") == "ok":
                        return
                except Unavailable:
                    pass
                time.sleep(0.1)
            raise Unavailable("bundled provider did not start")
        except BaseException:
            self.close()
            raise

    def connection(self, timeout):
        return UnixConnection(self.socket, timeout)

    @property
    def alive(self):
        return self.process is not None and self.process.poll() is None

    def inventory(self):
        if not self.alive or self.request("/health").get("status") != "ok":
            raise Unavailable("bundled provider unavailable")
        return {self.name: BACKEND}

    def close(self):
        if self.alive:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.tmp.cleanup()
