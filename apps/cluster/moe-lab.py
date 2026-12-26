# SPDX-License-Identifier: EUPL-1.2
"""Exercise real CPU MoE worker loss and checkpoint replay on one Linux host."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import shutil
import ssl
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
THREADS = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
IMAGE = """FROM python:3.12-slim-bookworm
RUN python -m pip --disable-pip-version-check install --no-cache-dir --only-binary=:all: --no-deps numpy==2.3.5
"""
ARCH = ["--layers", "2", "--width", "64", "--context", "96", "--experts", "8",
        "--top-k", "2", "--seed", "42", "--accumulate", "3"]
# Capture coordinator measurements inside the execution environment, not the
# Docker CLI on the runner. Linux ru_maxrss is expressed in KiB.
MEASURE = """
import json, resource, runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
usage = resource.getrusage(resource.RUSAGE_SELF)
print(json.dumps(dict(maxRSSKiB=usage.ru_maxrss, cpuSeconds=usage.ru_utime+usage.ru_stime)))
"""
# The third rank gets one window per step. Stop it *inside* the fifth request,
# after receiving the selected data but before computing the gradient.
BARRIER = """
import os, runpy, signal, sys
calls = 0
def stop_on_fifth(frame, event, arg):
    global calls
    if event == 'call' and frame.f_code.co_name == 'forward' and frame.f_code.co_filename.endswith('/moe_pretrain.py'):
        calls += 1
        if calls == 5:
            print('waiting-for-worker-loss', flush=True)
            os.kill(os.getpid(), signal.SIGSTOP)
sys.argv = sys.argv[1:]
sys.setprofile(stop_on_fifth)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def docker(*args, stdin=None, timeout=40):
    result = subprocess.run([*DOCKER, *args], input=stdin, text=True, stdout=subprocess.PIPE,
                            check=True, timeout=timeout)
    return result.stdout.strip()


def containers(work, stack):
    uid = os.getuid()
    require(uid != 0, "run the container lab as a non-root Docker user")
    name = "strato-moe-" + secrets.token_hex(8)
    docker("build", "--quiet", "-t", name, "-", stdin=IMAGE, timeout=180)
    stack.callback(docker, "image", "rm", name)
    docker("network", "create", "--internal", name)
    stack.callback(docker, "network", "rm", name)
    net = json.loads(docker("network", "inspect", name))[0]
    require(net["Internal"], "expected an internal network")
    ids, ips, namespaces = [], [], set()
    for i in range(4):
        folder = work/str(i)
        node = docker("run", "-d", "--network", name, "--user", f"{uid}:{os.getgid()}",
                      "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                      "--memory=512m", "--pids-limit=64", "--tmpfs", "/tmp:rw,noexec,nosuid,size=32m",
                      "--mount", f"type=bind,src={folder},dst=/job" + (",readonly" if i else ""),
                      "--mount", f"type=bind,src={work/'code'},dst=/code,readonly",
                      "--workdir", "/job", "-e", "OPENBLAS_NUM_THREADS=1", "-e", "OMP_NUM_THREADS=1",
                      name, "python", "-IB", "-c", "import time; time.sleep(600)")
        stack.callback(docker, "rm", "-f", node)
        metadata = json.loads(docker("inspect", node))[0]
        network = metadata["NetworkSettings"]
        require(metadata["State"]["Running"] and metadata["HostConfig"]["ReadonlyRootfs"]
                and not metadata["HostConfig"]["Privileged"] and not network["Ports"]
                and set(network["Networks"]) == {name}, "unexpected lab isolation")
        namespaces.add(docker("exec", node, "python", "-IB", "-c",
                              "import os; assert os.getuid() != 0; print(os.readlink('/proc/self/ns/net'))"))
        ids.append(node)
        ips.append(network["Networks"][name]["IPAddress"])
    require(len(set(ids)) == len(set(ips)) == len(namespaces) == 4, "nodes must have distinct networks")
    return ids, ips


