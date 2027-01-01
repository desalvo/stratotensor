// SPDX-License-Identifier: EUPL-1.2
#include "strato/gpu_target.hpp"
#ifdef STRATO_HAS_CUDA
#include <cuda_runtime.h>
#else
#include <hip/hip_runtime.h>
#endif
#include "strato/hip_matrix.hpp"
#include "strato/hip_quant.hpp"
#include "strato/transformer_ops.hpp"
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
#include "strato/hip_pipeline.hpp"
#include "strato/hip_precision.hpp"
#endif
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <charconv>
#include <cstring>
#include <limits>
#include <map>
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
    std::size_t rows,row_bytes;
    unsigned shift,bytes,type;
};
struct Group { Projection part[3]; };

// The 128 lanes visit the same columns, in the same order, as scalar GEMV.
// Consume both halves of a K block while their scale metadata is live.
template<unsigned N>
__device__ inline void accumulate_positions(double (&sums)[N],float w,const float* x,
                                             unsigned cols,unsigned count){
#pragma unroll
    for(unsigned t=0;t<N;++t){
        // The exact product of two finite binary32 values fits in binary64.
        // Fuse only this operation, preserving the original reduction order.
        if(N==1||t<count){
            const double a=w,b=x[t*cols];
#ifdef STRATO_HAS_CUDA
            sums[t]=__fma_rn(a,b,sums[t]);
#else
            sums[t]=__builtin_fma(a,b,sums[t]);
#endif
        }
    }
}
template<unsigned Type,unsigned N>
__device__ inline void k_rows(double (&sums)[N],const std::uint8_t* data,
                              const float* x,unsigned cols,unsigned count){
    constexpr unsigned bytes=hip_quant::k_bytes<Type>();
    const unsigned lane=threadIdx.x;
    for(unsigned base=0;base<cols;base+=256,data+=bytes){
        float a,b;
        hip_quant::lane2<Type>(data,lane,a,b);
        accumulate_positions(sums,a,x+base+lane,cols,count);
        accumulate_positions(sums,b,x+base+lane+128,cols,count);
    }
}
template<unsigned N>
__global__ void packed_gemv(Group group,const float* x,float* y,unsigned cols,unsigned positions){
    const unsigned row=blockIdx.x,lane=threadIdx.x,first=blockIdx.y*N;
    const unsigned count=positions-first<N?positions-first:N;
    const auto rows=group.part[0].rows+group.part[1].rows+group.part[2].rows;
    x+=first*cols;
    y+=first*rows;
    std::size_t local=row;
    unsigned index=0;
    while(index<2 && local>=group.part[index].rows){
        local-=group.part[index].rows;
        ++index;
    }
    const auto m=group.part[index];
    if(local>=m.rows)return;
    const auto* data=m.weights+local*m.row_bytes;
    double sums[N]{};
    if(m.type==12)k_rows<12>(sums,data,x,cols,count);
    else if(m.type==13)k_rows<13>(sums,data,x,cols,count);
    else if(m.type==14)k_rows<14>(sums,data,x,cols,count);
    else{
        const unsigned mask=(1u<<m.shift)-1u;
        for(unsigned c=lane;c<cols;c+=block_threads){
            const auto w=hip_quant::value(m.type,data+(c>>m.shift)*m.bytes,c&mask);
            accumulate_positions(sums,w,x+c,cols,count);
        }
    }
    __shared__ double reduction[N][block_threads];
#pragma unroll
    for(unsigned t=0;t<N;++t)reduction[t][lane]=sums[t];
    __syncthreads();
    static_assert(block_threads==128);
    if(lane<32){
#pragma unroll
        for(unsigned t=0;t<N;++t){
            if(N>1&&t>=count)continue;
            const auto* r=reduction[t];
            double v=(r[lane]+r[lane+64])+(r[lane+32]+r[lane+96]);
            for(unsigned stride=16;stride;stride/=2)
#ifdef STRATO_HAS_CUDA
                v+=__shfl_down_sync(0xffffffffu,v,stride,32);
#else
                v+=__shfl_down(v,stride,32);
#endif
            if(!lane)y[t*rows+row]=static_cast<float>(v);
        }
    }
}
template<unsigned N>
void launch_rows(Group batch,const float* input,float* output,unsigned rows,unsigned cols,unsigned n){
    const dim3 grid(rows,(n+N-1)/N);
#ifdef STRATO_HAS_CUDA
    packed_gemv<N><<<grid,block_threads>>>(batch,input,output,cols,n);
#else
    hipLaunchKernelGGL(packed_gemv<N>,grid,dim3(block_threads),0,0,batch,input,output,cols,n);
#endif
}
// One wave owns one row. Each lane maintains four independent sums so
// the order of the 128-thread reference reduction is preserved exactly.
template<unsigned Type,unsigned N,bool Grouped>
__device__ inline void wave_dot(const std::uint8_t* data,const float* x,float* y,
                                unsigned cols,unsigned count,std::size_t rows){
    constexpr unsigned bytes=hip_quant::k_bytes<Type>();
    const unsigned lane=threadIdx.x&31u;
    double sums[4][N]{};
    for(unsigned base=0;base<cols;base+=256,data+=bytes){
        float block[8];
        if constexpr(Grouped)hip_quant::lane8<Type>(data,lane,block);
#pragma unroll
        for(unsigned g=0;g<8;++g){
            const auto c=32*g+lane;
            const float weight=Grouped?block[g]:hip_quant::value(Type,data,c);
            accumulate_positions(sums[g&3u],weight,x+base+c,cols,count);
        }
    }
#pragma unroll
    for(unsigned t=0;t<N;++t){
        if(N>1&&t>=count)continue;
        double v=(sums[0][t]+sums[2][t])+(sums[1][t]+sums[3][t]);
        for(unsigned stride=16;stride;stride/=2)
#ifdef STRATO_HAS_CUDA
            v+=__shfl_down_sync(0xffffffffu,v,stride,32);
#else
            v+=__shfl_down(v,stride,32);
#endif
        if(!lane)y[t*rows]=static_cast<float>(v);
    }
}
template<unsigned N,bool Grouped>
__global__ void wave_gemv(Group group,const float* x,float* y,unsigned cols,unsigned positions){
    const unsigned row=blockIdx.x*4u+(threadIdx.x>>5);
    const auto rows=group.part[0].rows+group.part[1].rows+group.part[2].rows;
    if(row>=rows)return;
    const unsigned first=blockIdx.y*N;
    const unsigned count=positions-first<N?positions-first:N;
    std::size_t local=row;
    unsigned index=0;
    while(index<2&&local>=group.part[index].rows){
        local-=group.part[index].rows;
        ++index;
    }
    const auto m=group.part[index];
    const auto* data=m.weights+local*m.row_bytes;
    x+=first*cols;
    y+=first*rows+row;
    if(m.type==12)wave_dot<12,N,Grouped>(data,x,y,cols,count,rows);
    else if(m.type==13)wave_dot<13,N,Grouped>(data,x,y,cols,count,rows);
    else wave_dot<14,N,Grouped>(data,x,y,cols,count,rows);
}
template<unsigned N,bool Grouped=false>
void launch_wave(Group batch,const float* input,float* output,unsigned rows,unsigned cols,unsigned n){
    const dim3 grid((rows+3)/4,(n+N-1)/N);
#ifdef STRATO_HAS_CUDA
    wave_gemv<N,Grouped><<<grid,block_threads>>>(batch,input,output,cols,n);
#else
    hipLaunchKernelGGL(HIP_KERNEL_NAME(wave_gemv<N,Grouped>),grid,dim3(block_threads),0,0,batch,input,output,cols,n);
#endif
}

