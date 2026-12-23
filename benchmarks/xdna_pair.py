# SPDX-License-Identifier: EUPL-1.2
"""Read-only Linux XDNA check and independent HIP/NPU throughput trial."""
from contextlib import ExitStack, contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import select
from statistics import median
import subprocess
import sys
import time

ROOT = Path("/usr/libexec/stratotensor-studio")
STATE = Path("/var/lib/stratotensor-studio/.stratotensor-trial")
USERS = {"gpu":"stratostudio", "npu":"lemonade"}
# Balanced serial / concurrent trials. No prompts, text or raw IDs are exported.
ORDER = ("serial","parallel","parallel","serial","parallel","serial","serial","parallel")


def delta(before, after):
    if not before or before.keys() != after.keys() or any(after[k] < v for k,v in before.items()):
        return None
    return sum(after[k]-v for k,v in before.items())/1e6


def _valid_call(call, limit):
    return (type(call["input"]) is int and 0<call["input"]<=1048576
            and type(call["generated"]) is int and 0<call["generated"]<=limit
            and (call["stop"]=="eos" or call["stop"]=="length" and call["generated"]==limit)
            and isinstance(call["digest"],str) and re.fullmatch("[0-9a-f]{64}",call["digest"]))


def _positive(value):
    return type(value) in (float,int) and 0<value<1e12


def _device_activity(calls):
    counters = [call.get("deviceCommands") for call in calls]
    if not all(isinstance(c,dict) and c.get("scope")=="accel0" and
               all(type(c.get(k)) is int and 0<c[k]<2**64 for k in ("submitted","completed"))
               for c in counters):
        return None
    return dict(scope="accel0",calls=len(counters),
                submitted=sum(c["submitted"] for c in counters),
                completed=sum(c["completed"] for c in counters))


def _busy(drm=Path("/sys/class/drm")):
    # Only use a unique AMD render device. A whole-card gauge is never DRM
    # engine time, even on a host with one GPU and no other known clients.
    try:
        amd=[p for p in drm.glob("renderD[0-9]*") if re.fullmatch("renderD[0-9]+",p.name)
             and (p/"device/driver").resolve(strict=True).name=="amdgpu"]
        if len(amd)==1:
            raw=(amd[0]/"device/gpu_busy_percent").read_text().strip()
            if re.fullmatch(r"[0-9]{1,3}",raw) and int(raw)<=100:
                return dict(scope=amd[0].name,percent=int(raw))
    except (OSError,ValueError,RuntimeError):
        pass
    return None


def _busy_active(samples):
    if not isinstance(samples,list) or len(samples)!=2:
        return False
    return (all(isinstance(v,dict) and isinstance(v.get("scope"),str)
                and re.fullmatch("renderD[0-9]+",v["scope"])
                and type(v.get("percent")) is int and 0<v["percent"]<=100 for v in samples)
            and samples[0]["scope"]==samples[1]["scope"])


def _within_requests(row, *, card=False):
    # Both snapshots for each device must fit wholly inside the intersection.
    # This cannot establish simultaneous execution at the level of cycles.
    a,b=row["gpu"],row["npu"]
    lo,hi=max(a["start"],b["start"]),min(a["end"],b["end"])
    g,n=a.get("window"),b.get("window")
    for w in (g,n):
        if (not isinstance(w,dict) or any(type(w.get(k)) is not int for k in ("begin","finish"))
                or not lo<=w["begin"]<w["finish"]<=hi):
            return False
    return (max(g["begin"],n["begin"])<min(g["finish"],n["finish"])
            and (_busy_active(g.get("gpuBusy")) if card else _positive(g.get("engineMs")))
            and _device_activity([n]) is not None)


@contextmanager
def _sample_window(kind, read, difference, delays=(.125,.5)):
    # Optional: two extra reads in each worker, also during serial controls.
    # Never export per-context records, PID values or client keys.
    import threading
    stopped=threading.Event()
    result={}
    def take():
        try:
            if stopped.wait(delays[0]):
                return
            begin=time.monotonic_ns()
            first=read()
            busy=_busy() if kind=="gpu" else None
            if stopped.wait(delays[1]):
                return
            last=read()
            if kind=="gpu":
                result["gpuBusy"]=[busy,_busy()]
            finish=time.monotonic_ns()
            value=difference(first,last)
            result.update(begin=begin,finish=finish)
            result["deviceCommands" if kind=="npu" else "engineMs"]=value
        except (OSError,ValueError,RuntimeError):
            return
    thread=threading.Thread(target=take,daemon=True)
    thread.start()
    try:
        yield result
    finally:
        stopped.set()
        thread.join()


