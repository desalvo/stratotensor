// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "hip_quant.hpp"
#include <cmath>

#if defined(__HIPCC__)
#define STRATO_PIPE_FN __host__ __device__ inline
#else
#define STRATO_PIPE_FN inline
#endif
namespace strato::hip_pipeline {
// Single-token wave32 reduction. Alternate two decoded blocks per lane.
// Decode the next block before consuming the current one. The final block
// never reads padding or touches a different row, including odd widths.
STRATO_PIPE_FN void consume(double (&s)[4], const float (&w)[8],
                            const float* x, unsigned lane) {
    for(unsigned i=0;i<8;++i)
        s[i%4] = ::fma(double(w[i]),double(x[32*i+lane]),s[i%4]);
}
template<unsigned Type>
STRATO_PIPE_FN double partial(const std::uint8_t* src,const float* x,unsigned cols,unsigned lane) {
    constexpr unsigned bytes=Type==12?144:210;
    double sums[4]{};
    float a[8],b[8];
    hip_quant::lane8<Type>(src,lane,a);
    for(unsigned base=0;;base+=512){
        if(base+256==cols){
            consume(sums,a,x+base,lane);
            break;
        }
        src+=bytes;
        hip_quant::lane8<Type>(src,lane,b);
        consume(sums,a,x+base,lane);
        if(base+512==cols){
            consume(sums,b,x+base+256,lane);
            break;
        }
        src+=bytes;
        hip_quant::lane8<Type>(src,lane,a);
        consume(sums,b,x+base+256,lane);
    }
    return (sums[0]+sums[2])+(sums[1]+sums[3]);
}
// One wave per FFN row. Reuse an unpacked K block for up to eight
// prompt positions. Four accumulators retain the 128-lane reduction tree.
constexpr unsigned tile_width=8;
template<unsigned Type>
STRATO_PIPE_FN void tile_partial(const std::uint8_t* src,const float* x,unsigned cols,
                                unsigned lane,unsigned count,double (&out)[tile_width]){
    static_assert(Type==12||Type==14);
    constexpr unsigned bytes=Type==12?144:210;
    double sums[4][tile_width]{};
    for(unsigned base=0;base<cols;base+=256,src+=bytes){
        float weights[8];
        hip_quant::lane8<Type>(src,lane,weights);
#ifdef __HIPCC__
#pragma unroll
#endif
        for(unsigned g=0;g<8;++g){
#ifdef __HIPCC__
#pragma unroll
#endif
            for(unsigned t=0;t<tile_width;++t)if(t<count)
                sums[g%4][t]=::fma(double(weights[g]),double(x[t*cols+base+32*g+lane]),sums[g%4][t]);
        }
    }
    for(unsigned t=0;t<tile_width;++t)
        out[t]=(sums[0][t]+sums[2][t])+(sums[1][t]+sums[3][t]);
}
// Use disjoint regions of the existing mapped output buffer. Avoid new
// allocations that would reduce the capacity for resident model weights.
inline bool tile_fits(std::size_t n,std::size_t width,std::size_t capacity,
                      std::size_t hidden,std::size_t rows)noexcept{
    return n>=2 && n<=width && hidden<=capacity && rows<=capacity-hidden;
}
STRATO_PIPE_FN float activation(float gate,float up) {
    const double g=gate;
    const double z=::exp(-::fabs(g));
    return static_cast<float>(g*((g>=0?1.:z)/(1.+z))*double(up));
}
}
#undef STRATO_PIPE_FN
