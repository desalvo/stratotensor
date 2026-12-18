# SPDX-License-Identifier: EUPL-1.2
"""Read CPU and Linux DRM client time for a selected process. No PID scanning."""
import json
import os
from pathlib import Path
import re
import sys
import time


def counters(pid, proc=Path("/proc")):
    root = proc / str(pid)
    raw = (root / "stat").read_text().rsplit(")", 1)[1].split()
    identity = int(raw[19])
    ticks = int(raw[11]) + int(raw[12])
    clients = {}
    for entry in (root / "fdinfo").iterdir():
        try:
            with entry.open() as stream:
                fields = dict(line.strip().split(":", 1) for line in stream.read(16384).splitlines()
                              if line.startswith("drm-") and ":" in line)
        except (OSError, UnicodeError):
            continue
        client = fields.get("drm-client-id", "").strip()
        driver = fields.get("drm-driver", "").strip()
        if not client.isdigit() or not driver:
            continue
        for key, raw_value in fields.items():
            value = re.fullmatch(r"\s*(\d+)\s+ns", raw_value)
            if not value:
                continue
            if key == "drm-engine-npu":
                kind = "npu"
            elif key in ("drm-engine-compute", "drm-engine-gfx", "drm-engine-render"):
                kind = "gpu"
            else:
                continue
            device = fields.get("drm-pdev", "").strip()
            index = (kind, driver, device, client, key)
            clients[index] = max(clients.get(index, 0), int(value[1]))
    return identity, ticks, clients


def nodes(dev=Path("/dev"), sysfs=Path("/sys/class")):
    result = []
    for kind, prefix in (("drm", "renderD"), ("accel", "accel")):
        for path in sorted((dev / ("dri" if kind == "drm" else kind)).glob(prefix + "[0-9]*"))[:16]:
            if not path.is_char_device():
                continue
            try:
                driver = (sysfs / kind / path.name / "device/driver").readlink().name
            except OSError:
                driver = "unknown"
            result.append(dict(node=path.name, driver=driver, rw=os.access(path, os.R_OK | os.W_OK)))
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
