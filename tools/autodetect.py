# SPDX-License-Identifier: EUPL-1.2
"""Bounded host discovery and local validation of optional accelerator builds."""
import errno
import hashlib
import stat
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
import gpu_plugins
import device_memory as memory
from chat_messages import pack_messages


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
            label = {"amdxdna": "AMD XDNA", "amdxdna_accel_driver": "AMD XDNA", "intel_vpu": "Intel NPU", "ivpu": "Intel NPU",
                     "rocket": "Rockchip NPU"}.get(driver, "Accelerator")
            status = "visible" if item["rw"] else "restricted" if item.get("present",True) else "sysfs only"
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
        if len(bits) != 3 or not re.fullmatch(r"[0-9]{1,3}", bits[0]) or int(bits[0]) > 255:
            continue
        idx, name, cap = bits
        report["gpus"].append(f"{name[:80]} · compute {cap}")
        arch = "sm_" + cap.replace(".", "")
        if machine == "x86_64" and arch in gpu_plugins.ARCHES["cuda"]:
            report["candidates"].append(("cuda", arch, int(idx)))
        if machine in ("aarch64", "arm64") and "GB10" in name and cap == "12.1":
            report["platform"] = "GB10 / DGX Spark class"
            report["candidates"].append(("cuda", "sm_121", int(idx)))
    return report


def probe_node(path):
    info = dict(path=str(path), rw=False)
    try:
        mode = path.lstat()
        info.update(gid=mode.st_gid, mode=oct(stat.S_IMODE(mode.st_mode)))
        if not stat.S_ISCHR(mode.st_mode):
            return dict(info, error="not a character device")
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
        os.close(fd)
        info["rw"] = True
    except OSError as exc:
        info["error"] = errno.errorcode.get(exc.errno, str(exc.errno))
    return info


def hip_access():
    cards = [probe_node(p) for p in sorted(Path("/dev/dri").glob("renderD[0-9]*"))[:64]]
    kfd = probe_node(Path("/dev/kfd"))
    return dict(kfd_rw=kfd["rw"], render_rw=any(c["rw"] for c in cards),
                nodes=[kfd, *cards], uid=os.geteuid(), groups=sorted({os.getegid(), *os.getgroups()}))


def require_hip():
    access = hip_access()
    if access["kfd_rw"] and access["render_rw"]:
        return
    errors = [f"{n['path']} {n['error']} gid={n.get('gid','?')} mode={n.get('mode','?')}"
              for n in access["nodes"] if not n["rw"]]
    if len(access["nodes"]) == 1:
        errors.append("no visible /dev/dri/renderD*")
    raise ValueError(f"HIP uid={access['uid']} groups={access['groups']} " + ", ".join(errors))


def detect():
    cpu = re.search(r"^model name\s*:\s*(.+)", read(Path("/proc/cpuinfo")), re.M)
    cpu = cpu[1] if cpu else read(Path("/proc/device-tree/model")).strip("\0") or platform.processor()
    sdk, hip = hip_sdk()
    rocminfo = (sdk or Path(os.environ.get("ROCM_PATH") or "/opt/rocm")) / "bin/rocminfo"
    if not executable(rocminfo):
        rocminfo = shutil.which("rocminfo")
    kfd = []
    for path in sorted(Path("/sys/class/kfd/kfd/topology/nodes").glob("*/properties"))[:64]:
        match = re.search(r"^gfx_target_version\s+(\d+)", read(path), re.M)
        if match and int(match[1]):
            v = int(match[1])
            kfd.append(f"gfx{v//10000}{v//100%100}{v%100:x}")
    nvidia = command(shutil.which("nvidia-smi"), "--query-gpu=index,name,compute_cap",
                     "--format=csv,noheader,nounits")
    visible = nodes()
    report = identify(platform.machine(), cpu, command(rocminfo), nvidia, visible, kfd)
    if sys.platform.startswith("linux"):
        report["memory"] = dict(**memory.policy(), hostAvailableBytes=memory.available(), cards=memory.cards())
        report["access"] = dict(**hip_access(),
                                hipcc=bool(sdk), hip_sdk=hip,
                                nvcc=executable(Path(os.environ.get("CUDA_HOME", "/usr/local/cuda")) / "bin/nvcc"),
                                gxx=bool(shutil.which("g++")))
    return report


