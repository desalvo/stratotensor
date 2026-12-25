# SPDX-License-Identifier: EUPL-1.2
"""Synthetic POSIX transport and loopback adapter timings. No models or devices."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / subdir) for subdir in ("tools", "benchmarks")]
from reference_service import Worker, AcceleratorPipe
from test_draft_pipe import DraftPipe, trial, MESSAGES


def summarize(rows):
    return dict(samples=len(rows[0]), legacyMs=median(rows[0]), optimizedMs=median(rows[1]))


def frames(size):
    rows = [[], []]
    child = ("import sys,json\ns=json.dumps({'x':'u'*" + str(size) +
             "})\nfor line in sys.stdin: print(s,flush=True)")
    for k in range(6):
        for i in [k % 2, 1-k % 2]:
            cls = (Worker, AcceleratorPipe)[i]
            worker = cls.__new__(cls)
            worker.process = subprocess.Popen([sys.executable, "-IBc", child], stdin=subprocess.PIPE,
                                              stdout=subprocess.PIPE, bufsize=0)
            try:
                for j in range(12):
                    start = time.perf_counter()
                    obj = worker.read(3, b"ping\n", limit=65536)
                    elapsed = 1000*(time.perf_counter()-start)
                    if obj != {"x":"u"*size}:
                        raise ValueError("unexpected frame")
                    if j >= 2:
                        rows[i].append(elapsed)
            finally:
                worker.close()
    return summarize(rows)


def adapter():
    rows = [[], []]
    fixture = DraftPipe()
    try:
        fixture.setUp()
        def installed(*args, checked_only=False):
            return {} if checked_only and not i else {"lemonade":fixture.provider.path}
        fixture.discover.side_effect = installed
        for k in range(10):
            for i in [k % 2, 1-k % 2]:
                fixture.server.calls.clear()
                start = time.perf_counter()
                result = fixture.provider.complete(trial.HELPER, "lemonade:npu", MESSAGES, 16)
                elapsed = 1000*(time.perf_counter()-start)
                if result["text"] != "candidate" or len(fixture.server.calls) != (3 if i else 5):
                    raise ValueError("invalid synthetic response")
                rows[i].append(elapsed)
    finally:
        fixture.doCleanups()
    return summarize(rows)


if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        raise SystemExit("Run on Linux")
    print(json.dumps(dict(synthetic=True, statistic="median", adapter=adapter(),
                          payloadBytes={size:frames(size) for size in (48,8192,32768)})))
