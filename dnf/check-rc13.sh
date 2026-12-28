#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC13 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc13
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-7.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc13[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc13)" = "stratotensor-rc13-0.1.0-0.rc13.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "${GITHUB_SHA:-$source_sha}" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc13/COMMIT)"
stratotensor-rc13-bench --self-test > /tmp/rc13-smoke.json
status=0
stratotensor-rc13-bench > /tmp/rc13-empty.json || status=$?
test "$status" = 2
status=0
stratotensor-rc13-bench --accelerators-only > /tmp/rc13-focused.json || status=$?
test "$status" = 2
status=0
stratotensor-rc13-bench --diagnose > /tmp/rc13-diagnose.json || status=$?
test "$status" = 2
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
diag = json.loads(Path("/tmp/rc13-diagnose.json").read_bytes())
assert diag["commit"] == sys.argv[1] and diag["diagnostic"] is True
assert [r["kind"] for r in diag["results"]] == ["npu", "gpu-npu-draft"]
assert diag["counts"]["skipped"] == 2 and diag["exitCode"] == 2
sys.path.insert(0,"/usr/libexec/stratotensor-studio/tools")
import xdna_parallel
print("Verified RC13 installed short diagnostic and Studio helper")
focused = json.loads(Path("/tmp/rc13-focused.json").read_bytes())
assert focused["commit"] == sys.argv[1] and focused["acceleratorsOnly"] is True
if Path("/usr/lib/systemd/system/lemond.service").exists():
    assert focused["serviceMeter"] == "connected", focused["serviceMeter"]
    print("Verified isolated service account telemetry channel")
assert {row["kind"] for row in focused["results"]} == {"npu","gpu-npu","cpu-gpu-npu","gpu-npu-draft"}
assert focused["counts"] == {"ok":0,"failed":0,"inconclusive":0,"skipped":4}
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc13-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC13 Studio and benchmark kit $sequence from $source_sha"
