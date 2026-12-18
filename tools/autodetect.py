# SPDX-License-Identifier: EUPL-1.2
"""Bounded host discovery and local validation of optional accelerator builds."""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

from activity import nodes


def read(path):
    try:
        with path.open(errors="replace") as stream:
            return stream.read(65536)
    except OSError:
        return ""


def command(path, *args):
    if not path:
        return ""
    try:
        return subprocess.check_output([path, *args], text=True, timeout=8,
                                       stderr=subprocess.DEVNULL)[:524288]
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return ""


def identify(machine, cpu, agents, nvidia, visible, kfd=()):
    cpu = " ".join(cpu.split())[:128] or machine
    report = dict(machine=machine, cpu=cpu, gpus=[], npus=[], candidates=[])
    if "7940HS" in cpu.upper():
        report["platform"] = "Phoenix"
    elif "MAX" in cpu.upper() and "RYZEN AI" in cpu.upper():
        report["platform"] = "Ryzen AI Max"
    for item in visible:
        if item["node"].startswith("accel"):
            driver = item["driver"]
            label = {"amdxdna": "AMD XDNA", "intel_vpu": "Intel NPU", "ivpu": "Intel NPU",
                     "rocket": "Rockchip NPU"}.get(driver, "Accelerator")
            status = "visible" if item["rw"] else "restricted"
            report["npus"].append(f"{label} {item['node']} · {status}, no dispatch")
    amd = re.findall(r"^\s*Name:\s+(gfx[0-9a-f]+)\b", agents, flags=re.M)
    for idx, arch in enumerate(amd or kfd):
        label = {"gfx1103": "Radeon 780M" if "7940HS" in cpu.upper() else "AMD Phoenix",
                 "gfx1151": "AMD Strix Halo"}.get(arch, "AMD GPU")
        report["gpus"].append(f"{label} · {arch}")
        if arch in ("gfx1151", "gfx1103") and machine == "x86_64":
            report["candidates"].append(("hip", arch, idx))
    for line in nvidia.splitlines():
        bits = [x.strip() for x in line.split(",")]
        if len(bits) != 3 or not bits[0].isdigit():
            continue
        idx, name, cap = bits
        report["gpus"].append(f"{name[:80]} · compute {cap}")
        if machine in ("aarch64", "arm64") and "GB10" in name and cap == "12.1":
            report["platform"] = "GB10 / DGX Spark class"
            report["candidates"].append(("cuda", "sm_121", int(idx)))
    return report


def detect():
    cpu = re.search(r"^model name\s*:\s*(.+)", read(Path("/proc/cpuinfo")), re.M)
    cpu = cpu[1] if cpu else read(Path("/proc/device-tree/model")).strip("\0") or platform.processor()
    sdk = Path(os.environ.get("ROCM_PATH", "/opt/rocm"))
    rocminfo = shutil.which("rocminfo") or sdk / "bin/rocminfo"
    kfd = []
    for path in sorted(Path("/sys/class/kfd/kfd/topology/nodes").glob("*/properties"))[:64]:
        match = re.search(r"^gfx_target_version\s+(\d+)", read(path), re.M)
        if match and int(match[1]):
            v = int(match[1])
            kfd.append(f"gfx{v//10000}{v//100%100}{v%100:x}")
    nvidia = command(shutil.which("nvidia-smi"), "--query-gpu=index,name,compute_cap",
                     "--format=csv,noheader,nounits")
    return identify(platform.machine(), cpu, command(rocminfo), nvidia, nodes(), kfd)


