# StratoTensor
**Unified intelligence. Native performance.**

EUPL-1.2 open-source research engine for hardware-aware inference, RAG and training. Primary target: AMD Strix Halo (Ryzen AI Max+ 395 / gfx1151). Raspberry Pi 5 / CM5 and future generations are explicit ARM64 edge targets.

## Experimental CPU decoding

The packed worker can share weight reads across prompt positions, verify proposed continuations against the original model and progressively refine vocabulary scores. The [operator guide and evaluation protocol](docs/verified-decoding.md) describe block, draft and layered modes, memory costs and limits. Experimental digit8, digit16, digit16-draft and digit16-activation plans compile integer weight panels for approximate inference and can change outputs. Serial remains the default.

## Manuals and brochures

| PDF | English | Italiano |
|---|---|---|
| User | [User guide](docs/manuals/pdf/StratoTensor-0.1.0-user-guide.en.pdf) | [Manuale utente](docs/manuals/pdf/StratoTensor-0.1.0-user-guide.it.pdf) |
| Administrator | [Administrator guide](docs/manuals/pdf/StratoTensor-0.1.0-admin-guide.en.pdf) | [Manuale amministratore](docs/manuals/pdf/StratoTensor-0.1.0-admin-guide.it.pdf) |
| Product | [Brochure](docs/manuals/pdf/StratoTensor-0.1.0-brochure.en.pdf) | [Brochure](docs/manuals/pdf/StratoTensor-0.1.0-brochure.it.pdf) |

[Publication checksums and source revision](docs/manuals/pdf/README.md)

## Status
0.1.0 development: scalar CPU reference block INT4 matvec, exact normalized cosine index, CPU and Linux sysfs GPU/accelerator discovery, measured-cost scheduler with shared memory reservations, causal grouped-query attention, RMSNorm and bounded single-session KV decode. Experimental C ABI v1, safe Rust ownership wrapper and explicit AVX2/AVX-512 (GCC/Clang x86) and NEON (AArch64) CPU kernel candidates are included. Full packed INT4 blocks use vectorized nibble unpacking in the SIMD candidates; tails use the scalar reference. Automatic selection remains scalar until hardware qualification. A dependency-free safe Rust GGUF v3 inspector validates supported tensor spans, block geometry, overlap and file bounds; bounded individual tensor reads are available. Scalar numerical decoding supports F32/F16/BF16/Q4_0/Q8_0/Q4_K/Q6_K; restricted dense Llama architecture loading is under qualification. Native split-half RoPE, SwiGLU and greedy token selection are included. Device discovery is not evidence of executable acceleration. A multi-layer FP32 decoder reference now executes token IDs through embeddings, attention, KV caches, SwiGLU and logits. A restricted GGUF-to-FP32 reference bridge and token-ID CLI are under CI qualification. Byte-level BPE for GPT-2 and SmolLM and actual offline text generation on a pinned pretrained model are available; bounded UTF-8 pretokenization matched all 14 pinned llama.cpp corpus inputs. The optional packed GGML reference retains matrix weights in their original formats with block-local scalar decoding instead of full-model FP32 expansion; actual payload accounting and parity tests are included. An opt-in packed AVX2 candidate matches the FP32/packed scalar and pinned llama.cpp greedy output IDs on one real-model prompt. Explicit SmolLM ChatML with validated roles and controlled special IDs matched pinned llama.cpp on three conversations and a four-token greedy smoke. The opt-in single-model resident CPU service passed real-model repeated raw/ChatML parity; the authenticated Studio bridge passed actual-model parity; bounded token snapshots and acknowledged cooperative cancellation passed the pinned real-model streaming comparison. An opt-in gfx1151 hybrid GPU projection source candidate and manual physical gate are included; device compilation, physical execution and performance are not yet qualified. No arbitrary chat-template execution, training or cross-engine speedup qualification yet. See [HIP preview](docs/hip-preview.md). A separate [native Linux HTTP service](docs/native-server.md) removes Python from the inference service runtime (native Rust tools and a resident C++ decoder); hosted synthetic and pinned real-model raw/ChatML/stream/cancel/reuse parity passed (single CPU model, not general performance). An operator-only [persistent lexical knowledge index](docs/knowledge-index.md) adds transactional SQLite FTS5 retrieval with source digests and chunk citations, with an opt-in authenticated Studio text-ingestion and explicit excerpt-selection RAG preview. Reviewed local operator PDF/DOCX/PPTX/ODT/ODP/XLSX/ODS import adds bounded text extraction and original-file provenance. A separate native inference component passed hosted RPM/DEB package smoke tests on x86-64 and ARM64. Full document parsing, OCR, embeddings and answer-quality qualification are pending.

## Accounts and personal RAG

[Optional RAG and MCP workloads](docs/workspaces.md) start disabled. Activate installed components from Plugins or the CLI. Knowledge requires at least one active consumer. Account mode adds private conversations, expiring read-only links, temporary downloads and a 5 GB personal Library per user. Use [recovery v2](docs/recovery.md) to include retained originals and the current files.

