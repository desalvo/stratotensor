// SPDX-License-Identifier: EUPL-1.2
#include "strato/gpu_target.hpp"
#ifdef STRATO_HAS_CUDA
#include <cuda_runtime.h>
#else
#include <hip/hip_runtime.h>
#endif
#include "strato/hip_matrix.hpp"
#include "strato/hip_quant.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <charconv>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <utility>
namespace strato {
namespace {
constexpr unsigned block_threads=128;
void check(STRATO_GPU_API(Error_t) code,const char* operation){
    if(code!=STRATO_GPU_API(Success))throw std::runtime_error(std::string(operation)+": "+STRATO_GPU_API(GetErrorString)(code));
}
struct Projection {
    const std::uint8_t* weights;
    std::size_t rows,width,bytes;
    std::uint32_t type;
};
struct Group { Projection part[3]; };
__global__ void packed_gemv(Group group,const float* x,float* y,std::size_t cols){
    // One block per row. All lanes select the same matrix and quantization.
    const auto row=static_cast<std::size_t>(blockIdx.x);
    x+=blockIdx.y*cols;
    y+=blockIdx.y*(group.part[0].rows+group.part[1].rows+group.part[2].rows);
    auto local=row;
    unsigned index=0;
    while(index<2 && local>=group.part[index].rows){
        local-=group.part[index].rows;
        ++index;
    }
    const auto m=group.part[index];
    if(local>=m.rows)return;
    const auto width=m.width,block_bytes=m.bytes;
    const auto type=m.type;
    const auto* data=m.weights+local*(cols/width)*block_bytes;
    const auto lane=threadIdx.x;
    double sum=0;
    for(std::size_t c=lane;c<cols;c+=block_threads){
        const auto w=hip_quant::value(type,data+(c/width)*block_bytes,c%width);
        sum+=static_cast<double>(w)*static_cast<double>(x[c]);
    }
    __shared__ double reduction[block_threads];
    reduction[lane]=sum;
    __syncthreads();
    // Preserve the original pairings at offsets 64, 32, 16, ... 1.
    // The first wave reads four partial sums per lane. Other waves
    // have finished publishing their values before the single barrier.
    static_assert(block_threads==128);
    if(lane<32){
        double v=(reduction[lane]+reduction[lane+64])+
                 (reduction[lane+32]+reduction[lane+96]);
        for(unsigned stride=16;stride;stride/=2)
#ifdef STRATO_HAS_CUDA
            v+=__shfl_down_sync(0xffffffffu,v,stride,32);
#else
            v+=__shfl_down(v,stride,32);
#endif
        if(!lane)y[row]=static_cast<float>(v);
    }
}
}
HipDeviceInfo hip_device_info(int ordinal){
    int count=0;check(STRATO_GPU_API(GetDeviceCount)(&count),"hipGetDeviceCount");
    if(ordinal<0||ordinal>=count)throw std::invalid_argument("GPU device ordinal unavailable");
    check(STRATO_GPU_API(SetDevice)(ordinal),"hipSetDevice");
#ifdef STRATO_HAS_CUDA
    cudaDeviceProp prop{};
#else
    hipDeviceProp_t prop{};
#endif
    check(STRATO_GPU_API(GetDeviceProperties)(&prop,ordinal),"hipGetDeviceProperties");
#ifdef STRATO_HAS_CUDA
    std::string architecture="sm_"+std::to_string(prop.major)+std::to_string(prop.minor);
    if(std::string(prop.name).find("GB10")==std::string::npos)
        throw std::invalid_argument("CUDA trial requires GB10");
#else
    std::string architecture(prop.gcnArchName);
    architecture=architecture.substr(0,architecture.find(':'));
#endif
    if(architecture!=STRATO_GPU_ARCH)throw std::invalid_argument("accelerator architecture mismatch");
    if(prop.warpSize!=32||prop.maxThreadsPerBlock<static_cast<int>(block_threads)||prop.maxGridSize[0]<1000000)
        throw std::invalid_argument("GPU device limits incompatible with preview");
    HipDeviceInfo info{ordinal,0,0,std::move(architecture),0,0};
    check(STRATO_GPU_API(RuntimeGetVersion)(&info.runtime_version),"hipRuntimeGetVersion");
    check(STRATO_GPU_API(DriverGetVersion)(&info.driver_version),"hipDriverGetVersion");
    check(STRATO_GPU_API(MemGetInfo)(&info.free_bytes,&info.total_bytes),"hipMemGetInfo");
    return info;
}
struct HipProjectionContext::Impl {
    HipDeviceInfo info;
    std::size_t budget,weight_bytes=0,workspace=0,max_input,max_output;
    float* input=nullptr;
    float* output=nullptr;
    std::size_t width=1;
    bool poisoned=false;
    std::uint64_t completed=0,launches=0;
    Impl(int ordinal,std::size_t cap,std::size_t in_count,std::size_t out_count)
        :info(hip_device_info(ordinal)),budget(cap),max_input(in_count),max_output(out_count){
        if(!budget||budget>info.free_bytes||!in_count||!out_count||in_count>131072||out_count>1000000)
            throw std::invalid_argument("invalid GPU device budget or workspace shape");
        // Recheck in this context after the separate free-memory probe has exited.
        if(const char* raw=std::getenv("STRATO_GPU_RESERVE_MIB")){
            std::size_t reserve=0;
            const auto end=raw+std::strlen(raw);
            const auto result=std::from_chars(raw,end,reserve);
            if(result.ec!=std::errc{}||result.ptr!=end||reserve>1048576||
               reserve>(info.free_bytes-budget)/(1024*1024))
                throw std::invalid_argument("GPU memory reserve unavailable");
        }
        const auto ib=checked_product(in_count,sizeof(float)),ob=checked_product(out_count,sizeof(float));
        if(ib>budget||ob>budget-ib)throw std::length_error("GPU workspace exceeds device budget");
        width=std::min(HipPackedMatrix::tile,budget/(ib+ob));
        workspace=width*(ib+ob);
        try{
            check(STRATO_GPU_API(Malloc)(reinterpret_cast<void**>(&input),ib*width),"GPU input workspace");
            check(STRATO_GPU_API(Malloc)(reinterpret_cast<void**>(&output),ob*width),"GPU output workspace");
        }catch(...){release(input);release(output);throw;}
    }
    ~Impl(){release(input);release(output);}
    void activate(){
        if(poisoned)throw std::runtime_error("GPU context failed; restart the worker");
        try{check(STRATO_GPU_API(SetDevice)(info.ordinal),"hipSetDevice");}
        catch(...){poisoned=true;throw;}
    }
    void release(void* ptr)noexcept{
        if(ptr&&STRATO_GPU_API(SetDevice)(info.ordinal)==STRATO_GPU_API(Success))(void)STRATO_GPU_API(Free)(ptr);
    }
    void* upload(std::span<const std::uint8_t> data){
        if(data.empty()||data.size()>budget-workspace-weight_bytes)
            throw std::length_error("GPU packed matrices exceed device budget");
        activate();void* ptr=nullptr;
        try{
            check(STRATO_GPU_API(Malloc)(&ptr,data.size()),"GPU packed weights");
            check(STRATO_GPU_API(Memcpy)(ptr,data.data(),data.size(),STRATO_GPU_API(MemcpyHostToDevice)),"GPU weight upload");
        }catch(...){poisoned=true;release(ptr);throw;}
        weight_bytes+=data.size();
        return ptr;
    }
};
HipProjectionContext::HipProjectionContext(int ordinal,std::size_t budget,std::size_t max_input,std::size_t max_output)
    :p_(std::make_unique<Impl>(ordinal,budget,max_input,max_output)){}
HipProjectionContext::~HipProjectionContext()=default;
const HipDeviceInfo& HipProjectionContext::device()const noexcept{return p_->info;}
std::size_t HipProjectionContext::device_weight_bytes()const noexcept{return p_->weight_bytes;}
std::uint64_t HipProjectionContext::launches()const noexcept{return p_->launches;}
std::uint64_t HipProjectionContext::completed()const noexcept{return p_->completed;}
std::size_t HipProjectionContext::workspace_bytes()const noexcept{return p_->workspace;}
std::size_t HipProjectionContext::budget_bytes()const noexcept{return p_->budget;}
struct HipPackedMatrix::Buffer {
    std::shared_ptr<HipProjectionContext> context;
    void* data;
    std::size_t size;
    Buffer(std::shared_ptr<HipProjectionContext> c,std::span<const std::uint8_t> payload)
        :context(std::move(c)),data(context->p_->upload(payload)),size(payload.size()){}
    ~Buffer(){context->p_->release(data);context->p_->weight_bytes-=size;}
};
HipPackedMatrix::HipPackedMatrix()=default;
HipPackedMatrix::HipPackedMatrix(PackedMatrix host):host_(std::move(host)){}
HipPackedMatrix::HipPackedMatrix(PackedMatrix host,std::shared_ptr<HipProjectionContext> context)
    :host_(std::move(host)),context_(std::move(context)){
    if(!context_||host_.empty()||host_.cols()>context_->p_->max_input||host_.rows()>context_->p_->max_output)
        throw std::invalid_argument("GPU packed matrix shape/workspace");
    device_=std::make_unique<Buffer>(context_,host_.payload());
}
HipPackedMatrix::~HipPackedMatrix()=default;
HipPackedMatrix::HipPackedMatrix(HipPackedMatrix&&)noexcept=default;
HipPackedMatrix& HipPackedMatrix::operator=(HipPackedMatrix&&)noexcept=default;
std::vector<float> HipPackedMatrix::matvec(std::span<const float> x)const{
    if(!device_)return host_.matvec(x);
    auto result=group(x);
    return std::move(result[0]);
}
HipPackedMatrix::Outputs HipPackedMatrix::group(std::span<const float> x,
        const HipPackedMatrix* second,const HipPackedMatrix* third)const{
    return std::move(batch({std::vector<float>(x.begin(),x.end())},second,third).front());
}
std::vector<HipPackedMatrix::Outputs> HipPackedMatrix::batch(const Columns& inputs,
        const HipPackedMatrix* second,const HipPackedMatrix* third)const{
    if(inputs.empty()||inputs.size()>tile)throw std::invalid_argument("GPU tile size");
    const auto& x=inputs.front();
    const HipPackedMatrix* matrices[]{this,second,third};
    const unsigned count=third?3u:(second?2u:1u);
    std::size_t rows_total=0;
    bool shared=device_!=nullptr;
    for(unsigned i=0;i<count;++i){
        auto m=matrices[i];
        if(!m||m->empty()||x.size()!=m->cols())throw std::invalid_argument("GPU group shape");
        shared=shared && m->device_ && m->context_==context_;
        rows_total+=m->rows();
    }
    const auto n=inputs.size();
    std::vector<Outputs> result(n);
    if(!shared||rows_total>context_->p_->max_output||n>context_->p_->width){
        for(std::size_t t=0;t<n;++t)
            for(unsigned i=0;i<count;++i)result[t][i]=matrices[i]->matvec(inputs[t]);
        return result;
    }
    std::vector<float> flat;
    if(n>1)flat.reserve(n*cols());
    for(const auto& v:inputs){
        if(v.size()!=cols())throw std::invalid_argument("GPU input width");
        for(float a:v)if(!std::isfinite(a))throw std::invalid_argument("nonfinite GPU input");
        if(n>1)flat.insert(flat.end(),v.begin(),v.end());
    }
    const auto& activations=n==1?x:flat;
    Group batch{};
    for(unsigned i=0;i<count;++i){
        const auto& m=*matrices[i];
        const auto layout=ggml_layout(m.host_.ggml_type());
        batch.part[i]={static_cast<const std::uint8_t*>(m.device_->data),m.rows(),layout.width,layout.bytes,m.host_.ggml_type()};
    }
    auto& p=*context_->p_;
    std::vector<float> y(rows_total*n);
    p.activate();
    try{
        check(STRATO_GPU_API(Memcpy)(p.input,activations.data(),activations.size()*sizeof(float),STRATO_GPU_API(MemcpyHostToDevice)),"GPU activation upload");
#ifdef STRATO_HAS_CUDA
        packed_gemv<<<dim3(static_cast<unsigned>(rows_total),static_cast<unsigned>(n)),block_threads>>>(
#else
        hipLaunchKernelGGL(packed_gemv,dim3(static_cast<unsigned>(rows_total),static_cast<unsigned>(n)),dim3(block_threads),0,0,
#endif
                          batch,p.input,p.output,cols());
        check(STRATO_GPU_API(GetLastError)(),"GPU packed GEMV launch");
        // Blocking D2H on the same default stream waits for the entire group.
        check(STRATO_GPU_API(Memcpy)(y.data(),p.output,y.size()*sizeof(float),STRATO_GPU_API(MemcpyDeviceToHost)),"GPU result download");
        for(float a:y)if(!std::isfinite(a))throw std::overflow_error("GPU projection overflow");
        p.completed+=count*n;
        ++p.launches;
    }catch(...){p.poisoned=true;throw;}
    if(count==1&&n==1)result[0][0]=std::move(y);
    else{
        auto start=y.begin();
        for(auto& column:result)for(unsigned i=0;i<count;++i){
            auto end=start+static_cast<std::ptrdiff_t>(matrices[i]->rows());
            column[i].assign(start,end);
            start=end;
        }
    }
    return result;
}
}
