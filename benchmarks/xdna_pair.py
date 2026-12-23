# SPDX-License-Identifier: EUPL-1.2
"""Read-only Linux XDNA check and independent HIP/NPU throughput trial."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import math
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


def single_summary(rows):
    if len(rows)!=3:
        return dict(status="incomplete")
    if len({tuple(r[k] for k in ("input","generated","digest","stop")) for r in rows})!=1:
        return dict(status="different-output", engine="npu")
    if any(type(r[k]) is not int or r[k]<=0 for r in rows for k in ("start","end","generated","input")):
        return dict(status="invalid-sample")
    if (any(not 0<r["end"]-r["start"]<210*10**9 for r in rows)
            or any(a["end"]>b["start"] for a,b in zip(rows,rows[1:]))):
        return dict(status="invalid-clock")
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in (r["engineMs"] for r in rows)):
        return dict(status="inconclusive", engine="npu")
    return dict(status="observed",
                medianCallMs=median((r["end"]-r["start"])/1e6 for r in rows),
                medianWallTokensPerSecond=median(r["generated"]*1e9/(r["end"]-r["start"]) for r in rows))


def summary(rows):
    if [r["mode"] for r in rows] != list(ORDER):
        return {"status":"incomplete"}
    for kind in USERS:
        if len({tuple(r[kind][k] for k in ("input","generated","digest","stop")) for r in rows}) != 1:
            return dict(status="different-output", engine=kind)
    for i,r in enumerate(rows):
        a,b = r["gpu"],r["npu"]
        if any(type(x) is not int or x<=0 for x in (a["start"],a["end"],b["start"],b["end"])):
            return dict(status="invalid-clock")
        if any(not 0<x["end"]-x["start"]<210*10**9 for x in (a,b)):
            return dict(status="invalid-clock")
        start,end = min(a["start"],b["start"]),max(a["end"],b["end"])
        overlap = max(0,min(a["end"],b["end"])-max(a["start"],b["start"]))
        if ((overlap>0) != (r["mode"]=="parallel") or
                (r["mode"]=="serial" and (a["start"]<b["start"]) != (i%2==0))):
            return dict(status="schedule-mismatch")
        r.update(pairMs=(end-start)/1e6, requestOverlapMs=overlap/1e6)
        for kind in USERS:
            value = r[kind]["engineMs"]
            if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
                return dict(status="inconclusive", engine=kind)
    def times(mode):
        group = [r for r in rows if r["mode"]==mode]
        return dict(pairMs=median(r["pairMs"] for r in group),
                    gpuCallMs=median((r["gpu"]["end"]-r["gpu"]["start"])/1e6 for r in group),
                    npuCallMs=median((r["npu"]["end"]-r["npu"]["start"])/1e6 for r in group))
    serial,parallel = times("serial"),times("parallel")
    return dict(status="observed",serial=serial,parallel=parallel,
                pairThroughputRatio=serial["pairMs"]/parallel["pairMs"],
                gpuCallRatio=parallel["gpuCallMs"]/serial["gpuCallMs"])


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


def worker(kind, moe=False):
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
            import ggml_field as g
            import hip_field
            threads = min(8,hip_field.cpu_limit())
            name = g.MOE if moe else g.DENSE
            config = Path("/etc/sysconfig/stratotensor-studio")
            stack.enter_context(hip_field.options(False,threads,config,ceiling=40960 if moe else 4096))
            folder = g.gpu_plugins.discover(ROOT)[("ggml","hip","gfx1151")]
            if moe and not g.gpu_plugins.qwen4_capable(folder):
                raise ValueError("plugin")
            gpu = g.Direct(STATE,name,threads,target=g.TARGET,binary=folder/"strato-ggml",
                           digest=None,payload=g.installed_bytes(STATE,name),sampling="graph",audit=(512,False))
            stack.callback(gpu.close)
            if gpu.layers!=(41 if moe else 37) or not 0<gpu.buffer_mib<=1048576:
                raise ValueError("placement")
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
            emit(dict(ready=True,model=name,workload="analysis",layers=gpu.layers,threads=threads))
        for line in sys.stdin:
            if line!="go\n":
                break
            before=sample()
            if kind=="npu":
                initial=adapter.device_commands()
            start=time.monotonic_ns()
            row=generate()
            end=time.monotonic_ns()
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
def child(kind,moe=False):
    # The supervisor never loads a model, imports plugin code or contacts a daemon.
    source=Path(__file__).read_text()
    command=["/usr/sbin/runuser","-u",USERS[kind],"--","/usr/bin/python3","-IB","-c",source,"--worker",kind]
    if moe and kind=="gpu":
        command.append("--moe")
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


def start(proc):
    proc.stdin.write(b"go\n")
    proc.stdin.flush()


def trial(pair,moe=False,*,preflight=False):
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
            for kind in (("npu","gpu") if pair else ("npu",)):
                report["stage"]=kind+"-account"
                if pwd.getpwnam(USERS[kind]).pw_uid==0:
                    raise ValueError("account")
                report["stage"]=kind+"-ready"
                proc=agents[kind]=stack.enter_context(child(kind,moe))
                info=report[kind]=receive(proc)
                if info.get("ready") is not True:
                    return report
                if preflight:
                    # Report the catalog state only. The worker exits on stdin EOF.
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
                for i,mode in enumerate(ORDER):
                    row=dict(mode=mode)
                    print(i+1,mode,file=sys.stderr,flush=True)
                    for k in (("gpu","npu") if i%2==0 else ("npu","gpu")):
                        start(agents[k])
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


if __name__=="__main__":
    if sys.argv[1:] in (["--worker","npu"],["--worker","gpu"],["--worker","gpu","--moe"]):
        try:
            worker(sys.argv[2],"--moe" in sys.argv)
        except Exception as exc:
            emit(dict(failed=type(exc).__name__))
            sys.exit(1)
    else:
        if os.getuid()!=0 or not sys.flags.isolated or sys.argv[1:] not in ([],["--preflight"],["--pair"],["--pair-moe"]):
            raise SystemExit("Use /usr/bin/python3 -IB xdna_pair.py [--preflight|--pair|--pair-moe] as root")
        os.umask(0o077)
        result=trial("--pair" in sys.argv or "--pair-moe" in sys.argv,"--pair-moe" in sys.argv,
                     preflight="--preflight" in sys.argv)
        emit(result)
        sys.exit(0 if result["status"] in ("catalog-ready","observed") else 2)
