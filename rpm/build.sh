#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run in a disposable Rocky Linux 10 build container, after trial/build.py.
set -euo pipefail
cd /src
[[ $1 =~ ^[0-9]+$ ]]
dnf -qy install rpm-build python3 nodejs systemd shadow-utils util-linux-core
cat /etc/rocky-release
top=/tmp/studio-build
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
cp out/StratoTensor-auto-linux-x86_64.tar.gz "$top/SOURCES/studio.tar.gz"
cp rpm/{stratotensor-studio.service,stratotensor-studio,studio.conf} "$top/SOURCES/"
rpmbuild -bb --define "_topdir $top" --define "sequence $1" rpm/stratotensor-studio-server.spec
pkg=$(find "$top/RPMS" -name 'stratotensor-studio-server-*.rpm' -print -quit)
rpm -K "$pkg"
dnf -qy install "$pkg"
rpm -V stratotensor-studio-server
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
runuser -u stratostudio -- python3 -IB rpm/verify.py
cp "$pkg" /result/
cd /result
sha256sum *.rpm > SHA256SUMS
