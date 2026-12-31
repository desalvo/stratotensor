// SPDX-License-Identifier: EUPL-1.2
#include "strato/hip_quant.hpp"
#include "strato/hip_matrix.hpp"
#include "strato/hip_pipeline.hpp"
#include "strato/hip_precision.hpp"
#include "strato/transformer_ops.hpp"
#include "strato/packed_matrix.hpp"
#include <iostream>
#include <random>
#include <algorithm>
#include <chrono>
#include <future>
namespace {
void require(bool ok){if(!ok)throw std::runtime_error("HIP shared element decoder mismatch");}

void spill_trial(const strato::PackedMatrix& w,std::span<const std::span<const float>> views){
    using namespace strato;
    std::vector<HipPackedMatrix::Outputs> reference(views.size());
    for(std::size_t t=0;t<views.size();++t)reference[t][0]=w.matvec(views[t]);
    const auto timed=[&](bool batch){
        std::vector<HipPackedMatrix::Outputs> out(views.size());
        const auto start=std::chrono::steady_clock::now();
        if(batch)hip_detail::spill(w,views,out,0);
        else for(std::size_t t=0;t<views.size();++t)out[t][0]=w.matvec(views[t]);
        const auto end=std::chrono::steady_clock::now();
        require(out==reference);
        return std::chrono::duration<double,std::milli>(end-start).count();
    };
    timed(false);
    timed(true);
    std::array<double,9> serial{},batch{};
    for(std::size_t i=0;i<serial.size();++i){
        if(i%2){serial[i]=timed(false);batch[i]=timed(true);}
        else{batch[i]=timed(true);serial[i]=timed(false);}
    }
    std::sort(serial.begin(),serial.end());
    std::sort(batch.begin(),batch.end());
    std::cout<<"CPU spill GGML "<<w.ggml_type()<<" "<<(w.vectorized()?"avx2":"scalar")
             <<" "<<w.rows()<<"x"<<w.cols()<<" x "<<views.size()
             <<" positions, median of 9 (ms), single "<<serial[4]<<", grouped "<<batch[4]<<", equal\n";
}

void check_overlap(){
    using namespace strato;
    using namespace hip_detail;
    int devices[2]{};
    const void* choices[]={nullptr,&devices[0],&devices[1]};
    for(auto a:choices)for(auto b:choices)for(auto c:choices)
        for(std::size_t n:{2u,3u})for(std::size_t capacity:{255u,256u,511u,512u}){
            Placement p[]={{a,256,0},{b,256,1},{c,256,2}};
            const auto one=unsigned(a==devices)+unsigned(b==devices)+unsigned(n==3&&c==devices);
            const auto two=unsigned(a==devices+1)+unsigned(b==devices+1)+unsigned(n==3&&c==devices+1);
            const auto gpu=one+two;
            const auto k=overlap_group({p,n},256,capacity);
            const bool valid=(one==0||two==0)&&gpu&&gpu<n&&capacity>=256*gpu;
            require(k==(valid?gpu:0));
            for(std::size_t i=0;i<n;++i){
                if(!k)require(p[i].slot==i);
                else{
                    require(bool(p[i].context)==(i<k));
                    if(i&&i!=k)require(p[i].slot>p[i-1].slot);
                }
            }
        }
    Placement small[]={{nullptr,255,0},{devices,256,1}};
    require(!overlap_group(small,257,256)); // 65,535 host entries
    small[0].rows=256;
    small[1].rows=255;
    require(!overlap_group(small,257,256)); // 65,535 device entries
    small[1].rows=256;
    require(!overlap_group(small,0,256)&&!overlap_group({},256,256));

    // Model an asynchronous device launch. Neither side can complete
    // before seeing its peer. Never time a sleep to infer concurrency.
    require(host_spill_threads()==1);
    for(auto invalid:{0u,9u}){
        try{HostSpill scope(invalid);require(false);}catch(const std::invalid_argument&){}
    }
    constexpr std::size_t side=256;
    std::vector<std::uint8_t> data(PackedMatrix::required_bytes(side,side,2));
    for(std::size_t i=0;i<data.size();++i)data[i]=static_cast<std::uint8_t>(i%18==1?0x30:i);
    PackedMatrix w(side,side,2,data);
    std::array<float,side> x{};
    for(std::size_t i=0;i<side;++i)x[i]=float(i)/37.f;
    const auto expected=w.matvec(x);
    std::array<std::span<const float>,5> views;
    views.fill(x);
    for(auto threads:{1u,2u,3u}){
        HostSpill scope(threads);
        auto* pool=&host_spill_team();
        try{HostSpill nested(1);require(host_spill_threads()==1);throw 7;}catch(int){}
        // A helper exception must join all readers and leave the same
        // team usable by the next projection.
        if(threads>1){
            try{
                pool->rows(side,side,[](std::size_t first,std::size_t){
                    if(first)throw std::overflow_error("test worker failure");
                });
                require(false);
            }catch(const std::overflow_error&){}
        }
        require(host_spill_threads()==threads&&pool==&host_spill_team());
        for(std::size_t n:{1u,5u}){
            std::vector<HipPackedMatrix::Outputs> out(n);
            std::promise<void> launched,entered;
            auto ready=launched.get_future(),started=entered.get_future();
            constexpr auto timeout=std::chrono::seconds(5);
            auto device=std::async(std::launch::async,[&](){
                launched.set_value();
                require(started.wait_for(timeout)==std::future_status::ready);
                require(host_spill_threads()==1);
                return w.matvec(x);
            });
            finish_overlap([&](){
                require(ready.wait_for(timeout)==std::future_status::ready);
                entered.set_value();
                require(host_spill_threads()==threads);
                spill(w,{views.data(),n},out,1);
            },[&](){require(device.get()==expected);});
            for(const auto& item:out)require(item[0].empty()&&item[1]==expected&&item[2].empty());
            require(pool==&host_spill_team());
        }
    }
    require(host_spill_threads()==1);
    for(int errors:{0,1,2,3}){
        int calls=0;
        try{
            finish_overlap([&](){if(errors&1)throw 1;},[&](){++calls;if(errors&2)throw 2;});
            require(!errors);
        }catch(int e){require(e==((errors&2)?2:1));}
        require(calls==1);
    }
}

void check_spill(bool benchmark){
    using namespace strato;
    std::mt19937 rng(8061);
    constexpr std::size_t n=HipPackedMatrix::tile;
    const std::size_t rows=benchmark?768:5,cols=benchmark?1536:768;
    HipPackedMatrix::Columns inputs(n,std::vector<float>(cols));
    std::array<std::span<const float>,n> views;
    for(std::size_t i=0;i<n;++i){
        for(auto& x:inputs[i])x=float(int(rng()%2049)-1024)/173.f;
        views[i]=inputs[i];
    }
    for(auto type:{2u,8u,12u,13u,14u,0u,1u,3u,6u,7u,30u}){
        const auto simd=type==2||type==8||(type>=12&&type<=14);
        if(benchmark&&!simd)continue;
        const auto bytes=ggml_layout(type).bytes;
        std::vector<std::uint8_t> data(PackedMatrix::required_bytes(rows,cols,type));
        for(auto& byte:data)byte=static_cast<std::uint8_t>(rng());
        for(std::size_t k=0;k<data.size();k+=bytes){
            if(type==0)data[k+3]=0x3e;
            else data[k+(type==14?209:1)]=0x30;
            if(type==3||type==7||type==12||type==13)data[k+3]=0x34;
        }
        for(auto kernel:{PackedKernel::scalar,PackedKernel::avx2}){
            if(!packed_kernel_supported(kernel)||(kernel==PackedKernel::avx2&&!simd))continue;
            PackedMatrix w(rows,cols,type,data,kernel);
            if(benchmark){spill_trial(w,views);continue;}
            Columns oracle;
            for(const auto& x:inputs)oracle.push_back(w.matvec(x));
            for(std::size_t length=1;length<=n;++length){
                std::vector<HipPackedMatrix::Outputs> out(length);
                const auto slot=length%3;
                hip_detail::spill(w,{views.data(),length},out,slot);
                for(std::size_t t=0;t<length;++t){
                    require(out[t][slot]==oracle[t]);
                    require(out[t][(slot+1)%3].empty()&&out[t][(slot+2)%3].empty());
                }
            }
            std::vector<HipPackedMatrix::Outputs> out(n);
            views.back()=views.back().first(cols-1);
            try{hip_detail::spill(w,views,out,1);require(false);}catch(const std::invalid_argument&){}
            views.back()=inputs.back();
            const auto v=inputs.back().back();
            inputs.back().back()=std::numeric_limits<float>::infinity();
            try{hip_detail::spill(w,views,out,1);require(false);}catch(const std::invalid_argument&){}
            inputs.back().back()=v;
            try{hip_detail::spill(w,views,out,3);require(false);}catch(const std::invalid_argument&){}
            try{hip_detail::spill(w,{},out,0);require(false);}catch(const std::invalid_argument&){}
            try{hip_detail::spill(w,views,{},0);require(false);}catch(const std::invalid_argument&){}
        }
    }
}
}
int main(int argc,char** argv){
    try{
        if(argc==2 && std::string_view(argv[1])=="--spill"){
            check_spill(true);
            return 0;
        }
        check_spill(false);
        check_overlap();
        using strato::hip_detail::wide_prefill;
        for(auto arch:{"gfx1151","gfx1103","sm_86","sm_89","sm_120","sm_121"}){
            require(wide_prefill(arch,nullptr)==(std::string_view(arch)=="gfx1151"));
            require(wide_prefill(arch,"1")&&!wide_prefill(arch,"0"));
        }
        for(std::size_t n:{1u,97u,9728u,27648u}){
            strato::HipPackedMatrix::Outputs pair;
            pair[0].resize(n);
            pair[1].resize(n);
            for(std::size_t i=0;i<n;++i){
                pair[0][i]=float(int(i%113)-56)/4.f;
                pair[1][i]=float(i%101)/3.f;
            }
            const auto oracle=strato::swiglu(pair[0],pair[1]);
            const auto* original=pair[0].data();
            const auto actual=strato::hip_detail::consume_gate(std::move(pair));
            require(actual.data()==original && actual==oracle);
        }
        for(std::uint32_t h=0;h<65536;++h){
            const std::uint8_t b[]={static_cast<std::uint8_t>(h),static_cast<std::uint8_t>(h>>8)};
            const auto a=strato::ggml_half(b),v=strato::hip_quant::half(b);
            require(std::isnan(a)?std::isnan(v):std::bit_cast<std::uint32_t>(a)==std::bit_cast<std::uint32_t>(v));
        }
        std::mt19937 rng(1151);
        // Each FP32 product is exact in FP64, including subnormal operands.
        std::mt19937 products(8060);
        double separate=0,fused=0;
        for(unsigned i=0;i<65536;++i){
            const auto random_float=[&](){return std::bit_cast<float>(static_cast<std::uint32_t>(products()));};
            const double x=random_float(),y=random_float();
            if(!std::isfinite(x)||!std::isfinite(y))continue;
            separate+=x*y;
            fused=std::fma(x,y,fused);
            require(std::bit_cast<std::uint64_t>(separate)==std::bit_cast<std::uint64_t>(fused));
            if(i%128==127)separate=fused=0;
        }
        // Simulate the wave32 reduction with deliberately unequal exponents.
        for(int trial=0;trial<1024;++trial){
            std::array<double,128> ref{};
            for(auto& v:ref)v=std::ldexp(double(int(rng()%1999)-999),int(rng()%90)-45);
            std::array<double,32> lane{};
            for(unsigned i=0;i<32;++i)lane[i]=(ref[i]+ref[i+64])+(ref[i+32]+ref[i+96]);
            for(unsigned step=16;step;step/=2)
                for(unsigned i=0;i<step;++i)lane[i]+=lane[i+step];
            for(unsigned step=64;step;step/=2)
                for(unsigned i=0;i<step;++i)ref[i]+=ref[i+step];
            require(lane[0]==ref[0]);
        }
        std::size_t count=0;
        for(std::uint32_t type:{0u,1u,30u,2u,3u,6u,7u,8u,12u,13u,14u}){
            const auto l=strato::ggml_layout(type);
            for(unsigned rep=0;rep<256;++rep){
                std::vector<std::uint8_t> b(l.bytes);
                for(auto& x:b)x=static_cast<std::uint8_t>(rng());
                const std::uint16_t finite[]={0,1,0x8000,0x3c00,0xbc00,0x2c00,0x5b21,0x9a23};
                auto put=[&](std::size_t offset,std::uint16_t v){b[offset]=static_cast<std::uint8_t>(v);b[offset+1]=static_cast<std::uint8_t>(v>>8);};
                if(type==0){
                    const auto bits=std::bit_cast<std::uint32_t>(static_cast<float>(static_cast<int>(rng()%2001u)-1000)/127.0f);
                    for(unsigned j=0;j<4;++j)b[j]=static_cast<std::uint8_t>(bits>>(8*j));
                }else if(type==30)put(0,static_cast<std::uint16_t>(0x3f00u+(rng()%128u)));
                else{
                    put(type==14?208u:0u,finite[rep%std::size(finite)]);
                    if(type==3||type==7||type==12||type==13)put(2,finite[(rep+3)%std::size(finite)]);
                }
                std::array<float,256> oracle{};
                strato::ggml_expand(type,b.data(),oracle.data());
                if(!rep){
                    // A fake blocking copy exercises the real upload lifetime
                    // and metadata. No GPU is required for this ownership test.
                    using strato::hip_detail::UploadedProjection;
                    using Role=strato::HipPackedMatrix::Role;
                    strato::PackedMatrix host(1,l.width,type,b);
                    try{
                        UploadedProjection bad(host,Role::projection,[](auto)->void*{
                            throw std::length_error("allocation failure");
                        });
                        require(false);
                    }catch(const std::length_error&){}
                    require(host.storage_bytes()==b.size());
                    std::vector<std::uint8_t> copy;
                    const auto upload=[&](auto payload){
                        require(host.storage_bytes()==b.size());
                        copy.assign(payload.begin(),payload.end());
                        return copy.data();
                    };
                    const UploadedProjection lookup(host,Role::lookup,upload);
                    require(!lookup.device_only && !host.empty() && host.row(0)[0]==oracle[0]);
                    const UploadedProjection projection(host,Role::projection,upload);
                    require(projection.device_only && host.empty() && host.payload().empty());
                    require(projection.rows==1 && projection.cols==l.width && projection.type==type);
                    require(projection.size==b.size() && projection.data==copy.data() && copy==b);
                }
                if(type==12||type==13||type==14){
                    for(unsigned i=0;i<128;++i){
                        float a,c;
                        if(type==12)strato::hip_quant::lane2<12>(b.data(),i,a,c);
                        else if(type==13)strato::hip_quant::lane2<13>(b.data(),i,a,c);
                        else strato::hip_quant::lane2<14>(b.data(),i,a,c);
                        require(std::bit_cast<std::uint32_t>(a)==std::bit_cast<std::uint32_t>(oracle[i]));
                        require(std::bit_cast<std::uint32_t>(c)==std::bit_cast<std::uint32_t>(oracle[i+128]));
                    }
                    const unsigned blocks=1+rep%11;
                    const unsigned stride=type==12?strato::hip_quant::k_bytes<12>():
                                          type==13?strato::hip_quant::k_bytes<13>():strato::hip_quant::k_bytes<14>();
                    require(b.size()==stride && l.width==256);
                    std::vector<std::uint8_t> packed(blocks*stride);
                    std::vector<float> input(blocks*256);
                    for(unsigned i=0;i<blocks;++i){
                        const unsigned offset=i*stride;
                        std::copy_n(b.data(),stride,packed.data()+offset);
                        packed.at(offset+17)^=static_cast<std::uint8_t>(i);
                    }
                    for(auto& x:input)x=static_cast<float>(static_cast<int>(rng()%401)-200)/31;
                    // Reconstruct each lane from an independent per-position
                    // scalar dot. Every partial tail uses an exact-size buffer.
                    const auto n=1u+rep%strato::hip_pipeline::tile_width;
                    std::vector<float> tile(n*input.size());
                    for(std::size_t i=0;i<tile.size();++i)tile[i]=input[i%input.size()]+float(i/input.size());
                    for(unsigned lane=0;lane<32;++lane){
                        double sums[strato::hip_pipeline::tile_width];
                        const auto cols=blocks*256u;
                        if(type==12)strato::hip_pipeline::tile_partial<12>(packed.data(),tile.data(),cols,lane,n,sums);
                        else if(type==13)strato::hip_pipeline::tile_partial<13>(packed.data(),tile.data(),cols,lane,n,sums);
                        else strato::hip_pipeline::tile_partial<14>(packed.data(),tile.data(),cols,lane,n,sums);
                        for(unsigned t=0;t<strato::hip_pipeline::tile_width;++t){
                            double r[4]{};
                            if(t<n)for(unsigned j=lane;j<cols;j+=32)
                                r[(j/32)%4]+=double(tile[t*cols+j])*strato::hip_quant::value(
                                    type,packed.data()+(j/256)*stride,j%256);
                            require(sums[t]==(r[0]+r[2])+(r[1]+r[3]));
                        }
                    }
                    if(type!=13)for(unsigned g=0;g<8;++g){
                        auto a=strato::precision::pack(input.data()+32*g);
                        double oracle_dot=0,actual=0,magnitude=0;
                        for(unsigned i=0;i<32;++i){
                            const auto byte=(a.words[i/4]>>(8*(i%4)))&255u;
                            const int code=static_cast<int>(byte)-(byte>127?256:0);
                            const auto reconstructed=code*a.scale;
                            require(std::abs(input[32*g+i]-reconstructed)<=.501f*a.scale);
                            const double v=double(oracle[32*g+i])*reconstructed;
                            magnitude+=std::abs(v);
                            oracle_dot+=v;
                        }
                        for(unsigned j=0;j<4;++j)
                            actual+=type==12?strato::precision::dot_lane<12>(b.data(),a,g*4+j):
                                             strato::precision::dot_lane<14>(b.data(),a,g*4+j);
                        require(std::abs(actual-oracle_dot)<=.00001*(1+magnitude));
                    }
                    auto other=packed;
                    other.at(17)^=0x40;
                    std::array<double,128> ref{};
                    for(unsigned i=0;i<input.size();++i){
                        const auto weight=strato::hip_quant::value(type,packed.data()+(i/256)*l.bytes,i%256);
                        ref[i%128]+=double(input[i])*double(weight);
                    }
                    for(unsigned lane=0;lane<32;++lane){
                        const auto v=type==12?strato::hip_pipeline::partial<12>(packed.data(),input.data(),blocks*256,lane):
                                     type==13?strato::hip_pipeline::partial<13>(packed.data(),input.data(),blocks*256,lane):
                                              strato::hip_pipeline::partial<14>(packed.data(),input.data(),blocks*256,lane);
                        require(v==(ref[lane]+ref[lane+64])+(ref[lane+32]+ref[lane+96]));
                        const auto test_pair=[&]<unsigned T>(){
                            const auto pair=strato::hip_pipeline::paired_partial<T>(
                                packed.data(),other.data(),input.data(),blocks*256,lane);
                            require(pair.gate==v);
                            require(pair.up==strato::hip_pipeline::partial<T>(
                                other.data(),input.data(),blocks*256,lane));
                            const auto check_tile=[&]<unsigned width>(){
                                const unsigned cols=blocks*256;
                                for(unsigned start=0;start<n;start+=width){
                                    strato::hip_pipeline::Pair out[width];
                                    const auto size=std::min(n-start,width);
                                    const auto* x=tile.data()+start*cols;
                                    strato::hip_pipeline::paired_tile_partial<T>(
                                        packed.data(),other.data(),x,cols,lane,size,out);
                                    for(unsigned t=0;t<width;++t){
                                        if(t>=size)require(out[t].gate==0 && out[t].up==0);
                                        else{
                                            require(out[t].gate==strato::hip_pipeline::partial<T>(
                                                packed.data(),x+t*cols,cols,lane));
                                            require(out[t].up==strato::hip_pipeline::partial<T>(
                                                other.data(),x+t*cols,cols,lane));
                                        }
                                    }
                                }
                            };
                            check_tile.template operator()<2>();
                            check_tile.template operator()<4>();
                            check_tile.template operator()<8>();
                        };
                        if(type==12)test_pair.template operator()<12>();
                        else if(type==13)test_pair.template operator()<13>();
                        else test_pair.template operator()<14>();
                        float vals[8];
                        if(type==12)strato::hip_quant::lane8<12>(b.data(),lane,vals);
                        else if(type==13)strato::hip_quant::lane8<13>(b.data(),lane,vals);
                        else strato::hip_quant::lane8<14>(b.data(),lane,vals);
                        for(unsigned g=0;g<8;++g)
                            require(std::bit_cast<std::uint32_t>(vals[g])==
                                    std::bit_cast<std::uint32_t>(oracle[32*g+lane]));
                    }
                }
                for(std::size_t i=0;i<l.width;++i){
                    const auto v=strato::hip_quant::value(type,b.data(),i);
                    require(std::bit_cast<std::uint32_t>(v)==std::bit_cast<std::uint32_t>(oracle[i]));
                    ++count;
                }
            }
        }
        // Cover every three-way assignment to CPU and two GPU contexts.
        // A group cannot span contexts, exceed capacity or skip a column.
        using strato::hip_detail::Placement;
        using strato::hip_detail::group_size;
        int devices[2]{};
        const void* choices[]={nullptr,&devices[0],&devices[1]};
        for(auto a:choices)for(auto b:choices)for(auto c:choices){
            for(std::size_t capacity:{103u,104u,109u,110u,199u,200u,206u,207u}){
                Placement parts[]={{a,97,0},{b,7,1},{c,103,2}};
                strato::hip_detail::group_resident(parts,capacity);
                const bool regroup=a && a==c && !b && capacity>=200;
                require(parts[0].slot==0 && parts[1].slot==(regroup?2u:1u) &&
                        parts[2].slot==(regroup?1u:2u));
                if(regroup)require(group_size(parts,capacity)==2);
                for(std::size_t i=0;i<3;){
                    const auto length=group_size({parts+i,3-i},capacity);
                    require(length>=1 && length<=3-i);
                    std::size_t rows=0;
                    for(std::size_t j=0;j<length;++j){
                        require(parts[i+j].context==parts[i].context);
                        rows+=parts[i+j].rows;
                    }
                    require(rows<=capacity && (parts[i].context||length==1));
                    if(i+length<3 && parts[i].context==parts[i+length].context && parts[i].context)
                        require(rows+parts[i+length].rows>capacity);
                    i+=length;
                }
            }
        }
        const Placement oversized[]={{devices,128}};
        try{group_size(oversized,127);require(false);}catch(const std::invalid_argument&){}
        // The mapped tile is reused on the next launch. Check all tails,
        // dissimilar projections and an in-place replacement after a retry.
        using strato::hip_detail::split_projection;
        for(std::size_t n=1;n<=strato::HipPackedMatrix::tile;++n){
            std::vector<strato::HipPackedMatrix::Outputs> columns(n);
            const std::size_t lengths[]={97,7,103};
            std::size_t total=0;
            for(std::size_t k=1;k<=3;++k){
                total+=lengths[k-1];
                std::vector<float> mapped(n*total);
                for(float sign:{1.f,-1.f}){
                    for(std::size_t i=0;i<mapped.size();++i)mapped[i]=sign*float(i+1);
                    split_projection(mapped,{lengths,k},columns);
                    std::fill(mapped.begin(),mapped.end(),0.f);
                    std::size_t offset=0;
                    for(const auto& column:columns)for(std::size_t j=0;j<k;++j){
                        require(column[j].size()==lengths[j]);
                        for(auto value:column[j])require(value==sign*float(++offset));
                    }
                    require(offset==mapped.size());
                }
                for(std::size_t size:{n*total-1,n*total+1}){
                    mapped.resize(size);
                    try{split_projection(mapped,{lengths,k},columns);require(false);}
                    catch(const std::invalid_argument&){}
                }
            }
        }
        using strato::hip_pipeline::tile_fits;
        require(tile_fits(16,16,12288,9728,2560));
        require(!tile_fits(16,16,12287,9728,2560));
        require(!tile_fits(16,15,151936,9728,2560));
        require(!tile_fits(1,16,151936,9728,2560));
        require(!tile_fits(2,16,128,std::numeric_limits<std::size_t>::max(),2560));
        for(float g:{-120.f,-15.f,-1.f,0.f,.3f,1.f,45.f,100.f}){
            std::array<float,1> gate{g},up{.3125f};
            require(strato::hip_pipeline::activation(g,up[0])==strato::swiglu(gate,up)[0]);
        }
        std::array<float,32> zeros{};
        require(strato::precision::pack(zeros.data()).scale==0);
        std::array<float,2> ref{2.f,-5.f},bad{2.f,8.f};
        using namespace strato::precision;
        for(auto raw:{"", "accurate","unknown"}){
            auto p=policy(raw);
            require(p.for_positions(1)==accurate && p.for_positions(16)==accurate);
            require(!p.fuse_prefill(false) && p.fuse_prefill(true));
        }
        for(auto raw:{"turbo","fast","auto","prefill","stage","quad","stagewide"})
            for(unsigned n=1;n<=16;++n)require(policy(raw).for_positions(n,true)==accurate);
        auto hybrid=policy("prefill");
        require(!hybrid.fuse_prefill(true) && hybrid.for_positions(1)==accurate);
        for(unsigned n=2;n<=16;++n)require(hybrid.for_positions(n)==fast);
        require(policy("fast").for_positions(1)==fast && policy("fast").for_positions(16)==fast);
        require(policy("turbo").for_positions(1)==turbo && policy("turbo").for_positions(16)==turbo);
        require(policy("auto").for_positions(1)==automatic && policy("auto").for_positions(16)==automatic);
        for(auto raw:{"wide","shared"}){
            auto p=policy(raw);
            for(unsigned n=1;n<=16;++n){
                auto path=p.for_positions(n);
                require(path==(n<=4?fast:p.batch));
                require(candidate(path,fast,n) && !candidate(path,turbo,n));
                require(candidate(automatic,p.batch,n)==(n>4));
                require(!candidate(automatic,turbo,n));
                require(candidate(turbo,turbo,n));
            }
        }
        for(auto raw:{"reuse","quad","stage"}){
            auto p=policy(raw);
            for(unsigned n=1;n<=16;++n){
                auto path=p.for_positions(n);
                require(path==(n==1 || p.single==stage?p.single:n<=4?fast:shared_tile));
                for(unsigned code=0;code<automatic;++code){
                    require(candidate(path,code,n)==(code==fast||code==path));
                    if(code>=reuse)require(!candidate(automatic,code,n));
                }
                Race probe;
                probe.measure(path,.1,ref,ref,.0001);
                probe.finish(path);
                require(probe.choice==path);
                Race failed;
                failed.measure(path,.1,bad,ref,.0001);
                failed.finish(path);
                require(failed.choice==accurate);
            }
        }
        require(policy("hybrid").single==quad && policy("oct").single==oct_rows);
        require(policy("stagequad").single==stage_quad && policy("stagewide").single==quad);
        for(auto raw:{"hybrid","oct","stagequad","stagewide"}){
            auto p=policy(raw);
            require(!p.fuse_prefill(true));
            for(unsigned n=1;n<=16;++n){
                auto path=p.for_positions(n);
                require(path==(n==1?p.single:n>4 && p.batch==stage_wide?stage_wide:stage));
                require(stages_input(path)==(n>1 || p.single==stage_quad));
                for(unsigned code=0;code<automatic;++code){
                    require(candidate(path,code,n)==(code==fast||code==path));
                    if(code>=reuse)require(!candidate(automatic,code,n));
                }
                Race ok,fail;
                ok.measure(path,.1,ref,ref,.0001);
                ok.finish(path);
                fail.measure(path,.1,bad,ref,.0001);
                fail.finish(path);
                require(ok.choice==path && fail.choice==accurate);
            }
        }
        Race selection;
        for(int i=0;i<4;++i){
            selection.measure(accurate,1.,ref,ref,0);
            selection.measure(fast,.9,ref,ref,.0001);
            selection.measure(wide,.8,ref,ref,.0001);
            selection.measure(shared_tile,.7,ref,ref,.0001);
            selection.measure(stage,.1,ref,ref,.0001);
            selection.measure(turbo,.3,ref,ref,.02);
            selection.finish(automatic);
        }
        require(selection.choice==shared_tile);
        strato::precision::Race reject;
        reject.measure(fast,.2,bad,ref,.0001);
        reject.finish(hybrid.batch);
        require(!reject.testing() && reject.choice==accurate);
        strato::precision::Race race;
        for(int i=0;i<4;++i){
            race.measure(0,1.,ref,ref,0);
            race.measure(1,i==2?2.:.85,ref,ref,.001);
            race.measure(2,.25,bad,ref,.02);
            race.finish(strato::precision::automatic);
        }
        require(race.choice==1 && !race.valid[2]);
        std::cout<<"HIP shared quant element parity: "<<count<<" values, 65536 binary16 conversions, 11 GGML formats (host only)\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
