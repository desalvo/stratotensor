#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Summarize one process and accelerator from rocprofv3 CSV, without recording arguments."""
import argparse
import csv
import json
from pathlib import Path
import statistics


def intervals(rows):
    merged = []
    for start,end in sorted(rows):
        if start < 0 or end < start:
            raise ValueError("invalid timestamps")
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0],max(end,merged[-1][1])
        else:
            merged.append((start,end))
    return merged


def duration(merged):
    return sum(end-start for start,end in merged)


def trace(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"Start_Timestamp","End_Timestamp","Correlation_Id"} <= set(reader.fieldnames or []):
            raise ValueError("incomplete rocprofv3 CSV")
        for record in reader:
            start,end = int(record["Start_Timestamp"]),int(record["End_Timestamp"])
            if not 0 <= start <= end:
                raise ValueError("invalid timestamps")
            yield record,start,end


def summarize(hip,kernels):
    launches,waits,execution = {},[],[]
    pids,agents = set(),set()
    for row,start,end in trace(hip):
        pids.add(row["Process_Id"])
        label = row["Function"]
        if label.startswith(("hipLaunchKernel","hipModuleLaunchKernel","hipExtModuleLaunchKernel",
                             "hipGraphLaunch","hipExtLaunchKernel")):
            key = row["Correlation_Id"]
            if key in launches:
                raise ValueError("repeated launch correlation ID")
            launches[key] = end
        elif label.startswith(("hipStreamSynchronize","hipDeviceSynchronize","hipEventSynchronize")):
            waits.append((start,end))
    delays = []
    for row,start,end in trace(kernels):
        agents.add(row["Agent_Id"])
        if row.get("Process_Id"):
            pids.add(row["Process_Id"])
        execution.append((start,end))
        key = row["Correlation_Id"]
        if key in launches:
            # Work can start while the launch API is still returning.
            delays.append(max(0,start-launches[key]))
    if len(agents)!=1 or len(pids)!=1 or not execution:
        raise ValueError("select one process and one GPU")
    gpu = intervals(execution)
    host = intervals(waits)
    busy = duration(gpu)
    blocked = duration(host)
    overlap = busy+blocked-duration(intervals(gpu+host))
    return dict(kernelCount=len(execution),synchronizations=len(waits),kernelUnionMs=busy/1e6,
                kernelGapsMs=(gpu[-1][1]-gpu[0][0]-busy)/1e6,hostSyncUnionMs=blocked/1e6,
                syncDuringKernelMs=overlap/1e6,syncOutsideKernelsMs=(blocked-overlap)/1e6,
                correlatedKernels=len(delays),
                medianAfterLaunchUs=statistics.median(delays)/1e3 if delays else None)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hip_api_trace",type=Path)
    parser.add_argument("kernel_trace",type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.hip_api_trace,args.kernel_trace),indent=2))
