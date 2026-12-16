# First release candidate acceptance

No RC tag is permitted until the required functionality and evidence exist. The current development state is not an RC.

## Required evidence
- Complete end-to-end inference for at least one openly licensed transformer model, verified tokenizer and weights, numerical parity and reproducible prompts.
- CPU reference plus native Strix Halo HIP/Vulkan, with real-device prefill/decode, memory budget and fallback tests. NVIDIA CUDA, Apple Metal and ARM64/Raspberry Vulkan coverage; other accelerator backends must be labeled unsupported until qualified. XDNA2 is a priority, not an assumed capability.
- RAG ingestion of PDF/text/Office/OpenDocument and approved web URLs, retrieval, model generation, provenance/citations, access control, cache correctness and quality evaluation.
- Multimodal image/audio/video generation and analysis (including image-conditioned workflows), capability-based routing and hardware tests; unsupported combinations must fail explicitly.
- Real downloadable media and PDF/DOCX/PPTX/XLSX/ODF/common text artifacts, with editable structure, safe rendering and file-format validation.
- MCP client and server interoperability (stdio and authenticated remote Streamable HTTP), scoped tools, consent, authentication, injection/egress protections, agent budgets and audit; see docs/multimodal-studio.md.
- LoRA/QLoRA, continued pretraining and foundation training from random initialization with tokenizer/dataset configuration, loss/evaluation, reproducible checkpoints and restart; real tiny Transformer training in CI and hardware/distributed qualification.
- Headless server fully manageable by CLI without GUI; independently installable/disableable/removable/updateable optional plugins, ABI/dependency resolution and isolation, GUI package optional; signed core/plugin stable and early-release feeds, rollback and health checks, update security verification.
- Secure API, auth, resource limits, audit and isolation; mobile and desktop targets verified according to the agreed support matrix.
- Studio desktop/mobile: responsive accessible menus, original licensed artwork and photography, live chat, real job submission/cancellation and metrics, authenticated model administration, multi-source browsing and verified resumable installation. Separate preview drafts from actual runtime state; browser and native-device E2E evidence required.
- Signed native packages and OCI; least-privilege bare metal/LXC/container tests.
- AgID SSDLC traceability, threat model, vulnerability and license gates, SBOM, reproducibility and provenance.
- Comparative performance: matched model, quantization, workload, hardware, thermal state, quality; report cold/warm TTFT, prefill/decode, p95/p99, training throughput and energy where measurable. No claim based on simulated device profiles.
- Cluster mode: three-node validation, arbitrary healthy gateway and global state, network-aware training/inference/RAG/MCP, partition/failover safety, low-bandwidth tests and on-demand/scheduled encrypted export and restore. See docs/cluster.md.
- Self-hosted GPU/NPU runners require explicit setup, isolation and trusted code only.

## Current implementation
CPU reference math, normalized exact retrieval, Linux sysfs device inventory, scheduler memory reservation and release, causal GQA/RMSNorm, bounded FP32 single-layer KV cache and unit tests. The scheduler selects only explicitly executable devices with measured profiles; synthetic test profiles are not benchmark data. No stable accelerator ABI or physical GPU execution yet. All other requirements remain open. No tag or release published.
