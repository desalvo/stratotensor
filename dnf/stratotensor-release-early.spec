# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-release-early
Version: 1
Release: 11.el10
Summary: StratoTensor early RPM channel for Rocky Linux 10
License: EUPL-1.2
BuildArch: noarch
Source0: stratotensor-early.repo
Source1: RPM-GPG-KEY-stratotensor-early
Source2: LICENSE

%description
DNF repository configuration and public signing key for early Studio builds.

%install
install -Dm644 %{SOURCE0} %{buildroot}/etc/yum.repos.d/stratotensor-early.repo
install -Dm644 %{SOURCE1} %{buildroot}/etc/pki/rpm-gpg/RPM-GPG-KEY-stratotensor-early
install -Dm644 %{SOURCE2} %{buildroot}/usr/share/licenses/%{name}/LICENSE

%files
%config(noreplace) /etc/yum.repos.d/stratotensor-early.repo
/etc/pki/rpm-gpg/RPM-GPG-KEY-stratotensor-early
%license /usr/share/licenses/%{name}/LICENSE
