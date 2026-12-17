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
      dpkg-deb --contents packages/stratotensor-server_*.deb | grep -F './usr/share/stratotensor/tools/knowledge_web.py'
      for component in core inference; do dpkg-deb -x packages/stratotensor-"$component"_*.deb "$stage"; done;;
 RPM) for f in packages/*.rpm; do rpm -qpl "$f"; done
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_rpc.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_index.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_import.py'
      rpm -qpl packages/stratotensor-server-*.rpm | grep -Fx '/usr/share/stratotensor/tools/knowledge_web.py'
      for component in core inference; do rpm2cpio packages/stratotensor-"$component"-*.rpm | (cd "$stage" && cpio -idm --quiet); done;;
esac
# Test the actual extracted package binaries; no source-build executable fallback.
python3 tests/native_server_smoke.py "$stage/usr/bin/strato-native-server" "$stage/usr/bin/strato-decode" "$stage/usr/libexec/stratotensor"
(cd packages && sha256sum *."$(echo "$generator" | tr '[:upper:]' '[:lower:]')" > SHA256SUMS)