def executable(path):
    try:
        return path.is_absolute() and path.is_file() and os.access(path, os.X_OK)
    except OSError:
        return False


def hip_sdk(opt=Path("/opt"), system=Path("/usr")):
    """Resolve the same SDK for diagnostics, compilation and linking."""
    default = opt / "rocm"
    configured = Path(os.environ.get("ROCM_PATH") or default)
    roots = [configured]
    if configured == default:
        # Never choose between unrelated toolchain releases by sorting versions.
        try:
            roots.extend(sorted(p for p in opt.glob("rocm-*")
                                if re.fullmatch(r"rocm-[0-9]+(?:[.-][0-9]+)*", p.name))[:32])
        except OSError:
            pass
        roots.append(system)
    report = dict(checked=[], root=None, error=None)
    found = {}
    for root in roots:
        compiler = root / "bin/hipcc"
        report["checked"].append(str(compiler))
        if executable(compiler):
            try:
                found.setdefault(compiler.resolve(strict=True), root)
            except (RuntimeError, OSError):
                continue
            if root == configured:
                break
    if len(found) == 1:
        sdk = next(iter(found.values()))
        report["root"] = str(sdk)
        return sdk, report
    if found:
        report["error"] = "multiple HIP compilers, set ROCM_PATH to one SDK"
    else:
        report["error"] = ("hipcc missing or not executable, check ROCM_PATH and matching HIP development packages "
                           "(RPM: dnf provides '*/bin/hipcc')")
    return None, report


def host_command(source, main, flags):
    # EL10 GCC enables FMA at its x86-64-v3 baseline. Intrinsics defined
    # with FMA cannot inline into our target("avx2,no-fma") functions.
    cpu = ["-mno-fma"] if platform.machine() in ("x86_64", "AMD64") else []
    return ["g++", "-std=c++20", "-O3", "-I"+str(source / "include"),
            *cpu, "-ffp-contract=off", *(f for f in flags if f.startswith("-D")),
            "-pthread", "-c", source / ("src/"+main+".cpp"), "-o", "main.o"]


def compile_device(root, cache, api, arch):
    source = root / "native"
    if (api, arch) not in gpu_plugins.TARGETS:
        raise ValueError("Unknown device architecture")
    if api == "hip":
        require_hip()
    packaged = gpu_plugins.discover(root).get(("native", api, arch))
    if packaged:
        return packaged
    # The portable archives retain their SDK build path. An RPM installation
    # never silently rebuilds a plugin that the admin removed.
    if (root / "plugins").is_dir():
        raise ValueError(f"Install stratotensor-plugin-native-{api} for {arch}")
    if api == "hip":
        sdk, report = hip_sdk()
        if sdk is None:
            raise ValueError(report["error"] + " | checked " + ", ".join(report["checked"]))
        compiler = sdk / "bin/hipcc"
        flags = ["--offload-arch="+arch, "-ffp-contract=off", "-DSTRATO_HAS_HIP"]
        if arch == "gfx1103":
            flags.append("-DSTRATO_PHOENIX")
        extension = "hip"
    else:
        sdk = Path(os.environ.get("CUDA_HOME", "/usr/local/cuda"))
        compiler = sdk / "bin/nvcc"
        flags = ["-arch=" + arch, "--fmad=false", "-DSTRATO_HAS_CUDA", "-DSTRATO_CUDA_" + arch.upper()]
        extension = "cu"
    if not executable(compiler):
        raise ValueError(f"{api} SDK compiler unavailable")
    commit = (root / "COMMIT").read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid trial revision")
    suffix = ""
    if api == "hip":
        # Invalidate linked binaries when the SDK symlink or compiler changes.
        identity = (str(sdk.resolve()), str(compiler.resolve()), compiler.stat().st_mtime_ns)
        suffix = "-" + hashlib.sha256(repr(identity).encode()).hexdigest()[:16]
    destination = cache / f"{commit}-{arch}{suffix}"
    if destination.is_dir() and not destination.is_symlink():
        return destination
    if not shutil.which("g++"):
        raise ValueError("g++ unavailable for accelerator build (RPM: install gcc-c++)")
    env = os.environ.copy()
    if api == "hip":
        env["ROCM_PATH"] = str(sdk)
        env["PATH"] = str(sdk / "bin") + os.pathsep + os.environ.get("PATH", os.defpath)
    with tempfile.TemporaryDirectory(dir=cache) as work:
        tmp = Path(work)
        def run(*cmd):
            subprocess.run(cmd, check=True, stdout=sys.stderr, timeout=300, cwd=tmp, env=env)
        matrix = tmp / ("matrix." + extension)
        shutil.copyfile(source / "src/hip_matrix.hip", matrix)
        common = ["-std=c++20", "-O3", "-I"+str(source / "include")]
        run(compiler, *common, *flags, "-c", matrix, "-o", "matrix.o")
        built = tmp / "ready"
        built.mkdir()
        for main, name in (("hip_bench", "bench"), ("decode_model", "decoder")):
            run(*host_command(source, main, flags))
            run(compiler, *flags[:1], "main.o", "matrix.o", "-Xlinker", "-rpath",
                "-Xlinker", str(sdk / ("lib64" if sdk == Path("/usr") and Path("/usr/lib64").is_dir() else "lib")), "-Xlinker", "-lpthread", "-o", built / name)
        built.rename(destination)
    return destination


