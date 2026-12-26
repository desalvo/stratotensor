// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_matrix.hpp"
#include <memory>
#include <array>
#include <string>
namespace strato {
// Only the opt-in GPU targets link this implementation. The
// portable CPU library/ABI has no ROCm dependency. Single-owner execution:
// each context belongs to one serial decoder, never shared across threads.
struct HipDeviceInfo {
    int ordinal, runtime_version, driver_version;
    std::string architecture;
    std::size_t free_bytes,total_bytes;
};
HipDeviceInfo hip_device_info(int ordinal);
struct HipCounters {
    std::uint64_t fused=0,prefill_fused=0,prefill_positions=0,pipelined=0,syncs=0,graph_runs=0,graph_failures=0,intervals=0;
    std::uint64_t fp32=0,int8_dot=0,wmma=0,checks=0,rejected=0;
    // Non-calibration FP32 calls whose results were retained.
    std::uint64_t fast_used=0,wide_used=0,shared_used=0;
    std::uint64_t reuse_used=0,quad_used=0,stage_used=0,stage_single=0;
    std::uint64_t oct_used=0,stage_quad_used=0,stage_wide_used=0;
    double event_seconds=0;
};
class HipProjectionContext {
    struct Impl;
    std::unique_ptr<Impl> p_;
    friend class HipPackedMatrix;
public:
    HipProjectionContext(int ordinal,std::size_t budget,std::size_t max_input,std::size_t max_output,bool precision_trial=false);
    ~HipProjectionContext();
    HipProjectionContext(const HipProjectionContext&)=delete;
    HipProjectionContext& operator=(const HipProjectionContext&)=delete;
    const HipDeviceInfo& device()const noexcept;
    std::size_t device_weight_bytes()const noexcept;
    std::uint64_t launches()const noexcept;
    std::uint64_t completed()const noexcept;
    bool mapped_input()const noexcept;
    bool mapped_output()const noexcept;
    std::uint64_t wave_launches()const noexcept;
    std::uint64_t grouped_launches()const noexcept;
    HipCounters counters()const noexcept;
    double submit_seconds()const noexcept;
    double wait_seconds()const noexcept;
    double upload_seconds()const noexcept;
    double compute_return_seconds()const noexcept;
    std::size_t workspace_bytes()const noexcept;
    std::size_t budget_bytes()const noexcept;
};
class HipPackedMatrix {
    struct Buffer;
    PackedMatrix host_;
    std::shared_ptr<HipProjectionContext> context_;
    std::unique_ptr<Buffer> device_;
public:
    using Outputs=std::array<std::vector<float>,3>;
    static constexpr std::size_t tile=16;
    using Columns=std::vector<std::vector<float>>;
    std::vector<Outputs> batch(const Columns&,const HipPackedMatrix* second=nullptr,
                               const HipPackedMatrix* third=nullptr)const;
    Outputs group(std::span<const float> x,const HipPackedMatrix* second=nullptr,
                  const HipPackedMatrix* third=nullptr)const;
    HipPackedMatrix();
    explicit HipPackedMatrix(PackedMatrix host);
    HipPackedMatrix(PackedMatrix host,std::shared_ptr<HipProjectionContext> context);
    ~HipPackedMatrix();
    HipPackedMatrix(HipPackedMatrix&&)noexcept;
    HipPackedMatrix& operator=(HipPackedMatrix&&)noexcept;
    HipPackedMatrix(const HipPackedMatrix&)=delete;
    HipPackedMatrix& operator=(const HipPackedMatrix&)=delete;
    bool can_prune_prefill()const noexcept;
    bool empty()const noexcept{return host_.empty();}
    std::size_t rows()const noexcept{return host_.rows();}
    std::size_t cols()const noexcept{return host_.cols();}
    std::size_t storage_bytes()const noexcept{return host_.storage_bytes();}
    std::vector<float> row(std::size_t r)const{return host_.row(r);}
private:
    std::vector<Outputs> project_views(std::span<const std::span<const float>>,const HipPackedMatrix*,const HipPackedMatrix*)const;
    bool fused_batch(std::span<const std::span<const float>>,const HipPackedMatrix&,const HipPackedMatrix&,Columns&)const;
public:
    Columns feed_forward_batch(const Columns&,const HipPackedMatrix&,const HipPackedMatrix&)const;
    std::vector<float> feed_forward(std::span<const float>,const HipPackedMatrix&,const HipPackedMatrix&)const;
    std::vector<float> matvec(std::span<const float> x)const;
};

namespace hip_detail {
// A projection writes position-major columns, each containing up to three
// matrices. Consume a synchronized mapped allocation before the next dispatch.
// Every returned vector has its own storage, including on an FP64 retry.
inline void split_projection(std::span<const float> data,std::span<const std::size_t> rows,
                             std::span<HipPackedMatrix::Outputs> result){
    if(rows.empty()||rows.size()>3)throw std::invalid_argument("GPU output count");
    for(auto& column:result)for(std::size_t i=0;i<rows.size();++i){
        if(!rows[i]||rows[i]>data.size())throw std::invalid_argument("GPU output truncated");
        const auto values=data.first(rows[i]);
        column[i].assign(values.begin(),values.end());
        data=data.subspan(rows[i]);
    }
    if(!data.empty())throw std::invalid_argument("GPU output surplus");
}
}
}
