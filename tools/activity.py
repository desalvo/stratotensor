# SPDX-License-Identifier: EUPL-1.2
"""Read CPU and Linux DRM client time for a selected process. No PID scanning."""
import json
import os
from pathlib import Path
import re
import sys
import time


def counters(pid, proc=Path("/proc"), *, include_gpu_cycles=False, diagnostics=None):
    flags = diagnostics if diagnostics is not None else set()
    root = proc / str(pid)
    raw = (root / "stat").read_text().rsplit(")", 1)[1].split()
    identity = int(raw[19])
    ticks = int(raw[11]) + int(raw[12])
    clients = {}
    for entry in (root / "fdinfo").iterdir():
        node = None
        if diagnostics is not None and entry.name.isdecimal():
            try:
                link = os.readlink(root/"fd"/entry.name)
            except PermissionError:
                flags.add("link-denied")
            except OSError:
                pass  # closed during enumeration or inaccessible
            else:
                if re.fullmatch(r"/dev/accel/accel[0-9]+",link):
                    node = "accel"
                elif re.fullmatch(r"/dev/dri/renderD[0-9]+",link):
                    node = "render"
                elif link == "/dev/kfd":
                    node = "kfd"
                if node:
                    flags.add(node+"-open")
        try:
            with entry.open() as stream:
                fields = dict(line.strip().split(":", 1) for line in stream.read(16384).splitlines()
                              if line.startswith("drm-") and ":" in line)
        except (OSError, UnicodeError):
            flags.add("fd-unreadable")
            continue
        if node and not fields:
            flags.add(node+"-no-drm")
        if not fields:
            continue
        flags.add("drm-present")
        client = fields.get("drm-client-id", "").strip()
        driver = fields.get("drm-driver", "").strip()
        if not client.isdigit() or not driver:
            flags.add("drm-unidentified")
            continue
        if driver == "amdgpu":
            flags.add("amd-gpu")
        elif driver in ("amdxdna", "amdxdna_accel_driver"):
            flags.add("amd-xdna")
        else:
            flags.add("other-driver")
        if not any(k.startswith(("drm-engine-","drm-cycles-")) for k in fields):
            flags.add("drm-no-engine")
        for key, raw_value in fields.items():
            if key.startswith("drm-engine-") and not key.startswith("drm-engine-capacity-"):
                flags.add("engine-field")
            if key.startswith("drm-cycles-"):
                flags.add("cycles-field")
            # Some DRM clients publish only per-engine busy cycles. Never
            # convert these to ns or use total cycles / capacity as work.
            if include_gpu_cycles and driver == "amdgpu" and re.fullmatch(
                    r"drm-cycles-(?:compute|gfx|render)\d*", key):
                cycles = re.fullmatch(r"\s*([0-9]{1,20})\s*", raw_value)
                if cycles:
                    flags.add("gpu-cycles")
                    idx = ("gpu-cycles", driver, fields.get("drm-pdev", "").strip(), client, key)
                    clients[idx] = max(clients.get(idx, 0), int(cycles[1]))
                continue
            value = re.fullmatch(r"\s*([0-9]{1,20})\s+ns\s*", raw_value)
            if not value:
                if key.startswith("drm-engine-") and not key.startswith("drm-engine-capacity-"):
                    flags.add("unknown-unit")
                continue
            if key == "drm-engine-npu" or (driver in ("amdxdna","amdxdna_accel_driver")
                    and key == "drm-engine-"+driver and "drm-engine-npu" not in fields):
                kind = "npu"
            elif re.fullmatch(r"drm-engine-(?:compute|gfx|render)\d*", key):
                kind = "gpu"
            else:
                if key.startswith("drm-engine-"):
                    flags.add("unknown-engine")
                continue
            flags.add(kind + "-time")
            device = fields.get("drm-pdev", "").strip()
            index = (kind, driver, device, client, key)
            clients[index] = max(clients.get(index, 0), int(value[1]))
    return identity, ticks, clients


def nodes(dev=Path("/dev"), sysfs=Path("/sys/class")):
    result = []
    for kind, prefix in (("drm", "renderD"), ("accel", "accel")):
        folder = dev / ("dri" if kind == "drm" else kind)
        pattern = prefix + "[0-9]*"
        names = {p.name for p in (sysfs/kind).glob(pattern)} | {p.name for p in folder.glob(pattern)}
        for name in sorted(names)[:16]:
            path = folder / name
            device = sysfs / kind / name / "device"
            try:
                driver = (device/"driver").readlink().name
            except OSError:
                driver = "unknown"
            try:
                present = path.is_char_device()
            except OSError:
                present = False
            row = dict(node=name, driver=driver, present=present,
                       rw=present and os.access(path, os.R_OK | os.W_OK))
            if kind == "accel":
                for attr in ("npu_busy_percent", "busy_percent"):
                    try:
                        value = int((device/attr).read_text().strip())
                        if 0 <= value <= 100:
                            row["busy"] = value
                            break
                    except (OSError, ValueError):
                        pass
            result.append(row)
    return result


class Meter:
    def __init__(self, pid, proc=Path("/proc")):
        self.pid, self.proc = pid, proc
        self.previous = self.identity = None
        self.observed_ns = {}

    def sample(self):
        result = dict(cpu_percent=None, gpu_ms=None, npu_ms=None, window_ms=None)
        try:
            identity, ticks, current = counters(self.pid, self.proc)
            now = time.monotonic()
            if self.identity is not None and identity != self.identity:
                return result
            self.identity = identity
            last = self.previous
            self.previous = now, ticks, current
            if last is None or now <= last[0]:
                return result
            interval = now - last[0]
            result["window_ms"] = round(interval * 1000)
            result["cpu_percent"] = round(100 * (ticks - last[1]) / (os.sysconf("SC_CLK_TCK") * interval), 1)
            for kind in ("gpu", "npu"):
                deltas = [v - last[2][k] for k, v in current.items()
                          if k[0] == kind and k in last[2] and v >= last[2][k]]
                if deltas:
                    elapsed = sum(deltas)
                    self.observed_ns[kind] = self.observed_ns.get(kind, 0) + elapsed
                    result[kind + "_ms"] = round(elapsed / 1e6, 6)
                    result[kind + "_total_ms"] = round(self.observed_ns[kind] / 1e6, 6)
        except (OSError, IndexError, ValueError):
            self.previous = None
        return result


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) < 1:
        sys.exit("Usage: python3 tools/activity.py PID")
    pid = int(sys.argv[1])
    if Path(f"/proc/{pid}").stat().st_uid != os.getuid():
        sys.exit("Select a process owned by your account")
    meter = Meter(pid)
    print(json.dumps({"nodes": nodes()}))
    try:
        while Path(f"/proc/{pid}").exists():
            print(json.dumps(meter.sample()), flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        pass
