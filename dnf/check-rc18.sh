#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC18 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc18
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-12.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc18[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc18)" = "stratotensor-rc18-0.1.0-0.rc18.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
# Reindexing Early.96 leaves both signed payloads on their original source.
# Pin that build even for the public check where GITHUB_SHA is unset.
expected=${GITHUB_SHA:-$source_sha}
if [[ $sequence == 96 ]]; then expected=5164383a82416324675c21794bfcc6514ca8afdc; fi
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "$expected" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc18/COMMIT)"
stratotensor-rc18-bench --self-test > /tmp/rc18-smoke.json
status=0
stratotensor-rc18-bench > /tmp/rc18-empty.json || status=$?
test "$status" = 2
status=0
stratotensor-rc18-bench --accelerators-only > /tmp/rc18-focused.json || status=$?
test "$status" = 2
status=0
stratotensor-rc18-bench --diagnose > /tmp/rc18-diagnose.json || status=$?
test "$status" = 2
# The offline transaction removes the optional Studio plugin before
# installing the standalone kit. Exercise each RPM in a fresh interpreter.
python3 -IB - /usr/libexec/stratotensor-rc18 <<'PY'
from pathlib import Path
import sys
kit = Path(sys.argv[1])
sys.path[:0] = [str(kit / "tools"), str(kit / "benchmarks/fieldkit")]
import flm_probe
import lemonade_worker
assert Path(lemonade_worker.__file__) == kit / "tools/lemonade_worker.py"
assert flm_probe.flm is lemonade_worker
assert lemonade_worker._prefill_ms({"usage":{"prefill_duration_ttft":0.25}}) == 250
assert (kit / "plugins/npu-lemonade/worker.py").read_bytes() == Path(lemonade_worker.__file__).read_bytes()
print("Verified self-contained RC18 FLM adapter and prefill units")
PY
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
diag = json.loads(Path("/tmp/rc18-diagnose.json").read_bytes())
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
print("Verified RC18 installed short diagnostic and Studio helper")
focused = json.loads(Path("/tmp/rc18-focused.json").read_bytes())
assert focused["commit"] == sys.argv[1] and focused["acceleratorsOnly"] is True
if Path("/usr/lib/systemd/system/lemond.service").exists():
    assert focused["serviceMeter"] == "connected", focused["serviceMeter"]
    print("Verified isolated service account telemetry channel")
assert {row["kind"] for row in focused["results"]} == {"npu","gpu-npu","cpu-gpu-npu","gpu-npu-draft"}
assert focused["counts"] == {"ok":0,"failed":0,"inconclusive":0,"skipped":4}
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc18-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC18 Studio and benchmark kit $sequence from $source_sha"
