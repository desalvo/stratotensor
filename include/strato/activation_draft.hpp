// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/verified_draft.hpp"

namespace strato {
// Associate a pre-final residual at i with the next two observed IDs.
// At query time the first of those IDs is already a verified prediction.
// Nothing is learned across requests. Uncommitted block positions are staged
// separately so a rejected suffix cannot evict older committed transitions.
class ActivationDraft {
    static constexpr std::size_t capacity=256,features=128;
    using Sketch=std::array<float,features>;
    std::vector<Sketch> ring_=std::vector<Sketch>(capacity);
    std::array<Sketch,8> pending_{};
    std::size_t size_=0,staged_=0,cooldown_=0,misses_=0;
public:
    using Ids=Alignment::Ids;
    void stage(std::span<const float> residual){
        if(residual.empty()||staged_>=pending_.size())throw std::logic_error("activation block");
        auto& key=pending_[staged_++];
        const auto count=std::min(features,residual.size());
        double norm=0;
        key.fill(0);
        for(std::size_t j=0;j<count;++j){
            double x=residual[j*residual.size()/count];
            key[j]=static_cast<float>(x);
            norm+=x*x;
        }
        if(!std::isfinite(norm))throw std::overflow_error("activation norm");
        if(norm>0){
            const auto inv=1.0/std::sqrt(norm);
            for(auto& x:key)x=static_cast<float>(x*inv);
        }
    }
    void commit(std::size_t used){
        if(!used||used>staged_)throw std::logic_error("activation commit");
        for(std::size_t i=0;i<used;++i)ring_[size_++%capacity]=pending_[i];
        staged_=0;
    }
    bool propose(const Ids& history,std::size_t remaining,Ids& block,PlanStats& stats){
        if(history.size()!=size_+1||staged_)throw std::logic_error("activation alignment");
        if(cooldown_){--cooldown_;return false;}
        if(block.size()!=1||remaining<2||size_<2)return false;
        const auto& query=ring_[(size_-1)%capacity];
        const auto first=size_>capacity?size_-capacity:0;
        const auto none=std::numeric_limits<std::size_t>::max();
        std::size_t token=none,second=none;
        float best=0,runner=0;
        // A changed final ID requires two agreeing close contexts. When
        // the ID matches, permit a single isolated nearest neighbour.
        bool same=false;
        for(auto end=size_-1;end>first;--end){
            const auto& key=ring_[(end-1)%capacity];
            float dot=0;
            for(std::size_t j=0;j<features;++j)dot+=key[j]*query[j];
            bool match=history[end]==history.back();
            if(dot<(match?0.68f:0.91f))continue;
            const auto score=dot+(match?0.12f:0.0f);
            if(score>best){
                runner=best;second=token;
                best=score;token=history[end+1];same=match;
            }else if(score>runner){
                runner=score;second=history[end+1];
            }
        }
        if(token==none||(token!=second&&(!same||best-runner<0.06f)))return false;
        block.push_back(token);
        ++stats.proposed;
        ++stats.activation_proposed;
        return true;
    }
    void observe(bool hit,PlanStats& stats){
        if(hit){++stats.activation_accepted;misses_=0;}
        else{
            misses_=std::min<std::size_t>(misses_+1,4);
            cooldown_=std::size_t{1}<<misses_;
        }
    }
};
}
