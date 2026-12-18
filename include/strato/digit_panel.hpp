// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_columns.hpp"
#include "strato/packed_ops.hpp"
#include <cstring>

namespace strato {
// Compile eight or sixteen output rows into lane-major groups of four input features.
// Keep the original integer codebook (including affine zero offsets).
// A panel is an optional additional view, never serialized or shared by users.
class DigitPanel {
    std::size_t rows_,cols_,width_,groups_;
    std::size_t stride_,lanes_;
    int bits_,zero_;
    std::vector<std::uint8_t> codes_;
    std::vector<float> scales_,offsets_;
    struct Digits {
        std::int8_t high[32]{},low[32]{};
        float step=0,sum=0;
        int correction=0;
    };
    // A scratch object has one owner and binds to one immutable input.
    // Reuse is private to the plan and limited to sibling projections.
    friend class PackedPlan;
    struct Prepared {
        std::vector<Digits> digits;
        std::size_t width=0;
        bool words=false;
    };
#ifdef STRATO_X86_TARGETS
    __attribute__((target("avx2,no-fma"))) static __m128i quant4(const float* x,__m256d inv){
        const auto v=_mm256_cvtps_pd(_mm_loadu_ps(x));
        const auto bias=_mm256_or_pd(_mm256_set1_pd(0.5),_mm256_and_pd(v,_mm256_set1_pd(-0.0)));
        return _mm256_cvttpd_epi32(_mm256_add_pd(_mm256_mul_pd(v,inv),bias));
    }
    template<bool fine>
    __attribute__((target("avx2,no-fma"))) static void encode_block(
            const float* x,std::size_t width,Digits& a,double factor,bool words){
        // Keep the scalar multiply and rounding in binary64. For each
        // eight-value half, packs_epi32 must join consecutive features.
        const auto inv=_mm256_set1_pd(factor);
        auto sums=_mm256_setzero_si256();
        for(std::size_t j=0;j<width;j+=16){
            const auto v0=_mm_packs_epi32(quant4(x+j,inv),quant4(x+j+4,inv));
            const auto v1=_mm_packs_epi32(quant4(x+j+8,inv),quant4(x+j+12,inv));
            const auto v=_mm256_set_m128i(v1,v0);
            sums=_mm256_add_epi32(sums,_mm256_madd_epi16(v,_mm256_set1_epi16(1)));
            if constexpr(fine){
                if(words){
                    // Even and odd pairs in the Q4 and Q8 lane layouts.
                    const auto perm=_mm256_setr_epi8(0,1,4,5,8,9,12,13,2,3,6,7,10,11,14,15,
                                                      0,1,4,5,8,9,12,13,2,3,6,7,10,11,14,15);
                    const auto planes=_mm256_permute4x64_epi64(_mm256_shuffle_epi8(v,perm),0xd8);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(a.high+j),_mm256_castsi256_si128(planes));
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(a.low+j),_mm256_extracti128_si256(planes,1));
                    continue;
                }
                // For n=abs(v)+127 <= 32385, floor(n/254) equals
                // (n*33027)>>23. The reciprocal error is below 1/254.
                const auto n=_mm256_add_epi16(_mm256_abs_epi16(v),_mm256_set1_epi16(127));
                const auto quotient=_mm256_srli_epi16(_mm256_mulhi_epu16(n,_mm256_set1_epi16(-32509)),7);
                const auto high=_mm256_sign_epi16(quotient,v);
                const auto low=_mm256_sub_epi16(v,_mm256_mullo_epi16(high,_mm256_set1_epi16(254)));
                _mm_storeu_si128(reinterpret_cast<__m128i*>(a.high+j),
                    _mm_packs_epi16(_mm256_castsi256_si128(high),_mm256_extracti128_si256(high,1)));
                _mm_storeu_si128(reinterpret_cast<__m128i*>(a.low+j),
                    _mm_packs_epi16(_mm256_castsi256_si128(low),_mm256_extracti128_si256(low,1)));
            }else _mm_storeu_si128(reinterpret_cast<__m128i*>(a.high+j),_mm_packs_epi16(v0,v1));
        }
        auto sum=_mm_add_epi32(_mm256_castsi256_si128(sums),_mm256_extracti128_si256(sums,1));
        sum=_mm_add_epi32(sum,_mm_srli_si128(sum,8));
        a.correction=_mm_cvtsi128_si32(_mm_add_epi32(sum,_mm_srli_si128(sum,4)));
    }