def single_summary(rows):
    if len(rows)!=3:
        return dict(status="incomplete")
    if len({tuple(r[k] for k in ("input","generated","digest","stop")) for r in rows})!=1:
        return dict(status="different-output", engine="npu")
    if any(not _valid_call(r,64) for r in rows):
        return dict(status="invalid-sample")
    if (any(type(r[k]) is not int or not 0<r[k]<2**63 for r in rows for k in ("start","end"))
            or any(not 0<r["end"]-r["start"]<210*10**9 for r in rows)
            or any(a["end"]>b["start"] for a,b in zip(rows,rows[1:]))):
        return dict(status="invalid-clock")
    times=dict(medianCallMs=median((r["end"]-r["start"])/1e6 for r in rows),
               medianWallTokensPerSecond=median(r["generated"]*1e9/(r["end"]-r["start"]) for r in rows))
    if not all(_positive(r["engineMs"]) for r in rows):
        return dict(status="inconclusive", engine="npu",requestTiming=times,
                    deviceActivity=_device_activity(rows))
    return dict(status="observed",**times)


def _request_times(rows):
    def times(mode):
        group = [r for r in rows if r["mode"]==mode]
        def wall_rate(kind):
            # Compute each rate before taking the median. Tokenizers differ.
            return median(row[kind]["generated"]*1e9/(row[kind]["end"]-row[kind]["start"])
                          for row in group)
        return dict(pairMs=median(r["pairMs"] for r in group),
                    gpuCallMs=median((r["gpu"]["end"]-r["gpu"]["start"])/1e6 for r in group),
                    npuCallMs=median((r["npu"]["end"]-r["npu"]["start"])/1e6 for r in group),
                    gpuWallDecisionsPerSecond=wall_rate("gpu"),npuWallTokensPerSecond=wall_rate("npu"))
    serial,parallel = times("serial"),times("parallel")
    # Keep dispatch gaps visible. Compare the sum of serial call times with
    # the parallel span as a conservative check on coordinator overhead.
    serial_calls = [(r["gpu"]["end"]-r["gpu"]["start"]+
                     r["npu"]["end"]-r["npu"]["start"])/1e6 for r in rows if r["mode"]=="serial"]
    gaps = [(max(r["gpu"]["start"],r["npu"]["start"])-min(r["gpu"]["end"],r["npu"]["end"]))/1e6
            for r in rows if r["mode"]=="serial"]
    blocks=[]
    for group in (rows[:4],rows[4:]):
        blocks.append(median(r["pairMs"] for r in group if r["mode"]=="serial")/
                      median(r["pairMs"] for r in group if r["mode"]=="parallel"))
    return dict(serial=serial,parallel=parallel,
                serialGapMs=median(gaps),parallelOverlapMs=median(
                    r["requestOverlapMs"] for r in rows if r["mode"]=="parallel"),
                serialOverParallel=serial["pairMs"]/parallel["pairMs"],
                excludingSerialGaps=median(serial_calls)/parallel["pairMs"],
                blockRatios=blocks,
                gpuCallRatio=parallel["gpuCallMs"]/serial["gpuCallMs"],
                npuCallRatio=parallel["npuCallMs"]/serial["npuCallMs"])


