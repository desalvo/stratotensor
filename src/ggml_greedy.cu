// SPDX-License-Identifier: EUPL-1.2
// Direct worker only. Retain the pinned implementation for every other op.
#define ggml_cuda_argmax strato_original_argmax
#include "strato_original_argmax.inc"
#undef ggml_cuda_argmax
#include "strato_greedy.hpp"
#include <cstring>
#include <atomic>

static std::atomic<bool> strato_seen{false};
extern "C" bool strato_argmax_dispatched() {
    return strato_seen.load(std::memory_order_relaxed);
}

namespace strato_greedy {
static __device__ __forceinline__ Best reduce_wave(Best v) {
#pragma unroll
    for (int step = 16; step > 0; step >>= 1) {
        const auto key = ggml_cuda_shfl_xor(v.key, step, 32);
        const auto idx = ggml_cuda_shfl_xor(v.index, step, 32);
        v = choose(v, {key, idx});
    }
    return v;
}

// All lanes participate. Each block scans interleaved contiguous stripes.
// A single final block merges partials without atomics or host synchronization.
template<bool Final>
static __global__ void select_maximum(const float * logits, int count, Best * partial, int32_t * token) {
    __shared__ Best waves[width / 32];
    const int tid = threadIdx.x;
    Best v{0u, 0x7fffffff};
    if (Final) {
        if (tid < count) v = partial[tid];
    } else {
        for (int i = blockIdx.x * width + tid; i < count; i += gridDim.x * width)
            v = choose(v, candidate(__float_as_uint(logits[i]), i));
    }
    v = reduce_wave(v);
    if ((tid & 31) == 0) waves[tid / 32] = v;
    __syncthreads();
    if (tid < 32) {
        v = reduce_wave(tid < width / 32 ? waves[tid] : Best{0u, 0x7fffffff});
        if (!tid) {
            if (Final || gridDim.x == 1) token[0] = v.index;
            else partial[blockIdx.x] = v;
        }
    }
}
}

void ggml_cuda_argmax(ggml_backend_cuda_context & ctx, ggml_tensor * dst) {
    using namespace strato_greedy;
    const auto * src = dst->src[0];
    if (std::strcmp(dst->name, "strato_greedy") || src->type != GGML_TYPE_F32 ||
            dst->type != GGML_TYPE_I32 || ggml_nrows(src) != 1 || !ggml_is_contiguous(src) ||
            src->ne[0] <= 0 || src->ne[0] > (1 << 28)) {
        strato_original_argmax(ctx, dst);
        return;
    }
    strato_seen.store(true, std::memory_order_relaxed);
    const int n = static_cast<int>(src->ne[0]);
    const int blocks = groups(n);
    auto * dst_id = static_cast<int32_t *>(dst->data);
    auto * logits = static_cast<const float *>(src->data);
    auto stream = ctx.stream();
    if (blocks == 1) {
        select_maximum<false><<<1, width, 0, stream>>>(logits, n, nullptr, dst_id);
    } else {
        ggml_cuda_pool_alloc<Best> tmp(ctx.pool(), blocks);
        select_maximum<false><<<blocks, width, 0, stream>>>(logits, n, tmp.ptr, dst_id);
        select_maximum<true><<<1, width, 0, stream>>>(nullptr, blocks, tmp.ptr, dst_id);
    }
}
