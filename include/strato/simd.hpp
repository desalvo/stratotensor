// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
#include <string_view>
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__)) && !defined(_MSC_VER)
#include <immintrin.h>
#define STRATO_X86_TARGETS 1
#endif
#if defined(__aarch64__) && !defined(_MSC_VER)
#include <arm_neon.h>
#define STRATO_NEON 1
#endif
namespace strato {
enum class Kernel { scalar, avx2, avx512, neon, automatic };
inline const char* kernel_name(Kernel k) noexcept {
    switch(k) {
        case Kernel::scalar: return "scalar";
        case Kernel::avx2: return "avx2";
        case Kernel::avx512: return "avx512";
        case Kernel::neon: return "neon";
        case Kernel::automatic: return "auto";
    }
    return "unknown";
}
inline bool kernel_supported(Kernel k) noexcept {
    switch(k) {
        case Kernel::scalar: case Kernel::automatic: return true;
#ifdef STRATO_X86_TARGETS
        case Kernel::avx2: return __builtin_cpu_supports("avx2") != 0;
        case Kernel::avx512: return __builtin_cpu_supports("avx512f") != 0 && __builtin_cpu_supports("avx2") != 0;
#endif
#ifdef STRATO_NEON
        case Kernel::neon: return true;
#endif
        default: return false;
    }
}
// Auto remains conservative until a measured profile qualifies a candidate.
inline Kernel resolve_kernel(Kernel k) {
    if(k==Kernel::automatic) return Kernel::scalar;
    if(!kernel_supported(k)) throw std::invalid_argument("unsupported kernel");
    return k;
}
inline double scalar_dot(const Q4Block& b, const float* x, std::size_t n) {
    double sum=0;
    for(std::size_t i=0;i<n;++i) sum+=static_cast<double>(b.code(i))*x[i];
    return sum;
}
#ifdef STRATO_X86_TARGETS
// Unpack all 32 offset-binary nibbles in their original order.
// Byte-wise masking prevents high-nibble extraction from crossing bytes.
__attribute__((target("avx2"))) inline __m256i unpack_q4(const Q4Block& b) {
    const auto packed=_mm_loadu_si128(reinterpret_cast<const __m128i*>(b.packed.data()));
    const auto mask=_mm_set1_epi8(15);
    const auto lo=_mm_and_si128(packed,mask);
    const auto hi=_mm_and_si128(_mm_srli_epi16(packed,4),mask);
    const auto bias=_mm_set1_epi8(8);
    const auto a=_mm_sub_epi8(_mm_unpacklo_epi8(lo,hi),bias);
    const auto z=_mm_sub_epi8(_mm_unpackhi_epi8(lo,hi),bias);
    return _mm256_inserti128_si256(_mm256_castsi128_si256(a),z,1);
}
__attribute__((target("avx2"))) inline double avx2_dot(const Q4Block& b,const float* x,std::size_t n) {
    if(n!=Q4Block::width) return scalar_dot(b,x,n);
    const auto codes=unpack_q4(b);
    __m256d sum=_mm256_setzero_pd();
    const auto a=_mm256_castsi256_si128(codes);
    const auto z=_mm256_extracti128_si256(codes,1);
    // Eight groups of four signed codes, no scalar nibble extraction.
    const __m128i groups[8]={a,_mm_srli_si128(a,4),_mm_srli_si128(a,8),_mm_srli_si128(a,12),
                           z,_mm_srli_si128(z,4),_mm_srli_si128(z,8),_mm_srli_si128(z,12)};
    for(std::size_t i=0;i<8;++i) {
        const auto q=_mm_cvtepi8_epi32(groups[i]);
        sum=_mm256_add_pd(sum,_mm256_mul_pd(_mm256_cvtepi32_pd(q),_mm256_cvtps_pd(_mm_loadu_ps(x+4*i))));
    }
    alignas(32) double lanes[4];
    _mm256_store_pd(lanes,sum);
    return lanes[0]+lanes[1]+lanes[2]+lanes[3];
}
__attribute__((target("avx2,avx512f"))) inline double avx512_dot(const Q4Block& b,const float* x,std::size_t n) {
    if(n!=Q4Block::width) return scalar_dot(b,x,n);
    const auto codes=unpack_q4(b);
    const auto a=_mm256_castsi256_si128(codes);
    const auto z=_mm256_extracti128_si256(codes,1);
    const __m128i groups[4]={a,_mm_srli_si128(a,8),z,_mm_srli_si128(z,8)};
    __m512d sum=_mm512_setzero_pd();
    for(std::size_t i=0;i<4;++i) {
        const auto q=_mm256_cvtepi8_epi32(groups[i]);
        const auto qd=_mm512_maskz_cvtepi32_pd(0xff,q);
        const auto xd=_mm512_maskz_cvtps_pd(0xff,_mm256_loadu_ps(x+8*i));
        sum=_mm512_add_pd(sum,_mm512_mul_pd(qd,xd));
    }
    alignas(64) double lanes[8];
    _mm512_store_pd(lanes,sum);
    double result=0;
    for(double lane:lanes) result+=lane;
    return result;
}
#endif
#ifdef STRATO_NEON
inline double neon_dot(const Q4Block& b,const float* x,std::size_t n) {
    if(n!=Q4Block::width) return scalar_dot(b,x,n);
    const auto packed=vld1q_u8(b.packed.data());
    const auto mask=vdupq_n_u8(15);
    const auto lo=vandq_u8(packed,mask);
    const auto hi=vshrq_n_u8(packed,4);
    const auto bias=vdupq_n_s8(8);
    const auto a=vsubq_s8(vreinterpretq_s8_u8(vzip1q_u8(lo,hi)),bias);
    const auto z=vsubq_s8(vreinterpretq_s8_u8(vzip2q_u8(lo,hi)),bias);
    const int8x8_t groups[4]={vget_low_s8(a),vget_high_s8(a),vget_low_s8(z),vget_high_s8(z)};
    float64x2_t sum=vdupq_n_f64(0);
    for(std::size_t i=0;i<4;++i) {
        const auto wide=vmovl_s8(groups[i]);
        const auto p=vmovl_s16(vget_low_s16(wide));
        const auto q=vmovl_s16(vget_high_s16(wide));
        const int32x2_t pairs[4]={vget_low_s32(p),vget_high_s32(p),vget_low_s32(q),vget_high_s32(q)};
        for(std::size_t j=0;j<4;++j) {
            const auto code=vcvtq_f64_s64(vmovl_s32(pairs[j]));
            const auto input=vcvt_f64_f32(vld1_f32(x+8*i+2*j));
            sum=vaddq_f64(sum,vmulq_f64(code,input));
        }
    }
    return vgetq_lane_f64(sum,0)+vgetq_lane_f64(sum,1);
}
#endif
using BlockDot=double(*)(const Q4Block&,const float*,std::size_t);
inline BlockDot select_dot(Kernel k) {
    switch(resolve_kernel(k)) {
#ifdef STRATO_X86_TARGETS
        case Kernel::avx2: return avx2_dot;
        case Kernel::avx512: return avx512_dot;
#endif
#ifdef STRATO_NEON
        case Kernel::neon: return neon_dot;
#endif
        case Kernel::scalar: return scalar_dot;
        default: throw std::invalid_argument("unsupported kernel");
    }
}
inline std::vector<float> matvec(const Q4Matrix& m,std::span<const float> x,Kernel k) {
    return m.matvec_with(x,select_dot(k));
}
}
