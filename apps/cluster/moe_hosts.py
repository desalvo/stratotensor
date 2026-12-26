# SPDX-License-Identifier: EUPL-1.2
"""Opt-in CPU MoE replay on separately provisioned Linux peers. See docs/moe-lab.md."""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import resource
import secrets
import shutil
import socket
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
if __name__ == "__main__":
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
import moe_workers as workers

ARCH = ["--layers", "2", "--width", "64", "--context", "96", "--experts", "8",
        "--top-k", "2", "--seed", "42", "--accumulate", "3"]
CUT = (5 << 8) | 2  # step five, third window
DISCONNECT = (EOFError, ConnectionResetError, BrokenPipeError)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).digest()


def source():
    return digest(workers.revision() + Path(__file__).read_bytes()).hex()


def binding(run, phase, rank):
    return digest(bytes.fromhex(run + source()) + bytes([phase, rank]))


def report(run, rank):
    # The per-run identifier never leaves private transcripts or the pinned TLS channel.
    boot = uuid.UUID(Path("/proc/sys/kernel/random/boot_id").read_text().strip())
    return dict(run=run, rank=rank, source=source(), kernel=digest(bytes.fromhex(run) + boot.bytes).hex(),
                sessions=[])


def metrics(start):
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return dict(cpuSeconds=time.process_time() - start, maxRSSKiB=usage.ru_maxrss)


class InjectedLoss(Exception):
    pass


def worker(config, run, rank):
    tls = workers.context(config, server=True)
    node = config["listen"]
    ip, port = workers.endpoint(node, listener=True)
    result = report(run, rank)

    def ready(channel):
        deadline = time.monotonic() + workers.TIMEOUT
        require(channel.read(32, deadline) == binding(run, phase, rank), "wrong run, rank or phase")
        session["receipt"] = secrets.token_hex(16)
        channel.send(bytes.fromhex(result["kernel"] + session["receipt"]), deadline)

    def check_window(seq):
        if rank == 3 and seq == CUT:
            raise InjectedLoss()

    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    with socket.create_server((ip, port), family=family, backlog=1) as listener:
        listener.settimeout(120)
        print(json.dumps({"port": listener.getsockname()[1]}), file=sys.stderr, flush=True)
        for phase in range(1 if rank == 3 else 2):
            session = {}
            conn, _ = listener.accept()
            start = time.process_time()
            with conn:
                conn.settimeout(workers.TIMEOUT)
                with tls.wrap_socket(conn, server_side=True) as stream:
                    channel = workers.Channel(stream, node)
                    try:
                        workers.process(channel, ready=ready, before_forward=check_window)
                    except InjectedLoss:
                        # Close without returning a partial gradient. The process exits after this session.
                        session["interruptedSequence"] = CUT
            session.update(metrics(start), windows=channel.requests)
            result["sessions"].append(session)
    return result


class ReplayPool(workers.Pool):
    def __init__(self, config, run, phase, path):
        super().__init__(config)
        self.run, self.phase, self.path = run, phase, path
        self.peers = []
        self.saved = self.failed_wave = None

    def start(self, cfg, batch, steps):
        super().start(cfg, batch, steps)
        for rank, channel in enumerate(self.channels, 1):
            tag = binding(self.run, self.phase, rank)
            start = time.monotonic()
            deadline = start + workers.TIMEOUT
            channel.send(tag, deadline)
            answer = channel.read(48, deadline)
            self.peers.append(dict(kernel=answer[:32].hex(), receipt=answer[32:].hex(),
                                   roundTripSeconds=time.monotonic() - start))

    def gradients(self, cfg, weights, step, windows):
        if step == 5 and not self.phase:
            self.saved = workers.model.fingerprint(self.path)
            start = time.monotonic()
            try:
                yield from super().gradients(cfg, weights, step, windows)
            except DISCONNECT:
                self.failed_wave = time.monotonic() - start
                raise
            raise ValueError("worker three did not disconnect")
        yield from super().gradients(cfg, weights, step, windows)