#endif
    template<bool fine> static Digits encode(const float* x,std::size_t width,[[maybe_unused]] bool simd,[[maybe_unused]] bool words){
        Digits a;
        float peak=0;
        for(std::size_t i=0;i<width;++i){
            peak=std::max(peak,std::abs(x[i]));
            a.sum+=x[i];
        }
        if(!peak)return a;
        // Balanced radix 254. Each digit stays in [-127,127], even at a tie.
        constexpr int base=fine?254:1;
        a.step=peak/(127*base);
        const double inv=(127*base)/double(peak);
        if(!a.step||!std::isfinite(a.sum))throw std::overflow_error("digit scale");
#ifdef STRATO_X86_TARGETS
        if(simd){encode_block<fine>(x,width,a,inv,words);return a;}
#endif
        for(std::size_t i=0;i<width;++i){
            const int v=static_cast<int>(x[i]*inv+(x[i]<0?-0.5:0.5));
            const int h=(v+(v<0?-(base/2):base/2))/base;
            a.correction+=v;
            a.high[i]=static_cast<std::int8_t>(h);
            if constexpr(fine)a.low[i]=static_cast<std::int8_t>(v-base*h);
        }
        return a;
    }
    void pack(const PackedMatrix& m,std::size_t row,std::size_t col,std::size_t group){
        auto type=m.ggml_type();
        auto l=ggml_layout(type);
        const auto* b=m.payload().data()+((row*cols_+col)/l.width)*l.bytes;
        auto lane=row%lanes_;
        auto dst=group*lanes_+lane;
        auto* codes=codes_.data()+group*lanes_*stride_+lane*4;
        auto put=[&](std::size_t i,int value){
            if(bits_<8){
                const int code=value+zero_;
                codes[(i/8)*lanes_*4+i%4]|=static_cast<std::uint8_t>((code&15)<<((i%8/4)*4));
                // One plane contains the high bits of all rows in a tile.
                if(bits_>4)codes[width_*(lanes_/2)+i%4]|=static_cast<std::uint8_t>(
                    (code>>4)<<((i/4)*(bits_-4)));
            }else codes[(i/4)*lanes_*4+i%4]=static_cast<std::uint8_t>(value);
        };
        if(type==2||type==8){
            scales_[dst]=ggml_half(b);
            for(std::size_t i=0;i<32;++i){
                const int code=type==8?signed_byte(b[2+i]):int((b[2+i%16]>>(i<16?0:4))&15)-8;
                put(i,code);
            }
        }else if(type==3||type==6||type==7){
            const auto* src=b+(type==6?2:4);
            auto upper=type==3?0u:ggml_word(src);
            auto* q=src+(type==3?0:4);
            scales_[dst]=ggml_half(b);
            if(type!=6)offsets_[dst]=ggml_half(b+2);
            for(std::size_t i=0;i<32;++i){
                int code=(q[i%16]>>(i<16?0:4))&15;
                code+=16*int((upper>>i)&1);
                put(i,code-(type==6?16:0));
            }
        }else if(type==14){
            auto begin=col%256;
            scales_[dst]=ggml_half(b+208)*static_cast<float>(signed_byte(b[192+begin/16]));
            for(auto i=begin;i<begin+16;++i){
                auto h=i/128,g=i%128/32,j=i%32;
                int low=(b[h*64+(g%2)*32+j]>>(g<2?0:4))&15;
                int hi=(b[128+h*32+j]>>(2*g))&3;
                put(i-begin,low+16*hi-32);
            }
        }else{
            auto g=col%256/32;
            const auto* s=b+4;
            int d=g<4?s[g]&63:(s[g+4]&15)|((s[g-4]>>6)<<4);
            int z=g<4?s[g+4]&63:(s[g+4]>>4)|((s[g]>>6)<<4);
            scales_[dst]=ggml_half(b)*static_cast<float>(d);
            offsets_[dst]=-ggml_half(b+2)*static_cast<float>(z);
            const auto* q=b+(type==13?48:16)+(g/2)*32;
            for(std::size_t i=0;i<32;++i){
                int code=(q[i]>>(4*(g%2)))&15;
                if(type==13)code+=16*((b[16+i]>>g)&1);
                put(i,code);
            }
        }
    }
