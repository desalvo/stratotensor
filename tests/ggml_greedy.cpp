// SPDX-License-Identifier: EUPL-1.2
#include "strato/ggml_greedy.hpp"
#include <algorithm>
#include <bit>
#include <iostream>
#include <limits>
#include <random>
#include <vector>

using namespace strato_greedy;
static int reduce(const std::vector<float> & x, bool packed) {
    const int blocks = groups(static_cast<int>(x.size()));
    const Best none{0,0x7fffffff};
    std::vector<Best> tmp(blocks, none);
    if (packed && x.size()%4==0 && blocks>1) {
        for (size_t j=0; j<x.size(); j+=4) {
            auto & b=tmp[(j/(4*width))%blocks];
            b=choose(b,four(std::bit_cast<uint32_t>(x[j]),std::bit_cast<uint32_t>(x[j+1]),
                            std::bit_cast<uint32_t>(x[j+2]),std::bit_cast<uint32_t>(x[j+3]),int(j)));
        }
    } else for (size_t j = 0; j < x.size(); ++j) {
        auto & b = tmp[(j/width) % blocks];
        b = choose(b, candidate(std::bit_cast<uint32_t>(x[j]),static_cast<int>(j)));
    }
    Best best = none;
    for (int lane = final_width-1; lane >= 0; --lane)
        best = choose(best, lane_best(tmp.data(),blocks,lane));
    return best.index;
}
int main() {
    // Every possible partial count, row boundaries, and a tie across lanes.
    for (int count=1; count<=256; ++count) {
        std::vector<Best> rows(8*count,Best{1u,0});
        for (int r=0; r<8; ++r) {
            rows[r*count]={3u,100+r};
            rows[r*count+count-1]={3u,7-r};
        }
        for (int r=0; r<8; ++r) {
            Best best{0u,0x7fffffff};
            for (int lane=0; lane<final_width; ++lane)
                best=choose(best,lane_best(rows.data()+r*count,count,lane));
            if (best.key!=3u || best.index!=7-r) return 2;
        }
    }
    std::mt19937 rand(7);
    for (int n : {1,31,32,33,255,256,257,8192,8193,8196,49152,151936,262147,262148}) {
        for (int trial=0; trial<20; ++trial) {
            std::vector<float> x(n);
            for (float & v : x) v = static_cast<float>(static_cast<int>(rand()%101)-50);
            if (trial==0) std::fill(x.begin(),x.end(),-std::numeric_limits<float>::infinity());
            if (trial==1) x[0] = std::numeric_limits<float>::quiet_NaN();
            if (trial==2) x.back() = std::numeric_limits<float>::quiet_NaN();
            if (trial==3) x[n/2] = x.back() = std::numeric_limits<float>::infinity();
            if (trial==4) {std::fill(x.begin(),x.end(),0.0f); x[0]=-0.0f;}
            int expected = 0;
            for (int j=1; j<n; ++j) if (x[j]>x[expected]) expected=j;
            if (reduce(x,false)!=expected || reduce(x,true)!=expected) return 1;
        }
    }
    std::cout << "560 greedy reductions matched scalar selection\n";
}
