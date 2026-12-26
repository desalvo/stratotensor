#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Collect scoped native CPU and optional GPU evidence from a pinned, trusted checkout."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
GPUS = {"gfx1151": "hip", "sm_86": "cuda", "sm_89": "cuda", "sm_120": "cuda"}
UNSUPPORTED = ("metal", "vulkan")
TYPES = (0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14)
MIB = 1024**2


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def command(root, *args, timeout=180):
    # Do not publish compiler logs, model paths or raw responses in reports.
    return subprocess.run(args, cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=timeout, check=True).stdout


def snapshot(folder, commit, *, gpu, model):
    check(re.fullmatch("[0-9a-f]{40}", commit), "expected a full source SHA")
    head = command(ROOT, "git", "--no-replace-objects", "rev-parse", "HEAD").decode().strip()
    check(head == commit, "candidate differs from HEAD")
    files = ["benchmarks/rc_hardware.py", "src/kernel_bench.cpp", "src/packed_bench.cpp", "include"]
    if gpu:
        files += ["src/hip_matrix.hip", "src/hip_bench.cpp", "tools/device_memory.py"]
    if model:
        files += ["tools", "benchmarks/qualify_hip.py", "src/decode_model.cpp", "rust/strato-model"]
    blob = command(ROOT, "git", "--no-replace-objects", "archive", "--format=tar", commit, "--", *files)
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:") as archive:
        for entry in archive:
            path = folder / entry.name
            check(path.resolve().is_relative_to(folder), "invalid source path")
            if entry.isdir():
                continue
            check(entry.isfile(), "unsupported source entry")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as target:
                shutil.copyfileobj(archive.extractfile(entry), target)
    check(digest(folder / files[0]) == digest(Path(__file__)), "collector differs from candidate")


def real(value):
    return type(value) in (float, int) and math.isfinite(value)


def integer(value, low=1):
    return type(value) is int and value >= low


def positive(row, *fields):
    check(all(real(row.get(k)) and row[k] > 0 for k in fields), "invalid or absent timing")


def rows(raw):
    data = [json.loads(line) for line in raw.splitlines()]
    check(data and all(isinstance(r, dict) for r in data), "empty or malformed measurements")
    for row in data:
        check(real(row.get("checksum")) and real(row.get("max_abs_error"))
              and row["max_abs_error"] >= 0, "missing or nonfinite numerical evidence")
    return data


def cpu_checks(kernel, packed, machine):
    native = rows(kernel)
    names = [r["kernel"] for r in native]
    check(len(set(names)) == len(names) and names[0] == "scalar"
          and set(names) <= {"scalar", "avx2", "avx512", "neon"}, "kernel coverage mismatch")
    if machine in ("aarch64", "arm64"):
        check(set(names) == {"scalar", "neon"}, "missing ARM NEON or unexpected x86 result")
    if machine in ("x86_64", "amd64"):
        check("neon" not in names, "unexpected NEON on x86")
    # The C++ probes already check per-output relative error. The report
    # additionally enforces an absolute ceiling for these fixed CPU inputs.
    for row in native:
        check(row["max_abs_error"] <= 1e-5, "invalid Q4 parity")
        positive(row, "p50_ms", "p95_ms")
        check((row["rows"], row["cols"]) == (512, 1025) and row["p95_ms"] >= row["p50_ms"]
              and math.isclose(native[0]["checksum"], row["checksum"], rel_tol=1e-4, abs_tol=1e-4),
              "CPU workload or checksum mismatch")
    if "avx2" not in names:
        check(json.loads(packed) == {"classification": "synthetic-candidate", "avx2_supported": False},
              "inconsistent SIMD detection")
        return {"q4": native, "packedAVX2": {"status": "unsupported"}}
    optimized = rows(packed)
    check([r["ggml_type"] for r in optimized] == [2, 8, 12, 13, 14], "missing packed type")
    for row in optimized:
        check(row["max_abs_error"] <= 1e-5, "invalid packed parity")
        check(row["classification"] == "synthetic-candidate" and
              (row["rows"], row["cols"], row["trials"], row["repetitions_per_trial"]) == (768, 1536, 5, 8),
              "wrong packed workload")
        positive(row, "scalar_median_seconds", "avx2_median_seconds")
    return {"q4": native, "packedAVX2": {"status": "passed", "cases": optimized}}


def compile_cpu(root, name, output):
    command(root, "c++", "-std=c++20", "-pthread", "-O3", "-ffp-contract=off", "-Iinclude",
            f"src/{name}.cpp", "-o", output, timeout=600)


def cpu(root):
    compile_cpu(root, "kernel_bench", "kernel")
    compile_cpu(root, "packed_bench", "packed")
    info = cpu_checks(command(root, "./kernel"), command(root, "./packed"), platform.machine().lower())
    return dict(info, status="passed", scope="synthetic-native-kernels",
                binarySHA256={n: digest(root/n) for n in ("kernel", "packed")})


