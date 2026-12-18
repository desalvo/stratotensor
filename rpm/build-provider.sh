#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Build the pinned CPU-only OpenAI-compatible worker inside Rocky 10.
set -euo pipefail
out=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
cp -r /src/out/llama.cpp source
rm -rf source/.git
cmake -S source -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS_RELEASE="-O3 -march=x86-64-v3 -DNDEBUG" \
  -DCMAKE_CXX_FLAGS_RELEASE="-O1 -march=x86-64-v3 -DNDEBUG" \
  -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=OFF \
  -DGGML_OPENMP=OFF -DGGML_CCACHE=OFF -DLLAMA_OPENSSL=OFF \
  -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_APP=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_NUMBER=13414 -DLLAMA_BUILD_COMMIT=ce8635e3
cmake --build build --parallel 3 --target llama-server
build/bin/llama-server --version
install -m755 build/bin/llama-server "$out/llama-server"
# Preserve upstream copyright and license statements including in-source notices.
tar -C source -czf "$out/llama-notices.tar.gz" LICENSE vendor
install -m644 source/LICENSE "$out/llama-LICENSE"
