# SPDX-License-Identifier: EUPL-1.2
"""Offline field trials. One unprivileged process and one resident worker at a time."""
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import tempfile
from types import SimpleNamespace

import cpu_scaling
import device_memory as memory
import gpu_plugins
import local_gguf
import native_cooperation as cooperation
import qwen_download as weights
import reference_service as service
from studio_models import StudioModels


def result(status, reason, **metrics):
    return dict(status=status, reason=reason, metrics=metrics)


def cpu_sample(engine, task):
    prompt = service.pack_messages([dict(role="system", content="You are a helpful assistant."),
                                    dict(role="user", content=task)])
    rows = [engine.generate("chatml", prompt, 32) for _ in range(4)]
    if any(row["finish_reason"] != "length" or len(row["tokens"]) != 32
           or row["prompt_token_ids"] != rows[0]["prompt_token_ids"] for row in rows):
        raise ValueError("inconsistent CPU generation")
    sample = cpu_scaling.summarize(rows)
    identity = [rows[0]["prompt_token_ids"], sample["tokens"]]
    sample["idsSha256"] = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    return sample


def dense_cpu(args):
    model = weights.verified_path(args.state, args.model)
    digest = weights.LARGE[args.model][1][0][1]
    profiles = [1, args.threads, 1] if args.threads > 1 else [1]
    trials = []
    for threads in profiles:
        with service.ResidentModel(model, digest, args.bin_dir, args.bin_dir / "strato-decode",
                                   context=512, timeout=600, kernel="avx2", plan="block",
                                   threads=threads) as engine:
            if engine.worker.ready_info["packed_kernel"] != "avx2":
                raise ValueError("unexpected CPU kernel")
            trials.append(dict(threads=threads, samples=[cpu_sample(engine, t) for t in cooperation.TASKS]))
    reason = "single-thread"
    if len(trials) == 3:
        reason = "observed-benefit"
        for first, candidate, last in zip(*(trial["samples"] for trial in trials), strict=True):
            if len({s["idsSha256"] for s in (first, candidate, last)}) != 1:
                reason = "unstable-output"
                break
            comparison = cpu_scaling.comparison([first, last], candidate, args.threads)
            candidate.update({k: comparison[k] for k in ("decodeRatio", "controlDrift", "latencyRegression")})
            if comparison["controlDrift"] > 0.10:
                reason = "unstable-controls"
            elif not comparison["observedBenefit"] and reason == "observed-benefit":
                reason = "keep-original"
    for trial in trials:
        for sample in trial["samples"]:
            del sample["tokens"]
    return result("inconclusive" if reason.startswith("unstable") else "ok", reason,
                  backend="native-avx2", context=512, generated=32, sha256=digest, trials=trials,
                  observedBenefit=reason == "observed-benefit")


def paired_verdict(arms):
    first, paired, replay = arms
    if any(a["placement"] != first["placement"] for a in arms):
        return "placement-changed"
    if any(a["placement"]["gpu_cpu_matrices"] for a in arms):
        return "mixed-projections"
    if any(len(a["samples"]) != len(cooperation.TASKS) for a in arms):
        return "missing-samples"
    gains = []
    for left, current, right in zip(*(a["samples"] for a in arms), strict=True):
        if not (left["idsSha256"] == current["idsSha256"] == right["idsSha256"]):
            return "token-mismatch"
        if (min(left["minFused"],right["minFused"],current["minPaired"]) < 1
                or left["minPaired"] or right["minPaired"]):
            return "kernel-unconfirmed"
        for key in ("medianDecodeTps","medianWallSeconds"):
            if max(left[key],right[key]) > 1.10*min(left[key],right[key]):
                return "unstable-controls"
        gains.append(all(current["medianDecodeTps"] >= 1.05*c["medianDecodeTps"]
                         and current["medianWallSeconds"] < c["medianWallSeconds"]
                         and current["medianFirstSeconds"] <= 1.05*c["medianFirstSeconds"]
                         for c in (left,right)))
    return "observed-benefit" if all(gains) else "keep-original"