def projections(raw, target, device, budget):
    api = GPUS[target]
    head, sep, body = raw.partition(b"\n")
    info = json.loads(head)
    check(sep and info["classification"] == f"physical-{api}-projector-candidate"
          and info["architecture"] == target and integer(info["device"], 0) and info["device"] == device,
          "unexpected accelerator identity")
    fields = ("device_budget_bytes", "device_total_bytes", "device_free_bytes_at_start",
              "workspace_bytes", "runtime_version", "driver_version")
    check(all(integer(info[k]) for k in fields) and info["device_budget_bytes"] == budget*MIB
          and info["device_free_bytes_at_start"] <= info["device_total_bytes"], "inconsistent GPU accounting")
    cases = rows(body)
    check(tuple(r["ggml_type"] for r in cases) == TYPES, "incomplete projection matrix")
    for row in cases:
        check(row["classification"] == f"physical-{api}-synthetic-projection" and row["equal"] is True
              and (row["rows"], row["cols"], row["repetitions"]) == (97, 768, 8)
              and integer(row["device_weight_payload_bytes"])
              and row["device_weight_payload_bytes"] + info["workspace_bytes"] <= budget*MIB,
              "projection parity or allocation failure")
        positive(row, "upload_seconds", "cpu_scalar_median_seconds", f"{api}_transfer_inclusive_median_seconds")
    return dict(status="passed", scope="synthetic-projections-and-budget-rejection", device=info, cases=cases)


def gpu_build(root, target, decoder):
    api = GPUS[target]
    flags = ["-std=c++20", "-O3", "-Iinclude", "-DSTRATO_HAS_"+api.upper()]
    if api == "cuda":
        compiler = "nvcc"
        flags += ["-DSTRATO_CUDA_SM_"+target[3:]]
        shutil.copyfile(root/"src/hip_matrix.hip", root/"matrix.cu")
        command(root, compiler, *flags, "-arch="+target, "--fmad=false", "-c", "matrix.cu",
                "-o", "matrix.o", timeout=600)
    else:
        compiler = "hipcc"
        command(root, compiler, *flags, "--offload-arch="+target, "-ffp-contract=off",
                "-c", "src/hip_matrix.hip", "-o", "matrix.o", timeout=600)
    targets = {"bench": "hip_bench"}
    if decoder:
        targets["decoder"] = "decode_model"
    for output, name in targets.items():
        command(root, "c++", *flags, "-ffp-contract=off", "-pthread", "-c", f"src/{name}.cpp",
                "-o", "main.o", timeout=600)
        link = ["-Xcompiler", "-pthread"] if api == "cuda" else ["-pthread"]
        command(root, compiler, "main.o", "matrix.o", *link, "-o", output)


def measure_model(root, args, gpu=False):
    from qualify_hip import CASES, ResidentModel
    api = GPUS.get(args.target)
    options = dict(gpu_target=(api, args.target, args.device)) if gpu else {}
    decoder = root/("decoder" if gpu else "cpu-decoder")
    with ResidentModel(args.model, args.sha256, root/"rust-target/release", decoder, context=128,
                       packed=True, timeout=600, **options) as engine:
        ready = engine.worker.ready_info
        backend = ready["backend"]
        if gpu:
            check(backend == api+"-ggml-hybrid-reference" and ready[api+"_architecture"] == args.target
                  and ready[api+"_device"] == args.device and 0 < ready["device_budget_bytes"] <= args.budget_mib*MIB,
                  "unverified placement")
        else:
            check(backend == "cpu-ggml-packed-reference" and ready["packed_kernel"] == "scalar",
                  "unexpected CPU fallback backend")
        cases = []
        for operation, prompt, n in CASES:
            result = engine.generate(operation, prompt, n)
            events = []
            terminal = engine.stream(operation, prompt, n, events.append, threading.Event())
            ids = result["tokens"]
            check(ids and [x["token_id"] for x in events] == ids and events[-1]["text"] == result["text"]
                  and terminal["finish_reason"] == result["finish_reason"], "stream mismatch")
            positive(result, "first_token_seconds", "prefill_and_generate_seconds")
            if len(ids) > 1:
                positive(result, "decode_seconds")
            first, decode = result["first_token_seconds"], result["decode_seconds"]
            count = result.get("gpu_projections", 0)
            check(integer(count, 0) and (count > 0) == gpu, "missing per-request placement evidence")
            check(real(decode) and decode >= 0 and math.isclose(first+decode, result["prefill_and_generate_seconds"],
                  rel_tol=1e-4, abs_tol=1e-6), "inconsistent phase timing")
            cases.append(dict(operation=operation, inputs=result["prompt_token_ids"], ids=ids,
                              finish=result["finish_reason"], textSHA256=hashlib.sha256(result["text"].encode()).hexdigest(),
                              firstSeconds=first, decodeSeconds=decode, projections=count))
        operation, prompt, n = CASES[0]
        events = []
        cancel = threading.Event()
        def stop(event):
            events.append(event)
            cancel.set()
        terminal = engine.stream(operation, prompt, n, stop, cancel)
        replay = engine.generate(operation, prompt, n)
        check(terminal["finish_reason"] == "cancelled" and len(events) == 1
              and events[0]["token_id"] == cases[0]["ids"][0] and replay["tokens"] == cases[0]["ids"]
              and engine.alive, "cancellation or replay failed")
        return dict(backend=backend, cases=cases, cancelledAndReused=True, decoderSHA256=digest(decoder),
                    budgetBytes=ready["device_budget_bytes"], deviceWeights=ready["device_weight_payload_bytes"],
                    deviceWorkspace=ready["device_workspace_bytes"])