def choose(cpu, trials):
    # Compare identical token sequences. Avoid changing backend for measurement noise.
    eligible = [(seconds, target) for target, seconds in trials if 0 < seconds < 0.95 * cpu]
    return min(eligible)[1] if eligible else None


# Fixed inputs only. Never benchmark an operator's conversations or documents.
def panel():
    facts = " ".join(f"Station {i} has {i + 17} sensors." for i in range(1, 15))
    chat = pack_messages([{"role": "system", "content": "Answer using the supplied records."},
                          {"role": "user", "content": facts + " How many sensors does station 11 have?"}])
    return (("short", "encode", b"The capital of Italy is"),
            ("unicode", "encode", "Caffè a Roma, thé à Paris. Translate into English:".encode()),
            ("records", "chatml", chat))


def profile(factory, target, reference=None):
    """Compare every generated ID, including warmup, across independent inputs."""
    cases = panel()
    expected = {} if reference is None else reference
    timings = {name: [] for name, _, _ in cases}
    counts = {}
    projections = 0
    with factory(target) as engine:
        for iteration in range(4):
            for name, operation, prompt in cases:
                start = time.perf_counter()
                result = engine.generate(operation, prompt, 8)
                elapsed = time.perf_counter() - start
                signature = (tuple(result["prompt_token_ids"]), tuple(result["tokens"]))
                if not iteration and reference is None:
                    expected[name] = signature
                    counts[name] = tuple(map(len, signature))
                if not all(signature) or signature != expected[name]:
                    raise ValueError(f"{name} probe token mismatch")
                if target is not None:
                    completed = result.get("gpu_projections")
                    if type(completed) is not int or completed <= 0:
                        raise ValueError("Missing GPU execution evidence")
                    projections += completed
                if iteration:
                    timings[name].append(elapsed)
    medians = {k: statistics.median(v) for k, v in timings.items()}
    cost = sum(medians.values())
    if not all(0 < t < float("inf") for t in medians.values()):
        raise ValueError("Invalid probe time")
    stats = dict(median_ms={k: round(v*1000, 3) for k,v in medians.items()},
                 total_ms=round(cost*1000, 3), gpu_projections=projections)
    if counts:
        stats["prompt_output_tokens"] = counts
    return expected, cost, stats


