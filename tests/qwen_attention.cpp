// SPDX-License-Identifier: EUPL-1.2
// Replay the first layer of the verified packed Qwen3 fixture. CPU only.
// The continuation comes from the full model. Neither run selects new tokens.
#include "strato/decoder.hpp"
#include <cstring>
#include <fstream>
#include <iostream>

namespace {
constexpr std::size_t hidden=2560, heads=32, kv=8, dim=128, ff=9728, prompt=1016, total=prompt+191;
using Vector=std::vector<float>;
using Rows=std::vector<Vector>;
void require(bool ok){if(!ok)throw std::runtime_error("invalid Qwen3 replay fixture");}

// Read only tensors needed for first-layer Q/K/V. All dimensions except
// vocabulary are fixed by the test. Do not copy the output head or MLP.
struct Fixture {
    std::ifstream in;
    explicit Fixture(const char* path):in(path,std::ios::binary){
        in.exceptions(std::ios::badbit|std::ios::failbit);
    }
    std::uint32_t word(){
        std::uint8_t b[4];
        in.read(reinterpret_cast<char*>(b),4);
        return strato::ggml_word(b);
    }
    void skip(std::size_t rows,std::size_t cols){
        in.seekg(strato::PackedMatrix::required_bytes(rows,cols,word()),std::ios::cur);
    }
    strato::PackedMatrix read(std::size_t rows,std::size_t cols){
        const auto type=word();
        const auto size=strato::PackedMatrix::required_bytes(rows,cols,type);
        require(size<512u*1024*1024);
        std::vector<std::uint8_t> bytes(size);
        in.read(reinterpret_cast<char*>(bytes.data()),size);
        return {rows,cols,type,std::move(bytes),strato::PackedKernel::avx2};
    }
};
struct Input {
    Rows q,k,v;
    explicit Input(const char* path){
        Fixture f(path);
        char magic[8];
        f.in.read(magic,8);
        require(!std::memcmp(magic,"STRDEC3",8));
        const auto vocab=f.word();
        require(vocab>0&&vocab<=160000&&f.word()==hidden&&f.word()==heads&&f.word()==kv&&
                f.word()==ff&&f.word()==36&&f.word()==1536);
        const auto theta=std::bit_cast<float>(f.word());
        const auto eps=std::bit_cast<float>(f.word());
        const auto tied=f.word();
        require(tied<=1&&f.word()==dim);
        const auto embedding=f.read(vocab,hidden);
        f.skip(1,hidden);
        if(!tied)f.skip(vocab,hidden);
        const auto norm=f.read(1,hidden).row(0);
        const auto wq=f.read(heads*dim,hidden),wk=f.read(kv*dim,hidden),wv=f.read(kv*dim,hidden);
        f.skip(hidden,heads*dim);
        f.skip(1,hidden);
        f.skip(ff,hidden);
        f.skip(ff,hidden);
        f.skip(hidden,ff);
        const auto qnorm=f.read(1,dim).row(0),knorm=f.read(1,dim).row(0);
        for(std::size_t t=0;t<total;++t){
            std::size_t id;
            require(bool(std::cin>>id)&&id<vocab);
            const auto x=strato::rmsnorm(embedding.row(id),norm,eps);
            q.push_back(strato::rope(wq.matvec(x),heads,dim,dim,t,theta,false,{},qnorm,eps));
            k.push_back(strato::rope(wk.matvec(x),kv,dim,dim,t,theta,false,{},knorm,eps));
            v.push_back(wv.matvec(x));
        }
        require((std::cin>>std::ws).eof());
    }
};
Rows run(const Input& x,std::size_t threads){
    strato::KVCache cache(total,kv,dim,total*kv*dim*8);
    strato::HybridAttention team(threads);
    require(team.tiled()==(threads>0));
    Rows result;
    result.reserve(total);
    for(std::size_t t=0;t<prompt;){
        const auto start=t;
        Rows tile;
        for(;t<std::min(start+16,prompt);++t){
            cache.append(x.k[t],x.v[t],team.tiled());
            tile.push_back(x.q[t]);
        }
        team.prefill(cache,tile,heads,start);
        for(auto& row:tile)result.push_back(std::move(row));
    }
    for(std::size_t t=prompt;t<total;++t){
        cache.append(x.k[t],x.v[t],team.tiled());
        result.push_back(team.step(cache,x.q[t],heads));
    }
    require(result.size()==total);
    std::cout<<"Qwen3 layer 0 CPU threads="<<threads<<" prefill_s="<<team.prefill_seconds()
             <<" decode_s="<<team.decode_seconds()<<'\n';
    return result;
}
}
int main(int argc,char** argv){
    try{
        require(argc==2&&strato::packed_kernel_supported(strato::PackedKernel::avx2));
        const Input x(argv[1]);
        const auto ref=run(x,0);
        for(auto threads:{1u,4u}){
            const auto out=run(x,threads);
            for(std::size_t i=0;i<total;++i){
                require(ref[i].size()==heads*dim&&out[i].size()==heads*dim);
                if(std::memcmp(out[i].data(),ref[i].data(),heads*dim*sizeof(float)))
                    throw std::runtime_error("attention mismatch at position "+std::to_string(i));
            }
        }
        std::cout<<"Qwen3 layer 0 exact bytes at "<<total<<" positions for both tiled policies\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