def parity(left, right):
    for side in (left, right):
        check([c["operation"] for c in side] == ["encode", "chatml"], "missing prompt")
    for a, b in zip(left, right):
        check(a["inputs"] and a["ids"] and all(a[k] == b[k] for k in ("inputs", "ids", "finish", "textSHA256")),
              "CPU and GPU output mismatch")


def collect(root, args, report):
    snapshot(root, args.commit, gpu=args.target in GPUS, model=bool(args.model))
    report["commit"] = args.commit
    report["cpu"] = cpu(root)
    if args.target in UNSUPPORTED:
        return False
    sys.path[:0] = [str(root/"tools"), str(root/"benchmarks")]
    if args.target in GPUS:
        if platform.system() != "Linux":
            report[args.target] = dict(status="unsupported", reason="Linux required")
            return False
        from device_memory import probe
        if os.environ.get("HSA_OVERRIDE_GFX_VERSION"):
            raise ValueError("device architecture overrides refused")
        gpu_build(root, args.target, bool(args.model))
        cap = int(os.environ.get("STRATO_GPU_MAX_MIB", "0")) or args.budget_mib
        os.environ["STRATO_GPU_MAX_MIB"] = str(min(args.budget_mib, cap))
        available = probe(root/"bench", args.device, arch=args.target)
        limit = available["budgetMiB"]
        check(integer(limit) and limit <= min(args.budget_mib, cap), "unexpected admission budget")
        raw = command(root, "./bench", str(args.device), str(limit))
        result = projections(raw, args.target, args.device, limit)
        result.update(binarySHA256=digest(root/"bench"), admission=available)
        report[args.target] = result
    if args.model:
        compile_cpu(root, "decode_model", "cpu-decoder")
        command(root, "cargo", "build", "--release", "--bins", "--offline", "--locked",
                "--manifest-path", "rust/strato-model/Cargo.toml", "--target-dir", "rust-target", timeout=600)
        reference = measure_model(root, args)
        info = dict(sha256=args.sha256, cpu=reference, scope="resident-two-prompt-smoke")
        if args.target in GPUS:
            candidate = measure_model(root, args, gpu=True)
            parity(reference["cases"], candidate["cases"])
            info.update(gpu=candidate, exactParity=True)
        report["model"] = dict(info, status="passed")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--target", choices=("cpu", *GPUS, *UNSUPPORTED), default="cpu")
    parser.add_argument("--device", type=int)
    parser.add_argument("--budget-mib", type=int)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.target in GPUS:
        if not (integer(args.device, 0) and args.device <= 255 and integer(args.budget_mib)
                and args.budget_mib <= 1048576):
            parser.error("GPU collection needs --device 0..255 and --budget-mib 1..1048576")
    elif args.device is not None or args.budget_mib is not None:
        parser.error("device options require a supported GPU")
    if bool(args.model) != (args.sha256 is not None) or args.model and not re.fullmatch("[0-9a-f]{64}", args.sha256):
        parser.error("supply both --model and a lowercase --sha256")
    report = dict(schema="strato-hardware-v1", target=args.target, system=platform.system(),
                  machine=platform.machine(), at=datetime.now(timezone.utc).isoformat(),
                  **{k: dict(status="skipped") for k in ("cpu", *GPUS, "model")},
                  **{k: dict(status="unsupported") for k in UNSUPPORTED})
    try:
        with tempfile.TemporaryDirectory(prefix="strato-native-") as work:
            complete = collect(Path(work).resolve(), args, report)
        report["status"] = "passed" if complete else "unsupported"
        code = 0 if complete else 2
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = type(exc).__name__
        if isinstance(exc, subprocess.CalledProcessError):
            report["command"] = Path(exc.cmd[0]).name
            report["exit"] = exc.returncode
        code = 1
    print(json.dumps(report, allow_nan=False, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
