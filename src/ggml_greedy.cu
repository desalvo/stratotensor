// SPDX-License-Identifier: EUPL-1.2
// Direct worker only. Retain the pinned implementation for every other op.
#define ggml_cuda_argmax strato_original_argmax
#include "strato_original_argmax.inc"
#undef ggml_cuda_argmax
#include "strato_greedy.hpp"
#include <cstring>
#include <atomic>

static std::atomic<bool> strato_seen{false}, strato_vector_seen{false};
extern "C" bool strato_vector_dispatched() {
    return strato_vector_seen.load(std::memory_order_relaxed);
}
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
// Merge the small partial array with one 32-lane group per row. All
// lanes join every shuffle, even when there are fewer than 32 blocks.
static __global__ void finish_maximum(const Best * partial, int count, int32_t * token) {
    const unsigned row = blockIdx.y;
    Best v = reduce_wave(lane_best(partial + row*count, count, threadIdx.x));
    if (threadIdx.x == 0) token[row] = v.index;
}

template<bool Vector>
static __global__ void select_maximum(const float * logits, int count, Best * partial, int32_t * token) {
    __shared__ Best waves[width / 32];
    const int tid = threadIdx.x;
    const unsigned row = blockIdx.y;
    Best v{0u, 0x7fffffff};
    if (Vector) {
        const auto * packed = reinterpret_cast<const float4 *>(logits + row*count);
        for (int i = blockIdx.x * width + tid; i < count/4; i += gridDim.x * width) {
            const float4 q = packed[i];
            v = choose(v, four(__float_as_uint(q.x), __float_as_uint(q.y),
                               __float_as_uint(q.z), __float_as_uint(q.w), 4*i));
        }
    } else {
        for (int i = blockIdx.x * width + tid; i < count; i += gridDim.x * width)
            v = choose(v, candidate(__float_as_uint(logits[row*count+i]), i));
    }
    v = reduce_wave(v);
    if ((tid & 31) == 0) waves[tid / 32] = v;
    __syncthreads();
    if (tid < 32) {
        v = reduce_wave(tid < width / 32 ? waves[tid] : Best{0u, 0x7fffffff});
        if (!tid) {
            if (gridDim.x == 1) token[row] = v.index;
            else partial[row*gridDim.x+blockIdx.x] = v;
        }
    }
}
}

void ggml_cuda_argmax(ggml_backend_cuda_context & ctx, ggml_tensor * dst) {
    using namespace strato_greedy;
    const auto * src = dst->src[0];
    const bool vector = std::strcmp(dst->name, "strato_vector") == 0;
    if ((!vector && std::strcmp(dst->name, "strato_greedy")) || src->type != GGML_TYPE_F32 ||
            dst->type != GGML_TYPE_I32 || ggml_nrows(src) < 1 || ggml_nrows(src) > 8 || !ggml_is_contiguous(src) ||
            src->ne[0] <= 0 || src->ne[0] > (1 << 28)) {
        strato_original_argmax(ctx, dst);
        return;
    }
    strato_seen.store(true, std::memory_order_relaxed);
    const int n = static_cast<int>(src->ne[0]);
    const int blocks = groups(n);
    const unsigned rows = static_cast<unsigned>(ggml_nrows(src));
    auto * dst_id = static_cast<int32_t *>(dst->data);
    auto * logits = static_cast<const float *>(src->data);
    auto stream = ctx.stream();
    const bool packed = vector && blocks > 1 && n % 4 == 0 &&
                        reinterpret_cast<std::uintptr_t>(logits) % alignof(float4) == 0;
    if (blocks == 1) {
        select_maximum<false><<<dim3(1,rows), width, 0, stream>>>(logits, n, nullptr, dst_id);
    } else {
        ggml_cuda_pool_alloc<Best> tmp(ctx.pool(), blocks*rows);
        if (packed) {
            strato_vector_seen.store(true, std::memory_order_relaxed);
            select_maximum<true><<<dim3(blocks,rows), width, 0, stream>>>(logits, n, tmp.ptr, dst_id);
        } else {
            select_maximum<false><<<dim3(blocks,rows), width, 0, stream>>>(logits, n, tmp.ptr, dst_id);
        }
        finish_maximum<<<dim3(1,rows), final_width, 0, stream>>>(tmp.ptr, blocks, dst_id);
    }
}
