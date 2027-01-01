# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-rc21
Version: 0.1.0
Release: 0.rc21.%{sequence}%{?dist}
Summary: Standalone StratoTensor RC21 benchmark kit
License: EUPL-1.2 AND MIT AND BSD-2-Clause AND Apache-2.0
Provides: bundled(llama.cpp) = 13414
URL: https://github.com/desalvo/stratotensor
ExclusiveArch: x86_64
Source0: fieldkit.tar.gz
Requires: python3 >= 3.11
Requires: /usr/bin/id
# Replace only superseded, independently named field kits.
Obsoletes: stratotensor-rc11 < 0.1.0-1
Obsoletes: stratotensor-rc12 < 0.1.0-1
Obsoletes: stratotensor-rc13 < 0.1.0-1
Obsoletes: stratotensor-rc14 < 0.1.0-1
Obsoletes: stratotensor-rc15 < 0.1.0-1
Obsoletes: stratotensor-rc16 < 0.1.0-1
Obsoletes: stratotensor-rc17 < 0.1.0-1
Obsoletes: stratotensor-rc18 < 0.1.0-1
Obsoletes: stratotensor-rc19 < 0.1.0-1
Obsoletes: stratotensor-rc20 < 0.1.0-1

# Keep ELF dependency checks for the CPU programs. The HIP workers in the
# private plugin tree are optional and use a host-provided ROCm installation.
%global __requires_exclude_from ^%{_libexecdir}/%{name}/plugins/.*$
%global debug_package %{nil}
%global _build_id_links none

%description
Run local CPU benchmarks and optional HIP or XDNA trials on demand.
No services, model weights, drivers or accelerator runtimes are installed.

%prep
%setup -q -n fieldkit

%install
root=%{buildroot}%{_libexecdir}/%{name}
mkdir -p "$root"
cp -a payload/. "$root/"
install -Dm755 %{name}-bench %{buildroot}%{_bindir}/%{name}-bench

%files
%license licenses/*
%doc README.md LEGGIMI.md
%{_libexecdir}/%{name}
%{_bindir}/%{name}-bench
