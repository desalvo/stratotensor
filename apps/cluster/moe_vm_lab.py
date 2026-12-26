# SPDX-License-Identifier: EUPL-1.2
"""Boot four isolated Linux kernels to exercise MoE worker recovery (Ubuntu x86-64)."""
import argparse
from contextlib import ExitStack
import importlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/cluster"))
lab = importlib.import_module("moe-lab")

INIT = """#!/bin/busybox sh
set -eu
if ! /bin/busybox mount -t devtmpfs devtmpfs /dev; then
    /bin/busybox mknod /dev/ttyS0 c 4 64
    /bin/busybox mknod -m 666 /dev/null c 1 3
    /bin/busybox mknod -m 666 /dev/zero c 1 5
    /bin/busybox mknod -m 666 /dev/urandom c 1 9
fi
exec </dev/ttyS0 >/dev/ttyS0 2>&1
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mkdir -p /dev/shm
/bin/busybox mount -t tmpfs -o mode=1777,size=32m tmpfs /dev/shm
/bin/busybox chmod 1777 /tmp
/bin/busybox chown -R 10001:10001 /job
/bin/busybox chmod 700 /job
/bin/busybox chmod 600 /job/node.key
{modules}
/usr/bin/python3 -ISB /guest.py || echo FAILED
/bin/busybox sleep 900
"""


def network(rank):
    # Three point-to-point /30 subnets. No TAP, bridge, NAT, daemon or host listener.
    return {f"52:54:00:00:0{i}:0{rank}": f"10.121.{i}.{2 if rank else 1}"
            for i in (1, 2, 3) if rank in (0, i)}


def copy(root, src, dest):
    target = root / str(dest).lstrip("/")
    target.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(src, target)
    target.chmod(0o755)


def modules(root):
    paths = []
    for module in ("virtio_pci", "virtio_net"):
        listing = subprocess.check_output(["modprobe", "--show-depends", "--ignore-install", module], text=True)
        for line in listing.splitlines():
            if line.startswith("insmod "):
                path = Path(line.split()[1])
                if path not in paths:
                    paths.append(path)
    commands = []
    for i, path in enumerate(paths):
        name = f"driver{i}.ko"
        if path.suffix == ".ko":
            copy(root, path, name)
        else:
            tool = {".zst": "zstd", ".xz": "xz", ".gz": "gzip"}[path.suffix]
            with (root/name).open("wb") as out:
                subprocess.run([tool, "-dc", path], stdout=out, check=True)
        commands.append("/bin/busybox insmod /" + name)
    return "\n".join(commands)


def runtime(root):
    import numpy
    lab.require(numpy.__version__ == "2.3.5", "install NumPy 2.3.5 in the distro Python venv")
    interpreter = Path(sys.executable).resolve()
    lab.require(interpreter.parent == Path("/usr/bin"), "use a venv created with /usr/bin/python3")
    std = Path("/usr/lib") / interpreter.name
    packages = Path(numpy.__file__).parent.parent
    copy(root, interpreter, "/usr/bin/python3")
    copy(root, shutil.which("busybox"), "/bin/busybox")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for src in (std, packages/"numpy", packages/"numpy.libs"):
        dest = root/str(std).lstrip("/")
        shutil.copytree(src, dest if src == std else dest/src.name, ignore=ignore)
    # Resolve libs against the original installation, including wheel-local RPATHs.
    for elf in [interpreter, *std.rglob("*.so"), *(packages/"numpy").rglob("*.so"),
                *(packages/"numpy.libs").glob("*.so*")]:
        result = subprocess.run(["ldd", elf], capture_output=True, text=True, check=True,
                                env={**os.environ, "LD_LIBRARY_PATH": str(packages / "numpy.libs")})
        lab.require("not found" not in result.stdout, "unresolved Python library")
        for dep in re.findall(r"(?:^|\s)(/[^\s]+)\s+\(0x", result.stdout, re.M):
            path = Path(dep)
            if path.resolve().is_relative_to(packages):
                continue
            if not (root/dep.lstrip("/")).exists():
                copy(root, dep, dep)
    for folder in ("proc", "dev", "sys", "tmp"):
        (root/folder).mkdir()
    for path in ("apps/cluster/moe_hosts.py", "tools/moe_workers.py", "tools/moe_pretrain.py"):
        copy(root, ROOT/path, "repo/" + path)
    copy(root, Path(__file__).with_name("moe_vm_guest.py"), "guest.py")
    (root/"init").write_text(INIT.format(modules=modules(root)))
    (root/"init").chmod(0o755)


def archive(root, out):
    paths = ["./" + str(p.relative_to(root)) for p in sorted(root.rglob("*"))]
    subprocess.run(["cpio", "--quiet", "-o", "-H", "newc", "--owner=0:0"], cwd=root,
                   input="\n".join(paths)+"\n", text=True, stdout=out, check=True)


