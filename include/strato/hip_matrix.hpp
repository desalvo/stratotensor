// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_matrix.hpp"
#if !defined(__CUDACC__) && !defined(__HIPCC__)
#include "strato/host_spill.hpp"
#endif
#include "strato/transformer_ops.hpp"
#include <memory>
#include <array>
#include <string>
#include <string_view>
#include <utility>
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
    // Kernel metadata and logical reads. Hardware bus traffic is not inferred.
    unsigned graph_capacity=0,graph_entries=0;
    std::uint64_t graph_full=0,graph_direct=0,graph_builds=0,graph_tail_full=0,tile_specialized=0;
    unsigned tile_width=0,tile_registers=0,tile_blocks_per_cu=0;
    std::uint64_t tile_local_bytes=0,tile_tails=0,tile_weight_bytes=0,tile_input_values=0,tile_graphs=0;
    std::uint64_t fused=0,paired=0,paired_prefill=0,prefill_fused=0,prefill_positions=0,pipelined=0,syncs=0,graph_runs=0,graph_failures=0,intervals=0;
    std::uint64_t fp32=0,int8_dot=0,wmma=0,checks=0,rejected=0;
    // Non-calibration FP32 calls whose results were retained.
    std::uint64_t fast_used=0,wide_used=0,shared_used=0;
    std::uint64_t reuse_used=0,quad_used=0,stage_used=0,stage_single=0;
    std::uint64_t oct_used=0,stage_quad_used=0,stage_wide_used=0;
    // Dispatches carrying an independent host projection between launch
    // and readback. The second counter is the one-position subset.
    std::uint64_t cpu_overlap=0,cpu_overlap_decode=0;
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
    std::size_t device_only_weight_bytes()const noexcept;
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
    // Lookup tables can be tied to the output projection. Only a pure
    // projection can relinquish its CPU payload after a blocking upload.
    enum class Role { lookup, projection };
    HipPackedMatrix(PackedMatrix host,std::shared_ptr<HipProjectionContext> context,Role role=Role::lookup);
    ~HipPackedMatrix();
    HipPackedMatrix(HipPackedMatrix&&)noexcept;
    HipPackedMatrix& operator=(HipPackedMatrix&&)noexcept;
    HipPackedMatrix(const HipPackedMatrix&)=delete;
    HipPackedMatrix& operator=(const HipPackedMatrix&)=delete;
    bool can_prune_prefill()const noexcept;
    bool empty()const noexcept{return !device_ && host_.empty();}
    std::size_t rows()const noexcept;
    std::size_t cols()const noexcept;
    std::size_t storage_bytes()const noexcept;
    std::size_t host_storage_bytes()const noexcept{return host_.storage_bytes();}
    std::vector<float> row(std::size_t r)const{return host_.row(r);}
private:
    // The host compiler owns SIMD dispatch. Keep the CPU-only constructor
    // and its callback out of the device compiler's translation unit.
    using Spill=void(const PackedMatrix&,std::span<const std::span<const float>>,std::span<Outputs>,std::size_t);
    Spill* spill_=nullptr;
    bool threaded_=false;
    HipPackedMatrix(Spill&,PackedMatrix,bool);
    struct Pending;
    std::uint32_t ggml_type()const noexcept;
    std::vector<Outputs> project_views(std::span<const std::span<const float>>,const HipPackedMatrix*,
                                       const HipPackedMatrix*,const Pending* pending=nullptr)const;
    bool fused_batch(std::span<const std::span<const float>>,const HipPackedMatrix&,const HipPackedMatrix&,Columns&)const;
public:
    Columns feed_forward_batch(const Columns&,const HipPackedMatrix&,const HipPackedMatrix&)const;
    std::vector<float> feed_forward(std::span<const float>,const HipPackedMatrix&,const HipPackedMatrix&)const;
    std::vector<float> matvec(std::span<const float> x)const;
};

