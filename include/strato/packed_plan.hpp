// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/decoder.hpp"
#include "strato/layered_head.hpp"
#include <memory>
#include "strato/verified_draft.hpp"

namespace strato {
class PackedPlan {
    RowTeam team_;
    std::unique_ptr<LayeredHead> index_;
    const PackedDecoder* bound_=nullptr;
    using Ids=Alignment::Ids;
    static constexpr auto none=std::numeric_limits<std::size_t>::max();
    const PackedMatrix& head(const PackedDecoder& d)const{
        return d.weights_.output.empty()?d.weights_.embedding:d.weights_.output;
    }
    Ids winners(const PackedMatrix& w,Columns& states,PlanStats& stats){
        Ids ids;
        if(!index_){
            for(const auto& row:project_columns(w,states,team_))ids.push_back(greedy_token(row));
        }else{
            for(auto& col:states){
                Columns one;
                one.push_back(std::move(col));
                ids.push_back(index_->winner(one,team_,stats.refined));
                stats.screened+=w.rows();
            }
        }
        return ids;
    }
    // Process a causal diagonal, layer by layer. All known prompt positions
    // except the last end at the final K/V, with no vocabulary projection.
    Columns advance(PackedDecoder& d,std::span<const std::size_t> tokens,bool prefill,bool final){
        const auto& s=d.shape_;
        const auto dim=s.hidden/s.heads;
        Columns x;
        for(auto id:tokens)x.push_back(d.weights_.embedding.row(id));
        for(std::size_t i=0;i<s.layers;++i){
            const auto& layer=d.weights_.layers[i];
            auto& cache=d.caches_[i];
            Columns norm;
            for(auto& col:x)norm.push_back(rmsnorm(col,layer.attention_norm,s.epsilon));
            auto k=project_columns(layer.k,norm,team_);
            auto v=project_columns(layer.v,norm,team_);
            const bool last=prefill&&i+1==s.layers;
            const auto skip=last?tokens.size()-(final?1:0):0;
            if(skip){
                x.erase(x.begin(),x.begin()+static_cast<std::ptrdiff_t>(skip));
                norm.erase(norm.begin(),norm.begin()+static_cast<std::ptrdiff_t>(skip));
            }
            Columns attention;
            if(!norm.empty())attention=project_columns(layer.q,norm,team_);
            for(std::size_t t=0;t<tokens.size();++t){
                const auto p=d.position_+t;
                cache.append(rope(k[t],s.kv_heads,dim,dim,p,s.theta,s.interleaved_rope),v[t]);
                if(t<skip)continue;
                auto& q=attention[t-skip];
                q=cache.decode(rope(q,s.heads,dim,dim,p,s.theta,s.interleaved_rope),s.heads);
            }
            if(x.empty())break;
            auto projected=project_columns(layer.o,attention,team_);
            for(std::size_t t=0;t<x.size();++t){
                d.residual(x[t],projected[t]);
                norm[t]=rmsnorm(x[t],layer.ff_norm,s.epsilon);
            }
            auto gates=project_columns(layer.gate,norm,team_);
            const auto up=project_columns(layer.up,norm,team_);
            for(std::size_t t=0;t<x.size();++t)gates[t]=swiglu(gates[t],up[t]);
            auto down=project_columns(layer.down,gates,team_);
            for(std::size_t t=0;t<x.size();++t)d.residual(x[t],down[t]);
        }
        d.position_+=tokens.size();
        for(auto& col:x)col=rmsnorm(col,d.weights_.final_norm,s.epsilon);
        return x;
    }
    void probe(const PackedMatrix& w,Columns& states,const Ids& block,const Ids& history,
               std::size_t eos,PlanStats& stats){
        if(block.size()<2)return;
        // The first rows are the expected tokens in prediction order.
        // On a strict loss (or loss by ID on a tie), stop scoring later
        // positions. Still perform a full argmax at the divergence itself.
        Ids rows(block.begin()+1,block.end());
        if(eos<w.rows())rows.push_back(eos);
        for(auto i=history.rbegin();i!=history.rend()&&rows.size()<32;++i)
            if(std::find(rows.begin(),rows.end(),*i)==rows.end())rows.push_back(*i);
        const auto logits=project_columns(w,states,team_,rows);
        for(std::size_t t=0;t+1<block.size();++t){
            const auto score=logits[t][t];
            for(std::size_t j=0;j<rows.size();++j){
                if(logits[t][j]>score||(logits[t][j]==score&&rows[j]<rows[t])){
                    stats.pruned_heads+=states.size()-t-1;
                    ++stats.rejected_by_probe;
                    states.resize(t+1);
                    return;
                }
            }
        }
    }
public:
    explicit PackedPlan(std::size_t threads):team_(threads){}
    void build_index(const PackedDecoder& d,std::size_t budget,bool simd){
        if(index_)throw std::logic_error("index already built");
        index_=std::make_unique<LayeredHead>(head(d),team_,budget,simd);
        bound_=&d;
    }
    std::size_t index_bytes()const{return index_?index_->bytes():0;}
    Ids generate(PackedDecoder& d,std::span<const std::size_t> prompt,std::size_t count,
                 std::size_t eos,bool draft,PlanStats& stats,
                 const std::function<bool(std::size_t)>& emit={}){
        stats={};
        if(bound_&&bound_!=&d)throw std::invalid_argument("index belongs to another decoder");
        if(prompt.empty()||prompt.size()>d.shape_.context||count>d.shape_.context-prompt.size())
            throw std::length_error("generation exceeds context");
        for(auto t:prompt)if(t>=d.shape_.vocab)throw std::out_of_range("invalid prompt token");
        d.reset();
        if(!count)return {};
        try{
            Ids history(prompt.begin(),prompt.end()),out;
            Alignment align;
            Columns states;
            for(std::size_t pos=0;pos<prompt.size();pos+=4){
                const auto width=std::min<std::size_t>(4,prompt.size()-pos);
                states=advance(d,prompt.subspan(pos,width),true,pos+width==prompt.size());
                ++stats.prefill_blocks;
            }
            const auto& w=head(d);
            auto take=[&](std::size_t id){
                history.push_back(id);
                out.push_back(id);
                return (!emit||emit(id))&&id!=eos&&out.size()<count;
            };
            if(!take(winners(w,states,stats).front()))return out;
            while(out.size()<count){
                // First input is the last verified token. An N-position
                // sweep can commit N tokens including a correction or bonus.
                const auto start=d.position_;
                const auto block=draft?align.propose(history,count-out.size(),eos,stats):Ids{out.back()};
                ++stats.decode_blocks;
                states=advance(d,block,false,false);
                probe(w,states,block,history,eos,stats);
                const auto verified=winners(w,states,stats);
                std::size_t used=0,matched=0;
                bool more=true;
                for(std::size_t t=0;t<verified.size();++t){
                    const auto next=verified[t];
                    ++used;
                    const bool hit=t+1<block.size()&&block[t+1]==next;
                    if(hit)++matched;
                    more=take(next);
                    if(!more||!hit)break;
                }
                if(used<block.size()){
                    d.position_=start+used;
                    for(auto& cache:d.caches_)cache.rewind(d.position_);
                }
                align.observe(block.size()-1,matched,stats);
                if(!more)break;
            }
            return out;
        }catch(...){d.reset();throw;}
    }
};
}