#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
__device__ inline Projection projection_for(Group batch,unsigned& row){
    unsigned index=0;
    while(index<2&&row>=batch.part[index].rows){row-=batch.part[index].rows;++index;}
    return batch.part[index];
}
template<unsigned N>
__global__ void fast_rows(Group batch,const float* x,float* y,unsigned rows,unsigned cols,unsigned n){
    const unsigned row=blockIdx.x*4+(threadIdx.x>>5),lane=threadIdx.x&31;
    if(row>=rows)return;
    unsigned local=row;
    const auto m=projection_for(batch,local);
    auto* data=m.weights+local*m.row_bytes;
    float sum[N]{};
    const unsigned first=blockIdx.y*N;
    for(unsigned col=0;col<cols;col+=256,data+=m.bytes){
        float w[8];
        if(m.type==12)hip_quant::lane8<12>(data,lane,w);
        else hip_quant::lane8<14>(data,lane,w);
#pragma unroll
        for(unsigned j=0;j<8;++j)
#pragma unroll
            for(unsigned t=0;t<N;++t)
                if(first+t<n)sum[t]=::fmaf(w[j],x[(first+t)*cols+col+j*32+lane],sum[t]);
    }
#pragma unroll
    for(unsigned t=0;t<N;++t){
        for(unsigned stride=16;stride;stride/=2)sum[t]+=__shfl_down(sum[t],stride,32);
        if(!lane&&first+t<n)y[(first+t)*rows+row]=sum[t];
    }
}
// Decode only. A wave reads one activation fragment into registers and
// applies it to four or eight rows. A group can straddle two matrix boundaries.
// Compute descriptors once and keep the lane order used by fast_rows<1>.
template<unsigned Rows>
__global__ void register_rows(Group batch,const float* x,float* y,unsigned rows,unsigned cols){
    const unsigned first=(blockIdx.x*4+(threadIdx.x>>5))*Rows,lane=threadIdx.x&31u;
    if(first>=rows)return;
    Projection part[Rows]{};
    float sums[Rows]{};
#pragma unroll
    for(unsigned r=0;r<Rows;++r){
        unsigned local=first+r<rows?first+r:first;
        part[r]=projection_for(batch,local);
        part[r].weights+=local*part[r].row_bytes;
    }
    for(unsigned col=0;col<cols;col+=256){
        float a[8];
#pragma unroll
        for(unsigned j=0;j<8;++j)a[j]=x[col+j*32+lane];
#pragma unroll
        for(unsigned r=0;r<Rows;++r){
            float w[8];
            const auto m=part[r];
            if(m.type==12)hip_quant::lane8<12>(m.weights,lane,w);
            else hip_quant::lane8<14>(m.weights,lane,w);
            part[r].weights+=m.bytes;
#pragma unroll
            for(unsigned j=0;j<8;++j)sums[r]=::fmaf(w[j],a[j],sums[r]);
        }
    }
#pragma unroll
    for(unsigned r=0;r<Rows;++r){
        for(unsigned stride=16;stride;stride/=2)sums[r]+=__shfl_down(sums[r],stride,32);
        if(!lane && first+r<rows)y[first+r]=sums[r];
    }
}
// One 256-thread group loads each activation once per eight output rows.
// All waves, even inactive tail rows, participate in both barriers.
template<unsigned N>
__global__ void shared_rows(Group batch,const float* x,float* y,unsigned rows,unsigned cols,unsigned n){
    __shared__ float tile[N][256];
    const unsigned tid=threadIdx.x,lane=tid&31u;
    const unsigned row=blockIdx.x*8+(tid>>5);
    unsigned local=row<rows?row:0;
    const auto m=projection_for(batch,local);
    auto* data=m.weights+local*m.row_bytes;
    float sum[N]{};
    for(unsigned col=0;col<cols;col+=256,data+=m.bytes){
        if(col)__syncthreads();
#pragma unroll
        for(unsigned t=0;t<N;++t)
            if(t<n)tile[t][tid]=x[t*cols+col+tid];
        __syncthreads();
        if(row<rows){
            float w[8];
            if(m.type==12)hip_quant::lane8<12>(data,lane,w);
            else hip_quant::lane8<14>(data,lane,w);
#pragma unroll
            for(unsigned j=0;j<8;++j)
#pragma unroll
                for(unsigned t=0;t<N;++t)
                    if(t<n)sum[t]=::fmaf(w[j],tile[t][j*32+lane],sum[t]);
        }
    }
    if(row>=rows)return;
#pragma unroll
    for(unsigned t=0;t<N;++t){
        for(unsigned stride=16;stride;stride/=2)sum[t]+=__shfl_down(sum[t],stride,32);
        if(!lane&&t<n)y[t*rows+row]=sum[t];
    }
}
__global__ void int8_rows(Group batch,const precision::Activation* x,float* y,unsigned rows,unsigned cols){
    const unsigned row=blockIdx.x*4+(threadIdx.x>>5),lane=threadIdx.x&31;
    if(row>=rows)return;
    unsigned local=row;
    const auto m=projection_for(batch,local);
    auto* data=m.weights+local*m.row_bytes;
    float sum=0;
    for(unsigned col=0;col<cols;col+=256,data+=m.bytes,x+=8){
        const auto& a=x[lane/4];
        sum+=m.type==12?precision::dot_lane<12>(data,a,lane):precision::dot_lane<14>(data,a,lane);
    }
    for(unsigned stride=16;stride;stride/=2)sum+=__shfl_down(sum,stride,32);
    if(!lane)y[row]=sum;
}
// RDNA3 wave32 maps A rows and B columns twice, then stores alternating
// output rows in the low/high halves of the wave. Pad both ragged axes.
__global__ void matrix_rows(Group batch,const float* x,float* y,unsigned rows,unsigned cols,unsigned n){
#if defined(__HIP_DEVICE_COMPILE__) && defined(__gfx1151__)
    using Half16=_Float16 __attribute__((ext_vector_type(16)));
    using Float8=float __attribute__((ext_vector_type(8)));
    const unsigned lane=threadIdx.x&15u,half_wave=(threadIdx.x>>4)&1u;
    const unsigned first=(blockIdx.x*4+(threadIdx.x>>5))*16;
    if(first>=rows)return;
    const unsigned row=first+lane;
    unsigned local=row<rows?row:0;
    const auto m=projection_for(batch,local);
    const auto* data=m.weights+local*m.row_bytes;
    Float8 sum{};
    for(unsigned col=0;col<cols;col+=16){
        Half16 a{},b{};
#pragma unroll
        for(unsigned k=0;k<16;++k){
            if(row<rows)a[k]=static_cast<_Float16>(hip_quant::value(m.type,data+(col/256)*m.bytes,col%256+k));
            if(lane<n)b[k]=static_cast<_Float16>(x[lane*cols+col+k]);
        }
        sum=__builtin_amdgcn_wmma_f32_16x16x16_f16_w32(a,b,sum);
    }
    for(unsigned i=0;i<8;++i){
        const unsigned r=first+2*i+half_wave;
        if(lane<n&&r<rows)y[lane*rows+r]=sum[i];
    }
#else
    (void)batch;(void)x;(void)y;(void)rows;(void)cols;(void)n;
#endif
}
void reduced_launch(unsigned path,Group batch,const float* in,float* out,unsigned rows,unsigned cols,unsigned n){
    if(path==precision::reuse && n==1){
        hipLaunchKernelGGL(shared_rows<1>,dim3((rows+7)/8),dim3(256),0,0,batch,in,out,rows,cols,n);
    }else if(path==precision::oct_rows && n==1){
        hipLaunchKernelGGL(register_rows<8>,dim3((rows+31)/32),dim3(block_threads),0,0,batch,in,out,rows,cols);
    }else if((path==precision::quad || path==precision::stage_quad) && n==1){
        hipLaunchKernelGGL(register_rows<4>,dim3((rows+15)/16),dim3(block_threads),0,0,batch,in,out,rows,cols);
    }else if((path==precision::shared_tile || path==precision::stage) && n>4){
        if(n<=8)hipLaunchKernelGGL(shared_rows<8>,dim3((rows+7)/8),dim3(256),0,0,batch,in,out,rows,cols,n);
        else hipLaunchKernelGGL(shared_rows<16>,dim3((rows+7)/8),dim3(256),0,0,batch,in,out,rows,cols,n);
    }else if((path==precision::wide || path==precision::stage_wide) && n>4){
        if(n<=8)hipLaunchKernelGGL(fast_rows<8>,dim3((rows+3)/4),dim3(block_threads),0,0,batch,in,out,rows,cols,n);
        else hipLaunchKernelGGL(fast_rows<16>,dim3((rows+3)/4),dim3(block_threads),0,0,batch,in,out,rows,cols,n);
    }else if(path==precision::turbo&&n==1)
        hipLaunchKernelGGL(int8_rows,dim3((rows+3)/4),dim3(block_threads),0,0,batch,
                           reinterpret_cast<const precision::Activation*>(in),out,rows,cols);
    else if(path==precision::turbo&&n>=8)
        hipLaunchKernelGGL(matrix_rows,dim3((rows+63)/64),dim3(block_threads),0,0,batch,in,out,rows,cols,n);
    else if(n==1)
        hipLaunchKernelGGL(fast_rows<1>,dim3((rows+3)/4),dim3(block_threads),0,0,batch,in,out,rows,cols,n);
    else
        hipLaunchKernelGGL(fast_rows<4>,dim3((rows+3)/4,(n+3)/4),dim3(block_threads),0,0,batch,in,out,rows,cols,n);
}

