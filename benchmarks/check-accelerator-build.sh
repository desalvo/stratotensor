#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run inside a disposable Rocky 10 container with the checkout mounted at /src:ro.
set -euo pipefail
export LC_ALL=C
scratch=$(mktemp -d)
case ${1:-} in
    hip)
        recipe=/src/rpm/build-llama-hip.sh
        argument=$scratch/plugins
        targets=(gfx1151 gfx1103)
        runtime=libamdhip64
        ;;
    cuda)
        recipe=/src/rpm/build-cuda.sh
        argument=0
        targets=(sm_86 sm_89 sm_120)
        runtime=libcudart
        ;;
    *) echo "Expected hip or cuda" >&2; exit 2 ;;
esac

# Reuse the SDK repositories, native compiler flags and linker commands verbatim.
# Validate the boundary before executing anything. A missing or duplicate marker
# must never let this check continue into a llama.cpp build or a packaging step.
marker='cp -r /src/out/llama.cpp source'
boundary=$(grep -nFx "$marker" "$recipe" | cut -d: -f1)
[[ $boundary =~ ^[0-9]+$ ]]
native=$scratch/native.sh
head -n "$((boundary - 1))" "$recipe" |
    sed -e '/^echo "Compiling llama\.cpp .* for HIP"$/d' \
        -e 's/ hipblas-devel rocblas-devel / /' \
        -e 's/ make cmake tar gzip python3 rpm-build / /' \
        -e 's/ cuda-nvml-devel-13-1 libcublas-devel-13-1$//' > "$native"
[[ $(tail -n1 "$native") == done ]]
if grep -E 'llama\.cpp|/src/out|/result|/src/rpm/|rpmbuild|package-plugins' "$native"; then
    echo "Unexpected non-native step in $recipe" >&2
    exit 1
fi
bash -n "$native"
dnf -y --setopt=install_weak_deps=False install gcc-c++ binutils
# The native recipe sets out and removes its work directory at shell exit.
source "$native" "$argument"
for target in "${targets[@]}"; do
    for worker in bench decoder; do
        binary=$out/$target/$worker
        test -x "$binary"
        echo "Checking $target/$worker"
        readelf -d "$binary" > "$scratch/linked"
        grep -E "\\(NEEDED\\).*\\[$runtime\\.so(\\.[0-9]+)*\\]" "$scratch/linked"
        if grep -E 'RPATH|RUNPATH' "$scratch/linked"; then exit 1; fi
    done
done
