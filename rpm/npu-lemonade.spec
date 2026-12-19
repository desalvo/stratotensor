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
Requires: stratotensor-studio-server%{?_isa} = %{version}-%{release}
Requires: python3 >= 3.11

%description
Isolated protocol 1 worker for a separately managed Lemonade endpoint.
Configure STRATO_LEMONADE_BASE and load a supported model in Lemonade.
Device placement is reported by the provider.

%prep
cp %{SOURCE1} LICENSE

%install
root=%{buildroot}%{_libexecdir}/stratotensor-studio/plugins/npu-lemonade
install -Dm644 %{SOURCE0} "$root/worker.py"
echo '{"protocol":1,"id":"npu-lemonade"}' > "$root/plugin.json"

%files
%license LICENSE
%{_libexecdir}/stratotensor-studio/plugins/npu-lemonade