def check_projection(rows, api, arch, ordinal, budget=512):
    if len(rows) != 12 or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid projection output")
    header, *measurements = rows
    if (header.get("classification") != f"physical-{api}-projector-candidate"
            or header.get("architecture") != arch or type(header.get("device")) is not int
            or header["device"] != ordinal or header.get("device_budget_bytes") != budget * 1024**2
            or any(row.get("equal") is not True or type(row.get("ggml_type")) is not int
                   or row.get("classification") != f"physical-{api}-synthetic-projection"
                   for row in measurements)
            or {row["ggml_type"] for row in measurements} != {0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14}):
        raise ValueError("GPU projection test mismatch")


def tune_threads(factory, reference, initial, cost, limit):
    winner = initial
    samples = [f"{initial}t {cost*1000:.1f} ms"]
    for threads in sorted({min(limit,n) for n in (4,8,12,16,32)}-{initial}):
        try:
            _, elapsed, _ = profile(lambda _: factory(None, threads=threads), None, reference)
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            print(f"CPU {threads} threads rejected: {error}", file=sys.stderr)
            continue
        samples.append(f"{threads}t {elapsed*1000:.1f} ms")
        if elapsed < cost:
            winner, cost = threads, elapsed
    return winner, cost, samples


def select(root, cache, report, requested, factory, *, evidence=None, qualified=None, tuning=None):
    targets = [tuple(t) for t in report["candidates"] if requested in ("auto", t[0])]
    if not targets and requested not in ("auto", "cpu"):
        raise ValueError(f"No supported {requested} device detected. Check permissions and runtime.")
    # Keep ordinary CPU-only startup fast. Self-tests also exercise the panel on CPU.
    if not targets and evidence is None:
        return None, ("CPU selected explicitly" if requested == "cpu"
                      else "Auto · CPU · no supported GPU runtime detected")
    reference, cpu, stats = profile(factory, None)
    if evidence is not None:
        evidence.update(cpu=stats, candidates=[], warm_rounds=3, selected="cpu")
    trials = []
    log = [f"CPU {cpu*1000:.1f} ms"]
    if requested == "auto" and targets and tuning is not None:
        best, cpu, samples = tune_threads(factory, reference, tuning["threads"], cpu, tuning["limit"])
        tuning["threads"] = best
        log = ["CPU " + ", ".join(samples), f"CPU winner {best}t"]
    for api, arch, ordinal in targets[:8]:
        entry = dict(api=api, architecture=arch, device=ordinal)
        if evidence is not None:
            evidence["candidates"].append(entry)
        stage = "build"
        try:
            folder = compile_device(root, cache, api, arch)
            stage = "memory"
            entry["memory"] = memory.probe(folder/"bench", ordinal, state=cache, arch=arch)
            limit = entry["memory"]["budgetMiB"]
            stage = "projections"
            check = subprocess.run([folder/"bench", str(ordinal), str(limit)], stdout=subprocess.PIPE,
                                   check=True, text=True, timeout=180)
            check_projection([json.loads(row) for row in check.stdout.splitlines()], api, arch, ordinal, limit)
            entry["verified_formats"] = 11
            stage = "generation"
            target = (api, arch, ordinal, folder/"decoder")
            _, elapsed, stats = profile(factory, target, reference)
            trials.append((target, elapsed))
            if qualified is not None:
                qualified.append(target)
            entry.update(stats, status="passed", reduction_percent=round(100*(1-elapsed/cpu), 2))
            log.append(f"{arch} #{ordinal} {elapsed*1000:.1f} ms")
        except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"{api} {arch} #{ordinal} rejected: {error}", file=sys.stderr)
            entry.update(status="rejected", stage=stage)
            log.append(f"{arch} #{ordinal} rejected ({stage})")
    if requested not in ("auto", "cpu") and not trials:
        raise RuntimeError("No accelerator passed the projection and token checks")
    winner = choose(cpu, trials)
    if requested in ("hip", "cuda"):
        winner = min(trials, key=lambda trial: trial[1])[0]
    if winner and evidence is not None:
        evidence["selected"] = dict(api=winner[0], architecture=winner[1], device=winner[2])
    return winner, requested+" · 3 prompts · sum of medians · "+" · ".join(log)
