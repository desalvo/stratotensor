// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/attention.hpp"
#include "strato/kv_cache.hpp"
#include "strato/transformer_ops.hpp"
namespace strato {
// Dense, bias-free decoder-only FP32 numerical reference.
// Token IDs in, logits out. Not a GGUF loader or a trained language model.
struct DecoderShape {
    std::size_t vocab, hidden, heads, kv_heads, ff, layers, context;
    double theta=10000.0, epsilon=1e-5;
    bool interleaved_rope=false;
};
struct DecoderLayer {
    std::vector<float> attention_norm,q,k,v,o,ff_norm,gate,up,down;
};
struct DecoderWeights {
    std::vector<float> embedding,final_norm,output;
    std::vector<DecoderLayer> layers;
};
class ReferenceDecoder {
    DecoderShape shape_;
    DecoderWeights weights_;
    std::vector<KVCache> caches_;
    std::size_t position_=0;
    static float checked_float(double v) {
        if(!std::isfinite(v)||std::abs(v)>std::numeric_limits<float>::max())
            throw std::overflow_error("decoder numerical overflow");
        return static_cast<float>(v);
    }
    static std::vector<float> linear(std::span<const float> w,std::span<const float> x,std::size_t rows) {
        if(w.size()!=checked_product(rows,x.size()))throw std::invalid_argument("linear shape mismatch");
        std::vector<float> out(rows);
        for(std::size_t r=0;r<rows;++r){
            double sum=0;
            for(std::size_t i=0;i<x.size();++i)sum+=static_cast<double>(w[r*x.size()+i])*x[i];
            out[r]=checked_float(sum);
        }
        return out;
    }
    static void residual(std::vector<float>& x,std::span<const float> y) {
        if(x.size()!=y.size())throw std::invalid_argument("residual shape mismatch");
        for(std::size_t i=0;i<x.size();++i)x[i]=checked_float(static_cast<double>(x[i])+y[i]);
    }
public:
    ReferenceDecoder(DecoderShape shape,DecoderWeights weights,std::size_t persistent_budget)
        :shape_(shape),weights_(std::move(weights)){
        const auto& s=shape_;
        if(!s.vocab||!s.hidden||!s.heads||!s.kv_heads||!s.ff||!s.layers||!s.context||
           s.hidden%s.heads||s.heads%s.kv_heads||(s.hidden/s.heads)%2||
           s.layers!=weights_.layers.size()||!std::isfinite(s.theta)||s.theta<=1||
           !std::isfinite(s.epsilon)||s.epsilon<=0)throw std::invalid_argument("invalid decoder shape");
        const auto dim=s.hidden/s.heads,kv=checked_product(s.kv_heads,dim);
        std::size_t remaining=persistent_budget;
        const auto validate=[&](const std::vector<float>& w,std::size_t n){
            if(w.size()!=n)throw std::invalid_argument("invalid decoder tensor shape");
            const auto bytes=checked_product(n,sizeof(float));
            if(bytes>remaining)throw std::length_error("persistent decoder budget exceeded");
            remaining-=bytes;
            for(float x:w)if(!std::isfinite(x))throw std::invalid_argument("nonfinite decoder weight");
        };
        validate(weights_.embedding,checked_product(s.vocab,s.hidden));
        if(!weights_.output.empty())validate(weights_.output,checked_product(s.vocab,s.hidden));
        validate(weights_.final_norm,s.hidden);
        for(const auto& l:weights_.layers){
            validate(l.attention_norm,s.hidden);validate(l.ff_norm,s.hidden);
            validate(l.q,checked_product(s.hidden,s.hidden));
            validate(l.k,checked_product(kv,s.hidden));validate(l.v,checked_product(kv,s.hidden));
            validate(l.o,checked_product(s.hidden,s.hidden));
            validate(l.gate,checked_product(s.ff,s.hidden));validate(l.up,checked_product(s.ff,s.hidden));
            validate(l.down,checked_product(s.hidden,s.ff));
        }
        const auto cache_bytes=checked_product(checked_product(s.context,kv),2*sizeof(float));
        if(checked_product(cache_bytes,s.layers)>remaining)throw std::length_error("decoder KV budget exceeded");
        caches_.reserve(s.layers);
        for(std::size_t i=0;i<s.layers;++i)caches_.emplace_back(s.context,s.kv_heads,dim,cache_bytes);
    }
    std::size_t position()const noexcept{return position_;}
    void reset()noexcept{for(auto& c:caches_)c.reset();position_=0;}
    std::vector<float> step(std::size_t token){
        const auto& s=shape_;
        if(token>=s.vocab)throw std::out_of_range("token outside vocabulary");
        if(position_>=s.context)throw std::length_error("context exhausted");
        const auto dim=s.hidden/s.heads,kv=s.kv_heads*dim;
        const auto offset=token*s.hidden;
        std::vector<float> x(weights_.embedding.begin()+static_cast<std::ptrdiff_t>(offset),
                             weights_.embedding.begin()+static_cast<std::ptrdiff_t>(offset+s.hidden));
        try{
            for(std::size_t i=0;i<s.layers;++i){
                const auto& l=weights_.layers[i];
                auto n=rmsnorm(x,l.attention_norm,s.epsilon);
                auto q=rope(linear(l.q,n,s.hidden),s.heads,dim,dim,position_,s.theta,s.interleaved_rope);
                auto k=rope(linear(l.k,n,kv),s.kv_heads,dim,dim,position_,s.theta,s.interleaved_rope);
                auto v=linear(l.v,n,kv);
                caches_[i].append(k,v);
                residual(x,linear(l.o,caches_[i].decode(q,s.heads),s.hidden));
                n=rmsnorm(x,l.ff_norm,s.epsilon);
                auto gate=linear(l.gate,n,s.ff),up=linear(l.up,n,s.ff);
                residual(x,linear(l.down,swiglu(gate,up),s.hidden));
            }
            auto logits=linear(weights_.output.empty()?weights_.embedding:weights_.output,rmsnorm(x,weights_.final_norm,s.epsilon),s.vocab);
            ++position_;return logits;
        }catch(...){reset();throw;} // Never retain an inconsistent partial-layer cache.
    }
    // Prefill and greedy generation of token IDs; EOS is optional.
    std::vector<std::size_t> generate(std::span<const std::size_t> prompt,std::size_t count,
        std::size_t eos=std::numeric_limits<std::size_t>::max()){
        if(prompt.empty()||prompt.size()>shape_.context||count>shape_.context-prompt.size())
            throw std::length_error("generation exceeds context");
        for(auto t:prompt)if(t>=shape_.vocab)throw std::out_of_range("prompt token outside vocabulary");
        reset();std::vector<float> logits;
        for(auto t:prompt)logits=step(t);
        std::vector<std::size_t> result;result.reserve(count);
        for(std::size_t i=0;i<count;++i){
            const auto next=greedy_token(logits);result.push_back(next);
            if(next==eos)break;
            if(i+1<count)logits=step(next);
        }
        return result;
    }
};
}
