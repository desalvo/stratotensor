// SPDX-License-Identifier: EUPL-1.2
#include "decoder_fixture.hpp"
#include <iostream>
void check(bool v){if(!v)throw std::runtime_error("decoder reference mismatch");}
int main(){
    try{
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