def prefill_verdict(arms, baseline):
    # Decode stays paired in all three workers. Only the prompt kernel changes.
    if len(arms)!=3 or any(len(a["samples"])!=len(cooperation.TASKS) for a in [baseline,*arms]):
        return "missing-samples"
    rows = list(zip(*(a["samples"] for a in [baseline,*arms]),strict=True))
    if any(len({s["idsSha256"] for s in group}) != 1 for group in rows):
        return "token-mismatch"
    if any(a["placement"]!=arms[0]["placement"] for a in arms):
        return "placement-changed"
    if arms[0]["placement"]["gpu_cpu_matrices"]:
        return "mixed-projections"
    if any(not a["paired"] or a["pairedPrefill"] is not (i==1) for i,a in enumerate(arms)):
        return "kernel-unconfirmed"
    gains = []
    for _,left,current,right in rows:
        if (min(current["minPairedPrefill"],current["minPrefillFused"])<1
                or left["maxPairedPrefill"] or right["maxPairedPrefill"]
                or any(min(s["minPaired"],s["minPrefillFused"])<1 for s in (left,current,right))):
            return "kernel-unconfirmed"
        for key in ("medianDecodeTps","medianWallSeconds","medianFirstSeconds"):
            if max(left[key],right[key])>1.10*min(left[key],right[key]):
                return "unstable-controls"
        gains.append(all(current["medianFirstSeconds"]<=.95*c["medianFirstSeconds"]
                         and current["medianWallSeconds"]<c["medianWallSeconds"]
                         and current["medianDecodeTps"]>=.95*c["medianDecodeTps"]
                         for c in (left,right)))
    return "observed-benefit" if all(gains) else "keep-original"


def dense_gpu(args, folder):
    model = weights.verified_path(args.state, args.model)
    digest = weights.LARGE[args.model][1][0][1]
    if getattr(args,"sustained",False) and args.target=="gfx1151":
        import tiles
        return tiles.compare(args,folder,model,digest)

    def measure(fused, paired, prefill=False, tile=False):
        settings = dict(cooperation.setting(1,0,False), STRATO_HIP_PRECISION="accurate",
                        STRATO_HIP_FFN=str(int(fused)), STRATO_HIP_PAIRED=str(int(paired)),
                        STRATO_HIP_GRAPHS="0", STRATO_HIP_PREFILL_FFN=str(int(prefill)),
                        STRATO_HIP_PAIRED_PREFILL=str(int(tile)))
        with cooperation.options(settings), service.ResidentModel(
                model, digest, args.bin_dir, folder / "decoder", context=512,
                timeout=600, gpu_target=("hip",args.target,args.device), gpu_state=args.state) as engine:
            info = engine.worker.ready_info
            return dict(paired=paired, pairedPrefill=tile, placement={k:info[k] for k in (*cooperation.PLACEMENT,"device_budget_bytes")},
                        samples=[cooperation.sample(engine,t,False) for t in cooperation.TASKS])
    # Preserve the non-fused RC17 baseline. Compare only like-for-like
    # fused calls in fresh workers, with identical caps, prompts and IDs.
    baseline = measure(False,False)
    mixed = bool(baseline["placement"]["gpu_cpu_matrices"])
    fields = dict(backend="native-hip",context=512,generated=32,sha256=digest,attentionThreads=1,
                  mixed=mixed,placement=baseline["placement"],samples=baseline["samples"])
    if args.target=="gfx1151" and not mixed:
        arms = [measure(True,flag) for flag in (False,True,False)]
        verdict = paired_verdict(arms)
        if any(a["idsSha256"]!=b["idsSha256"] for a,b in
               zip(baseline["samples"],arms[0]["samples"],strict=True)):
            verdict = "token-mismatch"
        fields["pairedFFN"] = dict(arms=arms, verdict=verdict)
        if verdict=="token-mismatch":
            return result("failed",verdict,**fields)
        tiles = [measure(True,True,True,flag) for flag in (False,True,False)]
        prefill = prefill_verdict(tiles,baseline)
        fields["pairedPrefill"] = dict(arms=tiles,verdict=prefill)
        if prefill=="token-mismatch":
            return result("failed",prefill,**fields)
        for reason in (verdict,prefill):
            if reason not in ("observed-benefit","keep-original"):
                return result("inconclusive",reason,**fields)
    return result("inconclusive" if mixed else "ok","mixed-projections" if mixed else "gpu-projections",**fields)


