// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "hip_quant.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <span>
#include <string_view>
#include <stdexcept>
#if defined(__HIPCC__)
#define STRATO_PREC __device__ __host__ inline
#else
#define STRATO_PREC inline
#endif
namespace strato::precision {
struct Activation {
    float scale;
    int sum;
    unsigned words[8];
};
static_assert(sizeof(Activation)==40);
inline Activation pack(const float* x){
    Activation a{};
    float peak=0;
    for(unsigned i=0;i<32;++i){
        if(!std::isfinite(x[i]))throw std::overflow_error("nonfinite activation");
        peak=std::max(peak,std::abs(x[i]));
    }
    a.scale=peak/127.f;
    if(!a.scale)return a;
    for(unsigned i=0;i<32;++i){
        const int q=std::clamp(static_cast<int>(std::round(x[i]/a.scale)),-127,127);
        a.words[i/4]|=(static_cast<unsigned>(q)&255u)<<(8*(i%4));
        a.sum+=q;
    }
    return a;
}
STRATO_PREC int dot(unsigned a,unsigned b,int acc){
#if defined(__HIP_DEVICE_COMPILE__) && defined(__gfx1151__)
    return __builtin_amdgcn_sudot4(true,static_cast<int>(a),true,static_cast<int>(b),acc,false);
#else
    for(unsigned i=0;i<4;++i){
        const int x=static_cast<int>((a>>(8*i))&255u);
        const int y=static_cast<int>((b>>(8*i))&255u);
        acc+=(x<128?x:x-256)*(y<128?y:y-256);
    }
    return acc;
#endif
}
// Four lanes per 32 activations. Pack eight signed values per lane without
// requantizing the original K codes. Subtract the Q4 minimum only once.
template<unsigned Type>
STRATO_PREC float dot_lane(const std::uint8_t* b,const Activation& x,unsigned lane){
    static_assert(Type==12 || Type==14);
    const unsigned g=lane/4,part=lane%4;
    int acc=0;
    for(unsigned j=0;j<2;++j){
        unsigned codes=0;
        for(unsigned k=0;k<4;++k){
            const unsigned pos=8*part+4*j+k;
            unsigned q;
            if constexpr(Type==12){
                q=(b[16+(g/2)*32+pos]>>(4*(g%2)))&15u;
            }else{
                const unsigned h=g/4,r=g%4;
                const unsigned lo=b[64*h+(r%2)*32+pos],hi=b[128+32*h+pos];
                q=((((lo>>(4*(r/2)))&15u)|(((hi>>(2*r))&3u)<<4))-32u)&255u;
            }
            codes|=q<<(8*k);
        }
        acc=dot(codes,x.words[2*part+j],acc);
    }
    if constexpr(Type==12){
        const auto* s=b+4;
        const unsigned scale=g<4?s[g]&63u:(s[g+4]&15u)|((s[g-4]>>6)<<4);
        const unsigned offset=g<4?s[g+4]&63u:(s[g+4]>>4)|((s[g]>>6)<<4);
        return x.scale*((hip_quant::half(b)*float(scale))*float(acc)-
                        (part==0?(hip_quant::half(b+2)*float(offset))*float(x.sum):0.f));
    }else{
        const int scale=hip_quant::signed_byte(b[192+2*g+part/2]);
        return x.scale*(hip_quant::half(b+208)*float(scale))*float(acc);
    }
}

enum Path : unsigned { accurate,fast,turbo,wide,shared_tile,reuse,quad,stage,oct_rows,stage_quad,stage_wide,automatic };
inline bool stages_input(unsigned path) noexcept {
    return path==stage || path==stage_quad || path==stage_wide;
}
// Turbo is explicitly requested only. Local projection tolerance failed
// to detect a token divergence in the Early.56 mixed selection.
inline bool candidate(Path mode,unsigned code,std::size_t n){
    if(code==accurate||code>=automatic)return false;
    // Keep input placement experiments out of automatic selection.
    if(code==stage_wide)return mode==stage_wide && n>4;
    if(code>=reuse)return code==mode && (code==stage || n==1);
    if(code==turbo)return mode==turbo;
    if(code==fast)return mode!=accurate && mode!=turbo;
    return n>4 && (mode==automatic || code==mode);
}
// The output head and any single-position tail stay on the decode path.
// Resolve to a concrete Race input before indexing its fixed arrays.
struct Policy {
    Path single=accurate, batch=accurate;
    Path for_positions(std::size_t n,bool contains_q5=false)const noexcept{
        if(contains_q5)return accurate;
        if(n==1)return single;
        if(n<=4 && batch==stage_wide)return stage;
        if(n<=4 && (batch==wide || batch==shared_tile))return fast;
        return batch;
    }
    bool fuse_prefill(bool opt_in)const noexcept{return opt_in && batch==accurate;}
};
inline Policy policy(std::string_view value){
    if(value=="prefill")return {accurate,fast};
    if(value=="fast")return {fast,fast};
    if(value=="wide")return {fast,wide};
    if(value=="shared")return {fast,shared_tile};
    if(value=="reuse")return {reuse,shared_tile};
    if(value=="quad")return {quad,shared_tile};
    if(value=="stage")return {stage,stage};
    if(value=="hybrid")return {quad,stage};
    if(value=="oct")return {oct_rows,stage};
    if(value=="stagequad")return {stage_quad,stage};
    if(value=="stagewide")return {quad,stage_wide};
    if(value=="turbo")return {turbo,turbo};
    if(value=="auto")return {automatic,automatic};
    return {};
}
struct Race {
    unsigned used=0,choice=0;
    std::array<bool,automatic> valid{};
    Race(){valid.fill(true);}
    double times[automatic][3]{};
    bool testing() const {return used<4;}
    void measure(unsigned path,double seconds,std::span<const float> output,std::span<const float> ref,
                 double tolerance){
        if(!testing() || path>=automatic)return;
        if(path){
            double err=0,norm=0;
            for(std::size_t i=0;i<ref.size();++i){
                const double delta=double(output[i])-ref[i];
                err+=delta*delta;
                norm+=double(ref[i])*ref[i];
            }
            valid[path]&=std::isfinite(err)&&err<=tolerance*tolerance*norm;
        }
        if(used)times[path][used-1]=seconds;
    }
    void finish(Path requested){
        if(!testing())return;
        if(requested!=automatic){
            choice=valid[requested]?static_cast<unsigned>(requested):0u;
            used=4;
        }else if(++used==4){
            for(auto& row:times)std::sort(row,row+3);
            for(unsigned i=1;i<=shared_tile;++i)
                if(i!=turbo && valid[i] && times[i][1]>0 && times[i][1]<.97*times[0][1]
                   && times[i][1]<times[choice][1])choice=i;
        }
    }
};
}
#undef STRATO_PREC
