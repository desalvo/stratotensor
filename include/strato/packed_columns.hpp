// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_matrix.hpp"
#include <condition_variable>
#include <exception>
#include <functional>
#include <mutex>
#include <atomic>

namespace strato {
// Keep portable 1..8 profiles valid even when hardware_concurrency returns zero.
// Studio additionally restricts requests to the CPUs available to its process.
inline std::size_t row_team_limit() noexcept {
    return std::max<std::size_t>(8, cpu_threads());
}
// Single submitting thread. Each row, including its reduction, has exactly
// one owner. A failed projection joins every reader before propagating errors.
class RowTeam {
    std::mutex lock_;
    std::condition_variable work_,complete_;
    std::vector<std::thread> threads_;
    std::function<void(std::size_t)> job_;
    std::exception_ptr error_;
    std::size_t epoch_=0,waiting_=0;
    bool stop_=false;
    void run(std::size_t id){
        std::unique_lock lock(lock_);
        std::size_t seen=0;
        for(;;){
            work_.wait(lock,[&]{return stop_||seen!=epoch_;});
            if(stop_)return;
            seen=epoch_;
            lock.unlock();
            std::exception_ptr failure;
            try{job_(id);}catch(...){failure=std::current_exception();}
            lock.lock();
            if(failure)error_=failure;
            if(!--waiting_)complete_.notify_one();
        }
    }
#if defined(STRATO_X86_TARGETS) && defined(__cpp_lib_atomic_wait)
    // A single producer and one helper alternate ownership. No job can
    // be replaced until the helper publishes idle. Bit 2 marks a parked
    // peer so the common short handoff does not need a wake syscall.
    enum : unsigned { idle=0, busy=1, quit=2, parked=4 };
    alignas(64) std::atomic<unsigned> phase_{idle};
    bool paired_=false;
    void publish(unsigned next){
        if(phase_.exchange(next,std::memory_order_release)&parked)phase_.notify_one();
    }
    unsigned await_change(unsigned from){
        for(int i=0;i<2048;++i){
            auto v=phase_.load(std::memory_order_acquire);
            if(v!=from)return v;
            _mm_pause();
        }
        auto expected=from;
        if(!phase_.compare_exchange_strong(expected,from|parked,std::memory_order_acq_rel))
            return expected;
        phase_.wait(from|parked,std::memory_order_acquire);
        return phase_.load(std::memory_order_acquire);
    }
    void partner(){
        while((await_change(idle)&~parked)==busy){
            try{job_(1);}catch(...){error_=std::current_exception();}
            publish(idle);
        }
    }
#endif
    void close(){
#if defined(STRATO_X86_TARGETS) && defined(__cpp_lib_atomic_wait)
        if(paired_){
            publish(quit);
            for(auto& thread:threads_)thread.join();
            return;
        }
#endif
        {std::lock_guard lock(lock_);stop_=true;}
        work_.notify_all();
        for(auto& thread:threads_)thread.join();
    }
public:
    explicit RowTeam(std::size_t count,[[maybe_unused]] bool low_latency=false){
        if(!count||count>row_team_limit())throw std::invalid_argument("CPU thread count out of range");
        try{
#if defined(STRATO_X86_TARGETS) && defined(__cpp_lib_atomic_wait)
            if(low_latency&&count==2){
                paired_=true;
                threads_.emplace_back([this]{partner();});
                return;
            }
#endif
            for(std::size_t id=1;id<count;++id)threads_.emplace_back([this,id]{run(id);});
        }catch(...){close();throw;}
    }
    ~RowTeam(){close();}
    RowTeam(const RowTeam&)=delete;
    RowTeam& operator=(const RowTeam&)=delete;
    template<class F> void rows(std::size_t count,std::size_t width,F fn,std::size_t minimum=32){
        if(threads_.empty()||!count||count<minimum||width<65536/count){fn(0,count);return;}
        const auto n=threads_.size()+1;
        auto exec=[&](std::size_t id){fn(count*id/n,count*(id+1)/n);};
#if defined(STRATO_X86_TARGETS) && defined(__cpp_lib_atomic_wait)
        if(paired_){
            job_=exec;
            publish(busy);
            std::exception_ptr failure;
            try{exec(0);}catch(...){failure=std::current_exception();}
            await_change(busy);
            job_={};
            if(error_)failure=std::exchange(error_,{});
            if(failure)std::rethrow_exception(failure);
            return;
        }
#endif
        {
            std::lock_guard lock(lock_);
            job_=exec;
            waiting_=threads_.size();
            ++epoch_;
        }
        work_.notify_all();
        std::exception_ptr failure;
        try{exec(0);}catch(...){failure=std::current_exception();}
        std::unique_lock lock(lock_);
        complete_.wait(lock,[&]{return !waiting_;});
        job_={};
        if(error_)failure=std::exchange(error_,{});
        if(failure)std::rethrow_exception(failure);
    }
};
using Columns=std::vector<std::vector<float>>;
namespace detail {
#ifdef STRATO_X86_TARGETS
// Q4_0/Q8_0 are common at widths not divisible by 256. Fuse the whole
// row rather than crossing the SIMD dispatch boundary for each 32 values.
template<std::size_t N,bool q4>
__attribute__((target("avx2,no-fma"))) inline void short_blocks(
        const std::uint8_t* data,const float* const* x,std::size_t blocks,double* sum){
    constexpr std::size_t bytes=q4?18:34;
    for(std::size_t j=0;j<blocks;++j){
        const auto* b=data+j*bytes;
        const auto d=_mm256_set1_ps(ggml_half(b));
        __m256d acc[N]{};
        for(std::size_t i=0;i<32;i+=8){
            __m256i code;
            if constexpr(q4){
                auto v=ggml_load8(b+2+i%16);
                code=_mm256_sub_epi32(_mm256_and_si256(i<16?v:_mm256_srli_epi32(v,4),
                    _mm256_set1_epi32(15)),_mm256_set1_epi32(8));
            }else{
                code=_mm256_cvtepi8_epi32(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(b+2+i)));
            }
            const auto v=_mm256_mul_ps(d,_mm256_cvtepi32_ps(code));
            for(std::size_t t=0;t<N;++t)acc[t]=ggml_accumulate8(acc[t],v,x[t]+j*32+i);
        }
        for(std::size_t t=0;t<N;++t){
            alignas(32) double elem[4];
            _mm256_store_pd(elem,acc[t]);
            sum[t]+=elem[0]+elem[1]+elem[2]+elem[3];
        }
    }
}
#endif
template<std::size_t N,class Input> inline void project_rows(const PackedMatrix& w,
        const Input& input,Columns& out,RowTeam& team,std::span<const std::size_t> subset){
    const auto layout=ggml_layout(w.ggml_type());
    const auto blocks=w.cols()/layout.width;
    const auto* base=w.payload().data();
    const float* x[N];
    for(std::size_t t=0;t<N;++t)x[t]=input[t].data();
    team.rows(out[0].size(),w.cols(),[&](std::size_t first,std::size_t last){
        std::array<float,256> block;
        for(auto r=first;r<last;++r){
            const auto row=subset.empty()?r:subset[r];
            const auto* weights=base+row*blocks*layout.bytes;
            double sum[N]{};
#ifdef STRATO_X86_TARGETS
            if(w.vectorized()){
                if(w.ggml_type()==2)short_blocks<N,true>(weights,x,blocks,sum);
                else if(w.ggml_type()==8)short_blocks<N,false>(weights,x,blocks,sum);
                else for(std::size_t j=0;j<blocks;++j)
                    ggml_avx2_columns<N>(w.ggml_type(),weights+j*layout.bytes,x,j*layout.width,sum);
            }else
#endif
            {
                for(std::size_t j=0;j<blocks;++j){
                    ggml_expand(w.ggml_type(),weights+j*layout.bytes,block.data());
                    for(std::size_t i=0;i<layout.width;++i)
                        for(std::size_t t=0;t<N;++t)
                            sum[t]+=static_cast<double>(block[i])*x[t][j*layout.width+i];
                }
            }
            for(std::size_t t=0;t<N;++t){
                if(!std::isfinite(sum[t])||std::abs(sum[t])>std::numeric_limits<float>::max())
                    throw std::overflow_error("column projection overflow");
                out[t][r]=static_cast<float>(sum[t]);
            }
        }
    });
}
}
// The optional subset computes exact logits of potential rejection witnesses.
// A nonempty subset may disprove a proposal but never authorize one.
// Input can be the decoder's owning Columns or a borrowed subspan of a
// hybrid prefill tile. No activation data escapes this synchronous call.
template<class Input=Columns>
inline Columns project_columns(const PackedMatrix& w,const Input& input,RowTeam& team,
                               std::span<const std::size_t> subset={}){
    if(w.empty()||input.empty()||input.size()>4)throw std::invalid_argument("column projection shape");
    for(auto r:subset)if(r>=w.rows())throw std::out_of_range("invalid row");
    for(auto& x:input){
        if(x.size()!=w.cols())throw std::invalid_argument("column width");
        for(float v:x)if(!std::isfinite(v))throw std::invalid_argument("nonfinite column");
    }
    Columns out(input.size());
    for(auto& y:out)y.resize(subset.empty()?w.rows():subset.size());
    switch(input.size()){
        case 1:detail::project_rows<1>(w,input,out,team,subset);break;
        case 2:detail::project_rows<2>(w,input,out,team,subset);break;
        case 3:detail::project_rows<3>(w,input,out,team,subset);break;
        case 4:detail::project_rows<4>(w,input,out,team,subset);break;
        default:throw std::logic_error("column dispatch");
    }
    return out;
}
#ifdef STRATO_X86_TARGETS
namespace detail {
// The four partial sums represent the same successive offsets modulo four
// as ggml_avx2_columns. Each SIMD lane now holds a distinct prompt position.
// Reuse each dequantized block for the whole window before advancing.
__attribute__((target("avx2,no-fma"))) inline void window_block(
        const double* w,const float* x,double* sum){
    __m256d a[4]{},b[4]{};
    for(std::size_t i=0;i<256;i+=4){
        for(std::size_t j=0;j<4;++j){
            const auto v=_mm256_broadcast_sd(w+i+j);
            const auto* p=x+(i+j)*8;
            a[j]=_mm256_add_pd(a[j],_mm256_mul_pd(v,_mm256_cvtps_pd(_mm_loadu_ps(p))));
            b[j]=_mm256_add_pd(b[j],_mm256_mul_pd(v,_mm256_cvtps_pd(_mm_loadu_ps(p+4))));
        }
    }
    for(std::size_t j=1;j<4;++j){
        a[0]=_mm256_add_pd(a[0],a[j]);
        b[0]=_mm256_add_pd(b[0],b[j]);
    }
    _mm256_storeu_pd(sum,_mm256_add_pd(_mm256_loadu_pd(sum),a[0]));
    _mm256_storeu_pd(sum+4,_mm256_add_pd(_mm256_loadu_pd(sum+4),b[0]));
}
// Eight prompt positions share a weight. The four partial sums preserve
// the AVX2 reduction order. Both operands originate in FP32, so their
// product is exactly representable in FP64, even on a fused multiply-add.
__attribute__((target("avx2,avx512f"))) inline void window_block512(
        const double* w,const float* x,double* sum){
    __m512d acc[4]{};
    for(std::size_t i=0;i<256;i+=4){
        for(std::size_t j=0;j<4;++j){
            const auto v=_mm512_set1_pd(w[i+j]);
            const auto y=_mm512_maskz_cvtps_pd(0xff,_mm256_loadu_ps(x+(i+j)*8));
            acc[j]=_mm512_add_pd(acc[j],_mm512_mul_pd(v,y));
        }
    }
    for(std::size_t j=1;j<4;++j)acc[0]=_mm512_add_pd(acc[0],acc[j]);
    _mm512_storeu_pd(sum,_mm512_add_pd(_mm512_loadu_pd(sum),acc[0]));
}

}
inline Columns project_window(const PackedMatrix& w,const Columns& input,RowTeam& team,
                              bool allow_avx512=true){
    constexpr std::size_t stripe=8,block=256;
    const auto n=input.size();
    if(!w.vectorized()||ggml_layout(w.ggml_type()).width!=block||!n||n>256)
        throw std::invalid_argument("invalid packed window");
    const auto padded=(n+stripe-1)/stripe*stripe;
    std::vector<float> packed(checked_product(padded,w.cols()));
    for(std::size_t t=0;t<n;++t){
        if(input[t].size()!=w.cols())throw std::invalid_argument("column width");
        for(std::size_t i=0;i<w.cols();++i){
            const auto v=input[t][i];
            if(!std::isfinite(v))throw std::invalid_argument("nonfinite column");
            packed[(i/block)*padded*block+(t/stripe)*stripe*block+(i%block)*stripe+t%stripe]=v;
        }
    }
    const auto bytes=ggml_layout(w.ggml_type()).bytes;
    const auto blocks=w.cols()/block;
    Columns out(n,std::vector<float>(w.rows()));
    const auto kernel=allow_avx512&&n>64&&kernel_supported(Kernel::avx512)?
        detail::window_block512:detail::window_block;
    // Keep an input stripe hot across neighboring output rows, even when
    // a 256-position activation panel no longer fits in a private L2.
    team.rows(w.rows(),w.cols(),[&](std::size_t first,std::size_t last){
        constexpr std::size_t tile=4;
        std::array<double,block> weights[tile];
        for(auto r=first;r<last;r+=tile){
            const auto rows=std::min(tile,last-r);
            double sum[tile][256]{};
            for(std::size_t k=0;k<blocks;++k){
                for(std::size_t j=0;j<rows;++j){
                    const auto* src=w.payload().data()+((r+j)*blocks+k)*bytes;
                    ggml_avx2_k<0>(w.ggml_type(),src,nullptr,0,nullptr,weights[j].data());
                }
                for(std::size_t t=0;t<n;t+=stripe)
                    for(std::size_t j=0;j<rows;++j)
                        kernel(weights[j].data(),packed.data()+(k*padded+t)*block,sum[j]+t);
            }
            for(std::size_t j=0;j<rows;++j){
                for(std::size_t t=0;t<n;++t){
                    const auto value=sum[j][t];
                    if(!std::isfinite(value)||std::abs(value)>std::numeric_limits<float>::max())
                        throw std::overflow_error("column projection overflow");
                    out[t][r+j]=static_cast<float>(value);
                }
            }
        }
    });
    return out;
}
#endif
}
