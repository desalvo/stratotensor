// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/simd.hpp"
#include "strato/attention.hpp"
#include "strato/transformer_ops.hpp"

namespace strato::packed_ops {
#ifdef STRATO_X86_TARGETS
// Detect all exponent-255 values, including NaNs, without floating comparisons.
__attribute__((target("avx2"))) inline bool finite8(std::span<const float> x){
    const auto mask=_mm256_set1_epi32(0x7f800000);
    auto invalid=_mm256_setzero_si256();
    std::size_t i=0;
    for(;x.size()-i>=8;i+=8){
        const auto v=_mm256_castps_si256(_mm256_loadu_ps(x.data()+i));
        invalid=_mm256_or_si256(invalid,_mm256_cmpeq_epi32(mask,_mm256_and_si256(v,mask)));
    }
    if(!_mm256_testz_si256(invalid,invalid))return false;
    for(;i<x.size();++i)if(!std::isfinite(x[i]))return false;
    return true;
}

// Four independent exp(-abs(g)) evaluations. The caller restricts |g| to 32.
// Reduce to |r| <= log(2)/2, then use an even/odd Taylor expansion through
// degree 12. The truncation error is below 3e-16 on that interval.
__attribute__((target("avx2,no-fma"))) inline __m256d exp_small(__m256d x){
    const auto n=_mm256_round_pd(_mm256_mul_pd(x,_mm256_set1_pd(1.4426950408889634)),
                                 _MM_FROUND_TO_NEAREST_INT|_MM_FROUND_NO_EXC);
    const auto r=_mm256_sub_pd(x,_mm256_mul_pd(n,_mm256_set1_pd(0.6931471805599453)));
    const auto z=_mm256_mul_pd(r,r);
    auto even=_mm256_set1_pd(1.0/479001600);
    auto odd=_mm256_set1_pd(1.0/39916800);
    constexpr double ce[]={1.0/3628800,1.0/40320,1.0/720,1.0/24,0.5};
    constexpr double co[]={1.0/362880,1.0/5040,1.0/120,1.0/6,1.0};
    for(int k=0;k<5;++k){
        even=_mm256_add_pd(_mm256_mul_pd(even,z),_mm256_set1_pd(ce[k]));
        odd=_mm256_add_pd(_mm256_mul_pd(odd,z),_mm256_set1_pd(co[k]));
    }
    even=_mm256_add_pd(_mm256_mul_pd(even,z),_mm256_set1_pd(1));
    const auto e=_mm256_cvtepi32_epi64(_mm256_cvttpd_epi32(n));
    const auto scale=_mm256_slli_epi64(_mm256_add_epi64(e,_mm256_set1_epi64x(1023)),52);
    return _mm256_mul_pd(_mm256_castsi256_pd(scale),_mm256_add_pd(even,_mm256_mul_pd(odd,r)));
}

__attribute__((target("avx2,no-fma"))) inline void gated(std::span<float> gate,std::span<const float> up){
    if(gate.empty()||gate.size()!=up.size())throw std::invalid_argument("invalid SwiGLU shape");
    // Preserve the scalar path for unusual rounding modes, DAZ or FTZ.
    if(_mm_getcsr()&0xe040u){swiglu_inplace(gate,up);return;}
    const auto one=_mm256_set1_pd(1),sign=_mm256_set1_pd(-0.0);
    std::size_t i=0;
    for(;gate.size()-i>=4;i+=4){
        const auto g=_mm256_cvtps_pd(_mm_loadu_ps(gate.data()+i));
        const auto u=_mm256_cvtps_pd(_mm_loadu_ps(up.data()+i));
        const auto x=_mm256_or_pd(g,sign);
        if(_mm256_movemask_pd(_mm256_cmp_pd(x,_mm256_set1_pd(-32),_CMP_GE_OQ))==15){
            const auto z=exp_small(x);
            const auto s=_mm256_div_pd(_mm256_blendv_pd(one,z,g),_mm256_add_pd(one,z));
            const auto y=_mm256_mul_pd(_mm256_mul_pd(g,s),u);
            // Require identical binary32 rounding on both sides of a
            // conservative relative guard. Fall back before any stores
            // on overflow, non-finite input or an uncertain midpoint.
            const auto lo=_mm256_mul_pd(y,_mm256_set1_pd(1.0-0x1p-39));
            const auto hi=_mm256_mul_pd(y,_mm256_set1_pd(1.0+0x1p-39));
            const auto fits=_mm256_cmp_pd(_mm256_andnot_pd(sign,hi),
                                         _mm256_set1_pd(std::numeric_limits<float>::max()),_CMP_LE_OQ);
            if(_mm256_movemask_pd(fits)==15){
                const auto a=_mm256_cvtpd_ps(lo),b=_mm256_cvtpd_ps(hi);
                if(_mm_movemask_epi8(_mm_cmpeq_epi32(_mm_castps_si128(a),_mm_castps_si128(b)))==65535){
                    _mm_storeu_ps(gate.data()+i,a);
                    continue;
                }
            }
        }
        swiglu_inplace(gate.subspan(i,4),up.subspan(i,4));
    }
    if(i<gate.size())swiglu_inplace(gate.subspan(i),up.subspan(i));
}
#endif
inline bool finite(std::span<const float> x,[[maybe_unused]] bool simd){
#ifdef STRATO_X86_TARGETS
    if(simd)return finite8(x);
#endif
    for(auto v:x)if(!std::isfinite(v))return false;
    return true;
}
inline void activate(std::span<float> gate,std::span<const float> up,[[maybe_unused]] bool simd){
#ifdef STRATO_X86_TARGETS
    if(simd){gated(gate,up);return;}
#endif
    swiglu_inplace(gate,up);
}
#ifdef STRATO_X86_TARGETS
// Preserve the scalar sum-of-squares order in binary64. Only the independent
// scale/divide operations are vectorized. Four consecutive features per lane group.
__attribute__((target("avx2,no-fma"))) inline std::vector<float> normalize4(
        std::span<const float> x,std::span<const float> weight,double eps){
    if(x.empty()||x.size()%4||x.size()!=weight.size()||!std::isfinite(eps)||eps<=0||
       !finite8(x)||!finite8(weight))throw std::invalid_argument("invalid RMSNorm");
    double sum=0;
    for(float a:x)sum+=static_cast<double>(a)*a;
    const auto denom=_mm256_set1_pd(std::sqrt(sum/static_cast<double>(x.size())+eps));
    const auto limit=_mm256_set1_pd(std::numeric_limits<float>::max());
    std::vector<float> out(x.size());
    for(std::size_t i=0;i<x.size();i+=4){
        const auto a=_mm256_cvtps_pd(_mm_loadu_ps(x.data()+i));
        const auto b=_mm256_cvtps_pd(_mm_loadu_ps(weight.data()+i));
        const auto v=_mm256_div_pd(_mm256_mul_pd(a,b),denom);
        const auto mag=_mm256_andnot_pd(_mm256_set1_pd(-0.0),v);
        if(_mm256_movemask_pd(_mm256_cmp_pd(mag,limit,_CMP_LE_OQ))!=15)
            throw std::overflow_error("RMSNorm output out of range");
        _mm_storeu_ps(out.data()+i,_mm256_cvtpd_ps(v));
    }
    return out;
}
#endif
inline std::vector<float> normalize(std::span<const float> x,
        std::span<const float> weight,double eps,[[maybe_unused]] bool simd){
#ifdef STRATO_X86_TARGETS
    if(simd&&x.size()%4==0)return normalize4(x,weight,eps);
#endif
    return rmsnorm(x,weight,eps);
}
}