def dense_mixed(args):
    trial = cooperation.run(args)
    reason = trial["status"]
    if reason == "insufficient-cpus":
        return result("skipped", reason)
    arms = trial["arms"]
    for arm in arms.values():
        arm["mixed"] = bool(arm["placement"]["gpu_cpu_matrices"])
        settings = arm.pop("settings")
        arm.update(threads=int(settings["STRATO_GPU_CPU_THREADS"]), keyStride=int(settings["STRATO_GPU_CPU_K_STRIDE"]),
                   overlap=settings["STRATO_GPU_CPU_OVERLAP"] == "1")
    status = "ok" if reason in ("observed-benefit", "keep-original") else "inconclusive"
    return result(status, reason, backend="native-hip", context=512, generated=32, sha256=trial["sha256"],
                  attentionThreads=1, arms=arms, winner=trial["winner"] or "none",
                  observedBenefit=bool(trial["winner"]))


def llama_summary(run):
    rows = run["sustained"]
    gpu, total = run["gpuLayers"], run["totalLayers"]
    return dict(threads=run["threads"], context=run["layout"]["context"],
                gpuLayers=gpu, totalLayers=total, gpuModelMiB=run["gpuModelMiB"],
                hostExpertMiB=run["hostExpertMiB"], expertCacheMiB=run["expertCacheMiB"],
                mixed=bool(0 < gpu < total or run["hostExpertMiB"]),
                medianDecodeTps=median(s["decodeTokensPerSecond"] for s in rows[1:]),
                medianPromptTps=median(s["promptTokensPerSecond"] for s in rows[1:]),
                medianWallSeconds=median(s["seconds"] for s in rows[1:]),
                outputSha256=rows[0]["outputDigest"], exact=run["exact"], count=run["count"])


def llama(kind, args):
    target = ("hip", args.target, args.device)
    device = "cpu"
    policy = "cpu"
    if kind != "cpu":
        policy = "full"
        if kind == "cpu-gpu":
            policy = "fit"
            if (args.model in weights.QWEN_MOE and
                    weights.installed_bytes(args.state, args.model) <= (args.budget_mib - 256) * memory.MIB):
                policy = "experts"
        prefix = "llama:" if policy == "full" else "llama:" + policy + ":"
        device = prefix + ":".join(map(str, target))
    # StudioModels handles verified split GGUFs, RAM + KV admission, GPU fitting and
    # confirmation of actual offload. Only bundled, explicitly named devices are selected.
    runtime = StudioModels(args.state, None, None, args.threads,
                           hardware={"candidates": [target]} if kind != "cpu" else {})
    profiles = [1, args.threads, 1] if kind != "gpu" and args.threads > 1 else [1]
    runs = []
    for n in profiles:
        try:
            row = local_gguf.measure(runtime, args.model, device, n, 3, batch_threads=n)
        except service.HipBenchmarkError as exc:
            # Try bounded layer fitting if the live probe cannot admit a host-expert
            # cache. Never switch profiles between a control and its candidate.
            if runs or policy != "experts" or str(exc) not in ("benchmark-hip-cache", "benchmark-hip-budget"):
                raise
            policy = "fit"
            device = device.replace("llama:experts:", "llama:fit:")
            row = local_gguf.measure(runtime, args.model, device, n, 3, batch_threads=n)
        runs.append(row)
    parts = "".join(digest for _, digest, _ in weights.LARGE[args.model][1])
    summary = dict(backend="llama.cpp-cpu" if kind == "cpu" else "llama.cpp-hip",
                   partsSha256=hashlib.sha256(parts.encode()).hexdigest(),
                   placementPolicy=policy, generated=64, trials=[llama_summary(r) for r in runs])
    if len(runs) == 1:
        check = local_gguf.compare(runs)
        sustained = runs[0]["sustained"]
        if (not check["allExact"] or not check["sameReplies"] or not all(r["correctPrefix"] for r in sustained)
                or len({(r["promptTokens"], r["outputDigest"]) for r in sustained}) != 1):
            return result("inconclusive", "output-check", **summary)
        return result("ok", "single-thread" if kind == "cpu" else "gpu-layers", **summary)
    report = local_gguf.compare_profiles(runs)
    if not report["matchedTrials"]:
        return result("inconclusive", "unmatched-trials", **summary)
    if not report["stableControls"]:
        return result("inconclusive", "unstable-controls", **summary)
    benefit = bool(report["recommendation"])
    # The fitter may place every layer on the GPU. Report host-thread effects
    # separately from evidence of genuinely mixed layer placement.
    if kind == "cpu-gpu" and not all(r["mixed"] for r in summary["trials"]):
        return result("inconclusive", "no-mixed-placement", hostThreadBenefit=benefit, **summary)
    return result("ok", "observed-benefit" if benefit else "keep-original", observedBenefit=benefit, **summary)


