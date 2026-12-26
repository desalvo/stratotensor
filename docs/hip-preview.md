# Experimental AMD gfx1151 hybrid decoder

This opt-in Linux source candidate separates GPU matrix-vector projections from the
portable CPU reference. It is not a production or speed-qualified backend. No
hardware execution is inferred from device discovery or compilation.

## Build and qualify

Provision a compatible ROCm HIP SDK and gfx1151 device on a trusted Linux host.
Use CMake >= 3.21 and C++20. The default CPU builds/installers require no ROCm.
The HIP compiler must be discovered by CMake before configuring.

```sh
cmake -S . -B build-hip -DSTRATO_ENABLE_HIP=ON \
  -DCMAKE_HIP_ARCHITECTURES=gfx1151 -DCMAKE_BUILD_TYPE=Release
cmake --build build-hip --target strato-decode strato-decode-hip strato-hip-bench --parallel 2
cargo build --manifest-path rust/strato-model/Cargo.toml --release --locked --offline
build-hip/strato-hip-bench 0 512
python3 benchmarks/qualify_hip.py --model model.gguf --sha256 "$MODEL_SHA256" \
  --rust-bin rust/strato-model/target/release --cpu-decoder build-hip/strato-decode \
  --hip-decoder build-hip/strato-decode-hip --device 0 --budget-mib 512
```

Use a reviewed, supported SmolLM GGUF (maximum 1 GiB) and independently
verified lowercase SHA-256. The physical gate compares all 11 supported
projection types with CPU, checks allocation refusal and release, and records
transfer-inclusive paired projection timings. It then sequentially loads the
same verified model in CPU and HIP workers, compares raw/ChatML greedy IDs,
text, stream and cancellation/reuse. A mismatch fails qualification. These are
limited smoke/parity measurements, not general throughput or speedup claims.

The manual **Physical HIP qualification** workflow runs only on main,
on a self-hosted runner labelled `stratotensor-benchmark` and `strix-halo`,
behind the `hardware-benchmark` environment. Configure
`STRATO_HIP_MODEL`, `STRATO_HIP_MODEL_SHA256`, and optionally
`STRATO_HIP_DEVICE` and `STRATO_HIP_BUDGET_MIB`. Do not expose the runner to
untrusted contributions. No such run is required or triggered on ordinary pushes.

## Resident service

Follow [the authenticated loopback procedure](reference-service.md), replacing
the CPU decoder path and adding explicit device and budget options:

```sh
python3 tools/reference_service.py model.gguf --sha256 "$MODEL_SHA256" \
  --rust-bin rust/strato-model/target/release --decoder build-hip/strato-decode-hip \
  --kernel hip --hip-device 0 --hip-budget-mib 512 --context 128 --port 8766
```

Startup must attest to `hip-ggml-hybrid-reference` and `gfx1151`; unsupported
devices, budgets and device errors fail closed. There is no automatic CPU fallback.
To return to CPU, stop the worker and restart with the CPU executable and scalar
kernel, removing both HIP options. Studio displays the reported backend only
when the reference service confirms it.

The candidate uploads packed projection weights once and reuses bounded
device activation/output buffers. After synchronous upload the CPU retains only
embeddings and spillover weights, attention, RMSNorm, KV cache, activations
and greedy selection. The GPU uses block-local GGML decode and FP64 reduction;
there is no full dequantized GPU matrix. Each projection transfers input and
output. Explicit device weights plus workspace must fit the supplied budget;
this is not total driver allocation, process RSS or UMA peak. CPU and device
allocations coexist on UMA. Cancellation is cooperative at token boundaries,
not GPU kernel preemption. The ordinary packages remain CPU-only; the HIP
candidate is source-only until actual physical qualification.
