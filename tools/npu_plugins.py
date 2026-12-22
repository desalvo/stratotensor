# SPDX-License-Identifier: EUPL-1.2
"""Protocol 1 NPU workers. Only administrator-installed RPMs can add code."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from reference_service import Unavailable

ROOT = Path(__file__).resolve().parents[1]
RESERVED = {"openai", "ollama", "llamacpp", "vllm", "hf"}


def discover(root=ROOT):
    plugins = root / "plugins"
    result = {}
    if plugins.is_symlink() or not plugins.is_dir():
        return result
    for folder in plugins.glob("npu-*"):
        name = folder.name[4:]
        if not re.fullmatch("[a-z][a-z0-9]{0,30}", name) or name in RESERVED:
            continue
        manifest, worker = folder / "plugin.json", folder / "worker.py"
        try:
            if any(path.is_symlink() or path.stat().st_uid != 0 or path.stat().st_mode & 0o022
                   for path in (plugins, folder, manifest, worker)):
                continue
            if not worker.is_file() or not manifest.is_file() or manifest.stat().st_size > 2048:
                continue
            if json.loads(manifest.read_text()) == dict(protocol=1, id=folder.name):
                result[name] = worker
        except (ValueError, RecursionError, OSError):
            continue
    return result


class Worker:
    def __init__(self, kind, base, path):
        from studio_providers import LocalProvider
        LocalProvider(kind, base)  # Apply the same loopback-only boundary before launching.
        self.kind, self.base, self.path = kind, base, path

    def invoke(self, op, **args):
        if discover().get(self.kind) != self.path:
            raise Unavailable("NPU plugin removed")
        try:
            data = json.dumps(dict(op=op, base=self.base, **args)).encode()
            proc = subprocess.run([sys.executable, "-IB", str(self.path)], input=data,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  timeout={"complete":200,"inspect_npu":35,"manage_npu":1900}.get(op,8),
                                  env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, check=True)
            if len(proc.stdout) <= 1048576:
                result = json.loads(proc.stdout)
                if isinstance(result, dict):
                    return result
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
            raise Unavailable("NPU plugin unavailable") from exc
        raise Unavailable("invalid NPU response")

    def inspect_npu(self):
        return self.invoke("inspect_npu")

    def manage_npu(self, operation, name):
        return self.invoke("manage_npu",operation=operation,name=name)

    def inventory(self):
        rows = self.invoke("inventory")
        return {name: device for name, device in list(rows.items())[:128]
                if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", name)
                and isinstance(device, str) and device.startswith(self.kind + ":")
                and re.fullmatch(r"(cpu|gpu|npu)(\|(cpu|gpu|npu)){0,2}", device.partition(":")[2])}

    def complete(self, name, device, messages, budget):
        if self.inventory().get(name) != device:
            raise Unavailable("NPU placement unavailable")
        result = self.invoke("complete", name=name, device=device, messages=messages, budget=budget)
        if self.inventory().get(name) != device:
            raise Unavailable("NPU placement changed")
        import math
        seconds, count, prompt = (result.get(key) for key in ("seconds", "native_generated_tokens", "prompt_tokens"))
        if (type(count) is not int or not 1 <= count <= budget or type(prompt) is not int or not 1 <= prompt <= 1048576
                or type(seconds) not in (int, float) or not 0 < seconds <= 200 or not math.isfinite(seconds)
                or not isinstance(result.get("text"), str) or not 0 < len(result["text"].encode()) <= 65536
                or result.get("finish_reason") not in ("eos", "length")):
            raise Unavailable("invalid NPU completion")
        reply = {k: result[k] for k in ("text", "finish_reason", "native_generated_tokens", "prompt_tokens", "seconds")}
        for key in ("prompt_tps", "response_tps"):
            rate = result.get(key)
            if type(rate) in (int,float) and 0 < rate < 1e9:
                reply[key] = rate
        return reply


def configured(plugins):
    return {name: Worker(name, base, path) for name, path in plugins.items()
            if (base := os.environ.get("STRATO_" + name.upper() + "_BASE"))}
