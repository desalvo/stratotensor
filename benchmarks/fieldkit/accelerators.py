# SPDX-License-Identifier: EUPL-1.2
"""Read-only XDNA2 and independent inference jobs for the RC21 trial kit."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from hashlib import sha256
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import tempfile
from threading import Barrier
from time import monotonic_ns

import activity
import heterogeneous
import benchmark_cases
import ggml_field as ggml
import lemonade_worker as flm
import npu_plugins
import reference_service
import studio_bundled
import studio_models
import xdna_draft
import xdna_pair
from meter import ServiceMeter


def _counter_state(before, after):
    if not before or not after:
        return "missing"
    if before.keys() != after.keys() or any(after[k] < v for k, v in before.items()):
        return "changed"
    for k, v in before.items():
        if after[k] > v:
            return "cycles" if isinstance(k, tuple) and k[0] == "gpu-cycles" else "active"
    return "idle"


def _result(status, reason, **metrics):
    return dict(status=status, reason=reason, metrics=metrics)


def _node_ready(nodes):
    kfd = Path("/dev/kfd")
    return (kfd.is_char_device() and os.access(kfd, os.R_OK | os.W_OK)
            and any(n["node"].startswith("renderD") and n["rw"]
                    and n["driver"] in ("amdgpu", "unknown") for n in nodes))


def _sample(worker, device):
    flags = set()
    if device == "npu":
        reader = getattr(worker, "_service_meter", None)
        if isinstance(reader, ServiceMeter):
            service = reader.snapshot()
            flags.update(reader.flags)
        else:
            service = flm.service_counters(diagnostics=flags)
        if service:
            flags.add("matched-client")
        _record(worker, flags)
        return service, flm.device_commands()
    try:
        start, ticks, counters = activity.counters(worker.process.pid, include_gpu_cycles=device == "gpu",
                                                   diagnostics=flags)
    except (OSError, ValueError, IndexError) as error:
        _record(worker, {"proc-denied" if isinstance(error, PermissionError) else "proc-unreadable"})
        return {}, {}
    if device == "cpu":
        return {start: ticks * 10**9 // os.sysconf("SC_CLK_TCK")}, {}
    selected = {(k[0], start, *k[1:]): v for k, v in counters.items()
                if k[0] in ("gpu", "gpu-cycles") and k[1] == "amdgpu"}
    if selected:
        flags.add("matched-client")
    _record(worker, flags)
    return selected, xdna_pair._busy()


def _record(worker, flags):
    # A missing client with readable fdinfo is different from denied access.
    if "drm-present" not in flags and not flags.intersection({
            "matched-client", "proc-denied", "proc-unreadable", "meter-disconnected",
            "cgroup-missing", "cgroup-unreadable", "cgroup-empty", "cgroup-limit"}):
        flags.add("no-visible-drm")
    vars(worker).setdefault("_drm_flags", set()).update(flags)


def visibility(device, flags):
    """Explain missing attribution without granting credit for an open fd."""
    keys = set(flags)
    if "matched-client" in keys:
        return "client-counter"
    if keys & {"proc-denied","proc-unreadable","fd-unreadable","meter-disconnected",
               "cgroup-missing","cgroup-unreadable","cgroup-empty","cgroup-limit"}:
        return "scope-unavailable"
    if keys & {"unknown-unit","unknown-engine","drm-unidentified"}:
        return "format-unsupported"
    if ("accel-no-drm" if device=="npu" else "render-no-drm") in keys:
        return "device-without-drm-fields"
    if "drm-no-engine" in keys:
        return "engine-unreported"
    if "link-denied" in keys:
        return "link-unavailable"
    if "flm-process" in keys:
        return "flm-no-client"
    return "unresolved"


def _diagnostics(metrics, **workers):
    metrics["diagnostics"] = {name: sorted(vars(worker).get("_drm_flags", ()))
                              for name, worker in workers.items() if name != "cpu"}


def service_cpu(group=flm.SERVICE):
    """Read the fixed cgroup's host CPU use, separately from DRM or XDNA time."""
    try:
        identity = group.stat()
        fields = dict(line.split() for line in (group/"cpu.stat").read_text().splitlines())
        usage = fields["usage_usec"]
        after = group.stat()
        if (usage.isdecimal() and len(usage)<=20 and
                (identity.st_dev,identity.st_ino)==(after.st_dev,after.st_ino)):
            return identity.st_dev,identity.st_ino,int(usage)
    except (OSError,ValueError,KeyError):
        pass
    return None


