// SPDX-License-Identifier: EUPL-1.2
#include "strato/decoder.hpp"
#include <bit>
#include <charconv>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string_view>
#include <utility>
namespace {
constexpr std::size_t budget=1024ull*1024*1024;
std::uint32_t word(std::istream& in){
    std::array<unsigned char,4> b{};
    if(!in.read(reinterpret_cast<char*>(b.data()),4))throw std::runtime_error("truncated stream");
    return static_cast<std::uint32_t>(b[0])|(static_cast<std::uint32_t>(b[1])<<8)|
        (static_cast<std::uint32_t>(b[2])<<16)|(static_cast<std::uint32_t>(b[3])<<24);
}
std::vector<float> tensor(std::istream& in,std::size_t n,std::size_t& remaining){
    const auto bytes=strato::checked_product(n,sizeof(float));
    if(bytes>remaining)throw std::length_error("reference weight budget exceeded");
    remaining-=bytes;
    std::vector<float> out(n);
    if constexpr(std::endian::native==std::endian::little){
        if(!in.read(reinterpret_cast<char*>(out.data()),static_cast<std::streamsize>(bytes)))throw std::runtime_error("truncated weights");
    }else{for(auto& x:out)x=std::bit_cast<float>(word(in));}
    return out;
}
strato::PackedMatrix packed_tensor(std::istream& in,std::size_t rows,std::size_t cols,std::size_t& remaining,strato::PackedKernel kernel=strato::PackedKernel::scalar){
    const auto type=word(in);
    const auto bytes=strato::PackedMatrix::required_bytes(rows,cols,type);
    if(bytes>remaining)throw std::length_error("packed reference weight budget exceeded");
    remaining-=bytes;
    std::vector<std::uint8_t> data(bytes);
    if(!in.read(reinterpret_cast<char*>(data.data()),static_cast<std::streamsize>(bytes)))throw std::runtime_error("truncated packed weights");
    return strato::PackedMatrix(rows,cols,type,std::move(data),kernel);
}
std::vector<float> packed_norm(std::istream& in,std::size_t n,std::size_t& remaining){
    auto temp=remaining;
    const auto m=packed_tensor(in,1,n,temp);
    const auto bytes=strato::checked_product(n,sizeof(float));
    if(bytes>temp)throw std::length_error("packed norm decode budget exceeded");
    remaining-=bytes;
    return m.row(0);
}
std::size_t parse(std::string_view s){
    std::size_t n=0;const auto [end,ec]=std::from_chars(s.data(),s.data()+s.size(),n);
    if(ec!=std::errc{}||end!=s.data()+s.size())throw std::invalid_argument("invalid integer argument");
    return n;
}
}
int main(int argc,char** argv){
    try{
        if(argc==2&&std::string_view(argv[1])=="--packed-kernels"){
            std::cout<<"{\"scalar\":true,\"avx2\":"<<(strato::packed_kernel_supported(strato::PackedKernel::avx2)?"true":"false")<<"}\n";
            return 0;
        }
        if(argc<4){std::cerr<<"Usage: strato-decode REFERENCE.bin NEW_TOKENS [--eos=ID] [--packed-kernel=scalar|avx2] PROMPT_TOKEN ...\n";return 2;}
        if(!std::filesystem::is_regular_file(argv[1])||std::filesystem::file_size(argv[1])>budget+48+4*(3+256*9))throw std::invalid_argument("invalid reference file");
        std::ifstream in(argv[1],std::ios::binary);
        std::array<char,8> magic{};
        if(!in.read(magic.data(),8))throw std::invalid_argument("invalid reference magic");
        const bool packed=magic==std::array<char,8>{'S','T','R','D','E','C','2','\0'};
        if(!packed&&magic!=std::array<char,8>{'S','T','R','D','E','C','1','\0'})throw std::invalid_argument("invalid reference magic");
        strato::DecoderShape s{word(in),word(in),word(in),word(in),word(in),word(in),word(in)};
        s.theta=std::bit_cast<float>(word(in));s.epsilon=std::bit_cast<float>(word(in));s.interleaved_rope=true;
        const auto tied=word(in);
        if(tied>1||!s.vocab||s.vocab>1000000||!s.hidden||s.hidden>32768||!s.heads||s.heads>256||
            !s.kv_heads||s.heads%s.kv_heads||s.hidden%s.heads||(s.hidden/s.heads)%2||
            !s.ff||s.ff>131072||!s.layers||s.layers>256||!s.context||s.context>32768)throw std::invalid_argument("invalid reference shape");
        const auto n=parse(argv[2]);
        std::vector<std::size_t> prompt;
        std::size_t eos=std::numeric_limits<std::size_t>::max();
        int first=3;
        auto kernel=strato::PackedKernel::scalar;
        bool eos_set=false,kernel_set=false;
        while(first<argc&&std::string_view(argv[first]).starts_with("--")){
            const std::string_view option(argv[first++]);
            if(option.starts_with("--eos=")&&!eos_set){
                eos_set=true;eos=parse(option.substr(6));
                if(eos>=s.vocab)throw std::invalid_argument("EOS outside vocabulary");
            }else if(option.starts_with("--packed-kernel=")&&!kernel_set&&packed){
                kernel_set=true;
                const auto k=option.substr(16);
                if(k=="avx2")kernel=strato::PackedKernel::avx2;
                else if(k!="scalar")throw std::invalid_argument("unknown packed kernel");
                if(!strato::packed_kernel_supported(kernel))throw std::invalid_argument("unsupported packed kernel");
            }else throw std::invalid_argument("invalid, duplicate or incompatible decoder option");
        }
        for(int i=first;i<argc;++i)prompt.push_back(parse(argv[i]));
        if(prompt.empty())throw std::invalid_argument("empty prompt");
        if(prompt.size()>s.context||n>s.context-prompt.size())throw std::length_error("context exhausted");
        const auto kv=s.kv_heads*(s.hidden/s.heads);
        const auto cache=strato::checked_product(strato::checked_product(strato::checked_product(s.context,kv),s.layers),2*sizeof(float));
        if(cache>budget)throw std::length_error("reference cache budget exceeded");
        std::size_t left=budget-cache;
        std::vector<std::size_t> result;
        const auto begin=std::chrono::steady_clock::now();
        auto ready=begin;
        if(packed){
            strato::PackedDecoderWeights w;
            w.embedding=packed_tensor(in,s.vocab,s.hidden,left,kernel);w.final_norm=packed_norm(in,s.hidden,left);
            if(!tied)w.output=packed_tensor(in,s.vocab,s.hidden,left,kernel);
            for(std::size_t i=0;i<s.layers;++i){
                w.layers.push_back({packed_norm(in,s.hidden,left),packed_tensor(in,s.hidden,s.hidden,left,kernel),
                    packed_tensor(in,kv,s.hidden,left,kernel),packed_tensor(in,kv,s.hidden,left,kernel),
                    packed_tensor(in,s.hidden,s.hidden,left,kernel),packed_norm(in,s.hidden,left),
                    packed_tensor(in,s.ff,s.hidden,left,kernel),packed_tensor(in,s.ff,s.hidden,left,kernel),
                    packed_tensor(in,s.hidden,s.ff,left,kernel)});
            }
            if(in.peek()!=std::char_traits<char>::eof())throw std::invalid_argument("unexpected trailing data");
            strato::PackedDecoder decoder(s,std::move(w),budget);
            ready=std::chrono::steady_clock::now();
            result=decoder.generate(prompt,n,eos);
        }else{
        strato::DecoderWeights w;
        const auto emb=strato::checked_product(s.vocab,s.hidden);
        w.embedding=tensor(in,emb,left);w.final_norm=tensor(in,s.hidden,left);
        if(!tied)w.output=tensor(in,emb,left);
        for(std::size_t i=0;i<s.layers;++i){
            const auto hh=strato::checked_product(s.hidden,s.hidden),kh=strato::checked_product(kv,s.hidden),fh=strato::checked_product(s.ff,s.hidden);
            w.layers.push_back({tensor(in,s.hidden,left),tensor(in,hh,left),tensor(in,kh,left),
                tensor(in,kh,left),tensor(in,hh,left),tensor(in,s.hidden,left),tensor(in,fh,left),
                tensor(in,fh,left),tensor(in,fh,left)});
        }
        if(in.peek()!=std::char_traits<char>::eof())throw std::invalid_argument("unexpected trailing data");
        strato::ReferenceDecoder decoder(s,std::move(w),budget);
        ready=std::chrono::steady_clock::now();
        result=decoder.generate(prompt,n,eos);
        }
        const auto end=std::chrono::steady_clock::now();
        const auto elapsed=std::chrono::duration<double>(end-begin).count();
        const auto load_elapsed=std::chrono::duration<double>(ready-begin).count();
        const auto generation_elapsed=std::chrono::duration<double>(end-ready).count();
        std::cout<<"{\"backend\":\""<<(packed?"cpu-ggml-packed-reference":"cpu-fp32-reference")
                 <<"\",\"packed_kernel\":";
        if(packed)std::cout<<'"'<<strato::packed_kernel_name(kernel)<<'"';else std::cout<<"null";
        std::cout<<",\"load_and_generate_seconds\":"<<elapsed
                 <<",\"load_seconds\":"<<load_elapsed
                 <<",\"prefill_and_generate_seconds\":"<<generation_elapsed
                 <<",\"weight_payload_bytes\":"<<(budget-cache-left)<<",\"kv_payload_bytes\":"<<cache<<",\"tokens\":[";
        for(std::size_t i=0;i<result.size();++i){if(i)std::cout<<',';std::cout<<result[i];}
        std::cout<<"]}\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
