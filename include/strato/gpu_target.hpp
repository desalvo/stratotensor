// SPDX-License-Identifier: EUPL-1.2
#pragma once
// Each accelerator executable targets exactly one architecture.
#if defined(STRATO_HAS_CUDA)
#define STRATO_GPU_NAME "cuda"
#define STRATO_GPU_ARCH "sm_121"
#define STRATO_GPU_API(name) cuda##name
#else
#define STRATO_GPU_NAME "hip"
#if defined(STRATO_PHOENIX)
#define STRATO_GPU_ARCH "gfx1103"
#else
#define STRATO_GPU_ARCH "gfx1151"
#endif
#define STRATO_GPU_API(name) hip##name
#endif
