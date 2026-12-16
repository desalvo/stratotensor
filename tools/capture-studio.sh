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
for spec in desktop:1440:1000 narrow:480:1100; do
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
git rev-parse HEAD > "$out/COMMIT"
"$chrome" --version > "$out/BROWSER"
printf '%s\n' 'Static Studio preview; no real backend or telemetry; narrow viewport is not a native mobile app.' > "$out/CONTEXT.txt"
