# SPDX-License-Identifier: EUPL-1.2
"""Read the actual C++ startup records before building the accelerator package."""
import json
import sys

cpu,moe,dense,draft,replay = map(json.loads,sys.stdin)
for record in (cpu,moe,dense):
    assert record["protocol"]=="STGGML1" and type(record["tile"]) is int
    assert all(type(record[k]) is bool for k in ("prefix","qwen4MoE","audit"))
assert cpu["device"]=="CPU" and not cpu["layers"] and not cpu["audit"] and cpu["tile"]==512
assert moe["device"]=="ROCm0" and moe["qwen4MoE"] and moe["audit"] and moe["tile"]==1024
assert moe["expertCount"]==256 and moe["activeExperts"]==8 and moe["modelMiB"]==19861.5
assert dense["kv"]=="q8_0" and dense["warmup"]==.125 and dense["prefix"] and not dense["audit"]
assert draft["textDraft"] is True and draft["audit"] and not draft["continuation"]
assert all(r["textDraft"] is False for r in (cpu,moe,dense))
assert not any(r["draftReplay"] for r in (cpu,moe,dense,draft))
assert [r["draftProtocol"] for r in (cpu,moe,dense,draft,replay)]==[0,0,0,3,3]
assert [r["draftRevision"] for r in (cpu,moe,dense,draft,replay)]==[0,0,0,2,2]
assert [r["draftDiagnostics"] for r in (cpu,moe,dense,draft,replay)]==[0,0,0,1,1]
assert [r["draftSeed"] for r in (cpu,moe,dense,draft,replay)]==[False,False,False,True,True]
assert [r["draftAlignment"] for r in (cpu,moe,dense,draft,replay)]==[False,False,False,True,True]
assert replay["draftReplay"] and replay["textDraft"] and replay["qwen4MoE"] and replay["audit"]
assert not replay["prefix"] and not replay["continuation"]
print("Verified direct ggml startup messages on five synthetic placements")
