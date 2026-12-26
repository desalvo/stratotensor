#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
image="${1:?pass the locally built image ID}"
limits=(--rm --pull=never --network none --read-only --cap-drop ALL --security-opt no-new-privileges
        --pids-limit 128 --memory 2g --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777
        --mount "type=bind,src=$PWD/tests,dst=/qa,readonly")
docker run "${limits[@]}" "$image" info
docker run "${limits[@]}" --entrypoint /bin/sh "$image" -ec '
  test "$(id -u)" = 10001
  test ! -w /usr/share/stratotensor
  test ! -e apps/cluster/quorum.mjs
  test -x /usr/bin/pdftotext
  test -s /usr/share/doc/stratotensor/LICENSE
  python3 -B /qa/native_server_smoke.py /usr/bin/strato-native-server /usr/bin/strato-decode /usr/libexec/stratotensor
  python3 -B /qa/package_documents.py /usr
'
# Emit preview evidence and run the disposable signing check only for a CI run or an explicitly identified local replay.
if [[ -n "${GITHUB_RUN_ID:-}" && -n "${GITHUB_SHA:-}" ]]; then
  test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
  # With a containerd-backed daemon --iidfile can name the manifest. Resolve
  # the selected local image to its content-addressed configuration ID.
  image="$(docker image inspect -f '{{.Id}}' "$image")"
  [[ "$image" =~ ^sha256:[0-9a-f]{64}$ ]]
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  docker run "${limits[@]}" --entrypoint /bin/sh "$image" -ec '
    export LC_ALL=C
    /usr/local/bin/node --version
    sha256sum /usr/local/bin/node | cut -d" " -f1
    dpkg-query -W -f="\${Package}\\t\${Version}\\t\${Architecture}\\t\${db:Status-Status}\\n"
  ' > "$tmp/runtime"
  docker image save --output "$tmp/preview.tar" "$image"
  python3 -IB packaging/oci/test_oci_signing.py
  mkdir -m 700 oci-evidence
  docker image inspect -f '{{json .RootFS.Layers}}' "$image" > "$tmp/layers.json"
  python3 -IB packaging/oci_inventory.py oci-evidence/materials "$tmp/preview.tar" "$image" "$tmp/runtime" "$GITHUB_SHA" "$GITHUB_RUN_ID"
  anchor="$(sha256sum oci-evidence/materials/SHA256SUMS | cut -d' ' -f1)"
  python3 -IB packaging/audit_preview.py oci-evidence/materials oci "$GITHUB_SHA" "$GITHUB_RUN_ID" \
    "$(dpkg --print-architecture)" "$anchor" --image-id "$image"
  python3 -IB packaging/oci/preview_signature.py oci-evidence "$GITHUB_SHA" "$GITHUB_RUN_ID" \
    "$(dpkg --print-architecture)" "$anchor" "$image" --exercise "$tmp/layers.json"
  echo "OCI config ID: $image"
fi
