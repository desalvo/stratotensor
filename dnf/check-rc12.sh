#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC12 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc12
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-6.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc12[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc12)" = "stratotensor-rc12-0.1.0-0.rc12.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "${GITHUB_SHA:-$source_sha}" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc12/COMMIT)"
stratotensor-rc12-bench --self-test > /tmp/rc12-smoke.json
status=0
stratotensor-rc12-bench > /tmp/rc12-empty.json || status=$?
test "$status" = 2
status=0
stratotensor-rc12-bench --accelerators-only > /tmp/rc12-focused.json || status=$?
test "$status" = 2
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
focused = json.loads(Path("/tmp/rc12-focused.json").read_bytes())
assert focused["commit"] == sys.argv[1] and focused["acceleratorsOnly"] is True
if Path("/usr/lib/systemd/system/lemond.service").exists():
    assert focused["serviceMeter"] == "connected", focused["serviceMeter"]
    print("Verified isolated service account telemetry channel")
assert {row["kind"] for row in focused["results"]} == {"npu","gpu-npu","cpu-gpu-npu","gpu-npu-draft"}
assert focused["counts"] == {"ok":0,"failed":0,"inconclusive":0,"skipped":4}
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc12-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC12 Studio and benchmark kit $sequence from $source_sha"