def service_delta(before, after):
    if not before or not after or before[:2]!=after[:2] or after[2]<before[2]:
        return None
    return after[2]-before[2]


def _call(device, worker, name, barrier=None):
    before, initial = _sample(worker, device)
    if barrier is not None:
        barrier.wait(timeout=10)
    cpu_before = service_cpu() if device=="npu" else None
    start = monotonic_ns()
    if device == "gpu":
        _, row = ggml.direct(worker, "analysis")
        end = monotonic_ns()
        decode = row["decodeTPS"]
        # The GGML audit includes the terminal EOS decision in the digest.
        signature = (row["promptTokens"], row["decisions"] - int(row["stop"] == "eos"),
                     row["stop"], row["output"], row["prompt"])
    else:
        task, budget = ("italian", 64) if device == "npu" else ("count", 32)
        endpoint = "lemonade:npu" if device == "npu" else studio_bundled.BACKEND
        reply = worker.complete(name, endpoint, benchmark_cases.task(task, None)[0], budget)
        end = monotonic_ns()
        decode = reply.get("response_tps")
        if not reply["text"].strip():
            raise ValueError("empty response")
        signature = (reply["prompt_tokens"], reply["native_generated_tokens"],
                     reply["finish_reason"], sha256(reply["text"].encode()).hexdigest())
    host_us = service_delta(cpu_before,service_cpu()) if device=="npu" else None
    after, final = _sample(worker, device)
    if not 0 < end - start < 210 * 10**9 or signature[1] < 1:
        raise ValueError("invalid trial")
    state = _counter_state(before, after)
    return dict(start=start, end=end, signature=signature, decode=decode, serviceCpuUs=host_us,
                active=state in ("active", "cycles"), counter=state,
                card=device == "gpu" and xdna_pair._busy_active([initial, final]),
                commands=flm.command_delta(initial, final) if device == "npu" else None)


def _batch(pool, workers, mode, reverse):
    if mode == "serial":
        order = list(workers)[::(-1 if reverse else 1)]
        return {k: _call(k, *workers[k]) for k in order}
    # Staged runs complete the same three requests as parallel runs, but
    # CPU inference happens before or after the concurrent GPU/NPU pair.
    staged = mode == "staged"
    group = ("gpu", "npu") if staged else workers
    barrier = Barrier(len(group))
    rows = {}
    if staged and reverse:
        rows["cpu"] = _call("cpu", *workers["cpu"])
    jobs = {k: pool.submit(_call, k, *workers[k], barrier) for k in group}
    rows.update({k: job.result() for k, job in jobs.items()})
    if staged and not reverse:
        rows["cpu"] = _call("cpu", *workers["cpu"])
    return rows


