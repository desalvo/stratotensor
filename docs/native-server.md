# Native Linux inference service preview

The opt-in `strato-native-server` executable is a C++20 loopback HTTP service.
It coordinates a verified GGUF snapshot, the native Rust tokenizer/exporter and
a single resident native C++ decoder. The inference service does not require
Python or Node.js. The optional Studio control bridge still requires Node.js.
This is a pre-RC single-operator service, not a production or multi-tenant API.

## Build and start

Provision CMake, a C++20 toolchain, Rust 1.85+ and OpenSSL development headers
(Linux only; libcrypto and pthreads). Build from source as below, or use the new matching Linux core and inference preview packages after the package CI succeeds.

```sh
cmake -S . -B build-native -DCMAKE_BUILD_TYPE=Release -DSTRATO_ENABLE_NATIVE_SERVER=ON
cmake --build build-native --target strato-native-server strato-decode --parallel 2
cargo build --manifest-path rust/strato-model/Cargo.toml --release --locked --offline
# Use a reviewed, supported SmolLM GGUF and independently verified digest.
# Set a separate 32-byte random credential in the trusted operator environment.
export STRATO_REFERENCE_TOKEN="$(openssl rand -hex 32)"
build-native/strato-native-server model.gguf --sha256 "$MODEL_SHA256" \
  --rust-bin rust/strato-model/target/release --decoder build-native/strato-decode \
  --context 128 --port 8766 --kernel scalar --timeout 120
```

The operator starts only one reference service on that port. The C++ service
accepts packed scalar or explicitly selected AVX2 CPU kernels, not HIP at this
stage. HIP remains available through the separate experimental Python reference
path described in [HIP preview](hip-preview.md). Use the existing Studio setup
with a distinct `STRATO_STUDIO_TOKEN`, same control bridge and different port.
Control refuses foreign origins and concurrent generations. No TLS or RBAC; do
not expose either service on a public interface. Do not log credentials.
The executable clears the token from the environment before spawning children;
the trusted host operator still controls the environment and local processes.

## Protocol and lifecycle

- Authenticated GET /health, POST /v1/generate, POST /v1/stream and
  POST /v1/cancel match the [reference protocol](reference-service.md).
  Health identifies `service: native-cpp` and the selected CPU backend.
- Fixed loopback bind, strict Host, no Origin on direct requests, no CORS,
  duplicate headers/JSON fields, chunked input, ambiguous lengths, oversized
  frames or non-finite numeric fields. Four bounded request-handling threads;
  one generation lock, separate bounded cancellation lane. The kernel socket
  backlog is eight; competing generations return HTTP 429.
- SHA-256 digest verification using OpenSSL EVP on a private copied model
  (maximum 1 GiB). Symlink source refused. Export once, validate worker
  handshake/backend/accounting, remove reference file after load. The snapshot
  stays in the private directory until shutdown; no model path from HTTP.
- Native tools are executed directly by absolute path via posix_spawn, with no
  shell and no inherited environment. The tokenizer still starts per operation
  (including per prefix during streaming); only the decoder is resident.
  Native child failures and uncertain worker frames stop the worker. Restart
  the native service after failure; no automatic retry or fallback.
- Full UTF-8 token snapshots, cooperative stop at the token boundary, matching
  32-hex request ID, terminal acknowledgement. Client disconnect during a
  stream requests cancellation at the next boundary; loss of transport with
  uncertain worker state requires restart. No mid-prefill preemption.
  Absolute request/worker deadlines cover pipe/socket waits; a blocked local
  filesystem or kernel may still take longer than a user-space deadline.

Local tests use the actual C++ worker and synthetic executable fixtures for
the Rust tools where Cargo is unavailable. Hosted bootstrap builds native
Rust tools and exercises real synthetic GGUF raw/ChatML/stream/cancel/reuse
plus the existing Studio bridge; full comparative CI repeats the pinned
pretrained model through both the Python and C++ services. The hosted Bootstrap 50046040367 and full comparative run 50046040517 passed; the native service matched raw/ChatML/raw, control-hop, eight streamed IDs/text and stop/reuse on one pinned real model with zero per-request weight load. This is still a pre-RC CPU preview, not a broad quality or speed claim.

## Packaged inference (preview)

The new stratotensor-inference component installs /usr/bin/strato-native-server
and the native Rust tools in /usr/libexec/stratotensor. It requires the exact
matching stratotensor-core package and system libcrypto; no Python or Node
runtime is required for inference itself. Preview package CI extracts both
actual packages and runs the synthetic GGUF native service integration test.
This is not an installation or Rocky EL10 qualification test. No inference
unit is enabled automatically. Starting manually, after verifying the model:

```sh
export STRATO_REFERENCE_TOKEN="$(openssl rand -hex 32)"
strato-native-server model.gguf --sha256 "$MODEL_SHA256" \
  --rust-bin /usr/libexec/stratotensor --decoder /usr/bin/strato-decode \
  --context 128 --port 8766 --kernel scalar --timeout 120
```