#ifdef STRATO_X86_TARGETS
    __attribute__((target("avx2,no-fma"))) static __m256i partial(
            __m256i mag,__m256i signs,const std::int8_t* src){
        int value;
        std::memcpy(&value,src,4);
        const auto x=_mm256_sign_epi8(_mm256_set1_epi32(value),signs);
        // abs(-128) is 128 as an unsigned byte. No pair can saturate:
        // 2 * 128 * 127 = 32512. Widen before accumulating across groups.
        return _mm256_madd_epi16(_mm256_maddubs_epi16(mag,x),_mm256_set1_epi16(1));
    }
    // Two groups of four adjacent features per 32-byte load. With unsigned
    // nibbles, each int16 lane can safely sum 16 products (<= 30,480).
    __attribute__((target("avx2,no-fma"))) static __m256i pair4(
            __m256i lo,__m256i hi,const std::int8_t* src){
        int x,y;
        std::memcpy(&x,src,4);
        std::memcpy(&y,src+4,4);
        return _mm256_add_epi16(_mm256_maddubs_epi16(lo,_mm256_set1_epi32(x)),
                               _mm256_maddubs_epi16(hi,_mm256_set1_epi32(y)));
    }
    template<bool fine,std::size_t N>
    __attribute__((target("avx2,no-fma"))) void sweep4(
            const Digits* input,Columns& out,std::size_t first,std::size_t last)const{
        auto mask=_mm256_set1_epi8(15);
        auto ones=_mm256_set1_epi16(1);
        for(auto tile=first;tile<last;++tile){
            __m256 accum[N]{};
            for(std::size_t g=0;g<groups_;++g){
                auto index=tile*groups_+g;
                const auto* w=codes_.data()+index*128;
                __m256i high[N]{},low[N]{};
                for(std::size_t i=0;i<32;i+=8){
                    auto both=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+4*i));
                    auto lo=_mm256_and_si256(both,mask);
                    auto hi=_mm256_and_si256(_mm256_srli_epi16(both,4),mask);
                    for(std::size_t t=0;t<N;++t){
                        const auto& a=input[g*N+t];
                        high[t]=_mm256_add_epi16(high[t],pair4(lo,hi,a.high+i));
                        if constexpr(fine)low[t]=_mm256_add_epi16(low[t],pair4(lo,hi,a.low+i));
                    }
                }
                auto scale=_mm256_loadu_ps(scales_.data()+index*8);
                for(std::size_t t=0;t<N;++t){
                    const auto& a=input[g*N+t];
                    auto dot=_mm256_madd_epi16(high[t],ones);
                    if constexpr(fine)dot=_mm256_add_epi32(_mm256_madd_epi16(low[t],ones),
                        _mm256_mullo_epi32(dot,_mm256_set1_epi32(254)));
                    if(zero_)dot=_mm256_sub_epi32(dot,_mm256_set1_epi32(8*a.correction));
                    auto v=_mm256_mul_ps(_mm256_cvtepi32_ps(dot),_mm256_set1_ps(a.step));
                    accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(scale,v));
                    if(!offsets_.empty())accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(
                        _mm256_loadu_ps(offsets_.data()+index*8),_mm256_set1_ps(a.sum)));
                }
            }
            for(std::size_t t=0;t<N;++t)_mm256_storeu_ps(out[t].data()+8*tile,accum[t]);
        }
    }
    // Q5 packs 32 features per group and Q6 packs 16. The same final
    // 32-byte vector holds 8 single-bit or 4 two-bit planes. Place the
    // selected bits above each nibble, masking spill between adjacent bytes.
    template<int bits,int slot>
    __attribute__((target("avx2,no-fma"))) static __m256i extend(__m256i nib,__m256i top){
        constexpr int shift=4-slot*(bits-4);
        if constexpr(shift>0)top=_mm256_slli_epi16(top,shift);
        if constexpr(shift<0)top=_mm256_srli_epi16(top,-shift);
        return _mm256_or_si256(_mm256_and_si256(nib,_mm256_set1_epi8(15)),
            _mm256_and_si256(top,_mm256_set1_epi8(bits==5?16:48)));
    }
    template<int bits,int half,bool fine,std::size_t N>
    __attribute__((target("avx2,no-fma"))) static void half_dot(
            const std::uint8_t* w,__m256i top,const Digits* input,
            __m256i (&high)[N],__m256i (&low)[N]){
        constexpr int offset=half*(bits==5?16:8);
        const auto pair=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+offset*4));
        const auto a=extend<bits,offset/4>(pair,top);
        const auto b=extend<bits,offset/4+1>(_mm256_srli_epi16(pair,4),top);
        __m256i c{},d{};
        if constexpr(bits==5){
            const auto next=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+offset*4+32));
            c=extend<5,offset/4+2>(next,top);
            d=extend<5,offset/4+3>(_mm256_srli_epi16(next,4),top);
        }
        // Widen at half-group boundaries. Bounds per signed int16 lane
        // are 8*31*127 = 31496 and 4*63*127 = 32004.
        for(std::size_t t=0;t<N;++t){
            const auto* x=input[t].high+offset;
            auto h=pair4(a,b,x);
            if constexpr(bits==5)h=_mm256_add_epi16(h,pair4(c,d,x+8));
            high[t]=_mm256_add_epi32(high[t],_mm256_madd_epi16(h,_mm256_set1_epi16(1)));
            if constexpr(fine){
                const auto* y=input[t].low+offset;
                auto l=pair4(a,b,y);
                if constexpr(bits==5)l=_mm256_add_epi16(l,pair4(c,d,y+8));
                low[t]=_mm256_add_epi32(low[t],_mm256_madd_epi16(l,_mm256_set1_epi16(1)));
            }
        }
    }
    template<int bits,bool fine,std::size_t N>
    __attribute__((target("avx2,no-fma"))) void sweep(
            const Digits* input,Columns& out,std::size_t first,std::size_t last)const{
        for(auto tile=first;tile<last;++tile){
            __m256 accum[N]{};
            for(std::size_t g=0;g<groups_;++g){
                auto index=tile*groups_+g;
                constexpr std::size_t stride=bits==5?160:bits==6?96:256;
                const auto* w=codes_.data()+index*stride;
                __m256i high[N]{},low[N]{};
                if constexpr(bits<8){
                    auto top=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+stride-32));
                    half_dot<bits,0,fine,N>(w,top,input+g*N,high,low);
                    half_dot<bits,1,fine,N>(w,top,input+g*N,high,low);
                }else for(std::size_t i=0;i<32;i+=4){
                    auto signs=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+8*i));
                    auto mag=_mm256_abs_epi8(signs);
                    for(std::size_t t=0;t<N;++t){
                        const auto& a=input[g*N+t];
                        high[t]=_mm256_add_epi32(high[t],partial(mag,signs,a.high+i));
                        if constexpr(fine)low[t]=_mm256_add_epi32(low[t],partial(mag,signs,a.low+i));
                    }
                }
                auto scale=_mm256_loadu_ps(scales_.data()+index*8);
                for(std::size_t t=0;t<N;++t){
                    const auto& a=input[g*N+t];
                    auto dot=high[t];
                    if constexpr(fine)dot=_mm256_add_epi32(low[t],_mm256_mullo_epi32(dot,_mm256_set1_epi32(254)));
                    if constexpr(bits<8)dot=_mm256_sub_epi32(dot,_mm256_set1_epi32(zero_*a.correction));
                    auto v=_mm256_mul_ps(_mm256_cvtepi32_ps(dot),_mm256_set1_ps(a.step));
                    accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(scale,v));
                    if(!offsets_.empty())accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(
                        _mm256_loadu_ps(offsets_.data()+index*8),_mm256_set1_ps(a.sum)));
                }
            }
            for(std::size_t t=0;t<N;++t)_mm256_storeu_ps(out[t].data()+8*tile,accum[t]);
        }
    }
    // AVX2: four stored Q4 or Q8 codes and four signed word activations
    // per output lane. The largest signed sum is 32 * 128 * 32258.
    // Keep scale/offset order identical to the digit reference.
    template<int bits,std::size_t N>
    __attribute__((target("avx2,no-fma"))) void word_dot(
            const Digits* input,Columns& out,std::size_t first,std::size_t last)const{
        for(auto tile=first;tile<last;++tile){
            __m256 accum[N]{};
            for(std::size_t g=0;g<groups_;++g){
                const auto index=tile*groups_+g;
                static_assert(bits==4||bits==8);
                const auto* w=codes_.data()+index*(32*bits);
                const auto* src=input+g*N;
                __m256i sums[N]{};
                for(int i=0;i<32;i+=4){
                    __m256i even,odd;
                    if constexpr(bits==8){
                        auto q=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+i*8));
                        even=_mm256_srai_epi16(_mm256_slli_epi16(q,8),8);
                        odd=_mm256_srai_epi16(q,8);
                    }else{
                        // Each nibble plane holds four features per row.
                        auto q=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w+(i/8)*32));
                        if(i%8)q=_mm256_srli_epi16(q,4);
                        const auto mask=_mm256_set1_epi16(15);
                        even=_mm256_and_si256(q,mask);
                        odd=_mm256_and_si256(_mm256_srli_epi16(q,8),mask);
                    }
                    for(std::size_t t=0;t<N;++t){
                        int a,b;
                        std::memcpy(&a,src[t].high+i,4);
                        std::memcpy(&b,src[t].low+i,4);
                        auto u=_mm256_madd_epi16(even,_mm256_set1_epi32(a));
                        auto v=_mm256_madd_epi16(odd,_mm256_set1_epi32(b));
                        sums[t]=_mm256_add_epi32(sums[t],_mm256_add_epi32(u,v));
                    }
                }
                auto scale=_mm256_loadu_ps(scales_.data()+8*index);
                for(std::size_t t=0;t<N;++t){
                    if constexpr(bits!=8)sums[t]=_mm256_sub_epi32(sums[t],_mm256_set1_epi32(zero_*src[t].correction));
                    auto v=_mm256_mul_ps(_mm256_cvtepi32_ps(sums[t]),_mm256_set1_ps(src[t].step));
                    accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(scale,v));
                    if constexpr(bits==4)if(!offsets_.empty())accum[t]=_mm256_add_ps(accum[t],_mm256_mul_ps(
                        _mm256_loadu_ps(offsets_.data()+index*8),_mm256_set1_ps(src[t].sum)));
                }
            }
            for(std::size_t t=0;t<N;++t)_mm256_storeu_ps(out[t].data()+8*tile,accum[t]);
        }
    }
    // One four-byte activation word is common to the sixteen output
    // lanes. Use the memory broadcast form to avoid a temporary ZMM
    // register for every dot product of a multi-position panel.
    __attribute__((target("avx512f,avx512bw,avx512vnni")))
    static inline __m512i dot_word(__m512i sum,__m512i code,const std::int8_t* src){
#if defined(__x86_64__) && defined(__linux__) && (defined(__GNUC__) || defined(__clang__))
        using Bytes=unsigned char[4];
        const auto& bytes=*reinterpret_cast<const Bytes*>(src);
        __asm__("vpdpbusd {%2%{1to16%}, %1, %0|%0, %1, %2%{1to16%}}"
                : "+v"(sum) : "v"(code), "m"(bytes));
        return sum;
#else
        int word;
        std::memcpy(&word,src,4);
        return _mm512_dpbusd_epi32(sum,code,_mm512_set1_epi32(word));
#endif
    }
    // Each lane owns one output row. Unsigned codes multiply signed
    // activation bytes. Subtract the group zero point once, after merging
    // both digits. Even 32 * 255 * 32258 fits in a signed 32-bit lane.
    template<int bits,bool fine,std::size_t N>
    __attribute__((target("avx512f,avx512bw,avx512vnni")))
