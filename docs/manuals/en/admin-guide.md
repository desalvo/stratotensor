# StratoTensor — Administrator guide
**0.1.0 · Development edition**

## 1. Deployment boundaries
The preview includes a native CPU reference, a transitional Node.js control CLI and optional read-only local server, plus Studio and MCP. It is not a production multi-tenant server. Do not expose unauthenticated preview endpoints to public networks. Node.js 22+, CMake 3.20+, C++20 and Rust 1.85+ are required for the relevant components.

## 2. Build and packages
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
bash packaging/build-preview.sh DEB
# Or: bash packaging/build-preview.sh RPM
```
Packages split core, server, Studio and MCP. Current RPM builds on Ubuntu are not qualified on Rocky Linux 10. Repository signing tests use disposable keys; production APT/DNF repositories, GHCR publication and Proxmox templates are not live. See [distribution](../../distribution.md).

## 3. Local server and optional GUI
After installing matching preview packages and Node >=22, explicitly enable the supplied service:
```sh
sudo systemctl daemon-reload
sudo systemctl enable --now stratotensor
strato server status
curl http://127.0.0.1:8765/api/v1/devices
```
For Studio, install its matching package, create a root-owned /etc/stratotensor/server.env with STRATO_STUDIO=1 and restart the service. Use loopback access or SSH port forwarding. Do not publish the unauthenticated endpoint. A detected GPU/NPU is not proof of an executable backend.

## 4. Models and numerical reference
Inspect a locally acquired, immutable GGUF file:
```sh
cargo run --release --manifest-path rust/strato-model/Cargo.toml --locked --offline -- model.gguf --validate-weights
```
Verify model provenance, digest, license and resource limits first. The scalar scanner checks supported decoded weights, not architecture compatibility or task quality. A restricted Llama export-to-decoder bridge is under CI qualification; it accepts token IDs, with a restricted text client (section 9); FP32 and packed matrix storage are experimental. See [decoder](../../decoder.md).

## 5. Plugins and updates
Stable is the intended default; early-release is opt-in. The experimental CLI checks, installs and invokes small trusted signed worker bundles with an administrator-pinned Ed25519 key. See [plugin lifecycle](../../plugins-and-updates.md). Process isolation is not a sandbox. Never run workers as root or install unreviewed code. No official signing roots or automatic application update feed yet.

## 6. Remote MCP
The read-only MCP preview supports stdio and a legacy authenticated loopback HTTP transport. For restricted remote use, terminate TLS at a trusted proxy, preserve authorization/session headers and use a high-entropy secret via protected environment injection. No public deployment, OAuth, individual scopes or model execution yet. See [multimodal and MCP](../../multimodal-studio.md).

## 7. Cluster, backup and recovery
The cluster scheduler is a placement reference, not an operational distributed control plane. Export metadata from an explicitly supplied reviewed JSON state:
```sh
node apps/cluster/export-cli.mjs export state.json key.bin snapshot.json
node apps/cluster/export-cli.mjs inspect snapshot.json key.bin
```
Use a protected 32-byte random key stored separately. This authenticates metadata only; does not collect live state, guarantee consistency, back up model blobs, schedule exports or restore state. Review secret handling. See [cluster design](../../cluster.md).

## 8. Security, operations and qualification
Apply least privilege, restrict access to accelerator devices, review licenses and dependencies, keep signing keys out of logs and source, and preserve a commit-pinned handoff. Full production requirements include OIDC/RBAC, audit, secure lifecycle, verified release channels, cluster quorum and real hardware qualification. Consult [security](../../SECURITY.md) and [RC acceptance criteria](../../rc-criteria.md). Record actual CPU/GPU/NPU, drivers, model hashes and benchmark configuration; do not claim speedups from synthetic results.

## 9. Experimental text generation
The restricted GPT-2/SmolLM byte-level BPE tokenizer and offline text reference command are under qualification. Follow the [decoder procedure](../../decoder.md) to build the binaries and pass a printable ASCII prompt via stdin. No GUI execution, Unicode prompt support or chat templates yet. The FP32 bridge is intentionally limited to small reviewed models; no performance claim.

## 10. Packed reference mode
Add `--packed` to the experimental text reference command to retain supported GGML matrix payloads. Normalization vectors, activations and KV cache remain FP32. The reported weight and KV payload counts exclude allocator overhead, temporary files and activations. This scalar mode is under qualification; it is not a GPU backend or a speed guarantee. See [decoder procedure](../../decoder.md).

The full hosted run on 2026-12-16 exported the pinned 135M model to 538,060,032 bytes of FP32 weight payload and 103,668,480 bytes of packed weight payload (approximately 80.7% smaller). This is not a measurement of process RAM or performance. The corrected full hosted CI 49900826641 succeeded: SmolLM2 produced actual text offline and all six ASCII tokenization cases matched llama.cpp.

The internal token-ID parity report contained identical output IDs in both modes. The one-off load-and-generation wall times were 1.008 s (FP32) and 3.506 s (packed), not isolated decode throughput. The packed reference is currently slower in this observation.

The new opt-in AVX2 candidate can be selected with `--packed --packed-kernel avx2` in the text wrapper on a supported x86 CPU. The default remains scalar; other formats fall back to scalar. New timing fields distinguish loading from prefill and generation. Hosted qualification of the optimized path is pending.
