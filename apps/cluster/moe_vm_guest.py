# SPDX-License-Identifier: EUPL-1.2
"""Initramfs helper for moe_vm_lab.py. Runs only in the temporary guests."""
import base64
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
import tty

LAB = "/repo/apps/cluster/moe_hosts.py"


# Separate interpreter for a small, deterministic smoke test before the workers
# start accepting connections. Exercise the same FP32 BLAS path as the trainer.
PREFLIGHT = """
import numpy as np
x = np.arange(96*64, dtype=np.float32).reshape(96, 64) % 8
y = x @ x.T
if y.shape != (96, 96) or not np.all(y == 1120):
    raise RuntimeError("guest FP32 matrix check failed")
print("FP32 preflight passed", flush=True)
"""


def run_child(command, role, *, capture=False):
    # Do not log the trial ID or a CalledProcessError containing the full argv.
    result = subprocess.run(command, stdout=subprocess.PIPE if capture else None)
    if result.returncode:
        print(f"guest {role} exited with status {result.returncode}", file=sys.stderr, flush=True)
        raise SystemExit(1)
    return result.stdout


def guest():
    rank, run, interfaces = json.loads(Path("/role").read_text())
    # Match by MAC, since virtio probe order varies across boots.
    for _ in range(100):
        devices = {(p/"address").read_text().strip(): p.name for p in Path("/sys/class/net").iterdir()}
        if set(interfaces) <= set(devices):
            break
        time.sleep(.1)
    for mac, addr in interfaces.items():
        name = devices[mac]
        subprocess.run(["/bin/busybox", "ip", "addr", "add", addr + "/30", "dev", name], check=True)
        subprocess.run(["/bin/busybox", "ip", "link", "set", name, "up"], check=True)
    tty.setraw(0)
    os.chdir("/job")
    soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
    minimum = 32 * 1024**2
    if soft != resource.RLIM_INFINITY and soft < minimum:
        resource.setrlimit(resource.RLIMIT_STACK, (minimum, hard))
    os.setgroups([])
    os.umask(0o077)
    os.setgid(10001)
    os.setuid(10001)
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                      OPENBLAS_CORETYPE="Nehalem", OPENBLAS_VERBOSE="2")
    python = [sys.executable, "-ISB", "-X", "faulthandler"]
    run_child([*python, "-c", PREFLIGHT], "preflight")
    cmd = [*python, LAB, run]
    if rank:
        run_child([*cmd, "worker", str(rank), "config", "report"], "worker")
        print("REPORT " + base64.b64encode(Path("report").read_bytes()).decode(), flush=True)
    else:
        print("COORDINATOR", flush=True)
        if input() != "start":
            raise ValueError("unexpected command")
        run_child([*cmd, "coordinator", "config", "snapshots", "report"], "coordinator")
        for i in (1, 2, 3):
            print("SEND " + str(i), flush=True)
            encoded = ""
            while (chunk := input()) != ".":
                if not chunk or len(chunk) > 96 or len(encoded) + len(chunk) > 8192:
                    raise ValueError("invalid serial chunk")
                encoded += chunk
                print("MORE", flush=True)
            Path(str(i)).write_bytes(base64.b64decode(encoded, validate=True))
        data = run_child([*cmd, "verify", "snapshots", "report", "1", "2", "3"], "verify", capture=True)
        print("VERIFIED " + data.decode().strip(), flush=True)


if __name__ == "__main__":
    guest()
