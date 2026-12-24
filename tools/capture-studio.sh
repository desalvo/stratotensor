#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
# Real browser screenshots, not mockups. Run from repository root in an isolated CI.
set -euo pipefail
out="$(realpath -m "${1:-documentation-preview/screenshots}")"
mkdir -p "$out"
work="$(mktemp -d)"
pid=""
cleanup(){
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -rf "$work"
}
trap cleanup EXIT
chrome="$(command -v google-chrome || command -v chromium)"
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps > "$work/http.log" 2>&1 &
pid=$!
url=http://127.0.0.1:8765/web/
for ((i=0;i<30;i++)); do
  if curl -fsS --max-time 2 "$url" >/dev/null; then break; fi
  sleep 1
done
curl -fsS --max-time 2 "$url" >/dev/null
"$chrome" --headless --disable-gpu --disable-background-networking --no-first-run \
  --user-data-dir="$work/dom" --virtual-time-budget=1500 --dump-dom "$url" > "$work/dom.html"
python3 - "$work/dom.html" <<'PY'
from html.parser import HTMLParser
from pathlib import Path
import sys
class Check(HTMLParser):
    def __init__(self):
        super().__init__(); self.pages=set(); self.active=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "data-page" in a:
            self.pages.add(a["data-page"])
            if a["data-page"]=="overview" and a.get("aria-current")=="page": self.active=True
c=Check(); c.feed(Path(sys.argv[1]).read_text())
assert {"overview","models","chat","cluster","plugins","updates"} <= c.pages and c.active, "Studio JS navigation did not initialize"
PY
for spec in desktop:1440:1000 narrow:540:1100; do
  IFS=: read -r name width height <<< "$spec"
  "$chrome" --headless --disable-gpu --disable-background-networking --no-first-run \
    --user-data-dir="$work/$name" --force-device-scale-factor=1 --window-size="$width,$height" \
    --virtual-time-budget=1500 --screenshot="$out/overview-$name.png" "$url"
  python3 - "$out/overview-$name.png" "$width" "$height" <<'PY'
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]); b=p.read_bytes()
assert b[:8]==b"\x89PNG\r\n\x1a\n" and b[12:16]==b"IHDR"
assert struct.unpack(">II",b[16:24])==(int(sys.argv[2]),int(sys.argv[3]))
assert len(b)>10000
PY
done
# Exercise the managed login using a disposable account store and an inert SSO
# provider. No real credentials, external requests or authenticated content.
kill "$pid"; wait "$pid" || true; pid=""
export STRATO_KNOWLEDGE_STORE="$work/accounts" STRATO_STUDIO=1 STRATO_ACCOUNTS=1 STRATO_GRAVATAR=0
export STRATO_IDENTITY_PROVIDERS="$work/identity.json"
python3 -c 'import json,secrets
print(json.dumps(dict(sample=dict(type="github",clientId="fixture",clientSecret=secrets.token_hex(24)))))' > "$STRATO_IDENTITY_PROVIDERS"
chmod 600 "$STRATO_IDENTITY_PROVIDERS"
python3 -c 'import secrets;print(secrets.token_hex(32))' | node apps/control/cli.mjs account bootstrap
node apps/control/server.mjs > "$work/server.log" 2>&1 &
pid=$!
for ((i=0;i<30;i++)); do
  if curl -fsS --max-time 2 "$url" >/dev/null; then break; fi
  sleep 1
done
"$chrome" --headless --disable-gpu --disable-background-networking --no-first-run \
  --user-data-dir="$work/check" --virtual-time-budget=4000 --dump-dom "$url" > "$work/login.html"
grep -q 'data-ready="true"' "$work/login.html"
for spec in desktop:1440:900 mobile:430:932; do
  IFS=: read -r name width height <<< "$spec"
  "$chrome" --headless --disable-gpu --disable-background-networking --no-first-run \
    --user-data-dir="$work/sign-$name" --force-device-scale-factor=1 --window-size="$width,$height" \
    --virtual-time-budget=4000 --screenshot="$out/login-$name.png" "$url"
  test "$(stat -c %s "$out/login-$name.png")" -gt 40000
done
git rev-parse HEAD > "$out/COMMIT"
"$chrome" --version > "$out/BROWSER"
printf '%s\n' 'Static Studio overview and managed login with disposable identity configuration. Narrow view is a browser viewport.' > "$out/CONTEXT.txt"
