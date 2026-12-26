// SPDX-License-Identifier: EUPL-1.2
#include "decoder_fixture.hpp"
#include <iostream>
void check(bool v){if(!v)throw std::runtime_error("decoder reference mismatch");}
namespace {
// Run the same tiled decoder as HIP with real packed CPU projections.
// Record the final layer's work independently of the predicted tokens.
struct Trace {
    std::array<std::size_t,7> last{};
    std::vector<float> logits;
};
struct TileMatrix : strato::PackedMatrix {
    static constexpr std::size_t tile=16;
    using Columns=std::vector<std::vector<float>>;
    using Outputs=std::array<std::vector<float>,3>;
    bool allowed=true;
    std::size_t* visits=nullptr;
    std::vector<float>* head=nullptr;
    bool can_prune_prefill()const noexcept{return allowed;}
    std::vector<float> matvec(std::span<const float> input)const{
        auto values=PackedMatrix::matvec(input);
        if(visits)++*visits;
        if(head)*head=values;
        return values;
    }
    std::vector<Outputs> batch(const Columns& inputs,const TileMatrix* b=nullptr,const TileMatrix* c=nullptr)const{
        std::vector<Outputs> output(inputs.size());
        for(std::size_t j=0;j<inputs.size();++j){
            output[j][0]=matvec(inputs[j]);
            if(b)output[j][1]=b->matvec(inputs[j]);
            if(c)output[j][2]=c->matvec(inputs[j]);
        }
        return output;
    }
};
strato::DecoderWeightsT<TileMatrix> tiled_weights(Trace& trace,bool prune,bool normalize){
    auto matrix=[](const std::vector<float>& data,std::size_t rows,std::size_t* visits=nullptr){
        std::vector<std::uint8_t> bytes;
        for(float x:data){
            const auto v=std::bit_cast<std::uint32_t>(x);
            for(unsigned i=0;i<4;++i)bytes.push_back(static_cast<std::uint8_t>(v>>(8*i)));
        }
        return TileMatrix{strato::PackedMatrix(rows,data.size()/rows,0,std::move(bytes)),true,visits,nullptr};
    };
    const auto src=strato_fixture::weights();
    strato::DecoderWeightsT<TileMatrix> out{matrix(src.embedding,8),src.final_norm,matrix(src.output,8),{}};
    out.output.head=&trace.logits;
    for(const auto& l:src.layers){
        const auto count=[&](std::size_t i){return &l==&src.layers.back()?&trace.last[i]:nullptr;};
        out.layers.push_back({l.attention_norm,matrix(l.q,8,count(0)),matrix(l.k,4,count(1)),matrix(l.v,4,count(2)),
            matrix(l.o,8,count(3)),l.ff_norm,matrix(l.gate,12,count(4)),matrix(l.up,12,count(5)),matrix(l.down,8,count(6))});
        if(normalize){
            out.layers.back().q_norm=strato_fixture::tensor(4,4,true);
            out.layers.back().k_norm=strato_fixture::tensor(4,5,true);
        }
    }
    // A single incompatible projection must preserve the whole batch.
    out.layers.back().down.allowed=prune;
    return out;
}
void tiled_prefill(){
    for(bool hybrid:{false,true}){
        auto shape=strato_fixture::shape();
        shape.context=51;
        if(hybrid)shape.qwen_dim=4;
        strato::HybridAttention team(2);
        Trace a,b;
        strato::BasicDecoder<TileMatrix> pruned(shape,tiled_weights(a,true,hybrid),65536,hybrid?&team:nullptr);
        strato::BasicDecoder<TileMatrix> full(shape,tiled_weights(b,false,hybrid),65536,hybrid?&team:nullptr);
        const auto clean=full.step(5);
        for(std::size_t length:{50,1,16,17,15,31,32,33,48,7,8,9,47}){
            std::vector<std::size_t> prompt(length);
            for(std::size_t i=0;i<length;++i)prompt[i]=(length+3*i)%shape.vocab;
            a.last.fill(0);b.last.fill(0);
            const auto next=pruned.generate(prompt,1);
            check(next==full.generate(prompt,1) && a.logits==b.logits);
            check(pruned.position()==length && full.position()==length);
            const auto final_width=(length-1)%TileMatrix::tile+1;
            check(a.last==std::array<std::size_t,7>{final_width,length,length,1,1,1,1});
            for(auto visits:b.last)check(visits==length);
            // The very next token must see every earlier key and value.
            check(pruned.step(next[0])==full.step(next[0]));
            if(length+3<=shape.context){
                check(pruned.generate(prompt,3)==full.generate(prompt,3));
                check(a.logits==b.logits && pruned.position()==length+2);
            }
            pruned.reset();full.reset();
            check(pruned.position()==0 && full.position()==0);
            check(pruned.step(5)==clean && full.step(5)==clean);
        }
    }
}
}
int main(){
    try{
        tiled_prefill();
        strato::ReferenceDecoder decoder(strato_fixture::shape(),strato_fixture::weights(),65536);
        // Golden logits from an independent float64 NumPy implementation.
        constexpr float golden[3][8]={
            {0.859385219f,-0.119785969f,-0.372907982f,-0.151691116f,-1.353008037f,0.646449506f,-0.366746498f,1.177190632f},
            {0.671881792f,-0.309401195f,-0.030194182f,-0.323584522f,-1.096296561f,0.880514852f,-0.362432188f,1.233305937f},
            {-0.183203016f,0.310655885f,-0.943633651f,0.852537545f,-1.177001688f,0.621983747f,-0.238963995f,0.067503186f}};
        const std::array<std::size_t,3> prompt{1,3,2};
        for(std::size_t t=0;t<prompt.size();++t){
            const auto out=decoder.step(prompt[t]);check(out.size()==8);
            for(std::size_t i=0;i<out.size();++i)check(std::abs(out[i]-golden[t][i])<3e-5f);
        }
        check(decoder.position()==3);
        try{decoder.step(8);return 1;}catch(const std::out_of_range&){}
        check(decoder.position()==3);
        const auto result=decoder.generate(prompt,4);check(result.size()==4&&result[0]==3);
        check(decoder.generate(prompt,4)==result);
        check(decoder.generate(prompt,4,3)==std::vector<std::size_t>{3});
        decoder.reset();check(decoder.position()==0);
        for(std::size_t i=0;i<16;++i)decoder.step(0);
        try{decoder.step(0);return 1;}catch(const std::length_error&){}
        try{strato::ReferenceDecoder low(strato_fixture::shape(),strato_fixture::weights(),1);return 1;}catch(const std::length_error&){}
        auto invalid=strato_fixture::weights();invalid.layers[0].q.pop_back();
        try{strato::ReferenceDecoder bad(strato_fixture::shape(),std::move(invalid),65536);return 1;}catch(const std::invalid_argument&){}
        std::cout<<"Two-layer decoder token reference passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
