// SPDX-License-Identifier: EUPL-1.2
#include "strato/packed_matrix.hpp"
#include <chrono>
#include <iostream>
#include <random>

int main(){
    try{
        constexpr std::size_t rows=768,cols=1536,repetitions=8;
        if(!strato::packed_kernel_supported(strato::PackedKernel::avx2)){
            std::cout<<"{\"classification\":\"synthetic-candidate\",\"avx2_supported\":false}\n";
            return 0;
        }
        std::mt19937 rng(76123);
        for(const std::uint32_t type:{2u,8u,12u,13u,14u}){
            const auto layout=strato::ggml_layout(type);
            std::vector<std::uint8_t> data(strato::PackedMatrix::required_bytes(rows,cols,type));
            for(auto& v:data)v=static_cast<std::uint8_t>(rng());
            for(std::size_t start=0;start<data.size();start+=layout.bytes){
                const auto scale=start+(type==14?208u:0u);
                data[scale]=0;data[scale+1]=0x20;
                if(type==12||type==13){data[start+2]=0;data[start+3]=0x18;}
            }
            const strato::PackedMatrix scalar(rows,cols,type,data);
            const strato::PackedMatrix simd(rows,cols,type,data,strato::PackedKernel::avx2);
            std::vector<float> x(cols);
            for(auto& v:x)v=static_cast<float>(static_cast<int>(rng()%2001u)-1000)/1000.0f;
            const auto reference=scalar.matvec(x);
            const auto candidate=simd.matvec(x);
            double max_error=0,scale=0;
            for(std::size_t r=0;r<rows;++r){
                max_error=std::max(max_error,std::abs(static_cast<double>(candidate[r])-reference[r]));
                scale=std::max(scale,std::abs(static_cast<double>(reference[r])));
            }
            if(max_error>1e-5*std::max(1.0,scale))throw std::runtime_error("packed SIMD numerical mismatch");
            double checksum=0;
            const auto timed=[&](const strato::PackedMatrix& m){
                const auto start=std::chrono::steady_clock::now();
                for(std::size_t i=0;i<repetitions;++i){
                    const auto y=m.matvec(x);checksum+=y[i%rows];
                }
                return std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
            };
            // Alternate ordering across paired trials, retain medians.
            std::array<double,5> st{},vt{};
            for(std::size_t i=0;i<st.size();++i){
                if(i%2==0){st[i]=timed(scalar);vt[i]=timed(simd);}
                else{vt[i]=timed(simd);st[i]=timed(scalar);}
            }
            std::sort(st.begin(),st.end());std::sort(vt.begin(),vt.end());
            std::cout<<"{\"classification\":\"synthetic-candidate\",\"ggml_type\":"<<type
                     <<",\"rows\":"<<rows<<",\"cols\":"<<cols
                     <<",\"repetitions_per_trial\":"<<repetitions<<",\"trials\":"<<st.size()
                     <<",\"scalar_median_seconds\":"<<st[2]<<",\"avx2_median_seconds\":"<<vt[2]
                     <<",\"max_abs_error\":"<<max_error<<",\"checksum\":"<<checksum<<"}\n";
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
