#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
cd /src/packaging/lemonade
sequence=${1:-0}
[[ "$sequence" =~ ^[0-9]+([.]rc17)?$ ]]
# On EL10 systemd-devel requires matching systemd-rpm-macros when
# rpm-build is present. Let that dependency select the exact build even
# when BaseOS advertises a newer macro package than AppStream supports.
dnf -qy --enablerepo=crb --allowerasing install rpm-build gcc-c++ make cmake python3 tar gzip \
    libcurl-devel libzstd-devel openssl-devel git-core pkgconf-pkg-config zlib-devel \
    systemd-devel libdrm-devel libcap-devel util-linux
devel=$(rpm -q --qf '%{VERSION}-%{RELEASE}' systemd-devel)
macros=$(rpm -q --qf '%{VERSION}-%{RELEASE}' systemd-rpm-macros)
if [[ -z "$devel" || "$devel" != "$macros" ]]; then
    echo "Incompatible systemd build packages (devel $devel, macros $macros)" >&2
    exit 1
fi
echo "Verified systemd development headers and RPM macros at $devel"
top=$(mktemp -d)
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
cp lemond.service "$top/SOURCES/"
fetch_source() {
    curl -fsSL --retry 4 "https://codeload.github.com/$2/tar.gz/$3" -o "$top/SOURCES/$1.tar.gz"
    tar -tzf "$top/SOURCES/$1.tar.gz" > "$top/$1.list"
    grep -Fxq "${2##*/}-$3/" "$top/$1.list"
}
fetch_source lemonade lemonade-sdk/lemonade f4080ebd4060f9fc0688336a6572a0db40c0acd6
fetch_source json nlohmann/json 9cca280a4d0ccf0c08f47a99aa71d1b0e52f8d03
fetch_source cli11 CLIUtils/CLI11 6c7b07a878ad834957b98d0f9ce1dbe0cb204fc9
fetch_source httplib yhirose/cpp-httplib d66d9a95997d51a8ba9822a611d1267757741535
fetch_source libwebsockets warmcat/libwebsockets 4415e84c095857629863804e941b9e1c2e9347ef
(cd "$top/SOURCES" && sha256sum --strict -c /src/packaging/lemonade/SHA256SUMS)
rpmbuild -bb --define "_topdir $top" --define "sequence $sequence" lemonade.spec
cp "$top"/RPMS/x86_64/*.rpm /result/
