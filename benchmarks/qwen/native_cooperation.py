# SPDX-License-Identifier: EUPL-1.2
"""Opt-in local CPU + HIP/CUDA trials on pinned, already installed dense GGUFs."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(Path(__file__).resolve().parent)]
import device_memory
import gpu_plugins
import reference_service as service
from cpu_scaling import summarize
from qwen_catalog import LARGE
from qwen_download import verified_path

TASKS = ("Count from 1 to 100 in English words.", "Conta da uno a cento in italiano, in lettere.")
PLACEMENT = ("device_weight_payload_bytes", "device_workspace_bytes",
             "gpu_cpu_payload_bytes", "gpu_cpu_matrices", "gpu_cpu_keys")


@contextmanager
def options(overrides):
    # This single-user CLI owns the process. Never change service settings.
    saved = {k: os.environ.get(k) for k in overrides}
    try:
        os.environ.update(overrides)
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def setting(count, stride, overlap):
    return dict(STRATO_GPU_CPU_THREADS=str(count), STRATO_GPU_CPU_K_STRIDE=str(stride),
                STRATO_GPU_CPU_OVERLAP=str(int(overlap)))


def sample(engine, task, overlap):
    prompt = service.pack_messages([dict(role="system", content="You are a helpful assistant."),
                                    dict(role="user", content=task)])
    rows, elapsed = [], []
    for _ in range(4):
        before = time.perf_counter()
        row = engine.generate("chatml", prompt, 32)
        elapsed.append(time.perf_counter() - before)
        if (row["finish_reason"] != "length" or len(row["tokens"]) != 32
                or row["prompt_token_ids"] != (rows or [row])[0]["prompt_token_ids"]
                or row["gpu_projections"] <= 0 or (not overlap and row["gpu_cpu_overlap"])):
            raise ValueError("inconsistent native GPU trial")
        rows.append(row)
    report = summarize(rows)
    identity = [rows[0]["prompt_token_ids"], report.pop("tokens")]
    report.update(idsSha256=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
                  medianWallSeconds=median(elapsed[1:]),
                  minFused=min(r.get("gpu_fused",0) for r in rows),
                  minPaired=min(r.get("gpu_paired",0) for r in rows),
                  minPrefillFused=min(r.get("gpu_prefill_fused",0) for r in rows),
                  minPairedPrefill=min(r.get("gpu_paired_prefill",0) for r in rows),
                  maxPairedPrefill=max(r.get("gpu_paired_prefill",0) for r in rows),
                  minGpuProjections=min(r["gpu_projections"] for r in rows),
                  minDecodeOverlaps=min(r["gpu_cpu_overlap_decode"] for r in rows))
    return report


def decide(arms):
    first, last = arms["original"], arms["replay"]
    if any(arm["device"] != first["device"] for arm in arms.values()):
        return "device-or-budget-changed", None
    if first["placement"] != last["placement"]:
        return "unstable-placement", None
    for a, b in zip(first["samples"], last["samples"], strict=True):
        if a["idsSha256"] != b["idsSha256"]:
            return "unstable-output", None
        for key in ("medianDecodeTps", "medianWallSeconds"):
            if max(a[key], b[key]) > 1.10 * min(a[key], b[key]):
                return "unstable-controls", None
    wins = []
    for name, reference in (("threaded", "original"), ("overlap", "threaded"),
                            ("keys", "original"), ("mixed", "keys")):
        if name not in arms:
            continue
        arm = arms[name]
        if not arm["placement"]["gpu_cpu_matrices"]:
            continue
        overlap = arm["settings"]["STRATO_GPU_CPU_OVERLAP"] == "1"
        if name != "keys" and arm["placement"] != arms[reference]["placement"]:
            continue
        gains = []
        for i, row in enumerate(arm["samples"]):
            if overlap and not row["minDecodeOverlaps"]:
                break
            controls = [a["samples"][i] for a in (first, last, arms[reference])]
            if any(row["idsSha256"] != c["idsSha256"] or
                   row["medianFirstSeconds"] > 1.05 * c["medianFirstSeconds"] or
                   row["medianWallSeconds"] >= c["medianWallSeconds"] or
                   row["medianTotalSeconds"] >= c["medianTotalSeconds"] for c in controls):
                break
            gains.append(row["medianDecodeTps"] / max(c["medianDecodeTps"] for c in controls))
        if len(gains) == len(TASKS) and min(gains) >= 1.05:
            # Rank against the same original, even when an extra matched control was required.
            score = min(row["medianDecodeTps"] / first["samples"][i]["medianDecodeTps"]
                        for i, row in enumerate(arm["samples"]))
            wins.append((score, name))
    if not wins:
        return "keep-original", None
    return "observed-benefit", max(wins)[1]


def run(args):
    threads = min(service.cpu_limit(), args.threads)
    if threads < 2:
        return dict(status="insufficient-cpus", recommendation=None)
    api = next(k for k, arches in gpu_plugins.ARCHES.items() if args.target in arches)
    folder = gpu_plugins.discover(args.root).get(("native", api, args.target))
    if not folder:
        raise ValueError("native plugin missing")
    cap = min(args.budget_mib, device_memory.policy(args.state)["capMiB"] or args.budget_mib)
    model = verified_path(args.state, args.model)
    digest = LARGE[args.model][1][0][1]
    arms = {}

    def measure(name, count=1, stride=0, overlap=False):
        trial = setting(count, stride, overlap)
        with options(dict(trial, STRATO_GPU_MAX_MIB=str(cap), STRATO_HIP_PRECISION="accurate")):
            with service.ResidentModel(model, digest, args.bin_dir, folder / "decoder", context=512,
                                       timeout=600, gpu_target=(api, args.target, args.device),
                                       gpu_state=args.state) as engine:
                info = engine.worker.ready_info
                placement = {k: info[k] for k in PLACEMENT}
                if (info["gpu_cpu_threads"] != count or info["gpu_cpu_key_stride"] != stride or
                        (stride and placement["gpu_cpu_keys"] < 1)):
                    raise ValueError("requested placement unavailable")
                device = {k: info[k] for k in ("packed_kernel", "device_budget_bytes",
                          api + "_device", api + "_driver_version", api + "_runtime_version")}
                samples = [sample(engine, task, overlap) for task in TASKS]
                arms[name] = dict(device=device, placement=placement, settings=trial, samples=samples)

    measure("original")
    if arms["original"]["placement"]["gpu_cpu_matrices"]:
        measure("threaded", threads)
        measure("overlap", threads, overlap=True)
    if args.key_stride:
        measure("keys", threads, args.key_stride)
        measure("mixed", threads, args.key_stride, True)
    measure("replay")
    status, winner = decide(arms)
    return dict(model=args.model, sha256=digest, budgetCapMiB=cap, precision="accurate",
                context=512, tokens=32, warmups=1, repeats=3, arms=arms, status=status,
                winner=winner, recommendation=arms[winner]["settings"] if winner else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "state", "bin-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--model", required=True, choices=service.DENSE_GIB)
    parser.add_argument("--target", required=True, choices=sum(gpu_plugins.ARCHES.values(), ()))
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--budget-mib", type=int, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--key-stride", type=int, default=4)
    args = parser.parse_args()
    if (not 0 <= args.device <= 255 or not 1 <= args.budget_mib <= device_memory.MAX_MIB or
            not 1 <= args.threads <= 8 or not 0 <= args.key_stride <= 64 or
            not all(p.is_absolute() and p.is_dir() for p in (args.root, args.state, args.bin_dir))):
        parser.error("check absolute directories, device, memory ceiling, threads and key stride")
    print(json.dumps(run(args), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
