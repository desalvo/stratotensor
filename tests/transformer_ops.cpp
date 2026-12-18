// SPDX-License-Identifier: EUPL-1.2
#include "strato/transformer_ops.hpp"
#include <iostream>
#include "strato/packed_ops.hpp"
#include <cstring>
#include <random>
void check(bool value) {if(!value)throw std::runtime_error("transformer operation test failed");}
template<class F> void reject(F f){try{f();}catch(const std::invalid_argument&){return;}throw std::runtime_error("expected rejection");}
void packed(){
    using namespace strato;
    const bool simd=kernel_supported(Kernel::avx2);
    std::mt19937 rng(6345);
    std::uniform_real_distribution<float> gates(-32.0f,32.0f),weights(-5.0f,5.0f);
    for(std::size_t n=1;n<=512;++n){
        std::vector<float> g(n),u(n);
        for(std::size_t i=0;i<n;++i){g[i]=gates(rng);u[i]=weights(rng);}
        if(n>=8){
            g[0]=-0.f;g[1]=0.f;g[2]=32.f;g[3]=-32.f;
            u[0]=-1.f;u[2]=std::numeric_limits<float>::denorm_min();
            g[4]=1000.f;g[5]=-1000.f;
        }
        check(packed_ops::normalize(g,u,1e-5,simd)==rmsnorm(g,u,1e-5));
        auto expected=swiglu(g,u);
        packed_ops::activate(g,u,simd);
        check(std::memcmp(expected.data(),g.data(),n*sizeof(float))==0);
        check(packed_ops::finite(g,simd));
        g[n/2]=std::numeric_limits<float>::infinity();
        check(!packed_ops::finite(g,simd));
        reject([&]{packed_ops::activate(g,u,simd);});
        g[n/2]=std::numeric_limits<float>::quiet_NaN();
        check(!packed_ops::finite(g,simd));
        reject([&]{packed_ops::normalize(g,u,1e-5,simd);});
    }
    std::vector<float> g(8,3),u(8,std::numeric_limits<float>::max());
    try{packed_ops::activate(g,u,simd);check(false);}catch(const std::overflow_error&){}
    g.assign(8,1);u[5]=std::numeric_limits<float>::infinity();
    reject([&]{packed_ops::activate(g,u,simd);});
    reject([&]{packed_ops::normalize(g,u,1e-5,simd);});
}
int main(){
    try{
        packed();
        const std::vector<float> x{1,2,3,4,5,6};
        check(strato::rope(x,1,6,4,0)==x);
        const auto y=strato::rope(x,1,6,4,1);
        check(std::abs(y[0]-(std::cos(1.0)-3*std::sin(1.0)))<1e-6);
        check(std::abs(y[2]-(std::sin(1.0)+3*std::cos(1.0)))<1e-6);
        check(y[4]==5 && y[5]==6);
        reject([&]{strato::rope(x,1,6,3,1);});
        const auto s=strato::swiglu(std::vector<float>{0,1,-1000},std::vector<float>{2,2,2});
        check(s[0]==0 && std::abs(s[1]-2/(1+std::exp(-1.0)))<1e-6 && s[2]==0);
        reject([]{strato::swiglu(std::vector<float>{1},std::vector<float>{});});
        check(strato::greedy_token(std::vector<float>{-4,2,2,1})==1);
        reject([]{strato::greedy_token(std::vector<float>{0,std::numeric_limits<float>::quiet_NaN()});});
        std::cout<<"Transformer reference operations passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
