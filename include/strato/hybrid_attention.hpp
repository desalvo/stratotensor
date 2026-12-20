// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/kv_cache.hpp"
#include "strato/packed_columns.hpp"
#include <chrono>
namespace strato {
// Only the submitting thread calls HIP. Helpers read an immutable cache and
// write disjoint queries or heads. Never split the reduction of one head.
class HybridAttention {
    using Clock=std::chrono::steady_clock;
    RowTeam team_;
    std::size_t count_;
    bool tiled_;
    double prefill_=0,decode_=0;
public:
    explicit HybridAttention(std::size_t count):
        team_(std::max<std::size_t>(1,count)),count_(count),
        tiled_(count && kernel_supported(Kernel::avx2)) {}
    bool tiled()const noexcept{return tiled_;}
    std::size_t threads()const noexcept{return count_;}
    double prefill_seconds()const noexcept{return prefill_;}
    double decode_seconds()const noexcept{return decode_;}
    void clear_times()noexcept{prefill_=decode_=0;}
    std::vector<float> step(const KVCache& cache,std::span<const float> q,std::size_t heads){
        const auto start=Clock::now();
        auto out=cache.decode_prefix(q,heads,cache.size(),[&](auto n,auto fn){
            team_.rows(n,checked_product(cache.size(),cache.dim_),fn,2);
        });
        decode_+=std::chrono::duration<double>(Clock::now()-start).count();
        return out;
    }
    void prefill(const KVCache& cache,std::vector<std::vector<float>>& queries,
                 std::size_t heads,std::size_t past){
        if(past>cache.size() || queries.empty() || queries.size()!=cache.size()-past)
            throw std::invalid_argument("attention prefix mismatch");
        const auto start=Clock::now();
        const auto width=checked_product(cache.size(),checked_product(heads,cache.dim_));
        team_.rows(queries.size(),width,[&](std::size_t begin,std::size_t end){
            for(auto t=begin;t<end;++t)
                queries[t]=cache.decode_prefix(queries[t],heads,past+t+1);
        },2);
        prefill_+=std::chrono::duration<double>(Clock::now()-start).count();
    }
};
}
