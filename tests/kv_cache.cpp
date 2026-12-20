// SPDX-License-Identifier: EUPL-1.2
#include "strato/hybrid_attention.hpp"
#include "strato/attention.hpp"
#include <iostream>
#include <random>
#include <cstring>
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
void exact(const std::vector<float>& left,const std::vector<float>& right){
    check(left.size()==right.size()&&std::memcmp(left.data(),right.data(),left.size()*sizeof(float))==0);
}
void hybrid(bool measure){
    const std::size_t heads=32,kv=8,dim=128;
    const std::size_t prompt=measure?1016:41,total=prompt+(measure?191:6);
    auto sample=[](std::size_t n,std::size_t seed){
        std::mt19937 gen(static_cast<unsigned>(seed));
        std::vector<float> x(n);
        for(auto& v:x)v=static_cast<float>(static_cast<int>(gen()%2001)-1000)/741;
        return x;
    };
    std::vector<std::vector<float>> expected;
    for(const auto count:{0u,1u,2u,4u,8u}){
        strato::HybridAttention team(count);
        strato::KVCache cache(total,kv,dim,total*kv*dim*8);
        for(std::size_t t=0;t<prompt;){
            const auto past=t;
            std::vector<std::vector<float>> queries;
            for(;t<std::min(prompt,past+16);++t){
                cache.append(sample(kv*dim,t),sample(kv*dim,t+5000),team.tiled());
                queries.push_back(sample(heads*dim,t+10000));
                if(!count)expected.push_back(cache.decode(queries.back(),heads));
            }
            team.prefill(cache,queries,heads,past);
            for(std::size_t i=0;i<queries.size();++i)exact(queries[i],expected[past+i]);
        }
        for(auto t=prompt;t<total;++t){
            cache.append(sample(kv*dim,t),sample(kv*dim,t+5000),team.tiled());
            const auto q=sample(heads*dim,t+10000);
            if(!count)expected.push_back(cache.decode(q,heads));
            exact(team.step(cache,q,heads),expected[t]);
        }
        if(measure)std::cout<<"workers="<<count<<" tiled="<<team.tiled()
            <<" prefill_s="<<team.prefill_seconds()<<" decode_s="<<team.decode_seconds()<<'\n';
        std::vector<std::vector<float>> invalid(16,sample(heads*dim,33));
        invalid[4].front()=std::numeric_limits<float>::quiet_NaN();
        reject<std::invalid_argument>([&]{team.prefill(cache,invalid,heads,total-16);});
        reject<std::invalid_argument>([&]{team.prefill(cache,invalid,heads,total-17);});
        cache.reset();
        team.clear_times();
        check(!team.prefill_seconds()&&!team.decode_seconds());
        cache.append(sample(kv*dim,0),sample(kv*dim,5000),team.tiled());
        exact(team.step(cache,sample(heads*dim,10000),heads),expected.front());
    }
}
int main(int argc,char** argv){
    try {
        tiled();
        hybrid(argc==2 && std::string_view(argv[1])=="--measure");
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