#ifndef __clang__
    __attribute__((optimize("fp-contract=off")))
#endif
    void wide_dot(const Digits* input,Columns& out,std::size_t first,std::size_t last)const{
#ifdef __clang__
#pragma clang fp contract(off)
#endif
        constexpr int chunks=bits==6?4:8;
        constexpr int stride=bits==8?512:bits==6?192:bits==5?320:256;
        for(auto tile=first;tile<last;++tile){
            __m512 accum[N]{};
            for(std::size_t g=0;g<groups_;++g){
                const auto index=tile*groups_+g;
                const auto* w=codes_.data()+index*stride;
                const auto* src=input+g*N;
                __m512i high[N]{},low[N]{};
                __m512i top{};
                if constexpr(bits==5||bits==6)top=_mm512_loadu_si512(w+stride-64);
                for(int i=0;i<chunks;++i){
                    __m512i code;
                    if constexpr(bits==8){
                        code=_mm512_xor_si512(_mm512_loadu_si512(w+i*64),_mm512_set1_epi8(-128));
                    }else{
                        code=_mm512_loadu_si512(w+(i/2)*64);
                        if(i%2)code=_mm512_srli_epi16(code,4);
                        code=_mm512_and_si512(code,_mm512_set1_epi8(15));
                        if constexpr(bits>4){
                            const auto plane=_mm512_and_si512(top,_mm512_set1_epi8(bits==5?1:3));
                            code=_mm512_or_si512(code,_mm512_slli_epi16(plane,4));
                            // Mask each byte after shifting to discard any spill.
                            top=_mm512_srli_epi16(top,bits-4);
                        }
                    }
                    for(std::size_t t=0;t<N;++t){
                        high[t]=dot_word(high[t],code,src[t].high+4*i);
                        if constexpr(fine)low[t]=dot_word(low[t],code,src[t].low+4*i);
                    }
                }
                const auto scale=_mm512_loadu_ps(scales_.data()+16*index);
                for(std::size_t t=0;t<N;++t){
                    auto dot=high[t];
                    if constexpr(fine)dot=_mm512_add_epi32(low[t],_mm512_mullo_epi32(dot,_mm512_set1_epi32(254)));
                    dot=_mm512_sub_epi32(dot,_mm512_set1_epi32((bits==8?128:zero_)*src[t].correction));
                    auto v=_mm512_mul_ps(_mm512_maskz_cvtepi32_ps(0xffff,dot),_mm512_set1_ps(src[t].step));
                    accum[t]=_mm512_add_ps(accum[t],_mm512_mul_ps(scale,v));
                    if(!offsets_.empty())accum[t]=_mm512_add_ps(accum[t],_mm512_mul_ps(
                        _mm512_loadu_ps(offsets_.data()+16*index),_mm512_set1_ps(src[t].sum)));
                }
            }
            for(std::size_t t=0;t<N;++t)_mm512_storeu_ps(out[t].data()+16*tile,accum[t]);
        }
    }
