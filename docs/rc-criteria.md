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

## Personalization checks

Verify isolation across accounts and shared links, consent changes, deletion during inference, backup recovery, prompt budgets and response quality on a trained model. [Personal memory](personal-memory.md) documents the local rules and their limits.

## Current implementation
The [current handoff](../HANDOFF.md) tracks the portable CPU model, authenticated Studio, personal workspaces and outstanding evidence. [Portable checks](../.handoff/portable.md) include CPU timings and separate numerical failures. Physical GPU execution and a stable accelerator ABI remain open. No RC is designated.

## Training evidence

[Small CPU training](cpu-training.md) covers scratch, continued training, low-rank updates, a frozen 4-bit base, held-out loss, private job controls and restart. The fixed-size reference model only accepts its own checkpoints. Larger models, practical throughput, hardware and distributed runs remain open. Direct RAG integer lookup is separate from the generative quality gate.
