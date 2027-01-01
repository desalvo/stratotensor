#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC21 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc21
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-15.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc21[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc21)" = "stratotensor-rc21-0.1.0-0.rc21.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
expected=${GITHUB_SHA:-$source_sha}
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "$expected" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc21/COMMIT)"
stratotensor-rc21-bench --self-test > /tmp/rc21-smoke.json
status=0
stratotensor-rc21-bench > /tmp/rc21-empty.json || status=$?
test "$status" = 2
status=0
stratotensor-rc21-bench --accelerators-only > /tmp/rc21-focused.json || status=$?
test "$status" = 2
status=0
stratotensor-rc21-bench --diagnose > /tmp/rc21-diagnose.json || status=$?
test "$status" = 2
# The offline transaction removes the optional Studio plugin before
# installing the standalone kit. Exercise each RPM in a fresh interpreter.
status=0
stratotensor-rc21-bench --sustained > /tmp/rc21-sustained.json || status=$?
test "$status" = 2
python3 -IB - /usr/libexec/stratotensor-rc21 <<'PY'
from pathlib import Path
import sys
kit = Path(sys.argv[1])
sys.path[:0] = [str(kit / "tools"), str(kit / "benchmarks/fieldkit")]
sys.path[:0] = [str(kit / "benchmarks"),str(kit / "benchmarks/qwen")]
import sustained
import tiles
import paired35
assert callable(paired35.measure) and len(tiles.profiles())==10
assert sustained.SAMPLES == 20 and callable(tiles.compare)
import flm_probe
import lemonade_worker
assert Path(lemonade_worker.__file__) == kit / "tools/lemonade_worker.py"
assert flm_probe.flm is lemonade_worker
assert lemonade_worker._prefill_ms({"usage":{"prefill_duration_ttft":0.25}}) == 250
assert (kit / "plugins/npu-lemonade/worker.py").read_bytes() == Path(lemonade_worker.__file__).read_bytes()
print("Verified self-contained RC21 FLM adapter and prefill units")
PY
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
extended = json.loads(Path("/tmp/rc21-sustained.json").read_bytes())
assert extended["commit"]==sys.argv[1] and extended["sustained"] and extended["repeats"]==20
assert [r["kind"] for r in extended["results"]]==["npu","gpu-followup","gpu-npu"]
assert extended["counts"]["skipped"]==3 and extended["exitCode"]==2
diag = json.loads(Path("/tmp/rc21-diagnose.json").read_bytes())
assert diag["commit"] == sys.argv[1] and diag["diagnostic"] is True
assert [r["kind"] for r in diag["results"]] == ["npu", "gpu-npu-draft"]
assert diag["counts"]["skipped"] == 2 and diag["exitCode"] == 2
sys.path.insert(0,"/usr/libexec/stratotensor-studio/tools")
import xdna_parallel
assert xdna_parallel.previous_sources("34", 4) == ([1,3,4], None)
assert xdna_parallel.previous_sources("3 other", 4)[0] is None
assert callable(xdna_parallel.prepare_next)
assert xdna_parallel.prepare_hybrid(None, None, "Compare two disks")[2]["route"] == "cpu"
assert xdna_parallel.previous_sources("3, 4", 4) == ([1,3,4], None)
assert xdna_parallel.previous_sources("[3,4]", 4) == ([1,3,4], None)
assert xdna_parallel.previous_sources("[true]", 4) == (None, "type")
print("Verified RC21 installed short diagnostic and Studio helper")
focused = json.loads(Path("/tmp/rc21-focused.json").read_bytes())
assert focused["commit"] == sys.argv[1] and focused["acceleratorsOnly"] is True
if Path("/usr/lib/systemd/system/lemond.service").exists():
    assert focused["serviceMeter"] == "connected", focused["serviceMeter"]
    print("Verified isolated service account telemetry channel")
assert {row["kind"] for row in focused["results"]} == {"npu","gpu-npu","cpu-gpu-npu","gpu-npu-draft"}
assert focused["counts"] == {"ok":0,"failed":0,"inconclusive":0,"skipped":4}
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc21-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC21 Studio and benchmark kit $sequence from $source_sha"
