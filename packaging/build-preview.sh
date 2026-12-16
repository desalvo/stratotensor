#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
generator="${1:?Use DEB or RPM}"
case "$generator" in DEB|RPM) ;; *) exit 2;; esac
cmake -S . -B build-package -DCMAKE_BUILD_TYPE=Release -DSTRATO_PACKAGE_PREVIEW=ON -DSTRATO_BUILD_SEQUENCE="${GITHUB_RUN_NUMBER:-0}"
cmake --build build-package --parallel 2
ctest --test-dir build-package --output-on-failure
mkdir -p packages
cpack --config build-package/CPackConfig.cmake -G "$generator" -B "$PWD/packages"
case "$generator" in
 DEB) for f in packages/*.deb; do dpkg-deb --info "$f"; done;;
 RPM) for f in packages/*.rpm; do rpm -qpl "$f"; done;;
esac
(cd packages && sha256sum *."$(echo "$generator" | tr '[:upper:]' '[:lower:]')" > SHA256SUMS)
