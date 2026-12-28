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


def serve(channel, read):
    # A new generation on ANY client change or regression, including loss
    # of access. Never disclose fd numbers, PIDs, cgroup members or DRM IDs.
    generation, previous = 1, {}
    while True:
        packet = channel.recv(REQUEST.size + 1)
        if len(packet) != REQUEST.size:
            return
        seq, = REQUEST.unpack(packet)
        sample = read()
        if sample.keys() != previous.keys() or any(v < previous[k] for k, v in sample.items()):
            generation += 1
        previous = sample
        channel.sendall(REPLY.pack(seq, generation if sample else 0, sum(sample.values())))


class ServiceMeter:
    def __init__(self, fd):
        self.channel = socket.socket(fileno=fd)
        self.channel.set_inheritable(False)
        self.channel.settimeout(3)
        self.sequence = int.from_bytes(os.urandom(7), "big")

    def snapshot(self):
        try:
            self.sequence += 1
            self.channel.sendall(REQUEST.pack(self.sequence))
            data = self.channel.recv(REPLY.size + 1)
            seq, generation, ticks = REPLY.unpack(data)
            if seq != self.sequence:
                raise ValueError("out of order")
            return {generation: ticks} if generation else {}
        except (OSError, ValueError, struct.error):
            self.channel.close()
            return {}


if __name__ == "__main__":
    if not sys.flags.isolated or not os.getuid() or pwd.getpwuid(os.getuid()).pw_name != "lemonade":
        raise SystemExit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    from lemonade_worker import service_counters
    with socket.socket(fileno=0) as sock:
        serve(sock, service_counters)
