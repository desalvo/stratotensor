// SPDX-License-Identifier: EUPL-1.2
#include "strato/quantization.hpp"
#include <iostream>
void check(bool v){if(!v)throw std::runtime_error("quantization test failed");}
template<class E,class F> void reject(F f){try{f();}catch(const E&){return;}throw std::runtime_error("expected rejection");}
int main(){
    try{
        std::vector<float> x(67);
        for(std::size_t i=0;i<x.size();++i)x[i]=static_cast<float>(static_cast<int>(i%17)-8)/8.0f;
        for(unsigned bits:{2u,3u,4u,5u,6u,8u}){
            const auto expected=3*(sizeof(float)+4*bits);
            strato::QuantizedTensor q(x,bits,expected);
            check(q.storage_bytes()==expected && q.bits()==bits && q.size()==x.size());
            const auto d=q.dequantize(x.size()*sizeof(float));
            const double max_error=1.0/(2*((1u<<(bits-1))-1))+1e-6;
            for(std::size_t i=0;i<x.size();++i)check(std::abs(d[i]-x[i])<=max_error);
            check(q.error(x).max_abs<=max_error);
            reject<std::length_error>([&]{strato::QuantizedTensor insufficient(x,bits,expected-1);});
            reject<std::length_error>([&]{q.dequantize(0);});
            reject<std::out_of_range>([&]{q.value(x.size());});
        }
        reject<std::invalid_argument>([&]{strato::QuantizedTensor q(x,7,4096);});
        x[0]=std::numeric_limits<float>::quiet_NaN();
        reject<std::invalid_argument>([&]{strato::QuantizedTensor q(x,4,4096);});
        const std::vector<float> zeros(33,0);
        const strato::QuantizedTensor z(zeros,3,4096);
        check(z.dequantize(4096)==zeros && z.error(zeros).rmse==0);
        std::cout<<"Quantization reference checks passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
