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
  --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-2.el10.noarch
test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-2.el10.noarch
rpm -V stratotensor-release-early
if compgen -G '/feed/dnf/stratotensor-plugin-searxng-*.rpm' >/dev/null; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-3.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-3.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-5.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-4.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-6.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-5.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-5.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-7.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-6.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-6.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-8.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-7.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-7.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-9.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-8.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-8.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-10.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-9.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-9.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-11.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-10.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-10.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-12.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-11.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-11.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-13.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-12.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-12.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-14.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-13.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-13.el10.noarch
    rpm -V stratotensor-release-early
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-15.el10.noarch.rpm ]]; then
    dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
      --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early-1-14.el10.noarch
    test "$(rpm -q stratotensor-release-early)" = stratotensor-release-early-1-14.el10.noarch
    rpm -V stratotensor-release-early
fi
dnf -qy --disablerepo='*' --enablerepo=stratotensor-early \
  --setopt=stratotensor-early.baseurl=file:///feed/dnf/ upgrade stratotensor-release-early
expected_release=stratotensor-release-early-1-2.el10.noarch
if compgen -G '/feed/dnf/stratotensor-lemonade-server-*.rpm' >/dev/null; then
    expected_release=stratotensor-release-early-1-3.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-lemonade-server(,|$)' "$repo"
fi
if compgen -G '/feed/dnf/stratotensor-plugin-searxng-*.rpm' >/dev/null; then
    expected_release=stratotensor-release-early-1-4.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-plugin-searxng(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-5.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-5.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc11(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-6.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-6.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc12(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-7.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-7.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc13(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-8.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-8.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc14(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-9.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-9.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc15(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-10.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-10.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc16(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-11.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-11.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc17(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-12.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-12.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc18(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-13.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-13.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc19(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-14.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-14.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc20(,|$)' "$repo"
fi
if [[ -f /feed/dnf/stratotensor-release-early-1-15.el10.noarch.rpm ]]; then
    expected_release=stratotensor-release-early-1-15.el10.noarch
    grep -Eq '^includepkgs=.*stratotensor-rc21(,|$)' "$repo"
fi
test "$(rpm -q stratotensor-release-early)" = "$expected_release"
rpm -V stratotensor-release-early
grep -Fq stratotensor-plugin-ggml-hip "$repo"
sed -i 's|^baseurl=.*|baseurl=file:///feed/dnf/|' "$repo"
dnf -qy --disablerepo='*' --enablerepo=stratotensor-early makecache
name=stratotensor-studio-server
# Upgrade and roll back across the actual window, including gaps in CI numbers.
mapfile -t versions < <(printf '%s\n' /feed/dnf/stratotensor-studio-server-*.rpm | sort -V)
(( ${#versions[@]} >= 2 && ${#versions[@]} <= 3 ))
oldest=$(basename "${versions[0]}" .rpm)
latest=$(basename "${versions[-1]}" .rpm)
echo "DNF window: ${#versions[@]} releases from $oldest through $latest"
dnf -qy install "$oldest"
test "$(rpm -q "$name")" = "$oldest"
db=/var/lib/stratotensor-studio/.stratotensor-trial/studio/knowledge.sqlite3
test -s "$db"
before=$(sha256sum "$db")
dnf -qy upgrade "$name"
test "$(rpm -q "$name")" = "$latest"
rpm -V "$name"
if compgen -G "/feed/dnf/stratotensor-plugin-native-hip-*.rpm" >/dev/null; then
    plugins=({native,llamacpp}-{hip,cuda} npu-lemonade)
    if compgen -G "/feed/dnf/stratotensor-plugin-ggml-hip-*.rpm" >/dev/null; then
        plugins+=(ggml-hip ggml-cuda)
    fi
    if [[ "$expected_release" =~ ^stratotensor-release-early-1-([456789]|10|11|12|13|14|15)[.]el10[.]noarch$ ]]; then
        plugins+=(searxng)
    fi
    for plugin in "${plugins[@]}"; do
        version=${latest#stratotensor-studio-server-}
        test -f "/feed/dnf/stratotensor-plugin-$plugin-$version.rpm"
        dnf -q --disablerepo='*' --enablerepo=stratotensor-early list --available "stratotensor-plugin-$plugin"
    done
    test -z "$(ls -A /usr/libexec/stratotensor-studio/plugins)"
    if rpm -q stratotensor-lemonade-server; then exit 1; fi
    dnf -qy install stratotensor-plugin-npu-lemonade
    rpm -V stratotensor-plugin-npu-lemonade
    if [[ "$expected_release" =~ ^stratotensor-release-early-1-([3456789]|10|11|12|13|14|15)[.]el10[.]noarch$ ]]; then
        rpm -V stratotensor-lemonade-server
        grep -Fx 'Environment=STRATO_LEMONADE_BASE=http://127.0.0.1:13305/v1' \
          /usr/lib/systemd/system/stratotensor-studio.service.d/50-lemonade.conf
        test -f /lemonade-test.sh
        bash /lemonade-test.sh
    fi
    dnf -qy --noautoremove remove stratotensor-plugin-npu-lemonade
    if [[ "$expected_release" =~ ^stratotensor-release-early-1-([456789]|10|11|12|13|14|15)[.]el10[.]noarch$ ]]; then
        dnf -qy install stratotensor-plugin-searxng
        rpm -V stratotensor-plugin-searxng
        runuser -u stratostudio -- python3 -IB -c 'import sys; sys.path.insert(0,"/usr/libexec/stratotensor-studio/tools"); import internal_search; assert internal_search.status()["ready"]'
        dnf -qy --noautoremove remove stratotensor-plugin-searxng
        test ! -e /usr/libexec/stratotensor-searxng
    fi
    rpm -V "$name"
fi
if [[ "$latest" == *.rc21.el10.x86_64 ]]; then
    if compgen -G "/feed/dnf/stratotensor-rc20-*.rpm" >/dev/null; then
        dnf -qy --setopt=obsoletes=0 install stratotensor-rc20
        test -x /usr/bin/stratotensor-rc20-bench
    fi
    dnf -qy --best install stratotensor-rc21
    test ! -e /usr/bin/stratotensor-rc20-bench
    bash /check-rc21.sh
    dnf -qy --noautoremove remove stratotensor-rc21
    test ! -e /usr/bin/stratotensor-rc21-bench
    rpm -V "$name"
fi
dnf -qy downgrade "$oldest"
test "$(rpm -q "$name")" = "$oldest"
test "$before" = "$(sha256sum "$db")"
echo "Verified signed DNF install, upgrade to $latest, rollback and database preservation"
