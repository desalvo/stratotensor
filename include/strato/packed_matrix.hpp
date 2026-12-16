// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
#include <bit>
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
    float value;
    if(exp==0)value=std::ldexp(static_cast<float>(frac),-24);
    else if(exp==31)value=frac?std::numeric_limits<float>::quiet_NaN():std::numeric_limits<float>::infinity();
    else value=std::ldexp(1.0f+static_cast<float>(frac)/1024.0f,static_cast<int>(exp)-15);
    return h&0x8000u?-value:value;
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
class PackedMatrix {
    std::size_t rows_=0,cols_=0,row_bytes_=0;
    std::uint32_t type_=0;
    GgmlLayout layout_{1,4};
    std::vector<std::uint8_t> data_;
public:
    PackedMatrix()=default;
    static std::size_t required_bytes(std::size_t rows,std::size_t cols,std::uint32_t type){
        const auto l=ggml_layout(type);
        if(!rows||!cols||cols%l.width)throw std::invalid_argument("invalid packed matrix shape");
        return checked_product(checked_product(rows,cols/l.width),l.bytes);
    }
    PackedMatrix(std::size_t rows,std::size_t cols,std::uint32_t type,std::vector<std::uint8_t> data)
        :rows_(rows),cols_(cols),type_(type),layout_(ggml_layout(type)),data_(std::move(data)){
        if(data_.size()!=required_bytes(rows,cols,type))throw std::invalid_argument("packed payload size mismatch");
        row_bytes_=required_bytes(1,cols,type);
        std::array<float,256> block{};
        for(std::size_t p=0;p<data_.size();p+=layout_.bytes){
            ggml_expand(type_,data_.data()+p,block.data());
            for(std::size_t i=0;i<layout_.width;++i)
                if(!std::isfinite(block[i]))throw std::invalid_argument("nonfinite packed weight");
        }
    }
    bool empty()const noexcept{return data_.empty();}
    std::size_t rows()const noexcept{return rows_;}
    std::size_t cols()const noexcept{return cols_;}
    std::size_t storage_bytes()const noexcept{return data_.size();}
    std::vector<float> row(std::size_t r)const{
        if(r>=rows_)throw std::out_of_range("packed row");
        std::vector<float> out(cols_);
        for(std::size_t j=0;j<cols_/layout_.width;++j)
            ggml_expand(type_,data_.data()+r*row_bytes_+j*layout_.bytes,out.data()+j*layout_.width);
        return out;
    }
    std::vector<float> matvec(std::span<const float> x)const{
        if(empty()||x.size()!=cols_)throw std::invalid_argument("packed matvec shape");
        for(float v:x)if(!std::isfinite(v))throw std::invalid_argument("nonfinite packed input");
        std::vector<float> y(rows_);
        std::array<float,256> block{};
        for(std::size_t r=0;r<rows_;++r){
            double sum=0;
            for(std::size_t j=0;j<cols_/layout_.width;++j){
                ggml_expand(type_,data_.data()+r*row_bytes_+j*layout_.bytes,block.data());
                for(std::size_t i=0;i<layout_.width;++i)
                    sum+=static_cast<double>(block[i])*x[j*layout_.width+i];
            }
            if(!std::isfinite(sum)||std::abs(sum)>std::numeric_limits<float>::max())throw std::overflow_error("packed output overflow");
            y[r]=static_cast<float>(sum);
        }
        return y;
    }
};
}
