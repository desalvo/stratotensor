# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-studio-server
Version: 0.1.0
Release: 0.early.%{sequence}%{?dist}
Summary: Local StratoTensor Studio with authenticated chat and optional HIP
License: EUPL-1.2 AND MIT AND BSD-2-Clause AND Apache-2.0
Provides: bundled(llama.cpp) = 13414
URL: https://github.com/desalvo/stratotensor
ExclusiveArch: x86_64
Source0: studio.tar.gz
Source1: stratotensor-studio.service
Source2: stratotensor-studio
Source3: studio.conf
Source4: initialize.py
Source5: llama-server
Source6: llama-LICENSE
Source7: llama-notices.tar.gz
Source8: llama-server-hip
Source9: bench
Source10: decoder
# Only optional accelerator workers need ROCm. Preserve dependency scanning elsewhere.
%global __requires_exclude_from ^%{_libexecdir}/stratotensor-studio/gfx1151/.*$
# Only request the optional BLAS runtime on existing AMD HIP installations.
# The same RPM must remain usable with no AMD repository on CPU-only machines.
Recommends: (hipblas if hip-runtime-amd)
Recommends: (rocblas if hip-runtime-amd)
Recommends: (hipblaslt if hip-runtime-amd)
Requires: python3 >= 3.11
Requires: nodejs >= 20
Requires: /usr/bin/curl
Requires: systemd
Requires(post): systemd
Requires(post): /usr/sbin/runuser
Requires(post): python3 >= 3.11
Requires(pre): shadow-utils
Requires(pre): /usr/bin/getent
%global debug_package %{nil}

%description
Self-contained development build for Rocky Linux 10. Runs Studio and its
resident worker as a dedicated account. Includes a private llama.cpp CPU
provider for Qwen over a Unix socket. The model is fetched on first start
with a pinned SHA-256. Includes native and llama.cpp HIP executables for gfx1151.
ROCm runtime libraries are optional and external.

%prep
%setup -q -n StratoTensor
cp %{SOURCE6} llama-LICENSE
cp %{SOURCE7} llama-notices.tar.gz

%install
root=%{buildroot}%{_libexecdir}/stratotensor-studio
mkdir -p "$root"
cp -a apps bin docs native tools COMMIT trial.py "$root"/
install -m755 %{SOURCE5} "$root/llama-server"
install -Dm755 %{SOURCE8} "$root/gfx1151/llama-server-hip"
install -m755 %{SOURCE9} "$root/gfx1151/bench"
install -m755 %{SOURCE10} "$root/gfx1151/decoder"
install -m644 %{SOURCE4} "$root/initialize.py"
install -dm700 %{buildroot}/etc/stratotensor-studio
install -Dm755 %{SOURCE2} %{buildroot}%{_bindir}/stratotensor-studio
install -Dm644 %{SOURCE1} %{buildroot}/usr/lib/systemd/system/stratotensor-studio.service
install -Dm644 %{SOURCE3} %{buildroot}/etc/sysconfig/stratotensor-studio
install -dm700 %{buildroot}/var/lib/stratotensor-studio

%pre
getent group stratostudio >/dev/null || groupadd -r stratostudio || exit 1
if ! getent passwd stratostudio >/dev/null; then
    useradd -r -M -g stratostudio -d /var/lib/stratotensor-studio -s /sbin/nologin stratostudio || exit 1
fi
test "$(id -u stratostudio)" != 0 && test "$(id -gn stratostudio)" = stratostudio && test "$(getent passwd stratostudio | cut -d: -f6)" = /var/lib/stratotensor-studio || exit 1

%post
/usr/bin/python3 -IB %{_libexecdir}/stratotensor-studio/initialize.py "$1" || exit 1

%preun
if test "$1" -eq 0 && test -d /run/systemd/system; then
    systemctl disable --now stratotensor-studio.service || :
fi

%postun
if test -d /run/systemd/system; then systemctl daemon-reload || :; fi

%files
%license LICENSE llama-LICENSE llama-notices.tar.gz
%doc LEGGIMI.md README.md
%{_libexecdir}/stratotensor-studio
%{_bindir}/stratotensor-studio
/usr/lib/systemd/system/stratotensor-studio.service
%dir %attr(0700,root,root) /etc/stratotensor-studio
%config(noreplace) /etc/sysconfig/stratotensor-studio
%dir %attr(0700,stratostudio,stratostudio) /var/lib/stratotensor-studio
