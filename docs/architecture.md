# Architecture
Portable native C++20 core; stable C ABI planned; Rust orchestration evaluated separately. Initial scalar kernels are numerical references.
- Strix Halo: discover gfx1151, UMA budget, memory bandwidth, zero-copy capabilities; benchmark HIP and Vulkan.
- Raspberry Pi 5 and CM5: AArch64 Cortex-A76 NEON and VideoCore VII V3DV Vulkan compute; query device limits (workgroup invocations, shared memory, subgroups, storage features). Provide conservative shader variants, CPU fallback, memory/thermal budgets, and benchmark-based selection. Future Raspberry generations admitted by capability tests. Raspberry Pi OS 64-bit, Debian ARM64, OCI and LXC; optional AI HAT only after licensing and runtime review. Real-device accuracy and performance gates required.
- Discrete GPU: optional HIP/CUDA; CPU AVX2/AVX-512 and ARM NEON; Apple Metal and optional MLX.
- Scheduler: admission control, continuous batching, tenant isolation.
- RAG: hybrid retrieval, embedding, reranking, exact tenant/model/tokenizer/context-keyed KV cache. Approximate cache reuse requires quality validation.
- Training: LoRA/QLoRA, then full fine-tuning, checkpoints and quality evaluation.
- Linux RPM/DEB, bare metal, Docker/Podman, LXC, Kubernetes, Windows, macOS Apple Silicon; native iOS/Android clients with offline/hybrid inference as supported.
- APIs: native, OpenAI and Ollama compatibility; MCP later.
- Privacy: no telemetry by default, explicit network permissions, sandboxing and tenant isolation.

Beyond bootstrap these are requirements, not implemented capabilities.
