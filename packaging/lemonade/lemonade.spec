# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-lemonade-server
Version: 2026.51.5
%{!?sequence:%global sequence 0}
%if "%{sequence}" != "0"
Release: 1.early.%{sequence}%{?dist}
%else
Release: 1%{?dist}
%endif
Summary: Local Lemonade inference server and command-line client for StratoTensor
License: Apache-2.0 AND MIT AND BSD-3-Clause
URL: https://github.com/lemonade-sdk/lemonade
ExclusiveArch: x86_64
Source0: lemonade.tar.gz
Source1: lemond.service
Source2: json.tar.gz
Source3: cli11.tar.gz
Source4: httplib.tar.gz
Source5: libwebsockets.tar.gz
BuildRequires: gcc-c++ cmake make python3 pkgconf-pkg-config libcurl-devel libzstd-devel openssl-devel zlib-devel systemd-devel systemd-rpm-macros libdrm-devel libcap-devel
Requires(pre): shadow-utils
Requires(pre): /usr/bin/getent
Requires: systemd ca-certificates tar gzip unzip
Conflicts: lemonade-server
Provides: bundled(nlohmann-json) = 3.11.3
Provides: bundled(cli11) = 2.4.2
Provides: bundled(cpp-httplib)
Provides: bundled(libwebsockets) = 4.3.3
%global debug_package %{nil}

%description
Lemonade headless server with local CLI and resources. Backend engines,
firmware and model weights are provisioned independently.

%prep
%setup -q -c -T
tar -xzf %{SOURCE0} --strip-components=1
echo %{version} > .version
mkdir -p deps/{json,cli11,httplib,libwebsockets}
tar -xzf %{SOURCE2} -C deps/json --strip-components=1
tar -xzf %{SOURCE3} -C deps/cli11 --strip-components=1
tar -xzf %{SOURCE4} -C deps/httplib --strip-components=1
tar -xzf %{SOURCE5} -C deps/libwebsockets --strip-components=1
mkdir notices
for lib in json cli11 httplib libwebsockets; do
    mkdir notices/$lib
    cp -a deps/$lib/LICENSE* notices/$lib/
done
if test -f NOTICE; then cp NOTICE notices/; fi

%build
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
    -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_SKIP_RPATH=ON \
    -DBUILD_WEB_APP=OFF -DBUILD_TESTING=OFF -DFETCHCONTENT_FULLY_DISCONNECTED=ON \
    -DFETCHCONTENT_SOURCE_DIR_JSON="$PWD/deps/json" \
    -DFETCHCONTENT_SOURCE_DIR_CLI11="$PWD/deps/cli11" \
    -DFETCHCONTENT_SOURCE_DIR_HTTPLIB="$PWD/deps/httplib" \
    -DFETCHCONTENT_SOURCE_DIR_LIBWEBSOCKETS="$PWD/deps/libwebsockets"
cmake --build build --parallel 3 --target embeddable

%install
mkdir -p %{buildroot}/var/{lib,cache}/lemonade
root=%{buildroot}%{_libexecdir}/stratotensor-lemonade
mkdir -p "$root/resources" %{buildroot}%{_bindir}
cd build/lemonade-embeddable-%{version}-*/
install -m755 lemond lemonade "$root/"
if test -f lemonade-hip-probe; then install -m755 lemonade-hip-probe "$root/"; fi
install -m644 resources/* "$root/resources/"
ln -s ../libexec/stratotensor-lemonade/lemonade %{buildroot}%{_bindir}/lemonade
install -Dm644 %{SOURCE1} %{buildroot}%{_unitdir}/lemond.service

%pre
getent group lemonade >/dev/null || groupadd -r lemonade || exit 1
getent passwd lemonade >/dev/null || useradd -r -M -g lemonade -d /var/lib/lemonade -s /sbin/nologin lemonade || exit 1
test "$(id -u lemonade)" != 0 && test "$(id -gn lemonade)" = lemonade && test "$(getent passwd lemonade | cut -d: -f6)" = /var/lib/lemonade || exit 1
if getent group render >/dev/null; then usermod -aG render lemonade || exit 1; fi

%post
%systemd_post lemond.service
# Explicit server installation opts in to the local service. Do not start it
# in an image build/chroot, and do not re-enable a disabled service on upgrades.
if test "$1" -eq 1 && test -d /run/systemd/system; then
    systemctl daemon-reload || :
    systemctl --no-block enable --now lemond.service || :
fi

%preun
%systemd_preun lemond.service

%postun
%systemd_postun_with_restart lemond.service

%files
%license LICENSE notices
%{_bindir}/lemonade
%{_libexecdir}/stratotensor-lemonade
%{_unitdir}/lemond.service
%attr(0750,lemonade,lemonade) %dir /var/lib/lemonade
%attr(0750,lemonade,lemonade) %dir /var/cache/lemonade
