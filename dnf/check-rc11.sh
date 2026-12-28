#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky test with the real signed Studio and RC11 RPMs installed.
set -euo pipefail
rpm -V stratotensor-studio-server stratotensor-rc11
[[ $(rpm -q stratotensor-release-early) == stratotensor-release-early-1-5.el10.noarch ]]
server=$(rpm -q stratotensor-studio-server)
[[ $server =~ ^stratotensor-studio-server-0[.]1[.]0-0[.]early[.]([0-9]+)[.]rc11[.]el10[.]x86_64$ ]]
sequence=${BASH_REMATCH[1]}
test "$(rpm -q stratotensor-rc11)" = "stratotensor-rc11-0.1.0-0.rc11.$sequence.el10.x86_64"
source_sha=$(cat /usr/libexec/stratotensor-studio/COMMIT)
[[ $source_sha =~ ^[0-9a-f]{40}$ && $source_sha == "${GITHUB_SHA:-$source_sha}" ]]
test "$source_sha" = "$(cat /usr/libexec/stratotensor-rc11/COMMIT)"
stratotensor-rc11-bench --self-test > /tmp/rc11-smoke.json
status=0
stratotensor-rc11-bench > /tmp/rc11-empty.json || status=$?
test "$status" = 2
python3 -IB - "$source_sha" <<'PY'
import json
from pathlib import Path
import sys
for case, status in (("smoke", "ok"), ("empty", "partial")):
    report = json.loads(Path(f"/tmp/rc11-{case}.json").read_bytes())
    assert report["schema"] == "stratotensor.fieldkit.v1"
    assert report["commit"] == sys.argv[1] and report["status"] == status
    rows = {r["kind"]: r["status"] for r in report["results"]}
    assert rows["cpu-kernel"] == "ok"
    if case == "empty":
        for kind in ("cpu", "gpu", "npu", "cpu-gpu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"):
            assert rows[kind] == "skipped"
PY
echo "Verified signed RC11 Studio and benchmark kit $sequence from $source_sha"
