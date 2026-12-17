# StratoTensor
**Unified intelligence. Native performance.**
Development preview · EUPL-1.2

## One workspace, from edge to HPC
StratoTensor is an open-source research project building a modular, self-hosted AI platform. The aim is to bring model inference, private knowledge, training and multimodal creation into a single hardware-aware workspace — from ARM edge devices and workstations to heterogeneous compute clusters.

## Designed around your hardware
CPU, GPU and NPU discovery, explicit memory budgets, UMA-aware scheduling and independently qualified acceleration backends. Target platforms include AMD Strix Halo, NVIDIA, Apple Silicon and Raspberry Pi. Hardware discovery and actual offline CPU text inference on a pinned small model exist; an opt-in packed AVX2 candidate matched llama.cpp token IDs on one test and 14 UTF-8 cases and three ChatML conversations matched token IDs. Real GPU/NPU execution and cross-engine speed gains are not yet established.

## Own the workflow
The Studio preview provides model discovery, local references, training configuration, multimodal request drafts, text retrieval and basic document export. The optional local CPU chat bridge has an experimental streaming and stop preview. The intended platform adds full RAG ingestion, foundation training, editable Office/PDF artifacts, media synthesis and agent orchestration.

## Modular, private, distributed
Optional plugins and separate GUI deployment. Independently signed update channels, clustered global administration, network-aware placement and encrypted recovery are architectural goals. Signed worker checks, local control, MCP preview and encrypted metadata export are initial implementations.

A separate hybrid AMD gfx1151 HIP source preview is in development; physical qualification and performance measurements are pending.

## Follow development
https://github.com/desalvo/stratotensor
This is a pre-RC product brochure draft. Planned capabilities are not production features. The illustrated development edition includes an actual offline Studio capture. Production performance measurements will follow qualification.
