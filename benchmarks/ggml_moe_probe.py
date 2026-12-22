# SPDX-License-Identifier: EUPL-1.2
"""Compare the packaged MoE worker with both stock checkpoint policies offline."""
from contextlib import closing
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
import re

ROOT = Path("/usr/libexec/stratotensor-studio")
STATE = Path("/var/lib/stratotensor-studio/.stratotensor-trial")
if __name__ == "__main__":
    import pwd
    if not sys.flags.isolated or pwd.getpwuid(os.geteuid()).pw_name != "stratostudio":
        raise SystemExit("Use runuser -u stratostudio -- /usr/bin/python3 -IB")
    sys.path.insert(0, str(ROOT / "tools"))

import ggml_field as g
import hip_field

ORDER = ("default", "direct", "noCheckpoints")
ROUNDS = (ORDER, ORDER[::-1])
TRIALS = range(4)


class Stock(g.Reference):
    def request(self, suffix, body=None):
        reply = super().request(suffix, body)
        if suffix == "/completion":
            self.decisions = reply["tokens"]
        return reply


def launch(name, state, binary, threads, payload, tile):
    args = (state, g.MOE, threads)
    if name in ("direct", "verify"):
        return g.Direct(*args, target=g.TARGET, binary=binary, digest=None, payload=payload,
                        sampling="verify" if name == "verify" else "graph", audit=(tile, False))
    if name not in ("default", "noCheckpoints"):
        raise ValueError("unknown control")
    return Stock(*args, target=g.TARGET, payload=payload, audit_tile=tile,
                 audit_no_checkpoints=name == "noCheckpoints")


def divergence(expected, actual):
    """One-based position, including an EOS decision or a missing suffix."""
    for i, (a, b) in enumerate(zip(expected, actual), 1):
        if a != b:
            return i
    return None if len(expected) == len(actual) else min(len(expected), len(actual)) + 1


def summarize(rows, proof):
    schedule = [(i, p, w, j) for i, order in enumerate(ROUNDS) for p in order
                for w in g.WORK for j in TRIALS]
    if [(r["round"], r["profile"], r["workload"], r["trial"]) for r in rows] != schedule:
        raise ValueError("incomplete schedule")
    result = {}
    for task in g.WORK:
        base = proof[task]
        metrics = {}
        for profile in ORDER:
            group = [r for r in rows if r["workload"] == task and r["profile"] == profile]
            if any(r[k] != base[k] for r in group for k in ("prompt", "promptTokens", "layers", "tile")):
                raise ValueError("input drift")
            if any(abs(r["modelMiB"] - base["modelMiB"]) > .05 for r in group):
                raise ValueError("placement drift")
            matches = all(r["firstDifference"] is None and r["output"] == base["output"]
                          and r["stop"] == base["stop"] and r["decisions"] == base["decisions"]
                          for r in group)
            summary = dict(matches=matches, distinctOutputs=len({r["output"] for r in group}),
                           differences=sorted({r["firstDifference"] for r in group
                                               if r["firstDifference"] is not None}))
            if matches:
                measured = [r for r in group if r["trial"]]
                summary.update(callMs=median(r["callMs"] for r in measured),
                               decodeTPS=median(r["decodeTPS"] for r in measured),
                               rounds=[median(r["callMs"] for r in measured if r["round"] == i)
                                       for i in range(len(ROUNDS))])
            metrics[profile] = summary
        direct = metrics["direct"]
        for control in ("default", "noCheckpoints"):
            stock = metrics[control]
            if direct["matches"] and stock["matches"]:
                stock["directRateRatio"] = stock["callMs"] / direct["callMs"]
                stock["directWinsBothOrders"] = all(x < y for x, y in zip(direct["rounds"], stock["rounds"]))
        result[task] = metrics
    return result


