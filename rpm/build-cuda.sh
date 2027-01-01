#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Build the isolated CUDA workers on EL10 without a physical GPU or driver.
set -euo pipefail
[[ $1 =~ ^[0-9]+([.]rc21)?$ ]]
cat >/etc/yum.repos.d/strato-cuda.repo <<'REPO'
[strato-cuda]
name=CUDA EL10 x86_64
baseurl=https://developer.download.nvidia.com/compute/cuda/repos/rhel10/x86_64/
enabled=0
gpgcheck=1
gpgkey=https://developer.download.nvidia.com/compute/cuda/repos/rhel10/x86_64/CDF6BA43.pub
REPO
dnf -y --enablerepo=strato-cuda --setopt=install_weak_deps=False install \
    gcc-c++ make cmake tar gzip python3 rpm-build cuda-nvcc-13-1 cuda-cudart-devel-13-1 \
    cuda-cccl-13-1 cuda-nvml-devel-13-1 libcublas-devel-13-1
dnf clean all
export CUDA_HOME=/usr/local/cuda-13.1
export PATH="$CUDA_HOME/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$CUDA_HOME/lib64"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
out=$work/plugins
cp /src/src/hip_matrix.hip matrix.cu
for sm in 86 89 120; do
    arch=sm_$sm
    mkdir -p "$out/$arch"
    flags=(-std=c++20 -O3 -I/src/include -DSTRATO_HAS_CUDA "-DSTRATO_CUDA_SM_$sm")
    nvcc "${flags[@]}" -arch="$arch" --fmad=false -c matrix.cu -o matrix.o
    for name in bench decoder; do
        main=hip_bench
        if [[ $name == decoder ]]; then main=decode_model; fi
        g++ "${flags[@]}" -mno-fma -ffp-contract=off -pthread -c "/src/src/$main.cpp" -o main.o
        g++ main.o matrix.o -pthread -L"$CUDA_HOME/lib64" -lcudart -o "$out/$arch/$name"
        readelf -d "$out/$arch/$name" | grep libcudart
    done
done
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
# Generate both sm_86 machine code and forward-compatible compute_86 PTX.
cmake -S source -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CUDA_ARCHITECTURES=86 -DGGML_CUDA=ON -DGGML_CUDA_NO_VMM=ON -DGGML_CUDA_NCCL=OFF \
  -DCMAKE_CUDA_RUNTIME_LIBRARY=Shared -DGGML_CUDA_COMPRESSION_MODE=size \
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
grep -q libcublas direct-deps
install -m755 build/bin/llama-server "$out/llama-server-cuda"
ldd "$out/llama-server-cuda" | tee deps
grep -q libcublas deps
if grep -q 'not found' deps; then exit 1; fi
"$out/llama-server-cuda" --version
bash /src/rpm/package-plugins.sh cuda "$out" "$1"
cd /result
sha256sum *.rpm > SHA256SUMS
