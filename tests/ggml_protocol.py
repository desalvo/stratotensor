# SPDX-License-Identifier: EUPL-1.2
"""Read the actual C++ startup records before building the accelerator package."""
import json
import sys

cpu,moe,dense,draft = map(json.loads,sys.stdin)
for record in (cpu,moe,dense):
    assert record["protocol"]=="STGGML1" and type(record["tile"]) is int
    assert all(type(record[k]) is bool for k in ("prefix","qwen4MoE","audit"))
assert cpu["device"]=="CPU" and not cpu["layers"] and not cpu["audit"] and cpu["tile"]==512
assert moe["device"]=="ROCm0" and moe["qwen4MoE"] and moe["audit"] and moe["tile"]==1024
assert moe["expertCount"]==256 and moe["activeExperts"]==8 and moe["modelMiB"]==19861.5
assert dense["kv"]=="q8_0" and dense["warmup"]==.125 and dense["prefix"] and not dense["audit"]
assert draft["textDraft"] is True and draft["audit"] and not draft["continuation"]
assert all(r["textDraft"] is False for r in (cpu,moe,dense))
print("Verified direct ggml startup messages on four synthetic placements")
