// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <cstdint>

#if defined(__CUDACC__) || defined(__HIPCC__)
#define ST_GREEDY_INLINE __host__ __device__ inline
#else
#define ST_GREEDY_INLINE inline
#endif
namespace strato_greedy {
// Unsigned order of IEEE binary32. Match the first strict maximum of the
// scalar greedy loop, including signed zeros and a NaN in the first slot.
struct Best { uint32_t key; int index; };
ST_GREEDY_INLINE Best candidate(uint32_t bits, int index) {
    const uint32_t magnitude = bits & 0x7fffffffu;
    if (magnitude > 0x7f800000u) return {index == 0 ? 0xffffffffu : 0u, index};
    if (!magnitude) bits = 0;
    return {(bits & 0x80000000u) ? ~bits : (bits ^ 0x80000000u), index};
}
ST_GREEDY_INLINE Best choose(Best a, Best b) {
    return b.key > a.key || (b.key == a.key && b.index < a.index) ? b : a;
}
constexpr int width = 256;
ST_GREEDY_INLINE int groups(int n) {
    // At most 2 KiB of partials, even for unusually large vocabularies.
    return n <= 8192 ? 1 : n >= 262144 ? 256 : (n + 1023) / 1024;
}
}
#undef ST_GREEDY_INLINE
