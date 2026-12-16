# 0.1.0 roadmap
Status: source bootstrap; acceptance tests pending. No performance claims.
- [ ] Foundation: secure CI, EUPL, SSDLC, reproducible builds, policy.
- [ ] Hardware discovery, bandwidth probes, CPU/GPU/NPU memory accounting.
- [ ] Native tensor runtime, UMA, AVX and NEON.
- [ ] HIP gfx1151, Vulkan (including Raspberry Pi 5/CM5), CUDA, Metal, autotuning.
- [ ] Model loaders, transformer, KV cache, prefill/decode, batching.
- [ ] RAG, hybrid search, safe ingestion and persistent cache.
- [ ] LoRA/QLoRA, training and evaluation.
- [ ] API, RBAC, audit, quotas, SDK and dashboard.
- [ ] Signed RPM/DNF and DEB/APT, OCI ARM64/x86_64, LXC, Helm.
- [ ] Windows/macOS packages, native iOS and Android local/remote clients.
- [ ] Distributed compute, disaster recovery and RC.
Compare matched models, quantization, quality and hardware against llama.cpp, Ollama, vLLM and SGLang; training against appropriate PyTorch/Unsloth baselines. Track TTFT, prefill/decode, p95/p99, cache cold/warm, training throughput, peak memory and energy when available. Hardware evidence is mandatory. Early and stable releases require future production and performance gates.
