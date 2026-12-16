# Native ABI v1 (experimental)

The portable C header is include/strato/abi.h. CMake builds a static library strato_abi, with an opaque immutable Q4 matrix handle. Create validates dimensions, input length and quantized payload budget. Callers must supply valid live buffers and synchronize destruction. A C ABI cannot validate arbitrary raw pointer ownership. Output buffers are untouched on error. No C++ exception crosses the boundary. The ABI is experimental until RC1; breaking changes require a version change.

Rust crate rust/strato-native wraps the handle with RAII Drop, checked slice lengths and explicit audited unsafe calls. No third-party Rust dependency. Linux FFI CI is configured; Apple/Windows/mobile bindings require target qualification. Rust server/control plane is not implemented yet.

CPU candidates: scalar, AVX2, AVX-512F (GCC/Clang x86 target attributes and runtime CPU feature checks), and AArch64 NEON (non-MSVC builds). MSVC currently uses portable scalar code. The SIMD implementations accumulate FP64 partial sums and vectorize packed nibble extraction for full blocks; tails use the scalar reference. These are initial candidates, not qualified production microkernels. AUTO currently resolves to scalar; no claim that SIMD is faster until benchmark evidence supports it. The benchmark executable compares candidates to reference, reports p50/p95 and numerical error. It includes allocation and validation overhead. Twelve samples are smoke-level evidence only, not hardware qualification. No external runtime dependencies.

Run on Strix Halo or ARM64:
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
./build/strato-kernel-bench
STRATO_LIB_DIR="$PWD/build" cargo test --manifest-path rust/strato-native/Cargo.toml --locked --offline
```

Record CPU, compiler/flags, driver where applicable, thermal state, power and representative model shapes. Compare repeat runs and end-to-end workloads before enabling automatic selection. Future work: batched ABI, explicit allocator and device/event handles, real GPU/NPU dispatch, tuned FP32/FP16 accumulation with error gates, persistent profiles.
