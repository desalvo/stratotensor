// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
#include "strato/simd.hpp"
#include <bit>
#include <memory>
#include <utility>
namespace strato {
// GGML storage layout, not the internal Q4Matrix format. Scalar CPU reference;
// each block is expanded into a fixed-size stack buffer, never a full FP32 matrix.
struct GgmlLayout { std::size_t width, bytes; };
inline GgmlLayout ggml_layout(std::uint32_t type){
    switch(type){
        case 0:return {1,4};case 1:case 30:return {1,2};
        case 2:return {32,18};case 3:return {32,20};
        case 6:return {32,22};case 7:return {32,24};case 8:return {32,34};
        case 12:return {256,144};case 13:return {256,176};case 14:return {256,210};
        default:throw std::invalid_argument("unsupported GGML type");
    }
}
inline std::uint32_t ggml_word(const std::uint8_t* b){
    return std::uint32_t(b[0])|(std::uint32_t(b[1])<<8)|
           (std::uint32_t(b[2])<<16)|(std::uint32_t(b[3])<<24);
}
inline float ggml_half(const std::uint8_t* b){
    const auto h=std::uint32_t(b[0])|(std::uint32_t(b[1])<<8);
    const auto exp=(h>>10)&31u,frac=h&1023u;
    const auto sign=(h&0x8000u)<<16;
    // Normal and special half values map exactly to binary32 bits.
    if(exp==31)return std::bit_cast<float>(sign|0x7f800000u|(frac?0x00400000u:0u));
    if(exp!=0)return std::bit_cast<float>(sign|((exp+112u)<<23)|(frac<<13));
    // Preserve signed zero and decode subnormals exactly.
    if(frac==0)return std::bit_cast<float>(sign);
    const auto value=std::ldexp(static_cast<float>(frac),-24);
    return sign?-value:value;
}
inline int signed_byte(std::uint8_t v){return v<128?static_cast<int>(v):static_cast<int>(v)-256;}
inline void ggml_expand(std::uint32_t type,const std::uint8_t* b,float* out){
    switch(type){
        case 0:out[0]=std::bit_cast<float>(ggml_word(b));break;
        case 1:out[0]=ggml_half(b);break;
        case 30:out[0]=std::bit_cast<float>((std::uint32_t(b[0])|(std::uint32_t(b[1])<<8))<<16);break;
        case 2:{
            const float d=ggml_half(b);
            for(std::size_t i=0;i<16;++i){
                out[i]=d*static_cast<float>(static_cast<int>(b[2+i]&15u)-8);
                out[i+16]=d*static_cast<float>(static_cast<int>(b[2+i]>>4)-8);
            }break;
        }
        case 3:case 6:case 7:{
            const float d=ggml_half(b);
            const bool affine=type!=6;
            const float m=affine?ggml_half(b+2):0.0f;
            const std::size_t start=affine?4u:2u;
            const auto high=type==3?0u:ggml_word(b+start);
            const auto* q=b+start+(type==3?0u:4u);
            for(std::size_t i=0;i<32;++i){
                const auto p=q[i%16];
                const auto low=i<16?p&15u:p>>4;
                const auto code=low|(((high>>i)&1u)<<4);
                out[i]=d*static_cast<float>(static_cast<int>(code)-(affine?0:16))+m;
            }
            break;
        }
        case 8:{
            const float d=ggml_half(b);
            for(std::size_t i=0;i<32;++i)out[i]=d*static_cast<float>(signed_byte(b[2+i]));
            break;
        }
        case 12:case 13:{
            const float d=ggml_half(b),m=ggml_half(b+2);
            const auto* scales=b+4;const auto* q=b+(type==13?48:16);
            for(std::size_t g=0;g<8;++g){
                const auto scale=g<4?scales[g]&63u:(scales[g+4]&15u)|((scales[g-4]>>6)<<4);
                const auto offset=g<4?scales[g+4]&63u:(scales[g+4]>>4)|((scales[g]>>6)<<4);
                const float ds=d*static_cast<float>(scale),dm=m*static_cast<float>(offset);
                for(std::size_t lane=0;lane<32;++lane){
                    const auto packed=q[(g/2)*32+lane];
                    const auto low=g%2?packed>>4:packed&15u;
                    const auto code=low|(type==13?((b[16+lane]>>g)&1u)<<4:0u);
                    out[g*32+lane]=ds*static_cast<float>(code)-dm;
                }
            }break;
        }
        case 14:{
            const float d=ggml_half(b+208);
            for(std::size_t i=0;i<256;++i){
                const auto h=i/128,j=i%128,g=j/32,lane=j%32;
                const auto low=b[h*64+(g%2)*32+lane];
                const auto code=(g<2?low&15u:low>>4)|(((b[128+h*32+lane]>>(2*g))&3u)<<4);
                out[i]=d*static_cast<float>(signed_byte(b[192+i/16]))*static_cast<float>(static_cast<int>(code)-32);
            }break;
        }
        default:throw std::invalid_argument("unsupported GGML type");
    }
}
// A quant block contains only integer codes and one or two binary16
// coefficients. Even the conservative bound 65504 * (128 * 128 + 128)
// fits binary32. Check every coefficient directly instead of expanding up
// to 256 weights per block during loading. Reject unknown layouts.
inline bool ggml_finite_block(std::uint32_t type,const std::uint8_t* b){
    const auto half=[](const std::uint8_t* p){return (p[1]&0x7cu)!=0x7cu;};
    switch(type){
        case 0:return (ggml_word(b)&0x7f800000u)!=0x7f800000u;
        case 30:return (b[1]&0x7fu)!=0x7fu||(b[0]&0x80u)==0;
        case 1:case 2:case 6:case 8:return half(b);
        case 3:case 7:case 12:case 13:return half(b)&&half(b+2);
        case 14:return half(b+208);
        default:throw std::invalid_argument("unsupported GGML type");
    }
}
// Packed and internal Q4 layouts differ. Never dispatch GGML blocks to
// the internal Q4 kernels. An explicit AVX2 request specializes the most
// common K-quants; unsupported formats use the same validated scalar path.
enum class PackedKernel { scalar, avx2 };
inline const char* packed_kernel_name(PackedKernel k) noexcept {
    return k==PackedKernel::avx2?"avx2":"scalar";
}
inline bool packed_kernel_supported(PackedKernel k) noexcept {
    return k==PackedKernel::scalar||(k==PackedKernel::avx2&&kernel_supported(Kernel::avx2));
}
using PackedBlockDot=double(*)(std::uint32_t,const std::uint8_t*,const float*);
inline double ggml_scalar_dot(std::uint32_t type,const std::uint8_t* b,const float* x){
    std::array<float,256> block;
    ggml_expand(type,b,block.data());
    double sum=0;
    for(std::size_t i=0;i<ggml_layout(type).width;++i)sum+=static_cast<double>(block[i])*x[i];
    return sum;
}
#ifdef STRATO_X86_TARGETS
// Use FP32 dequantization arithmetic (not a quantized activation
// approximation) followed by FP64 products and reduction. Each group
// loads exactly eight packed bytes, including the last group of a block.
__attribute__((target("avx2,no-fma"))) inline __m256i ggml_load8(const std::uint8_t* b){
    return _mm256_cvtepu8_epi32(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(b)));
}
__attribute__((target("avx2,no-fma"))) inline __m256d ggml_accumulate8(__m256d acc,__m256 w,const float* x){
    const auto lo=_mm256_cvtps_pd(_mm256_castps256_ps128(w));
    const auto hi=_mm256_cvtps_pd(_mm256_extractf128_ps(w,1));
    acc=_mm256_add_pd(acc,_mm256_mul_pd(lo,_mm256_cvtps_pd(_mm_loadu_ps(x))));
    return _mm256_add_pd(acc,_mm256_mul_pd(hi,_mm256_cvtps_pd(_mm_loadu_ps(x+4))));
}
__attribute__((target("avx2,no-fma"))) inline void ggml_store8(double* expanded,__m256 w){
    _mm256_storeu_pd(expanded,_mm256_cvtps_pd(_mm256_castps256_ps128(w)));
    _mm256_storeu_pd(expanded+4,_mm256_cvtps_pd(_mm256_extractf128_ps(w,1)));
}
// The wide prefill path (N == 0) stages a single expanded K block.
// Smaller projections consume the identical vectors directly.
template<std::size_t N>
__attribute__((target("avx2,no-fma"))) inline void ggml_avx2_k(
        std::uint32_t type,const std::uint8_t* b,const float* const* x,std::size_t x_offset,
        __m256d* acc,double* expanded){
    const auto mask15=_mm256_set1_epi32(15);
    if(type==12||type==13){
        const float d=ggml_half(b),m=ggml_half(b+2);
        const auto* scales=b+4;const auto* q=b+(type==13?48:16);
        for(std::size_t g=0;g<8;++g){
            const auto scale=g<4?scales[g]&63u:(scales[g+4]&15u)|((scales[g-4]>>6)<<4);
            const auto offset=g<4?scales[g+4]&63u:(scales[g+4]>>4)|((scales[g]>>6)<<4);
            const auto ds=_mm256_set1_ps(d*static_cast<float>(scale));
            const auto dm=_mm256_set1_ps(m*static_cast<float>(offset));
            for(std::size_t lane=0;lane<32;lane+=8){
                const auto p=ggml_load8(q+(g/2)*32+lane);
                auto code=_mm256_and_si256(g%2?_mm256_srli_epi32(p,4):p,mask15);
                if(type==13){
                    auto high=_mm256_srlv_epi32(ggml_load8(b+16+lane),_mm256_set1_epi32(static_cast<int>(g)));
                    high=_mm256_slli_epi32(_mm256_and_si256(high,_mm256_set1_epi32(1)),4);
                    code=_mm256_or_si256(code,high);
                }
                const auto w=_mm256_sub_ps(_mm256_mul_ps(ds,_mm256_cvtepi32_ps(code)),dm);
                if constexpr(N==0)ggml_store8(expanded+g*32+lane,w);
                else for(std::size_t t=0;t<N;++t)acc[t]=ggml_accumulate8(acc[t],w,x[t]+x_offset+g*32+lane);
            }
        }
    }else{
        const float d=ggml_half(b+208);
        for(std::size_t h=0;h<2;++h)for(std::size_t g=0;g<4;++g){
            for(std::size_t lane=0;lane<32;lane+=8){
                const auto p=ggml_load8(b+h*64+(g%2)*32+lane);
                const auto lo=_mm256_and_si256(g<2?p:_mm256_srli_epi32(p,4),mask15);
                const auto upper=_mm256_srlv_epi32(ggml_load8(b+128+h*32+lane),_mm256_set1_epi32(static_cast<int>(2*g)));
                const auto high=_mm256_slli_epi32(_mm256_and_si256(upper,_mm256_set1_epi32(3)),4);
                const auto code=_mm256_sub_epi32(_mm256_or_si256(lo,high),_mm256_set1_epi32(32));
                const auto i=h*128+g*32+lane;
                const auto ds=_mm256_set1_ps(d*static_cast<float>(signed_byte(b[192+i/16])));
                const auto w=_mm256_mul_ps(ds,_mm256_cvtepi32_ps(code));
                if constexpr(N==0)ggml_store8(expanded+i,w);
                else for(std::size_t t=0;t<N;++t)acc[t]=ggml_accumulate8(acc[t],w,x[t]+x_offset+i);
            }
        }
    }
}
// A weight vector feeds all live positions before it leaves the registers.
// Keep each position's reduction in the exact order of the single-token kernel.
template<std::size_t N>
__attribute__((target("avx2,no-fma"))) inline void ggml_avx2_columns(
        std::uint32_t type,const std::uint8_t* b,const float* const* x,std::size_t x_offset,double* output){
    __m256d acc[N]{};
    const auto mask15=_mm256_set1_epi32(15);
    if(type==12||type==13||type==14){
        ggml_avx2_k<N>(type,b,x,x_offset,acc,nullptr);
    }else if(type==2||type==8){
        const auto d=_mm256_set1_ps(ggml_half(b));
        for(std::size_t i=0;i<32;i+=8){
            __m256i code;
            if(type==2){
                const auto p=ggml_load8(b+2+i%16);
                code=_mm256_sub_epi32(_mm256_and_si256(i<16?p:_mm256_srli_epi32(p,4),mask15),_mm256_set1_epi32(8));
            }else{
                code=_mm256_cvtepi8_epi32(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(b+2+i)));
            }
            for(std::size_t t=0;t<N;++t)acc[t]=ggml_accumulate8(acc[t],_mm256_mul_ps(d,_mm256_cvtepi32_ps(code)),x[t]+x_offset+i);
        }
    }else{
        for(std::size_t t=0;t<N;++t)output[t]+=ggml_scalar_dot(type,b,x[t]+x_offset);
        return;
    }
    for(std::size_t t=0;t<N;++t){
        alignas(32) double sums[4];
        _mm256_store_pd(sums,acc[t]);
        output[t]+=sums[0]+sums[1]+sums[2]+sums[3];
    }
}
__attribute__((target("avx2,no-fma"))) inline double ggml_avx2_dot(std::uint32_t type,const std::uint8_t* b,const float* x){
    double sum=0;
    ggml_avx2_columns<1>(type,b,&x,0,&sum);
    return sum;
}
#endif
inline PackedBlockDot select_packed_dot(PackedKernel k,std::uint32_t type){
    if(!packed_kernel_supported(k))throw std::invalid_argument("unsupported packed kernel");
#ifdef STRATO_X86_TARGETS
    if(k==PackedKernel::avx2&&(type==2||type==8||type==12||type==13||type==14))return ggml_avx2_dot;
#else
    (void)type;
#endif
    return ggml_scalar_dot;
}
class PackedMatrix {
    std::size_t rows_=0,cols_=0,row_bytes_=0;
    std::uint32_t type_=0;
    GgmlLayout layout_{1,4};
    std::vector<std::uint8_t> data_;
    std::shared_ptr<const std::uint8_t> mapped_;
    PackedBlockDot dot_=ggml_scalar_dot;
    void swap(PackedMatrix& other) noexcept {
        std::swap(rows_,other.rows_);
        std::swap(cols_,other.cols_);
        std::swap(row_bytes_,other.row_bytes_);
        std::swap(type_,other.type_);
        std::swap(layout_,other.layout_);
        data_.swap(other.data_);
        mapped_.swap(other.mapped_);
        std::swap(dot_,other.dot_);
    }
    void initialize(std::size_t rows,std::size_t cols,std::uint32_t type,std::size_t bytes,PackedKernel kernel){
        if(bytes!=required_bytes(rows,cols,type))throw std::invalid_argument("packed payload size mismatch");
        rows_=rows;
        cols_=cols;
        row_bytes_=bytes/rows;
        type_=type;
        layout_=ggml_layout(type);
        dot_=select_packed_dot(kernel,type);
        const auto* base=payload().data();
        for(std::size_t p=0;p<bytes;p+=layout_.bytes)
            if(!ggml_finite_block(type_,base+p))throw std::invalid_argument("nonfinite packed weight");
    }
public:
    PackedMatrix()=default;
    PackedMatrix(const PackedMatrix&)=default;
    PackedMatrix(PackedMatrix&& other) noexcept {swap(other);}
    PackedMatrix& operator=(PackedMatrix other) noexcept {swap(other);return *this;}
    static std::size_t required_bytes(std::size_t rows,std::size_t cols,std::uint32_t type){
        const auto l=ggml_layout(type);
        if(!rows||!cols||cols%l.width)throw std::invalid_argument("invalid packed matrix shape");
        return checked_product(checked_product(rows,cols/l.width),l.bytes);
    }
    PackedMatrix(std::size_t rows,std::size_t cols,std::uint32_t type,std::vector<std::uint8_t> data, PackedKernel kernel=PackedKernel::scalar)
        :data_(std::move(data)){
        initialize(rows,cols,type,data_.size(),kernel);
    }
    // The caller supplies an immutable, range-checked slice. An aliasing
    // shared_ptr keeps its mapping alive for all copies, including GPU uploads.
    static PackedMatrix view(std::size_t rows,std::size_t cols,std::uint32_t type,
            std::shared_ptr<const std::uint8_t> data,std::size_t bytes,PackedKernel kernel=PackedKernel::scalar){
        if(!data || !data.use_count())throw std::invalid_argument("missing packed payload owner");
        PackedMatrix matrix;
        matrix.mapped_=std::move(data);
        matrix.initialize(rows,cols,type,bytes,kernel);
        return matrix;
    }
    bool vectorized()const noexcept{return dot_!=ggml_scalar_dot;}
    bool empty()const noexcept{return rows_==0;}
    std::size_t rows()const noexcept{return rows_;}
    std::size_t cols()const noexcept{return cols_;}
    std::size_t storage_bytes()const noexcept{return rows_*row_bytes_;}
    std::uint32_t ggml_type()const noexcept{return type_;}
    std::span<const std::uint8_t> payload()const noexcept{
        if(mapped_)return {mapped_.get(),storage_bytes()};
        return data_;
    }
    std::vector<float> row(std::size_t r)const{
        if(r>=rows_)throw std::out_of_range("packed row");
        std::vector<float> out(cols_);
        const auto* base=payload().data()+r*row_bytes_;
        for(std::size_t j=0;j<cols_/layout_.width;++j)
            ggml_expand(type_,base+j*layout_.bytes,out.data()+j*layout_.width);
        return out;
    }
    std::vector<float> matvec(std::span<const float> x)const{
        if(empty()||x.size()!=cols_)throw std::invalid_argument("packed matvec shape");
        for(float v:x)if(!std::isfinite(v))throw std::invalid_argument("nonfinite packed input");
        std::vector<float> y(rows_);
        const auto* base=payload().data();
        std::array<float,256> block{};
        for(std::size_t r=0;r<rows_;++r){
            double sum=0;
            for(std::size_t j=0;j<cols_/layout_.width;++j){
                const auto* b=base+r*row_bytes_+j*layout_.bytes;
                const auto* input=x.data()+j*layout_.width;
                if(dot_==ggml_scalar_dot){
                    ggml_expand(type_,b,block.data());
                    for(std::size_t i=0;i<layout_.width;++i)sum+=static_cast<double>(block[i])*input[i];
                }else sum+=dot_(type_,b,input);
            }
            if(!std::isfinite(sum)||std::abs(sum)>std::numeric_limits<float>::max())throw std::overflow_error("packed output overflow");
            y[r]=static_cast<float>(sum);
        }
        return y;
    }
};
}