def _trial(workers, repeats, metrics):
    # One discarded warm call per resident model. Compare each engine only
    # to its own output. The three tokenizers can use different vocabularies.
    warm = {k: _call(k, *v)["signature"] for k, v in workers.items()}
    modes = ["serial", "parallel", "staged"][:len(workers)]
    batches = {mode: [] for mode in modes}
    with ThreadPoolExecutor(max_workers=len(workers)) as pool:
        for i in range(repeats):
            first = i % len(modes)
            for mode in modes[first:] + modes[:first]:
                rows = _batch(pool, workers, mode, bool(i % 2))
                if any(row["signature"] != warm[k] for k, row in rows.items()):
                    return _result("failed", "different-output")
                batches[mode].append(rows)

    metrics.update(repeats=repeats, independentJobs=len(workers))
    for k, sig in warm.items():
        metrics[k + "Tokens"] = sig[1]
        metrics[k + "OutputSha256"] = sig[3]
    observed = overlap = True
    for mode, group in batches.items():
        for k in workers:
            calls = [rows[k] for rows in group]
            prefix = mode + k.upper()
            metrics[prefix + "WallTps"] = median(
                warm[k][1] * 1e9 / (r["end"] - r["start"]) for r in calls)
            if all(r["decode"] for r in calls):
                metrics[prefix + "DecodeTps"] = median(r["decode"] for r in calls)
            active = sum(r["active"] for r in calls)
            metrics[prefix + "ActiveSamples"] = active
            observed &= active == repeats
            if k != "cpu":
                metrics[prefix + "Counters"] = [c.get("counter", "missing") for c in calls]
            if k == "gpu":
                metrics[mode + "GPUDeviceSamples"] = sum(bool(c.get("card")) for c in calls)
        # Device commands are system-wide. They cannot establish placement
        # for lemond.service when its UID differs from the trial user's.
        metrics[mode+"ServiceCpuUs"] = [rows["npu"].get("serviceCpuUs") for rows in group]
        metrics[mode+"DeviceCommands"] = [rows["npu"]["commands"] for rows in group]
        metrics[mode + "NPUDeviceSamples"] = sum(
            bool(d and d["submitted"] > 0 and d["completed"] > 0)
            for d in (rows["npu"]["commands"] for rows in group))
        metrics[mode + "WallMs"] = median(
            (max(r["end"] for r in rows.values()) - min(r["start"] for r in rows.values())) / 1e6
            for rows in group)
        if mode != "serial":
            keys = workers if mode == "parallel" else ("gpu", "npu")
            spans = [min(rows[k]["end"] for k in keys) - max(rows[k]["start"] for k in keys)
                     for rows in group]
            metrics[mode + "RequestOverlapMs"] = median(max(0, d) for d in spans) / 1e6
            overlap &= min(spans) > 0
    _diagnostics(metrics, **{k: pair[0] for k, pair in workers.items() if pair})
    if not overlap:
        return _result("inconclusive", "no-request-overlap", **metrics)
    if "parallel" in batches:
        # Keep instrumentation gaps visible so they cannot create a gain.
        parallel = metrics["parallelWallMs"]
        metrics["serialOverParallel"] = metrics["serialWallMs"] / parallel
        metrics["serialWithoutGapsOverParallel"] = median(
            sum(r["end"] - r["start"] for r in rows.values()) / 1e6
            for rows in batches["serial"]) / parallel
    if "staged" in batches:
        metrics["stagedOverParallel"] = metrics["stagedWallMs"] / parallel
        metrics["stagedWithoutGapsOverParallel"] = median(
            (rows["cpu"]["end"] - rows["cpu"]["start"]
             + max(rows["gpu"]["end"], rows["npu"]["end"])
             - min(rows["gpu"]["start"], rows["npu"]["start"])) / 1e6
            for rows in batches["staged"]) / parallel
    if metrics.get("queueEnabled") and len(workers)>1:
        metrics["queue"] = queue_trial(workers,warm,repeats)
        if not metrics["queue"]["overlap"]:
            return _result("inconclusive","queue-overlap-unconfirmed",**metrics)
        observed &= metrics["queue"]["clientsConfirmed"]
    if not observed:
        return _result("inconclusive", "activity-unconfirmed", **metrics)
    return _result("ok", "matched", **metrics)


