// SPDX-License-Identifier: EUPL-1.2
#include "strato/attention.hpp"
#include <iostream>
void check(bool v) { if (!v) throw std::runtime_error("attention test failed"); }
int main() {
    try {
        const std::vector<float> q{0,0,0,0}, k{0,0}, v{2,6};
        const auto y=strato::causal_attention(q,k,v,2,2,1,1);
        check(y.size()==4 && y[0]==2 && y[1]==2 && y[2]==4 && y[3]==4);
        const std::vector<float> q2{100,100}, k2{100,-100};
        const auto z=strato::causal_attention(q2,k2,v,2,1,1,1);
        check(z[0]==2 && z[1]==2);
        const auto n=strato::rmsnorm(std::vector<float>{3,4},std::vector<float>{1,1});
        check(std::abs(n[0]-3/std::sqrt(12.50001))<1e-5 && std::abs(n[1]-4/std::sqrt(12.50001))<1e-5);
        bool rejected=false;
        try { strato::causal_attention(q,k,v,2,3,2,1); } catch (const std::invalid_argument&) { rejected=true; }
        check(rejected);
        std::cout << "Attention reference checks passed\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