__device__ inline float pipeline_dot(Projection m,unsigned row,const float* x,unsigned cols) {
    const auto* src=m.weights+row*m.row_bytes;
    const unsigned lane=threadIdx.x&31u;
    double v=m.type==12 ? hip_pipeline::partial<12>(src,x,cols,lane)
              : m.type==13 ? hip_pipeline::partial<13>(src,x,cols,lane)
                           : hip_pipeline::partial<14>(src,x,cols,lane);
    for(unsigned stride=16;stride;stride/=2)v+=__shfl_down(v,stride,32);
    return static_cast<float>(v);
}
// Persistent workgroups for one projection. No inter-block barrier, polling
// or resident service kernel. Launch a bounded grid and stride over rows.
__global__ void pipelined_rows(Group batch,const float* x,float* y,unsigned rows,unsigned cols) {
    for(unsigned row=4*blockIdx.x+(threadIdx.x>>5);row<rows;row+=4*gridDim.x){
        auto local=row;
        unsigned i=0;
        while(i<2&&local>=batch.part[i].rows){local-=batch.part[i].rows;++i;}
        const float v=pipeline_dot(batch.part[i],local,x,cols);
        if(!(threadIdx.x&31u))y[row]=v;
    }
}
__global__ void fused_swiglu(Projection gate,Projection up,const float* x,float* hidden,unsigned cols) {
    for(unsigned row=4*blockIdx.x+(threadIdx.x>>5);row<gate.rows;row+=4*gridDim.x){
        const float g=pipeline_dot(gate,row,x,cols);
        const float u=pipeline_dot(up,row,x,cols);
        if(!(threadIdx.x&31u))hidden[row]=hip_pipeline::activation(g,u);
    }
}
__global__ void paired_swiglu(Projection gate,Projection up,const float* x,float* hidden,unsigned cols) {
    const unsigned lane=threadIdx.x&31u;
    for(unsigned row=4*blockIdx.x+(threadIdx.x>>5);row<gate.rows;row+=4*gridDim.x){
        const auto* a=gate.weights+row*gate.row_bytes;
        const auto* b=up.weights+row*up.row_bytes;
        auto pair=gate.type==12 ? hip_pipeline::paired_partial<12>(a,b,x,cols,lane)
                : gate.type==13 ? hip_pipeline::paired_partial<13>(a,b,x,cols,lane)
                                : hip_pipeline::paired_partial<14>(a,b,x,cols,lane);
        for(unsigned stride=16;stride;stride/=2){
            pair.gate+=__shfl_down(pair.gate,stride,32);
            pair.up+=__shfl_down(pair.up,stride,32);
        }
        if(!lane)hidden[row]=hip_pipeline::activation(static_cast<float>(pair.gate),static_cast<float>(pair.up));
    }
}
template<unsigned paired_width,bool Complete=false>
__global__ void paired_tiled_swiglu(Projection gate,Projection up,const float* x,float* hidden,
                                    unsigned cols,unsigned positions){
    const unsigned row=4*blockIdx.x+(threadIdx.x>>5);
    if(row>=gate.rows)return;
    const unsigned lane=threadIdx.x&31u;
    const unsigned first=blockIdx.y*paired_width;
    const unsigned count=Complete ? paired_width : (positions-first<paired_width?positions-first:paired_width);
    const auto* a=gate.weights+row*gate.row_bytes;
    const auto* b=up.weights+row*up.row_bytes;
    hip_pipeline::Pair sums[paired_width];
    x+=first*cols;
    if(gate.type==12)hip_pipeline::paired_tile_partial<12>(a,b,x,cols,lane,count,sums);
    else if(gate.type==13)hip_pipeline::paired_tile_partial<13>(a,b,x,cols,lane,count,sums);
    else hip_pipeline::paired_tile_partial<14>(a,b,x,cols,lane,count,sums);
#pragma unroll
    for(unsigned t=0;t<paired_width;++t)if(t<count){
        auto v=sums[t];
        for(unsigned stride=16;stride;stride/=2){
            v.gate+=__shfl_down(v.gate,stride,32);
            v.up+=__shfl_down(v.up,stride,32);
        }
        if(!lane)hidden[(first+t)*gate.rows+row]=hip_pipeline::activation(
            static_cast<float>(v.gate),static_cast<float>(v.up));
    }
}
constexpr unsigned ffn_width=hip_pipeline::tile_width;
__device__ inline void tile_dot(Projection m,unsigned row,const float* x,unsigned cols,
                                unsigned count,float (&result)[ffn_width]){
    const auto* data=m.weights+row*m.row_bytes;
    const unsigned lane=threadIdx.x&31u;
    double sums[ffn_width];
    if(m.type==12)hip_pipeline::tile_partial<12>(data,x,cols,lane,count,sums);
    else if(m.type==13)hip_pipeline::tile_partial<13>(data,x,cols,lane,count,sums);
    else hip_pipeline::tile_partial<14>(data,x,cols,lane,count,sums);
#pragma unroll
    for(unsigned t=0;t<ffn_width;++t)if(t<count){
        double v=sums[t];
        for(unsigned stride=16;stride;stride/=2)v+=__shfl_down(v,stride,32);
        result[t]=static_cast<float>(v);
    }
}
__global__ void tiled_swiglu(Projection gate,Projection up,const float* x,float* hidden,
                             unsigned cols,unsigned positions){
    const unsigned row=4*blockIdx.x+(threadIdx.x>>5);
    if(row>=gate.rows)return;
    const unsigned first=blockIdx.y*ffn_width;
    const unsigned count=positions-first<ffn_width?positions-first:ffn_width;
    float g[ffn_width],u[ffn_width];
    tile_dot(gate,row,x+first*cols,cols,count,g);
    tile_dot(up,row,x+first*cols,cols,count,u);
    if(!(threadIdx.x&31u))
        for(unsigned t=0;t<count;++t)
            hidden[(first+t)*gate.rows+row]=hip_pipeline::activation(g[t],u[t]);
}
unsigned blocks_for(unsigned rows){return std::min((rows+3)/4,320u);}
bool enabled(const char* setting){
    const char* raw=std::getenv(setting);
    return raw && std::strcmp(raw,"1")==0;
}
#endif