def queue_trial(workers, reference, repeats):
    """Two pending turns per lane. No barrier between turns or model reload."""
    samples = []
    for i in range(repeats):
        order = list(workers)[::(-1 if i%2 else 1)] * 2
        trial = {}
        for serial in ((True,False) if i%2==0 else (False,True)):
            jobs = [(k,lambda k=k: _call(k,*workers[k])) for k in order]
            start = monotonic_ns()
            rows = heterogeneous.execute(jobs,serial=serial)
            end = monotonic_ns()
            if any(row["signature"]!=reference[k] for k,row in zip(order,rows,strict=True)):
                raise ValueError("queue output changed")
            latency = {k:sum((r["end"]-r["start"])/1e6 for d,r in zip(order,rows,strict=True)
                             if d==k) for k in workers}
            # Require overlapping request windows between different backends
            # during the same instant, even with no start barrier.
            events = sorted((r[t],weight) for r in rows for t,weight in (("start",1),("end",-1)))
            active = peak = 0
            for _,delta in events:
                active += delta
                peak = max(active,peak)
            trial["serial" if serial else "scheduled"] = dict(
                wallMs=(end-start)/1e6, requestMs=latency, peakRequests=peak,
                serviceCpuUs=[r.get("serviceCpuUs") for k,r in zip(order,rows,strict=True) if k=="npu"],
                clientsConfirmed=all(r["active"] for r in rows),
                gpuBusySamples=sum(bool(r.get("card")) for r in rows),
                xdnaSamples=sum(bool(r.get("commands") and r["commands"]["completed"]>0
                                     and r["commands"]["submitted"]>0) for r in rows))
        a,b = trial["serial"],trial["scheduled"]
        trial["speedup"] = a["wallMs"]/b["wallMs"]
        trial["withoutGaps"] = sum(a["requestMs"].values())/b["wallMs"]
        trial["gpuCost"] = b["requestMs"]["gpu"]/a["requestMs"]["gpu"]
        samples.append(trial)
    confirmed = all(t[m]["clientsConfirmed"] for t in samples for m in ("serial","scheduled"))
    overlap = all(t["scheduled"]["peakRequests"]==len(workers) for t in samples)
    # Avoid a throughput recommendation at the expense of interactive latency.
    gain = all(min(t["speedup"],t["withoutGaps"])>=1.05 and t["gpuCost"]<=1.10 for t in samples)
    return dict(samples=samples,jobsPerBatch=len(order),outputParity=True,
                medianSpeedup=median(t["speedup"] for t in samples),
                overlap=overlap,clientsConfirmed=confirmed,
                recommended=confirmed and overlap and gain)


def _cpu_model(state):
    for name in ("Qwen3-0.6B-Q8_0", *studio_models.MODELS, "Qwen2.5-0.5B-Instruct-Q4_K_M"):
        path = state / (name + ".gguf")
        if not path.is_symlink() and path.is_file():
            digest = studio_models.MODELS[name][1] if name in studio_models.MODELS else None
            return name, digest, path.stat().st_size
    return ggml.DENSE, None, ggml.installed_bytes(state, ggml.DENSE)


def _draft(gpu, provider, metrics, *, focused=False):
    # The standard benchmark warms both modes and compares all eight measured
    # responses, including target IDs, decoded text and terminal decisions.
    if gpu.moe and not gpu.draft_diagnostics:
        return _result("skipped", "draft-protocol")
    gpu.draft_policy = "realign" if gpu.moe else "stream"
    gpu.adaptive_realign = gpu.moe
    # In the focused diagnostic, check a bounded short FLM stream against
    # exactly the same reference even if ordinary scheduling never calls it.
    if focused:
        # Keep the adaptive baseline and bypass reasons, then run one short
        # comparison on the same loaded worker. No tuning persists to Studio.
        baseline = _draft(gpu, provider, {})
        if baseline["status"] in ("failed", "skipped"):
            return baseline
        metrics["adaptive"] = baseline
        gpu.fast_stream = True
        gpu.force_stream = True
    metrics["policy"] = "bounded-probe" if focused else "adaptive"
    with ThreadPoolExecutor(max_workers=1) as pool:
        before_gpu, card0 = _sample(gpu, "gpu")
        before_npu, initial = _sample(provider, "npu")
        result, _ = xdna_draft.compare(gpu, provider, pool, *benchmark_cases.task("analysis", None))
        after_npu, final = _sample(provider, "npu")
        after_gpu, card1 = _sample(gpu, "gpu")
    if result["status"] != "matched":
        return _result("failed", "different-output")
    rows = result["rows"]
    tokens = rows[0]["decisions"] - int(rows[0]["stop"] == "eos")
    if tokens < 1 or tuple(r["mode"] for r in rows) != xdna_draft.ORDER:
        return _result("failed", "invalid-draft-trial")
    if focused and (baseline["metrics"]["outputSha256"] != rows[0]["output"]
                    or baseline["metrics"]["generated"] != tokens):
        return _result("failed", "probe-control-drift")
    commands = flm.command_delta(initial, final)
    _diagnostics(metrics, gpu=gpu, npu=provider)
    gpu_state = _counter_state(before_gpu, after_gpu)
    npu_state = _counter_state(before_npu, after_npu)
    metrics.update(gpuCounter=gpu_state, npuCounter=npu_state,
                   gpuDeviceActive=xdna_pair._busy_active([card0, card1]),
                   skips=result["skips"], stops=result["stops"], expired=result["expired"],
                   firstContentMs=result["firstContentMs"], warmupFirstMs=result["warmupFirstMs"],
                   transports=result["transports"], lateRetriesSkipped=result["lateRetriesSkipped"])
    metrics.update(singleSequence=True, realignment=gpu.moe, repeats=len(rows) // 2,
                   outputSha256=rows[0]["output"], generated=tokens,
                   gpuWallTps=1000 * tokens / result["gpuMs"],
                   draftWallTps=1000 * tokens / result["draftMs"],
                   helperCalls=result["helperCalls"], bypassed=result["bypassed"],
                   proposed=result["proposed"], accepted=result["accepted"],
                   gpuTrialActive=gpu_state in ("active", "cycles"),
                   npuTrialActive=npu_state == "active",
                   npuDeviceActive=bool(commands and commands["submitted"] and commands["completed"]))
    if not result["helperCalls"]:
        return _result("inconclusive", "helper-bypassed", **metrics)
    if not result["proposed"]:
        return _result("inconclusive", "no-proposal", **metrics)
    if not metrics["gpuTrialActive"] or not metrics["npuTrialActive"]:
        return _result("inconclusive", "activity-unconfirmed", **metrics)
    return _result("ok", "matched", **metrics)