def summary(rows):
    if [r["mode"] for r in rows] != list(ORDER):
        return {"status":"incomplete"}
    for kind in USERS:
        if len({tuple(r[kind][k] for k in ("input","generated","digest","stop")) for r in rows}) != 1:
            return dict(status="different-output", engine=kind)
        if any(not _valid_call(r[kind],192 if kind=="gpu" else 64) for r in rows):
            return dict(status="invalid-sample",engine=kind)
    previous=0
    for i,r in enumerate(rows):
        a,b = r["gpu"],r["npu"]
        if any(type(x) is not int or not 0<x<2**63 for x in (a["start"],a["end"],b["start"],b["end"])):
            return dict(status="invalid-clock")
        if any(not 0<x["end"]-x["start"]<210*10**9 for x in (a,b)):
            return dict(status="invalid-clock")
        start,end = min(a["start"],b["start"]),max(a["end"],b["end"])
        overlap = max(0,min(a["end"],b["end"])-max(a["start"],b["start"]))
        if ((overlap>0) != (r["mode"]=="parallel") or
                (r["mode"]=="serial" and (a["start"]<b["start"]) != (i%2==0))):
            return dict(status="schedule-mismatch")
        if start<previous or end-start>=420*10**9:
            return dict(status="invalid-clock")
        previous=end
        r.update(pairMs=(end-start)/1e6, requestOverlapMs=overlap/1e6)
    timing=_request_times(rows)
    evidence={k:sum(_positive(r[k]["engineMs"]) for r in rows) for k in USERS}
    result=dict(requestTiming=timing,engineSamples=evidence,
                deviceActivity=_device_activity([r["npu"] for r in rows]))
    if all("window" in r[k] for r in rows for k in USERS):
        parallel=[r for r in rows if r["mode"]=="parallel"]
        result["parallelWindowsWithActivity"]=sum(_within_requests(r) for r in parallel)
        result["parallelWindowsWithDeviceActivity"]=sum(_within_requests(r,card=True) for r in parallel)
    for kind,n in evidence.items():
        if n!=len(rows):
            return dict(status="inconclusive",engine=kind,**result)
    return dict(status="observed",serial=timing["serial"],parallel=timing["parallel"],
                pairThroughputRatio=timing["serialOverParallel"],
                gpuCallRatio=timing["gpuCallRatio"],**result)


def interruption(data):
    """Recognize stopped probes without publishing worker strings or timings."""
    stage,rows=data["stage"],data["rows"]
    limits={"npu-account":0,"npu-ready":0,"npu-warm":0,"npu-activity":2,
            "gpu-account":0,"gpu-ready":0,"gpu-warm":0,"paired":len(ORDER)-1}
    if data.get("status")!="incomplete" or len(rows)>limits[stage]:
        raise ValueError("inconsistent stage")
    if stage=="paired" and any(row["mode"]!=ORDER[i] for i,row in enumerate(rows)):
        raise ValueError("schedule")
    result=dict(status="incomplete",stage=stage,rowsRecorded=len(rows))
    if "error" in data:
        if data["error"] not in ("ValueError","RuntimeError","KeyError","OSError","PermissionError",
                                 "FileNotFoundError","TimeoutError","BrokenPipeError","JSONDecodeError",
                                 "SubprocessError","TimeoutExpired","ProcessLookupError"):
            raise ValueError("unknown error")
        return dict(result,error=data["error"])
    reasons={
        "npu-ready":("plugin","daemon-or-catalog","npu-unavailable","need-xdna2","install-flm",
                     "update-flm","flm-action-required","no-eligible-model","download-model",
                     "load-model","need-one-local-xdna2-npu-model"),
        "gpu-ready":("binary","moeplugin","missing-weights","storage","weights","policy",
                     "probe","budget","cache","runtime","hipblas","rocblas","hipblaslt",
                     "device","allocation","placement","timeout","startup","generation")}
    if stage=="npu-ready" and "gpu" in data:
        raise ValueError("unexpected GPU record")
    agent=data[stage.split("-",1)[0]]
    if agent["ready"] is not False or agent["reason"] not in reasons[stage]:
        raise ValueError("unknown refusal")
    return dict(result,reason=agent["reason"])


def analyze(stream):
    """Recompute a saved field report offline, ignoring claimed aggregates."""
    def unique(items):
        data=dict(items)
        if len(data)!=len(items):
            raise ValueError("duplicate key")
        return data
    try:
        raw=stream.read(262145)
        if len(raw)>262144:
            raise ValueError("oversized")
        data=json.loads(raw,object_pairs_hook=unique)
        if (data["schema"]!="studio-xdna-pair-1" or not re.fullmatch("[a-f0-9]{40}",data["source"])
                or not isinstance(data["rows"],list)):
            raise ValueError("report")
        if "stage" in data:
            return interruption(data)
        if "error" in data or data.get("status")=="incomplete":
            raise ValueError("missing stage")
        npu=data["npu"]
        if (npu["ready"] is not True or npu["workload"]!="italian"
                or not isinstance(npu["loaded"],list) or not isinstance(npu["model"],str)
                or select_model(dict(npu,models=npu["loaded"]))!=npu["model"] or not npu["model"]):
            raise ValueError("placement")
        if "gpu" not in data:
            return single_summary(data["rows"])
        gpu=data["gpu"]
        layers={"Qwen3-4B-Q4_K_M":37,"Qwen4-35B-A3B-Q4_K_M":41}
        if (gpu["ready"] is not True or gpu["workload"]!="analysis"
                or type(gpu["layers"]) is not int or gpu["layers"]!=layers[gpu["model"]]):
            raise ValueError("placement")
        return summary(data["rows"])
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return dict(status="invalid-report")


