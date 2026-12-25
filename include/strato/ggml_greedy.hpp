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
// Combine two independent pairs before the wave reduction. The original
// vocabulary index breaks ties, including across float4 boundaries.
ST_GREEDY_INLINE Best four(uint32_t x, uint32_t y, uint32_t z, uint32_t w, int base) {
    return choose(choose(candidate(x,base),candidate(y,base+1)),
                  choose(candidate(z,base+2),candidate(w,base+3)));
}
constexpr int width = 256;
constexpr int final_width = 32;
// Each lane owns at most eight partials. The same index tie-breaker
// applies across lanes and across stripes of a non-aligned vocabulary.
ST_GREEDY_INLINE Best lane_best(const Best * partial, int count, int lane) {
    Best best{0u, 0x7fffffff};
    for (int i = lane; i < count; i += final_width)
        best = choose(best, partial[i]);
    return best;
}
ST_GREEDY_INLINE int groups(int n) {
    // At most 2 KiB of partials, even for unusually large vocabularies.
    return n <= 8192 ? 1 : n >= 262144 ? 256 : (n + 1023) / 1024;
}
}
#undef ST_GREEDY_INLINE