def compare(report, state, binary, payload):
    prompts, outputs = {}, {}
    tile = report["tile"]
    for i, order in [(-1, ("verify",)), *enumerate(ROUNDS)]:
        for profile in order:
            report["stage"] = profile + "-load"
            print("Qwen4", tile, i, profile, file=sys.stderr, flush=True)
            start = time.perf_counter()
            with closing(launch(profile, state, binary, report["threads"], payload, tile)) as worker:
                if worker.layers != 41 or not math.isfinite(worker.buffer_mib) or worker.buffer_mib <= 0:
                    raise g.HipBenchmarkError("placement")
                elapsed = (time.perf_counter()-start)*1000
                if not 0 <= worker.verify_ms <= elapsed:
                    raise ValueError("invalid model verification time")
                report["startup"].append(dict(round=i, profile=profile, loadAndVerifyMs=elapsed,
                                              verifyMs=worker.verify_ms))
                for task in g.WORK:
                    report["stage"] = profile + "-" + task
                    budget = g.benchmark_cases.task(task, None)[1]
                    for trial in (range(1) if i < 0 else TRIALS):
                        if profile in ("verify", "direct"):
                            ids, row = g.direct(worker, task)
                            decisions = worker.audit_ids[1]
                            if row["vectorDispatched"] or row["prefillBlocks"] != (len(ids)+tile-1)//tile:
                                raise ValueError("direct path drift")
                        else:
                            row = g.reference(worker, prompts[task], budget)
                            decisions = worker.decisions
                        row.update(profile=profile, workload=task, trial=trial, round=i,
                                   layers=worker.layers, modelMiB=worker.buffer_mib, tile=tile)
                        if i < 0:
                            prompts[task], outputs[task] = ids, decisions
                            report["proof"][task] = row
                        else:
                            row["firstDifference"] = divergence(outputs[task], decisions)
                            report["rows"].append(row)
    report["stage"] = "comparison"
    metrics = summarize(report["rows"], report["proof"])
    report["observed"] = metrics
    report["matchedOnEveryTask"] = [p for p in ORDER if all(m[p]["matches"] for m in metrics.values())]
    # Preserve the default control even when checkpoint-free generation agrees.
    report["alignedMatch"] = all(p in report["matchedOnEveryTask"] for p in ("direct","noCheckpoints"))
    report["alignedWinsBothOrders"] = report["alignedMatch"] and all(
        m["noCheckpoints"]["directWinsBothOrders"] for m in metrics.values())
    report["status"] = "matched" if len(report["matchedOnEveryTask"]) == len(ORDER) else "partial"
    report.pop("stage")


def run(tile, root=ROOT, state=STATE):
    threads = min(8, hip_field.cpu_limit())
    report = dict(schema="studio-moe-checkpoints-1", utc=datetime.now(timezone.utc).isoformat(),
                  stage="installation", status="incomplete", model=g.MOE, tile=tile, threads=threads,
                  device="hip:gfx1151:0", kv="f16", context=4096, flashRequested=True,
                  rows=[], startup=[], proof={})
    try:
        report["source"] = (root / "COMMIT").read_text().strip()
        if not re.fullmatch("[0-9a-f]{40}", report["source"]) or tile not in (512, 1024):
            raise ValueError("invalid build or tile")
        folders = g.gpu_plugins.discover(root)
        direct = folders[("ggml", *g.TARGET[:2])]
        if (not g.gpu_plugins.qwen4_capable(direct)
                or folders[("llamacpp", *g.TARGET[:2])] != g.HIP_BINARY.parent):
            raise g.HipBenchmarkError("binary")
        report["stage"] = "weights"
        payload = g.installed_bytes(state, g.MOE)
        report["parts"] = [sha for _, sha, _ in g.LARGE[g.MOE][1]]
        with hip_field.options(False, threads, Path("/etc/sysconfig/stratotensor-studio"), ceiling=40960):
            report["memoryPolicy"] = g.device_memory.worker_policy(state, True)
            compare(report, state, direct / "strato-ggml", payload)
    except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError, subprocess.SubprocessError) as exc:
        report["error"] = str(exc) if isinstance(exc, g.HipBenchmarkError) else type(exc).__name__
    return report


if __name__ == "__main__":
    import studio_bundled
    if not hasattr(studio_bundled, "audit_options"):
        raise SystemExit("Use the pinned 07e4ee8 script for Early.62")
    if sys.argv[1:] not in ([], ["512"], ["1024"]):
        raise SystemExit("Optional tile: 512 or 1024")
    os.umask(0o077)
    data = run(int(sys.argv[1]) if len(sys.argv) > 1 else 512)
    print(json.dumps(data, allow_nan=False, indent=2))
    raise SystemExit(2 if data["status"] == "incomplete" else 0)
