// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"

namespace strato {
struct PlanStats {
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
}
