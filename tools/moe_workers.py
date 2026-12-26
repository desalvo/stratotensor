# SPDX-License-Identifier: EUPL-1.2
"""Opt-in synchronous MoE data parallelism. One authenticated job per worker."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import ssl
import struct
import sys
import time

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import moe_pretrain as model


# All variable tensor sizes are derived from a bounded architecture, never the wire.
REQUEST = struct.Struct("!QB")
RESULT = struct.Struct("!Qdd")
CONFIG = struct.Struct("!6I")
FIELDS = ("width", "context", "layers", "experts", "top_k", "seed")
TIMEOUT = 60
MAX_REQUESTS = 100000


def revision():
    h = hashlib.sha256(b"stratotensor-moe-sync-v1")
    h.update(np.__version__.encode())
    for source in (__file__, model.__file__):
        h.update(hashlib.sha256(Path(source).read_bytes()).digest())
    return h.digest()


def bounded(cfg):
    if (cfg["layers"] > 8 or cfg["context"] > 512 or cfg["experts"] > 32 or cfg["top_k"] > 4):
        raise ValueError("outside distributed CPU limits")
    shapes = model.layout(**cfg)
    if sum(math.prod(s) for s in shapes.values()) > 4194304:
        raise ValueError("outside distributed CPU limits")
    return shapes


def endpoint(node, *, listener=False):
    if not isinstance(node, dict) or set(node) != {"ip", "port", "peer_sha256"}:
        raise ValueError("expected literal IP, port and peer certificate digest")
    if not isinstance(node["ip"], str):
        raise ValueError("invalid address")
    ip = ipaddress.ip_address(node["ip"])
    port = node["port"]
    private = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
    if (not (ip.is_loopback or any(ip in ipaddress.ip_network(block) for block in private))
            or type(port) is not int or not (1024 <= port <= 65535 or listener and port == 0)
            or not isinstance(node["peer_sha256"], str)
            or not re.fullmatch("[0-9a-f]{64}", node["peer_sha256"])):
        raise ValueError("invalid training endpoint")
    return str(ip), port


def context(config, *, server):
    key = "listen" if server else "workers"
    required = {"ca", "cert", "key", key}
    if not server:
        required.add("max_step_bytes")
    if not isinstance(config, dict) or set(config) != required:
        raise ValueError("invalid TLS configuration")
    if server:
        endpoint(config[key], listener=True)
    else:
        if type(config["max_step_bytes"]) is not int or not 1 <= config["max_step_bytes"] <= 2**32:
            raise ValueError("expected a positive transfer budget up to 4 GiB")
        nodes = config[key]
        if (not isinstance(nodes, list) or not 2 <= len(nodes) <= 8 or
                len({endpoint(x) for x in nodes}) != len(nodes) or
                len({x["peer_sha256"] for x in nodes}) != len(nodes)):
            raise ValueError("use 2 to 8 distinct workers and certificates")
    if os.name == "posix" and Path(config["key"]).stat().st_mode & 0o077:
        raise ValueError("use a private TLS key file (mode 0600)")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    tls.minimum_version = ssl.TLSVersion.TLSv1_3
    tls.verify_mode = ssl.CERT_REQUIRED
    tls.load_verify_locations(cafile=config["ca"])
    tls.load_cert_chain(config["cert"], config["key"], password=lambda: b"")
    return tls


class Channel:
    def __init__(self, stream, node):
        if hashlib.sha256(stream.getpeercert(binary_form=True)).hexdigest() != node["peer_sha256"]:
            raise ValueError("unexpected peer certificate")
        self.stream = stream
        self.stream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sent = self.received = self.requests = 0

    def remaining(self, deadline):
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("training exchange timed out")
        self.stream.settimeout(seconds)

    def send(self, raw, deadline):
        self.remaining(deadline)
        self.stream.sendall(raw)
        self.sent += len(raw)

    def read(self, length, deadline, *, allow_end=False):
        data = bytearray(length)
        view = memoryview(data)
        while view:
            self.remaining(deadline)
            n = self.stream.recv_into(view)
            if not n:
                if allow_end and len(view) == length:
                    return None
                raise EOFError("worker exchange interrupted")
            view = view[n:]
        self.received += length
        return data


def pack(values):
    return b"".join(np.asarray(v, dtype="<f4").tobytes() for v in values)


def read_tensors(channel, shapes, keys, deadline):
    keys = list(keys)
    raw = channel.read(sum(4 * math.prod(shapes[k]) for k in keys), deadline)
    flat = np.frombuffer(raw, dtype="<f4")
    if not np.isfinite(flat).all():
        raise ValueError("nonfinite tensor")
    result = {}
    i = 0
    for key in keys:
        size = math.prod(shapes[key])
        result[key] = flat[i:i+size].reshape(shapes[key])
        i += size
    return result


def gradient_keys(routes):
    # Match the serial backward pass, including the reduction order of the norm.
    yield "head"
    for layer in reversed(range(len(routes))):
        prefix = str(layer) + "."
        for e in np.flatnonzero(routes[layer]):
            yield prefix + str(e) + ".down"
            yield prefix + str(e) + ".up"
        for key in ("router", "o", "q", "k", "v"):
            yield prefix + key
    yield "position"
    yield "token"


def process(channel, *, ready=None, before_forward=None):
    """Optional in-process lab observers are never read from a job configuration."""
    deadline = time.monotonic() + TIMEOUT
    if channel.read(32, deadline) != revision():
        raise ValueError("training code or NumPy mismatch")
    cfg = dict(zip(FIELDS, CONFIG.unpack(channel.read(CONFIG.size, deadline))))
    shapes = bounded(cfg)
    channel.send(revision(), deadline)
    if ready is not None:
        ready(channel)
    previous = None
    while True:
        deadline = time.monotonic() + TIMEOUT
        header = channel.read(REQUEST.size, deadline, allow_end=True)
        if header is None:
            return
        seq, refresh = REQUEST.unpack(header)
        if (not seq >> 8 or previous is not None and seq <= previous
                or refresh != int(previous is None or seq >> 8 != previous >> 8)
                or channel.requests >= MAX_REQUESTS):
            raise ValueError("invalid window sequence or worker budget exhausted")
        if refresh:
            weights = read_tensors(channel, shapes, shapes, deadline)
        window = np.frombuffer(channel.read(cfg["context"] + 1, deadline), dtype=np.uint8)
        if before_forward is not None:
            before_forward(seq)
        gradient = {}
        loss, penalty, counts = model.forward(weights, cfg, window[:-1], window[1:], gradient)
        if list(gradient) != list(gradient_keys(counts)):
            raise ValueError("unexpected gradient layout")
        channel.send(RESULT.pack(seq, loss, penalty) + counts.astype(">u4").tobytes()
                     + pack(gradient.values()), deadline)
        previous = seq
        channel.requests += 1


def serve(config):
    tls = context(config, server=True)
    node = config["listen"]
    address = endpoint(node, listener=True)
    family = socket.AF_INET6 if ":" in address[0] else socket.AF_INET
    with socket.create_server(address, family=family, backlog=1) as listener:
        listener.settimeout(120)
        print(json.dumps({"port": listener.getsockname()[1]}), flush=True)
        conn, _ = listener.accept()
    with conn:
        conn.settimeout(TIMEOUT)
        with tls.wrap_socket(conn, server_side=True) as stream:
            process(Channel(stream, node))


def exchange(channel, cfg, shapes, seq, weights, window, deadline):
    if channel.requests >= MAX_REQUESTS:
        raise ValueError("worker request budget exhausted")
    channel.send(REQUEST.pack(seq, int(weights is not None)), deadline)
    if weights is not None:
        channel.send(weights, deadline)
    channel.send(window, deadline)
    echoed, loss, penalty = RESULT.unpack(channel.read(RESULT.size, deadline))
    if echoed != seq or not math.isfinite(loss + penalty) or min(loss, penalty) < 0:
        raise ValueError("invalid gradient receipt")
    raw = channel.read(4 * cfg["layers"] * cfg["experts"], deadline)
    counts = np.frombuffer(raw, dtype=">u4").reshape(cfg["layers"], cfg["experts"]).astype(np.int64)
    if (np.any(counts > cfg["context"]) or
            np.any(counts.sum(axis=1) != cfg["context"] * cfg["top_k"])):
        raise ValueError("invalid routing counts")
    gradient = read_tensors(channel, shapes, gradient_keys(counts), deadline)
    channel.requests += 1
    return loss, penalty, counts, gradient


class Pool(ExitStack):
    """The coordinator owns sampling, validation, Adam and checkpoint publication."""
    def __init__(self, config):
        super().__init__()
        self.tls = context(config, server=False)
        self.nodes = config["workers"]
        self.budget = config["max_step_bytes"]
        self.channels = []
        self.failed = False

    def check(self, cfg, batch, steps):
        shapes = bounded(cfg)
        # One snapshot per rank, one full gradient upper bound per window.
        weight_bytes = sum(math.prod(s) for s in shapes.values()) * 4
        headers = REQUEST.size + cfg["context"] + 1 + RESULT.size + cfg["layers"] * cfg["experts"] * 4
        ceiling = len(self.nodes)*weight_bytes + batch*(weight_bytes + headers)
        if ceiling > self.budget:
            raise ValueError(f"training exchange needs up to {ceiling} bytes per step, above max_step_bytes")
        if (batch < len(self.nodes) or steps * math.ceil(batch / len(self.nodes)) > MAX_REQUESTS
                or self.channels):
            raise ValueError("need one window per worker and at most 100000 windows per worker")
        return ceiling

    def start(self, cfg, batch, steps):
        self.ceiling = self.check(cfg, batch, steps)
        self.shapes = bounded(cfg)
        self.cfg = dict(cfg)
        self.batch = batch
        for node in self.nodes:
            address = endpoint(node)
            sock = self.enter_context(socket.create_connection(address, timeout=TIMEOUT))
            stream = self.enter_context(self.tls.wrap_socket(sock, server_hostname=address[0]))
            channel = Channel(stream, node)
            deadline = time.monotonic() + TIMEOUT
            channel.send(revision() + CONFIG.pack(*(cfg[k] for k in FIELDS)), deadline)
            if channel.read(32, deadline) != revision():
                raise ValueError("worker revision mismatch")
            self.channels.append(channel)
        self.executor = self.enter_context(ThreadPoolExecutor(max_workers=len(self.nodes)))

    def gradients(self, cfg, weights, step, windows):
        if (self.failed or not self.channels or cfg != self.cfg or len(windows) != self.batch
                or not 0 < step < 2**56):
            raise ValueError("invalid training session")
        if any(window.dtype != np.uint8 or window.shape != (cfg["context"]+1,) for window in windows):
            raise ValueError("expected complete byte windows")
        self.failed = True
        snapshot = pack(weights[k] for k in self.shapes)
        width = len(self.channels)
        for start in range(0, len(windows), width):
            deadline = time.monotonic() + TIMEOUT
            wave = windows[start:start+width]
            pending = [self.executor.submit(exchange, self.channels[j], cfg, self.shapes,
                        (step << 8) | (start+j), snapshot if start == 0 else None,
                        window.tobytes(), deadline) for j, window in enumerate(wave)]
            for future in pending:
                yield future.result()
        self.failed = False

    def stats(self):
        return [dict(windows=c.requests, sentBytes=c.sent, receivedBytes=c.received) for c in self.channels]


def compare(reference, candidate, documents):
    """Check every tensor, without requiring identical NPZ container metadata."""
    if reference.samefile(candidate):
        raise ValueError("use independent checkpoint files")
    def check(meta):
        bounded(meta["config"])
        if not meta["step"]:
            raise ValueError("both checkpoints must contain completed training steps")
    first = model.load(reference, validate=check)
    second = model.load(candidate, validate=check)
    if first[0] != second[0]:
        raise ValueError("training metadata or routing mismatch")
    count = 0
    for family, a, b in zip(("weights", "first moment", "second moment"), first[1:], second[1:]):
        for key in a:
            if a[key].tobytes() != b[key].tobytes():
                raise ValueError(f"{family} mismatch in {key}")
            count += 1
    evaluation = model.evaluate_documents(second, documents)
    return dict(reference=model.fingerprint(reference), candidate=model.fingerprint(candidate),
                equalTensors=count, parameters=sum(v.size for v in second[1].values()),
                step=first[0]["step"], evaluation=evaluation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    roles = parser.add_subparsers(dest="role", required=True)
    roles.add_parser("serve").add_argument("config", type=Path)
    train = roles.add_parser("train")
    train.add_argument("config", type=Path)
    train.add_argument("training", nargs=argparse.REMAINDER)
    audit = roles.add_parser("compare")
    audit.add_argument("reference", type=Path)
    audit.add_argument("candidate", type=Path)
    audit.add_argument("--evaluate", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    if args.role == "compare":
        print(json.dumps(compare(args.reference, args.candidate, args.evaluate), allow_nan=False))
        return
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.role == "serve":
        serve(config)
    else:
        with Pool(config) as pool:
            model.main(args.training, pool=pool)


if __name__ == "__main__":
    main()
