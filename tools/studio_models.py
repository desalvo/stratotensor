# SPDX-License-Identifier: EUPL-1.2
"""Pinned Studio downloads and one extra resident worker under the inference lock."""
import hashlib
import subprocess
import tempfile
from pathlib import Path

from reference_service import BadRequest, Unavailable, pack_messages

DEFAULT = "SmolLM2-135M-Instruct-Q4_K_M"
MODELS = {
    DEFAULT: ("135M", "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"),
    "SmolLM2-135M-Instruct-Q8_0": ("135M", "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83"),
    "SmolLM2-360M-Instruct-Q4_K_M": ("360M", "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2"),
}


class StudioModels:
    def __init__(self, state, primary, factory, threads):
        self.state, self.primary, self.factory = state, primary, factory
        self.threads = threads
        self.extra = self.key = None
        self.current = primary

    def close(self):
        if self.extra:
            self.extra.close()
        self.extra = self.key = None
        self.current = self.primary

    def catalog(self):
        return dict(default=DEFAULT, threads=self.threads, models=[
            dict(id=name, installed=name == DEFAULT or (self.state / (name + ".gguf")).is_file(),
                 sha256=digest, source="bartowski/SmolLM2-" + size + "-Instruct-GGUF")
            for name, (size, digest) in MODELS.items()])

    def download(self, name):
        if not isinstance(name, str) or name not in MODELS or name == DEFAULT:
            raise BadRequest("unknown model")
        size, expected = MODELS[name]
        dest = self.state / (name + ".gguf")
        url = f"https://huggingface.co/bartowski/SmolLM2-{size}-Instruct-GGUF/resolve/main/{name}.gguf"
        with tempfile.TemporaryDirectory(dir=self.state) as tmp:
            path = Path(tmp) / "download"
            subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                            "--max-time", "180", "--max-filesize", "300000000", "-o", str(path), url],
                           check=True, timeout=190)
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise Unavailable("digest mismatch")
            path.chmod(0o600)
            path.replace(dest)
        return self.catalog()

    def select(self, profile):
        if not isinstance(profile, dict) or set(profile) != {"model", "threads"}:
            raise BadRequest("invalid profile")
        name, threads = profile["model"], profile["threads"]
        if not isinstance(name, str) or name not in MODELS or type(threads) is not int:
            raise BadRequest("invalid model")
        if not (1 <= threads <= 8 if self.threads else threads == 0):
            raise BadRequest("invalid threads")
        if name == DEFAULT and threads == self.threads:
            self.current = self.primary
            return self.primary
        if self.key != (name, threads) or not self.extra.alive:
            path = self.primary.model if name == DEFAULT else self.state / (name + ".gguf")
            if not path.is_file():
                raise BadRequest("install model first")
            self.close()
            try:
                self.extra = self.factory(path, MODELS[name][1], threads)
            except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
                raise Unavailable("model load failed") from exc
            self.key = (name, threads)
        self.current = self.extra
        return self.extra

    def run(self, data):
        if not isinstance(data, dict):
            raise BadRequest("invalid model request")
        if data == {"action": "list"}:
            return self.catalog()
        if data.get("action") == "download" and set(data) == {"action", "model"}:
            return self.download(data["model"])
        if data.get("action") != "benchmark" or set(data) != {"action", "profile"}:
            raise BadRequest("invalid model operation")
        worker = self.select(data["profile"])
        prompt = pack_messages([{"role": "system", "content": "You are a helpful assistant."},
                                {"role": "user", "content": "Count from one to fifty in English."}])
        result = worker.generate("chatml", prompt, 32)
        tokens, seconds = len(result["tokens"]), result["prefill_and_generate_seconds"]
        if not seconds > 0:
            raise Unavailable("timer unavailable")
        return dict(**data["profile"], backend=worker.worker.ready_info["backend"], tokens=tokens,
                    promptTokens=result["prompt_tokens"], seconds=seconds, rate=tokens / seconds)
