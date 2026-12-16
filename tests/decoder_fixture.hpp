// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/decoder.hpp"
namespace strato_fixture {
inline std::vector<float> tensor(std::size_t n,std::size_t seed,bool norm=false){
    std::vector<float> w(n);
    for(std::size_t i=0;i<n;++i)
        w[i]=static_cast<float>(static_cast<int>((i*7+seed*11)%23)-11)/32.0f+(norm?1.0f:0.0f);
    return w;
}
inline strato::DecoderShape shape(){return {8,8,2,1,12,2,16};}
inline strato::DecoderWeights weights(){
    strato::DecoderWeights w{tensor(64,1),tensor(8,3,true),tensor(64,2),{}};
    for(std::size_t i=0;i<2;++i){
        const auto s=10+i*10;
        w.layers.push_back({tensor(8,s,true),tensor(64,s+1),tensor(32,s+2),
            tensor(32,s+3),tensor(64,s+4),tensor(8,s+5,true),
            tensor(96,s+6),tensor(96,s+7),tensor(96,s+8)});
    }
    return w;
}
}