def _hybrid(kind, config, nodes, workers, metrics):
    name = config["model"]
    moe = name == ggml.MOE
    if name not in (ggml.DENSE, ggml.MOE):
        return _result("skipped", "unsupported-model")
    if ("hip", config["arch"], config["device"]) != ggml.TARGET:
        return _result("skipped", "unsupported-gpu")
    if not _node_ready(nodes):
        return _result("skipped", "gpu-node-unavailable")
    root, state = Path(config["root"]), Path(config["state"])
    plugins = ggml.gpu_plugins.discover(root)
    folder = plugins.get(("ggml", *ggml.TARGET[:2]))
    if not folder or (moe and not ggml.gpu_plugins.qwen4_capable(folder)):
        return _result("skipped", "ggml-plugin-unavailable")
    threads = min(8, config["threads"], reference_service.cpu_limit())
    sustained = config.get("sustained",False)
    followup = kind in ("gpu-followup","gpu-paired")
    if sustained and (threads != 8 or not followup and workers["npu"][1] != xdna_draft.HELPER):
        return _result("skipped","sustained-profile-unavailable")
    draft = kind == "gpu-npu-draft"
    if draft:
        if threads != 8:
            return _result("skipped", "draft-needs-eight-threads")
        if workers["npu"][1] != xdna_draft.HELPER:
            return _result("skipped", "draft-helper-required")
        plugin = npu_plugins.discover(root, checked_only=True).get("lemonade")
        if not plugin or not ggml.gpu_plugins.draft_capable(folder, moe):
            return _result("skipped", "draft-plugin-unavailable")
        provider = npu_plugins.Worker("lemonade", "http://127.0.0.1:13305/v1", plugin)
        reason = xdna_draft.preflight(provider)
        if reason:
            return _result("skipped", reason)
    try:
        payload = ggml.installed_bytes(state, name)
    except FileNotFoundError:
        return _result("skipped", "weights-unavailable")
    # The native probe checks the physical architecture against its compiled
    # target. The GGML list operation alone reports only the backend name.
    native = plugins.get(("native", *ggml.TARGET[:2]))
    if not native:
        return _result("skipped", "hip-probe-unavailable")
    memory = ggml.device_memory
    try:
        probe = memory.probe(native / "bench", ggml.TARGET[2], state=state,
                             arch=ggml.TARGET[1], moe=moe)
    except memory.ReserveExhausted:
        return _result("skipped", "gpu-budget")
    except subprocess.CalledProcessError:
        return _result("skipped", "hip-runtime-or-device")
    cap = min(config["budget_mib"], probe["budgetMiB"], 40960 if moe else 4096)
    if payload > cap * memory.MIB:
        return _result("skipped", "gpu-budget")
    reserve, room = probe["reserveMiB"], probe["hostAvailableBytes"]
    if room is None or room < payload + (reserve + 1024) * memory.MIB:
        return _result("skipped", "host-budget")
    with ExitStack() as stack:
        if kind == "cpu-gpu-npu":
            if threads < 2:
                return _result("skipped", "insufficient-cpus")
            if not os.access(root / "llama-server", os.X_OK):
                return _result("skipped", "cpu-binary-unavailable")
            try:
                cpu_name, digest, size = _cpu_model(state)
            except FileNotFoundError:
                return _result("skipped", "cpu-weights-unavailable")
            if cpu_name != ggml.DENSE and shutil.disk_usage(tempfile.gettempdir()).free < size + 256 * memory.MIB:
                return _result("skipped", "scratch-space")
            if room < payload + size + (reserve + 2048) * memory.MIB:
                return _result("skipped", "host-budget")
            cpu = stack.enter_context(closing(studio_bundled.Bundled(
                state, cpu_name, threads - 1, digest=digest)))
            workers["cpu"] = cpu, cpu_name
            metrics.update(cpuModel=cpu_name, cpuThreads=threads - 1)
            threads = 1  # Reserve a host thread for the HIP worker.
        # Apply the tighter trial cap before Direct's live UMA and reserve
        # checks. No system configuration, service state or policy edits.
        from native_cooperation import options
        settings = dict(STRATO_GPU_MAX_MIB=str(cap))
        if kind=="gpu-paired":
            import paired35
            with options(settings):
                return paired35.run(plugins,folder,state,name,payload,cap)
        if followup:
            settings.update(STRATO_GGML_PREFIX="1",STRATO_GGML_MOE_CONTINUE="1")
        with options(settings):
            gpu = stack.enter_context(closing(ggml.Direct(
                state, name, threads, target=ggml.TARGET, binary=folder / "strato-ggml",
                digest=None, payload=payload, sampling=None if followup else "graph",
                audit=None if followup else (512, False), text_draft=draft, field_timing=sustained)))
        if gpu.layers != (41 if moe else 37) or not 0 < gpu.buffer_mib <= cap:
            return _result("failed", "gpu-placement")
        workers["gpu"] = gpu, name
        metrics.update(gpuLayers=gpu.layers, gpuHostThreads=threads, gpuCapMiB=cap)
        if sustained:
            import sustained as trials
            if followup:
                if not gpu.prefix_capable:
                    return _result("skipped","prefix-unavailable",**metrics)
                report = trials.followups(gpu)
                complete = all(c["edited"] or c["scoped"]["hits"]==trials.SAMPLES for c in report["cases"])
                # Release the first model before loading a diagnostic worker.
                # Logit readback is deliberately excluded from measured runs.
                if getattr(gpu,"canonical",False):
                    gpu.close()
                    with options(settings), closing(ggml.Direct(
                            state,name,threads,target=ggml.TARGET,binary=folder/"strato-ggml",
                            digest=None,payload=payload,field_timing=True,field_verify=True)) as verify:
                        if verify.layers!=gpu.layers or not 0<verify.buffer_mib<=cap:
                            return _result("failed","gpu-placement")
                        checks=[trials.replay_case(verify,n) for n in (*trials.HISTORY,None)]
                    report["checks"]=checks
                    report["parity"] &= not any(c[key] for c in checks for key in
                                                 ("coldRepeat","aligned","scopeChange"))
                    complete = all(c["history"]<=512 or c["reused"]>0 for c in checks) and all(
                                   not a["checkpointFailures"] for c in report["cases"]
                                   for a in (c["full"],c["scoped"])) and all(
                        c["edited"] or c["target"]<=512 or c["scoped"]["hits"]==trials.SAMPLES
                        for c in report["cases"])
                issue = "prefix-miss"
            else:
                report = trials.schedules(gpu,workers["npu"][0],config.get("classification"))
                _diagnostics(metrics,gpu=gpu,npu=workers["npu"][0])
                complete = report["qualifiedTemplate"] and report["quality"] and report["clientActivity"]
                issue = "activity-unconfirmed" if report["quality"] and report["qualifiedTemplate"] else "classification-unconfirmed"
            metrics.update(report)
            if not report["parity"]:
                return _result("failed","token-mismatch",**metrics)
            return _result("ok" if complete else "inconclusive","matched" if complete else issue,**metrics)
        if draft:
            if isinstance(getattr(workers["npu"][0], "_service_meter", None), ServiceMeter):
                provider._service_meter = workers["npu"][0]._service_meter
            if config.get("diagnostic"):
                import diagnose
                start_gpu, card0 = _sample(gpu, "gpu")
                start_npu, initial = _sample(provider, "npu")
                def snapshot():
                    return dict(gpu=_sample(gpu, "gpu")[0], npu=_sample(provider, "npu")[0])
                result = diagnose.compare(gpu, provider, snapshot)
                if result is None:
                    return _result("failed", "different-output", **metrics)
                end_npu, final = _sample(provider, "npu")
                end_gpu, card1 = _sample(gpu, "gpu")
                commands = flm.command_delta(initial, final)
                _diagnostics(metrics, gpu=gpu, npu=provider)
                metrics["clientVisibility"] = {k:visibility(k,v) for k,v in metrics["diagnostics"].items()}
                metrics.update(result, gpuCounter=_counter_state(start_gpu, end_gpu),
                               npuCounter=_counter_state(start_npu, end_npu),
                               gpuEndpointsBusy=xdna_pair._busy_active([card0, card1]),
                               gpuDeviceActive=result["activityEvidence"]["gpuBusyObserved"],
                               npuDeviceActive=result["activityEvidence"]["npuProgressObserved"],
                               npuEndpointProgress=bool(commands and commands["submitted"] and commands["completed"]))
                issues = []
                if (metrics["gpuCounter"] not in ("active", "cycles") or metrics["npuCounter"] != "active"
                        or not result["activityEvidence"]["clientActivityConfirmed"]):
                    issues.append("activity-unconfirmed")
                if not result["accepted"]:
                    issues.append("no-acceptance" if result["proposed"] else "no-proposal")
                elif not result["performance"]["fasterWithAcceptance"]:
                    issues.append("no-speedup")
                if not all(row["alignmentEnabled"] for row in result["rows"] if row["mode"]=="incremental"):
                    issues.append("alignment-unavailable")
                if result["contextSelections"] != 2:
                    issues.append("incomplete-context")
                if result["relevantSelections"] != 2 or result["correctIntents"] != 2:
                    issues.append("context-relevance")
                if any(not row["overlapMs"] for row in result["rows"]):
                    issues.append("overlap-unconfirmed")
                if "schedules" not in result:
                    issues.append("schedules-unavailable")
                if not result.get("independent", {}).get("valid"):
                    issues.append("classification-unconfirmed")
                hybrid = result.get("hybrid", {})
                if hybrid.get("correctCount") != 8 or not hybrid.get("valid"):
                    issues.append("hybrid-unconfirmed")
                metrics["issues"] = issues
                if issues:
                    return _result("inconclusive", issues[0], **metrics)
                return _result("ok", "matched", **metrics)
            return _draft(gpu, provider, metrics, focused=config.get("focused", False))
        metrics["queueEnabled"] = bool(config.get("queue"))
        return _trial(workers, config["repeats"], metrics)