// Alternate on real layer calls. Each candidate gets a warmup and three
// samples. Wide blocks reuse the weights for the full prompt tile.
struct ProjectionTrial {
    unsigned used=0,winner=0;
    double samples[4][3]{};
    unsigned plan(unsigned ways)const noexcept{return used<4*ways?used%ways:winner;}
    void record(double seconds,unsigned ways){
        if(used>=4*ways)return;
        if(used>=ways)samples[used%ways][used/ways-1]=seconds;
        if(++used==4*ways){
            for(unsigned k=0;k<ways;++k)std::sort(samples[k],samples[k]+3);
            for(unsigned k=1;k<ways;++k)
                if(samples[k][1]<0.97*samples[winner][1])winner=k;
        }
    }
};
// Do not train a GPU-only projection on timings that include CPU work.
using ShapeKey=std::array<std::size_t,9>;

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
    if(architecture=="sm_121"&&std::string(prop.name).find("GB10")==std::string::npos)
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
    std::size_t budget,weight_bytes=0,device_only_bytes=0,workspace=0,max_input,max_output;
    float* input=nullptr;
    float* output=nullptr;
    std::size_t width=1;
    bool poisoned=false;
    float* host_input=nullptr;
    float* host_output=nullptr;
    std::map<ShapeKey,ProjectionTrial> trials;
    std::uint64_t wave_launches=0,grouped_launches=0;
    double submit_seconds=0;
    bool grouped=false;
    double wait_seconds=0;
    bool tune=true;
    bool pipeline=false,prune_prefill=true,wide_prefill=false,cpu_overlap=false;
    HipCounters counters{};
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    precision::Policy policy{};
    std::map<ShapeKey,precision::Race> races;
    float* staged=nullptr;
    float* intermediate=nullptr;
    hipStream_t stream=nullptr;
    hipEvent_t start_event=nullptr,stop_event=nullptr;
    bool graphs=false,prefill_ffn=false,paired=false,paired_prefill=false;
    unsigned tile_width=hip_pipeline::paired_width;
    unsigned graph_capacity=128;
    bool specialize_full=false;
    template<unsigned Width> void tile_info() {
        // Query outside capture. A missing runtime estimate must not affect dispatch.
        hipFuncAttributes attributes{};
        const auto kernel=reinterpret_cast<const void*>(paired_tiled_swiglu<Width>);
        if(hipFuncGetAttributes(&attributes,kernel)==hipSuccess){
            counters.tile_registers=attributes.numRegs;
            counters.tile_local_bytes=attributes.localSizeBytes;
        }else (void)hipGetLastError();
        int resident=0;
        if(hipOccupancyMaxActiveBlocksPerMultiprocessor(&resident,kernel,block_threads,0)==hipSuccess)
            counters.tile_blocks_per_cu=resident;
        else (void)hipGetLastError();
    }
    template<unsigned Width> void launch_tile(Group pair,float* scratch,unsigned hidden,unsigned cols,unsigned positions){
        const unsigned groups=(positions+Width-1)/Width;
        // The aligned body uses a fixed loop bound. Keep a single guarded
        // launch on tails so we never read padding or issue an extra kernel.
        if constexpr(Width==4){
            if(specialize_full && positions%Width==0){
                hipLaunchKernelGGL(HIP_KERNEL_NAME(paired_tiled_swiglu<4,true>),dim3((hidden+3)/4,groups),
                                   dim3(block_threads),0,stream,pair.part[0],pair.part[1],input,scratch,cols,positions);
                return;
            }
        }
        hipLaunchKernelGGL(HIP_KERNEL_NAME(paired_tiled_swiglu<Width>),dim3((hidden+3)/4,groups),
                           dim3(block_threads),0,stream,pair.part[0],pair.part[1],input,scratch,cols,positions);
    }
    // Invalidate captured addresses on every weight release, before hipFree.
    using Addresses=std::array<std::uintptr_t,4>;
    std::map<Addresses,hipGraphExec_t> captured;
    void clear_graphs()noexcept{
        for(auto& entry:captured)if(entry.second)(void)hipGraphExecDestroy(entry.second);
        captured.clear();
        counters.graph_entries=0;
    }
    void start_profile(hipStream_t queue) {
        if(start_event)check(hipEventRecord(start_event,queue),"GPU start event");
    }
    void end_profile(hipStream_t queue) {
        if(stop_event)check(hipEventRecord(stop_event,queue),"GPU end event");
    }
    void collect_profile() {
        if(!stop_event)return;
        float ms=0;
        check(hipEventElapsedTime(&ms,start_event,stop_event),"GPU elapsed events");
        counters.event_seconds+=ms*.001;
        ++counters.intervals;
    }
    void dispatch(Group pair,Group down,unsigned cols,unsigned hidden,unsigned rows,unsigned positions=1) {
        const bool combine=positions==1 && paired && pair.part[0].type==pair.part[1].type;
        const bool combine_tile=positions>1 && paired_prefill && pair.part[0].type==pair.part[1].type;
        const auto enqueue=[&](){
            if(positions>1){
                // The result prefix and the hidden suffix never overlap.
                // No host read occurs between the two launches on this stream.
                float* scratch=output+std::size_t(positions)*rows;
                const auto tiles=(positions+ffn_width-1)/ffn_width;
                if(combine_tile){
                    // Width is immutable for this worker and its graph cache.
                    if(tile_width==2)launch_tile<2>(pair,scratch,hidden,cols,positions);
                    else if(tile_width==8)launch_tile<8>(pair,scratch,hidden,cols,positions);
                    else launch_tile<4>(pair,scratch,hidden,cols,positions);
                }else{
                    hipLaunchKernelGGL(tiled_swiglu,dim3((hidden+3)/4,tiles),dim3(block_threads),0,stream,
                                       pair.part[0],pair.part[1],input,scratch,cols,positions);
                }
                hipLaunchKernelGGL(HIP_KERNEL_NAME(wave_gemv<ffn_width,true>),dim3((rows+3)/4,tiles),dim3(block_threads),0,stream,
                                   down,scratch,output,hidden,positions);
                return;
            }
            if(combine){
                hipLaunchKernelGGL(paired_swiglu,dim3(blocks_for(hidden)),dim3(block_threads),0,stream,
                                   pair.part[0],pair.part[1],input,intermediate,cols);
            }else{
                hipLaunchKernelGGL(fused_swiglu,dim3(blocks_for(hidden)),dim3(block_threads),0,stream,
                                   pair.part[0],pair.part[1],input,intermediate,cols);
            }
            hipLaunchKernelGGL(pipelined_rows,dim3(blocks_for(rows)),dim3(block_threads),0,stream,
                               down,intermediate,output,rows,hidden);
        };
        const Addresses key{reinterpret_cast<std::uintptr_t>(pair.part[0].weights),
                            reinterpret_cast<std::uintptr_t>(pair.part[1].weights),
                            reinterpret_cast<std::uintptr_t>(down.part[0].weights),positions};
        hipGraphExec_t executable=nullptr;
        if(graphs){
            auto it=captured.find(key);
            if(it!=captured.end())executable=it->second;
            else if(captured.size()<graph_capacity){
                auto& slot=captured[key];
                ++counters.graph_builds;
                counters.graph_entries=static_cast<unsigned>(captured.size());
                hipGraph_t graph=nullptr;
                if(hipStreamBeginCapture(stream,hipStreamCaptureModeThreadLocal)==hipSuccess){
                    enqueue();
                    const auto status=hipStreamEndCapture(stream,&graph);
                    if(status==hipSuccess&&graph&&hipGraphInstantiateWithFlags(&slot,graph,0)==hipSuccess)
                        executable=slot;
                    if(graph)(void)hipGraphDestroy(graph);
                }
                // A failed capture did not submit the captured operations.
                // Disable further attempts. A failed launch is never retried.
                if(!executable){graphs=false;(void)hipGetLastError();++counters.graph_failures;}
            }else{
                ++counters.graph_full;
                counters.graph_tail_full+=combine_tile && positions%tile_width!=0;
            }
        }
        start_profile(stream);
        if(executable){
            check(hipGraphLaunch(executable,stream),"GPU FFN graph");
            ++counters.graph_runs;
        }else {
            ++counters.graph_direct;
            enqueue();
        }
        check(hipGetLastError(),"GPU FFN launch");
        end_profile(stream);
        if(combine)++counters.paired;
        if(combine_tile){
            ++counters.paired_prefill;
            counters.tile_specialized+=specialize_full && tile_width==4 && positions%4==0;
            counters.tile_tails+=positions%tile_width!=0;
            counters.tile_graphs+=executable!=nullptr;
            const auto groups=(positions+tile_width-1)/tile_width;
            counters.tile_weight_bytes+=(pair.part[0].row_bytes+pair.part[1].row_bytes)*hidden*groups;
            counters.tile_input_values+=std::uint64_t(hidden)*cols*positions;
        }
    }
