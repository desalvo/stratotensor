// SPDX-License-Identifier: EUPL-1.2
#include "strato/kv_cache.hpp"
#include "strato/attention.hpp"
#include <iostream>
#include <random>
void check(bool v) { if (!v) throw std::runtime_error("KV test failed"); }
template<class E,class F> void reject(F f) {
    try { f(); } catch (const E&) { return; }
    throw std::runtime_error("expected rejection");
}
void tiled(){
    std::mt19937 gen(23177);
    auto sample=[&](std::size_t n){
        std::vector<float> x(n);
        for(auto& v:x)v=static_cast<float>(static_cast<int>(gen()%2001)-1000)/149;
        return x;
    };
    for(std::size_t dim:{1,3,8,14,64,128}){
        for(std::size_t capacity:{7,8,9,16,29,65}){
            const auto bytes=capacity*dim*3*2*sizeof(float);
            strato::KVCache plain(capacity,3,dim,bytes),blocked(capacity,3,dim,bytes);
            for(std::size_t keep:{0,3,1,7,0}){
                plain.rewind(keep);
                blocked.rewind(keep);
                std::vector<std::vector<float>> q,expected;
                for(auto t=keep;t<capacity;++t){
                    auto k=sample(3*dim),v=sample(3*dim);
                    plain.append(k,v);
                    blocked.append(k,v,true);
                    q.push_back(sample(9*dim));
                    expected.push_back(plain.decode(q.back(),9));
                }
                check(blocked.bytes()==bytes);
                reject<std::invalid_argument>([&]{blocked.decode_prefix(sample(9*dim),9,0);});
                reject<std::invalid_argument>([&]{blocked.decode_prefix(sample(9*dim),9,capacity+1);});
                for(auto t=keep;t<capacity;++t)
                    check(blocked.decode_prefix(q[t-keep],9,t+1)==expected[t-keep]);
                auto query=sample(6*dim);
                check(blocked.decode(query,6)==plain.decode(query,6));
            }
            blocked.reset();
            auto key=sample(3*dim);
            blocked.append(key,key);
            check(blocked.decode(key,3)==key);
        }
    }
}
int main() {
    try {
        tiled();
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
