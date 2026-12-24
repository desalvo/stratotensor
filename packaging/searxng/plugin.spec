# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-plugin-searxng
Version: 0.1.0
Release: 0.early.%{sequence}%{?dist}
Summary: Embedded on-demand Google and Bing search for StratoTensor Studio
License: AGPL-3.0-or-later AND EUPL-1.2 AND MIT AND BSD-3-Clause AND Apache-2.0
URL: https://github.com/desalvo/stratotensor
Source0: engine.tar.gz
ExclusiveArch: x86_64
Requires: python3 >= 3.12
Requires: python3 < 3.13
Requires: ca-certificates
Provides: bundled(searxng) = 2026.12.23
%global debug_package %{nil}
%global __provides_exclude_from ^%{_libexecdir}/stratotensor-searxng/vendor/.*$
%global __requires_exclude_from ^%{_libexecdir}/stratotensor-searxng/vendor/.*$
%global __brp_python_bytecompile %{nil}

%description
Private single-request SearXNG worker with bundled engines, source and dependencies.
Only Studio can select the search provider. No daemon or network listener is installed.

%install
root=%{buildroot}%{_libexecdir}/stratotensor-searxng
mkdir -p "$root"
tar -xzf %{SOURCE0} -C "$root"
install -Dm644 "$root/LICENSE" %{buildroot}%{_licensedir}/%{name}/LICENSE

%files
%license %{_licensedir}/%{name}/LICENSE
%{_libexecdir}/stratotensor-searxng
