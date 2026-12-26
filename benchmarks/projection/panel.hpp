// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_matrix.hpp"
#include <chrono>
#include <iomanip>
#include <iostream>
#include <random>

// Single storage buffer shared by the Vulkan and Metal probes. Word offsets in
// the header are independent of device alignment requirements for descriptors.
namespace panel {
constexpr std::uint32_t rows=37, blocks=3, width=blocks*256, tokens=5;
constexpr std::uint32_t weights=8, input=weights+rows*blocks*36, output=input+tokens*width;
constexpr std::uint32_t words=output+tokens*rows+1, marker=0x7fc00000;
using Buffer=std::array<std::uint32_t,words>;
inline Buffer fixture(unsigned count){
    static_assert(std::endian::native==std::endian::little);
    if(count!=1 && count!=tokens) throw std::invalid_argument("unsupported token count");
    Buffer b{rows, blocks, count, weights, input, output};
    std::mt19937 rng(1151);
    for(unsigned i=weights;i<input;++i){
        // Exact signed half step and nonzero offset. Random packed six-bit scales.
        b[i]=(i-weights)%36 ? rng() : (i%72==weights ? 0x24002000u : 0x2000a400u);
    }
    for(unsigned i=input;i<output;++i)
        b[i]=std::bit_cast<std::uint32_t>(static_cast<float>(int(rng()%513)-256)/1024.f);
    std::fill(b.begin()+output,b.end(),marker);
    return b;
}
inline double reference(const Buffer& b,unsigned token,unsigned row){
    std::array<float,width> x;
    for(unsigned i=0;i<width;++i) x[i]=std::bit_cast<float>(b[input+token*width+i]);
    auto packed=reinterpret_cast<const std::uint8_t*>(b.data()+weights+row*blocks*36);
    double sum=0;
    for(unsigned k=0;k<blocks;k++) sum+=strato::ggml_scalar_dot(12,packed+k*144,x.data()+k*256);
    return sum;
}
inline void verify(const Buffer& original,const Buffer& actual,const char* api,const char* kind,double ms){
    const auto n=original[2]*rows;
    if(!std::equal(original.begin(),original.begin()+output,actual.begin()) ||
       !std::equal(original.begin()+output+n,original.end(),actual.begin()+output+n))
        throw std::runtime_error("projection changed a guard or input");
    double worst=0;
    for(unsigned i=0;i<n;++i){
        auto result=std::bit_cast<float>(actual[output+i]);
        auto error=std::abs(reference(original,i/rows,i%rows)-result);
        if(!std::isfinite(result) || error>0.0001) throw std::runtime_error("Q4_K output mismatch");
        worst=std::max(worst,error);
    }
    std::cout<<"{\"api\":\""<<api<<"\",\"deviceType\":\""<<kind
             <<"\",\"operation\":\"Q4_K\",\"tokens\":"<<original[2]<<",\"rows\":"<<rows
             <<",\"width\":"<<width<<",\"maxAbsError\":"<<worst<<",\"submitWaitMs\":"<<ms
             <<",\"scope\":\"synthetic projection only\"}\n";
}
using Clock=std::chrono::steady_clock;
inline double elapsed(Clock::time_point start){
    return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}
}