def scratch_room(payload, large):
    # ResidentModel creates one snapshot, plus a packed export for the 4B model.
    folder = Path(tempfile.gettempdir())
    size = payload * (1 if large and Path("/proc/self/fd").is_dir() else 2) + 256 * memory.MIB
    if shutil.disk_usage(folder).free < size:
        return None
    dev = folder.stat().st_dev
    device = f"{os.major(dev)}:{os.minor(dev)}"
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        if line.split()[2] == device:
            return size if line.split(" - ")[1].split()[0] in ("tmpfs", "ramfs") else 0
    return size


def execute(kind, args):
    if args.model not in weights.LARGE:
        return result("skipped", "unknown-model")
    if not weights.ready(args.state, args.model):
        return result("skipped", "weights-unavailable")
    if kind == "cpu-gpu" and args.threads < 2:
        return result("skipped", "insufficient-cpus")
    dense = args.model in service.DENSE_GIB
    folder = None
    if kind != "cpu":
        folder = gpu_plugins.discover(args.root).get(("native" if dense else "llamacpp", "hip", args.target))
        if not folder:
            return result("skipped", "hip-plugin-unavailable")
    if not dense and kind == "cpu" and not (args.root / "llama-server").is_file():
        return result("skipped", "llama-unavailable")

    payload = weights.installed_bytes(args.state, args.model)
    policy = memory.worker_policy(args.state if kind != "cpu" else None, args.model in weights.QWEN_MOE)
    args.budget_mib = min(args.budget_mib, policy["capMiB"] or args.budget_mib)
    room = memory.available()
    if room is None:
        return result("skipped", "unknown-host-memory")
    # Include the smaller catalog entries for which Studio omits a KV planner.
    if not dense and room < payload + (policy["reserveMiB"] + 1024) * memory.MIB:
        return result("skipped", "host-memory")
    if dense:
        scratch = scratch_room(payload, service.DENSE_GIB[args.model] > 3)
        if scratch is None:
            return result("skipped", "scratch-space")
        # On UMA a snapshot on tmpfs, host weights and the accelerator allocation
        # can coexist. Deduct host costs before handing the cap to the live probe.
        free = (room - scratch - payload) // memory.MIB - policy["reserveMiB"] - 1536
        if free < 1:
            return result("skipped", "host-memory")
        if kind != "cpu" and memory.unified(args.target):
            args.budget_mib = min(args.budget_mib, free)
    # Hold attention constant across native HIP controls and candidates. Only
    # projection placement, overlap and the host projection team may change.
    with cooperation.options(dict(STRATO_GPU_MAX_MIB=str(args.budget_mib), STRATO_HIP_ATTENTION_THREADS="1")):
        if not dense:
            return llama(kind, args)
        if kind == "cpu":
            return dense_cpu(args)
        if kind == "gpu":
            return dense_gpu(args, folder)
        return dense_mixed(args)


def run(kind, config):
    """Report only fixed codes and numeric or digest evidence. Never echo exceptions."""
    try:
        args = SimpleNamespace(**config)
        args.root, args.state = Path(args.root), Path(args.state)
        args.bin_dir = args.root / "bin/x86_64"
        args.target = args.arch
        args.key_stride = 4
        if (kind not in ("cpu", "gpu", "cpu-gpu") or not isinstance(args.model, str)
                or any(type(n) is not int for n in (args.threads, args.budget_mib, args.device, args.repeats))
                or args.repeats != 3 or not args.root.is_absolute()
                or not args.state.is_absolute() or args.target not in gpu_plugins.ARCHES["hip"]
                or not 1 <= args.budget_mib <= memory.MAX_MIB or not 0 <= args.device <= 255
                or args.threads < 1):
            return result("failed", "invalid-config")
        args.threads = min(8, service.cpu_limit(), args.threads)
        return execute(kind, args)
    except service.HipBenchmarkError as exc:
        reason = str(exc).removeprefix("benchmark-hip-")
        if reason in ("budget", "cache", "device", "binary", "runtime", "rocblas", "hipblas", "hipblaslt"):
            return result("skipped", "hip-" + reason)
        return result("failed", "hip-trial")
    except memory.ReserveExhausted:
        return result("skipped", "gpu-memory")
    except PermissionError:
        return result("skipped", "access-denied")
    except subprocess.TimeoutExpired:
        return result("failed", "worker-timeout")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError, AttributeError):
        return result("failed", "model-trial")
