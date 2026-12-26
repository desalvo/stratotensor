// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <bit>
#include <cstddef>
#include <cstdint>
// Shared scalar element decoder for the experimental accelerator kernel.
// Host tests compare every supported layout against the independent CPU
// block decoder. No HIP headers are required for those tests.
#if defined(__HIPCC__) || defined(__CUDACC__)
#define STRATO_HD __host__ __device__
#else
#define STRATO_HD
#endif
namespace strato::hip_quant {
STRATO_HD inline float bits_float(std::uint32_t bits) noexcept {
#if defined(__CUDA_ARCH__)
    return __uint_as_float(bits);
#elif defined(__HIP_DEVICE_COMPILE__)
    return __builtin_bit_cast(float,bits);
#else
    return std::bit_cast<float>(bits);
#endif
}
STRATO_HD inline std::uint32_t word(const std::uint8_t* b) noexcept {
    return std::uint32_t(b[0])|(std::uint32_t(b[1])<<8)|
           (std::uint32_t(b[2])<<16)|(std::uint32_t(b[3])<<24);
}
STRATO_HD inline float half(const std::uint8_t* b) noexcept {
    const auto h=std::uint32_t(b[0])|(std::uint32_t(b[1])<<8);
#if defined(__HIP_DEVICE_COMPILE__) && defined(__gfx1151__)
    // Native binary16 conversion for packed scales. Keep FP32 weights and FP64 sums.
    return static_cast<float>(__builtin_bit_cast(_Float16,static_cast<std::uint16_t>(h)));
#else
    const auto exp=(h>>10)&31u,sign=(h&0x8000u)<<16;
    auto frac=h&1023u;
    if(exp==31)return bits_float(sign|0x7f800000u|(frac?0x00400000u:0u));
    if(exp)return bits_float(sign|((exp+112u)<<23)|(frac<<13));
    if(!frac)return bits_float(sign);
    // Normalize binary16 subnormal without device-library rounding behavior.
    std::uint32_t binary32_exp=113;
    while(!(frac&1024u)){frac<<=1;--binary32_exp;}
    return bits_float(sign|(binary32_exp<<23)|((frac&1023u)<<13));
#endif
}
STRATO_HD inline int signed_byte(std::uint8_t v) noexcept {
    return v<128?static_cast<int>(v):static_cast<int>(v)-256;
}
// Preconditions: type/layout/index checked by the host; b points at a full
// validated block and i is strictly less than that layout's width.
STRATO_HD inline float value(std::uint32_t type,const std::uint8_t* b,std::size_t i) noexcept {
    switch(type){
        case 0:return bits_float(word(b));
        case 1:return half(b);
        case 30:return bits_float((std::uint32_t(b[0])|(std::uint32_t(b[1])<<8))<<16);
        case 2:{
            const auto code=i<16?b[2+i]&15u:b[2+i-16]>>4;
            return half(b)*static_cast<float>(static_cast<int>(code)-8);
        }
        case 3:case 6:case 7:{
            const bool affine=type!=6;
            const auto start=affine?4u:2u;
            const auto high=type==3?0u:word(b+start);
            const auto* q=b+start+(type==3?0u:4u);
            const auto p=q[i%16];
            const auto low=i<16?p&15u:p>>4;
            const auto code=low|(((high>>i)&1u)<<4);
            return half(b)*static_cast<float>(static_cast<int>(code)-(affine?0:16))+(affine?half(b+2):0.0f);
        }
        case 8:return half(b)*static_cast<float>(signed_byte(b[2+i]));
        case 12:case 13:{
            const auto g=i/32,lane=i%32;
            const auto* scales=b+4;const auto* q=b+(type==13?48:16);
            const auto scale=g<4?scales[g]&63u:(scales[g+4]&15u)|((scales[g-4]>>6)<<4);
            const auto offset=g<4?scales[g+4]&63u:(scales[g+4]>>4)|((scales[g]>>6)<<4);
            const float ds=half(b)*static_cast<float>(scale),dm=half(b+2)*static_cast<float>(offset);
            const auto p=q[(g/2)*32+lane];
            const auto low=g%2?p>>4:p&15u;
            const auto code=low|(type==13?((b[16+lane]>>g)&1u)<<4:0u);
            return ds*static_cast<float>(code)-dm;
        }
        case 14:{
            const auto h=i/128,j=i%128,g=j/32,lane=j%32;
            const auto low=b[h*64+(g%2)*32+lane];
            const auto code=(g<2?low&15u:low>>4)|(((b[128+h*32+lane]>>(2*g))&3u)<<4);
            return half(b+208)*static_cast<float>(signed_byte(b[192+i/16]))*static_cast<float>(static_cast<int>(code)-32);
        }
        default:return bits_float(0x7fc00000u); // unreachable, fail numerical validation
    }
}

template<unsigned Type>
STRATO_HD constexpr unsigned k_bytes() noexcept {
    static_assert(Type==12 || Type==13 || Type==14);
    return Type==12 ? 144u : Type==13 ? 176u : 210u;
}

// Each lane of the 128-thread path consumes i and i+128. In Q4_K and
// Q5_K the upper pair of scale bits in the first two metadata bytes
// belongs to the second weight. Load these bytes and both deltas once.
template<unsigned Type>
STRATO_HD inline void lane2(const std::uint8_t* b,unsigned i,float& first,float& second) noexcept {
    static_assert(Type==12 || Type==13 || Type==14);
    if constexpr(Type==14){
        first=value(Type,b,i);
        second=value(Type,b,i+128);
    }else{
        const unsigned g=i/32,lane=i%32,shift=(g%2)*4;
        const unsigned scale=b[4+g],offset=b[8+g],extra=b[12+g];
        const unsigned high=Type==13?b[16+lane]>>g:0u;
        const auto* low=b+(Type==13?48:16)+(g/2)*32+lane;
        const unsigned a=((low[0]>>shift)&15u)|((high&1u)<<4);
        const unsigned c=((low[64]>>shift)&15u)|(high&16u);
        const float d=half(b),m=half(b+2);
        first=(d*float(scale&63u))*float(a)-m*float(offset&63u);
        second=(d*float((extra&15u)|((scale>>6)<<4)))*float(c)-
               m*float((extra>>4)|((offset>>6)<<4));
    }
}

// Decode the eight columns owned by one wave32 lane from one K block.
// Q4_K has four packed bytes per lane. Q5_K adds a single byte containing
// the fifth bits of all eight values. Q6_K has four low and two high.
// Reuse each byte and block multiplier without expanding resident weights.
template<unsigned Type>
STRATO_HD inline void lane8(const std::uint8_t* b,unsigned lane,float (&out)[8]) noexcept {
    static_assert(Type==12||Type==13||Type==14);
    if constexpr(Type!=14){
        const float d=half(b),m=half(b+2);
        const auto* scales=b+4;
        constexpr unsigned low_offset=Type==13?48:16;
        const unsigned high=Type==13?b[16+lane]:0u;
        for(unsigned j=0;j<4;++j){
            const unsigned packed=b[low_offset+32*j+lane];
            for(unsigned k=0;k<2;++k){
                const unsigned group=2*j+k;
                const unsigned scale=group<4?scales[group]&63u:
                    (scales[group+4]&15u)|((scales[group-4]>>6)<<4);
                const unsigned offset=group<4?scales[group+4]&63u:
                    (scales[group+4]>>4)|((scales[group]>>6)<<4);
                const float code=static_cast<float>(((packed>>(4*k))&15u)|(((high>>group)&1u)<<4));
                out[group]=(d*static_cast<float>(scale))*code-m*static_cast<float>(offset);
            }
        }
    }else{
        const float d=half(b+208);
        for(unsigned h=0;h<2;++h){
            const unsigned high=b[128+32*h+lane];
            for(unsigned j=0;j<2;++j){
                const unsigned low=b[64*h+32*j+lane];
                for(unsigned k=0;k<2;++k){
                    const unsigned g=j+2*k,group=4*h+g;
                    const unsigned code=((low>>(4*k))&15u)|(((high>>(2*g))&3u)<<4);
                    const int scale=signed_byte(b[192+group*2+lane/16]);
                    out[group]=(d*static_cast<float>(scale))*static_cast<float>(static_cast<int>(code)-32);
                }
            }
        }
    }
}
}
#undef STRATO_HD
