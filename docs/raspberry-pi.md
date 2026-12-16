# Raspberry Pi edge profile
Targets: Pi 5, CM5 and later devices on 64-bit Linux. CPU reference path first; NEON and Vulkan V3DV planned.
Do not assume that desktop GPU kernels fit the VideoCore workgroup or shared memory limits. Query VkPhysicalDeviceLimits and feature structures at runtime; validate SPIR-V, use small tiled shaders, avoid optional subgroup/matrix features unless supported, compare accuracy against scalar CPU. Reject software Vulkan devices as GPU acceleration unless explicitly selected.
Test CPU vs GPU end-to-end including submission overhead, memory contention, temperature, throttling and energy. CPU fallback required. Avoid swap thrashing; set context and model admission limits. For containers map only required render nodes and run unprivileged; device access must be verified per host.
RAG retrieval and embeddings may run at the edge, with authorized remote generation on larger servers. No automatic document upload. No full-size training claims.
References: https://docs.mesa3d.org/drivers/v3d.html and https://docs.vulkan.org/guide/latest/embedded_programming.html