def select_model(info):
    matches = [r["id"] for r in info["models"] if r["placement"]=="lemonade:npu" and r["downloaded"] is True]
    if info["available"] is True and info["family"]=="XDNA2" and len(matches)==1:
        return matches[0]
    return None


def readiness(info):
    if not info["available"]:
        return "npu-unavailable"
    if info["family"]!="XDNA2":
        return "need-xdna2"
    flm = info["recipes"].get("flm",{})
    if not info["models"]:
        if flm.get("state") in ("installable","update_required"):
            return "install-flm" if flm["state"]=="installable" else "update-flm"
        if flm.get("state")=="action_required":
            return "flm-action-required"
        return "no-eligible-model"
    if not any(r["downloaded"] for r in info["models"]):
        return "download-model"
    if not any(r["placement"] for r in info["models"]):
        return "load-model"
    return "need-one-local-xdna2-npu-model"


def emit(record):
    print(json.dumps(record,allow_nan=False),flush=True)


def open_gpu(stack,moe,check=False,*,text_draft=False):
    """Run only as the GPU account. Do not copy exception messages or paths."""
    import ggml_field as g
    import hip_field
    from reference_service import Unavailable
    threads = min(8,hip_field.cpu_limit())
    name = g.MOE if moe else g.DENSE
    info = dict(ready=False,model=name,workload="analysis",threads=threads)
    folder = g.gpu_plugins.discover(ROOT).get(("ggml",*g.TARGET[:2]))
    if not folder or (moe and not g.gpu_plugins.qwen4_capable(folder)):
        return None,dict(info,reason="moeplugin" if folder else "binary")
    config = Path("/etc/sysconfig/stratotensor-studio")
    try:
        stack.enter_context(hip_field.options(False,threads,config,ceiling=40960 if moe else 4096))
    except (OSError,ValueError):
        return None,dict(info,reason="policy")
    try:
        payload = g.installed_bytes(STATE,name)
    except FileNotFoundError:
        return None,dict(info,reason="missing-weights")
    except OSError:
        return None,dict(info,reason="storage")
    admission = info["admission"] = {}
    binary = folder/"strato-ggml"
    try:
        if check:
            import tempfile
            from studio_bundled import hip_device,hip_environment
            with tempfile.TemporaryDirectory() as tmp:
                hip_device(tmp,hip_environment(tmp,g.TARGET[2]),payload=payload,state=STATE,
                           arch=g.TARGET[1],moe=moe,binary=binary,diagnostics=admission)
            return None,dict(info,budgetOK=True)
        gpu = g.Direct(STATE,name,threads,target=g.TARGET,binary=binary,digest=None,
                       payload=payload,sampling="graph",audit=(512,False),diagnostics=admission,
                       **({"text_draft": True} if text_draft else {}))
    except g.HipBenchmarkError as exc:
        reason = str(exc).removeprefix("benchmark-hip-")
        return None,dict(info,reason=reason if reason in exc.reasons else "startup")
    except ValueError:
        return None,dict(info,reason="policy")
    except Unavailable:
        return None,dict(info,reason="weights")
    except OSError:
        return None,dict(info,reason="storage")
    stack.callback(gpu.close)
    if gpu.layers!=(41 if moe else 37) or not 0<gpu.buffer_mib<=1048576:
        return None,dict(info,reason="placement")
    return gpu,dict(info,ready=True,layers=gpu.layers)


