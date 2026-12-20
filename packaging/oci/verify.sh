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
