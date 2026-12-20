#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
format="${1:?expected deb or rpm}"
case "$format" in deb|rpm) ;; *) exit 2 ;; esac
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
args=(packages "$format" "$GITHUB_SHA" "$(date -u +%s)" "$GITHUB_RUN_ID")
python3 -IB packaging/evidence.py "${args[@]}"
python3 -IB packaging/evidence.py "${args[@]}" --verify
(
  cd packages
  sha256sum --check SHA256SUMS
  sha256sum preview.spdx.json provenance.intoto.json >> SHA256SUMS
  sha256sum --check SHA256SUMS
)
