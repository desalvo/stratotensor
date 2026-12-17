# 0.1.0 roadmap
Status: source bootstrap; acceptance tests pending. No performance claims.
- [ ] Foundation: secure CI, EUPL, SSDLC, reproducible builds, policy.
- [ ] Headless server and CLI, optional independently versioned plugins for all capabilities, GUI separately packaged, dynamic registry, dependency and lifecycle management, isolation, signed updates for core and plugins with independent stable/early-release channels. Preview signed plugin CLI and opt-in update timer exist. Native Linux C++ resident HTTP service source candidate added; hosted synthetic and pinned real-model parity passed; standard packaging pending.
- [ ] Hardware discovery, bandwidth probes, CPU/GPU/NPU memory accounting.
- [ ] Native tensor runtime, UMA, AVX and NEON.
- [ ] HIP gfx1151 (hybrid source candidate; hardware gate pending), Vulkan (including Raspberry Pi 5/CM5), CUDA, Metal, autotuning.
- [ ] Model loaders, transformer, KV cache, prefill/decode, batching.
- [ ] RAG, hybrid search, safe ingestion and persistent cache; document/text uploads, PDF/Office/OpenDocument parsing, OCR, URLs and versioned web snapshots with citations, refresh, ACL and injection-resistant ingestion. Session-only lexical preview plus opt-in operator-local persistent SQLite FTS5 CRUD, search and explicit per-turn Studio RAG with digest/offset source snapshots implemented; full document ingestion, embeddings, ACL, answer-quality qualification pending.
- [ ] LoRA/QLoRA, full fine-tuning, continued pretraining, foundation model pretraining from random initialization, tokenizer and datasets, distributed training and evaluation.
- [ ] Optimization Studio: multi-bit and mixed-precision quantization, validated model conversion, KV compression, optional pruning/distillation, quality and performance gates, immutable originals and versioned derivatives.
- [ ] Response styles and helpfulness tuning on legitimate prompts, model import, appropriate-refusal and safety regression evaluation; application security policy remains separate. See docs/model-optimization.md.
- [ ] API, RBAC, audit, quotas, SDK and dashboard.
- [ ] Multimodal model capability registry and pipeline orchestration: vision and video analysis, text/image-to-image and video, TTS, ASR, audio/music, multimodal embeddings; task selection and attachment validation, media jobs, live previews and export.
- [ ] Artifact engine: real PDF, DOCX, PPTX, XLSX, ODF, HTML, Markdown, CSV, JSON, TXT and media outputs, editable structured documents, secure rendering and downloadable versioned files.
- [ ] Agents and MCP: client and server, stdio and Streamable HTTP, modern and legacy negotiation, tool/resource/prompt discovery, approval and permission gates, audit, sandbox and bounded agent workflows. Local read-only preview server and disabled endpoint drafts are available.
- [ ] Studio: shared responsive desktop/mobile UX, collapsible navigation, accessible light/dark theme, original photographic and illustrated assets, bounded local chat streaming and cooperative stop (implemented preview; pinned real-model CPU parity verified), RAG, job monitor and training controls.
- [ ] Multi-source model management: Hugging Face, ModelScope, Ollama import, local files/directories, configurable private OCI/PackSphere/S3/HTTPS registries; browse/search/filter and version selection, license review, digest verification, download queue with resume/cancel/progress, atomic install and uninstall, model compatibility, per-model settings. Preview supports HF public search and revision-pinned browser downloads, local references and external catalog links only.
- [ ] Signed RPM/DNF and DEB/APT, OCI ARM64/x86_64, LXC, Helm.
- [ ] Windows/macOS packages, native iOS and Android local/remote clients.
- [ ] Optional clustered mode: single global GUI/API from any healthy member, quorum/fencing, network-aware inference/training/RAG/MCP placement, low-bandwidth coarse-grained execution, content-addressed transfer and replication. On-demand/scheduled consistent encrypted export, verified restore and retention. See docs/cluster.md.
- [ ] Distributed compute, disaster recovery and RC.
Compare matched models, quantization, quality and hardware against llama.cpp, Ollama, vLLM and SGLang; training against appropriate PyTorch/Unsloth baselines. Track TTFT, prefill/decode, p95/p99, cache cold/warm, training throughput, peak memory and energy when available. Hardware evidence is mandatory. Early and stable releases require future production and performance gates.
