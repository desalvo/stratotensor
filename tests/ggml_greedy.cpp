// SPDX-License-Identifier: EUPL-1.2
#include "strato/ggml_greedy.hpp"
#include <algorithm>
#include <bit>
#include <iostream>
#include <limits>
#include <random>
#include <vector>

using namespace strato_greedy;
static int reduce(const std::vector<float> & x) {
    const int blocks = groups(static_cast<int>(x.size()));
    const Best none{0,0x7fffffff};
    std::vector<Best> tmp(blocks, none);
    for (size_t j = 0; j < x.size(); ++j) {
        auto & b = tmp[(j/width) % blocks];
        b = choose(b, candidate(std::bit_cast<uint32_t>(x[j]),static_cast<int>(j)));
    }
    Best best = none;
    for (auto it = tmp.rbegin(); it != tmp.rend(); ++it) best = choose(best, *it);
    return best.index;
}
int main() {
    std::mt19937 rand(7);
    for (int n : {1,31,32,33,255,256,257,8192,8193,49152,151936,262147}) {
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
            if (reduce(x)!=expected) return 1;
        }
    }
    std::cout << "240 greedy reductions matched scalar selection\n";
}
