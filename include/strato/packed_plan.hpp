// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/decoder.hpp"
#include "strato/layered_head.hpp"
#include <memory>
#include <unordered_map>
#include "strato/digit_panel.hpp"
#include "strato/activation_draft.hpp"

namespace strato {
class PackedPlan {
    RowTeam team_;
    std::unique_ptr<LayeredHead> index_;
    const PackedDecoder* bound_=nullptr;
    std::unordered_map<const PackedMatrix*,DigitPanel> panels_;
    bool fine_=false,simd_=false;
    std::size_t panel_bytes_=0,prefill_=4;
    bool vnni_=false;
    std::size_t chunk(std::size_t remaining)const{
        if(prefill_>=64)return std::min(prefill_,remaining);
        return remaining>=prefill_?prefill_:std::min<std::size_t>(remaining,4);
    }
    Columns project(const PackedMatrix& w,const Columns& x){
        DigitPanel::Prepared scratch;
        return project(w,x,scratch);
    }
    Columns project(const PackedMatrix& w,const Columns& x,DigitPanel::Prepared& scratch){
        if(!panels_.empty()){
            auto it=panels_.find(&w);
            if(it!=panels_.end())return fine_?it->second.apply<true>(x,team_,simd_,scratch):
                it->second.apply<false>(x,team_,simd_,scratch);
        }
        // For large or file-backed weights, reuse one matrix before
        // moving to the next. Larger K-quant windows amortize the cost of
        // transposing the inputs and can reuse each block for all positions.
        if(prefill_>=64&&x.size()>4){
#ifdef STRATO_X86_TARGETS
            if(x.size()>=16&&w.vectorized()&&ggml_layout(w.ggml_type()).width==256)
                return project_window(w,x,team_);
#endif
            Columns result;
            result.reserve(x.size());
            for(std::size_t begin=0;begin<x.size();begin+=4){
                auto end=std::min(begin+4,x.size());
                Columns group(x.begin()+static_cast<std::ptrdiff_t>(begin),
                              x.begin()+static_cast<std::ptrdiff_t>(end));
                auto rows=project_columns(w,group,team_);
                for(auto& row:rows)result.emplace_back(std::move(row));
            }
            return result;
        }
        return project_columns(w,x,team_);
    }
    using Ids=Alignment::Ids;
    static constexpr auto none=std::numeric_limits<std::size_t>::max();
    const PackedMatrix& head(const PackedDecoder& d)const{
        return d.weights_.output.empty()?d.weights_.embedding:d.weights_.output;
    }
    Ids winners(const PackedMatrix& w,Columns& states,PlanStats& stats){
        Ids ids;
        if(!index_){
            for(const auto& row:project(w,states))ids.push_back(greedy_token(row));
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
    // Each column owns its own RMS reduction. Keep its scalar ordering
    // and only parallelize independent positions of sufficiently large blocks.
    template<class F> void columns(std::size_t n,std::size_t width,F fn){
        if(simd_&&n>=4&&n*width>=2048)team_.rows(n,65536,fn,4);
        else fn(0,n);
    }
    // Process a causal diagonal, layer by layer. All known prompt positions
    // except the last end at the final K/V, with no vocabulary projection.
    Columns advance(PackedDecoder& d,std::span<const std::size_t> tokens,bool prefill,bool final,
                    ActivationDraft* predictor=nullptr){
        const auto& s=d.shape_;
        const auto dim=s.head_dim();
        Columns x;
        for(auto id:tokens)x.push_back(d.weights_.embedding.row(id));
        // Reuse the same phases across Q, K and all layers in this block.
        std::vector<Rotation> phases;
        const auto pairs=dim/2;
        if(simd_&&dim<=4096){
            phases.reserve(tokens.size()*pairs);
            for(std::size_t t=0;t<tokens.size();++t)
                for(std::size_t j=0;j<pairs;++j)phases.emplace_back(d.position_+t,s.theta,j,dim);
        }
        auto rotate=[&](const auto& col,auto heads,auto p,const auto& weight){
            std::span<const Rotation> row;
            if(!phases.empty())row=std::span<const Rotation>(phases).subspan((p-d.position_)*pairs,pairs);
            return rope(col,heads,dim,dim,p,s.theta,s.interleaved_rope,row,weight,s.epsilon);
        };
        for(std::size_t i=0;i<s.layers;++i){
            if(predictor&&i+1==s.layers)for(const auto& col:x)predictor->stage(col);
            const auto& layer=d.weights_.layers[i];
            auto& cache=d.caches_[i];
            Columns norm(x.size());
            columns(x.size(),s.hidden,[&](std::size_t first,std::size_t end){
                for(auto t=first;t<end;++t)norm[t]=packed_ops::normalize(x[t],layer.attention_norm,s.epsilon,simd_);
            });
            DigitPanel::Prepared attention_input;
            auto k=project(layer.k,norm,attention_input);
            auto v=project(layer.v,norm,attention_input);
            const bool last=prefill&&i+1==s.layers;
            const auto skip=last?tokens.size()-(final?1:0):0;
            if(skip){
                attention_input.width=0;
                x.erase(x.begin(),x.begin()+static_cast<std::ptrdiff_t>(skip));
                norm.erase(norm.begin(),norm.begin()+static_cast<std::ptrdiff_t>(skip));
            }
            Columns attention;
            if(!norm.empty())attention=project(layer.q,norm,attention_input);
            for(std::size_t t=0;t<tokens.size();++t){
                const auto p=d.position_+t;
                cache.append(rotate(k[t],s.kv_heads,p,layer.k_norm),v[t],simd_);
            }
            // The cache is immutable during this barrier. Each query owns one
            // output and can read only the prefix ending at its own position.
            auto attend=[&](std::size_t first,std::size_t last_query){
                for(auto t=first;t<last_query;++t){
                    const auto p=d.position_+skip+t;
                    auto& q=attention[t];
                    const auto rotated=rotate(q,s.heads,p,layer.q_norm);
                    if(simd_&&attention.size()==1){
                        // No nested submission. A single position can instead
                        // split independent heads across the same row team.
                        q=cache.decode_prefix(rotated,s.heads,p+1,[&](auto n,auto fn){
                            team_.rows(n,checked_product(p+1,dim),fn,2);
                        });
                    }else q=cache.decode_prefix(rotated,s.heads,p+1);
                }
            };
            if(simd_&&attention.size()>1)
                team_.rows(attention.size(),checked_product(cache.size(),s.hidden),attend,2);
            else attend(0,attention.size());
            if(x.empty())break;
            auto projected=project(layer.o,attention);
            columns(x.size(),s.hidden,[&](std::size_t first,std::size_t end){
                for(auto t=first;t<end;++t){
                    d.residual(x[t],projected[t]);
                    norm[t]=packed_ops::normalize(x[t],layer.ff_norm,s.epsilon,simd_);
                }
            });
            DigitPanel::Prepared ff_input;
            auto gates=project(layer.gate,norm,ff_input);
            const auto up=project(layer.up,norm,ff_input);
            auto activate=[&](std::size_t first,std::size_t end){
                for(auto t=first;t<end;++t)packed_ops::activate(gates[t],up[t],simd_);
            };
            if(simd_&&x.size()>=2&&s.ff>=512)team_.rows(x.size(),65536,activate,2);
            else activate(0,x.size());
            auto down=project(layer.down,gates);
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
    explicit PackedPlan(std::size_t threads,bool low_latency=false,bool wide_prefill=false,
                        std::size_t window=64)
        :team_(threads,low_latency),prefill_(wide_prefill?window:4){
        if(window!=64&&window!=256)throw std::invalid_argument("invalid packed prefill width");
    }
    void build_index(const PackedDecoder& d,std::size_t budget,bool simd){
        if(bound_)throw std::logic_error("index already built");
        index_=std::make_unique<LayeredHead>(head(d),team_,budget,simd);
        bound_=&d;
    }
    void compile(const PackedDecoder& d,std::size_t budget,bool fine,bool simd){
        if(simd&&!packed_kernel_supported(PackedKernel::avx2))throw std::invalid_argument("AVX2 unavailable");
        if(bound_)throw std::logic_error("already compiled");
        decltype(panels_) compiled;
        std::size_t bytes=0;
        bool complete=true,wide=false;
        auto add=[&](const PackedMatrix& m){
            if(!DigitPanel::supports(m.ggml_type())){complete=false;return;}
            auto [it,inserted]=compiled.try_emplace(&m,m,budget-bytes,simd&&DigitPanel::has_vnni());
            wide|=it->second.wide();
            if(inserted)bytes+=it->second.bytes();
        };
        for(auto& l:d.weights_.layers){
            add(l.q);add(l.k);add(l.v);add(l.o);add(l.gate);add(l.up);add(l.down);
        }
        // Bound extra transient memory independently of the context length.
        // Mixed layers keep four positions for the ordinary matrix path.
        const bool eight=complete&&simd&&d.shape_.hidden<=4096&&d.shape_.ff<=16384;
        add(head(d));
        if(compiled.empty())throw std::invalid_argument("no eligible quantized matrices");
        panels_=std::move(compiled);
        panel_bytes_=bytes;
        prefill_=eight?8:4;
        vnni_=wide;
        fine_=fine;
        simd_=simd;
        bound_=&d;
    }
    std::size_t prefill_width()const{return prefill_;}
    bool uses_vnni()const{return vnni_;}
    std::size_t index_bytes()const{return index_?index_->bytes():panel_bytes_;}
    // Emit one row per supplied prefix, bypassing argmax and EOS. All
    // positions use causal attention, including prompt-interior logits.
    template<class Sink>
    void teacher_force(PackedDecoder& d,std::span<const std::size_t> tokens,Sink sink){
        if(index_||(bound_&&bound_!=&d))throw std::invalid_argument("invalid scoring plan");
        if(tokens.empty()||tokens.size()>d.shape_.context)throw std::length_error("scoring context");
        for(auto id:tokens)if(id>=d.shape_.vocab)throw std::out_of_range("scoring token");
        d.reset();
        try{
            for(std::size_t pos=0;pos<tokens.size();){
                const auto n=tokens.size()-pos;
                const auto width=panels_.contains(&head(d))&&d.shape_.vocab<=65536?
                    chunk(n):std::min<std::size_t>(4,n);
                auto block=tokens.subspan(pos,width);
                pos+=width;
                auto states=advance(d,block,false,false);
                auto logits=project(head(d),states);
                for(auto& row:logits)sink(row);
            }
        }catch(...){d.reset();throw;}
        d.reset();
    }
    Ids generate(PackedDecoder& d,std::span<const std::size_t> prompt,std::size_t count,
                 std::size_t eos,bool draft,PlanStats& stats,
                 const std::function<bool(std::size_t)>& emit={},bool activation=false){
        return continue_prompt(d,prompt,count,eos,draft,stats,emit,activation,0);
    }
    struct Branch {
        Ids tokens;
        std::size_t reused=0;
        PlanStats stats;
    };
    // A single caller and a single, self-contained group. Lexicographic
    // order visits every prefix subtree contiguously, so the previous
    // branch alone holds the complete prefix required by the next one.
    std::vector<Branch> branches(PackedDecoder& d,const std::vector<Ids>& prompts,
                                 std::size_t count,std::size_t eos,bool draft,bool share=true){
        d.reset();
        try{
            if(prompts.empty()||prompts.size()>16||!count||count>256||prompts.size()*count>1024)
                throw std::length_error("branch limits");
            if(bound_!=&d||!fine_)throw std::invalid_argument("branches require digit16");
            std::vector<std::size_t> order;
            for(const auto& ids:prompts){
                if(ids.empty()||ids.size()>d.shape_.context||count>d.shape_.context-ids.size())
                    throw std::length_error("branch context");
                for(auto id:ids)if(id>=d.shape_.vocab)throw std::out_of_range("branch ID");
                order.push_back(order.size());
            }
            std::stable_sort(order.begin(),order.end(),[&](auto a,auto b){return prompts[a]<prompts[b];});
            std::vector<Branch> replies(prompts.size());
            const Ids* prior=nullptr;
            for(auto i:order){
                const auto& ids=prompts[i];
                auto& row=replies[i];
                auto& keep=row.reused;
                if(share&&prior){
                    // Never reuse generated positions. Replay the last
                    // prompt token even on an exact duplicate to get logits.
                    const auto limit=std::min(prior->size(),ids.size()-1);
                    while(keep<limit&&ids[keep]==(*prior)[keep])++keep;
                }
                row.tokens=continue_prompt(d,ids,count,eos,draft,row.stats,{},false,keep);
                prior=&ids;
            }
            d.reset();
            return replies;
        }catch(...){d.reset();throw;}
    }
private:
    Ids continue_prompt(PackedDecoder& d,std::span<const std::size_t> prompt,std::size_t count,
                std::size_t eos,bool draft,PlanStats& stats,
                const std::function<bool(std::size_t)>& emit,bool activation,std::size_t keep){
        stats={};
        const bool consensus=draft&&!panels_.empty();
        if(activation&&!consensus)throw std::invalid_argument("activation requires draft");
        if(consensus&&!fine_)throw std::invalid_argument("digit draft requires digit16");
        if(bound_&&bound_!=&d)throw std::invalid_argument("index belongs to another decoder");
        if(prompt.empty()||prompt.size()>d.shape_.context||count>d.shape_.context-prompt.size())
            throw std::length_error("generation exceeds context");
        for(auto t:prompt)if(t>=d.shape_.vocab)throw std::out_of_range("invalid prompt token");
        if(!keep)d.reset();
        else{
            if(keep>=prompt.size()||keep>d.position_||activation)throw std::logic_error("invalid branch");
            for(auto& cache:d.caches_)cache.rewind(keep);
            d.position_=keep;
        }
        if(!count)return {};
        try{
            Ids history(prompt.begin(),prompt.end()),out;
            Alignment align;
            ConsensusDraft candidates;
            auto predictor=activation?std::make_unique<ActivationDraft>():nullptr;
            const auto& w=head(d);
            const bool wide=prefill_==8&&panels_.contains(&w)&&w.rows()<=65536;
            Columns states;
            for(std::size_t pos=keep;pos<prompt.size();){
                const auto width=chunk(prompt.size()-pos);
                states=advance(d,prompt.subspan(pos,width),true,pos+width==prompt.size(),predictor.get());
                if(predictor)predictor->commit(width);
                pos+=width;
                ++stats.prefill_blocks;
            }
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
                auto block=consensus?candidates.propose(history,count-out.size(),eos,stats,wide):
                    draft?align.propose(history,count-out.size(),eos,stats):Ids{out.back()};
                const bool latent=predictor&&predictor->propose(history,count-out.size(),block,stats);
                ++stats.decode_blocks;
                states=advance(d,block,false,false,predictor.get());
                if(!consensus)probe(w,states,block,history,eos,stats);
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
                if(predictor)predictor->commit(used);
                if(latent){
                    predictor->observe(matched!=0,stats);
                    stats.accepted+=matched;
                }else if(consensus)candidates.observe(block.size()-1,matched,stats);
                else align.observe(block.size()-1,matched,stats);
                if(!more)break;
            }
            return out;
        }catch(...){d.reset();throw;}
    }
};
}
