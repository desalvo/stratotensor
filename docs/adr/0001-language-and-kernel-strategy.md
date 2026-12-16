# ADR 0001 — Native language and kernel strategy
Date: 2026-12-16
Status: accepted architectural direction; experimental toolchains subject to qualification.

## Decision
Retain C++20 as the portable numerical reference and initial native compute runtime. Adopt C++23 features only where the actual cross-platform compiler matrix supports them. Do not rewrite functioning kernels solely for language preference. Use a versioned C ABI with opaque handles, explicit ownership, sizes, status codes and no exceptions/panics across the boundary. Keep device work asynchronous and batch calls; no per-token or per-element FFI overhead where avoidable. Rust is preferred for new server, security-sensitive parsing, control-plane and orchestration code; use safe Rust by default, isolate and audit unsafe/FFI. Preserve first-party EUPL-1.2.

## Kernel candidates
- Baseline CPU: C++ scalar reference, C++ intrinsics with runtime ISA dispatch (AVX2, AVX-512, ARM NEON); evaluate BSD ISPC and Rust core::arch as competing implementations. No globally enabled unsupported ISA in portable packages.
- AMD gfx1151: HIP C++ first; qualify matrix instructions, wave size, available rocWMMA/rocBLAS implementations on actual hardware. Benchmark native kernels against Triton and Mojo. No assumption of support from other RDNA variants.
- NVIDIA: CUDA C++ / CUTLASS baseline; Triton and emerging CUDA Rust optional experiments.
- Vulkan: SPIR-V generated from GLSL or Slang; conservative VideoCore VII variants, device feature checks. Metal: native MSL initially; Slang-generated variants subject to real-device validation.
- NPU and other accelerators: use their qualified graph/runtime APIs, not generic GPU kernel assumptions.
- Training: native C++/GPU kernels for critical operations; Python may orchestrate PyTorch/automatic differentiation. It is not the native serving hot path. Optional AOT codegen; no mandatory Python for CPU inference.
- Compiler research: MLIR/IREE, Slang, Triton, ISPC and Mojo as separately qualified candidates; no required dependency until approved. Mojo compiler became open source Apache-2.0 WITH LLVM-exception in August 2026; parts of MAX retain different terms. Current documentation lists gfx1151 but Windows native and Raspberry Pi/mobile portability not established; GPU programming requires MAX per current docs. Do not bundle or depend on restricted MAX components. Audit exact source/build/runtime artifacts and transitive dependencies.

## Performance gate
Compare equivalent algorithms, precision, layouts, output error, batch/context, thread pinning and memory limits. Measure isolated INT4 GEMV/GEMM, GQA prefill/decode, RMSNorm/RoPE, retrieval, transfers and full end-to-end workloads. Record compiler/version/flags, driver, device, memory bandwidth, temperature, repetitions, warm/cold state, p50/p95, variance, throughput and energy where available. Include build/compile overhead separately. Require numerical parity, no security/license regression and reproducible hardware evidence; default candidate target >=10% median improvement on its intended workload without material p95 or memory regression, otherwise retain incumbent or justify a distinct workload. Autotune by device and shape, with conservative defaults and explicit fallback. Assembly only for measured bottlenecks and with portable reference. No performance claim until measured.

## Security
Safe parsing, bounded allocations, RAII, spans, checked arithmetic, sanitizers, fuzzing, static analysis, dependency pinning, SBOM, and audit of unsafe blocks; no blanket relaxation for performance. No untrusted runtime kernel compilation by default. Keep generated kernels and toolchain provenance reproducible. Separate optional proprietary hardware interfaces from open distribution. AgID evidence remains required.

## References
- https://rocm.docs.amd.com/projects/HIP/en/latest/
- https://docs.nvidia.com/cuda/cuda-programming-guide/
- https://developer.nvidia.com/blog/introducing-cuda-rust-two-tracks-for-writing-gpu-kernels/
- https://mojolang.org/docs/requirements/
- https://www.modular.com/blog/mojo-open-source
- https://github.com/modular/modular
- https://ispc.github.io/
- https://github.com/triton-lang/triton
- https://github.com/shader-slang/slang
- https://iree.dev/
