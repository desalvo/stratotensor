#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Cross-compile for the APU in the disposable EL10 builder. Never require /dev/kfd here.
set -euo pipefail
out=$1
cat >/etc/yum.repos.d/strato-rocm.repo <<'REPO'
[strato-rocm]
name=ROCm 7.2.4 EL10
baseurl=https://repo.radeon.com/rocm/el10/7.2.4/main
enabled=0
gpgcheck=1
gpgkey=https://repo.radeon.com/rocm/rocm.gpg.key
REPO
dnf -y --enablerepo=strato-rocm --setopt=install_weak_deps=False install \
    rocm-llvm rocm-device-libs hipcc hip-devel hipblas-devel rocblas-devel numactl-libs zlib-devel
dnf clean all
export ROCM_PATH=/opt/rocm
export PATH="$ROCM_PATH/llvm/bin:$ROCM_PATH/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$ROCM_PATH/lib:$ROCM_PATH/lib64"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
for arch in gfx1151 gfx1103; do
flags=()
if [[ $arch == gfx1103 ]]; then flags=(-DSTRATO_PHOENIX); fi
mkdir -p "$out/$arch"
echo "Compiling StratoTensor for $arch"
hipcc -std=c++20 -O3 -ffp-contract=off -DSTRATO_HAS_HIP "${flags[@]}" --offload-arch="$arch" \
    -I/src/include -c /src/src/hip_matrix.hip -o matrix.o
for name in bench decoder; do
    main=hip_bench
    if [[ $name == decoder ]]; then main=decode_model; fi
    g++ -std=c++20 -O3 -mno-fma -ffp-contract=off -DSTRATO_HAS_HIP "${flags[@]}" -pthread \
        -I/src/include -c "/src/src/$main.cpp" -o main.o
    # Non-RDC HIP compilation already embeds the gfx1151 device image in matrix.o.
    # Link the host with the runtime explicitly. hipcc injects a versioned SDK RUNPATH.
    g++ main.o matrix.o -pthread -L"$ROCM_PATH/lib" -Wl,-rpath-link,"$ROCM_PATH/lib" -lamdhip64 -o "$out/$arch/$name"
    readelf -d "$out/$arch/$name" > dynamic
    grep libamdhip64 dynamic
    if grep -E 'RPATH|RUNPATH' dynamic; then exit 1; fi
done
done
echo "Compiling llama.cpp b13414 for HIP"
cp -r /src/out/llama.cpp source
rm -rf source/.git
# The source is owned by Studio. Use the same pinned library targets as llama-server.
cat >>source/CMakeLists.txt <<'CMAKE'

add_executable(strato-ggml /src/src/ggml_worker.cpp)
target_compile_features(strato-ggml PRIVATE cxx_std_17)
target_compile_definitions(strato-ggml PRIVATE STRATO_GGML_ACCELERATED)
target_link_libraries(strato-ggml PRIVATE llama ggml)
set_target_properties(strato-ggml PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
CMAKE
cmake -S source -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_HIP_COMPILER="$ROCM_PATH/llvm/bin/clang++" -DCMAKE_HIP_COMPILER_ROCM_ROOT="$ROCM_PATH" \
  -DCMAKE_HIP_ARCHITECTURES="gfx1151;gfx1103" -DGGML_HIP=ON -DGGML_HIP_RCCL=OFF \
  -DCMAKE_CXX_FLAGS_RELEASE="-O1 -march=x86-64-v3 -DNDEBUG" -DCMAKE_SKIP_RPATH=ON \
  -DBUILD_SHARED_LIBS=OFF -DGGML_STATIC=OFF -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=OFF \
  -DGGML_OPENMP=OFF -DGGML_CCACHE=OFF -DLLAMA_OPENSSL=OFF \
  -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_APP=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_NUMBER=13414 -DLLAMA_BUILD_COMMIT=ce8635e3
bash /src/rpm/build-direct.sh
install -m755 build/bin/strato-ggml "$out/strato-ggml"
ldd "$out/strato-ggml" | tee direct-deps
if grep -q 'not found' direct-deps; then exit 1; fi
grep -q libamdhip64 direct-deps
install -m755 build/bin/llama-server "$out/llama-server-hip"
"$out/llama-server-hip" --version