#endif

    bool map_workspace(std::size_t bytes,const char* setting,float*& host_ptr,float*& device_ptr){
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        if(info.architecture!="gfx1151"||bytes>16u*1024u*1024u)return false;
        if(const auto* raw=std::getenv(setting);raw&&std::strcmp(raw,"0")==0)return false;
        void* host=nullptr;
        void* device=nullptr;
        if(hipHostMalloc(&host,bytes,hipHostMallocMapped)==hipSuccess){
            if(hipHostGetDevicePointer(&device,host,0)==hipSuccess&&device){
                host_ptr=static_cast<float*>(host);
                device_ptr=static_cast<float*>(device);
                return true;
            }
            (void)hipHostFree(host);
        }
        // Pinning may be unavailable in containers. Retain the normal copy path.
        (void)hipGetLastError();
#else
        (void)bytes;(void)setting;(void)host_ptr;(void)device_ptr;
#endif
        return false;
    }
    std::uint64_t completed=0,launches=0;
    double upload_seconds=0,compute_return_seconds=0;
    Impl(int ordinal,std::size_t cap,std::size_t in_count,std::size_t out_count,bool precision_trial)
        :info(hip_device_info(ordinal)),budget(cap),max_input(in_count),max_output(out_count){
        (void)precision_trial;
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
        // All admitted targets have a 32-lane wave or warp. The grouped
        // exact kernel competes per shape, including on CUDA and gfx1103.
        grouped=true;
        if(const auto* raw=std::getenv("STRATO_GPU_CPU_OVERLAP"))cpu_overlap=std::strcmp(raw,"1")==0;
        wide_prefill=hip_detail::wide_prefill(info.architecture,std::getenv("STRATO_GPU_WIDE_PREFILL"));
        if(const auto* raw=std::getenv("STRATO_HIP_LANE8");raw&&std::strcmp(raw,"0")==0)grouped=false;
        if(const auto* raw=std::getenv("STRATO_GPU_WAVE32");raw&&std::strcmp(raw,"0")==0)tune=false;
        if(const auto* raw=std::getenv("STRATO_GPU_PRUNE_PREFILL");raw&&std::strcmp(raw,"0")==0)prune_prefill=false;
        try{
            if(!map_workspace(ib*width,"STRATO_HIP_MAPPED_INPUT",host_input,input))
                check(STRATO_GPU_API(Malloc)(reinterpret_cast<void**>(&input),ib*width),"GPU input workspace");
            if(!map_workspace(ob*width,"STRATO_HIP_MAPPED_OUTPUT",host_output,output))
                check(STRATO_GPU_API(Malloc)(reinterpret_cast<void**>(&output),ob*width),"GPU output workspace");
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
            if(precision_trial && tune && grouped && host_input && host_output){
                const auto* raw=std::getenv("STRATO_HIP_PRECISION");
                if(raw)policy=precision::policy(raw);
            }
            if(precision::stages_input(policy.batch) || precision::stages_input(policy.single)){
                if(ib*width>budget-workspace)throw std::length_error("GPU staging exceeds device budget");
                check(hipMalloc(reinterpret_cast<void**>(&staged),ib*width),"GPU staged activations");
                workspace+=ib*width;
            }
            pipeline=tune && grouped && enabled("STRATO_HIP_PIPELINE");
            if(policy.single==precision::accurate && tune && grouped && host_input && host_output && enabled("STRATO_HIP_FFN") && ib<=budget-workspace){
                check(hipMalloc(reinterpret_cast<void**>(&intermediate),ib),"GPU FFN intermediate");
                workspace+=ib;
                check(hipStreamCreateWithFlags(&stream,hipStreamNonBlocking),"GPU FFN stream");
                graphs=enabled("STRATO_HIP_GRAPHS");
                const char* graph_setting=std::getenv("STRATO_HIP_GRAPH_CAPACITY");
                graph_capacity=graph_setting && std::strcmp(graph_setting,"160")==0 ? 160u : 128u;
                counters.graph_capacity=graph_capacity;
                specialize_full=enabled("STRATO_HIP_TILE_FULL");
                paired=info.architecture=="gfx1151" && enabled("STRATO_HIP_PAIRED");
                prefill_ffn=policy.fuse_prefill(enabled("STRATO_HIP_PREFILL_FFN"));
                paired_prefill=paired && prefill_ffn && enabled("STRATO_HIP_PAIRED_PREFILL");
                if(paired_prefill){
                    const char* requested_width=std::getenv("STRATO_HIP_PAIRED_WIDTH");
                    if(requested_width && std::strcmp(requested_width,"2")==0)tile_width=2;
                    if(requested_width && std::strcmp(requested_width,"8")==0)tile_width=8;
                    counters.tile_width=tile_width;
                    if(tile_width==2)tile_info<2>();
                    else if(tile_width==8)tile_info<8>();
                    else tile_info<4>();
                }
            }
            // Reducing the last FFN tile to a single position must not
            // switch precision, alter calibration or bypass a fused activation.
            prune_prefill=prune_prefill && !prefill_ffn &&
                policy.single==precision::accurate && policy.batch==precision::accurate;
            if(enabled("STRATO_HIP_PROFILE")){
                check(hipEventCreate(&start_event),"GPU start event");
                check(hipEventCreate(&stop_event),"GPU stop event");
            }
#endif
        }catch(...){release_workspace();throw;}
    }
    void release_workspace()noexcept{
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        (void)hipSetDevice(info.ordinal);
        if(stream)(void)hipStreamSynchronize(stream);
        clear_graphs();
        if(stream)(void)hipStreamDestroy(stream);
        if(start_event)(void)hipEventDestroy(start_event);
        if(stop_event)(void)hipEventDestroy(stop_event);
        if(staged)(void)hipFree(staged);
        if(intermediate)(void)hipFree(intermediate);
        if(host_input||host_output){
            (void)hipSetDevice(info.ordinal);
            if(host_input)(void)hipHostFree(host_input);
            if(host_output)(void)hipHostFree(host_output);
        }
#endif
        if(!host_input)release(input);
        if(!host_output)release(output);
    }
    ~Impl(){release_workspace();}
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
HipProjectionContext::HipProjectionContext(int ordinal,std::size_t budget,std::size_t max_input,std::size_t max_output,bool precision_trial)
    :p_(std::make_unique<Impl>(ordinal,budget,max_input,max_output,precision_trial)){}
