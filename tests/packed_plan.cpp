// SPDX-License-Identifier: EUPL-1.2
#include "strato/precision_audit.hpp"
#include <sstream>
#include "decoder_fixture.hpp"
#include <iostream>
#include <random>
#include <chrono>

namespace {
using namespace strato;
using Ids=Alignment::Ids;
void check(bool v){if(!v)throw std::runtime_error("packed plan mismatch");}
void activation(){
    PlanStats stats;
    const std::array<float,2> x{1,0},y{0,1};
    ActivationDraft predictor;
    // The second state in this trial block was rejected.
    predictor.stage(x);predictor.stage(y);predictor.commit(1);
    predictor.stage(y);predictor.stage(x);predictor.commit(2);
    Ids block{5};
    check(predictor.propose({4,5,7,5},2,block,stats)&&block==Ids({5,7}));
    predictor.observe(false,stats);
    block={5};
    for(int i=0;i<2;++i)check(!predictor.propose({4,5,7,5},2,block,stats));
    check(!predictor.propose({4,5,7,5},1,block,stats));
    check(predictor.propose({4,5,7,5},2,block,stats));
    predictor.observe(true,stats);
    check(stats.activation_proposed==2&&stats.activation_accepted==1);
    ActivationDraft shifted;
    for(int i=0;i<5;++i)shifted.stage(i%2?y:x);
    shifted.commit(5);
    block={9};
    check(!shifted.propose({1,3,7,4,8,9},2,block,stats));
    check(shifted.propose({1,3,7,4,7,9},2,block,stats)&&block.back()==7);
    ActivationDraft wrapped;
    for(int i=0;i<40;++i){
        for(int j=0;j<8;++j)wrapped.stage(i?y:x);
        wrapped.commit(8);
    }
    wrapped.stage(x);wrapped.commit(1);block={5};
    check(!wrapped.propose(Ids(322,5),2,block,stats));
    try{wrapped.commit(1);check(false);}catch(const std::logic_error&){}
    try{wrapped.propose(Ids(2,5),2,block,stats);check(false);}catch(const std::logic_error&){}
}
void consensus(){
    ConsensusDraft predictor;
    PlanStats stats;
    auto tie=predictor.propose({1,2,3,4,5,6,9,1,2,3,4,5,6,8,1,2,3,4,5},8,99,stats,true);
    check(tie==Ids({5,6}));
    check(predictor.propose({1,2,3,9,1,2,3,8,1,2,3},8,99,stats,true)==Ids({3}));
    check(predictor.propose({1,2,3,4,5,1,2,3,4,5},8,2,stats,true)==Ids({5,1,2}));
    check(predictor.propose(Ids(24,7),8,99,stats,true).size()==8);
    check(predictor.propose(Ids(24,7),7,99,stats,true).size()==4);
    check(predictor.propose(Ids(24,7),8,99,stats,false).size()==4);
    predictor.observe(1,0,stats);
    check(predictor.propose({1,2,3,9,1,2,3},3,99,stats,true)==Ids({3}));
    for(unsigned n=0;n<=32385;++n)check(((n*33027u)>>23)==n/254);
    for(bool interleaved:{false,true}){
        std::vector<float> col(192);
        for(std::size_t i=0;i<col.size();++i)col[i]=float(i)*.002f;
        std::vector<Rotation> phases;
        for(int i=0;i<32;++i)phases.emplace_back(745,10000.,i,64);
        check(rope(col,3,64,64,745,10000.,interleaved)==rope(col,3,64,64,745,10000.,interleaved,phases));
    }
}
void scores(){
    PrecisionAudit audit;
    const std::array<float,2> x{1001,1000},y{-1001,-1000};
    audit.observe(x,x,0);
    audit.observe(x,y,0);
    std::ostringstream stream;
    audit.write(stream);
    const auto json=stream.str();
    auto number=[&](std::string key){
        return std::stod(json.substr(json.find(key)+key.size()+2));
    };
    check(number("changed")==1&&number("first_change")==2);
    check(std::abs(number("mean_kl")-std::tanh(0.5)/2)<1e-12);
    check(std::abs(number("max_kl")-std::tanh(0.5))<1e-12);
    check(std::abs(number("reference_nll")-std::log1p(std::exp(-1.)))<1e-12);
    check(std::abs(number("candidate_nll")-number("reference_nll")-0.5)<1e-12);
}
PackedMatrix convert(const std::vector<float>& w,std::size_t cols){
    std::vector<std::uint8_t> bytes;
    for(float f:w){
        const auto word=std::bit_cast<std::uint32_t>(f);
        for(unsigned i=0;i<4;++i)bytes.push_back(static_cast<std::uint8_t>(word>>(8*i)));
    }
    return {w.size()/cols,cols,0,std::move(bytes)};
}
PackedDecoder model(){
    const auto source=strato_fixture::weights();
    PackedDecoderWeights w{convert(source.embedding,8),source.final_norm,convert(source.output,8),{}};
    for(auto& l:source.layers)w.layers.push_back({l.attention_norm,convert(l.q,8),
        convert(l.k,8),convert(l.v,8),convert(l.o,8),l.ff_norm,
        convert(l.gate,8),convert(l.up,8),convert(l.down,12)});
    return PackedDecoder(strato_fixture::shape(),std::move(w),65536);
}
// Verify both wide plans across the SIMD threshold, tails and a
// second prefill window. The next step checks the full cache via logits.
void window_generation(){
    if(!packed_kernel_supported(PackedKernel::avx2))return;
    std::mt19937 gen(9135);
    auto matrix=[&](std::size_t rows,std::uint32_t type){
        auto layout=ggml_layout(type);
        std::vector<std::uint8_t> data(PackedMatrix::required_bytes(rows,256,type));
        for(auto& x:data)x=static_cast<std::uint8_t>(gen());
        for(std::size_t i=0;i<data.size();i+=layout.bytes){
            data[i+(type==14?209:1)]=4;
            if(type!=14)data[i+3]=12;
        }
        return PackedMatrix(rows,256,type,std::move(data),PackedKernel::avx2);
    };
    DecoderShape shape{32,256,2,1,256,2,384,10000.,1e-5,false,128};
    std::vector<float> norm(256,1),qn(128,1);
    PackedDecoderWeights w{matrix(32,12),norm,matrix(32,14),{}};
    for(std::size_t i=0;i<shape.layers;++i)
        w.layers.push_back({norm,matrix(256,12),matrix(128,13),matrix(128,14),matrix(256,12),
                           norm,matrix(256,12),matrix(256,13),matrix(256,14),qn,qn});
    PackedDecoder decoder(shape,std::move(w),2<<20);
    PackedPlan block(1),mapped(2,false,true),extended(3,false,true,256);
    try{PackedPlan invalid(1,false,true,257);check(false);}catch(const std::invalid_argument&){}
    for(const auto n:{15u,16u,37u,64u,65u,101u,252u,256u,257u,319u}){
        Ids prompt(n);
        for(auto& id:prompt)id=gen()%shape.vocab;
        PlanStats stats;
        auto expected=block.generate(decoder,prompt,3,shape.vocab,false,stats);
        auto logits=decoder.step(expected.back());
        auto reply=mapped.generate(decoder,prompt,3,shape.vocab,false,stats);
        check(reply==expected&&stats.prefill_blocks==(n+63)/64);
        check(decoder.step(reply.back())==logits);
        auto longer=extended.generate(decoder,prompt,3,shape.vocab,false,stats);
        check(longer==expected&&stats.prefill_blocks==(n+255)/256);
        check(decoder.step(longer.back())==logits);
    }
}
void sequences(){
    auto a=model(),b=model();
    PackedPlan block(1),layered(2);
    layered.build_index(b,65536,false);
    const Ids trace{1,2,3,4,0,1,7};
    std::size_t pos=0;
    block.teacher_force(b,trace,[&](auto& scores){check(scores==a.step(trace.at(pos++)));});
    check(pos==trace.size()&&b.position()==0);
    try{block.teacher_force(b,trace,[](auto&){throw std::overflow_error("sink");});check(false);}
    catch(const std::overflow_error&){check(b.position()==0);}
    a.reset();
    std::mt19937 gen(8792);
    std::size_t mismatches=0,probes=0;
    for(std::size_t i=0;i<170;++i){
        Ids input;
        for(std::size_t j=0;j<=i%10;++j)input.push_back(gen()%(2+i%7));
        const auto count=16-input.size();
        const auto eos=i%2==0?8:i%8;
        const auto expected=a.generate(input,count,eos);
        for(auto plan:{&block,&layered}){
            PlanStats stats;
            const auto result=plan->generate(b,input,count,eos,true,stats);
            check(result==expected&&a.position()==b.position());
            check(stats.prefill_blocks==(input.size()+3)/4);
            check(stats.proposed>=stats.accepted);
            const auto slots=stats.accepted+stats.decode_blocks+1;
            check(slots==result.size()||(result.back()==eos&&slots==result.size()+1));
            check(stats.screened>=stats.refined);
            mismatches+=stats.proposed-stats.accepted;
            probes+=stats.rejected_by_probe;
            // Force use of the cache after cutoff, including ID ties and EOS.
            check(b.step(result.back())==a.step(result.back()));
            a.generate(input,count,eos);
        }
    }
    check(mismatches>0&&probes>0);
    PlanStats stats;
    auto stop=layered.generate(b,Ids{0,0,0},7,8,true,stats,[](auto){return false;});
    check(stop.size()==1&&b.position()==3);
    try{layered.generate(a,Ids{1},2,8,true,stats);check(false);}catch(const std::invalid_argument&){}
    Alignment alignment;
    auto first=alignment.propose({1,2,3,4,5,6,7,1,2},4,99,stats);
    check(first==Ids({2,3,4,5}));
    alignment.observe(3,1,stats);
    auto next=alignment.propose({1,2,3,4,5,6,7,1,2,3,0},4,99,stats);
    check(next==Ids({0,5,6,7}));
    alignment.observe(3,2,stats);
    check(stats.bridges==1&&stats.bridge_accepts==1);
}
void handoff(){
    for(int repeat=0;repeat<6;++repeat){
        RowTeam team(2,true);
        std::array<int,2> completed{};
        for(int i=1;i<=2000;++i){
            if(i%257==0)std::this_thread::sleep_for(std::chrono::milliseconds(1));
            const int failing=i%179==0?(i%2):-1;
            try{
                team.rows(64,2048,[&](std::size_t first,std::size_t last){
                    const int lane=first?1:0;
                    check(last-first==32);
                    if(i%197==0&&lane==i%2)
                        std::this_thread::sleep_for(std::chrono::milliseconds(1));
                    completed[lane]=i;
                    if(lane==failing)throw std::overflow_error("handoff");
                });
                check(failing==-1);
            }catch(const std::overflow_error&){check(failing!=-1);}
            check(completed[0]==i&&completed[1]==i);
        }
    }
}
void digits(){
    RowTeam team(2);
    std::mt19937 gen(9135);
    for(auto type:{2u,3u,6u,7u,8u,12u,13u,14u}){
        constexpr std::size_t rows=259,cols=512;
        auto layout=ggml_layout(type);
        std::vector<std::uint8_t> data(PackedMatrix::required_bytes(rows,cols,type));
        for(auto& b:data)b=static_cast<std::uint8_t>(gen());
        for(std::size_t j=0;j<data.size();j+=layout.bytes){
            auto pos=j+(type==14?208:0);
            data[pos+1]=static_cast<std::uint8_t>(28+gen()%14);
            if(type==3||type==7||type==12||type==13)data[pos+3]=28;
            if((type==2||type==3||type==12)&&j<cols/layout.width*layout.bytes)
                std::fill_n(data.data()+j+layout.bytes-layout.width/2,layout.width/2,std::uint8_t{255});
            if((type==6||type==7||type==13)&&j<cols/layout.width*layout.bytes)
                std::fill_n(data.data()+j+layout.bytes-(type==13?160:20),type==13?160:20,std::uint8_t{255});
            if(type==14&&j<cols/256*layout.bytes)
                std::fill_n(data.data()+j,192,std::uint8_t{255});
            if(type==8&&j<cols/32*layout.bytes)std::fill_n(data.data()+j+2,32,std::uint8_t{128});
        }
        PackedMatrix m(rows,cols,type,std::move(data));
        DigitPanel panel(m,1<<20);
        if(type==2||type==3||type==12)
            check(panel.bytes()==264*(cols/32)*(type==2?20:24));
        if(type==6||type==7||type==13)
            check(panel.bytes()==264*(cols/32)*(type==6?24:28));
        if(type==14)check(panel.bytes()==264*(cols/16)*16);
        try{DigitPanel bad(m,panel.bytes()-1);check(false);}catch(const std::length_error&){}
        Columns input;
        for(int n=0;n<4;++n){
            auto& x=input.emplace_back(cols);
            for(auto& v:x)v=n==0?0.0f:n==1?-1.0f:static_cast<float>(static_cast<int>(gen()%2001)-1000)/103;
            auto coarse=panel.project<false>(input,team,false);
            auto fine=panel.project<true>(input,team,false);
            if(packed_kernel_supported(PackedKernel::avx2)){
                check(coarse==panel.project<false>(input,team,true));
                check(fine==panel.project<true>(input,team,true));
            }
            const auto ref=m.matvec(x);
            double norm=0,err8=0,err16=0;
            for(std::size_t r=0;r<rows;++r){
                norm+=double(ref[r])*ref[r];
                err8+=std::pow(ref[r]-coarse.back()[r],2);
                err16+=std::pow(ref[r]-fine.back()[r],2);
            }
            check(err8<=0.0004*norm&&err16<=1e-8*norm);
            if(n>=2)check(err16*1000<err8);
        }
        // The two panels contain identical matrices in different lane orders.
        // Test the portable reader even on hosts without VNNI.
        auto payload=m.payload();
        PackedMatrix aligned(256,cols,type,std::vector<std::uint8_t>(
            payload.begin(),payload.begin()+PackedMatrix::required_bytes(256,cols,type)));
        DigitPanel narrow(aligned,1<<20),wide(aligned,1<<20,true);
        check(wide.wide()&&!narrow.wide()&&wide.bytes()==narrow.bytes());
        for(int i=0;i<4;++i){
            auto& col=input.emplace_back(cols);
            for(auto& v:col)v=i==0?1.0f:float(int(gen()%8193)-4096)/4096;
        }
        for(const auto n:{1u,2u,3u,4u,8u}){
            Columns test(input.begin(),input.begin()+n);
            auto coarse=narrow.project<false>(test,team,false);
            auto fine=narrow.project<true>(test,team,false);
            check(coarse==wide.project<false>(test,team,false));
            check(fine==wide.project<true>(test,team,false));
            if(packed_kernel_supported(PackedKernel::avx2)){
                check(coarse==narrow.project<false>(test,team,true));
                check(fine==narrow.project<true>(test,team,true));
            }
            if(DigitPanel::has_vnni()){
                check(coarse==wide.project<false>(test,team,true));
                check(fine==wide.project<true>(test,team,true));
            }else{
                try{wide.project<true>(test,team,true);check(false);}catch(const std::invalid_argument&){}
            }
        }
        input.back()[0]=std::numeric_limits<float>::infinity();
        try{panel.project<true>(input,team,false);check(false);}catch(const std::invalid_argument&){}
        try{panel.project<false>({{1}},team,false);check(false);}catch(const std::invalid_argument&){}
    }
}
void columns(){
    std::mt19937 gen(192);
    RowTeam team(2);
    for(auto kernel:{PackedKernel::scalar,PackedKernel::avx2}){
        if(!packed_kernel_supported(kernel))continue;
        for(std::uint32_t type:{2u,3u,6u,7u,8u,12u,13u,14u}){
            const auto layout=ggml_layout(type);
            constexpr std::size_t rows=89,cols=768;
            std::vector<std::uint8_t> bytes(PackedMatrix::required_bytes(rows,cols,type));
            for(auto& v:bytes)v=static_cast<std::uint8_t>(gen());
            for(std::size_t j=0;j<bytes.size();j+=layout.bytes){
                const auto p=j+(type==14?208:0);
                bytes[p+1]=static_cast<std::uint8_t>(28+(gen()%12));
                if(type==3||type==7||type==12||type==13)bytes[p+3]=28;
            }
            PackedMatrix m(rows,cols,type,std::move(bytes),kernel);
            LayeredHead head(m,team,1<<20,kernel==PackedKernel::avx2);
            try{LayeredHead other(m,team,head.bytes()-1,false);check(false);}catch(const std::length_error&){}
            Columns inputs;
            for(unsigned n=0;n<4;++n){
                auto& col=inputs.emplace_back(cols);
                for(auto& v:col)v=static_cast<float>(static_cast<int>(gen()%1000)-500)/29.0f;
                const auto values=project_columns(m,inputs,team);
                for(std::size_t j=0;j<inputs.size();++j)check(values[j]==m.matvec(inputs[j]));
                std::size_t refined=0;
                check(head.winner(Columns{col},team,refined)==greedy_token(values.back()));
                check(refined&&refined<=rows);
            }
            std::size_t ties=0;
            check(head.winner(Columns{std::vector<float>(cols)},team,ties)==0&&ties==rows);
        }
    }
    try{team.rows(200,1024,[](auto first,auto){if(first)throw std::overflow_error("test");});check(false);}
    catch(const std::overflow_error&){}
    team.rows(200,1024,[](auto,auto){});
    if(row_team_limit()>=9){
        RowTeam wide(9);
        std::vector<int> hits(1024);
        wide.rows(hits.size(),1024,[&](std::size_t lo,std::size_t hi){
            for(auto i=lo;i<hi;++i)++hits[i];
        });
        for(auto hit:hits)check(hit==1);
    }
    try{RowTeam too_many(row_team_limit()+1);check(false);}catch(const std::invalid_argument&){}
}
}
int main(){
    try{
        activation();consensus();scores();columns();handoff();digits();sequences();window_generation();
        std::cout<<"Packed plans: causal prefill, verified continuations, rewind, exact screening and row teams passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
