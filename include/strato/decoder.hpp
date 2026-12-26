// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/attention.hpp"
#include "strato/kv_cache.hpp"
#include "strato/hybrid_attention.hpp"
#include "strato/transformer_ops.hpp"
#include "strato/packed_matrix.hpp"
#include <functional>
#include <array>
#include <type_traits>
#include <utility>
namespace strato {
// Dense, bias-free decoder-only FP32 numerical reference.
// Token IDs in, logits out. Not a GGUF loader or a trained language model.
struct DecoderShape {
    std::size_t vocab, hidden, heads, kv_heads, ff, layers, context;
    double theta=10000.0, epsilon=1e-5;
    bool interleaved_rope=false;
    std::size_t qwen_dim=0;
    std::size_t head_dim() const{return qwen_dim?qwen_dim:hidden/heads;}
};
template<class Matrix> struct DecoderLayerT {
    std::vector<float> attention_norm;
    Matrix q,k,v,o;
    std::vector<float> ff_norm;
    Matrix gate,up,down;
    std::vector<float> q_norm{},k_norm{};
};
template<class Matrix> struct DecoderWeightsT {
    Matrix embedding;
    std::vector<float> final_norm;
    Matrix output;
    std::vector<DecoderLayerT<Matrix>> layers;
};
using DecoderLayer=DecoderLayerT<std::vector<float>>;
using DecoderWeights=DecoderWeightsT<std::vector<float>>;
using PackedDecoderWeights=DecoderWeightsT<PackedMatrix>;
template<class Matrix> class BasicDecoder {
    friend class PackedPlan;
    DecoderShape shape_;
    DecoderWeightsT<Matrix> weights_;
    std::vector<KVCache> caches_;
    std::size_t position_=0;
    HybridAttention* attention_=nullptr; // Optional, owned by the GPU worker.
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
    static std::vector<float> project(const Matrix& w,std::span<const float> x,std::size_t rows) {
        if constexpr(!std::is_same_v<Matrix,std::vector<float>>){
            if(w.rows()!=rows)throw std::invalid_argument("packed projection shape");
            return w.matvec(x);
        }else return linear(w,x,rows);
    }
    static auto project_group(std::span<const float> x,const Matrix& a,std::size_t rows,
                              const Matrix& b,std::size_t other,const Matrix* c=nullptr){
        if constexpr(requires{a.group(x,&b,c);})return a.group(x,&b,c);
        else return std::array<std::vector<float>,3>{project(a,x,rows),project(b,x,other),
            c?project(*c,x,other):std::vector<float>{}};
    }
    static std::vector<float> embedding_row(const Matrix& w,std::size_t token,std::size_t hidden){
        if constexpr(!std::is_same_v<Matrix,std::vector<float>>)return w.row(token);
        else{
            const auto offset=token*hidden;
            return {w.begin()+static_cast<std::ptrdiff_t>(offset),w.begin()+static_cast<std::ptrdiff_t>(offset+hidden)};
        }
    }
    static void residual(std::vector<float>& x,std::span<const float> y) {
        if(x.size()!=y.size())throw std::invalid_argument("residual shape mismatch");
        for(std::size_t i=0;i<x.size();++i)x[i]=checked_float(static_cast<double>(x[i])+y[i]);
    }
public:
    BasicDecoder(DecoderShape shape,DecoderWeightsT<Matrix> weights,std::size_t persistent_budget,
                 HybridAttention* attention=nullptr)
        :shape_(shape),weights_(std::move(weights)),attention_(attention){
        const auto& s=shape_;
        if(!s.vocab||!s.hidden||!s.heads||!s.kv_heads||!s.ff||!s.layers||!s.context||
           s.hidden%s.heads||s.heads%s.kv_heads||(s.hidden/s.heads)%2||
           s.layers!=weights_.layers.size()||!std::isfinite(s.theta)||s.theta<=1||
           !std::isfinite(s.epsilon)||s.epsilon<=0)throw std::invalid_argument("invalid decoder shape");
        const auto dim=s.head_dim(),kv=checked_product(s.kv_heads,dim);
        std::size_t remaining=persistent_budget;
        const auto validate=[&](const std::vector<float>& w,std::size_t n){
            if(w.size()!=n)throw std::invalid_argument("invalid decoder tensor shape");
            const auto bytes=checked_product(n,sizeof(float));
            if(bytes>remaining)throw std::length_error("persistent decoder budget exceeded");
            remaining-=bytes;
            for(float x:w)if(!std::isfinite(x))throw std::invalid_argument("nonfinite decoder weight");
        };
        const auto matrix=[&](const Matrix& w,std::size_t rows,std::size_t cols){
            if constexpr(!std::is_same_v<Matrix,std::vector<float>>){
                if(w.rows()!=rows||w.cols()!=cols)throw std::invalid_argument("invalid packed decoder tensor shape");
                if(w.storage_bytes()>remaining)throw std::length_error("packed decoder budget exceeded");
                remaining-=w.storage_bytes();
            }else validate(w,checked_product(rows,cols));
        };
        matrix(weights_.embedding,s.vocab,s.hidden);
        if(!weights_.output.empty())matrix(weights_.output,s.vocab,s.hidden);
        validate(weights_.final_norm,s.hidden);
        for(const auto& l:weights_.layers){
            validate(l.attention_norm,s.hidden);validate(l.ff_norm,s.hidden);
            validate(l.q_norm,s.qwen_dim);validate(l.k_norm,s.qwen_dim);
            matrix(l.q,checked_product(s.heads,dim),s.hidden);
            matrix(l.k,kv,s.hidden);matrix(l.v,kv,s.hidden);
            matrix(l.o,s.hidden,checked_product(s.heads,dim));
            matrix(l.gate,s.ff,s.hidden);matrix(l.up,s.ff,s.hidden);
            matrix(l.down,s.hidden,s.ff);
        }
        const auto cache_bytes=checked_product(checked_product(s.context,kv),2*sizeof(float));
        if(checked_product(cache_bytes,s.layers)>remaining)throw std::length_error("decoder KV budget exceeded");
        caches_.reserve(s.layers);
        for(std::size_t i=0;i<s.layers;++i)caches_.emplace_back(s.context,s.kv_heads,dim,cache_bytes);
    }
    std::size_t position()const noexcept{return position_;}
    void reset()noexcept{for(auto& c:caches_)c.reset();position_=0;}
    std::vector<float> step(std::size_t token,bool need_logits=true){
        const auto& s=shape_;
        if(token>=s.vocab)throw std::out_of_range("token outside vocabulary");
        if(position_>=s.context)throw std::length_error("context exhausted");
        const auto dim=s.head_dim(),kv=s.kv_heads*dim;
        auto x=embedding_row(weights_.embedding,token,s.hidden);
        try{
            for(std::size_t i=0;i<s.layers;++i){
                const auto& l=weights_.layers[i];
                auto n=rmsnorm(x,l.attention_norm,s.epsilon);
                auto qkv=project_group(n,l.q,s.heads*dim,l.k,kv,&l.v);
                auto q=rope(qkv[0],s.heads,dim,dim,position_,s.theta,s.interleaved_rope,{},l.q_norm,s.epsilon);
                auto k=rope(qkv[1],s.kv_heads,dim,dim,position_,s.theta,s.interleaved_rope,{},l.k_norm,s.epsilon);
                caches_[i].append(k,qkv[2],attention_&&attention_->tiled());
                auto attended=attention_?attention_->step(caches_[i],q,s.heads):caches_[i].decode(q,s.heads);
                residual(x,project(l.o,attended,s.hidden));
                n=rmsnorm(x,l.ff_norm,s.epsilon);
                if constexpr(requires { l.gate.feed_forward(n,l.up,l.down); }){
                    residual(x,l.gate.feed_forward(n,l.up,l.down));
                }else{
                    auto pair=project_group(n,l.gate,s.ff,l.up,s.ff);
                    residual(x,project(l.down,swiglu(pair[0],pair[1]),s.hidden));
                }
            }
            if(!need_logits){++position_;return {};}
            auto logits=project(weights_.output.empty()?weights_.embedding:weights_.output,rmsnorm(x,weights_.final_norm,s.epsilon),s.vocab);
            ++position_;return logits;
        }catch(...){reset();throw;} // Never retain an inconsistent partial-layer cache.
    }
private:
    // Publish the tile before parallel reads. Query t sees exactly past+t+1 rows.
    std::vector<float> prefill_tile(std::span<const std::size_t> ids,bool last)
        requires requires { Matrix::tile; } {
        const auto& s=shape_;
        const auto dim=s.head_dim();
        typename Matrix::Columns x,n(ids.size());
        for(auto id:ids)x.push_back(embedding_row(weights_.embedding,id,s.hidden));
        for(std::size_t i=0;i<s.layers;++i){
            const auto& l=weights_.layers[i];
            for(std::size_t t=0;t<x.size();++t)n[t]=rmsnorm(x[t],l.attention_norm,s.epsilon);
            // In the last layer no later layer consumes prior residuals.
            // Preserve all K/V rows and the final tile's grouped QKV launch.
            // Only exact, shape-independent projection policies may opt in.
            bool prune=false;
            if constexpr(requires { l.q.can_prune_prefill(); }){
                prune=i+1==s.layers && l.q.can_prune_prefill() && l.k.can_prune_prefill() &&
                    l.v.can_prune_prefill() && l.o.can_prune_prefill() && l.gate.can_prune_prefill() &&
                    l.up.can_prune_prefill() && l.down.can_prune_prefill();
            }
            const bool keys_only=prune&&!last;
            auto qkv=keys_only?l.k.batch(n,&l.v):l.q.batch(n,&l.k,&l.v);
            const auto key=keys_only?0u:1u;
            const auto first=prune?x.size()-1:0;
            for(std::size_t t=0;t<x.size();++t){
                auto k=rope(qkv[t][key],s.kv_heads,dim,dim,position_+t,s.theta,s.interleaved_rope,{},l.k_norm,s.epsilon);
                caches_[i].append(k,qkv[t][key+1],attention_&&attention_->tiled());
                if(!keys_only && t>=first)
                    n[t]=rope(qkv[t][0],s.heads,dim,dim,position_+t,s.theta,s.interleaved_rope,{},l.q_norm,s.epsilon);
            }
            if(keys_only)break;
            if(first){
                x.front()=std::move(x.back());
                n.front()=std::move(n.back());
                x.resize(1);
                n.resize(1);
            }
            const auto past=position_+first;
            if(attention_)attention_->prefill(caches_[i],n,s.heads,past);
            else for(std::size_t t=0;t<x.size();++t)
                n[t]=caches_[i].decode_prefix(n[t],s.heads,past+t+1);
            auto o=l.o.batch(n);
            for(std::size_t t=0;t<x.size();++t){
                residual(x[t],o[t][0]);
                n[t]=rmsnorm(x[t],l.ff_norm,s.epsilon);
            }
            if constexpr(requires { l.gate.feed_forward_batch(n,l.up,l.down); }){
                auto down=l.gate.feed_forward_batch(n,l.up,l.down);
                for(std::size_t t=0;t<x.size();++t)residual(x[t],down[t]);
            }else{
                auto pair=l.gate.batch(n,&l.up);
                for(std::size_t t=0;t<x.size();++t)n[t]=swiglu(pair[t][0],pair[t][1]);
                auto down=l.down.batch(n);
                for(std::size_t t=0;t<x.size();++t)residual(x[t],down[t][0]);
            }
        }
        position_+=ids.size();
        if(!last)return {};
        return project(weights_.output.empty()?weights_.embedding:weights_.output,
                       rmsnorm(x.back(),weights_.final_norm,s.epsilon),s.vocab);
    }
public:
    // Prefill and greedy generation of token IDs; EOS is optional.
    std::vector<std::size_t> generate(std::span<const std::size_t> prompt,std::size_t count,
        std::size_t eos=std::numeric_limits<std::size_t>::max(),
        const std::function<bool(std::size_t)>& on_token={}){
        if(prompt.empty()||prompt.size()>shape_.context||count>shape_.context-prompt.size())
            throw std::length_error("generation exceeds context");
        for(auto t:prompt)if(t>=shape_.vocab)throw std::out_of_range("prompt token outside vocabulary");
        reset();std::vector<float> logits;
        if constexpr(requires { Matrix::tile; }){
            try{
                for(std::size_t i=0;i<prompt.size();i+=Matrix::tile){
                    auto block=prompt.subspan(i,std::min(Matrix::tile,prompt.size()-i));
                    logits=prefill_tile(block,i+block.size()==prompt.size());
                }
            }catch(...){reset();throw;}
        }else for(std::size_t i=0;i<prompt.size();++i)logits=step(prompt[i],i+1==prompt.size());
        std::vector<std::size_t> result;result.reserve(count);
        for(std::size_t i=0;i<count;++i){
            const auto next=greedy_token(logits);result.push_back(next);
            if((on_token&&!on_token(next))||next==eos)break;
            if(i+1<count)logits=step(next);
        }
        return result;
    }
};
using ReferenceDecoder=BasicDecoder<std::vector<float>>;
using PackedDecoder=BasicDecoder<PackedMatrix>;
}