def worker(kind, moe=False, check=False):
    import pwd
    if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name != USERS[kind] or not sys.flags.isolated:
        raise ValueError("account")
    sys.path.insert(0,str(ROOT/"tools"))
    import activity
    import benchmark_cases
    with ExitStack() as stack:
        if kind=="npu":
            import npu_plugins
            report = dict(nodes=[n for n in activity.nodes() if n["node"].startswith("accel")],
                          plugin="lemonade" in npu_plugins.discover())
            if not report["plugin"]:
                emit(dict(ready=False,reason="plugin",**report))
                return
            sys.path.insert(0,str(ROOT/"plugins/npu-lemonade"))
            import worker as adapter
            provider = adapter.Lemonade("lemonade","http://127.0.0.1:13305/v1")
            try:
                info = provider.inspect_npu()
            except (ValueError,OSError,RuntimeError,KeyError,AttributeError):
                emit(dict(ready=False,reason="daemon-or-catalog",**report))
                return
            name = select_model(info)
            report.update(family=info["family"],available=info["available"],recipes=info["recipes"],
                          memlock=info.get("memlock"), eligibleCount=len(info["models"]),
                          downloaded=[r["id"] for r in info["models"] if r["downloaded"]][:16],
                          loaded=[r for r in info["models"] if r["placement"]][:8])
            if not name:
                report["eligible"]=[r["id"] for r in info["models"]][:16]
                emit(dict(ready=False,reason=readiness(info),**report))
                return
            messages,_ = benchmark_cases.task("italian",None)
            sample = adapter.service_counters
            def generate():
                reply = provider.complete(name,"lemonade:npu",messages,64)
                if not reply["text"].strip():
                    raise ValueError("empty response")
                return dict(input=reply["prompt_tokens"],generated=reply["native_generated_tokens"],
                            promptTps=reply.get("prompt_tps"),decodeTps=reply.get("response_tps"),
                            digest=hashlib.sha256(reply["text"].encode()).hexdigest(),stop=reply["finish_reason"])
            emit(dict(ready=True,model=name,workload="italian",**report))
        else:
            gpu,info = open_gpu(stack,moe,check)
            emit(info)
            if gpu is None:
                return
            import ggml_field as g
            def sample():
                try:
                    clients=activity.counters(gpu.process.pid)[2]
                except (OSError,ValueError,IndexError):
                    return {}
                return {k:v for k,v in clients.items() if k[:2]==("gpu","amdgpu")}
            def generate():
                _,row = g.direct(gpu,"analysis")
                return dict(input=row["promptTokens"],generated=row["decisions"],
                            digest=row["output"],stop=row["stop"])
        for line in sys.stdin:
            if line not in ("go\n","sample\n"):
                break
            before=sample()
            if kind=="npu":
                initial=adapter.device_commands()
            window=nullcontext()
            if line=="sample\n":
                window=(_sample_window(kind,adapter.device_commands,adapter.command_delta) if kind=="npu"
                        else _sample_window(kind,sample,delta))
            with window as detail:
                start=time.monotonic_ns()
                row=generate()
                end=time.monotonic_ns()
            if detail is not None:
                row["window"]=dict(detail) or None
            if kind=="npu":
                row["deviceCommands"]=adapter.command_delta(initial,adapter.device_commands())
            row.update(start=start,end=end,engineMs=delta(before,sample()))
            emit(row)


def receive(proc):
    if not select.select([proc.stdout],[],[],360)[0]:
        raise TimeoutError
    raw=proc.stdout.readline(32769)
    if len(raw)>32768 or not raw.endswith(b"\n"):
        raise ValueError("invalid agent record")
    value=json.loads(raw)
    if not isinstance(value,dict) or "failed" in value:
        raise ValueError("agent failed")
    return value


@contextmanager
def child(kind,moe=False,*,check=False):
    # The supervisor never loads a model, imports plugin code or contacts a daemon.
    source=Path(__file__).read_text()
    command=["/usr/sbin/runuser","-u",USERS[kind],"--","/usr/bin/python3","-IB","-c",source,"--worker",kind]
    if moe and kind=="gpu":
        command.append("--check-moe" if check else "--moe")
    proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          cwd="/",env=dict(PATH="/usr/sbin:/usr/bin",LC_ALL="C.UTF-8"),start_new_session=True)
    try:
        yield proc
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdout.close()


def start(proc, sampled=False):
    proc.stdin.write(b"sample\n" if sampled else b"go\n")
    proc.stdin.flush()