def compile_device(root, cache, api, arch):
    source = root / "native"
    if (api, arch) not in (("cuda", "sm_121"), ("hip", "gfx1103"), ("hip", "gfx1151")):
        raise ValueError("Unknown device architecture")
    if api == "hip":
        if not os.access("/dev/kfd", os.R_OK | os.W_OK) or not any(
                n["node"].startswith("render") and n["rw"] for n in nodes()):
            raise ValueError("HIP requires access to /dev/kfd and a render node")
        sdk = Path(os.environ.get("ROCM_PATH", "/opt/rocm"))
        compiler = sdk / "bin/hipcc"
        flags = ["--offload-arch="+arch, "-ffp-contract=off", "-DSTRATO_HAS_HIP"]
        if arch == "gfx1103":
            flags.append("-DSTRATO_PHOENIX")
        extension = "hip"
    else:
        sdk = Path(os.environ.get("CUDA_HOME", "/usr/local/cuda"))
        compiler = sdk / "bin/nvcc"
        flags = ["-arch=sm_121", "--fmad=false", "-DSTRATO_HAS_CUDA"]
        extension = "cu"
    if not compiler.is_absolute() or not compiler.is_file():
        raise ValueError(f"{api} SDK compiler unavailable")
    commit = (root / "COMMIT").read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid trial revision")
    destination = cache / f"{commit}-{arch}"
    if destination.is_dir() and not destination.is_symlink():
        return destination
    with tempfile.TemporaryDirectory(dir=cache) as work:
        tmp = Path(work)
        def run(*cmd):
            subprocess.run(cmd, check=True, stdout=sys.stderr, timeout=300, cwd=tmp)
        matrix = tmp / ("matrix." + extension)
        shutil.copyfile(source / "src/hip_matrix.hip", matrix)
        common = ["-std=c++20", "-O3", "-I"+str(source / "include")]
        run(compiler, *common, *flags, "-c", matrix, "-o", "matrix.o")
        built = tmp / "ready"
        built.mkdir()
        for main, name in (("hip_bench", "bench"), ("decode_model", "decoder")):
            run("g++", *common, *(f for f in flags if f.startswith("-D")), "-pthread",
                "-c", source / ("src/"+main+".cpp"), "-o", "main.o")
            run(compiler, *flags[:1], "main.o", "matrix.o", "-Xlinker", "-rpath",
                "-Xlinker", str(sdk / "lib"), "-Xlinker", "-lpthread", "-o", built / name)
        built.rename(destination)
    return destination


def choose(cpu, trials):
    # Compare identical token sequences. Avoid changing backend for measurement noise.
    eligible = [(seconds, target) for target, seconds in trials if 0 < seconds < 0.95 * cpu]
    return min(eligible)[1] if eligible else None


def select(root, cache, report, requested, factory):
    if requested == "cpu":
        return None, "CPU selected explicitly"
    targets = [tuple(t) for t in report["candidates"] if requested in ("auto", t[0])]
    if not targets:
        if requested != "auto":
            raise ValueError(f"No supported {requested} device detected. Check permissions and runtime.")
        return None, "Auto · CPU · no supported GPU runtime detected"
    def profile(target, expected=None):
        samples = []
        with factory(target) as engine:
            for i in range(4):
                start = time.perf_counter()
                result = engine.generate("encode", b"The capital of Italy is", 8)
                seconds = time.perf_counter() - start
                if expected is None:
                    expected = result["tokens"]
                if result["tokens"] != expected:
                    raise ValueError("Probe generated different token IDs")
                if i:
                    samples.append(seconds)
        return expected, statistics.median(samples)
    reference, cpu = profile(None)
    trials = []
    log = [f"CPU {cpu*1000:.1f} ms"]
    for api, arch, ordinal in targets[:8]:
        try:
            folder = compile_device(root, cache, api, arch)
            check = subprocess.run([folder/"bench", str(ordinal), "512"], stdout=subprocess.PIPE,
                                   check=True, text=True, timeout=180)
            data = [json.loads(row) for row in check.stdout.splitlines()]
            if (len(data) != 12 or data[0]["architecture"] != arch or data[0]["device"] != ordinal
                    or any(row.get("equal") is not True for row in data[1:])
                    or {row.get("ggml_type") for row in data[1:]} != {0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14}):
                raise ValueError("GPU projection test mismatch")
            target = (api, arch, ordinal, folder/"decoder")
            _, elapsed = profile(target, reference)
            trials.append((target, elapsed))
            log.append(f"{arch} #{ordinal} {elapsed*1000:.1f} ms")
        except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"{api} {arch} #{ordinal} rejected: {error}", file=sys.stderr)
            log.append(f"{arch} #{ordinal} rejected")
    if requested != "auto" and not trials:
        raise RuntimeError("No accelerator passed the projection and token checks")
    winner = choose(cpu, trials) if requested == "auto" else min(trials, key=lambda x:x[1])[0]
    return winner, requested+" · startup probe · "+" · ".join(log)
