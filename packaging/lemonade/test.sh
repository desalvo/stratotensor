#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
rpm -V stratotensor-lemonade-server
unit=/usr/lib/systemd/system/lemond.service
systemd-analyze verify "$unit"
cd /var/lib/lemonade
export HOME=$PWD XDG_CACHE_HOME=/var/cache/lemonade
runuser -u lemonade -- /usr/bin/lemonade --version
read -ra args <<< "$(sed -n 's/^ExecStart=//p' "$unit")"
runuser -u lemonade -- "${args[@]}" >/tmp/lemond.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; tail -50 /tmp/lemond.log' EXIT
base=http://127.0.0.1:13305/v1
curl -fsS --retry 25 --retry-connrefused --retry-delay 1 --max-time 4 "$base/health" -o /tmp/health.json
python3 -c 'import json; d=json.load(open("/tmp/health.json")); print(d); assert d["all_models_loaded"] == []'
if rpm -q stratotensor-plugin-npu-lemonade; then
    cd /usr/libexec/stratotensor-studio/tools
    runuser -u stratostudio -- env STRATO_LEMONADE_BASE="$base" python3 -B -c '
import npu_plugins
assert npu_plugins.configured(npu_plugins.discover())["lemonade"].inventory() == {}
print("Studio plugin verified against the installed Lemonade daemon")'
fi
