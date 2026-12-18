// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"

namespace strato {
struct PlanStats {
    std::size_t activation_proposed=0,activation_accepted=0;
    std::size_t screened=0,refined=0;
    std::size_t prefill_blocks=0,decode_blocks=0,proposed=0,accepted=0;
    std::size_t rejected_by_probe=0,bridges=0,bridge_accepts=0,pruned_heads=0;
};

// Request-local alignment. One exceptional token (a date, identifier, etc.)
// need not destroy a good copy alignment. After a verified run, try skipping
// the changed source token just once. The replacement is always model output.
class Alignment {
    static constexpr auto none=std::numeric_limits<std::size_t>::max();
    std::size_t cursor_=none;
    std::size_t limit_=3;
    bool bridge_=false;
public:
    using Ids=std::vector<std::size_t>;
    Ids propose(const Ids& history,std::size_t remaining,std::size_t eos,PlanStats& stats){
        const auto n=history.size();
        if(!n||!remaining)throw std::invalid_argument("empty proposal");
        Ids block{history.back()};
        bridge_=cursor_!=none&&cursor_<n-1;
        if(!bridge_){
            cursor_=none;
            // Longest match ending before this suffix, recency breaks ties.
            // Overlapping runs are legal (periodic code and tables).
            std::size_t longest=1;
            for(std::size_t end=n-1;end>longest;--end){
                std::size_t len=0;
                while(len<16&&len<end&&history[n-1-len]==history[end-1-len])++len;
                if(len>longest){longest=len;cursor_=end;}
                if(longest==16)break;
            }
        }
        if(cursor_==none)return block;
        if(bridge_&&remaining>1)++stats.bridges;
        const auto cap=std::min(remaining,limit_+1);
        for(std::size_t i=0;block.size()<cap;++i){
            const auto offset=cursor_+i;
            const auto token=offset<n?history[offset]:block[1+offset-n];
            block.push_back(token);
            if(token==eos)break;
        }
        stats.proposed+=block.size()-1;
        return block;
    }
    void observe(std::size_t proposed,std::size_t matched,PlanStats& stats){
        stats.accepted+=matched;
        if(bridge_&&matched)++stats.bridge_accepts;
        if(!proposed){cursor_=none;limit_=std::min<std::size_t>(3,limit_+1);return;}
        if(!matched){cursor_=none;limit_=1;return;}
        limit_=3;
        if(matched<proposed&&cursor_!=none)cursor_+=matched+1;
        else cursor_=none;
    }
};

// Request-local prediction for digit16. The longest matching suffix votes
// on a continuation. Tied sources may offer only their common prefix.
// Competing trajectories never enter the KV cache. The caller verifies
// every emitted ID with the ordinary digit16 vocabulary projection.
class ConsensusDraft {
    std::size_t penalty_=0;
public:
    using Ids=Alignment::Ids;
    Ids propose(const Ids& history,std::size_t remaining,std::size_t eos,
                PlanStats& stats,bool wide)const{
        const auto n=history.size();
        if(!n||!remaining)throw std::invalid_argument("empty proposal");
        Ids block{history.back()};
        const std::size_t minimum=3+penalty_;
        if(n<=minimum||remaining==1)return block;
        std::size_t best=0,source=0,agree=0;
        // A repeating sequence can extend beyond the observed end.
        auto predicted=[&](std::size_t end,std::size_t i){
            return history[end+i%(n-end)];
        };
        // Bounded scan even for a long nonresident context.
        const auto floor=n>4096?n-4096:minimum-1;
        for(std::size_t end=n-1;end>floor;--end){
            if(history[end-1]!=history.back())continue;
            std::size_t len=1;
            while(len<24&&len<end&&history[n-1-len]==history[end-1-len])++len;
            if(len<minimum||len<best)continue;
            if(len>best){
                best=len;
                source=end;
                agree=len>=12&&wide?7:len>=5?3:1;
            }else{
                for(std::size_t j=0;j<agree;++j)
                    if(predicted(source,j)!=predicted(end,j)){agree=j;break;}
            }
        }
        const auto count=std::min(remaining-1,agree);
        for(std::size_t j=0;j<count;++j){
            block.push_back(predicted(source,j));
            if(block.back()==eos)break;
        }
        // Only widths 1, 2, 3, 4 and 8 have kernels.
        if(block.size()>4&&block.size()<8)block.resize(4);
        stats.proposed+=block.size()-1;
        return block;
    }
    void observe(std::size_t proposed,std::size_t accepted,PlanStats& stats){
        stats.accepted+=accepted;
        if(!proposed)return;
        if(accepted==0)penalty_=std::min<std::size_t>(6,penalty_+2);
        else if(penalty_)--penalty_;
    }
};
}
