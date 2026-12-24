#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
generator="${1:?Use DEB or RPM}"
case "$generator" in DEB|RPM) ;; *) exit 2;; esac
cargo build --manifest-path rust/strato-model/Cargo.toml --release --locked --offline --bins --target-dir "$PWD/build-package/rust-target"
cmake -S . -B build-package -DCMAKE_BUILD_TYPE=Release -DSTRATO_PACKAGE_PREVIEW=ON -DSTRATO_ENABLE_NATIVE_SERVER=ON \
  -DSTRATO_RUST_MODEL_BIN_DIR="$PWD/build-package/rust-target/release" -DSTRATO_BUILD_SEQUENCE="${GITHUB_RUN_NUMBER:-0}"
cmake --build build-package --parallel 2
ctest --test-dir build-package --output-on-failure
mkdir -p packages
cpack --config build-package/CPackConfig.cmake -G "$generator" -B "$PWD/packages"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
case "$generator" in
 DEB) for f in packages/*.deb; do dpkg-deb --info "$f"; done
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_rpc.py'
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_index.py'
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_import.py'
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_sheets.py'
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_web.py'
      for component in core inference server studio rag mcp documents training; do dpkg-deb -x packages/stratotensor-"$component"_*.deb "$stage"; done;;
 RPM) for f in packages/*.rpm; do rpm -qpl "$f"; done
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_rpc.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_index.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_import.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_sheets.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_web.py'
      for component in core inference server studio rag mcp documents training; do rpm2cpio packages/stratotensor-"$component"-*.rpm | (cd "$stage" && cpio -idm --quiet); done;;
esac
# Exercise both spreadsheet formats using the extracted server and Studio modules.
installed="$stage/usr/share/stratotensor"
export STRATO_RAG=1
for format in xlsx ods; do
  python3 -B tests/workbook_fixture.py "$format" > "$stage/survey.$format"
  python3 -B "$installed/tools/knowledge_import.py" --store "$stage/index" --sheet Survey \
    "$format" Survey "$stage/survey.$format"
  python3 -B "$installed/tools/knowledge_index.py" --store "$stage/index" search Torino --source "$format" \
    | python3 -c 'import json, sys
hits=json.load(sys.stdin)
assert hits and all("Torino" in h["text"] and "[cached]" in h["text"] and h["source_format"]==sys.argv[1] for h in hits)' "$format"
done
# Migrate a disposable index with the packaged CLI and verify the initial session.
test -s "$installed/tools/identity_ldap.py"
test -s "$installed/tools/personal_memory.py"
test -s "$installed/tools/training_jobs.py"
test -s "$installed/tools/tiny_transformer.py"
test -s "$installed/apps/web/training.mjs"
python3 -B tests/test_training.py "$installed/tools"
test -s "$installed/apps/web/accounts.mjs"
test -s "$installed/apps/web/login.css"
test -s "$installed/apps/web/login.mjs"
test -s "$installed/apps/web/policies.html"
test -s "$installed/docs/manuals/assets/cover-lab.jpg"
test -s "$installed/tools/account_audit.py"
test -s "$installed/tools/rag_plugin.py"
test -s "$installed/tools/rag_vectors.py"
python3 -B tests/test_rag.py "$installed/tools"
test -s "$installed/tools/document_plugin.py"
python3 -B tests/test_documents.py "$installed/tools"
test -s "$installed/apps/mcp/http.mjs"
test -s "$installed/apps/web/workspace.mjs"
test -s "$installed/apps/control/transfer.mjs"
fixture_password="$(python3 -c 'import secrets; print(secrets.token_hex(20))')"
printf '%s\n' "$fixture_password" | STRATO_KNOWLEDGE_STORE="$stage/index" node "$installed/apps/control/cli.mjs" account bootstrap
printf '{"token":"","body":{"name":"admin","password":"%s"}}\n' "$fixture_password" |
  STRATO_ACCOUNTS=1 python3 -B "$installed/tools/knowledge_rpc.py" "$stage/index" login |
  python3 -c 'import json,sys
result=json.load(sys.stdin)
assert result["ok"] and result["data"]["user"]["role"]=="admin"'
unset fixture_password
# Prove a packaged backup can be authenticated, restored and queried.
test -x "$stage/usr/libexec/stratotensor/backup"
test -s "$stage/usr/lib/systemd/user/stratotensor-backup.timer"
test -s "$stage/usr/lib/systemd/user/stratotensor-backup.service"
(
  export STRATO_KNOWLEDGE_STORE="$stage/index"
  export STRATO_BACKUP_DIR="$stage" STRATO_RECOVERY_KEY="$stage/test-key"
  mkdir "$stage/bin"
  printf '%s\n' '#!/bin/sh' 'exec node "$RECOVERY_CLI" "$@"' > "$stage/bin/strato"
  chmod 700 "$stage/bin/strato"
  export PATH="$stage/bin:$PATH" RECOVERY_CLI="$installed/apps/control/cli.mjs"
  strato recovery keygen "$STRATO_RECOVERY_KEY"
  "$stage/usr/libexec/stratotensor/backup"
  strato recovery restore "$STRATO_RECOVERY_KEY" "$stage"/*.stdb "$stage/recovered"
  export STRATO_KNOWLEDGE_STORE="$stage/recovered"
  strato recovery compare "$STRATO_RECOVERY_KEY" "$stage"/*.stdb |
    python3 -c 'import json,sys
report=json.load(sys.stdin)
assert report["documents"]==report["originals"]==2 and report["users"]==1 and report["continuity"]'
)
# Test the actual extracted package binaries and control service.
smoke="$PWD/tests/native_server_smoke.py"
(cd "$installed" && python3 -B "$smoke" "$stage/usr/bin/strato-native-server" "$stage/usr/bin/strato-decode" "$stage/usr/libexec/stratotensor")
python3 -B tests/package_documents.py "$stage/usr"
(cd packages && sha256sum *."$(echo "$generator" | tr '[:upper:]' '[:lower:]')" > SHA256SUMS)
