#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC15 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc15
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-9.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc15[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc15)" = "stratotensor-rc15-0.1.0-0.rc15.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "${GITHUB_SHA:-$source_sha}" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc15/COMMIT)"
stratotensor-rc15-bench --self-test > /tmp/rc15-smoke.json
status=0
stratotensor-rc15-bench > /tmp/rc15-empty.json || status=$?
test "$status" = 2
status=0
stratotensor-rc15-bench --accelerators-only > /tmp/rc15-focused.json || status=$?
test "$status" = 2
status=0
stratotensor-rc15-bench --diagnose > /tmp/rc15-diagnose.json || status=$?
test "$status" = 2
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
diag = json.loads(Path("/tmp/rc15-diagnose.json").read_bytes())
assert diag["commit"] == sys.argv[1] and diag["diagnostic"] is True
assert [r["kind"] for r in diag["results"]] == ["npu", "gpu-npu-draft"]
assert diag["counts"]["skipped"] == 2 and diag["exitCode"] == 2
sys.path.insert(0,"/usr/libexec/stratotensor-studio/tools")
import xdna_parallel
assert xdna_parallel.previous_sources("[3,4]", 4) == ([1,3,4], None)
assert xdna_parallel.previous_sources("[true]", 4) == (None, "type")
print("Verified RC15 installed short diagnostic and Studio helper")
focused = json.loads(Path("/tmp/rc15-focused.json").read_bytes())
assert focused["commit"] == sys.argv[1] and focused["acceleratorsOnly"] is True
if Path("/usr/lib/systemd/system/lemond.service").exists():
    assert focused["serviceMeter"] == "connected", focused["serviceMeter"]
    print("Verified isolated service account telemetry channel")
assert {row["kind"] for row in focused["results"]} == {"npu","gpu-npu","cpu-gpu-npu","gpu-npu-draft"}
assert focused["counts"] == {"ok":0,"failed":0,"inconclusive":0,"skipped":4}
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc15-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC15 Studio and benchmark kit $sequence from $source_sha"