def issue(work, ips):
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       check=True, timeout=15)

    keygen = ["-nodes", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1"]
    openssl("req", "-x509", *keygen, "-days", "1", "-subj", "/CN=ephemeral-moe-lab",
            "-addext", "basicConstraints=critical,CA:TRUE", "-keyout", "ca.key", "-out", "ca.crt")
    pins = []
    for i, ip in enumerate(ips):
        node = work/str(i)
        shutil.copyfile(work/"ca.crt", node/"ca.crt")
        role = "serverAuth" if i else "clientAuth"
        (work/"usage").write_text(f"basicConstraints=CA:FALSE\nsubjectAltName=IP:{ip}\nextendedKeyUsage={role}\n")
        openssl("req", "-new", *keygen, "-subj", f"/CN=lab-{i}", "-keyout", node/"node.key", "-out", "req")
        (node/"node.key").chmod(0o600)
        openssl("x509", "-req", "-in", "req", "-CA", "ca.crt", "-CAkey", "ca.key",
                "-set_serial", str(i+1), "-days", "1", "-extfile", "usage", "-out", node/"node.crt")
        pins.append(hashlib.sha256(ssl.PEM_cert_to_DER_cert((node/"node.crt").read_text())).hexdigest())
    require(len(set(pins)) == 4, "duplicate worker certificate")
    return pins


def finish(proc):
    if proc.poll() is None:
        proc.kill()
    proc.communicate(timeout=10)


def read_line(proc):
    if not select.select([proc.stdout], [], [], 40)[0]:
        raise TimeoutError("worker did not reach the expected barrier")
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("worker failed before the expected barrier")
    return line.decode().strip()


def experiment(work, isolated, stack):
    for folder in ("code", "0", "1", "2", "3"):
        (work/folder).mkdir(mode=0o700)
    for filename in ("moe_pretrain.py", "moe_workers.py"):
        shutil.copyfile(ROOT/"tools"/filename, work/"code"/filename)
    coordinator = work/"0"
    (coordinator/"train").write_bytes((ROOT/"docs/accounts.md").read_bytes() + (ROOT/"docs/recovery.md").read_bytes())
    for name in ("it/README.md", "architecture.md"):
        shutil.copyfile(ROOT/"docs"/name, coordinator/Path(name).name)
    ids, ips = containers(work, stack) if isolated else ([], ["127.0.0.1"]*4)
    code = Path("/code") if isolated else work/"code"
    pins = issue(work, ips)
    identity = dict(ca="ca.crt", cert="node.crt", key="node.key")
    trainer, worker = str(code/"moe_pretrain.py"), str(code/"moe_workers.py")
    train = ["--train", "train", "--save-every", "4"]

    def launch(index, *args):
        prefix = [*DOCKER, "exec", ids[index], "python"] if isolated else [sys.executable]
        proc = subprocess.Popen([*prefix, "-IB", *args], cwd=work/str(index),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={**os.environ, **THREADS}, bufsize=0)
        stack.callback(finish, proc)
        return proc

    def complete(proc, *, expect_loss=False):
        data, errors = proc.communicate(timeout=90)
        if expect_loss:
            require(proc.returncode != 0 and any(x in errors for x in
                    (b"EOFError", b"ConnectionResetError", b"BrokenPipeError", b"TimeoutError")),
                    "trainer did not report the injected connection loss")
        elif proc.returncode:
            raise RuntimeError(errors.decode(errors="replace")[-1200:])
        return [json.loads(row) for row in data.splitlines()]

    def start(count):
        peers, processes = [], []
        for i in range(1, count+1):
            config = dict(**identity, listen=dict(ip=ips[i], port=0, peer_sha256=pins[0]))
            (work/str(i)/"config").write_text(json.dumps(config))
            proc = launch(i, *(["-c", BARRIER] if i == 3 else []), worker, "serve", "config")
            port = json.loads(read_line(proc))["port"]
            peers.append(dict(ip=ips[i], port=port, peer_sha256=pins[i]))
            processes.append(proc)
        (coordinator/"pool").write_text(json.dumps(dict(**identity, workers=peers, max_step_bytes=32*1024**2)))
        return processes

    serial = complete(launch(0, "-c", MEASURE, trainer, "serial.npz", *train, "--steps", "12", *ARCH))[1:]
    serial_resources = serial.pop()
    require([row["step"] for row in serial] == [4, 8, 12], "serial baseline missing")
    ranks = start(3)
    job = [worker, "train", "pool", "job.npz", *train]
    interrupted = launch(0, *job, "--steps", "12", *ARCH)
    require(read_line(ranks[2]) == "waiting-for-worker-loss", "unexpected fault injection point")
    path = coordinator/"job.npz"
    saved = hashlib.sha256(path.read_bytes()).digest()
    started = time.monotonic()
    if isolated:
        docker("kill", ids[3])
        require(docker("inspect", "-f", "{{.State.Running}}", ids[3]) == "false", "victim still running")
    else:
        ranks[2].kill()
    failed = complete(interrupted, expect_loss=True)[1:]
    detection = time.monotonic() - started
    require(ranks[2].wait(timeout=15) != 0, "worker did not terminate abnormally")
    require([row["step"] for row in failed] == [4] and hashlib.sha256(path.read_bytes()).digest() == saved,
            "incomplete step changed the checkpoint")
    for proc in ranks[:2]:
        complete(proc)
    ranks = start(2)
    resumed = complete(launch(0, "-c", MEASURE, *job, "--steps", "8", "--resume"))[1:]
    resumed_resources = resumed.pop()
    for proc in ranks:
        complete(proc)
    require([row["step"] for row in resumed] == [8, 12], "resume boundary changed")
    for original, replay in zip(serial, failed + resumed):
        for key in ("step", "validation", "balance", "loss", "routes"):
            require(original[key] == replay[key], "replay differs from serial training: " + key)
    proof, = complete(launch(0, worker, "compare", "serial.npz", "job.npz", "--evaluate", "README.md", "architecture.md"))
    require(proof["step"] == 12 and proof["equalTensors"] == 135, "incomplete tensor comparison")
    traffic = 0
    for result, windows in ((failed[-1], [4,4,4]), (resumed[-1], [16,8])):
        require([node["windows"] for node in result["workers"]] == windows, "incorrect window assignments")
        traffic += sum(node["sentBytes"] + node["receivedBytes"] for node in result["workers"])
    return dict(mode="internal-docker" if isolated else "loopback", hosts=1, networkNamespaces=4 if isolated else 1,
                lostWorkerAtStep=5, failureObservedSeconds=detection, preservedStep=4, resumedWorkers=2,
                matchedStep=proof["step"], equalTensors=proof["equalTensors"], parameters=proof["parameters"],
                heldOutBytes=proof["evaluation"]["targetBytes"], bitsPerByte=proof["evaluation"]["bitsPerByte"],
                serialCoordinator=serial_resources, resumedCoordinator=resumed_resources,
                serialCheckpoint=proof["reference"], resumedCheckpoint=proof["candidate"],
                checkpointedPayloadBytes=traffic, serialBytesPerSecond=serial[-1]["bytesPerSecond"],
                resumedBytesPerSecond=resumed[-1]["bytesPerSecond"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--docker", action="store_true", help="four containers on a private Docker bridge")
    mode.add_argument("--local", action="store_true", help="single-host loopback process test only")
    args = parser.parse_args()
    require(sys.platform.startswith("linux"), "the lab requires Linux")
    with tempfile.TemporaryDirectory(prefix="strato-moe-") as tmp, ExitStack() as stack:
        result = experiment(Path(tmp), args.docker, stack)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