HipProjectionContext::~HipProjectionContext()=default;
const HipDeviceInfo& HipProjectionContext::device()const noexcept{return p_->info;}
std::size_t HipProjectionContext::device_weight_bytes()const noexcept{return p_->weight_bytes;}
std::size_t HipProjectionContext::device_only_weight_bytes()const noexcept{return p_->device_only_bytes;}
std::uint64_t HipProjectionContext::launches()const noexcept{return p_->launches;}
bool HipProjectionContext::mapped_input()const noexcept{return p_->host_input!=nullptr;}
bool HipProjectionContext::mapped_output()const noexcept{return p_->host_output!=nullptr;}
std::uint64_t HipProjectionContext::wave_launches()const noexcept{return p_->wave_launches;}
std::uint64_t HipProjectionContext::grouped_launches()const noexcept{return p_->grouped_launches;}
HipCounters HipProjectionContext::counters()const noexcept{return p_->counters;}
double HipProjectionContext::submit_seconds()const noexcept{return p_->submit_seconds;}
double HipProjectionContext::wait_seconds()const noexcept{return p_->wait_seconds;}
double HipProjectionContext::upload_seconds()const noexcept{return p_->upload_seconds;}
double HipProjectionContext::compute_return_seconds()const noexcept{return p_->compute_return_seconds;}
std::uint64_t HipProjectionContext::completed()const noexcept{return p_->completed;}
std::size_t HipProjectionContext::workspace_bytes()const noexcept{return p_->workspace;}
std::size_t HipProjectionContext::budget_bytes()const noexcept{return p_->budget;}
struct HipPackedMatrix::Buffer : hip_detail::UploadedProjection {
    std::shared_ptr<HipProjectionContext> context;
    Buffer(std::shared_ptr<HipProjectionContext> c,PackedMatrix& host,Role role)
        :UploadedProjection(host,role,[&c](auto payload){return c->p_->upload(payload);}),
         context(std::move(c)){
        if(device_only)context->p_->device_only_bytes+=size;
    }
    ~Buffer(){
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        if(!context->p_->captured.empty()){
            (void)hipSetDevice(context->p_->info.ordinal);
            if(context->p_->poisoned)(void)hipStreamSynchronize(context->p_->stream);
            context->p_->clear_graphs();
        }
#endif
        context->p_->release(data);context->p_->weight_bytes-=size;
        if(device_only)context->p_->device_only_bytes-=size;
    }
};
HipPackedMatrix::HipPackedMatrix()=default;
HipPackedMatrix::HipPackedMatrix(Spill& project,PackedMatrix host,bool threaded)
    :host_(std::move(host)),spill_(&project),threaded_(threaded){}
