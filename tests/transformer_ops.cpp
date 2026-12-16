// SPDX-License-Identifier: EUPL-1.2
#include "strato/transformer_ops.hpp"
#include <iostream>
void check(bool value) {if(!value)throw std::runtime_error("transformer operation test failed");}
template<class F> void reject(F f){try{f();}catch(const std::invalid_argument&){return;}throw std::runtime_error("expected rejection");}
int main(){
    try{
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
