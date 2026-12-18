// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
namespace strato {
struct Rotation {
    double c,s;
    Rotation(std::uint64_t position,double theta,std::size_t i,std::size_t dimension){
        const double angle=static_cast<double>(position)*std::pow(theta,-2.0*static_cast<double>(i)/static_cast<double>(dimension));
        c=std::cos(angle);
        s=std::sin(angle);
    }
};
// Reference Llama-style split-half rotary embedding. Position is an absolute
// token index. Input layout [heads, head_dim]. Partial rotary dims supported.
inline std::vector<float> rope(std::span<const float> x,std::size_t heads,
    std::size_t dim,std::size_t rotary_dim,std::uint64_t position,double theta=10000.0,bool interleaved=false,
    std::span<const Rotation> rotations={}) {
    if((!rotations.empty()&&rotations.size()!=rotary_dim/2)||!heads || !dim || !rotary_dim || rotary_dim>dim || rotary_dim%2 ||
       x.size()!=checked_product(heads,dim) || !std::isfinite(theta) || theta<=1 ||
       position>9007199254740991ULL)
        throw std::invalid_argument("invalid RoPE shape or parameters");
    for(float a:x) if(!std::isfinite(a)) throw std::invalid_argument("nonfinite RoPE input");
    std::vector<float> out(x.begin(),x.end());
    const auto half=rotary_dim/2;
    for(std::size_t i=0;i<half;++i) {
        const auto [c,s]=rotations.empty()?Rotation(position,theta,i,rotary_dim):rotations[i];
        if(!std::isfinite(c)||!std::isfinite(s))throw std::invalid_argument("invalid rotation");
        for(std::size_t h=0;h<heads;++h) {
            const auto j=h*dim+(interleaved?2*i:i),k=j+(interleaved?1:half);
            const double a=x[j],b=x[k];
            const double u=a*c-b*s,v=a*s+b*c;
            if(std::abs(u)>std::numeric_limits<float>::max() || std::abs(v)>std::numeric_limits<float>::max())
                throw std::overflow_error("RoPE output out of range");
            out[j]=static_cast<float>(u);out[k]=static_cast<float>(v);
        }
    }
    return out;
}
inline void swiglu_inplace(std::span<float> gate,std::span<const float> up) {
    if(gate.empty() || gate.size()!=up.size()) throw std::invalid_argument("invalid SwiGLU shape");

    for(std::size_t i=0;i<gate.size();++i) {
        const double g=gate[i],u=up[i];
        if(!std::isfinite(g)||!std::isfinite(u)) throw std::invalid_argument("nonfinite SwiGLU input");
        const double z=std::exp(-std::abs(g));
        const double sigmoid=(g>=0?1.0:z)/(1.0+z);
        const double value=g*sigmoid*u;
        if(!std::isfinite(value)||std::abs(value)>std::numeric_limits<float>::max())
            throw std::overflow_error("SwiGLU output out of range");
        gate[i]=static_cast<float>(value);
    }
}
inline std::vector<float> swiglu(std::span<const float> gate,std::span<const float> up) {
    std::vector<float> out(gate.begin(),gate.end());
    swiglu_inplace(out,up);
    return out;
}
inline std::size_t greedy_token(std::span<const float> logits) {
    if(logits.empty()) throw std::invalid_argument("empty logits");
    std::size_t best=0;
    for(std::size_t i=0;i<logits.size();++i) {
        if(!std::isfinite(logits[i])) throw std::invalid_argument("nonfinite logits");
        if(logits[i]>logits[best]) best=i;
    }
    return best;
}
}
