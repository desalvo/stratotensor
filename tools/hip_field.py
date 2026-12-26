# SPDX-License-Identifier: EUPL-1.2
"""Read-only, offline gfx1151 check for the packaged native worker."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import benchmark_cases
import device_memory
import gpu_plugins
from qwen_download import LARGE, location
from reference_service import ResidentModel, cpu_limit, pack_messages
from studio_models import NATIVE_QWEN, check_panel_memory, projection_metrics

TARGET = ("hip", "gfx1151", 0)
ORDER = {"long": ("cpu", "serial", "control", "tiled"),
         "repeat": ("cpu", "serial", "control", "tiled", "tiled", "control")}


PRECISION_TRIALS = ("prefill", "fast", "auto")
PRECISION_ORDER = ("cpu", "control", *PRECISION_TRIALS, "control")
TILE_ORDER = ("cpu","fast","wide","shared","auto","fast")
INPUT_TRIALS = ("reuse","quad","stage")
INPUT_ORDER = ("cpu","shared",*INPUT_TRIALS,"shared")
HYBRID_TRIALS = ("hybrid","oct","stagewide","stagequad")
HYBRID_ORDER = ("cpu","quad","stage",*HYBRID_TRIALS,"stage","quad")
TILE_PROFILES = {"tiles":("wide","shared"),"inputs":INPUT_TRIALS,"hybrid":HYBRID_TRIALS}
TILE_CASES = ("long","count","analysis")


@contextmanager
def options(tiled, threads, config, precision="accurate", *, ceiling=4096):
    # This CLI owns the process. Do not source shell content or import secrets.
    changes = {"STRATO_HIP_"+k:"1" for k in ("FFN", "GRAPHS", "PROFILE", "LANE8",
               "MAPPED_INPUT", "MAPPED_OUTPUT", "PIPELINE")}
    # All historical control arms count the same projections. Accurate
    # last-layer pruning changes that count while the fused arm cannot prune.
    changes.update(STRATO_GPU_PRUNE_PREFILL="0", STRATO_GPU_WAVE32="1", STRATO_RESIDENT_BPE="1",
                   STRATO_HIP_PRECISION=precision, STRATO_HIP_ATTENTION_THREADS=str(threads),
                   STRATO_HIP_PREFILL_FFN=str(int(tiled)))
    limits = device_memory.policy()
    reserve,cap = limits["reserveMiB"],limits["operatorMiB"] or ceiling
    if config.is_file():
        for line in config.read_text().splitlines():
            match = re.match(r"^\s*STRATO_GPU_(MAX|RESERVE)_MIB\s*=(.*)$",line)
            if not match:
                continue
            raw=match[2].strip()
            if not re.fullmatch(r"[0-9]{1,7}",raw) or int(raw)>device_memory.MAX_MIB:
                raise ValueError("invalid memory policy")
            if match[1]=="MAX":
                cap=min(cap,int(raw) or ceiling)
            else:
                reserve=max(reserve,int(raw))
    changes.update(STRATO_GPU_MAX_MIB=str(min(ceiling,cap)),STRATO_GPU_RESERVE_MIB=str(reserve))
    old={key:os.environ.get(key) for key in changes}
    try:
        os.environ.update(changes)
        yield
    finally:
        for key,value in old.items():
            if value is None:
                os.environ.pop(key,None)
            else:
                os.environ[key]=value


def check_kernels(binary,state):
    memory=device_memory.probe(binary,0,state=state,arch="gfx1151")
    if memory["budgetMiB"]<16:
        raise ValueError("insufficient test budget")
    test=subprocess.run([binary,"0","16"],text=True,capture_output=True,timeout=180,check=True)
    identity=json.loads(test.stdout.splitlines()[0])
    if not isinstance(identity,dict):
        raise ValueError("invalid bench identity")
    rows=[json.loads(line) for line in test.stderr.splitlines() if line.startswith("{")]
    if not all(isinstance(item,dict) for item in rows):
        raise ValueError("invalid bench data")
    tiles=next((x for x in rows if "prefill_tests" in x),{})
    steps=next((x for x in rows if "ffn_tests" in x),{})
    if (identity.get("architecture")!="gfx1151" or identity.get("device")!=0 or
            identity.get("mapped_input") != 1 or identity.get("mapped_output") != 1 or
            tiles.get("prefill_tests")!=10 or tiles.get("prefill_fused")!=10 or
            tiles.get("prefill_positions")!=86 or steps.get("ffn_tests")!=5 or
            steps.get("fused")!=5 or steps.get("graphs")!=5 or steps.get("equal_within_tolerance") is not True):
        raise ValueError("incomplete handoff from bench")
    return dict(prefillTiles=10,layerPositions=86,decodeSteps=5,
                graphs=steps["graphs"],withinTolerance=True)


def sample(stop, devices, rows):
    while not stop.is_set():
        for index,path in enumerate(devices):
            for field in ("gpu_busy_percent","mem_busy_percent"):
                value=device_memory.number(path/field)
                if value is not None and 0<=value<=100:
                    rows.append((time.perf_counter(),index,field,value))
        stop.wait(.25)


def phases(rows, start, first, end):
    grouped={}
    for stamp,card,field,value in rows:
        if start<=stamp<=end:
            phase="throughFirstToken" if stamp<=first else "decode"
            grouped.setdefault((card,field,phase),[]).append(value)
    return [dict(board=i,counter=field,phase=phase,samples=len(values),
                 mean=round(statistics.mean(values),2),peak=max(values))
            for (i,field,phase),values in grouped.items()]


def capture(engine, name, frame, devices, reference=None, workload="long"):
    budget=benchmark_cases.CASES[workload][1]
    events=[]
    stop=threading.Event()
    sampler=threading.Thread(target=sample,args=(stop,devices,events),daemon=True)
    sampler.start()
    try:
        start=time.perf_counter()
        row=engine.generate("chatml",frame,budget)
        end=time.perf_counter()
    finally:
        stop.set()
        sampler.join(2)
    if sampler.is_alive():
        raise TimeoutError("board counters")
    ids,tokens=row["prompt_token_ids"],row["tokens"]
    duration=end-start
    first=row["encode_seconds"]+row["first_token_seconds"]
    decode=row["decode_seconds"]
    if ((workload=="long" and len(ids)!=1016) or not 1<=len(ids)<=2048-budget or not 1<=len(tokens)<=budget or
            row["finish_reason"]!=("eos" if tokens[-1]==engine.eos else "length") or
            (tokens[-1]!=engine.eos and len(tokens)!=budget) or engine.eos in tokens[:-1] or
            not 0<first<=duration+.001 or not 0<=decode<=duration+.001):
        raise ValueError("unexpected workload")
    record=dict(profile=name,callSeconds=duration,firstMs=1000*first,
                tokens=len(tokens),promptTokens=len(ids),finishReason=row["finish_reason"],
                callTPS=len(tokens)/duration,decodeTPS=(len(tokens)-1)/decode if decode else None,
                sequence=hashlib.sha256(str([ids,tokens]).encode()).hexdigest(),
                outputDigest=hashlib.sha256(row["text"].encode()).hexdigest(),
                boardSamples=phases(events,start,start+first,end))
    if reference is not None:
        if name=="cpu":
            reference.extend(tokens)
        record["firstDifferentToken"]=first_difference(reference,tokens)
        record["promptDigest"]=hashlib.sha256(str(ids).encode()).hexdigest()
    if name!="cpu":
        if any(type(row.get(key)) not in (int,float) or not math.isfinite(row[key]) or row[key]<0
               for key in ("gpu_wait_seconds","gpu_submit_seconds")):
            raise ValueError("unexpected worker timing")
        info=engine.worker.ready_info
        record.update(projection_metrics(row),gpuBytes=info["device_weight_payload_bytes"],
                      gpuWorkspace=info["device_workspace_bytes"],runtime=info["hip_runtime_version"],
                      driver=info["hip_driver_version"],gpuProjections=row["gpu_projections"],
                      gpuLaunches=row["gpu_launches"],waitMs=row["gpu_wait_seconds"]*1000,
                      submitMs=row["gpu_submit_seconds"]*1000)
    return record


def first_difference(reference, actual):
    """One-based position, including the first missing token after an early stop."""
    for position,(expected,observed) in enumerate(zip(reference,actual),1):
        if expected!=observed:
            return position
    if len(reference)!=len(actual):
        return min(len(reference),len(actual))+1
    return None


def precision_comparison(rows,threads):
    if tuple(r["profile"] for r in rows)!=PRECISION_ORDER:
        return "missing-profile",{}
    cpu,before,*trials,after=rows
    controls=(before,after)
    def identical(row):
        return (row["tokens"]==cpu["tokens"]==192 and row["firstDifferentToken"] is None and
                all(row[k]==cpu[k] for k in ("sequence","promptDigest","outputDigest","finishReason")))
    def execution(row):
        # Shape calibration adds launches. Reduced modes without graphs omit
        # the small intermediate workspace. Require identical resident weights.
        return (all(row[k]==before[k] for k in ("gpuBytes","runtime","driver","gpuProjections"))
                and row["gpuBytes"]>0 and row["gpuProjections"]==304356
                and row["gpuAttentionThreads"]==threads and row["gpuAttentionTiled"]
                and row["gpuIntervals"]==row["gpuSyncs"] and row["gpuEventMs"]>0
                and not row["gpuGraphFailures"] and not row["gpuPrefillFused"]
                and row["gpuFused"]==row["gpuGraphRuns"]==
                (6876 if row["profile"] in ("control","prefill") else 0))
    def reduced(row):
        return row["gpuFP32"]+row["gpuINT8"]+row["gpuWMMA"]
    if not all(identical(r) and execution(r) and not reduced(r) for r in controls):
        return "invalid-control",{}
    baseline=statistics.mean(r["callSeconds"] for r in controls)
    details=dict(controlSeconds=baseline,controlDriftPercent=100*(after["callSeconds"]/before["callSeconds"]-1),
                 candidates={})
    for row in trials:
        profile=row["profile"]
        result={}
        if not identical(row):
            result["status"]="different-output"
        elif not execution(row) or (profile!="auto" and (row["gpuINT8"] or row["gpuWMMA"])):
            result["status"]="unexpected-execution"
        elif not row["gpuChecks"] or reduced(row)<=row["gpuChecks"]:
            # Calibration alone always returns the accurate result.
            result["status"]="no-sustained-reduced-path"
        else:
            result.update(status="matched",callTimeRatio=baseline/row["callSeconds"],
                          firstTokenMsSaved=statistics.mean(r["firstMs"] for r in controls)-row["firstMs"])
        details["candidates"][profile]=result
    ok=all(r["status"]=="matched" for r in details["candidates"].values())
    return ("matched" if ok else "partial"),details


def check_tiles(binary,mode):
    test=subprocess.run([binary,"0","16","--tiles"],text=True,capture_output=True,timeout=180,
                        check=True,env=dict(os.environ,STRATO_HIP_PRECISION=mode))
    row=json.loads(test.stdout.splitlines()[-1])
    cases=16 if mode in (*INPUT_TRIALS,*HYBRID_TRIALS) else 12
    checks=32 if mode in ("stage",*HYBRID_TRIALS) else 29 if mode in INPUT_TRIALS else 24
    if row!=dict(tile_mode=mode,cases=cases,checks=checks,retained=cases):
        raise ValueError("incomplete tile tests")
    return row


def input_path(row,used,control):
    # Qwen3 4B, 36 layers, four groups per layer, one output head per token.
    # The long request calibrates seven single-position shapes. The next
    # requests reuse those decisions, including the output head.
    fast,wide,shared,reuse,quad,staged=used[:6]
    single=145*row["tokens"]-144-(7 if row["workload"]=="long" else 0)
    remainder=row["promptTokens"]%16
    if remainder==1:
        single+=144
    tail=2<=remainder<=4
    name=row["profile"]
    if wide or single<=0 or row["gpuLaunches"]!=row["gpuSyncs"]:
        return False
    if name in HYBRID_TRIALS:
        octet,stage_quad,stage_wide=used[6:]
        if fast or shared or reuse or row["gpuStageSingle"]:
            return False
        # The quad control uses fast on short tails and shared on full tiles.
        large=control["gpuSharedUsed"]
        small=control["gpuFastUsed"]
        return (quad==single*(name in ("hybrid","stagewide")) and
                octet==single*(name=="oct") and stage_quad==single*(name=="stagequad") and
                stage_wide==large*(name=="stagewide") and staged==small+large-stage_wide)
    if any(used[6:]):
        return False
    if name=="stage":
        return (staged==sum(used) and row["gpuStageSingle"]==single and staged>single)
    if staged or row["gpuStageSingle"] or not shared:
        return False
    if name=="shared":
        fast-=single
    if reuse!=(single if name=="reuse" else 0) or quad!=(single if name=="quad" else 0):
        return False
    return 0<fast<=144 if tail else fast==0


def hybrid_result(cpu,controls,trials,check):
    # Both control pairs must agree with CPU and execute the intended paths.
    if any(check(r)!="matched" for pair in controls for r in pair):
        return dict(status="invalid-control")
    result=dict(status="matched",controls={},candidates={})
    for a,b in controls:
        result["controls"][a["profile"]]=dict(
            seconds=(a["callSeconds"]+b["callSeconds"])/2,
            driftPercent=100*(b["callSeconds"]/a["callSeconds"]-1),
            firstMs=(a["firstMs"]+b["firstMs"])/2,
            decodeTPS=statistics.harmonic_mean([a["decodeTPS"],b["decodeTPS"]]))
    best=min(result["controls"].values(),key=lambda c:c["seconds"])
    for row in trials:
        status=check(row)
        entry=dict(status=status)
        if status=="matched":
            entry.update(callRatioVsBestControl=best["seconds"]/row["callSeconds"],
                         callRatioVsCPU=cpu["callSeconds"]/row["callSeconds"],
                         firstMsSavedVsStage=result["controls"]["stage"]["firstMs"]-row["firstMs"],
                         decodeRatioVsQuad=row["decodeTPS"]/result["controls"]["quad"]["decodeTPS"])
        else:
            result["status"]="partial"
        result["candidates"][row["profile"]]=entry
    return result


def tile_case(rows,threads,inputs=False,hybrid=False):
    cpu,before,*trials,after=rows
    counts=("gpuFastUsed","gpuWideUsed","gpuSharedUsed")
    if inputs:
        counts+=("gpuReuseUsed","gpuQuadUsed","gpuStageUsed")
    if hybrid:
        counts+=("gpuOctUsed","gpuStageQuadUsed","gpuStageWideUsed")
    def check(row):
        if (row["firstDifferentToken"] is not None or any(row[k]!=cpu[k] for k in
                ("sequence","promptDigest","outputDigest","finishReason","tokens","promptTokens"))):
            return "different-output"
        used=[row[k] for k in counts]
        # Staged profiles allocate a second FP32 input buffer (16 x 9728).
        extra=16*9728*4 if row["profile"] in ("stage",*HYBRID_TRIALS) else 0
        if hybrid and (not row["decodeTPS"] or not math.isfinite(row["decodeTPS"]) or row["decodeTPS"]<0):
            return "missing-decode"
        if (any(row[k]!=before[k] for k in ("gpuBytes","runtime","driver"))
                or row["gpuWorkspace"]!=before["gpuWorkspace"]+extra
                or row["gpuBytes"]<=0 or row["gpuAttentionThreads"]!=threads or not row["gpuAttentionTiled"]
                or row["gpuProjections"]!=252*(row["promptTokens"]+row["tokens"]-1)+row["tokens"]
                or row["gpuIntervals"]!=row["gpuSyncs"] or row["gpuEventMs"]<=0
                or row["gpuFused"] or row["gpuINT8"] or row["gpuWMMA"]
                or row["gpuFP32"]!=sum(used)+row["gpuChecks"] or row["gpuRejected"]):
            return "unexpected-execution"
        if inputs:
            if (row["gpuBytes"]!=2490539520 or row["gpuWorkspace"]!=10346496+extra or
                    row["gpuLaunches"]-row["gpuChecks"]!=before["gpuLaunches"]-before["gpuChecks"] or
                    sum(used)!=sum(before[k] for k in counts) or row["gpuChecks"]<=0):
                return "unexpected-execution"
            return "matched" if input_path(row,used,before) else "missing-kernel"
        if row["profile"]=="auto":
            return "matched" if sum(used) else "reference-only"
        expected={"fast":0,"wide":1,"shared":2}[row["profile"]]
        if not used[expected] or any(value and i not in (0,expected) for i,value in enumerate(used)):
            return "missing-kernel"
        return "matched"
    if hybrid:
        return hybrid_result(cpu,((before,after),(trials[0],trials[-1])),trials[1:-1],check)
    if check(before)!="matched" or check(after)!="matched":
        return dict(status="invalid-control")
    baseline=(before["callSeconds"]+after["callSeconds"])/2
    first=(before["firstMs"]+after["firstMs"])/2
    result=dict(status="matched",candidates={},
                controlDriftPercent=100*(after["callSeconds"]/before["callSeconds"]-1))
    result["sharedSeconds" if inputs else "fastSeconds"]=baseline
    for row in trials:
        status=check(row)
        entry=dict(status=status)
        if status=="matched":
            entry.update(callTimeRatio=baseline/row["callSeconds"],firstTokenMsSaved=first-row["firstMs"])
            if inputs and all(r["decodeTPS"] for r in (before,after,row)):
                entry["decodeRateRatio"]=row["decodeTPS"]/statistics.harmonic_mean(
                    (before["decodeTPS"],after["decodeTPS"]))
        else:
            result["status"]="partial"
        result["candidates"][row["profile"]]=entry
    return result


def tile_comparison(rows,threads,order=TILE_ORDER):
    if [(r["profile"],r["workload"]) for r in rows]!=[(n,w) for n in order for w in TILE_CASES]:
        return "missing-profile",{}
    cases={w:tile_case([r for r in rows if r["workload"]==w],threads,order in (INPUT_ORDER,HYBRID_ORDER),
                       order==HYBRID_ORDER) for w in TILE_CASES}
    return ("matched" if all(c["status"]=="matched" for c in cases.values()) else "partial"),cases


def compare(rows,order,threads=None):
    if tuple(r["profile"] for r in rows)!=order or not rows:
        return "missing-profile"
    if len({(r["sequence"],r["outputDigest"],r["finishReason"]) for r in rows})!=1:
        return "different-output"
    if any(r["tokens"]!=192 for r in rows):
        return "short-generation"
    gpu=rows[1:]
    placement=("gpuBytes","gpuWorkspace","runtime","driver","gpuProjections","gpuLaunches")
    if len({tuple(r[k] for k in placement) for r in gpu})!=1:
        return "placement-changed"
    if (gpu[0]["gpuAttentionTiled"] or gpu[0]["gpuAttentionThreads"] or
            len({r["gpuAttentionThreads"] for r in gpu[1:]})!=1 or
            (threads is not None and gpu[1]["gpuAttentionThreads"]!=threads) or
            any(not r["gpuAttentionTiled"] or not r["gpuAttentionThreads"] for r in gpu[1:])):
        return "unexpected-attention"
    for r in gpu:
        tiled=r["profile"]=="tiled"
        if (r["gpuPrefillFused"]!=(2304 if tiled else 0)
                or r["gpuPrefillPositions"]!=(36576 if tiled else 0)
                or r["gpuFused"]-r["gpuPrefillFused"]!=6876):
            return "partial-fusion"
        if (r["gpuGraphRuns"]!=r["gpuFused"] or r["gpuGraphFailures"] or
                r["gpuIntervals"]!=r["gpuSyncs"] or not r["gpuEventMs"]>0):
            return "incomplete-events-or-graphs"
    if len({r["gpuSyncs"]+r["gpuPrefillFused"] for r in gpu})!=1:
        return "unexpected-waits"
    return "matched"


def summary(rows):
    def median(profile,key):
        return statistics.median(r[key] for r in rows if r["profile"]==profile)
    return dict(serialSeconds=median("serial","callSeconds"),
                serialToThreadedRatio=median("serial","callSeconds")/median("control","callSeconds"),
                controlSeconds=median("control","callSeconds"),tiledSeconds=median("tiled","callSeconds"),
                firstTokenMsSaved=median("control","firstMs")-median("tiled","firstMs"),
                waitsSaved=median("control","gpuSyncs")-median("tiled","gpuSyncs"),
                callTimeRatio=median("control","callSeconds")/median("tiled","callSeconds"))


def run(mode,root,binaries,state):
    threads=min(cpu_limit(),8)
    report=dict(schema="studio-gfx1151-1",target="hip:gfx1151:0",mode=mode,threads=threads,
                utc=datetime.now(timezone.utc).isoformat(),rows=[],status="incomplete")
    config=Path("/etc/sysconfig/stratotensor-studio")
    stage="plugin"
    try:
        if mode in ("ggml","ggml-moe"):
            from ggml_field import compare_workers
            stage="memory-policy"
            with options(False,threads,config,ceiling=40960 if mode=="ggml-moe" else 4096):
                return compare_workers(report,root,state)
        folder=gpu_plugins.discover(root).get(("native","hip","gfx1151"))
        if not folder:
            raise ValueError("missing plugin")
        report["source"]=(root/"COMMIT").read_text().strip()
        if not re.fullmatch("[a-f0-9]{40}",report["source"]):
            raise ValueError("invalid build ID")
        stage="kernel-check"
        with options(True,threads,config):
            report["memoryPolicy"]=device_memory.policy(state)
            report["kernels"]=check_kernels(folder/"bench",state)
            if mode in TILE_PROFILES:
                report["tileChecks"]=[]
                for name in TILE_PROFILES[mode]:
                    stage="kernel-"+name
                    report["tileChecks"].append(check_tiles(folder/"bench",name))
        if mode=="quick":
            report["status"]="kernels-checked"
            return report
        stage="model"
        filename,digest,_=LARGE[NATIVE_QWEN][1][0]
        path=location(state,NATIVE_QWEN)/filename
        if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
            raise ValueError("missing Qwen3")
        report.update(model=NATIVE_QWEN,sha256=digest)
        frame=pack_messages(benchmark_cases.task("long",None)[0])
        devices=[p for p in sorted(Path("/sys/class/drm").glob("card[0-9]*/device"))
                 if re.fullmatch(r"card[0-9]+",p.parent.name) and (p/"gpu_busy_percent").is_file()][:16]
        reference=[]
        references={w:[] for w in TILE_CASES}
        order={**ORDER,"tiles":TILE_ORDER,"inputs":INPUT_ORDER,"hybrid":HYBRID_ORDER,"precision":PRECISION_ORDER}[mode]
        for name in order:
            stage="capacity"
            precision=name if name in (*PRECISION_TRIALS,*INPUT_TRIALS,*HYBRID_TRIALS,"wide","shared") else "accurate"
            with options(name=="tiled",0 if name=="serial" else threads,config,precision):
                check_panel_memory()
                if shutil.disk_usage(tempfile.gettempdir()).free<6*1024**3:
                    raise ValueError("temporary storage")
                stage=name
                print("Qwen3",name,file=sys.stderr,flush=True)
                gpu=name!="cpu"
                binary=folder/"decoder" if gpu else binaries/"strato-decode"
                opts=dict(gpu_target=TARGET,gpu_state=state) if gpu else dict(
                    plan="qwen16",kernel="avx2",threads=threads)
                with ResidentModel(path,digest,binaries,binary,context=2048,timeout=600,**opts) as engine:
                    if mode in TILE_PROFILES:
                        for w in TILE_CASES:
                            stage=name+"-"+w
                            request=pack_messages(benchmark_cases.task(w,None)[0])
                            row=capture(engine,name,request,devices,references[w],w)
                            report["rows"].append(dict(row,workload=w))
                        continue
                    args=(engine,name,frame,devices)
                    row=capture(*args,reference) if mode=="precision" else capture(*args)
                    report["rows"].append(row)
        stage="comparison"
        if mode in TILE_PROFILES:
            report["status"],report["observed"]=tile_comparison(report["rows"],threads,order)
            return report
        if mode=="precision":
            report["status"],report["observed"]=precision_comparison(report["rows"],threads)
            return report
        report["status"]=compare(report["rows"],ORDER[mode],threads)
        if report["status"]=="matched":
            report["observed"]=summary(report["rows"])
    except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError,subprocess.SubprocessError) as exc:
        report.update(stage=stage,error=type(exc).__name__)
    return report
