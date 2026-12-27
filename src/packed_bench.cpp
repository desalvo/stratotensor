// SPDX-License-Identifier: EUPL-1.2
#include "strato/packed_columns.hpp"
#include <chrono>
#include <iostream>
#include <random>

#ifdef STRATO_X86_TARGETS
// Match the 37 input positions in the dense Qwen smoke test. Both variants
// include the cost of staging inputs. Neither includes disk or tokenization.
static void window_trial(const strato::PackedMatrix& m){
    constexpr std::size_t positions=37;
    std::mt19937 gen(9271);
    strato::Columns input(positions,std::vector<float>(m.cols()));
    for(auto& col:input)for(auto& x:col)x=float(int(gen()%8193)-4096)/4096;
    strato::RowTeam team(1);
    auto previous=[&]{
        strato::Columns out;
        out.reserve(positions);
        for(std::size_t i=0;i<positions;i+=4){
            strato::Columns group(input.begin()+i,input.begin()+std::min(i+4,positions));
            for(auto& col:strato::project_columns(m,group,team))out.push_back(std::move(col));
        }
        return out;
    };
    auto candidate=[&]{return strato::project_window(m,input,team);};
    const auto reference=previous();
    auto timed=[&](auto fn){
        const auto start=std::chrono::steady_clock::now();
        const auto result=fn();
        const auto stop=std::chrono::steady_clock::now();
        if(result!=reference)throw std::runtime_error("packed prefill mismatch");
        return std::chrono::duration<double>(stop-start).count();
    };
    std::array<double,5> four{},wide{};
    for(std::size_t i=0;i<four.size();++i){
        if(i%2==0){four[i]=timed(previous);wide[i]=timed(candidate);}
        else{wide[i]=timed(candidate);four[i]=timed(previous);}
    }
    std::sort(four.begin(),four.end());std::sort(wide.begin(),wide.end());
    std::cout<<R"(,"prefill":{"positions":)"<<positions
             <<R"(,"threads":1,"trials":)"<<four.size()
             <<R"(,"four_median_seconds":)"<<four[2]
             <<R"(,"window_median_seconds":)"<<wide[2]<<R"(,"equal":true})";
}
// Compare a 256-token pass with the previous four passes on identical
// matrices. Also measure the AVX2-only route on machines with AVX-512.
static void long_window_trial(const strato::PackedMatrix& m){
    constexpr std::size_t positions=256;
    std::mt19937 gen(60817);
    strato::Columns all(positions,std::vector<float>(m.cols()));
    for(auto& col:all)for(auto& x:col)x=float(int(gen()%8193)-4096)/4096;
    std::array<strato::Columns,4> groups;
    for(std::size_t i=0;i<groups.size();++i)
        groups[i].assign(all.begin()+64*i,all.begin()+64*(i+1));
    strato::RowTeam team(1);
    auto run=[&](std::size_t route){
        if(route)return strato::project_window(m,all,team,route==2);
        strato::Columns out;
        out.reserve(positions);
        for(const auto& group:groups)
            for(auto& col:strato::project_window(m,group,team))out.push_back(std::move(col));
        return out;
    };
    const auto reference=run(0);
    using Clock=std::chrono::steady_clock;
    std::array<std::array<double,5>,3> times{};
    for(std::size_t i=0;i<times.front().size();++i){
        for(std::size_t j=0;j<times.size();++j){
            const auto route=(i+j)%times.size();
            const auto start=Clock::now();
            const auto result=run(route);
            times[route][i]=std::chrono::duration<double>(Clock::now()-start).count();
            if(result!=reference)throw std::runtime_error("long window parity failed");
        }
    }
    for(auto& seq:times)std::sort(seq.begin(),seq.end());
    std::cout<<R"(,"long_prefill":{"positions":256,"threads":1,"trials":5,"equal":true)"
             <<R"(,"four_64_s":)"<<times[0][2]<<R"(,"avx2_256_s":)"<<times[1][2]
             <<R"(,"selected_256_s":)"<<times[2][2]<<R"(,"avx512f":)"
             <<(strato::kernel_supported(strato::Kernel::avx512)?"true":"false")<<"}";
}
#endif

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
                     <<",\"max_abs_error\":"<<max_error<<",\"checksum\":"<<checksum;
#ifdef STRATO_X86_TARGETS
            if(layout.width==256){window_trial(simd);long_window_trial(simd);}
#endif
            std::cout<<"}\n";
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
