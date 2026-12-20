// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/simd.hpp"
namespace strato {
// Single-layer, single-session KV reference cache. Fixed capacity and no
// implicit eviction or cross-session sharing. External synchronization required.
class KVCache {
    std::size_t capacity_, heads_, dim_, stride_, size_=0;
    std::vector<float> keys_, values_;
    bool tiled_=false;
    // In a complete tile, eight adjacent keys for one coordinate occupy
    // one vector. The short tail of the allocation stays row-major.
    std::size_t key_index(std::size_t t,std::size_t d)const noexcept{
        const auto start=t-t%8;
        return tiled_&&capacity_-start>=8?start*stride_+d*8+t%8:t*stride_+d;
    }
#ifdef STRATO_X86_TARGETS
    // Every lane follows the reference reduction order across features.
    // Only whole groups of eight visible keys are loaded.
    __attribute__((target("avx2,no-fma"))) static void score8(
            const float* keys,const float* q,std::size_t dim,double* scores){
        auto lo=_mm256_setzero_pd(),hi=lo;
        for(std::size_t d=0;d<dim;++d){
            const auto v=_mm256_set1_pd(q[d]);
            lo=_mm256_add_pd(lo,_mm256_mul_pd(v,_mm256_cvtps_pd(_mm_loadu_ps(keys+8*d))));
            hi=_mm256_add_pd(hi,_mm256_mul_pd(v,_mm256_cvtps_pd(_mm_loadu_ps(keys+8*d+4))));
        }
        _mm256_storeu_pd(scores,lo);
        _mm256_storeu_pd(scores+4,hi);
    }
    __attribute__((target("avx2,no-fma"))) static void accumulate(
            double* acc,const float* value,std::size_t dim,double old,double weight){
        const auto keep=_mm256_set1_pd(old),add=_mm256_set1_pd(weight);
        std::size_t d=0;
        for(;d+4<=dim;d+=4){
            const auto v=_mm256_cvtps_pd(_mm_loadu_ps(value+d));
            _mm256_storeu_pd(acc+d,_mm256_add_pd(_mm256_mul_pd(keep,_mm256_loadu_pd(acc+d)),
                                                 _mm256_mul_pd(add,v)));
        }
        for(;d<dim;++d)acc[d]=acc[d]*old+weight*value[d];
    }
#endif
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
    void append(std::span<const float> key,std::span<const float> value,bool tile_keys=false) {
        if (key.size()!=stride_ || value.size()!=stride_) throw std::invalid_argument("KV shape mismatch");
        if (size_==capacity_) throw std::length_error("KV cache full");
        for (auto data : {key,value})
            for (float x : data) if (!std::isfinite(x)) throw std::invalid_argument("nonfinite KV input");
        if(!size_)tiled_=tile_keys&&kernel_supported(Kernel::avx2);
        if(tiled_){
            for(std::size_t d=0;d<stride_;++d)keys_[key_index(size_,d)]=key[d];
        }else std::copy(key.begin(),key.end(),keys_.begin()+static_cast<std::ptrdiff_t>(size_*stride_));
        std::copy(value.begin(),value.end(),values_.begin()+static_cast<std::ptrdiff_t>(size_*stride_));
        ++size_;
    }
    // Drop unverified speculative rows. Neither keys nor values survive rejection.
    void rewind(std::size_t keep){
        if(keep>size_)throw std::out_of_range("invalid KV checkpoint");
        if(tiled_){
            for(auto t=keep;t<size_;++t)
                for(std::size_t d=0;d<stride_;++d)keys_[key_index(t,d)]=0;
        }else std::fill_n(keys_.data()+keep*stride_,(size_-keep)*stride_,0.0f);
        std::fill_n(values_.data()+keep*stride_,(size_-keep)*stride_,0.0f);
        size_=keep;
    }
    void reset() noexcept {
        // Unused storage starts at zero and rewind erases rejected rows.
        // Tiled keys can touch the whole last eight-position stripe.
        const auto padding=tiled_?(8-size_%8)%8:0;
        const auto touched=size_+std::min(capacity_-size_,padding);
        std::fill_n(keys_.data(),touched*stride_,0.0f);
        std::fill_n(values_.data(),size_*stride_,0.0f);
        size_=0;
    }
    // Query attends to all currently cached tokens, including current token
    // if appended before this call. q layout [query_heads, dim].
    std::vector<float> decode(std::span<const float> q, std::size_t query_heads) const {
        return decode_prefix(q,query_heads,size_);
    }
    std::vector<float> decode_prefix(std::span<const float> q,std::size_t query_heads,
                                     std::size_t visible) const {
        return decode_prefix(q,query_heads,visible,[](auto n,auto fn){fn(0,n);});
    }
private:
    friend class PackedPlan;
    friend class HybridAttention;
    template<class Schedule>
    std::vector<float> decode_prefix(std::span<const float> q,std::size_t query_heads,
                                     std::size_t visible,Schedule schedule) const {
        if (!visible || visible>size_ || !query_heads || query_heads%heads_ || q.size()!=checked_product(query_heads,dim_))
            throw std::invalid_argument("invalid decode shape or empty cache");
        for (float x:q) if (!std::isfinite(x)) throw std::invalid_argument("nonfinite query");
        std::vector<float> out(q.size());
        schedule(query_heads,[&](std::size_t begin,std::size_t end){
            decode_heads(q,query_heads,visible,begin,end,out);
        });
        return out;
    }
    void decode_heads(std::span<const float> q,std::size_t query_heads,std::size_t visible,
                      std::size_t begin,std::size_t end,std::span<float> out)const{
        std::vector<double> acc(dim_);
        const auto group=query_heads/heads_;
        const double scale=1.0/std::sqrt(static_cast<double>(dim_));
        for (std::size_t h=begin;h<end;++h) {
            std::fill(acc.begin(),acc.end(),0.0);
            double maximum=-std::numeric_limits<double>::infinity(), mass=0;
            const auto base=(h/group)*dim_;
            const auto* query=q.data()+h*dim_;
            auto consume=[&](std::size_t t,double score){
                score*=scale;
                const auto* value=values_.data()+t*stride_+base;
                // One argument is exactly zero after subtracting the max.
                const bool rises=score>maximum;
                const double next=rises?score:maximum;
                const double factor=std::exp(rises?maximum-score:score-maximum);
                const double old=rises?factor:1.0,weight=rises?1.0:factor;
                mass=mass*old+weight;
#ifdef STRATO_X86_TARGETS
                if(tiled_)accumulate(acc.data(),value,dim_,old,weight);
                else
#endif
                for (std::size_t d=0;d<dim_;++d)acc[d]=acc[d]*old+weight*value[d];
                maximum=next;
            };
            std::size_t t=0;
#ifdef STRATO_X86_TARGETS
            if(tiled_)for(;visible-t>=8;t+=8){
                double scores[8];
                score8(keys_.data()+t*stride_+base*8,query,dim_,scores);
                for(std::size_t j=0;j<8;++j)consume(t+j,scores[j]);
            }
#endif
            for(;t<visible;++t){
                double score=0;
                const auto* key=keys_.data()+key_index(t,base);
                const auto step=tiled_&&capacity_-(t-t%8)>=8?8:1;
                for(std::size_t d=0;d<dim_;++d)score+=static_cast<double>(query[d])*key[step*d];
                consume(t,score);
            }
            for (std::size_t d=0;d<dim_;++d)
                out[h*dim_+d]=static_cast<float>(std::clamp(acc[d]/mass,
                    -static_cast<double>(std::numeric_limits<float>::max()),
                    static_cast<double>(std::numeric_limits<float>::max())));
        }
    }
};
}