[Set up local users, LDAP and multiple SSO providers](docs/accounts.md) for the loopback Studio server. Administrators manage approvals and groups through Studio or the CLI. Local and LDAP users can enroll an authenticator. Uploads start private and inactive. Administrators can share their own sources with everyone or selected users and groups. Each person enables documents in Chat. The bilingual login page links to privacy and acceptable use. The protected initial user is `admin`. Administrators can transfer or purge owned sources during removal and review server audit events. Use [encrypted backup and recovery](docs/recovery.md) to preserve indexed sources, accounts, MFA, grants, personal selections and audit. Optional Linux user timer included. **Back up before [upgrading accounts from schema 4](docs/accounts.md#upgrade-from-the-first-account-preview).**

## Documents from chat

Install the matching **stratotensor-documents** package and enable it with `strato plugin enable documents` as a server administrator. Users can export their own saved replies or whole conversations to **PDF, DOCX, ODT, XLSX, ODS, PPTX and ODP** from Studio or the CLI. Exported files are private and can be copied to the personal Library. See [formats, limits and sharing](docs/workspaces.md#export-a-reply-or-conversation).

## Managed chat retrieval

[Search by keyword, local vectors or both](docs/rag.md) across the signed-in user's selected sources. Keyword search is the default. Hybrid and Semantic use an included English/Italian glossary or an operator-provided word vector file pinned by SHA-256. Use `strato rag fit` for small, reviewed local corpora. No private document is automatically added to a training set.

## Knowledge sources

In connected Studio, open **Knowledge** to index a UTF-8 text file or paste text. For a public HTTP(S) page, the operator must first [allow its exact host](docs/knowledge-index.md#public-https-pages-as-persistent-knowledge-explicit-opt-in). **Refresh page** fetches a new copy on request. In **Chat**, use **Search in** to restrict retrieval to one source, then inspect and select excerpts for the current question. Static browser sessions keep URLs as references only.

For [XLSX and ODS](docs/knowledge-index.md#workbooks), preview the exact sheet locally before indexing. The optional Studio workbook form requires `STRATO_KNOWLEDGE_SHEETS=1` on the Knowledge service. Selecting a sheet restricts indexing. Studio sends the entire workbook to the local service, including hidden data. Retrieved rows retain sheet names and cell addresses. Stored formula results can be stale.

## Headless control preview
`node apps/control/cli.mjs info` runs without the GUI. Signed optional worker installation/check/update and explicit invocation are experimental. MCP can run independently from Studio. The experimental read-only loopback control service provides status and actual accelerator inventory; enable Studio separately with `STRATO_STUDIO=1`. See [distribution](docs/distribution.md). See [component lifecycle](docs/plugins-and-updates.md).

## Resident inference preview

See [resident reference service](docs/reference-service.md) for a separate, authenticated loopback-only HTTP service with verified local model snapshot and one persistent native worker. An opt-in same-origin control bridge connects the experimental Studio text conversation using a separate credential, with a credit-based NDJSON streaming/stop preview; it is not a production service.

## Studio preview
Run `python3 -m http.server 8765 --bind 127.0.0.1 --directory apps` and open http://127.0.0.1:8765/web/. Approved Concept B identity, responsive cyan/violet dashboard, local cluster/plugin/update preferences, theme, public Hugging Face search and revision-pinned browser download links, local catalog metadata, settings and training drafts. Static Studio has no inference; opt-in local CPU text chat is available through the separate authenticated control bridge under qualification. Model installation, other source adapters and native clients remain planned. See [Studio documentation](apps/web/README.md).

## Build
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
./build/stratotensor info
./build/stratotensor bench
./build/strato-devices
./build/strato-kernel-bench
./build/strato-quant-bench
```
For multi-config Windows generators use build/Release/stratotensor.exe. Requires CMake 3.20+, a C compiler and a C++20 compiler; no external runtime dependencies.

Linux Rust FFI test (Rust 1.85+): `STRATO_LIB_DIR="$PWD/build" cargo test --manifest-path rust/strato-native/Cargo.toml --locked --offline`. The native static library must be built first.

Model directory inspection: `cargo run --release --manifest-path rust/strato-model/Cargo.toml --locked --offline -- model.gguf`.

[Manuals and brochures (EN/IT)](docs/manuals/README.md) | [Individual illustrated PDFs](docs/manuals/pdf/README.md) | [Distribution and channels](docs/distribution.md) | [Cluster mode](docs/cluster.md) | [Handoff](docs/HANDOFF.md) | [Plugins and updates](docs/plugins-and-updates.md) | [Multimodal Studio and MCP](docs/multimodal-studio.md) | [Model optimization](docs/model-optimization.md) | [Comparative benchmarks and CI](benchmarks/README.md) | [Kernel strategy](docs/adr/0001-language-and-kernel-strategy.md) | [Decoder reference](docs/decoder.md) | [Native ABI](docs/native-abi.md) | [Italian documentation](docs/it/README.md) | [Architecture](docs/architecture.md) | [Roadmap](docs/ROADMAP.md) | [Security](docs/SECURITY.md) | [Licenses](compliance/licenses.md) | [SSDLC](compliance/ssdlc.md)

License: [EUPL-1.2](LICENSE). Hardware SDKs, models and third-party components retain their own licenses.
