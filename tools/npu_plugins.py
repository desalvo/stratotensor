# SPDX-License-Identifier: EUPL-1.2
"""Protocol 1 NPU workers. Only administrator-installed RPMs can add code."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from reference_service import Unavailable, AcceleratorPipe, PipeCancelled

ROOT = Path(__file__).resolve().parents[1]
RESERVED = {"openai", "ollama", "llamacpp", "vllm", "hf"}


def discover(root=ROOT, *, checked_only=False):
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
            info = json.loads(manifest.read_text())
            standard = dict(protocol=1, id=folder.name)
            checked = name == "lemonade" and info == dict(standard, completion="bound-v1")
            if checked or (not checked_only and info == standard):
                result[name] = worker
        except (ValueError, RecursionError, OSError):
            continue
    return result


class Worker:
    def __init__(self, kind, base, path):
        from studio_providers import LocalProvider
        LocalProvider(kind, base)  # Apply the same loopback-only boundary before launching.
        self.kind, self.base, self.path = kind, base, path

    @staticmethod
    def _inspect(cmd, data, options, timeout, cancelled):
        # The private inspector reads until EOF. communicate() supports
        # resuming the same transfer after TimeoutExpired without resending
        # its input. Never terminate model-management operations this way.
        until = time.monotonic() + timeout
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, **options) as proc:
            try:
                while True:
                    if cancelled.is_set():
                        raise PipeCancelled("NPU inspection cancelled")
                    remaining = until - time.monotonic()
                    if remaining <= 0:
                        raise Unavailable("NPU inspection timeout")
                    try:
                        output, _ = proc.communicate(data, timeout=min(.05, remaining))
                    except subprocess.TimeoutExpired:
                        data = None
                        continue
                    if proc.returncode:
                        raise Unavailable("NPU inspection failed")
                    return output
            finally:
                if proc.poll() is None:
                    proc.kill()

    def invoke(self, op, *, cancelled=None, **args):
        if discover().get(self.kind) != self.path:
            raise Unavailable("NPU plugin removed")
        try:
            data = json.dumps(dict(op=op, base=self.base, **args)).encode()
            cmd = [sys.executable, "-IB", str(self.path)]
            options = dict(stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
            timeout = {"complete":200,"bound-complete":200,"inspect_npu":35,"manage_npu":1900}.get(op,8)
            if op == "inspect_npu" and cancelled is not None:
                output = self._inspect(cmd, data, options, timeout, cancelled)
            else:
                output = subprocess.run(cmd, input=data, timeout=timeout, check=True, **options).stdout
            if len(output) <= 1048576:
                result = json.loads(output)
                if isinstance(result, dict):
                    return result
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
            raise Unavailable("NPU plugin unavailable") from exc
        raise Unavailable("invalid NPU response")

    def inspect_npu(self, *, cancelled=None):
        return self.invoke("inspect_npu", cancelled=cancelled)

    def manage_npu(self, operation, name):
        return self.invoke("manage_npu",operation=operation,name=name)

    def inventory(self):
        rows = self.invoke("inventory")
        return {name: device for name, device in list(rows.items())[:128]
                if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", name)
                and isinstance(device, str) and device.startswith(self.kind + ":")
                and re.fullmatch(r"(cpu|gpu|npu)(\|(cpu|gpu|npu)){0,2}", device.partition(":")[2])}

    def complete(self, name, device, messages, budget):
        # Only the matching packaged worker checks both live bindings in
        # the same process, including the checkpoint alias and response model.
        if (self.kind == "lemonade" and device == "lemonade:npu" and
                discover(checked_only=True).get(self.kind) == self.path):
            try:
                identity = self.path.stat()
                result = self.invoke("bound-complete", name=name, device=device, messages=messages, budget=budget)
                after = self.path.stat()
            except OSError as exc:
                raise Unavailable("NPU plugin removed") from exc
            if (discover(checked_only=True).get(self.kind) != self.path or
                    not os.path.samestat(identity, after) or identity.st_mtime_ns != after.st_mtime_ns or
                    result.get("binding") != "bound-v1"):
                raise Unavailable("NPU plugin changed")
            return self.checked_reply(result, budget)
        if self.inventory().get(name) != device:
            raise Unavailable("NPU placement unavailable")
        result = self.invoke("complete", name=name, device=device, messages=messages, budget=budget)
        if self.inventory().get(name) != device:
            raise Unavailable("NPU placement changed")
        return self.checked_reply(result, budget)

    @staticmethod
    def checked_reply(result, budget):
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


class DraftFailure(Unavailable):
    def __init__(self, code):
        if code not in ("flm-stop-timeout","flm-placement","flm-empty","flm-invalid-stream","flm-unavailable"):
            code="flm-pipe"
        super().__init__(code)
        self.code=code


class DraftSession(AcceleratorPipe):
    """Exclusive to a single resident audit target. Never multiplex users."""
    def __init__(self, provider):
        if provider.kind != "lemonade" or provider.base != "http://127.0.0.1:13305/v1":
            raise Unavailable("invalid draft endpoint")
        self.path = provider.path
        self.identity = self.installed()
        self.process = subprocess.Popen([sys.executable, "-IB", str(self.path), "--draft-session"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"PATH":"/usr/bin:/bin", "LC_ALL":"C.UTF-8"}, bufsize=0)
        try:
            if self.read(8,limit=128) != {"protocol":"FLM-DRAFT-1"}:
                raise Unavailable("draft plugin version")
        except BaseException:
            self.close()
            raise

    def installed(self):
        if discover().get("lemonade") != self.path:
            raise Unavailable("NPU plugin removed")
        stat = self.path.stat()
        return stat.st_dev, stat.st_ino, stat.st_mtime_ns

    def inspect_npu(self, *, cancelled=None):
        """Recheck the live placement in the resident helper, with no cached decision."""
        try:
            if self.installed() != self.identity:
                raise Unavailable("draft plugin changed")
            info = self.read(35, b'{"inspect":true}\n', limit=1048576, cancelled=cancelled)
            if self.installed() != self.identity or not isinstance(info.get("models"), list):
                raise Unavailable("invalid inspection")
            return info
        except BaseException:
            self.close()
            raise

    def complete(self, name, device, messages, budget):
        try:
            if ((name,device,budget) != ("qwen3-0.6b-FLM","lemonade:npu",16)
                    or self.installed() != self.identity):
                raise Unavailable("draft plugin changed")
            frame = json.dumps(messages,ensure_ascii=False).encode()+b"\n"
            if len(frame)>131072:
                raise Unavailable("draft frame exceeded")
            result = self.read(200,frame,limit=524288)
            reply = Worker.checked_reply(result,budget)
            placement = result.get("placementMs")
            if (self.installed()!=self.identity or type(placement) not in (int,float)
                    or not 0 <= placement <= 200000):
                raise Unavailable("invalid draft receipt")
            return dict(reply,placementMs=placement)
        except BaseException:
            self.close()
            raise


    def stream(self, messages, budget, on_piece, *, fast=False, cancelled=None):
        try:
            if (type(budget) is not int or not 3<=budget<=256 or self.installed()!=self.identity):
                raise Unavailable("invalid stream")
            body=dict(stream=budget,messages=messages)
            if fast:
                body["fast"]=True
            frame=json.dumps(body,ensure_ascii=False).encode()+b"\n"
            if len(frame)>131072:
                raise Unavailable("draft frame exceeded")
            deadline=time.monotonic()+200
            total=chunks=0
            stopped=False
            while True:
                left=deadline-time.monotonic()
                if left<=0:
                    raise Unavailable("draft deadline")
                try:
                    record=self.read(left,frame,limit=32768,cancelled=cancelled)
                except PipeCancelled:
                    raise
                except Unavailable as exc:
                    raise DraftFailure("flm-pipe") from exc
                if set(record)=={"failure"}:
                    raise DraftFailure(record["failure"])
                if set(record)!={"piece"}:
                    break
                piece=record["piece"]
                if stopped or not isinstance(piece,str) or not piece:
                    raise Unavailable("invalid draft chunk")
                total+=len(piece.encode())
                chunks+=1
                if total>4096 or chunks>512:
                    raise Unavailable("draft too large")
                stopped=not on_piece(piece)
                frame=b"stop\n" if stopped else b"next\n"
            if self.installed()!=self.identity:
                raise Unavailable("draft plugin changed")
            return checked_stream_receipt(record,budget,chunks,stopped)
        except BaseException:
            self.close()
            raise


def checked_stream_receipt(record,budget,chunks,stopped):
    """Match the terminal frame against the consumer's own stop and counts."""
    if type(record) is not dict:
        raise Unavailable("invalid stream receipt")
    tokens=record.get("helperTokens")
    if "stages" in record:
        stages = record["stages"]
        durations = ("prepareMs","sendMs","headersMs","contentMs","tailMs")
        if (type(stages) is not dict or set(stages) != {*durations,"prefillMs","reused","requestBytes"}
                or type(stages["reused"]) is not bool
                or type(stages["requestBytes"]) is not int or not 1 <= stages["requestBytes"] <= 262144
                or any(type(stages[k]) not in (int,float) or not 0 <= stages[k] <= 200000
                       for k in (*durations,"prefillMs") if k!="prefillMs" or stages[k] is not None)):
            raise Unavailable("invalid stream timeline")
    if (set(record)-{"stages"}!={"transport","firstContentMs","chunks","requestMs","placementMs","stopped","helperTokens"}
            or record["transport"] not in ("sse","json","fallback")
            or not chunks or type(record["chunks"]) is not int or record["chunks"]!=chunks
            or record["stopped"] is not stopped
            or tokens is not None and (type(tokens) is not int or not 1<=tokens<=budget)
            or any(type(record[k]) not in (int,float) or not 0<=record[k]<=200000
                   for k in ("firstContentMs","requestMs","placementMs"))
            or record["firstContentMs"]>record["requestMs"]):
        raise Unavailable("invalid stream receipt")
    if "stages" in record:
        before = sum(stages[k] for k in durations[:-1])
        if (abs(before-record["firstContentMs"]) > .01
                or abs(before+stages["tailMs"]-record["requestMs"]) > .01):
            raise Unavailable("inconsistent stream timeline")
    return record


def configured(plugins):
    return {name: Worker(name, base, path) for name, path in plugins.items()
            if (base := os.environ.get("STRATO_" + name.upper() + "_BASE"))}
