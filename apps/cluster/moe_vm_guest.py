# SPDX-License-Identifier: EUPL-1.2
"""Initramfs helper for moe_vm_lab.py. Runs only in the temporary guests."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tty

LAB = "/repo/apps/cluster/moe_hosts.py"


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
    os.setgroups([])
    os.umask(0o077)
    os.setgid(10001)
    os.setuid(10001)
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    cmd = [sys.executable, "-ISB", LAB, run]
    if rank:
        subprocess.run([*cmd, "worker", str(rank), "config", "report"], check=True)
        print("REPORT " + base64.b64encode(Path("report").read_bytes()).decode(), flush=True)
    else:
        print("COORDINATOR", flush=True)
        if input() != "start":
            raise ValueError("unexpected command")
        subprocess.run([*cmd, "coordinator", "config", "snapshots", "report"], check=True)
        for i in (1, 2, 3):
            print("SEND " + str(i), flush=True)
            encoded = ""
            while (chunk := input()) != ".":
                if not chunk or len(chunk) > 96 or len(encoded) + len(chunk) > 8192:
                    raise ValueError("invalid serial chunk")
                encoded += chunk
                print("MORE", flush=True)
            Path(str(i)).write_bytes(base64.b64decode(encoded, validate=True))
        data = subprocess.check_output([*cmd, "verify", "snapshots", "report", "1", "2", "3"])
        print("VERIFIED " + data.decode().strip(), flush=True)


if __name__ == "__main__":
    guest()
