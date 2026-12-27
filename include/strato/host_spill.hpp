// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_columns.hpp"

namespace strato {
// Only the submitting C++ thread calls the CPU projection callback. Install a
// team for one decoder lifetime and restore the previous binding on unwind.
// No thread pool is constructed by an idle GPU-only worker.
class HostSpill {
    inline static thread_local HostSpill* active_=nullptr;
    HostSpill* previous_;
    std::size_t count_;
    std::unique_ptr<RowTeam> team_;
public:
    explicit HostSpill(std::size_t count):previous_(active_),count_(count){
        if(!count||count>8||count>row_team_limit())
            throw std::invalid_argument("invalid host spill thread count");
        active_=this;
    }
    HostSpill(const HostSpill&)=delete;
    HostSpill& operator=(const HostSpill&)=delete;
    ~HostSpill(){active_=previous_;}
    friend std::size_t host_spill_threads() noexcept;
    friend RowTeam& host_spill_team();
};
inline std::size_t host_spill_threads() noexcept {
    return HostSpill::active_?HostSpill::active_->count_:1;
}
inline RowTeam& host_spill_team(){
    auto* owner=HostSpill::active_;
    if(!owner||owner->count_==1){
        static thread_local RowTeam serial(1);
        return serial;
    }
    if(!owner->team_)owner->team_=std::make_unique<RowTeam>(owner->count_,true);
    return *owner->team_;
}
}
