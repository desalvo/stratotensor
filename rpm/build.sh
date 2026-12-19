#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run in a disposable Rocky Linux 10 build container, after trial/build.py.
set -euo pipefail
cd /src
[[ $1 =~ ^[0-9]+$ ]]
dnf -qy install rpm-build python3 nodejs systemd shadow-utils util-linux-core gcc-c++ make cmake tar gzip
cat /etc/rocky-release
top=/tmp/studio-build
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
cp out/StratoTensor-auto-linux-x86_64.tar.gz "$top/SOURCES/studio.tar.gz"
cp rpm/{stratotensor-studio.service,stratotensor-studio,studio.conf,initialize.py} "$top/SOURCES/"
bash rpm/build-llama-hip.sh "$top/SOURCES"
bash rpm/build-provider.sh "$top/SOURCES"
rpmbuild -bb --define "_topdir $top" --define "sequence $1" rpm/stratotensor-studio-server.spec
pkg=$(find "$top/RPMS" -name 'stratotensor-studio-server-*.rpm' -print -quit)
rpm -K "$pkg"
dnf -qy install "$pkg"
secret=/etc/stratotensor-studio/initial-admin-password
db=/var/lib/stratotensor-studio/.stratotensor-trial/studio/knowledge.sqlite3
test "$(stat -c '%u:%a' "$secret")" = 0:600
test "$(stat -c '%U' "$db")" = stratostudio
test -s "$db"
if runuser -u stratostudio -- test -r "$secret"; then exit 1; fi
before=$(sha256sum "$db" "$secret")
dnf -qy reinstall "$pkg"
test "$before" = "$(sha256sum "$db" "$secret")"
rpm -V stratotensor-studio-server
rpm -ql stratotensor-studio-server | grep /llama-LICENSE$
rpm -ql stratotensor-studio-server | grep /llama-notices.tar.gz$
# Require real linked GPU binaries even on builders with no GPU devices.
rpm -qpR "$pkg" > /tmp/requirements
if grep -Ei 'lib(amdhip|rocblas|hipblas|hsa-runtime)' /tmp/requirements; then exit 1; fi
gpu=/usr/libexec/stratotensor-studio/gfx1151
for tool in llama-server-hip bench decoder; do
    test -x "$gpu/$tool"
    LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 ldd "$gpu/$tool" | tee /tmp/deps
    grep -q libamdhip64 /tmp/deps
    if grep -q 'not found' /tmp/deps; then exit 1; fi
    grep -aq gfx1151 "$gpu/$tool"
done
LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 "$gpu/llama-server-hip" --version
python3 -IB rpm/test_activation.py
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
runuser -u stratostudio -- python3 -IB rpm/verify.py < "$secret"
rm "$secret"
/usr/bin/python3 -IB /usr/libexec/stratotensor-studio/initialize.py
test ! -e "$secret"
echo "Verified automatic initialization, reinstall and credential removal"
cp "$pkg" /result/
cd /result
sha256sum *.rpm > SHA256SUMS
