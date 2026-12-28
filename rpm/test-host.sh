#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Check the host implementation of the exact pipeline header with the
# packaging compiler before starting the longer accelerator builds.
# EL10 defaults to x86-64-v3. Match the no-FMA target of the AVX2 host
# functions even when GCC compiles its intrinsic headers with FMA enabled.
host_flags=("$@" -std=c++20 -O3 -mno-fma -ffp-contract=off -pthread -Wall -Wextra -Wpedantic -Werror -Iinclude)
g++ "${host_flags[@]}" -DNDEBUG tests/hip_quant.cpp -o "$work/quant"
"$work/quant"
g++ "${host_flags[@]}" tests/kv_cache.cpp -o "$work/kv"
"$work/kv" --measure
