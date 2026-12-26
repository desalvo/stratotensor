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
# Match the uploaded artifact exactly. Exclude CPack's private staging tree.
artifact="$(mktemp -d)"
trap 'rm -rf "$artifact"' EXIT
cp -- packages/*."$format" packages/{SHA256SUMS,preview.spdx.json,provenance.intoto.json} "$artifact/"
case "$format" in
  deb) arch="$(dpkg --print-architecture)" ;;
  rpm) arch="$(uname -m)" ;;
esac
anchor="$(sha256sum "$artifact/SHA256SUMS" | cut -d' ' -f1)"
python3 -IB packaging/audit_preview.py "$artifact" "$format" "$GITHUB_SHA" "$GITHUB_RUN_ID" "$arch" "$anchor"
