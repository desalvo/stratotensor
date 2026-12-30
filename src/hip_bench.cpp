// SPDX-License-Identifier: EUPL-1.2
#include "strato/hip_matrix.hpp"
#include "strato/transformer_ops.hpp"
#include "strato/gpu_target.hpp"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <random>
#include <string_view>
namespace {
std::size_t parse(std::string_view s){
    std::size_t n=0;const auto [end,ec]=std::from_chars(s.data(),s.data()+s.size(),n);
    if(ec!=std::errc{}||end!=s.data()+s.size())throw std::invalid_argument("invalid numeric argument");
    return n;
}
using Clock=std::chrono::steady_clock;
void require(bool ok){if(!ok)throw std::runtime_error("physical HIP candidate mismatch");}
std::vector<std::uint8_t> weights(std::size_t rows,std::size_t cols,std::uint32_t type,std::mt19937& rng){
    const auto l=strato::ggml_layout(type);
    std::vector<std::uint8_t> b(strato::PackedMatrix::required_bytes(rows,cols,type));
    for(auto& x:b)x=static_cast<std::uint8_t>(rng());
    const std::uint16_t finite[]={0,1,0x8000,0x2c00,0x3c00,0xbc00,0x1800,0x9a23};
    for(std::size_t j=0;j<b.size()/l.bytes;++j){
        auto put=[&](std::size_t offset,std::uint16_t v){b[j*l.bytes+offset]=static_cast<std::uint8_t>(v);b[j*l.bytes+offset+1]=static_cast<std::uint8_t>(v>>8);};
        if(type==0){
            const auto v=std::bit_cast<std::uint32_t>(static_cast<float>(static_cast<int>(rng()%2001u)-1000)/127.0f);
            for(unsigned k=0;k<4;++k)b[j*4+k]=static_cast<std::uint8_t>(v>>(8*k));
        }else if(type==30)put(0,static_cast<std::uint16_t>(0x3f00u+(rng()%128u)));
        else{
            put(type==14?208u:0u,finite[j%std::size(finite)]);
            if(type==3||type==7||type==12||type==13)put(2,finite[(j+3)%std::size(finite)]);
        }
    }
    return b;
}
}
int main(int argc,char** argv){
    try{
        const bool tiles=argc==4 && std::string_view(argv[3])=="--tiles";
        if(argc!=3 && !tiles)throw std::invalid_argument("usage: strato-hip-bench DEVICE BUDGET_MIB [--tiles]");
        const auto device=parse(argv[1]);
        if(!tiles&&device<=255&&std::string_view(argv[2])=="--memory"){
            const auto info=strato::hip_device_info(static_cast<int>(device));
            std::cout<<"{\"device\":"<<info.ordinal<<",\"free\":"<<info.free_bytes
                     <<",\"total\":"<<info.total_bytes<<"}\n";
            return 0;
        }
        const auto mib=parse(argv[2]);
        if(device>255||!mib||mib>1048576)throw std::invalid_argument("device/budget outside preview limits");
        constexpr std::size_t rows=97,cols=768;
        auto context=std::make_shared<strato::HipProjectionContext>(static_cast<int>(device),mib*1024*1024,cols,768,tiles);
        const auto& d=context->device();
        const auto disabled=[](const char* setting){
            const auto* raw=std::getenv(setting);
            return raw&&std::string_view(raw)=="0";
        };
        if(d.architecture!="gfx1151"||disabled("STRATO_HIP_MAPPED_INPUT"))require(!context->mapped_input());
        if(d.architecture!="gfx1151"||disabled("STRATO_HIP_MAPPED_OUTPUT"))require(!context->mapped_output());
        std::mt19937 rng(1151);
        std::cout<<"{\"classification\":\"physical-" STRATO_GPU_NAME "-projector-candidate\",\"architecture\":\"" STRATO_GPU_ARCH "\",\"device\":"<<d.ordinal
                 <<",\"mapped_input\":"<<context->mapped_input()<<",\"mapped_output\":"<<context->mapped_output()
                 <<",\"runtime_version\":"<<d.runtime_version<<",\"driver_version\":"<<d.driver_version
                 <<",\"device_free_bytes_at_start\":"<<d.free_bytes<<",\"device_total_bytes\":"<<d.total_bytes
                 <<",\"device_budget_bytes\":"<<context->budget_bytes()<<",\"workspace_bytes\":"<<context->workspace_bytes()<<"}\n";
        if(tiles){
            const auto* raw=std::getenv("STRATO_HIP_PRECISION");
            const std::string_view mode=raw?raw:"";
            const bool hybrid=mode=="hybrid" || mode=="oct" || mode=="stagequad" || mode=="stagewide";
            const bool inputs=hybrid || mode=="reuse" || mode=="quad" || mode=="stage";
            require(d.architecture=="gfx1151" && (inputs || mode=="wide" || mode=="shared"));
            const unsigned cases=inputs?16:12;
            const unsigned checks=hybrid || mode=="stage"?32:inputs?29:24;
            const auto matrix=[&](unsigned type,std::size_t height){
                return strato::HipPackedMatrix(strato::PackedMatrix(height,cols,type,
                    weights(height,cols,type,rng)),context);
            };
            // 201 rows leave a single active wave in the last shared group.
            auto a=matrix(12,rows),b=matrix(14,7),c=matrix(14,rows);
            for(unsigned n=inputs?1:5;n<=16;++n){
                strato::HipPackedMatrix::Columns x(n,std::vector<float>(cols));
                for(auto& column:x)for(float& v:column)v=float(int(rng()%101)-50)*.001f;
                const auto ref=a.batch(x,&b,&c); // calibration, returns FP64 reference
                // Negate the input to catch stale device copies after calibration.
                if(inputs)for(auto& column:x)for(float& v:column)v=-v;
                const auto result=a.batch(x,&b,&c);
                double norm=0,error=0;
                for(unsigned t=0;t<n;++t)for(unsigned j=0;j<3;++j){
                    require(ref[t][j].size()==(j==1?7:rows) && result[t][j].size()==ref[t][j].size());
                    for(std::size_t i=0;i<ref[t][j].size();++i){
                        const double value=inputs?-ref[t][j][i]:ref[t][j][i],delta=value-result[t][j][i];
                        norm+=value*value;
                        error+=delta*delta;
                    }
                }
                require(norm>0 && error<=1.e-8*norm);
            }
            const auto stats=context->counters();
            require(stats.checks==checks && !stats.rejected && !stats.int8_dot && !stats.wmma);
            require(stats.wide_used==(mode=="wide"?12u:0u));
            require(stats.shared_used==(hybrid || mode=="wide" || mode=="stage"?0u:12u));
            require(stats.fast_used==(mode=="quad" || mode=="reuse"?3u:0u));
            require(stats.reuse_used==(mode=="reuse"?1u:0u) && stats.quad_used==(mode=="quad" || mode=="hybrid" || mode=="stagewide"?1u:0u));
            require(stats.oct_used==(mode=="oct"?1u:0u) && stats.stage_quad_used==(mode=="stagequad"?1u:0u));
            require(stats.stage_wide_used==(mode=="stagewide"?12u:0u));
            const unsigned staged=mode=="stage"?16u:mode=="stagewide"?3u:hybrid?15u:0u;
            require(stats.stage_used==staged && stats.stage_single==(mode=="stage"?1u:0u));
            std::cout<<"{\"tile_mode\":\""<<mode<<"\",\"cases\":"<<cases<<",\"checks\":"<<checks<<",\"retained\":"<<cases<<"}\n";
            return 0;
        }
        // Allocation rejection occurs before upload, not after silently using CPU.
        try{
            auto tiny=std::make_shared<strato::HipProjectionContext>(static_cast<int>(device),
                (rows+cols)*sizeof(float),cols,rows);
            strato::HipPackedMatrix bad(strato::PackedMatrix(rows,cols,2,weights(rows,cols,2,rng)),tiny);
            throw std::runtime_error("HIP budget rejection missing");
        }catch(const std::length_error&){}
        for(std::uint32_t type:{0u,1u,30u,2u,3u,6u,7u,8u,12u,13u,14u}){
            const auto bytes=weights(rows,cols,type,rng);
            const strato::PackedMatrix cpu(rows,cols,type,bytes);
            const auto start=Clock::now();
            {
                strato::HipPackedMatrix hip(strato::PackedMatrix(rows,cols,type,bytes),context,
                                             strato::HipPackedMatrix::Role::projection);
                const auto load=std::chrono::duration<double>(Clock::now()-start).count();
                require(context->device_weight_bytes()==bytes.size());
                require(context->device_only_weight_bytes()==bytes.size() && hip.host_storage_bytes()==0);
                require(!hip.empty() && hip.storage_bytes()==bytes.size() && hip.rows()==rows && hip.cols()==cols);
                double max_error=0,checksum=0;
                for(unsigned rep=0;rep<4;++rep){
                    std::vector<float> x(cols);
                    for(auto& v:x)v=static_cast<float>(static_cast<int>(rng()%2001u)-1000)/127.0f;
                    const auto a=cpu.matvec(x),b=hip.matvec(x);
                    if(!rep){
                        strato::HipPackedMatrix tail(strato::PackedMatrix(7,cols,2,weights(7,cols,2,rng)),context);
                        auto ref=tail.matvec(x);
                        auto trio=hip.group(x,&tail,&hip);
                        auto pair=tail.group(x,&hip);
                        if(type==12||type==13||type==14){
                            const auto k=type==12?14u:12u;
                            auto probe_rng=rng;
                            strato::HipPackedMatrix other(strato::PackedMatrix(7,cols,k,weights(7,cols,k,probe_rng)),context);
                            for(unsigned n:{1u,3u,7u,9u,15u,16u}){
                                strato::HipPackedMatrix::Columns tile(n,x);
                                for(unsigned t=0;t<n;++t)tile[t][t]+=1;
                                const auto before=context->wave_launches();
                                const auto baseline=hip.batch(tile,&other,&hip);
                                require(baseline==hip.batch(tile,&other,&hip));
                                if(n>8&&strato::hip_detail::wide_prefill(d.architecture,std::getenv("STRATO_GPU_WIDE_PREFILL")))
                                    require(baseline==hip.batch(tile,&other,&hip));
                                const auto prior=context->grouped_launches();
                                const bool grouped=!disabled("STRATO_HIP_LANE8")&&!disabled("STRATO_GPU_WAVE32");
                                if(grouped)require(baseline==hip.batch(tile,&other,&hip));
                                require(context->grouped_launches()-prior==(grouped?1u:0u));
                                require(context->wave_launches()-before==(disabled("STRATO_GPU_WAVE32")?0u:grouped?2u:1u));
                            }
                        }
                        strato::HipPackedMatrix::Columns tile(16,x);
                        for(std::size_t t=0;t<tile.size();++t)tile[t][t]+=static_cast<float>(t);
                        const auto launches=context->launches(),completed=context->completed();
                        const auto outputs=hip.batch(tile,&tail,&hip);
                        require(context->launches()==launches+1&&context->completed()==completed+48);
                        for(std::size_t t=0;t<tile.size();++t)
                            require(outputs[t]==hip.group(tile[t],&tail,&hip));
                        // Mixed offload keeps the adjacent resident pair in
                        // a single launch and the host column in its slot.
                        const strato::HipPackedMatrix spill(cpu);
                        require(spill.can_prune_prefill()==!disabled("STRATO_GPU_PRUNE_PREFILL"));
                        const auto start_mixed=context->launches();
                        const auto prior=context->counters();
                        const auto mixed=spill.batch(tile,&tail,&hip);
                        require(context->launches()==start_mixed+1);
                        const auto split=hip.batch(tile,&spill,&tail);
                        require(context->launches()==start_mixed+2);
                        for(std::size_t t=0;t<tile.size();++t){
                            require(mixed[t][0]==cpu.matvec(tile[t]));
                            require(mixed[t][1]==outputs[t][1] && mixed[t][2]==outputs[t][2]);
                            require(split[t][0]==outputs[t][0] && split[t][1]==mixed[t][0] &&
                                    split[t][2]==outputs[t][1]);
                        }
                        // One-position Q/K/V with K on the host, a gate/up
                        // pair and the reverse placement with two host jobs.
                        const auto qkv=hip.group(x,&spill,&tail);
                        const auto gate=hip.group(x,&spill);
                        const auto siblings=spill.group(x,&hip,&spill);
                        require(qkv[0]==b&&qkv[1]==a&&qkv[2]==ref);
                        require(gate[0]==b&&gate[1]==a&&gate[2].empty());
                        require(siblings[0]==a&&siblings[1]==b&&siblings[2]==a);
                        require(context->launches()==start_mixed+5);
                        const auto* raw=std::getenv("STRATO_GPU_CPU_OVERLAP");
                        const bool concurrent=raw&&std::string_view(raw)=="1";
                        const auto now=context->counters();
                        require(now.cpu_overlap-prior.cpu_overlap==(concurrent?5u:0u));
                        require(now.cpu_overlap_decode-prior.cpu_overlap_decode==(concurrent?3u:0u));
                        require(tail.host_storage_bytes()==tail.storage_bytes() && tail.row(0).size()==cols);
                        for(unsigned n:{15u,9u,8u,7u,4u,3u,2u}){
                            tile.resize(n);
                            auto partial=hip.batch(tile,&tail,&hip);
                            require(partial.size()==n&&std::equal(partial.begin(),partial.end(),outputs.begin()));
                        }
                        require(context->compute_return_seconds()>0);
                        require(trio[0]==b&&trio[1]==ref&&trio[2]==b&&pair[0]==ref&&pair[1]==b);
                    }
                    for(std::size_t r=0;r<rows;++r){
                        const auto w=cpu.row(r);double absolute=0;
                        for(std::size_t c=0;c<cols;++c)absolute+=std::abs(static_cast<double>(w[c])*x[c]);
                        const auto error=std::abs(static_cast<double>(a[r])-b[r]);
                        max_error=std::max(max_error,error);
                        require(error<=1e-6*std::max(1.0,absolute));
                    }
                }
                std::vector<float> x(cols,0.25f);
                constexpr unsigned repetitions=8;
                auto time=[&](const auto& m){
                    const auto begin=Clock::now();
                    for(unsigned i=0;i<repetitions;++i)checksum+=m.matvec(x)[i];
                    return std::chrono::duration<double>(Clock::now()-begin).count();
                };
                std::array<double,5> ct{},ht{};
                for(std::size_t i=0;i<ct.size();++i){
                    if(i%2){ht[i]=time(hip);ct[i]=time(cpu);}else{ct[i]=time(cpu);ht[i]=time(hip);}
                }
                std::sort(ct.begin(),ct.end());std::sort(ht.begin(),ht.end());
                try{hip.matvec(std::vector<float>(cols,std::numeric_limits<float>::quiet_NaN()));throw std::runtime_error("HIP accepted invalid input");}
                catch(const std::invalid_argument&){}
                std::cout<<"{\"classification\":\"physical-" STRATO_GPU_NAME "-synthetic-projection\",\"ggml_type\":"<<type
                         <<",\"rows\":"<<rows<<",\"cols\":"<<cols<<",\"upload_seconds\":"<<load
                         <<",\"cpu_scalar_median_seconds\":"<<ct[2]<<",\"" STRATO_GPU_NAME "_transfer_inclusive_median_seconds\":"<<ht[2]
                         <<",\"repetitions\":"<<repetitions<<",\"device_weight_payload_bytes\":"<<bytes.size()
                         <<",\"max_abs_error\":"<<max_error<<",\"checksum\":"<<checksum<<",\"equal\":true}\n";
            }
            require(context->device_weight_bytes()==0 && context->device_only_weight_bytes()==0);
        }
        if(d.architecture=="gfx1151" && context->mapped_input() && context->mapped_output()){
            const auto create=[&](unsigned type){
                return strato::HipPackedMatrix(strato::PackedMatrix(256,256,type,weights(256,256,type,rng)),context);
            };
            auto gate=create(12),up=create(12),down=create(14);
            const auto before=context->counters();
            for(unsigned trial=0;trial<5;++trial){
                std::vector<float> input(256);
                for(auto& v:input)v=static_cast<float>(int(rng()%101)-50)*1.e-6f;
                const auto pair=gate.group(input,&up);
                const auto expected=down.matvec(strato::swiglu(pair[0],pair[1]));
                const auto actual=gate.feed_forward(input,up,down);
                require(actual.size()==expected.size());
                for(unsigned i=0;i<256;++i)
                    require(std::abs(expected[i]-actual[i])<=1.e-5f*(1.f+std::abs(expected[i])));
            }
            const auto after=context->counters();
            const auto* flag=std::getenv("STRATO_HIP_FFN");
            if(flag&&std::string_view(flag)=="1"&&!disabled("STRATO_HIP_LANE8")&&!disabled("STRATO_GPU_WAVE32"))
                require(after.fused-before.fused==5);
            const auto* paired=std::getenv("STRATO_HIP_PAIRED");
            if(paired&&std::string_view(paired)=="1")
                require(after.paired-before.paired==after.fused-before.fused);
            unsigned cases=0,positions=0;
            for(unsigned n:{2,3,7,8,9,15,16,8,16,2}){
                strato::HipPackedMatrix::Columns input(n,std::vector<float>(256));
                for(auto& column:input)for(auto& v:column)v=static_cast<float>(int(rng()%101)-50)*1.e-6f;
                const auto pair=gate.batch(input,&up);
                auto hidden=input;
                for(unsigned t=0;t<n;++t)hidden[t]=strato::swiglu(pair[t][0],pair[t][1]);
                const auto expected=down.batch(hidden);
                const auto actual=gate.feed_forward_batch(input,up,down);
                require(actual.size()==n);
                for(unsigned t=0;t<n;++t){
                    require(actual[t].size()==256);
                    for(unsigned i=0;i<256;++i)
                        require(std::abs(expected[t][0][i]-actual[t][i])<=1.e-5f*(1.f+std::abs(expected[t][0][i])));
                }
                positions+=n;
                ++cases;
            }
            const auto checked=context->counters();
            const auto* prefill=std::getenv("STRATO_HIP_PREFILL_FFN");
            const bool active=after.fused>before.fused&&(prefill&&std::string_view(prefill)=="1");
            require(checked.prefill_fused-after.prefill_fused==(active?cases:0));
            require(checked.prefill_positions-after.prefill_positions==(active?positions:0));
            const auto* tile=std::getenv("STRATO_HIP_PAIRED_PREFILL");
            const bool paired_tile=active && paired && std::string_view(paired)=="1"
                                   && tile && std::string_view(tile)=="1";
            require(checked.paired_prefill-after.paired_prefill==(paired_tile?cases:0));
            require(checked.syncs-after.syncs==cases*(active?3u:4u));
            std::cerr<<"{\"prefill_tests\":"<<cases<<",\"prefill_fused\":"<<checked.prefill_fused
                     <<",\"paired_prefill\":"<<checked.paired_prefill
                     <<",\"prefill_positions\":"<<checked.prefill_positions<<"}\n";
            std::cerr<<"{\"ffn_tests\":5,\"fused\":"<<after.fused-before.fused
                     <<",\"paired\":"<<after.paired-before.paired
                     <<",\"graphs\":"<<after.graph_runs-before.graph_runs<<",\"equal_within_tolerance\":true}\n";
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