HipPackedMatrix::HipPackedMatrix(PackedMatrix host,std::shared_ptr<HipProjectionContext> context,Role role)
    :host_(std::move(host)),context_(std::move(context)){
    if(!context_||host_.empty()||host_.cols()>context_->p_->max_input||host_.rows()>context_->p_->max_output)
        throw std::invalid_argument("GPU packed matrix shape/workspace");
    device_=std::make_unique<Buffer>(context_,host_,role);
}
HipPackedMatrix::~HipPackedMatrix()=default;
HipPackedMatrix::HipPackedMatrix(HipPackedMatrix&&)noexcept=default;
HipPackedMatrix& HipPackedMatrix::operator=(HipPackedMatrix&&)noexcept=default;
std::size_t HipPackedMatrix::rows()const noexcept{return device_?device_->rows:host_.rows();}
std::size_t HipPackedMatrix::cols()const noexcept{return device_?device_->cols:host_.cols();}
std::size_t HipPackedMatrix::storage_bytes()const noexcept{return device_?device_->size:host_.storage_bytes();}
std::uint32_t HipPackedMatrix::ggml_type()const noexcept{return device_?device_->type:host_.ggml_type();}
bool HipPackedMatrix::can_prune_prefill()const noexcept{
    if(device_)return context_->p_->prune_prefill;
    // A CPU spillover matrix in the GPU worker uses the same exact matvec
    // for every position. It need not block pruning the final layer.
    const auto* raw=std::getenv("STRATO_GPU_PRUNE_PREFILL");
    return !host_.empty() && (!raw||std::strcmp(raw,"0")!=0);
}
bool HipPackedMatrix::fused_batch(std::span<const std::span<const float>> inputs,
        const HipPackedMatrix& up,const HipPackedMatrix& down,[[maybe_unused]] Columns& y)const {
    const auto n=inputs.size();
    if(!n||n>tile||up.cols()!=cols()||up.rows()!=rows()||down.cols()!=rows()||!down.rows())
        throw std::invalid_argument("GPU feed-forward shape");
    for(const auto& x:inputs)if(x.size()!=cols())throw std::invalid_argument("GPU feed-forward width");
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    const auto supported=[](const HipPackedMatrix& m){
        return m.device_ && (m.ggml_type()>=12 && m.ggml_type()<=14)
               && m.cols() && m.cols()%256==0;
    };
    if(context_ && up.context_==context_ && down.context_==context_ &&
       context_->p_->intermediate && (n==1 || (context_->p_->prefill_ffn &&
       hip_pipeline::tile_fits(n,context_->p_->width,context_->p_->max_output,rows(),down.rows()))) &&
       supported(*this) && supported(up) && supported(down)){
        auto& p=*context_->p_;
        for(const auto& x:inputs)for(float a:x)if(!std::isfinite(a))throw std::invalid_argument("nonfinite GPU input");
        const auto descriptor=[](const HipPackedMatrix& m) {
            const auto bytes=static_cast<unsigned>(ggml_layout(m.ggml_type()).bytes);
            return Projection{static_cast<const std::uint8_t*>(m.device_->data),m.rows(),
                              (m.cols()/256)*bytes,8u,bytes,m.ggml_type()};
        };
        const Group pair{{descriptor(*this),descriptor(up),{}}},last{{descriptor(down),{},{}}};
        y.resize(n);
        for(auto& row:y)row.resize(down.rows());
        p.activate();
        try{
            using Timer=std::chrono::steady_clock;
            const auto begin=Timer::now();
            auto* dst=p.host_input;
            for(const auto& x:inputs)dst=std::copy(x.begin(),x.end(),dst);
            const auto submitted=Timer::now();
            p.dispatch(pair,last,static_cast<unsigned>(cols()),static_cast<unsigned>(rows()),static_cast<unsigned>(down.rows()),static_cast<unsigned>(n));
            const auto queued=Timer::now();
            check(hipStreamSynchronize(p.stream),"GPU FFN synchronization");
            const auto synced=Timer::now();
            for(std::size_t t=0;t<n;++t)
                std::copy_n(p.host_output+t*down.rows(),down.rows(),y[t].data());
            const auto returned=Timer::now();
            p.collect_profile();
            p.upload_seconds+=std::chrono::duration<double>(submitted-begin).count();
            p.submit_seconds+=std::chrono::duration<double>(queued-submitted).count();
            p.wait_seconds+=std::chrono::duration<double>(synced-submitted).count();
            p.compute_return_seconds+=std::chrono::duration<double>(returned-submitted).count();
            for(const auto& row:y)for(float a:row)if(!std::isfinite(a))throw std::overflow_error("GPU FFN overflow");
            if(n>1){++p.counters.prefill_fused;p.counters.prefill_positions+=n;}
            p.completed+=3*n;p.launches+=2;p.wave_launches+=2;p.grouped_launches+=2;
            ++p.counters.fused;p.counters.pipelined+=2;++p.counters.syncs;
        }catch(...){p.poisoned=true;throw;}
        return true;
    }
#endif
    return false;
}
HipPackedMatrix::Columns HipPackedMatrix::feed_forward_batch(const Columns& inputs,
        const HipPackedMatrix& up,const HipPackedMatrix& down)const {
    const auto n=inputs.size();
    if(!n||n>tile)throw std::invalid_argument("GPU feed-forward tile size");
    if(n>1){
        std::array<std::span<const float>,tile> views;
        for(std::size_t t=0;t<n;++t)views[t]=inputs[t];
        Columns y;
        if(fused_batch({views.data(),n},up,down,y))return y;
    }
    auto pair=batch(inputs,&up);
    Columns hidden(n);
    for(std::size_t t=0;t<n;++t)hidden[t]=hip_detail::consume_gate(std::move(pair[t]));
    auto result=down.batch(hidden);
    Columns out(n);
    for(std::size_t t=0;t<n;++t)out[t]=std::move(result[t][0]);
    return out;
}
std::vector<float> HipPackedMatrix::feed_forward(std::span<const float> x,
        const HipPackedMatrix& up,const HipPackedMatrix& down)const {
    Columns y;
    if(fused_batch({&x,1},up,down,y))return std::move(y.front());
    return down.matvec(hip_detail::consume_gate(group(x,&up)));
}
std::vector<float> HipPackedMatrix::matvec(std::span<const float> x)const{
    if(!device_){
        if(!threaded_||!spill_)return host_.matvec(x);
        std::array<Outputs,1> result;
        spill_(host_,{&x,1},result,0);
        return std::move(result[0][0]);
    }
    auto result=group(x);
    return std::move(result[0]);
}
HipPackedMatrix::Outputs HipPackedMatrix::group(std::span<const float> x,
        const HipPackedMatrix* second,const HipPackedMatrix* third)const{
    // The decode input lives through the blocking readback. Avoid passing
    // through an owning vector and its initializer-list copy on every layer.
    return std::move(project_views({&x,1},second,third).front());
}
std::vector<HipPackedMatrix::Outputs> HipPackedMatrix::batch(const Columns& inputs,
        const HipPackedMatrix* second,const HipPackedMatrix* third)const{
    if(inputs.empty()||inputs.size()>tile)throw std::invalid_argument("GPU tile size");
    std::array<std::span<const float>,tile> views;
    for(std::size_t t=0;t<inputs.size();++t)views[t]=inputs[t];
    return project_views({views.data(),inputs.size()},second,third);
}
// A pending projection borrows the caller's original input and destination.
// It never sees the device staging buffers or the private GPU result tile.
struct HipPackedMatrix::Pending {
    const HipPackedMatrix* const* matrices;
    std::span<const hip_detail::Placement> host;
    std::span<Outputs> result;
    void run(std::span<const std::span<const float>> inputs)const{
        for(auto part:host){
            const auto* m=matrices[part.slot];
            if(!m->spill_)throw std::logic_error("missing CPU projection");
            m->spill_(m->host_,inputs,result,part.slot);
        }
    }
};
std::vector<HipPackedMatrix::Outputs> HipPackedMatrix::project_views(
        std::span<const std::span<const float>> inputs,
        const HipPackedMatrix* second,const HipPackedMatrix* third,const Pending* pending)const{
    const auto x=inputs.front();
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
        // Preserve the full prompt tile for each resident subset. A partial
        // QKV offload must not force a device round trip per token per matrix.
        if(pending)throw std::logic_error("overlap requires one GPU launch");
        std::array<hip_detail::Placement,3> parts{};
        const HipPackedMatrix* resident=nullptr;
        for(unsigned i=0;i<count;++i){
            const auto* m=matrices[i];
            parts[i]={m->context_.get(),m->rows(),i};
            if(!m->device_)continue;
            resident=m;
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
            const auto& policy=m->context_->p_->policy;
            if(policy.single!=precision::accurate||policy.batch!=precision::accurate){
                // Preserve both position order and call order for calibration.
                for(std::size_t t=0;t<n;++t)
                    for(unsigned j=0;j<count;++j)result[t][j]=matrices[j]->matvec(inputs[t]);
                return result;
            }
#endif
        }
        if(resident&&resident->context_->p_->cpu_overlap){
            const auto& owner=*resident->context_->p_;
            const auto k=n<=owner.width?hip_detail::overlap_group({parts.data(),count},x.size(),owner.max_output):0;
            if(k){
                const Pending work{matrices,{parts.data()+k,count-k},result};
                const auto* first=matrices[parts[0].slot];
                auto projected=first->project_views(inputs,k==2?matrices[parts[1].slot]:nullptr,nullptr,&work);
                for(std::size_t t=0;t<n;++t)
                    for(std::size_t j=0;j<k;++j)result[t][parts[j].slot]=std::move(projected[t][j]);
                return result;
            }
        }
        if(device_)hip_detail::group_resident({parts.data(),count},context_->p_->max_output);
        for(std::size_t i=0;i<count;){
            const auto slot=parts[i].slot;
            auto* m=matrices[slot];
            if(!parts[i].context){
                if(!m->spill_)throw std::logic_error("missing CPU projection");
                m->spill_(m->host_,inputs,result,slot);
                ++i;
                continue;
            }
            const auto& owner=*m->context_->p_;
            const auto length=hip_detail::group_size({parts.data()+i,count-i},owner.max_output);
            // Each subcall is now guaranteed to take the shared fast path.
            for(std::size_t t=0;t<n;t+=owner.width){
                const auto views=inputs.subspan(t,std::min(n-t,owner.width));
                auto partial=m->project_views(views,length>1?matrices[parts[i+1].slot]:nullptr,
                                              length>2?matrices[parts[i+2].slot]:nullptr);
                for(std::size_t j=0;j<views.size();++j)
                    for(std::size_t k=0;k<length;++k)result[t+j][parts[i+k].slot]=std::move(partial[j][k]);
            }
            i+=length;
        }
        return result;
    }
    auto& p=*context_->p_;
    std::vector<float> flat;
    if(n>1&&!p.host_input)flat.reserve(n*cols());
    for(const auto& v:inputs){
        if(v.size()!=cols())throw std::invalid_argument("GPU input width");
        for(float a:v)if(!std::isfinite(a))throw std::invalid_argument("nonfinite GPU input");
        if(n>1&&!p.host_input)flat.insert(flat.end(),v.begin(),v.end());
    }
    const auto activations=n==1?x:std::span<const float>(flat);
    Group batch{};
    for(unsigned i=0;i<count;++i){
        const auto& m=*matrices[i];
        const auto layout=ggml_layout(m.ggml_type());
        if(layout.width!=1&&layout.width!=32&&layout.width!=256)throw std::invalid_argument("GPU block width");
        const unsigned shift=layout.width==256?8u:layout.width==32?5u:0u;
        batch.part[i]={static_cast<const std::uint8_t*>(m.device_->data),m.rows(),
                       (m.cols()>>shift)*layout.bytes,shift,static_cast<unsigned>(layout.bytes),m.ggml_type()};
    }
    ProjectionTrial* trial=nullptr;
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    // A group containing Q5_K must keep the exact path even if the
    // operator selected an FP32 or INT8 race for Q4_K / Q6_K layers.
    const auto mode=p.policy.for_positions(n,std::any_of(batch.part,batch.part+count,
        [](const Projection& m){return m.type==13;}));
    precision::Race* race=nullptr;
#endif
    if(p.tune&&std::all_of(batch.part,batch.part+count,[](const Projection& m){return m.type>=12 && m.type<=14;})){
        const ShapeKey shape{cols(),n,batch.part[0].rows,batch.part[0].type,
                             batch.part[1].rows,batch.part[1].type,batch.part[2].rows,batch.part[2].type,
                             pending?pending->host.size():0};
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        if(mode!=precision::accurate){
            if(auto it=p.races.find(shape);it!=p.races.end())race=&it->second;
            else if(p.races.size()<256)race=&p.races[shape];
        }
        if(!race)
#endif
        {
        if(auto it=p.trials.find(shape);it!=p.trials.end())trial=&it->second;
        else if(p.trials.size()<256)trial=&p.trials[shape];
        }
    }
    const unsigned existing=n>8&&p.wide_prefill?3u:2u;
    const bool adaptive=p.pipeline && n==1;
    const unsigned ways=existing+(p.grouped?1u:0u)+unsigned(adaptive);
    unsigned plan=trial?trial->plan(ways):0;
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    if(race)plan=existing;
#endif
    const bool piped=adaptive && plan==existing+1;
    const bool grouped=plan==existing||piped;
    const bool wave=plan==1||grouped;
    // Keep an owned reference while testing alternative precision paths.
    // Once selected, scatter mapped output directly into the caller's
    // columns, eliminating a full host tile and its extra copy.
    bool direct=p.host_output && (count>1 || n>1);
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    if(race && race->testing())direct=false;
#endif
    const std::size_t sizes[]{batch.part[0].rows,batch.part[1].rows,batch.part[2].rows};
    if(direct)for(auto& column:result)for(unsigned i=0;i<count;++i)column[i].reserve(sizes[i]);
    std::vector<float> y(direct?0:rows_total*n);
    const auto finite=[&](){
        const auto ok=[](const auto& values){
            return std::all_of(values.begin(),values.end(),[](float a){return std::isfinite(a);});
        };
        if(!direct)return ok(y);
        for(const auto& column:result)for(unsigned i=0;i<count;++i)if(!ok(column[i]))return false;
        return true;
    };
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
    // WMMA converts to half. Preserve the reference for out-of-range activations.
    const bool matrix_safe=mode!=precision::turbo || !race || n<8 || std::all_of(inputs.begin(),inputs.end(),[](const auto& v){
        return std::all_of(v.begin(),v.end(),[](float a){return std::abs(a)<=65504.f;});
    });
