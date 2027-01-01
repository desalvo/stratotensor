# SPDX-License-Identifier: EUPL-1.2
"""EL10 RC21. Run locally installed weights in isolated, serially scheduled trials."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / sub) for sub in ("tools", "benchmarks", "benchmarks/qwen", "benchmarks/fieldkit")]
import activity
import device_memory
import reference_service

STATE = Path("/var/lib/stratotensor-studio/.stratotensor-trial")
SYSCONFIG = Path("/etc/sysconfig/stratotensor-studio")
PAIRED = ("Qwen3-4B-Q4_K_M", "Qwen4-35B-A3B-Q4_K_M")
KINDS = ("cpu", "gpu", "cpu-gpu", "npu", "gpu-npu", "cpu-gpu-npu")
STATUSES = ("ok", "skipped", "inconclusive", "failed")
CODE = re.compile(r"[A-Za-z0-9._+-]{1,128}")
MAX_RESULT = 256 * 1024


def result(status, reason, **metrics):
    return dict(status=status, reason=reason, metrics=metrics)


def limits(ceiling, state, config=SYSCONFIG):
    # Parse only numeric operator limits. Never source an EnvironmentFile.
    rules = device_memory.policy(state)
    cap, reserve = min(ceiling, rules["capMiB"] or ceiling), rules["reserveMiB"]
    try:
        lines = config.read_text().splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        match = re.fullmatch(r"\s*STRATO_GPU_(MAX|RESERVE)_MIB\s*=\s*(.*?)\s*", line)
        if match:
            raw = match[2]
            if not re.fullmatch(r"[0-9]{1,7}", raw) or int(raw) > device_memory.MAX_MIB:
                raise ValueError("invalid memory policy")
            if match[1] == "MAX":
                cap = min(cap, int(raw) or cap)
            else:
                reserve = max(reserve, int(raw))
    return cap, reserve


def plan(names, ready, self_test, accelerators_only=False):
    if not accelerators_only:
        yield "cpu-kernel", None, None
        if self_test:
            return
        yield "gpu-kernel", None, None
    yield "npu", None, None
    if not accelerators_only:
        for name in names or [None]:
            for kind in KINDS[:3]:
                yield kind, name, None if name in ready else "weights-unavailable"
    paired = [name for name in names if name in PAIRED]
    for name in paired or [None]:
        for kind in ("gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            yield kind, name, None if name in ready else "paired-weights-unavailable"


def cpu_kernel(root):
    binary = root / "bin/x86_64/strato-packed-bench"
    rows = [json.loads(line) for line in subprocess.check_output([binary], timeout=240).splitlines()]
    if len(rows) == 1 and rows[0].get("avx2_supported") is False:
        return result("skipped", "avx2-unavailable")
    if ([row["ggml_type"] for row in rows] != [2, 8, 12, 13, 14] or
            not all(row["trials"] == 5 and row["avx2_median_seconds"] > 0
                    and row["scalar_median_seconds"] > 0 for row in rows)):
        return result("failed", "packed-parity")
    return result("ok", "packed-parity", synthetic=True, projections=rows)


def gpu_kernel(config):
    import gpu_plugins
    folder = gpu_plugins.discover(Path(config["root"])).get(("native", "hip", config["arch"]))
    if not folder:
        return result("skipped", "hip-plugin-unavailable")
    binary = folder / "bench"
    device = config["device"]
    try:
        memory = device_memory.probe(binary, device, state=Path(config["state"]), arch=config["arch"])
    except device_memory.ReserveExhausted:
        return result("skipped", "gpu-memory")
    except subprocess.CalledProcessError:
        return result("skipped", "hip-runtime-or-device")
    if memory["budgetMiB"] < 16:
        return result("skipped", "gpu-memory")
    env = dict(os.environ, STRATO_GPU_CPU_OVERLAP="1", STRATO_GPU_CPU_THREADS=str(config["threads"]),
               STRATO_HIP_PRECISION="accurate", STRATO_HIP_PREFILL_FFN="1", STRATO_HIP_FFN="1", STRATO_HIP_PAIRED="1",
               STRATO_HIP_PAIRED_PREFILL="1", STRATO_HIP_GRAPHS="1", STRATO_HIP_MAPPED_INPUT="1", STRATO_HIP_MAPPED_OUTPUT="1")
    test = subprocess.run([binary, str(device), "16"], capture_output=True, timeout=240, check=True, env=env)
    identity, *rows = [json.loads(line) for line in test.stdout.splitlines()]
    checks = [json.loads(line) for line in test.stderr.splitlines() if line.startswith(b'{"ffn_tests":')
              or line.startswith(b'{"prefill_tests":')]
    if (identity["architecture"] != config["arch"] or identity["device"] != device
            or [r["ggml_type"] for r in rows] != [0, 1, 30, 2, 3, 6, 7, 8, 12, 13, 14]
            or not all(r["equal"] is True for r in rows)):
        return result("failed", "hip-parity")
    return result("ok", "hip-parity", synthetic=True, device=identity, memory=memory,
                  projections=rows, checks=checks)


def worker(kind, config):
    if kind == "cpu-kernel":
        return cpu_kernel(Path(config["root"]))
    if "gpu" in kind:
        import accelerators
        if not accelerators._node_ready(activity.nodes()):
            return result("skipped", "hip-node-or-permissions")
    if kind == "gpu-kernel":
        return gpu_kernel(config)
    if kind in KINDS[:3]:
        import compute
        return compute.run(kind, config)
    import accelerators
    return accelerators.run(kind, config)


def safe_metrics(value):
    # Protocol permits numbers, technical identifiers and digests only.
    if value is None or type(value) in (int, bool):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, str):
        return CODE.fullmatch(value) is not None
    if isinstance(value, list):
        return all(safe_metrics(v) for v in value)
    if isinstance(value, dict):
        return all(CODE.fullmatch(k) and k not in ("text", "messages", "tokens", "prompt", "path")
                   and safe_metrics(v) for k, v in value.items())
    return False


def validated(data):
    row = json.loads(data)
    if (set(row) != {"status", "reason", "metrics"} or row["status"] not in STATUSES
            or not CODE.fullmatch(row["reason"]) or not isinstance(row["metrics"], dict)
            or not safe_metrics(row["metrics"])):
        raise ValueError("invalid worker report")
    return row


class Sensors:
    """Optional host-wide peaks, never proof that a process used a device."""
    def __init__(self, base=Path("/sys/class")):
        self.probes, self.peaks = [], {}
        for glob, unit, maximum in (
            ("drm/card[0-9]*/device/gpu_busy_percent", "gpuBusyPercent", 100),
            ("drm/card[0-9]*/device/mem_busy_percent", "gpuMemoryBusyPercent", 100),
            ("accel/accel[0-9]*/device/npu_busy_percent", "npuBusyPercent", 100),
            ("hwmon/hwmon*/temp1_input", "MilliCelsius", 150000),
            ("hwmon/hwmon*/power1_average", "Microwatts", 2000000000),
        ):
            for path in base.glob(glob):
                key = unit
                if glob.startswith("hwmon"):
                    try:
                        name = (path.parent / "name").read_text().strip()
                    except OSError:
                        continue
                    if name not in ("amdgpu", "k10temp", "amdxdna"):
                        continue
                    key = name + unit
                self.probes.append((path, key, maximum))

    def sample(self):
        for path, key, maximum in self.probes:
            value = device_memory.number(path)
            if value is not None and 0 <= value <= maximum:
                self.peaks[key] = max(value, self.peaks.get(key, 0))


def isolated(kind, config, timeout, sensors):
    # A worker may launch further native processes. Stop its whole group on
    # timeout, interruption or an unexpected exit before removing scratch.
    with tempfile.TemporaryDirectory(prefix="rc21-") as tmp, tempfile.TemporaryFile() as output:
        env = dict(PATH="/usr/bin:/bin", LC_ALL="C.UTF-8", TMPDIR=tmp, HOME=tmp,
                   STRATO_GPU_RESERVE_MIB=str(config["reserve_mib"]),
                   STRATO_GPU_MAX_MIB=str(config["budget_mib"]))
        if config["catalog"]:
            env["STRATO_LOCAL_GGUF_CATALOG"] = config["catalog"]
        rocm = [Path("/opt/rocm"), *sorted(Path("/opt").glob("rocm-7.2.*"), reverse=True)]
        env["LD_LIBRARY_PATH"] = ":".join(str(p / lib) for p in rocm for lib in ("lib", "lib64"))
        deadline = time.monotonic() + timeout
        command = [sys.executable, "-IB", str(Path(__file__).resolve()), "--worker", kind]
        pass_fds = ()
        if "npu" in kind and "STRATO_SERVICE_METER" in os.environ:
            fd = int(os.environ["STRATO_SERVICE_METER"])
            if fd >= 3:
                pass_fds = (fd,)
                env["STRATO_SERVICE_METER"] = str(fd)
        proc = subprocess.Popen(command, pass_fds=pass_fds, start_new_session=True, env=env, cwd=tmp, stdin=subprocess.PIPE,
                                stdout=output, stderr=subprocess.DEVNULL)
        try:
            with proc.stdin:
                proc.stdin.write(json.dumps(config).encode())
            while True:
                sensors.sample()
                left = deadline - time.monotonic()
                if left <= 0:
                    return result("failed", "timeout")
                try:
                    code = proc.wait(timeout=min(0.5, left))
                    break
                except subprocess.TimeoutExpired:
                    continue
            if code or output.tell() > MAX_RESULT:
                return result("failed", "worker-exit")
            output.seek(0)
            return validated(output.read(MAX_RESULT))
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


def finish(report, interrupted):
    counts = {s: sum(r["status"] == s for r in report["results"]) for s in STATUSES}
    if interrupted:
        status, code = "interrupted", 130
    elif counts["failed"]:
        status, code = "failed", 1
    elif counts["ok"] != len(report["results"]) or not counts["ok"]:
        status, code = "partial", 2
    else:
        status, code = "ok", 0
    report.update(status=status, counts=counts, exitCode=code)
    return code


def campaign(args):
    import qwen_download as weights
    models = list(dict.fromkeys(args.model or ()))
    if any(n not in weights.LARGE for n in models):
        raise ValueError("unknown model")
    diagnostic = getattr(args, "diagnose", False)
    sustained = getattr(args,"sustained",False)
    focused = getattr(args, "accelerators_only", False) or diagnostic or sustained
    if focused and any(n not in PAIRED for n in models):
        raise ValueError("unsupported paired model")
    ready = [] if args.self_test else [n for n in weights.LARGE if (not focused or n in PAIRED) and weights.ready(args.state, n)]
    names = models or ready
    threads = min(args.threads, reference_service.cpu_limit())
    cap, reserve = limits(args.budget_mib, args.state) if not args.self_test else (args.budget_mib, 256)
    sha = (ROOT / "COMMIT").read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("missing provenance")
    config = dict(root=str(ROOT), state=str(args.state), threads=threads, repeats=3, queue=True, sustained=sustained,
                  focused=focused, diagnostic=diagnostic, device=0, arch="gfx1151", budget_mib=cap, reserve_mib=reserve, catalog=args.catalog)
    report = dict(schema="stratotensor.fieldkit.v1", commit=sha, selfTest=args.self_test,
                  acceleratorsOnly=focused, diagnostic=diagnostic,
                  startedUtc=datetime.now(timezone.utc).isoformat(), threads=threads,
                  cpuLimit=reference_service.cpu_limit(), hostAvailableBytes=device_memory.available(),
                  budgetMiB=cap, reserveMiB=reserve, architecture=config["arch"], device=0,
                  repeats=20 if sustained else 3, sustained=sustained, results=[])
    if not args.self_test:
        # A functioning socket does not prove that the service was active.
        report["serviceMeter"] = "direct"
        if "STRATO_SERVICE_METER" in os.environ:
            from meter import ServiceMeter
            report["serviceMeter"] = "unavailable"
            try:
                fd = int(os.environ["STRATO_SERVICE_METER"])
                if fd >= 3:
                    link = ServiceMeter(os.dup(fd))
                    with link.channel:
                        link.snapshot()
                        if link.channel.fileno() >= 0:
                            report["serviceMeter"] = "connected"
            except (OSError, ValueError):
                pass
            if report["serviceMeter"] != "connected":
                os.environ.pop("STRATO_SERVICE_METER", None)
        report["nodes"] = [{k: n[k] for k in ("node", "present", "rw")} for n in activity.nodes()
                           if re.fullmatch(r"(renderD|accel)[0-9]+", n["node"])]
    trials = list(plan(names, ready, args.self_test, focused))
    if diagnostic:
        trials = [row for row in trials if row[0] in ("npu", "gpu-npu-draft")]
    if sustained:
        trials = [("npu",None,None)]
        for name in names or [None]:
            reason = None if name in ready else "weights-unavailable"
            if name==PAIRED[1]:
                trials.append(("gpu-paired",name,reason))
            if name==PAIRED[0]:
                trials.append(("gpu",name,reason))
            trials.extend((kind,name,reason) for kind in ("gpu-followup","gpu-npu"))
    interrupted = False
    for index, (kind, name, reason) in enumerate(trials, 1):
        start = time.monotonic()
        sensors = Sensors()
        label = ("Local-" + hashlib.sha256(name.encode()).hexdigest()[:16]
                 if name and name.startswith("Local-") else name)
        print(f"[{index}/{len(trials)}] {kind} {label or ''}", file=sys.stderr, flush=True)
        try:
            row = (result("skipped", reason) if reason else
                   isolated(kind, dict(config, model=name), args.timeout, sensors))
        except KeyboardInterrupt:
            row, interrupted = result("inconclusive", "interrupted"), True
        except (ValueError, KeyError, TypeError, OSError, RecursionError, subprocess.SubprocessError):
            row = result("failed", "worker-protocol")
        row.update(kind=kind, model=label, seconds=round(time.monotonic() - start, 3),
                   hostPeaks=sensors.peaks)
        if sustained and kind=="npu":
            probe=row["metrics"].get("templates",{})
            if (row["status"]=="ok" and row["metrics"].get("npuClient")=="active"
                    and probe.get("verified") and probe.get("selected") and probe.get("templateSha256")):
                config["classification"]={k:probe[k] for k in
                    ("selected","modelSha256","backendSha256","templateSha256")}
        report["results"].append(row)
        print(f"  {row['status']} ({row['reason']})", file=sys.stderr, flush=True)
        if interrupted:
            break
    code = finish(report, interrupted)
    return report, code


def main():
    if os.geteuid() == 0:
        raise SystemExit("Use the installed launcher or an unprivileged user.")
    if sys.argv[1:2] == ["--worker"]:
        print(json.dumps(worker(sys.argv[2], json.load(sys.stdin)), allow_nan=False))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--accelerators-only", action="store_true",
                      help="FLM, independent requests and verified drafting only")
    mode.add_argument("--diagnose", action="store_true",
                      help="DRM visibility, FLM first content, early draft and context on the same GPU turn")
    mode.add_argument("--sustained", action="store_true",
                      help="20 samples per arm, public chats, native HIP tiles and GPU-first FLM scheduling")
    mode.add_argument("--self-test", action="store_true", help="offline packed CPU kernel parity only")
    parser.add_argument("--state", default=STATE, type=Path, help="absolute Studio trial state path")
    parser.add_argument("--catalog", help="absolute path to an optional pinned Local-* manifest")
    parser.add_argument("--model", action="append", help="restrict CPU/GPU models by catalog ID, repeatable")
    parser.add_argument("--threads", type=int, default=8, help="CPU thread ceiling, 1 to 8")
    parser.add_argument("--budget-mib", type=int, default=40960, help="GPU ceiling, further limited by live policy")
    parser.add_argument("--timeout", type=int, default=7200, help="per-trial deadline in seconds")
    args = parser.parse_args()
    if (not args.state.is_absolute() or args.catalog and not Path(args.catalog).is_absolute()
            or not 1 <= args.threads <= 8 or not 1 <= args.budget_mib <= device_memory.MAX_MIB
            or not 1 <= args.timeout <= 86400):
        parser.error("check absolute paths, threads, budget and timeout")
    os.umask(0o077)
    os.environ.pop("STRATO_LOCAL_GGUF_CATALOG", None)
    if args.catalog:
        os.environ["STRATO_LOCAL_GGUF_CATALOG"] = args.catalog
    try:
        report, code = campaign(args)
    except (OSError, ValueError, RuntimeError, LookupError, TypeError):
        report = dict(schema="stratotensor.fieldkit.v1", status="failed", exitCode=1,
                      reason="installation-catalog-or-policy", results=[])
        code = 1
    print(json.dumps(report, indent=2, allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
