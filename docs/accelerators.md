# Heterogeneous accelerator roadmap (candidate evaluation)

## Diagnosi HIP in Proxmox LXC su Strix Halo

La presenza di /dev/kfd indica che il nodo è visibile. Per HIP servono anche accesso in lettura e scrittura e un render node della GPU AMD. Con permessi 0660 il gruppo visualizzato nel CT può avere un nome diverso da quello dello stesso GID sull’host. Verifica prima di cambiare la configurazione.

Nel CT Rocky, come root, esegui

```bash
id stratostudio
ls -ln /dev/kfd /dev/dri/renderD*
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
pid=$(systemctl show -p MainPID --value stratotensor-studio)
grep -E '^(Uid|Gid|Groups):' "/proc/$pid/status"
```

La diagnostica prova ad aprire i nodi in lettura e scrittura. ENOENT indica un percorso mancante. Per EACCES verifica GID numerici, gruppi e ACL. Per EPERM controlla anche le regole dei dispositivi del CT e le restrizioni del servizio. Se entrambi i nodi sono accessibili, verifica rocminfo come stratostudio, hipcc e ROCM_PATH, poi il log del test delle proiezioni. Auto può scegliere la CPU anche quando HIP supera le verifiche.

Per il solo servizio RPM puoi assegnare entrambi i device al gruppo già esistente stratostudio. Nel CT ricava il GID con `id -g stratostudio`. Evita di aggiungere il servizio a systemd-coredump e di concedere accesso a tutti. Se i device sono condivisi usa un gruppo GPU dedicato con tutti gli utenti previsti.

Sull’host verifica il PCI ID AMD e la configurazione del CT. In questo esempio 123, 995 e renderD128 sono segnaposto. Usa gli slot dei due dispositivi se esistono già oppure slot liberi. Conserva le altre opzioni e non duplicare eventuali bind mount manuali. Pianifica un fermo del CT per applicare le modifiche.

```bash
CT=123
GID_CT=995
pct config "$CT"
ls -l /dev/dri/by-path/*-render
for node in /sys/class/drm/renderD*; do echo "$node $(cat "$node/device/vendor")"; done
# AMD vendor 0x1002. Only after checking the paths, slots and GID
pct set "$CT" --dev0 "path=/dev/kfd,gid=$GID_CT,mode=0660" \
              --dev1 "path=/dev/dri/renderD128,gid=$GID_CT,mode=0660"
```

