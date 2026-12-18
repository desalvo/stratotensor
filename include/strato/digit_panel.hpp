// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_columns.hpp"
#include <cstring>

namespace strato {
// Compile eight output rows into lane-major groups of four input features.
// Keep the original integer codebook (including affine zero offsets).
// A panel is an optional additional view, never serialized or shared by users.
class DigitPanel {
    std::size_t rows_,cols_,width_,groups_;
    std::size_t stride_;
    int bits_,zero_;
    std::vector<std::uint8_t> codes_;
    std::vector<float> scales_,offsets_;
    struct Digits {
        std::int8_t high[32]{},low[32]{};
        float step=0,sum=0;
        int correction=0;
    };
    template<bool fine> static Digits encode(const float* x,std::size_t width){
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
        auto lane=row%8;
        auto dst=group*8+lane;
        auto* codes=codes_.data()+group*8*stride_+lane*4;
        auto put=[&](std::size_t i,int value){
            if(bits_<8){
                const int code=value+zero_;
                codes[(i/8)*32+i%4]|=static_cast<std::uint8_t>((code&15)<<((i%8/4)*4));
                // One 32-byte plane contains the high bits of eight rows.
                if(bits_>4)codes[width_*4+i%4]|=static_cast<std::uint8_t>(
                    (code>>4)<<((i/4)*(bits_-4)));
            }else codes[(i/4)*32+i%4]=static_cast<std::uint8_t>(value);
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
#endif
    template<bool fine,std::size_t N>
    Columns run(const Columns& x,RowTeam& team,bool simd)const{
        std::vector<Digits> input(groups_*N);
        for(std::size_t g=0;g<groups_;++g)for(std::size_t t=0;t<N;++t)
            input[g*N+t]=encode<fine>(x[t].data()+g*width_,width_);
        auto tiles=scales_.size()/(groups_*8);
        Columns out(N,std::vector<float>(tiles*8));
        team.rows(tiles,cols_*8,[&](std::size_t first,std::size_t last){
#ifdef STRATO_X86_TARGETS
            if(simd&&bits_==4){sweep4<fine,N>(input.data(),out,first,last);return;}
            if(simd&&bits_==5){sweep<5,fine,N>(input.data(),out,first,last);return;}
            if(simd&&bits_==6){sweep<6,fine,N>(input.data(),out,first,last);return;}
            if(simd){sweep<8,fine,N>(input.data(),out,first,last);return;}
#else
            (void)simd;
#endif
            for(auto r=first*8;r<last*8;++r){
                for(std::size_t g=0;g<groups_;++g){
                    auto index=(r/8)*groups_+g;
                    auto dst=index*8+r%8;
                    auto* w=codes_.data()+index*8*stride_+r%8*4;
                    for(std::size_t t=0;t<N;++t){
                        const auto& a=input[g*N+t];
                        int dot=0;
                        for(std::size_t i=0;i<width_;++i){
                            int code;
                            if(bits_==8)code=signed_byte(w[(i/4)*32+i%4]);
                            else{
                                code=(w[(i/8)*32+i%4]>>((i%8/4)*4))&15;
                                if(bits_>4)code+=16*((w[width_*4+i%4]>>((i/4)*(bits_-4)))&(bits_==5?1:3));
                                code-=zero_;
                            }
                            dot+=code*(fine?254*a.high[i]+a.low[i]:a.high[i]);
                        }
                        out[t][r]+=scales_[dst]*(static_cast<float>(dot)*a.step);
                        if(!offsets_.empty())out[t][r]+=offsets_[dst]*a.sum;
                    }
                }
            }
        });
        for(auto& col:out){
            col.resize(rows_);
            for(auto v:col)if(!std::isfinite(v))throw std::overflow_error("digit projection");
        }
        return out;
    }
public:
    static bool supports(std::uint32_t t){return t==2||t==3||t==6||t==7||t==8||t==12||t==13||t==14;}
    DigitPanel(const PackedMatrix& m,std::size_t budget):
        rows_(m.rows()),cols_(m.cols()),width_(m.ggml_type()==14?16:32),groups_(cols_/width_){
        if(!supports(m.ggml_type())||m.empty())throw std::invalid_argument("digit matrix");
        auto n=checked_product((rows_-1)/8+1,checked_product(8,groups_));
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
            pack(m,r,g*width_,r/8*groups_+g);
    }
    std::size_t bytes()const{return codes_.size()+sizeof(float)*(scales_.size()+offsets_.size());}
    template<bool fine> Columns project(const Columns& x,RowTeam& team,bool simd)const{
        if(simd&&!packed_kernel_supported(PackedKernel::avx2))throw std::invalid_argument("AVX2 unavailable");
        for(auto& col:x){
            if(col.size()!=cols_)throw std::invalid_argument("digit width");
            for(float v:col)if(!std::isfinite(v))throw std::invalid_argument("digit input");
        }
        switch(x.size()){
            case 1:return run<fine,1>(x,team,simd);
            case 2:return run<fine,2>(x,team,simd);
            case 3:return run<fine,3>(x,team,simd);
            case 4:return run<fine,4>(x,team,simd);
            default:throw std::invalid_argument("digit columns");
        }
    }
};
}