#endif
    // The portable eight-lane layout stores groups of four adjacent features.
    // Decode one row once per group, then reuse it across independent columns.
    // No float reduction is reassociated. Even 32 * 128 * 32258 fits in int32.
    template<int bits,bool fine>
    void portable(const Digits* input,Columns& out,std::size_t first,std::size_t last)const{
        constexpr std::size_t width=bits==6?16:32;
        constexpr std::size_t stride=width*bits/8;
        const auto count=out.size();
        for(auto r=first*8;r<last*8;++r){
            for(std::size_t g=0;g<groups_;++g){
                const auto index=(r/8)*groups_+g;
                const auto dst=index*8+r%8;
                const auto* w=codes_.data()+index*8*stride+r%8*4;
                // Extract four codes together. The repeated byte masks work
                // in either byte order and memcpy permits unaligned loads.
                std::int16_t decoded[width];
                std::uint32_t upper=0;
                if constexpr(bits==5||bits==6)std::memcpy(&upper,w+width*4,4);
                for(std::size_t part=0;part<width/4;++part){
                    std::uint32_t word;
                    std::memcpy(&word,w+(bits==8?part:part/2)*32,4);
                    if constexpr(bits!=8){
                        word=(word>>((part%2)*4))&0x0f0f0f0fu;
                        if constexpr(bits>4){
                            constexpr auto mask=bits==5?0x01010101u:0x03030303u;
                            word|=((upper>>(part*(bits-4)))&mask)<<4;
                        }
                    }
                    std::uint8_t four[4];
                    std::memcpy(four,&word,4);
                    for(std::size_t j=0;j<4;++j)
                        decoded[part*4+j]=static_cast<std::int16_t>(
                            bits==8?signed_byte(four[j]):int(four[j])-zero_);
                }
                for(std::size_t t=0;t<count;++t){
                    const auto& a=input[g*count+t];
                    int dot=0;
                    for(std::size_t i=0;i<width;++i){
                        const auto x=static_cast<std::int16_t>(fine?254*a.high[i]+a.low[i]:a.high[i]);
                        dot+=decoded[i]*x;
                    }
                    out[t][r]+=scales_[dst]*(static_cast<float>(dot)*a.step);
                    if(!offsets_.empty())out[t][r]+=offsets_[dst]*a.sum;
                }
            }
        }
    }
    template<bool fine,std::size_t N>
    Columns run(const Columns& x,RowTeam& team,bool simd,Prepared& scratch)const{
        auto& input=scratch.digits;
        const bool words=fine&&simd&&lanes_==8&&(bits_==8||(bits_==4&&N>=4));
#ifndef STRATO_X86_TARGETS
        if(words)throw std::invalid_argument("AVX2 unavailable");
#endif
        if(scratch.words!=words||scratch.width!=width_||input.size()!=groups_*N){
            input.resize(groups_*N);
            for(std::size_t g=0;g<groups_;++g)for(std::size_t t=0;t<N;++t)
                input[g*N+t]=encode<fine>(x[t].data()+g*width_,width_,simd,words);
            scratch.words=words;
            scratch.width=width_;
        }
        auto tiles=scales_.size()/(groups_*lanes_);
        Columns out(N,std::vector<float>(tiles*lanes_));
        team.rows(tiles,cols_*lanes_,[&](std::size_t first,std::size_t last){
#ifdef STRATO_X86_TARGETS
            if(simd&&lanes_==16){
                if(bits_==4)wide_dot<4,fine,N>(input.data(),out,first,last);
                else if(bits_==5)wide_dot<5,fine,N>(input.data(),out,first,last);
                else if(bits_==6)wide_dot<6,fine,N>(input.data(),out,first,last);
                else wide_dot<8,fine,N>(input.data(),out,first,last);
                return;
            }
            if(words){
                if constexpr(N>=4){
                    if(bits_==4){word_dot<4,N>(input.data(),out,first,last);return;}
                }
                word_dot<8,N>(input.data(),out,first,last);return;
            }
            if(simd&&bits_==4){sweep4<fine,N>(input.data(),out,first,last);return;}
            if(simd&&bits_==5){sweep<5,fine,N>(input.data(),out,first,last);return;}
            if(simd&&bits_==6){sweep<6,fine,N>(input.data(),out,first,last);return;}
            if(simd){sweep<8,fine,N>(input.data(),out,first,last);return;}
#else
            (void)simd;
#endif
            if(lanes_==8){
                if(bits_==4)portable<4,fine>(input.data(),out,first,last);
                else if(bits_==5)portable<5,fine>(input.data(),out,first,last);
                else if(bits_==6)portable<6,fine>(input.data(),out,first,last);
                else portable<8,fine>(input.data(),out,first,last);
                return;
            }
            for(auto r=first*lanes_;r<last*lanes_;++r){
                for(std::size_t g=0;g<groups_;++g){
                    auto index=(r/lanes_)*groups_+g;
                    auto dst=index*lanes_+r%lanes_;
                    auto* w=codes_.data()+index*lanes_*stride_+r%lanes_*4;
                    for(std::size_t t=0;t<N;++t){
                        const auto& a=input[g*N+t];
                        int dot=0;
                        for(std::size_t i=0;i<width_;++i){
                            int code;
                            if(bits_==8)code=signed_byte(w[(i/4)*lanes_*4+i%4]);
                            else{
                                code=(w[(i/8)*lanes_*4+i%4]>>((i%8/4)*4))&15;
                                if(bits_>4)code+=16*((w[width_*(lanes_/2)+i%4]>>((i/4)*(bits_-4)))&(bits_==5?1:3));
                                code-=zero_;
                            }
                            dot+=code*(fine?254*a.high[i]+a.low[i]:a.high[i]);
                        }
                        out[t][r]+=scales_[dst]*(static_cast<float>(dot)*a.step);
                        if(!offsets_.empty())out[t][r]+=offsets_[dst]*a.sum;
                    }
                }
            }
        },N>=4?8:32);
        for(auto& col:out){
            col.resize(rows_);
            if(!packed_ops::finite(col,simd))throw std::overflow_error("digit projection");
        }
        return out;
    }
