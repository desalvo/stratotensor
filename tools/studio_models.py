# SPDX-License-Identifier: EUPL-1.2
"""Pinned Studio downloads and one extra resident worker under the inference lock."""
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from reference_service import BadRequest, Unavailable, pack_messages, cpu_limit

DEFAULT = "SmolLM2-135M-Instruct-Q4_K_M"
MODELS = {
    DEFAULT: ("135M", "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"),
    "SmolLM2-135M-Instruct-Q8_0": ("135M", "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83"),
    "SmolLM2-360M-Instruct-Q4_K_M": ("360M", "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2"),
}


from studio_import import install, installed
from studio_providers import configured, ProviderModel
from qwen_download import Downloads, LARGE, ready, size, location
from studio_bundled import BACKEND, BINARY, WEIGHTS, Bundled


def label(target):
    return ":".join(map(str, target[:3])) if target else "cpu"


class StudioModels:
    def __init__(self, state, primary, factory, threads, selected=None, qualified=(), hardware=None):
        self.devices = {"cpu": None, **{label(t): t for t in qualified}}
        self.default_device = label(selected)
        self.hardware = hardware or {}
        self.providers = configured()
        self.downloads = Downloads(state)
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
            native.extend(dict(id=name, installed=ready(self.state, name), source=repo,
                               devices=["cpu"], runtime=BACKEND, downloadBytes=size(name),
                               parts=len(parts), digests=[part[1] for part in parts])
                          for name, (repo, parts) in LARGE.items())
        for item in native:
            name = item["id"]
            item["removable"] = name != DEFAULT and item["installed"]
            if name in LARGE and not item["installed"]:
                item["partial"] = (self.state / (".partial-" + name)).is_dir() and not self.busy(name)
                item["removable"] = item["partial"]
        warnings = []
        for kind, provider in self.providers.items():
            try:
                rows = provider.inventory()
                if not rows:
                    warnings.append(kind + " · no eligible models")
                native.extend(dict(id=kind + "/" + name, installed=True, provider=kind,
                                   devices=[device]) for name, device in rows.items())
            except Unavailable:
                warnings.append(kind + " · unavailable")
        return dict(default=DEFAULT, threads=self.threads, maxThreads=cpu_limit(), models=native,
                    defaultDevice=self.default_device, warnings=warnings, download=self.downloads.status(),
                    detected=self.hardware.get("gpus", []) + self.hardware.get("npus", []))

    def download(self, name):
        if not isinstance(name, str) or name == DEFAULT:
            raise BadRequest("unknown model")
        if name in LARGE and BINARY.is_file():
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
        if not isinstance(name, str) or name == DEFAULT or self.busy(name):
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

    def select(self, profile, messages=None):
        if not isinstance(profile, dict) or set(profile) not in ({"model", "threads"}, {"model", "threads", "device"}):
            raise BadRequest("invalid profile")
        name, threads = profile["model"], profile["threads"]
        device = profile.get("device", self.default_device)
        if not isinstance(name, str) or type(threads) is not int or not isinstance(device, str):
            raise BadRequest("invalid model")
        if not (1 <= threads <= cpu_limit() if device == "cpu" else threads == 0):
            raise BadRequest("invalid threads")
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
        if kind in self.providers and device.startswith(kind + ":"):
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
            except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
                raise Unavailable("model load failed") from exc
            self.key = (name, threads, device)
        self.current = self.extra
        return self.extra

    def run(self, data):
        if not isinstance(data, dict):
            raise BadRequest("invalid model request")
        if data == {"action": "list"}:
            return self.catalog()
        if data.get("action") == "import" and set(data) == {"action", "repo", "revision", "file"}:
            install(self.state, self.factory, data["repo"], data["revision"], data["file"])
            return self.catalog()
        if data.get("action") == "remove" and set(data) == {"action", "model"}:
            return self.remove(data["model"])
        if data.get("action") == "download" and set(data) == {"action", "model"}:
            return self.download(data["model"])
        if data.get("action") != "benchmark" or set(data) != {"action", "profile"}:
            raise BadRequest("invalid model operation")
        worker = self.select(data["profile"])
        messages = [dict(role="system", content="You are a helpful assistant."),
                    dict(role="user", content="Count from one to fifty in English.")]
        profile = dict(device=self.default_device)
        profile.update(data["profile"])
        if isinstance(worker, ProviderModel):
            result = worker.complete(messages, 32)
            tokens, seconds = result["native_generated_tokens"], result["seconds"]
            backend = worker.backend
            timing = "llama.cpp CPU + local API" if backend == BACKEND else "provider round trip"
        else:
            result = worker.generate("chatml", pack_messages(messages), 32)
            tokens, seconds = len(result["tokens"]), result["prefill_and_generate_seconds"]
            backend, timing = worker.worker.ready_info["backend"], "native prefill + generation"
            if profile["device"] != "cpu" and not result.get("gpu_projections", 0) > 0:
                raise Unavailable("no GPU execution evidence")
        if not seconds > 0:
            raise Unavailable("timer unavailable")
        return dict(**profile, backend=backend, timing=timing, tokens=tokens,
                    gpuProjections=result.get("gpu_projections", 0),
                    promptTokens=result["prompt_tokens"], seconds=seconds, rate=tokens / seconds)
