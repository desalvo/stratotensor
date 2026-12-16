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
        case Kernel::avx512: return __builtin_cpu_supports("avx512f") != 0;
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
__attribute__((target("avx2"))) inline double avx2_dot(const Q4Block& b,const float* x,std::size_t n) {
    std::size_t i=0;
    __m256d sum=_mm256_setzero_pd();
    for(;i+4<=n;i+=4) {
        const auto q=_mm_setr_epi32(b.code(i),b.code(i+1),b.code(i+2),b.code(i+3));
        sum=_mm256_add_pd(sum,_mm256_mul_pd(_mm256_cvtepi32_pd(q),_mm256_cvtps_pd(_mm_loadu_ps(x+i))));
    }
    alignas(32) double lanes[4];
    _mm256_store_pd(lanes,sum);
    double result=lanes[0]+lanes[1]+lanes[2]+lanes[3];
    for(;i<n;++i) result+=static_cast<double>(b.code(i))*x[i];
    return result;
}
__attribute__((target("avx512f"))) inline double avx512_dot(const Q4Block& b,const float* x,std::size_t n) {
    std::size_t i=0;
    __m512d sum=_mm512_setzero_pd();
    for(;i+8<=n;i+=8) {
        const auto q=_mm256_setr_epi32(b.code(i),b.code(i+1),b.code(i+2),b.code(i+3),
                                      b.code(i+4),b.code(i+5),b.code(i+6),b.code(i+7));
        const auto qd=_mm512_maskz_cvtepi32_pd(0xff,q);
        const auto xd=_mm512_maskz_cvtps_pd(0xff,_mm256_loadu_ps(x+i));
        sum=_mm512_add_pd(sum,_mm512_mul_pd(qd,xd));
    }
    alignas(64) double lanes[8];
    _mm512_store_pd(lanes,sum);
    double result=0;
    for(double lane:lanes) result+=lane;
    for(;i<n;++i) result+=static_cast<double>(b.code(i))*x[i];
    return result;
}
#endif
#ifdef STRATO_NEON
inline double neon_dot(const Q4Block& b,const float* x,std::size_t n) {
    std::size_t i=0;
    float64x2_t sum=vdupq_n_f64(0);
    for(;i+2<=n;i+=2) {
        const double q[2]={static_cast<double>(b.code(i)),static_cast<double>(b.code(i+1))};
        sum=vaddq_f64(sum,vmulq_f64(vld1q_f64(q),vcvt_f64_f32(vld1_f32(x+i))));
    }
    double result=vgetq_lane_f64(sum,0)+vgetq_lane_f64(sum,1);
    for(;i<n;++i) result+=static_cast<double>(b.code(i))*x[i];
    return result;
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
