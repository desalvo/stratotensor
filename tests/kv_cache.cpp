// SPDX-License-Identifier: EUPL-1.2
#include "strato/kv_cache.hpp"
#include "strato/attention.hpp"
#include <iostream>
void check(bool v) { if (!v) throw std::runtime_error("KV test failed"); }
template<class E,class F> void reject(F f) {
    try { f(); } catch (const E&) { return; }
    throw std::runtime_error("expected rejection");
}
int main() {
    try {
        reject<std::length_error>([]{strato::KVCache c(2,1,1,15);});
        strato::KVCache c(2,1,1,16);
        const std::vector<float> q{0,0}, k{0}, a{2}, b{6}, bad{std::numeric_limits<float>::quiet_NaN()};
        reject<std::invalid_argument>([&]{c.decode(q,2);});
        c.append(k,a);
        check(c.decode(q,2)==std::vector<float>({2,2}));
        reject<std::invalid_argument>([&]{c.append(k,bad);});
        check(c.size()==1);
        c.append(k,b);
        check(c.bytes()==16 && c.size()==2);
        const auto full=strato::causal_attention(std::vector<float>{0,0,0,0},std::vector<float>{0,0},
            std::vector<float>{2,6},2,2,1,1);
        check(c.decode(q,2)==std::vector<float>(full.begin()+2,full.end()));
        reject<std::length_error>([&]{c.append(k,a);});
        c.reset();
        c.append(k,b);
        check(c.size()==1 && c.decode(q,2)==std::vector<float>({6,6}));
        std::cout << "KV reference checks passed\n";
    } catch (const std::exception& e) {std::cerr << e.what() << '\n';return 1;}
}