def trial(pair,moe=False,*,preflight=False,sampled=False,check_gpu=False):
    import pwd
    report=dict(schema="studio-xdna-pair-1",stage="installation",status="incomplete",rows=[])
    try:
        report["nodes"] = [p.name for p in Path("/dev/accel").glob("accel*") if re.fullmatch("accel[0-9]+",p.name)]
        report["plugin"]=(ROOT/"plugins/npu-lemonade/worker.py").is_file()
        report["source"]=(ROOT/"COMMIT").read_text().strip()
        if not re.fullmatch("[a-f0-9]{40}",report["source"]):
            raise ValueError("invalid source")
        with ExitStack() as stack:
            agents={}
            kinds = ("gpu",) if check_gpu else ("npu","gpu") if pair else ("npu",)
            for kind in kinds:
                report["stage"]=kind+"-account"
                if pwd.getpwnam(USERS[kind]).pw_uid==0:
                    raise ValueError("account")
                report["stage"]=kind+"-ready"
                agent=child(kind,moe,check=True) if check_gpu else child(kind,moe)
                proc=agents[kind]=stack.enter_context(agent)
                info=report[kind]=receive(proc)
                if check_gpu:
                    if info.get("budgetOK") is True:
                        report["status"]="budget-ok"
                        report.pop("stage")
                    return report
                if info.get("ready") is not True:
                    return report
                if preflight:
                    # No generation. The worker exits on stdin EOF.
                    report["status"]="catalog-ready"
                    report.pop("stage")
                    return report
                report["stage"]=kind+"-warm"
                start(proc)
                receive(proc)
            if not pair:
                report["stage"]="npu-activity"
                for _ in range(3):
                    start(agents["npu"])
                    report["rows"].append(receive(agents["npu"]))
                report.update(single_summary(report["rows"]))
            else:
                report["stage"]="paired"
                report["sampled"]=sampled
                for i,mode in enumerate(ORDER):
                    row=dict(mode=mode)
                    print(i+1,mode,file=sys.stderr,flush=True)
                    for k in (("gpu","npu") if i%2==0 else ("npu","gpu")):
                        start(agents[k],sampled)
                        if mode=="serial":
                            row[k]=receive(agents[k])
                    if mode=="parallel":
                        for k in USERS:
                            row[k]=receive(agents[k])
                    report["rows"].append(row)
                report.update(summary(report["rows"]))
            report.pop("stage")
    except (OSError,KeyError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        report["error"]=type(exc).__name__
    return report


def pair_notice(result):
    """Keep stdout machine-readable even when the report goes to a file."""
    timing=result.get("requestTiming",{})
    if "serial" not in timing or result.get("status") not in ("observed","inconclusive"):
        return
    a,b=timing["serial"],timing["parallel"]
    print(f"8 pairs complete. Median wall time {a['pairMs']:.2f} ms serial, "
          f"{b['pairMs']:.2f} ms parallel.",file=sys.stderr)
    print(f"GPU decisions/s {a['gpuWallDecisionsPerSecond']:.2f} -> {b['gpuWallDecisionsPerSecond']:.2f}. "
          f"NPU tokens/s {a['npuWallTokensPerSecond']:.2f} -> {b['npuWallTokensPerSecond']:.2f} "
          "(whole calls).",file=sys.stderr)
    if "parallelWindowsWithDeviceActivity" in result:
        print(f"Device activity in {result['parallelWindowsWithDeviceActivity']}/4 parallel windows.",
              file=sys.stderr)
    if result["status"]=="inconclusive":
        samples=result["engineSamples"]
        print(f"Exit 2. Incomplete engine timing (GPU {samples['gpu']}/8, NPU {samples['npu']}/8). "
              "Request timings remain available.",file=sys.stderr)


if __name__=="__main__":
    if sys.argv[1:]==["--analyze"]:
        result=analyze(sys.stdin.buffer)
        emit(result)
        pair_notice(result)
        sys.exit(0 if result["status"]=="observed" else 2)
    if sys.argv[1:] in (["--worker","npu"],["--worker","gpu"],["--worker","gpu","--moe"],
                       ["--worker","gpu","--check-moe"]):
        try:
            check = "--check-moe" in sys.argv
            worker(sys.argv[2],check or "--moe" in sys.argv,check)
        except Exception as exc:
            emit(dict(failed=type(exc).__name__))
            sys.exit(1)
    else:
        if os.getuid()!=0 or not sys.flags.isolated or sys.argv[1:] not in (
                [],["--preflight"],["--check-moe"],["--pair"],["--pair-moe"],["--pair","--sample"],["--pair-moe","--sample"]):
            raise SystemExit("Use /usr/bin/python3 -IB xdna_pair.py [--preflight|--check-moe|--pair|--pair-moe] [--sample] as root")
        os.umask(0o077)
        check = sys.argv[1:]==["--check-moe"]
        result=trial("--pair" in sys.argv or "--pair-moe" in sys.argv,check or "--pair-moe" in sys.argv,
                     check_gpu=check,
                     preflight="--preflight" in sys.argv,sampled="--sample" in sys.argv)
        emit(result)
        pair_notice(result)
        sys.exit(0 if result["status"] in ("catalog-ready","budget-ok","observed") else 2)
