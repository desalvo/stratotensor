// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
namespace strato {
// Single-layer, single-session KV reference cache. Fixed capacity and no
// implicit eviction or cross-session sharing. External synchronization required.
class KVCache {
    std::size_t capacity_, heads_, dim_, stride_, size_=0;
    std::vector<float> keys_, values_;
public:
    KVCache(std::size_t capacity, std::size_t heads, std::size_t dim, std::size_t budget)
        : capacity_(capacity), heads_(heads), dim_(dim), stride_(checked_product(heads,dim)) {
        if (!capacity || !heads || !dim) throw std::invalid_argument("invalid KV cache shape");
        const auto elements=checked_product(capacity_,stride_);
        if (checked_product(checked_product(elements,sizeof(float)),2)>budget)
            throw std::length_error("KV cache exceeds budget");
        keys_.resize(elements);
        values_.resize(elements);
    }
    std::size_t size() const noexcept { return size_; }
    std::size_t capacity() const noexcept { return capacity_; }
    std::size_t bytes() const noexcept { return keys_.size()*sizeof(float)*2; }
    void append(std::span<const float> key,std::span<const float> value) {
        if (key.size()!=stride_ || value.size()!=stride_) throw std::invalid_argument("KV shape mismatch");
        if (size_==capacity_) throw std::length_error("KV cache full");
        for (auto data : {key,value})
            for (float x : data) if (!std::isfinite(x)) throw std::invalid_argument("nonfinite KV input");
        std::copy(key.begin(),key.end(),keys_.begin()+static_cast<std::ptrdiff_t>(size_*stride_));
        std::copy(value.begin(),value.end(),values_.begin()+static_cast<std::ptrdiff_t>(size_*stride_));
        ++size_;
    }
    // Drop unverified speculative rows. Neither keys nor values survive rejection.
    void rewind(std::size_t keep){
        if(keep>size_)throw std::out_of_range("invalid KV checkpoint");
        for(auto* data:{keys_.data(),values_.data()})
            std::fill(data+keep*stride_,data+size_*stride_,0.0f);
        size_=keep;
    }
    void reset() noexcept {
        std::fill(keys_.begin(),keys_.end(),0.0f);
        std::fill(values_.begin(),values_.end(),0.0f);
        size_=0;
    }
    // Query attends to all currently cached tokens, including current token
    // if appended before this call. q layout [query_heads, dim].
    std::vector<float> decode(std::span<const float> q, std::size_t query_heads) const {
        if (!size_ || !query_heads || query_heads%heads_ || q.size()!=checked_product(query_heads,dim_))
            throw std::invalid_argument("invalid decode shape or empty cache");
        for (float x:q) if (!std::isfinite(x)) throw std::invalid_argument("nonfinite query");
        std::vector<float> out(q.size());
        std::vector<double> acc(dim_);
        const auto group=query_heads/heads_;
        const double scale=1.0/std::sqrt(static_cast<double>(dim_));
        for (std::size_t h=0;h<query_heads;++h) {
            std::fill(acc.begin(),acc.end(),0.0);
            double maximum=-std::numeric_limits<double>::infinity(), mass=0;
            for (std::size_t t=0;t<size_;++t) {
                const auto offset=t*stride_+(h/group)*dim_;
                double score=0;
                for (std::size_t d=0;d<dim_;++d) score+=static_cast<double>(q[h*dim_+d])*keys_[offset+d];
                score*=scale;
                const double next=std::max(maximum,score);
                const double old=std::exp(maximum-next), weight=std::exp(score-next);
                mass=mass*old+weight;
                for (std::size_t d=0;d<dim_;++d) acc[d]=acc[d]*old+weight*values_[offset+d];
                maximum=next;
            }
            for (std::size_t d=0;d<dim_;++d)
                out[h*dim_+d]=static_cast<float>(std::clamp(acc[d]/mass,
                    -static_cast<double>(std::numeric_limits<float>::max()),
                    static_cast<double>(std::numeric_limits<float>::max())));
        }
        return out;
    }
};
}