public:
    static bool supports(std::uint32_t t){return t==2||t==3||t==6||t==7||t==8||t==12||t==13||t==14;}
    static bool has_vnni(){
#ifdef STRATO_X86_TARGETS
        return kernel_supported(Kernel::avx512)&&__builtin_cpu_supports("avx512bw")&&
            __builtin_cpu_supports("avx512vnni");
#else
        return false;
#endif
    }
    bool wide()const{return lanes_==16;}
    DigitPanel(const PackedMatrix& m,std::size_t budget,bool wide=false):
        rows_(m.rows()),cols_(m.cols()),width_(m.ggml_type()==14?16:32),groups_(cols_/width_){
        if(!supports(m.ggml_type())||m.empty())throw std::invalid_argument("digit matrix");
        // Do not introduce any extra row padding on narrow matrices.
        lanes_=wide&&rows_%16==0?16:8;
        auto n=checked_product((rows_-1)/lanes_+1,checked_product(lanes_,groups_));
        const bool affine=m.ggml_type()==3||m.ggml_type()==7||m.ggml_type()==12||m.ggml_type()==13;
        auto type=m.ggml_type();
        bits_=type==8?8:type==14?6:(type==6||type==7||type==13)?5:4;
        zero_=type==2?8:type==6?16:type==14?32:0;
        stride_=width_*bits_/8;
        if(checked_product(n,stride_+(affine?2:1)*sizeof(float))>budget)
            throw std::length_error("digit panel budget");
        codes_.resize(n*stride_);
        scales_.resize(n);
        if(affine)offsets_.resize(n);
        for(std::size_t r=0;r<rows_;++r)for(std::size_t g=0;g<groups_;++g)
            pack(m,r,g*width_,r/lanes_*groups_+g);
    }
    std::size_t bytes()const{return codes_.size()+sizeof(float)*(scales_.size()+offsets_.size());}
    template<bool fine> Columns project(const Columns& x,RowTeam& team,bool simd)const{
        Prepared scratch;
        return apply<fine>(x,team,simd,scratch);
    }
private:
    template<bool fine> Columns apply(const Columns& x,RowTeam& team,bool simd,Prepared& scratch)const{
        if(simd&&wide()&&!has_vnni())throw std::invalid_argument("VNNI unavailable");
        if(simd&&!packed_kernel_supported(PackedKernel::avx2))throw std::invalid_argument("AVX2 unavailable");
        for(auto& col:x){
            if(col.size()!=cols_)throw std::invalid_argument("digit width");
            if(!packed_ops::finite(col,simd))throw std::invalid_argument("digit input");
        }
        switch(x.size()){
            case 1:return run<fine,1>(x,team,simd,scratch);
            case 2:return run<fine,2>(x,team,simd,scratch);
            case 3:return run<fine,3>(x,team,simd,scratch);
            case 4:return run<fine,4>(x,team,simd,scratch);
            case 8:return run<fine,8>(x,team,simd,scratch);
            default:throw std::invalid_argument("digit columns");
        }
    }
};
}
