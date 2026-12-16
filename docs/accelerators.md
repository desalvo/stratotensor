# Heterogeneous accelerator roadmap (candidate evaluation)

Status: proposal only; no accelerator implementations or performance claims.

## Priority
- P0: AMD XDNA2 (Strix Halo, Ryzen AI): XRT/amdxdna, evaluate FastFlowLM developer kit and ONNX Runtime. Verify every component, firmware, converter and binary separately. XDNA1 is a separate capability target.
- P1: Intel AI Boost NPU (OpenVINO), Apple Neural Engine (system Core ML/Core AI), Qualcomm Hexagon (QNN/LiteRT), MediaTek and other mobile NPUs (LiteRT vendor delegates). Optional platform dependencies only after license review.
- P1: Raspberry Pi 5/CM5 VideoCore Vulkan, ARM NEON; evaluate Rockchip RK3588 Rocket kernel/Mesa Teflon open stack for edge inference. No assumed LLM support.
- Conditional: Hailo-10H and Hailo-8/8L (HailoRT MIT components); Hailo-10H firmware license explicitly restricts public benchmarks and competing development. Block integration and public benchmarking unless written permission or compatible terms are established. Coral Edge TPU: integer-quantized supported graphs only; audit compiler/runtime terms.
- P2 research: Tenstorrent TT-Metalium/TT-NN; Intel Gaudi, Google TPU via OpenXLA/PJRT, FPGA/AMD XRT, NXP Ethos-U and other accelerators only after demand, SDK and license evaluation.

## Runtime design
Provide versioned accelerator ABI; enumerate devices, supported operations/dtypes/shapes, memory domains, graph compilation and execution, asynchronous events, cancellation, memory transfer cost and telemetry. Support whole-model and graph-partition backends without silent CPU fallback. Schedule by measured latency, throughput, memory pressure, power, thermal limits and transfer cost; never compare TOPS across precisions as a performance metric. CPU fallback must be explicit, observable, and policy-controlled. NPU inference is not assumed to support training, arbitrary kernels or KV cache reuse.

Strix Halo experiments: GPU-only vs NPU-only vs concurrent GPU generation and NPU embeddings/reranking; optional draft/verification split with exact sampling validation; compare TTFT, p95, tokens/s, memory and energy. Account for shared memory/power contention. Device-specific RAG quality and training gates. Docker/LXC access least privilege, no privileged default, verify kernel driver and device node availability.

## License gate
First-party code EUPL-1.2. Audit pinned versions and transitive dependencies, firmware, drivers, compiler, conversion tools, model files, redistribution and publication/benchmark restrictions. Proprietary mandatory dependencies are not permitted in the fully open distribution. Optional platform interfaces require separate approval and no unreviewed binaries. Do not treat a permissive wrapper license as clearance of the complete stack.

## Sources
- https://ryzenai.docs.amd.com/en/latest/linux.html
- https://github.com/ROCm/FastFlowLM
- https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html
- https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html
- https://developers.google.com/edge/litert/next/npu
- https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html
- https://github.com/hailo-ai/hailort
- https://github.com/hailo-ai/hailort-drivers/blob/master/Hailo10H%20FW%20License
- https://docs.kernel.org/next/accel/rocket/index.html
- https://github.com/tenstorrent/tt-metal
- https://www.coral.withgoogle.com/docs/edgetpu/models-intro
