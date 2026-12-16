// SPDX-License-Identifier: EUPL-1.2
#include "strato/simd.hpp"
#include <chrono>
#include <iostream>
int main() {
    try {
        constexpr std::size_t rows=512,cols=1025,repeats=12;
        std::vector<float> w(rows*cols),x(cols);
        for(std::size_t i=0;i<w.size();++i) w[i]=static_cast<float>(static_cast<int>(i%31)-15)/15.0f;
        for(std::size_t i=0;i<x.size();++i) x[i]=static_cast<float>(static_cast<int>(i%17)-8)/8.0f;
        const strato::Q4Matrix m(rows,cols,w);
        const auto reference=m.matvec(x);
        for(auto k:{strato::Kernel::scalar,strato::Kernel::avx2,strato::Kernel::avx512,strato::Kernel::neon}) {
            if(!strato::kernel_supported(k)) continue;
            const auto warm=strato::matvec(m,x,k);
            double max_error=0,checksum=0;
            for(std::size_t i=0;i<rows;++i) {
                const double err=std::abs(static_cast<double>(warm[i])-reference[i]);
                max_error=std::max(max_error,err);
                if(err>1e-5*(1+std::abs(reference[i]))) throw std::runtime_error("kernel parity failure");
            }
            std::vector<double> samples;
            for(std::size_t i=0;i<repeats;++i) {
                const auto t=std::chrono::steady_clock::now();
                const auto y=strato::matvec(m,x,k);
                samples.push_back(std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count());
                checksum+=y[i%rows];
            }
            std::sort(samples.begin(),samples.end());
            std::cout << "{\"kernel\":\"" << strato::kernel_name(k) << "\",\"rows\":" << rows
                << ",\"cols\":" << cols << ",\"p50_ms\":" << (samples[5]+samples[6])/2
                << ",\"p95_ms\":" << samples.back() << ",\"max_abs_error\":" << max_error
                << ",\"checksum\":" << checksum << "}\n";
        }
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
