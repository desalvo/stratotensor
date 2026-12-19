# SPDX-License-Identifier: EUPL-1.2
Name: stratotensor-plugin-%{engine}-%{backend}
Version: 0.1.0
Release: 0.early.%{sequence}%{?dist}
Summary: StratoTensor %{engine} GPU plugin for %{backend}
ExclusiveArch: x86_64
URL: https://github.com/desalvo/stratotensor
Source0: plugin.tar.gz
Requires: stratotensor-studio-server%{?_isa} = %{version}-%{release}
%global debug_package %{nil}
%if "%{engine}" == "ggml"
License: EUPL-1.2 AND MIT AND BSD-2-Clause AND Apache-2.0
Provides: bundled(llama.cpp) = 13414
%elif "%{engine}" == "llamacpp"
License: MIT AND BSD-2-Clause AND Apache-2.0
Provides: bundled(llama.cpp) = 13414
%else
License: EUPL-1.2
%endif
# Vendor packages install outside the default loader path. Name the runtime
# RPMs explicitly instead of requiring unexported SONAME capabilities.
%global __requires_exclude ^lib(amdhip64|hipblas|hipblaslt|rocblas|hsa-runtime64|cuda|cudart|cublas|cublasLt)\\.so.*
%if "%{backend}" == "hip"
Requires: hip-runtime-amd >= 7.2
Requires: hip-runtime-amd < 8
%if "%{engine}" != "native"
Requires: hipblas
Requires: hipblaslt
Requires: rocblas
%endif
%else
Requires: cuda-cudart-13-1
%if "%{engine}" != "native"
Requires: libcublas-13-1
%endif
%endif

%description
Private process plugin for StratoTensor Studio. GPU drivers and device access
are managed by the host. This package does not modify the kernel or drivers.

%prep
%setup -q -n plugin

%install
root=%{buildroot}%{_libexecdir}/stratotensor-studio/plugins/%{engine}-%{backend}
mkdir -p "$root"
cp -a payload/. "$root/"

%files
%license licenses/*
%{_libexecdir}/stratotensor-studio/plugins/%{engine}-%{backend}