Dopo l’arresto e il nuovo avvio del CT ripeti la diagnostica e verifica `journalctl -u stratotensor-studio -b`. Il dispositivo /dev/accel/accel0 per XDNA richiede una configurazione separata e l’accesso per l’utente che esegue il provider. Vedi anche [configurazione LXC](../packaging/trial/LEGGIMI.md) e [dispositivi ROCm](https://rocm.docs.amd.com/en/latest/install/docker-containers.html).

## Studio model administration and performance

In Models → Server models, an administrator can use Delete from server after confirmation. The operation removes the shared local copy for everyone, closes its resident worker and preserves chat history. Startup weights and remote providers are protected. A stopped transfer can be resumed or discarded with Delete partial download. Active transfers are protected. Reload the catalog in other sessions.

Qwen3-4B-Q4_K_M offers llama.cpp CPU and experimental StratoTensor CPU in Chat and Benchmarks. Native uses 512 context tokens, a private verified snapshot and a packed export. Allow around 5 GB of temporary space in addition to the download and enough memory for 2,491,323,904 weight bytes, 150,994,944 KV bytes and working buffers. Other imports keep their previous limits. The native timer covers prefill and generation while the bundled provider includes a local API call. Do not rank different timing scopes.

In Benchmarks select a loaded Lemonade model reporting exactly lemonade:npu as comparison target. An administrator sees Run CPU + GPU + NPU when a qualified GPU is available. The test reuses the default CPU and GPU workers for identical fixed requests and sends a third fixed request to Lemonade. It verifies native output IDs, GPU projection counts and the provider placement before and after the call. Overlap measures wall time shared by three requests including transport. The result gives request throughput and each stream's token rate. It does not measure chip occupancy or partition one model among three devices.


## Studio early.12 execution paths (baseline)

- The [Rocky 10 Studio RPM](../rpm/README.md) includes an on-demand CPU provider for the curated Qwen2.5, Qwen3 and Qwen4 text entries. The large models use pinned files in private service storage, verified on load. See the [catalog](../tools/qwen_catalog.py) for every digest. The execution backend is llama.cpp-cpu. It uses a private socket, one slot and the requested CPU thread count for both prompt and generation. Its reported throughput includes the local API round trip after worker startup. No NPU or GPU execution is attributed to these entries.

- CPU thread selection follows the service's logical CPUs, affinity and cgroup v2 quota. The default remains at most two.
- The native hybrid worker can offload projections to HIP on gfx1151 or gfx1103 on Linux x86_64, or CUDA on GB10 sm_121 on Linux ARM64. The Studio RPM targets x86_64. Use the ARM64 trial for GB10. Auto checks up to eight candidates on the default weights. Startup compares generated IDs against CPU across three inputs and tests projection formats. Each native GPU benchmark also requires positive GPU projection counts for the selected model. A different model may exceed the 512 MiB device budget or fail to load. The startup comparison does not certify other weights.
- The optional [Lemonade API](https://lemonade-server.ai/docs/api/lemonade/) adapter accepts already loaded LLMs. It checks the reported device before and after the call. A hybrid label remains hybrid. This path does not implement native XDNA dispatch or measure hardware counters. The generic local OpenAI-compatible adapter makes no device claim.
- Native timing covers prefill and generation. Provider timing includes the local chat completion round trip but excludes the two inventory checks. A provider can include queueing or model startup. Compare like for like and keep the raw counts. The same text can produce different tokens across tokenizers.
- Follow the [operator guide](../rpm/README.md) for deployment and [repeated runs](examples/benchmark-studio.py). Physical device results remain pending. The roadmap below describes additional work.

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

## Engineering decision · native plugins and serving overhead

Keep the compatibility worker while qualifying a native implementation. A Studio benchmark of Qwen through the bundled worker measures llama.cpp and the local API. It does not measure a StratoTensor Qwen decoder. The protocol is separate from the kernels.

| Candidate | Potential benefit | Required measurement |
| --- | --- | --- |
| Native Qwen plugin using StratoTensor CPU and GPU kernels | Reuse resident weights and KV state, stream tokens directly, expose native cancellation and counters | Match tokenization, chat template, context, position encoding, attention and expert routing first. Compare output correctness, prefill, time to first token, decode, peak memory and cancellation latency. |
| Direct plugin using the upstream inference library | Avoid the socket and JSON boundary, retain model compatibility | Hold engine revision and quantization fixed, compare with the current isolated worker, account for loss of process isolation. |
| Device plugin alongside Lemonade | Select a supported compiled graph, track device memory and refuse unreported fallback | Compare end-to-end runs on the target device, verify actual execution with independent driver counters and track transfers and energy. Keep driver, firmware and model license checks separate. |

For a single interactive client, measure warm latency before replacing a process boundary. For concurrent clients, separately measure aggregate tokens/s, queue time and tail latency under the same arrival pattern. Single-request figures cannot establish a vLLM throughput advantage. A device plugin still needs a compatible runtime, drivers and kernels. Reimplementing service management alone provides no evidence of faster inference.

## Qwen3 4B CPU experiment

The Device selector offers **llama.cpp CPU** (default), **StratoTensor CPU · block** and **StratoTensor CPU · digit16** for Qwen3-4B-Q4_K_M. Both StratoTensor paths are experimental. Digit16 builds a second layout of the quantized weights, reuses prepared input across compatible matrices and batches up to eight prefill positions on eligible SIMD hardware. Budget an additional 3,237,806,080 bytes (3.02 GiB) for the panel on this checkpoint. The loader caps extra panels at 4 GiB. Below 6 GiB available system memory or a visible cgroup v2 memory ceiling under 6 GiB, the fast option rejects startup. This check cannot reserve memory or guarantee success. Include the OS, other workers, shared GPU allocations and temporary files when sizing the CT.

[Four-thread Rocky 10 comparison](https://github.com/desalvo/stratotensor/actions/runs/50439686394) on the same host and pinned GGUF. One warm-up followed by three measurements per path, 31 input and 32 generated tokens per call. Provider paths ran first, then native workers. All figures exclude model load and compilation.

| Execution path | Median tokens/s | Timing scope |
| --- | ---: | --- |
| Native block | 1.210 | Resident prefill and generation |
| Native digit16 | 7.355 | Resident prefill and generation |
| Studio early.13 bundled llama.cpp | 7.015 | Local API |
| Standalone llama.cpp | 6.925 | Local API |
| Ollama | 7.820 | Local API |

The two native paths at 3c2bbfb returned identical token IDs for this prompt. Digit16 improved native throughput by 6.08×. Native context capacity was 512 versus 4096 for the providers. Template, cache and timing differences preclude a direct engine speed claim. See the run artifact for measurements and IDs. Repeat quality, memory and latency tests on the deployment hardware.
