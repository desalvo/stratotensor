#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Opt-in loopback-only single-model inference reference. Not a production API."""
import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import queue
import re
import stat
import signal
import subprocess
import tempfile
import threading
import time

from chat_messages import MAX_JSON, pack_messages, unique_object

MAX_MODEL_BYTES = 1024 * 1024 * 1024
MAX_REPLY = 256 * 1024
MAX_NEW = 256


class BadRequest(ValueError):
    pass


class Unavailable(RuntimeError):
    pass


def parse_request(raw):
    try:
        if len(raw) > MAX_JSON:
            raise ValueError("request too large")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(data, dict):
            raise ValueError("object required")
        n = data.get("max_new_tokens")
        if type(n) is not int or not 1 <= n <= MAX_NEW:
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


def snapshot_model(source, destination, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("expected lowercase SHA256 digest")
    digest = hashlib.sha256()
    size = 0
    if not Path(source).is_file():
        raise ValueError("not a regular model file")
    with Path(source).open("rb") as src:
        metadata = os.fstat(src.fileno())
        if not stat.S_ISREG(metadata.st_mode) or not 1 <= metadata.st_size <= MAX_MODEL_BYTES:
            raise ValueError("invalid model size or format")
        with Path(destination).open("xb") as dst:
            while chunk := src.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_MODEL_BYTES:
                    raise ValueError("model exceeds snapshot limit")
                digest.update(chunk)
                dst.write(chunk)
    if not hmac.compare_digest(digest.hexdigest(), expected):
        raise ValueError("model digest mismatch")
    Path(destination).chmod(0o400)


def valid_ids(ids, max_count, vocab):
    return (isinstance(ids, list) and 1 <= len(ids) <= max_count
            and all(type(i) is int and 0 <= i < vocab for i in ids))


class Worker:
    """One native process, one outstanding request; failed transport is terminal."""
    def __init__(self, command, context, timeout):
        self.timeout = timeout
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        try:
            self.ready_info = self.read(timeout)
            info = self.ready_info
            if (info.get("protocol") != "STRWORK1" or info.get("ready") is not True
                    or info.get("context") != context or type(info.get("vocab")) is not int
                    or not 1 <= info["vocab"] <= 1_000_000
                    or any(type(info.get(k)) is not int or not 0 <= info[k] <= MAX_MODEL_BYTES
                           for k in ("kv_payload_bytes", "weight_payload_bytes"))):
                raise Unavailable("invalid worker handshake")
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

    def read(self, timeout, frame=None):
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
                result.put(self.process.stdout.readline(MAX_REPLY + 1))
            except (OSError, ValueError):
                result.put(b"")
        threading.Thread(target=reader, daemon=True).start()
        try:
            line = result.get(timeout=timeout)
            if not line.endswith(b"\n") or len(line) > MAX_REPLY:
                raise ValueError("invalid response frame")
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("invalid response")
            return obj
        except (queue.Empty, ValueError, RecursionError) as error:
            self.close()
            raise Unavailable("worker unavailable") from error

    def generate(self, ids, n):
        if not self.alive:
            raise Unavailable("worker unavailable")
        try:
            frame = (" ".join(map(str, [n, *ids])) + "\n").encode("ascii")
            obj = self.read(self.timeout, frame)
            if "error" in obj:
                raise Unavailable("native generation failed")
            if (obj.get("resident") is not True or obj.get("load_seconds") != 0
                    or not valid_ids(obj.get("tokens"), n, self.ready_info["vocab"])
                    or any(obj.get(k) != self.ready_info[k] for k in ("weight_payload_bytes", "kv_payload_bytes"))
                    or type(obj.get("prefill_and_generate_seconds")) not in (int, float)
                    or not math.isfinite(obj["prefill_and_generate_seconds"])
                    or obj["prefill_and_generate_seconds"] < 0):
                raise Unavailable("invalid worker output")
            return obj
        except (OSError, Unavailable):
            self.close()
            raise Unavailable("worker unavailable") from None


class ResidentModel:
    """Snapshot and verify a single operator-selected model; export/load once."""
    def __init__(self, model, expected_sha, rust_bin, decoder, context=128,
                 packed=True, kernel="scalar", timeout=120):
        if not 2 <= context <= 4096 or kernel not in ("scalar", "avx2") or (not packed and kernel != "scalar"):
            raise ValueError("invalid resident model options")
        if not 1 <= timeout <= 600:
            raise ValueError("invalid timeout")
        self.context, self.timeout = context, timeout
        self.tmp = tempfile.TemporaryDirectory(prefix="strato-resident-")
        self.worker = None
        try:
            base = Path(self.tmp.name)
            self.model = base / "model.gguf"
            snapshot_model(Path(model).resolve(strict=True), self.model, expected_sha)
            self.tokenizer = str((Path(rust_bin) / "strato-tokenize").resolve(strict=True))
            exporter = str((Path(rust_bin) / "strato-export-decoder").resolve(strict=True))
            decoder = str(Path(decoder).resolve(strict=True))
            meta = json.loads(self.tokenize("info"))
            eos = meta["eos"]
            if eos is not None and (type(eos) is not int or eos < 0):
                raise ValueError("invalid EOS")
            reference = base / "reference.bin"
            with reference.open("xb") as out:
                subprocess.run([exporter, str(self.model), str(context), *(["--packed"] if packed else [])],
                               stdout=out, stderr=subprocess.DEVNULL, check=True, timeout=timeout)
            if not 1 <= reference.stat().st_size <= MAX_MODEL_BYTES + 65536:
                raise ValueError("invalid reference size")
            command = [decoder, str(reference), "--worker"]
            if eos is not None:
                command.append("--eos=" + str(eos))
            if packed:
                command.append("--packed-kernel=" + kernel)
            self.worker = Worker(command, context, timeout)
            self.eos = eos
            reference.unlink()  # Native decoder has loaded and closed all file reads.
        except BaseException:
            self.close()
            raise

    def tokenize(self, operation, prompt=b""):
        return subprocess.check_output([self.tokenizer, str(self.model), operation],
                                       input=prompt, stderr=subprocess.DEVNULL, timeout=min(30, self.timeout))

    @property
    def alive(self):
        return self.worker is not None and self.worker.alive

    def generate(self, operation, prompt, n):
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
        response = self.worker.generate(ids, n)
        tokens = response["tokens"]
        try:
            text = self.tokenize("decode", " ".join(map(str, tokens)).encode("ascii"))
        except subprocess.SubprocessError:
            raise Unavailable("output decoding failed") from None
        return dict(response, prompt_format="smollm-chatml" if operation == "chatml" else "raw-text",
                    prompt_tokens=len(ids), prompt_token_ids=ids,
                    text=text.decode("utf-8", errors="replace"),
                    finish_reason="eos" if tokens[-1] == self.eos else "length",
                    classification="unqualified-resident-reference")

    def close(self):
        if self.worker is not None:
            self.worker.close()
        self.tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def create_server(engine, token, port):
    # Explicit high-entropy secret, no browser/CORS or unauthenticated routes.
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("require a 32-byte token encoded as lowercase hex")
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("invalid port")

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
            self.reply(200 if engine.alive else 503, {"ready": engine.alive, "mode": "resident-reference"})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path != "/v1/generate":
                self.reply(404, {"error": "not found"})
                return
            lengths = self.headers.get_all("Content-Length") or []
            if ("Transfer-Encoding" in self.headers or "Expect" in self.headers
                    or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,6}", lengths[0])
                    or not 1 <= int(lengths[0]) <= MAX_JSON
                    or len(self.headers.get_all("Content-Type") or []) != 1
                    or self.headers.get_content_type() != "application/json"):
                self.reply(400, {"error": "invalid request framing"})
                return
            try:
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
                args = parse_request(b"".join(chunks))
                self.reply(200, engine.generate(*args))
            except BadRequest:
                self.reply(400, {"error": "invalid or unsupported generation request"})
            except TimeoutError:
                self.reply(408, {"error": "request timeout"})
            except (Unavailable, OSError, subprocess.SubprocessError):
                self.reply(503, {"error": "inference unavailable"})

    # HTTPServer is deliberately serial; no unbounded worker threads/queue.
    return HTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--sha256", required=True, help="reviewed model digest")
    parser.add_argument("--rust-bin", type=Path, required=True)
    parser.add_argument("--decoder", type=Path, required=True)
    parser.add_argument("--context", type=int, default=128)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--fp32", action="store_true", help="use expanded FP32 reference instead of packed")
    parser.add_argument("--kernel", choices=["scalar", "avx2"], default="scalar")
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
                           not a.fp32, a.kernel, a.timeout) as model:
            with create_server(model, token, a.port) as server:
                print(f"StratoTensor resident reference on 127.0.0.1:{a.port}", flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
