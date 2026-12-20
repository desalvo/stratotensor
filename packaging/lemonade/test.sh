#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
rpm -V stratotensor-lemonade-server
unit=/usr/lib/systemd/system/lemond.service
systemd-analyze verify "$unit"
cd /var/lib/lemonade
export HOME=$PWD XDG_CACHE_HOME=/var/cache/lemonade
runuser -u lemonade -- /usr/bin/lemonade --version 2>&1 | tee /tmp/lemonade-version
grep -F "$(rpm -q --qf '%{VERSION}' stratotensor-lemonade-server)" /tmp/lemonade-version
read -ra args <<< "$(sed -n 's/^ExecStart=//p' "$unit")"
runuser -u lemonade -- "${args[@]}" >/tmp/lemond.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; tail -50 /tmp/lemond.log' EXIT
base=http://127.0.0.1:13305/v1
curl -fsS --retry 25 --retry-connrefused --retry-delay 1 --max-time 4 "$base/health" -o /tmp/health.json
python3 -c 'import json; d=json.load(open("/tmp/health.json")); print(d); assert d["all_models_loaded"] == []'
# A healthy HTTP call alone doesn't prove the bind boundary.
python3 - <<'CHECK'
from pathlib import Path
listeners = []
for name in ('tcp', 'tcp6'):
    for row in Path('/proc/net', name).read_text().splitlines()[1:]:
        cols = row.split()
        if cols[3] == '0A' and cols[1].endswith(':33F9'):
            listeners.append((name, cols[1]))
assert listeners == [('tcp', '0100007F:33F9')], listeners
print('Lemonade is listening only on IPv4 loopback')
CHECK
if rpm -q stratotensor-plugin-npu-lemonade; then
    dropin=/usr/lib/systemd/system/stratotensor-studio.service.d/50-lemonade.conf
    grep -Fx "Environment=STRATO_LEMONADE_BASE=$base" "$dropin"
    systemd-analyze verify /usr/lib/systemd/system/stratotensor-studio.service
    cd /usr/libexec/stratotensor-studio/tools
    runuser -u stratostudio -- env STRATO_LEMONADE_BASE="$base" python3 -B -c '
import npu_plugins
assert npu_plugins.configured(npu_plugins.discover())["lemonade"].inventory() == {}
print("Studio plugin verified against the installed Lemonade daemon")'
fi