namespace hip_detail {
// Capture the checked layout before upload. The transfer must have completed
// successfully before releasing the owning vector or its mapped slice.
struct UploadedProjection {
    std::size_t rows,cols,size;
    std::uint32_t type;
    bool device_only;
    void* data;
    template<class Upload>
    UploadedProjection(PackedMatrix& host,HipPackedMatrix::Role role,Upload upload)
        :rows(host.rows()),cols(host.cols()),size(host.storage_bytes()),type(host.ggml_type()),
         device_only(role==HipPackedMatrix::Role::projection),data(upload(host.payload())){
        if(!data)throw std::runtime_error("missing GPU weight allocation");
        if(device_only)host=PackedMatrix{};
    }
};

// The unfused feed-forward path owns both outputs. Reuse the gate and
// release its peer before projecting down, including on partial offload.
inline std::vector<float> consume_gate(HipPackedMatrix::Outputs pair){
    swiglu_inplace(pair[0],pair[1]);
    return std::move(pair[0]);
}

#if !defined(__CUDACC__) && !defined(__HIPCC__)
// Only the submitting thread enters the host callback. Four prompt positions
// share one pass over the packed blocks without copying the input tile.
inline void spill(const PackedMatrix& w,std::span<const std::span<const float>> inputs,
                  std::span<HipPackedMatrix::Outputs> result,std::size_t slot){
    if(inputs.empty()||inputs.size()>HipPackedMatrix::tile||result.size()!=inputs.size()||slot>=3)
        throw std::invalid_argument("invalid GPU spill tile");
    if(inputs.size()==1&&host_spill_threads()==1){
        result[0][slot]=w.matvec(inputs.front());
        return;
    }
    auto& team=host_spill_team();
    for(std::size_t t=0;t<inputs.size();t+=4){
        auto stripe=project_columns(w,inputs.subspan(t,std::min<std::size_t>(4,inputs.size()-t)),team);
        for(std::size_t j=0;j<stripe.size();++j)result[t+j][slot]=std::move(stripe[j]);
    }
}

} // namespace hip_detail

inline HipPackedMatrix::HipPackedMatrix(PackedMatrix host)
    :HipPackedMatrix(hip_detail::spill,std::move(host),host_spill_threads()>1){}

namespace hip_detail {
#endif

// A null context denotes a CPU matrix. In exact mode Q and V may share a
// launch even when K stays on the CPU. Preserve their original output slots.
struct Placement {
    const void* context;
    std::size_t rows;
    std::size_t slot=0;
};
inline void group_resident(std::span<Placement> parts,std::size_t capacity){
    if(parts.size()==3 && parts[0].context && !parts[1].context &&
       parts[0].context==parts[2].context && parts[0].rows<=capacity &&
       parts[2].rows<=capacity-parts[0].rows)
        std::swap(parts[1],parts[2]);
}
inline std::size_t group_size(std::span<const Placement> parts,std::size_t capacity){
    if(parts.empty())throw std::invalid_argument("empty GPU placement");
    if(!parts.front().context)return 1;
    std::size_t count=0;
    for(auto part:parts){
        if(part.context!=parts.front().context||part.rows>capacity)break;
        capacity-=part.rows;
        ++count;
    }
    if(!count)throw std::invalid_argument("GPU projection exceeds workspace");
    return count;
}

// Only independent Q/K/V or gate/up projections can share a launch.
// The GPU group must fit as a whole. Leave the existing order untouched
// on failure, including when two contexts are present. The product floor
// is a work threshold, never proof that concurrency improves throughput.
inline std::size_t overlap_group(std::span<Placement> parts,std::size_t cols,std::size_t capacity){
    if(parts.size()<2||parts.size()>3||!cols)return 0;
    std::array<Placement,3> ordered{};
    std::size_t gpu=0,device_needed=1+65535/cols,host_needed=device_needed;
    for(const auto part:parts){
        if(!part.rows)return 0;
        if(!part.context){
            host_needed-=std::min(host_needed,part.rows);
            continue;
        }
        if((gpu&&part.context!=ordered[0].context)||part.rows>capacity)return 0;
        device_needed-=std::min(device_needed,part.rows);
        capacity-=part.rows;
        ordered[gpu++]=part;
    }
    if(device_needed||host_needed)return 0;
    auto next=gpu;
    for(const auto part:parts)if(!part.context)ordered[next++]=part;
    std::copy_n(ordered.begin(),parts.size(),parts.begin());
    return gpu;
}

// No helper thread may touch the GPU API. After an asynchronous launch the
// owner can finish CPU work before waiting. A failed CPU job must still
// drain the device before any mapped buffer can be released or reused.
template<class Work,class Wait>
inline void finish_overlap(Work&& work,Wait&& wait){
    try{work();}
    catch(...){wait();throw;}
    wait();
}

// The wide candidate has the same 128-lane reduction as the baseline.
// Keep it opt-in outside gfx1151 until measured on the additional devices.
inline bool wide_prefill(std::string_view architecture,const char* setting)noexcept{
    if(setting && std::string_view(setting)=="0")return false;
    return architecture=="gfx1151" || (setting && std::string_view(setting)=="1");
}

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
