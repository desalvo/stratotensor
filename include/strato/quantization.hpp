// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
namespace strato {
// Experimental internal symmetric signed quantization, NOT GGUF Q*_K,
// GPTQ, AWQ or a serialized model format. Blocks are 32 values.
class QuantizedTensor {
    static constexpr std::size_t width=32;
    std::size_t size_;
    unsigned bits_;
    std::vector<float> scales_;
    std::vector<std::uint8_t> payload_;
    static unsigned checked_bits(unsigned bits) {
        if(bits!=2 && bits!=3 && bits!=4 && bits!=5 && bits!=6 && bits!=8)
            throw std::invalid_argument("unsupported quantization width");
        return bits;
    }
    static std::size_t block_count(std::size_t n) noexcept {return n/width+(n%width!=0);}
    static std::size_t required(std::size_t n,unsigned bits) {
        const auto blocks=block_count(n);
        return checked_product(blocks, sizeof(float)+4*checked_bits(bits));
    }
    unsigned code(std::size_t i) const {
        const auto block=i/width,bit=(i%width)*bits_;
        const auto offset=block*(4*bits_)+bit/8;
        unsigned v=payload_[offset];
        if(bit%8+bits_>8) v|=static_cast<unsigned>(payload_[offset+1])<<8;
        return (v>>(bit%8))&((1u<<bits_)-1);
    }
public:
    QuantizedTensor(std::span<const float> input,unsigned bits,std::size_t budget)
        :size_(input.size()),bits_(checked_bits(bits)) {
        if(input.empty()) throw std::invalid_argument("empty tensor");
        if(required(size_,bits_)>budget) throw std::length_error("quantized tensor exceeds budget");
        for(float x:input) if(!std::isfinite(x)) throw std::invalid_argument("nonfinite tensor");
        const auto blocks=block_count(size_);
        scales_.resize(blocks);
        payload_.resize(checked_product(blocks,4*bits_));
        const int max_code=(1<<(bits_-1))-1;
        const unsigned bias=1u<<(bits_-1);
        for(std::size_t b=0;b<blocks;++b) {
            const auto begin=b*width,count=std::min(width,size_-begin);
            float peak=0;
            for(std::size_t j=0;j<count;++j) peak=std::max(peak,std::abs(input[begin+j]));
            float scale=peak/static_cast<float>(max_code);
            if(peak>0 && scale==0) scale=peak;
            scales_[b]=scale;
            for(std::size_t j=0;j<width;++j) {
                int q=0;
                if(j<count && scale>0)
                    q=static_cast<int>(std::clamp(std::round(static_cast<double>(input[begin+j])/scale),
                        -static_cast<double>(max_code),static_cast<double>(max_code)));
                const unsigned v=static_cast<unsigned>(q+static_cast<int>(bias));
                const auto bit=j*bits_,offset=b*(4*bits_)+bit/8;
                const unsigned shifted=v<<(bit%8);
                payload_[offset]|=static_cast<std::uint8_t>(shifted&255u);
                if(bit%8+bits_>8) payload_[offset+1]|=static_cast<std::uint8_t>(shifted>>8);
            }
        }
    }
    unsigned bits() const noexcept {return bits_;}
    std::size_t size() const noexcept {return size_;}
    std::size_t storage_bytes() const {return required(size_,bits_);}
    float value(std::size_t i) const {
        if(i>=size_) throw std::out_of_range("tensor index");
        const int q=static_cast<int>(code(i))-(1<<(bits_-1));
        const double v=static_cast<double>(scales_[i/width])*q;
        const double bound=std::numeric_limits<float>::max();
        return static_cast<float>(std::clamp(v,-bound,bound));
    }
    std::vector<float> dequantize(std::size_t budget) const {
        if(checked_product(size_,sizeof(float))>budget) throw std::length_error("dequantization exceeds budget");
        std::vector<float> out(size_);
        for(std::size_t i=0;i<size_;++i) out[i]=value(i);
        return out;
    }
    struct Error {double rmse,max_abs,relative_l2;};
    Error error(std::span<const float> original) const {
        if(original.size()!=size_) throw std::invalid_argument("tensor size mismatch");
        double squared=0,norm=0,max_abs=0;
        for(std::size_t i=0;i<size_;++i) {
            const double a=original[i];
            if(!std::isfinite(a)) throw std::invalid_argument("nonfinite original");
            const double e=static_cast<double>(value(i))-a;
            squared+=e*e;norm+=a*a;max_abs=std::max(max_abs,std::abs(e));
        }
        return {std::sqrt(squared/static_cast<double>(size_)),max_abs,
                norm>0?std::sqrt(squared/norm):(squared==0?0:std::numeric_limits<double>::infinity())};
    }
};
}