def images(work, run):
    base = work/"base"
    base.mkdir()
    runtime(base)
    with (work/"base.cpio").open("wb") as out:
        archive(base, out)
    for rank in range(4):
        (work/str(rank)).mkdir(mode=0o700)
    ips = ["10.121.1.1", *[next(iter(network(i).values())) for i in (1, 2, 3)]]
    pins = lab.issue(work, ips)
    for rank in range(4):
        overlay = work/f"overlay{rank}"
        overlay.mkdir()
        (work/str(rank)).rename(overlay/"job")
        identity = dict(ca="ca.crt", cert="node.crt", key="node.key")
        if rank:
            identity["listen"] = dict(ip=ips[rank], port=9541, peer_sha256=pins[0])
        else:
            identity.update(workers=[dict(ip=ips[i], port=9541, peer_sha256=pins[i]) for i in (1, 2, 3)],
                            max_step_bytes=32*1024**2)
            for name in ("accounts.md", "recovery.md", "it/README.md", "architecture.md"):
                copy(overlay, ROOT/"docs"/name, "repo/docs/" + name)
        (overlay/"job/config").write_text(json.dumps(identity))
        (overlay/"role").write_text(json.dumps([rank, run, network(rank)]))
        image = work/f"guest{rank}.cpio"
        shutil.copyfile(work/"base.cpio", image)
        with image.open("ab") as out:
            archive(overlay, out)


def command(kernel, image, rank, fds, accel):
    args = ["qemu-system-x86_64", "-nodefaults", "-no-user-config", "-no-reboot",
            "-display", "none", "-serial", "stdio", "-monitor", "none", "-m", "768M",
            # A common SSE4.2 target keeps BLAS and NumPy dispatch independent
            # of the host and the TCG "max" model's optional SIMD features.
            "-accel", accel, "-cpu", "Nehalem",
            "-kernel", str(kernel), "-initrd", str(image), "-append",
            "console=ttyS0,115200 quiet loglevel=3 panic=1 net.ifnames=0 rdinit=/init"]
    for i, (mac, fd) in enumerate(zip(network(rank), fds, strict=True)):
        args.extend(["-netdev", f"socket,id=link{i},fd={fd}",
                     "-device", f"virtio-net-pci,netdev=link{i},mac={mac}"])
    return args


def receive(proc, marker, deadline):
    # Never echo serial receipts or guest identity material to the host log.
    diagnostics = []
    pending = getattr(proc, "pending_serial", b"")
    while time.monotonic() < deadline:
        if b"\n" not in pending:
            if not select.select([proc.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
                break
            block = os.read(proc.stdout.fileno(), 4096)
            if not block or len(pending) > 32768:
                break
            pending += block
            continue
        line, pending = pending.split(b"\n", 1)
        line = line.strip()
        if line.startswith(marker):
            proc.pending_serial = pending
            return line[len(marker):]
        if line == b"FAILED":
            break
        if line and not line.startswith(b"REPORT "):
            line = re.sub(rb"[a-fA-F0-9]{32,}", b"[redacted]", line)
            diagnostics.append(line[:240].decode(errors="replace"))
            diagnostics = diagnostics[-40:]
    raise RuntimeError(f"guest failed waiting for {marker!r}: " + " ".join(diagnostics))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="readable copy of /boot/vmlinuz-$(uname -r)")
    kernel = parser.parse_args().kernel.resolve(strict=True)
    lab.require(os.getuid() != 0 and platform.machine() == "x86_64", "use an unprivileged x86-64 runner")
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    os.umask(0o022)  # Guest libraries must be readable after the guest drops privileges.
    with tempfile.TemporaryDirectory(prefix="strato-vm-") as tmp, ExitStack() as stack:
        work = Path(tmp)
        images(work, secrets.token_hex(16))
        network_fds = [[] for _ in range(4)]
        with ExitStack() as pairs:
            for rank in (1, 2, 3):
                left, right = socket.socketpair()
                network_fds[0].append(pairs.enter_context(left).fileno())
                network_fds[rank].append(pairs.enter_context(right).fileno())
            guests = []
            for rank, fds in enumerate(network_fds):
                args = command(kernel, work/f"guest{rank}.cpio", rank, fds, accel)
                proc = subprocess.Popen(args, pass_fds=fds, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        bufsize=0, cwd=work)
                stack.callback(lab.finish, proc)
                guests.append(proc)
        print(f"Four guest kernels via {accel}, CPU and BLAS profile Nehalem", file=sys.stderr, flush=True)
        deadline = time.monotonic() + 680
        master = guests[0]
        receive(master, b"COORDINATOR", deadline)
        for proc in guests[1:]:
            receive(proc, b'{"port": 9541}', deadline)
        print("Guest FP32 preflight passed, three listeners ready", file=sys.stderr, flush=True)
        master.stdin.write(b"start\n")
        for rank, proc in enumerate(guests[1:], 1):
            receive(master, f"SEND {rank}".encode(), deadline)
            receipt = receive(proc, b"REPORT ", deadline)
            lab.require(0 < len(receipt) <= 8192, "invalid serial receipt size")
            for i in range(0, len(receipt), 96):
                master.stdin.write(receipt[i:i+96] + b"\n")
                receive(master, b"MORE", deadline)
            master.stdin.write(b".\n")
        result = json.loads(receive(master, b"VERIFIED ", deadline))
        lab.require(result["observedBoots"] == 4 and result["physicalHostQualification"] is False,
                    "invalid guest result")
        result.update(virtualMachines=4, physicalHosts=1, accelerator=accel, kernel=platform.release(),
                      guestCPU="Nehalem", blasCore="Nehalem")
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
