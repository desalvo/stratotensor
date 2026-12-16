// SPDX-License-Identifier: EUPL-1.2
#include "strato/quantization.hpp"
#include <iostream>
#include <chrono>
int main(){
    try{
        std::vector<float> x(65539);
        for(std::size_t i=0;i<x.size();++i)x[i]=static_cast<float>(std::sin(static_cast<double>(i)*.013));
        for(unsigned bits:{2u,3u,4u,5u,6u,8u}){
            const auto start=std::chrono::steady_clock::now();
            const strato::QuantizedTensor q(x,bits,x.size()*sizeof(float));
            const auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
            const auto e=q.error(x);
            std::cout<<"{\"bits\":"<<bits<<",\"elements\":"<<x.size()
                <<",\"packed_bytes\":"<<q.storage_bytes()<<",\"fp32_bytes\":"<<x.size()*sizeof(float)
                <<",\"rmse\":"<<e.rmse<<",\"max_abs_error\":"<<e.max_abs
                <<",\"relative_l2\":"<<e.relative_l2<<",\"quantize_ms\":"<<ms<<"}\n";
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