def run(kind, config):
    """Run in the unprivileged trial subprocess. No model management calls."""
    try:
        if os.geteuid() == 0:
            return _result("skipped", "unprivileged-user-required")
        if (kind not in ("npu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft", "gpu-followup", "gpu-paired")
                or (kind in ("gpu-followup","gpu-paired") and not config.get("sustained"))
                or type(config["repeats"]) is not int or config["repeats"] != 3
                or not Path(config["root"]).is_absolute() or not Path(config["state"]).is_absolute()
                or type(config["threads"]) is not int or config["threads"] < 1
                or type(config["budget_mib"]) is not int
                or not 1 <= config["budget_mib"] <= ggml.device_memory.MAX_MIB):
            return _result("failed", "invalid-config")
        nodes = activity.nodes()
        if kind in ("gpu-followup","gpu-paired"):
            return _hybrid(kind,config,nodes,{}, {})
        if not any(n["node"].startswith("accel") and n["present"] for n in nodes):
            return _result("skipped", "npu-node-unavailable")
        provider = flm.Lemonade("lemonade", "http://127.0.0.1:13305/v1")
        try:
            info = provider.inspect_npu()
        except (ValueError, OSError, RuntimeError, LookupError, TypeError, AttributeError):
            return _result("skipped", "daemon-or-catalog")
        name = xdna_pair.select_model(info)
        if not name:
            return _result("skipped", xdna_pair.readiness(info))
        loaded = [m for m in info["models"] if m["placement"]]
        if len(loaded) != 1 or loaded[0]["recipe"] != "flm":
            return _result("skipped", "need-one-flm")
        workers = {"npu": (provider, name)}
        metrics = dict(npuModelSha256=sha256(name.encode()).hexdigest())
        metrics["npuCounterSource"] = "same-uid"
        if "STRATO_SERVICE_METER" in os.environ:
            try:
                provider._service_meter = ServiceMeter(int(os.environ["STRATO_SERVICE_METER"]))
            except (OSError, ValueError):
                metrics["npuCounterSource"] = "unavailable"
            else:
                metrics["npuCounterSource"] = "service-uid"
        if kind=="npu" and config.get("sustained"):
            import sustained
            if name!=xdna_draft.HELPER:
                return _result("skipped","draft-helper-required",**metrics)
            before,initial = _sample(provider,"npu")
            report = sustained.templates(provider)
            after,final = _sample(provider,"npu")
            _diagnostics(metrics,npu=provider)
            active = _counter_state(before,after)
            metrics.update(templates=report,npuClient=active,deviceCommands=flm.command_delta(initial,final))
            if active!="active" or not report.get("templateSha256"):
                report["eligible"]=False
            valid = report["verified"] and report.get("selected") is not None and bool(report.get("templateSha256"))
            if not valid or active!="active":
                return _result("inconclusive","activity-unconfirmed" if valid else "classification-unconfirmed",**metrics)
            return _result("ok","matched",**metrics)
        if kind == "npu":
            result = _trial(workers, config["repeats"], metrics)
            if config.get("diagnostic") and result["status"] != "failed":
                if name != xdna_draft.HELPER:
                    return _result("skipped", "draft-helper-required", **metrics)
                import diagnose
                import flm_probe
                # This isolated process has one loopback client for all four
                # probes. Reuse drained SSE connections only until this block ends.
                provider.keep_draft_http = True
                try:
                    with diagnose.DeviceWindow() as window:
                        probe = diagnose.latency(provider)
                    with diagnose.DeviceWindow() as extraction_window:
                        extraction = flm_probe.extraction(provider)
                    extraction["deviceWindow"] = extraction_window.report()
                    result["metrics"]["extraction"] = extraction
                    with diagnose.DeviceWindow() as digits_window:
                        digits = flm_probe.extraction(provider,digits=True)
                    digits["deviceWindow"] = digits_window.report()
                    result["metrics"]["digitExtraction"] = digits
                finally:
                    provider.keep_draft_http = False
                    cached = vars(provider).pop("_draft_http", None)
                    if cached:
                        cached[0].close()
                probe["deviceWindow"] = window.report()
                result["metrics"]["latency"] = probe
                result["metrics"]["clientVisibility"] = dict(npu=visibility("npu",
                    result["metrics"].get("diagnostics",{}).get("npu",[])))
                if (any(x["correct"] != len(x["rows"]) for x in (extraction,digits))
                        and result["status"]=="ok"):
                    result.update(status="inconclusive",reason="extraction-unconfirmed")
                result["metrics"]["backend"] = flm_probe.compare(provider)
                if not probe["comparable"] and result["status"] == "ok":
                    result.update(status="inconclusive", reason="latency-unconfirmed")
            return result
        return _hybrid(kind, config, nodes, workers, metrics)
    except ggml.HipBenchmarkError as exc:
        code = str(exc).removeprefix("benchmark-hip-")
        if code not in exc.reasons:
            code = "startup"
        return _result("skipped" if code == "budget" else "failed", "gpu-" + code)
    except PermissionError:
        return _result("skipped", "access-denied")
    except (ValueError, TypeError, RuntimeError, ArithmeticError, AttributeError,
            LookupError, OSError, subprocess.SubprocessError):
        return _result("failed", "trial-failed")