def train(path, data, steps, pool=None):
    resume = pool is not None and pool.phase
    args = [str(path), "--train", str(data), "--save-every", "4", "--steps", str(steps),
            *(["--resume"] if resume else ARCH)]
    with redirect_stdout(io.StringIO()) as log:
        try:
            workers.model.main(args, pool=pool)
        except DISCONNECT:
            if pool is None or pool.failed_wave is None:
                raise
            require(pool.saved == workers.model.fingerprint(path), "interrupted step altered checkpoint")
    return [json.loads(row) for row in log.getvalue().splitlines()[1:]]


def corpus():
    return (ROOT / "docs/accounts.md").read_bytes() + (ROOT / "docs/recovery.md").read_bytes()


def coordinator(config, run, directory):
    result = report(run, 0)
    require(len(config["workers"]) == 3, "use three workers")
    ips = {ipaddress.ip_address(workers.endpoint(peer)[0]) for peer in config["workers"]}
    result["privateAddresses"] = sum(not ip.is_loopback for ip in ips)
    directory.mkdir(mode=0o700)
    data, original, path = (directory / name for name in ("train", "serial.npz", "resumed.npz"))
    data.write_bytes(corpus())
    start = time.process_time()
    baseline = train(original, data, 12)
    replay = []
    for phase in (0, 1):
        pool_config = dict(config, workers=config["workers"][:3-phase])
        with ReplayPool(pool_config, run, phase, path) as pool:
            rows = train(path, data, 8 if phase else 12, pool)
            if not phase:
                require(pool.failed_wave is not None, "missing failure")
                shutil.copyfile(path, directory / "preserved.npz")
                result.update(failedWaveSeconds=pool.failed_wave, preservedCheckpoint=pool.saved)
            result["sessions"].append(pool.peers)
            replay.extend(rows)
    require([row["step"] for row in baseline] == [4, 8, 12] == [row["step"] for row in replay],
            "incorrect checkpoint boundaries")
    for left, right in zip(baseline, replay):
        for key in ("validation", "balance", "loss", "routes"):
            require(left[key] == right[key], "replay differs from serial training: " + key)
    proof = workers.compare(original, path, [ROOT / "docs/it/README.md", ROOT / "docs/architecture.md"])
    traffic = 0
    for row, counts in ((replay[0], [4, 4, 4]), (replay[-1], [16, 8])):
        require([node["windows"] for node in row["workers"]] == counts, "unexpected worker assignments")
        traffic += sum(n["sentBytes"] + n["receivedBytes"] for n in row["workers"])
    result.update(metrics(start), proof=proof, corpus=workers.model.fingerprint(data),
                  checkpointedPayloadBytes=traffic, serialBytesPerSecond=baseline[-1]["bytesPerSecond"],
                  resumedBytesPerSecond=replay[-1]["bytesPerSecond"])
    return result


def positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def verify(run, reports, directory, *, single_host=False):
    """Match the coordinator and three independently collected, trusted local reports."""
    require(len(reports) == 4, "expected four reports")
    master = reports[0]
    kernels = set()
    for rank, row in enumerate(reports):
        require(row["rank"] == rank and row["run"] == run and row["source"] == source(),
                "unexpected role, run or source")
        require(re.fullmatch("[0-9a-f]{64}", row["kernel"]), "invalid kernel pseudonym")
        kernels.add(row["kernel"])
    require((len(kernels), master["privateAddresses"]) == ((1, 0) if single_host else (4, 3)),
            "boot or address separation does not match the requested test")
    require([len(peers) for peers in master["sessions"]] == [3, 2], "expected two distinct pools")
    receipts, times, resources = set(), [], [master]
    for rank, row in enumerate(reports[1:], 1):
        expected = {1: [5, 16], 2: [5, 8], 3: [4]}[rank]
        require([s["windows"] for s in row["sessions"]] == expected, "incomplete worker sessions")
        for phase, session in enumerate(row["sessions"]):
            peer = master["sessions"][phase][rank-1]
            require(session.get("interruptedSequence") == (CUT if rank == 3 else None), "wrong fault")
            require(peer["kernel"] == row["kernel"] and peer["receipt"] == session["receipt"]
                    and re.fullmatch("[0-9a-f]{32}", peer["receipt"]), "unmatched worker session")
            receipts.add(peer["receipt"])
            times.append(peer["roundTripSeconds"])
            resources.append(session)
    require(len(receipts) == 5 and all(map(positive, times)), "reused session or invalid latency")
    require(all(positive(s["cpuSeconds"]) and type(s["maxRSSKiB"]) is int and s["maxRSSKiB"] > 0
                for s in resources), "missing process measurements")
    proof = master["proof"]
    require(proof["step"] == 12 and proof["equalTensors"] == 135 and proof["parameters"] == 334848
            and proof["reference"] == proof["candidate"] and re.fullmatch("[0-9a-f]{64}", proof["reference"])
            and re.fullmatch("[0-9a-f]{64}", master["preservedCheckpoint"])
            and master["preservedCheckpoint"] != proof["candidate"]
            and master["corpus"] == digest(corpus()).hex(), "incorrect replay evidence")
    saved = directory / "preserved.npz"
    require(workers.model.fingerprint(saved) == master["preservedCheckpoint"], "checkpoint digest mismatch")
    saved_meta = workers.model.load(saved)[0]
    require(saved_meta["step"] == 4 and saved_meta["sha256"] == master["corpus"], "wrong restart step")
    actual = workers.compare(directory / "serial.npz", directory / "resumed.npz",
                             [ROOT / "docs/it/README.md", ROOT / "docs/architecture.md"])
    require(actual == proof, "final checkpoint or document score mismatch")
    keys = ("failedWaveSeconds", "serialBytesPerSecond", "resumedBytesPerSecond", "checkpointedPayloadBytes")
    require(all(positive(master[key]) for key in keys), "missing coordinator measurements")
    return dict(scope="loopback" if single_host else "distinct-boot-observations",
                physicalHostQualification=False, source=source(), observedBoots=len(kernels),
                sessions=len(receipts), interruptedStep=5, matchedStep=12, equalTensors=135,
                checkpoint=proof["candidate"], bitsPerByte=proof["evaluation"]["bitsPerByte"],
                heldOutBytes=proof["evaluation"]["targetBytes"], roundTripSeconds=times,
                processCpuSeconds=[s["cpuSeconds"] for s in resources],
                processMaxRSSKiB=[s["maxRSSKiB"] for s in resources],
                **{key: master[key] for key in keys})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="fresh shared trial ID, 32 lowercase hex digits")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("worker")
    serve.add_argument("rank", type=int, choices=[1, 2, 3])
    serve.add_argument("config", type=Path)
    serve.add_argument("report", type=Path)
    train = commands.add_parser("coordinator")
    train.add_argument("config", type=Path)
    train.add_argument("directory", type=Path, help="new, private checkpoint directory")
    train.add_argument("report", type=Path)
    check = commands.add_parser("verify")
    check.add_argument("directory", type=Path)
    check.add_argument("reports", type=Path, nargs=4, help="coordinator then workers 1, 2, 3")
    check.add_argument("--single-host", action="store_true", help="require loopback and a single kernel")
    args = parser.parse_args()
    require(re.fullmatch("[0-9a-f]{32}", args.run), "invalid trial ID")
    if args.command == "verify":
        result = verify(args.run, [json.loads(p.read_bytes()) for p in args.reports], args.directory,
                        single_host=args.single_host)
        print(json.dumps(result, allow_nan=False, sort_keys=True))
        return
    config = json.loads(args.config.read_bytes())
    os.umask(0o077)
    with args.report.open("x", encoding="utf-8") as file:
        if args.command == "worker":
            result = worker(config, args.run, args.rank)
        else:
            result = coordinator(config, args.run, args.directory)
        json.dump(result, file, allow_nan=False, sort_keys=True)


if __name__ == "__main__":
    main()
