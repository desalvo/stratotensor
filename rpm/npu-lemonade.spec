# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-plugin-npu-lemonade
Version: 0.1.0
Release: 0.early.%{sequence}%{?dist}
Summary: Local Lemonade NPU and hybrid model adapter for StratoTensor Studio
License: EUPL-1.2
URL: https://github.com/desalvo/stratotensor
ExclusiveArch: x86_64
Source0: lemonade_worker.py
Source1: LICENSE
Source2: lemonade.conf
Source3: lemond-resume.conf
BuildRequires: systemd-rpm-macros
Requires(post): systemd
Requires(postun): systemd
Requires: stratotensor-studio-server%{?_isa} = %{version}-%{release}
Requires: python3 >= 3.11
Requires: stratotensor-lemonade-server%{?_isa} >= 2026.51.5-1.early.%{sequence}%{?dist}

%description
Isolated protocol 1 worker for the packaged local Lemonade endpoint.
Load a supported model in Lemonade. An administrator may override
STRATO_LEMONADE_BASE in the Studio environment file.
Device placement is reported by the provider.

%prep
cp %{SOURCE1} LICENSE

%install
root=%{buildroot}%{_libexecdir}/stratotensor-studio/plugins/npu-lemonade
install -Dm644 %{SOURCE0} "$root/worker.py"
echo '{"protocol":1,"id":"npu-lemonade","completion":"bound-v1"}' > "$root/plugin.json"
install -Dm644 %{SOURCE2} %{buildroot}%{_unitdir}/stratotensor-studio.service.d/50-lemonade.conf

install -Dm644 %{SOURCE3} %{buildroot}%{_unitdir}/lemond.service.d/50-stratotensor-resume.conf

%post
if test -d /run/systemd/system; then systemctl daemon-reload || :; fi

%postun
if test "$1" -eq 0; then rm -f /var/lib/lemonade/.stratotensor-resume.json; fi
if test -d /run/systemd/system; then systemctl daemon-reload || :; fi

%files
%license LICENSE
%{_libexecdir}/stratotensor-studio/plugins/npu-lemonade
%{_unitdir}/stratotensor-studio.service.d/50-lemonade.conf
%{_unitdir}/lemond.service.d/50-stratotensor-resume.conf
