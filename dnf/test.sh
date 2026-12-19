#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
cat /etc/rocky-release
rpm --import /feed/RPM-GPG-KEY-stratotensor-early
rpmkeys --checksig /feed/dnf/*.rpm
dnf -qy --setopt=localpkg_gpgcheck=1 install /feed/stratotensor-release-early.rpm
repo=/etc/yum.repos.d/stratotensor-early.repo
grep -Fx 'baseurl=https://desalvo.github.io/stratotensor/early-release/dnf/' "$repo"
# Use a transient URL so %config(noreplace) sees the pristine v1 file.
dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
  --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early
test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-2.el10.noarch
rpm -V stratotensor-release-early
grep -Fq stratotensor-plugin-ggml-hip "$repo"
sed -i 's|^baseurl=.*|baseurl=file:///feed/dnf/|' "$repo"
dnf -qy --disablerepo='*' --enablerepo=stratotensor-early makecache
name=stratotensor-studio-server
dnf -qy install "$name-0.1.0-0.early.2.el10.x86_64"
db=/var/lib/stratotensor-studio/.stratotensor-trial/studio/knowledge.sqlite3
test -s "$db"
before=$(sha256sum "$db")
dnf -qy upgrade "$name"
latest=$(basename "$(ls -1v /feed/dnf/stratotensor-studio-server-*.rpm | tail -1)" .rpm)
test "$(rpm -q "$name")" = "$latest"
rpm -V "$name"
if compgen -G "/feed/dnf/stratotensor-plugin-native-hip-*.rpm" >/dev/null; then
    plugins=({native,llamacpp}-{hip,cuda} npu-lemonade)
    if compgen -G "/feed/dnf/stratotensor-plugin-ggml-hip-*.rpm" >/dev/null; then
        plugins+=(ggml-hip ggml-cuda)
    fi
    for plugin in "${plugins[@]}"; do
        version=${latest#stratotensor-studio-server-}
        test -f "/feed/dnf/stratotensor-plugin-$plugin-$version.rpm"
        dnf -q --disablerepo='*' --enablerepo=stratotensor-early list --available "stratotensor-plugin-$plugin"
    done
    test -z "$(ls -A /usr/libexec/stratotensor-studio/plugins)"
    dnf -qy install stratotensor-plugin-npu-lemonade
    rpm -V stratotensor-plugin-npu-lemonade
    dnf -qy --noautoremove remove stratotensor-plugin-npu-lemonade
    rpm -V "$name"
fi
dnf -qy downgrade "$name-0.1.0-0.early.2.el10.x86_64"
test "$(rpm -q "$name")" = "$name-0.1.0-0.early.2.el10.x86_64"
test "$before" = "$(sha256sum "$db")"
echo "Verified signed DNF install, upgrade to $latest, rollback and database preservation"
