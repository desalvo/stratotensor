// SPDX-License-Identifier: EUPL-1.2
#include "strato/packed_matrix.hpp"
#include "strato/packed_columns.hpp"
#include <iostream>
#include <random>
void check(bool v){if(!v)throw std::runtime_error("packed reference mismatch");}
void test_packed_views(){
    using strato::PackedMatrix;
    using strato::PackedKernel;
    using Bytes=std::vector<std::uint8_t>;
    using Slice=std::shared_ptr<const std::uint8_t>;
    strato::RowTeam team(2);
    for(auto kernel:{PackedKernel::scalar,PackedKernel::avx2}){
        if(!strato::packed_kernel_supported(kernel))continue;
        for(auto type:{0u,1u,30u,2u,3u,6u,7u,8u,12u,13u,14u}){
            constexpr std::size_t rows=128,cols=512; // cross the two-thread projection threshold
            Bytes data(PackedMatrix::required_bytes(rows,cols,type));
            for(std::size_t i=0;i<data.size();++i)data[i]=static_cast<std::uint8_t>(32+i%31);
            const PackedMatrix owned(rows,cols,type,data,kernel);
            auto independent=owned;
            check(independent.payload().data()!=owned.payload().data());
            // Deliberately offset the slice, as with a tensor inside a file.
            data.insert(data.begin(),3,0xff);
            auto owner=std::make_shared<const Bytes>(std::move(data));
            std::weak_ptr<const Bytes> lifetime=owner;
            const auto* base=owner->data()+3;
            auto view=PackedMatrix::view(rows,cols,type,Slice(owner,base),owner->size()-3,kernel);
            owner.reset();
            auto copy=view;
            auto moved=std::move(view);
            check(view.empty() && !view.rows() && !view.cols() && view.payload().empty());
            try{view.row(0);check(false);}catch(const std::out_of_range&){}
            independent=copy;
            copy={};
            view=std::move(moved);
            check(moved.empty() && !moved.storage_bytes());
            check(!lifetime.expired() && independent.payload().data()==base && view.payload().data()==base);
            check(view.storage_bytes()==owned.storage_bytes() && view.vectorized()==owned.vectorized());
            check(std::equal(view.payload().begin(),view.payload().end(),owned.payload().begin(),owned.payload().end()));
            for(std::size_t r=0;r<rows;++r)check(view.row(r)==owned.row(r));
            strato::Columns inputs(4,std::vector<float>(cols));
            for(std::size_t t=0;t<inputs.size();++t){
                for(std::size_t i=0;i<cols;++i)inputs[t][i]=static_cast<float>((i+3*t)%17)-8.f;
                check(view.matvec(inputs[t])==owned.matvec(inputs[t]));
            }
            const std::size_t subset[]={31,1,7};
            check(project_columns(view,inputs,team)==project_columns(owned,inputs,team));
            view={};
            check(!lifetime.expired());
            check(project_columns(independent,inputs,team,subset)==project_columns(owned,inputs,team,subset));
            independent=owned;
            check(lifetime.expired());
            auto moved_owned=std::move(independent);
            check(independent.empty() && moved_owned.matvec(inputs[0])==owned.matvec(inputs[0]));
        }
    }
    const auto invalid=[](Slice payload,std::size_t bytes){
        try{PackedMatrix::view(1,2,1,std::move(payload),bytes);check(false);}
        catch(const std::invalid_argument&){}
    };
    auto storage=std::make_shared<const Bytes>(Bytes{0,60,0,60,0,124});
    invalid({},4);
    invalid(Slice(Slice{},storage->data()),4); // non-null pointer with no lifetime owner
    invalid(Slice(storage,storage->data()),3);
    invalid(Slice(storage,storage->data()),5);
    invalid(Slice(storage,storage->data()+2),4); // infinity in final block
}
void test_half_conversion(){
    for(std::uint32_t h=0;h<65536;++h){
        const std::uint8_t b[2]={static_cast<std::uint8_t>(h),static_cast<std::uint8_t>(h>>8)};
        const auto exp=(h>>10)&31u,frac=h&1023u;
        float expected=0;
        if(exp==0)expected=std::ldexp(static_cast<float>(frac),-24);
        else if(exp==31)expected=frac?std::numeric_limits<float>::quiet_NaN():std::numeric_limits<float>::infinity();
        else expected=std::ldexp(1.0f+static_cast<float>(frac)/1024.0f,static_cast<int>(exp)-15);
        if(h&0x8000u)expected=-expected;
        const auto actual=strato::ggml_half(b);
        check(std::isnan(expected)?std::isnan(actual):std::bit_cast<std::uint32_t>(actual)==std::bit_cast<std::uint32_t>(expected));
    }
}
void test_finite_blocks(){
    using namespace strato;
    for(const auto type:{0u,1u,30u,2u,3u,6u,7u,8u,12u,13u,14u}){
        const auto layout=ggml_layout(type);
        std::vector<std::uint8_t> data(2*layout.bytes,0xff);
        const auto start=type==14?208u:0u;
        const bool pair=type==3||type==7||type==12||type==13;
        const auto coefficient=[&](std::size_t offset,std::uint32_t bits){
            for(unsigned i=0;i<(type==0?4u:2u);++i)
                data[offset+i]=static_cast<std::uint8_t>(bits>>(i*8));
        };
        const auto inf=type==0?0x7f800000u:type==30?0x7f80u:0x7c00u;
        const auto sign=type==0?0x80000000u:0x8000u;
        for(auto offset:{0u,2u}){
            if(offset&&!pair)break;
            for(auto value:{0u,1u,inf-1,inf,inf+1,sign,sign|1u,sign|(inf-1),sign|inf,sign|(inf+1)}){
                for(auto p:{std::size_t{0},layout.bytes}){
                    coefficient(p+start,inf-1);
                    if(pair)coefficient(p+2,sign|(inf-1));
                }
                coefficient(layout.bytes+start+offset,value);
                std::array<float,256> weights{};
                ggml_expand(type,data.data()+layout.bytes,weights.data());
                const auto valid=std::all_of(weights.begin(),weights.end(),[](float v){return std::isfinite(v);});
                check(valid==ggml_finite_block(type,data.data()+layout.bytes));
                try{PackedMatrix matrix(2,layout.width,type,data);check(valid);}
                catch(const std::invalid_argument&){check(!valid);}
            }
        }
    }
}
void test_packed_windows(){
#ifdef STRATO_X86_TARGETS
    using namespace strato;
    if(!packed_kernel_supported(PackedKernel::avx2))return;
    std::mt19937 gen(58413);
    RowTeam team(3);
    constexpr std::size_t rows=89,cols=768;
    for(const auto type:{12u,13u,14u}){
        auto layout=ggml_layout(type);
        std::vector<std::uint8_t> bytes(1+PackedMatrix::required_bytes(rows,cols,type));
        for(auto& byte:bytes)byte=static_cast<std::uint8_t>(gen());
        for(std::size_t p=1;p<bytes.size();p+=layout.bytes){
            bytes[p+(type==14?209:1)]=static_cast<std::uint8_t>(gen()%124);
            if(type!=14)bytes[p+3]=static_cast<std::uint8_t>(gen()%124);
        }
        auto owner=std::make_shared<const std::vector<std::uint8_t>>(std::move(bytes));
        auto w=PackedMatrix::view(rows,cols,type,std::shared_ptr<const std::uint8_t>(owner,owner->data()+1),
                                  owner->size()-1,PackedKernel::avx2);
        Columns input,reference;
        for(std::size_t n=1;n<=256;++n){
            auto& col=input.emplace_back(cols);
            for(auto& v:col)v=float(static_cast<int>(gen()%8193)-4096)/4096;
            reference.push_back(w.matvec(col));
            if(n<=17||n==32||n==37||(n>=57&&n<=67)||n==127||n==128||n>=250){
                check(project_window(w,input,team)==reference);
                if(n>64)check(project_window(w,input,team,false)==reference);
            }
        }
        input.back().back()=std::numeric_limits<float>::infinity();
        try{project_window(w,input,team);check(false);}catch(const std::invalid_argument&){}
        input.back().pop_back();
        try{project_window(w,input,team);check(false);}catch(const std::invalid_argument&){}
        input.back().push_back(0);
        input.emplace_back(cols);
        try{project_window(w,input,team);check(false);}catch(const std::invalid_argument&){}
        std::fill(input[0].begin(),input[0].end(),std::numeric_limits<float>::max());
        input.pop_back();
        try{project_window(w,input,team);check(false);}catch(const std::overflow_error&){}
    }
#endif
}
void test_packed_simd(){
    if(!strato::packed_kernel_supported(strato::PackedKernel::avx2)){
        try{strato::PackedMatrix unsupported(1,32,2,std::vector<std::uint8_t>(18),strato::PackedKernel::avx2);}
        catch(const std::invalid_argument&){return;}
        throw std::runtime_error("unavailable packed kernel accepted");
    }
    std::mt19937 gen(73192);
    for(const std::uint32_t type:{2u,3u,6u,7u,8u,12u,13u,14u}){
        const auto layout=strato::ggml_layout(type);
        constexpr std::size_t rows=7,cols=768;
        std::vector<std::uint8_t> bytes(strato::PackedMatrix::required_bytes(rows,cols,type));
        for(auto& byte:bytes)byte=static_cast<std::uint8_t>(gen());
        // Rewrite half scale/min to known finite varied numbers, including
        // signs, subnormals and zeros; leave all quant bits randomized.
        const std::uint16_t scales[]={0x0001,0x0000,0x2c00,0x3c00,0xbc00,0x5b21,0x9a23};
        for(std::size_t j=0;j<bytes.size()/layout.bytes;++j){
            const auto o=j*layout.bytes;
            const auto put=[&](std::size_t loc,std::uint16_t v){bytes[o+loc]=static_cast<std::uint8_t>(v);bytes[o+loc+1]=static_cast<std::uint8_t>(v>>8);};
            put(type==14?208u:0u,scales[j%std::size(scales)]);
            if(type==3||type==7||type==12||type==13)put(2,scales[(j+3)%std::size(scales)]);
        }
        const strato::PackedMatrix scalar(rows,cols,type,bytes);
        const strato::PackedMatrix simd(rows,cols,type,bytes,strato::PackedKernel::avx2);
        for(unsigned repetition=0;repetition<5;++repetition){
            std::vector<float> x(cols);
            for(auto& v:x)v=static_cast<float>(static_cast<int>(gen()%2001u)-1000)/127.0f;
            const auto a=scalar.matvec(x),b=simd.matvec(x);
            for(std::size_t r=0;r<rows;++r){
                const auto weights=scalar.row(r);
                double independent=0,absolute=0;
                for(std::size_t c=0;c<cols;++c){
                    const double term=static_cast<double>(weights[c])*x[c];
                    independent+=term;absolute+=std::abs(term);
                }
                check(a[r]==static_cast<float>(independent));
                check(std::abs(static_cast<double>(a[r])-b[r])<=1e-6*std::max(1.0,absolute));
            }
        }
        auto bad=std::vector<float>(cols,std::numeric_limits<float>::quiet_NaN());
        try{simd.matvec(bad);throw std::runtime_error("nonfinite SIMD input accepted");}catch(const std::invalid_argument&){}
    }
}
int main(){
    try{
        test_half_conversion();test_finite_blocks();test_packed_windows();test_packed_simd();test_packed_views();
        std::vector<std::uint8_t> q4(18,0xf0);
        q4[0]=0;q4[1]=60;
        strato::PackedMatrix a(1,32,2,q4);
        const auto ar=a.row(0);
        check(ar[0]==-8&&ar[15]==-8&&ar[16]==7&&ar[31]==7);
        check(a.matvec(std::vector<float>(32,1))[0]==-16);
        std::vector<std::uint8_t> q41(20,0x21);
        q41[0]=0;q41[1]=60;q41[2]=0;q41[3]=192;
        strato::PackedMatrix affine(1,32,3,q41);
        check(affine.row(0)[0]==-1&&affine.row(0)[16]==0);
        std::vector<std::uint8_t> q50(22,0x21);
        q50[0]=0;q50[1]=60;q50[2]=255;q50[3]=255;q50[4]=0;q50[5]=0;
        strato::PackedMatrix five(1,32,6,q50);
        check(five.row(0)[0]==1&&five.row(0)[16]==-14);
        std::vector<std::uint8_t> q51(24,0x21);
        q51[0]=0;q51[1]=60;q51[2]=0;q51[3]=192;
        q51[4]=255;q51[5]=255;q51[6]=0;q51[7]=0;
        strato::PackedMatrix five_affine(1,32,7,q51);
        check(five_affine.row(0)[0]==15&&five_affine.row(0)[16]==0);
        std::vector<std::uint8_t> q8(34,255);
        q8[0]=0;q8[1]=60;
        strato::PackedMatrix b(1,32,8,q8);
        check(b.matvec(std::vector<float>(32,1))[0]==-32);
        std::vector<std::uint8_t> qk(144,0);
        qk[1]=60;qk[3]=60;
        std::fill(qk.begin()+4,qk.begin()+8,std::uint8_t{0x42});
        std::fill(qk.begin()+8,qk.begin()+12,std::uint8_t{0x81});
        std::fill(qk.begin()+12,qk.begin()+16,std::uint8_t{0x43});
        std::fill(qk.begin()+16,qk.end(),std::uint8_t{0x21});
        strato::PackedMatrix k(1,256,12,qk);
        const auto kr=k.row(0);
        check(kr[0]==1&&kr[32]==3&&kr[128]==-17&&kr[160]==2);
        check(k.matvec(std::vector<float>(256,1))[0]==-704);
        std::vector<std::uint8_t> q5k(176,std::uint8_t{0x81});
        std::copy_n(qk.begin(),16,q5k.begin());
        std::copy(qk.begin()+16,qk.end(),q5k.begin()+48);
        strato::PackedMatrix k5(1,256,13,q5k);
        const auto k5r=k5.row(0);
        check(k5r[0]==33&&k5r[32]==3&&k5r[224]==306);
        std::vector<std::uint8_t> q6(210,0);
        std::fill(q6.begin(),q6.begin()+128,std::uint8_t{0x21});
        std::fill(q6.begin()+128,q6.begin()+192,std::uint8_t{0xe4});
        for(std::size_t i=0;i<16;++i)q6[192+i]=static_cast<std::uint8_t>(static_cast<int>(i)-8);
        q6[209]=60;
        strato::PackedMatrix z(1,256,14,q6);
        const auto zr=z.row(0);
        check(zr[0]==248&&zr[16]==217&&zr[32]==90&&zr[64]==-8&&zr[96]==-36&&zr[128]==0&&zr[255]==126);
        double expected=0;
        std::vector<float> x(256);
        for(std::size_t i=0;i<x.size();++i){x[i]=static_cast<float>(i%7)-3;expected+=static_cast<double>(zr[i])*x[i];}
        check(z.matvec(x)[0]==static_cast<float>(expected));
        check(z.storage_bytes()==210&&k.storage_bytes()==144);
        strato::PackedMatrix fp16(1,2,1,{0,60,0,192});
        check(fp16.matvec(std::vector<float>{2,3})[0]==-4);
        strato::PackedMatrix bf16(1,2,30,{128,63,0,192});
        check(bf16.row(0)==std::vector<float>({1,-2}));
        try{strato::PackedMatrix bad(1,31,2,q4);return 1;}catch(const std::invalid_argument&){}
        try{strato::PackedMatrix bad(1,1,1,{0,124});return 1;}catch(const std::invalid_argument&){}
        try{a.matvec(std::vector<float>(31,1));return 1;}catch(const std::invalid_argument&){}
        std::cout<<"Packed GGML matrix reference passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
