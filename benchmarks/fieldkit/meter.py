# SPDX-License-Identifier: EUPL-1.2
"""Private per-run channel for aggregate lemond.service engine time."""
import os
from pathlib import Path
import pwd
import socket
import struct
import sys

# Sequence numbers prevent a timed-out reply becoming the next measurement.
REQUEST = struct.Struct("!Q")
REPLY = struct.Struct("!QQQ")


# Only fixed categories cross UIDs. Keep names, paths, values and counts private.
FLAGS = ("cgroup-missing", "cgroup-unreadable", "cgroup-empty", "cgroup-limit",
         "other-user", "service-user", "proc-denied", "proc-unreadable", "fd-unreadable",
         "drm-present", "drm-unidentified", "amd-gpu", "amd-xdna", "other-driver",
         "engine-field", "cycles-field", "unknown-unit", "unknown-engine",
         "gpu-time", "gpu-cycles", "npu-time", "flm-process", "comm-unavailable",
         "link-denied", "accel-open", "accel-no-drm", "render-open", "render-no-drm",
         "kfd-open", "kfd-no-drm", "drm-no-engine")
DETAIL = struct.Struct("!QQQI")


def serve(channel, read, *, diagnose=False):
    # A new generation on ANY client change or regression, including loss
    # of access. Never disclose fd numbers, PIDs, cgroup members or DRM IDs.
    generation, previous = 1, {}
    while True:
        packet = channel.recv(REQUEST.size + 1)
        if len(packet) != REQUEST.size:
            return
        seq, = REQUEST.unpack(packet)
        flags = set()
        sample = read(diagnostics=flags) if diagnose else read()
        mask = sum(1 << i for i, key in enumerate(FLAGS) if key in flags)
        if sample.keys() != previous.keys() or any(v < previous[k] for k, v in sample.items()):
            generation += 1
        previous = sample
        channel.sendall(DETAIL.pack(seq, generation if sample else 0, sum(sample.values()), mask))


class ServiceMeter:
    def __init__(self, fd):
        self.channel = socket.socket(fileno=fd)
        self.channel.set_inheritable(False)
        self.channel.settimeout(3)
        self.flags = set()
        self.sequence = int.from_bytes(os.urandom(7), "big")

    def snapshot(self):
        try:
            self.sequence += 1
            self.channel.sendall(REQUEST.pack(self.sequence))
            data = self.channel.recv(DETAIL.size + 1)
            seq, generation, ticks, mask = DETAIL.unpack(data)
            if seq != self.sequence or mask >> len(FLAGS):
                raise ValueError("out of order")
            self.flags.update(key for i, key in enumerate(FLAGS) if mask & (1 << i))
            return {generation: ticks} if generation else {}
        except (OSError, ValueError, struct.error):
            self.flags.add("meter-disconnected")
            self.channel.close()
            return {}


if __name__ == "__main__":
    if not sys.flags.isolated or not os.getuid() or pwd.getpwuid(os.getuid()).pw_name != "lemonade":
        raise SystemExit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    from lemonade_worker import service_counters
    with socket.socket(fileno=0) as sock:
        serve(sock, service_counters, diagnose=True)