#endif
    p.activate();
    try{
        auto execute=[&]([[maybe_unused]] unsigned path){
        const auto begin=std::chrono::steady_clock::now();
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        if(path==precision::turbo&&n==1){
            auto* destination=reinterpret_cast<unsigned char*>(p.host_input);
            for(unsigned c=0;c<cols();c+=32){
                const auto a=precision::pack(x.data()+c);
                std::memcpy(destination,&a,sizeof(a));
                destination+=sizeof(a);
            }
        }else
#endif
        if(p.host_input){
            // The previous call synchronized the result or completed a blocking
            // readback. Populate the coherent UMA workspace before dispatch.
            auto* dst=p.host_input;
            for(const auto& v:inputs)dst=std::copy(v.begin(),v.end(),dst);
        }else{
            check(STRATO_GPU_API(Memcpy)(p.input,activations.data(),activations.size()*sizeof(float),STRATO_GPU_API(MemcpyHostToDevice)),"GPU activation upload");
        }
        const auto submitted=std::chrono::steady_clock::now();
        // Plan 2 is a wide row tile only when the shape has three base
        // competitors. With two base plans it is already the grouped wave.
        auto run=grouped?(n==1?launch_wave<1,true>:n<=4?launch_wave<4,true>:launch_wave<8,true>):
                 plan==2?launch_rows<16>:wave?(n==1?launch_wave<1>:n<=4?launch_wave<4>:launch_wave<8>):
                 (n==1?launch_rows<1>:n<=4?launch_rows<4>:launch_rows<8>);
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        p.start_profile(nullptr);
        if(path){
            const float* source=p.input;
            if(precision::stages_input(path)){
                // Pinned host input stays live until the existing stream wait.
                // Include the ordered copy in the event and end-to-end clocks.
                check(hipMemcpyAsync(p.staged,p.host_input,n*cols()*sizeof(float),
                                     hipMemcpyHostToDevice,nullptr),"GPU activation staging");
                source=p.staged;
            }
            reduced_launch(path,batch,source,p.output,static_cast<unsigned>(rows_total),
                           static_cast<unsigned>(cols()),static_cast<unsigned>(n));
            if(path==precision::turbo&&n==1)++p.counters.int8_dot;
            else if(path==precision::turbo&&n>=8)++p.counters.wmma;
            else ++p.counters.fp32;
        }else if(piped){
            hipLaunchKernelGGL(pipelined_rows,dim3(blocks_for(static_cast<unsigned>(rows_total))),dim3(block_threads),0,0,
                               batch,p.input,p.output,static_cast<unsigned>(rows_total),static_cast<unsigned>(cols()));
            ++p.counters.pipelined;
        }else
#endif
        {
            run(batch,p.input,p.output,static_cast<unsigned>(rows_total),static_cast<unsigned>(cols()),static_cast<unsigned>(n));
        }
        check(STRATO_GPU_API(GetLastError)(),"GPU packed GEMV launch");
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        p.end_profile(nullptr);
#endif
        p.submit_seconds+=std::chrono::duration<double>(std::chrono::steady_clock::now()-submitted).count();
        const auto readback=[&](){
            if(p.host_output){
                // Establish host visibility before reading the mapped allocation.
                check(STRATO_GPU_API(StreamSynchronize)(nullptr),"GPU mapped result synchronization");
                p.wait_seconds+=std::chrono::duration<double>(std::chrono::steady_clock::now()-submitted).count();
                if(direct)hip_detail::split_projection({p.host_output,rows_total*n},{sizes,count},result);
                else std::memcpy(y.data(),p.host_output,y.size()*sizeof(float));
            }else{
                check(STRATO_GPU_API(Memcpy)(y.data(),p.output,y.size()*sizeof(float),STRATO_GPU_API(MemcpyDeviceToHost)),"GPU result download");
            }
        };
        if(pending){
            hip_detail::finish_overlap([&](){pending->run(inputs);},readback);
            ++p.counters.cpu_overlap;
            if(n==1)++p.counters.cpu_overlap_decode;
        }else readback();
        const auto returned=std::chrono::steady_clock::now();
        ++p.counters.syncs;
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        p.collect_profile();
#endif
        p.upload_seconds+=std::chrono::duration<double>(submitted-begin).count();
        p.compute_return_seconds+=std::chrono::duration<double>(returned-submitted).count();
        if(!path && !finite())throw std::overflow_error("GPU projection overflow");
        if(trial)trial->record(std::chrono::duration<double>(returned-submitted).count(),ways);
        if(wave)++p.wave_launches;
        if(grouped&&(path!=2||(n>1&&n<8)))++p.grouped_launches;
        ++p.launches;
        return std::chrono::duration<double>(returned-begin).count();
        };
#if !defined(STRATO_HAS_CUDA) && !defined(STRATO_PHOENIX)
        if(race && race->testing()){
            const double seconds=execute(0);
            race->measure(0,seconds,y,y,0);
            auto ref=y;
            std::vector<float> fp32;
            for(unsigned code=1;code<precision::automatic;++code){
                if(!precision::candidate(mode,code,n))continue;
                if(code==precision::turbo && !matrix_safe){
                    race->valid[code]=false;
                    continue;
                }
                if(!race->valid[code])continue;
                const double elapsed=execute(code);
                const double tolerance=code!=precision::turbo || (n>1&&n<8)?1.e-4:n==1?.02:.005;
                // Preserve both the independent FP64 test and bitwise parity
                // with the original FP32 accumulation order on each probe.
                if(code==precision::fast && mode!=precision::fast && (n>4 || mode!=precision::automatic))fp32=y;
                if(code>=precision::wide)
                    race->valid[code]=fp32.size()==y.size() &&
                        std::memcmp(fp32.data(),y.data(),y.size()*sizeof(float))==0;
                race->measure(code,elapsed,y,ref,tolerance);
                ++p.counters.checks;
                if(!race->valid[code])++p.counters.rejected;
            }
            race->finish(mode);
            y.swap(ref);
        }else if(race&&race->choice && (matrix_safe || race->choice!=precision::turbo)){
            execute(race->choice);
            if(!finite()){
                ++p.counters.rejected;
                race->choice=0;
                execute(0);
            }else if(race->choice==precision::reuse)++p.counters.reuse_used;
            else if(race->choice==precision::quad)++p.counters.quad_used;
            else if(race->choice==precision::oct_rows)++p.counters.oct_used;
            else if(race->choice==precision::stage_quad)++p.counters.stage_quad_used;
            else if(race->choice==precision::stage_wide)++p.counters.stage_wide_used;
            else if(race->choice==precision::stage){
                ++p.counters.stage_used;
                if(n==1)++p.counters.stage_single;
            }else if(race->choice==precision::wide)++p.counters.wide_used;
            else if(race->choice==precision::shared_tile)++p.counters.shared_used;
            else if(race->choice==precision::fast)++p.counters.fast_used;
        }else
#endif
        execute(0);
        p.completed+=count*n;
    }catch(...){p.poisoned=true;throw;}
    if(count==1&&n==1)result[0][0]=std::move(y);
    else if(!direct)hip_detail::split_projection(y,{sizes,count},result);
    return result;
}
}
