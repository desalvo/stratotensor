#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Build from the same pinned upstream tree as the private CPU server.
set -euo pipefail
export ROCM_PATH=${ROCM_PATH:-/opt/rocm}
export PATH="$ROCM_PATH/llvm/bin:$ROCM_PATH/bin:/usr/bin:/bin"
test "$EUID" = 0 || { echo "Run as root to install the local HIP worker." >&2; exit 1; }
for cmd in clang++ cmake make tar; do command -v "$cmd"; done
work=$(mktemp -d)
dest=/usr/local/libexec/stratotensor-studio
trap 'rm -rf "$work"' EXIT
cd "$work"
tar -xzf /usr/libexec/stratotensor-studio/llama-source.tar.gz
cmake -S source -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_HIP_COMPILER="$(command -v clang++)" -DCMAKE_HIP_COMPILER_ROCM_ROOT="$ROCM_PATH" \
  -DCMAKE_HIP_ARCHITECTURES=gfx1151 -DGGML_HIP=ON -DGGML_HIP_RCCL=OFF \
  -DCMAKE_INSTALL_RPATH="$ROCM_PATH/lib;$ROCM_PATH/lib64" -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON \
  -DBUILD_SHARED_LIBS=OFF -DGGML_STATIC=OFF -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=OFF \
  -DGGML_OPENMP=OFF -DGGML_CCACHE=OFF -DLLAMA_OPENSSL=OFF \
  -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_APP=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_NUMBER=13414 -DLLAMA_BUILD_COMMIT=ce8635e3
cmake --build build --parallel "${JOBS:-4}" --target llama-server
build/bin/llama-server --list-devices 2>&1 | tee devices
grep -Eq 'ROCm[0-9]+:' devices || { echo "No ROCm device found" >&2; exit 1; }
install -d -m755 "$dest"
install -m755 build/bin/llama-server "$dest/llama-server-hip-b13414.new"
mv -f "$dest/llama-server-hip-b13414.new" "$dest/llama-server-hip-b13414"
echo "Refresh Server models in Studio."
