// SPDX-License-Identifier: EUPL-1.2
#include "strato/packed_matrix.hpp"
#include <iostream>
void check(bool v){if(!v)throw std::runtime_error("packed reference mismatch");}
int main(){
    try{
        std::vector<std::uint8_t> q4(18,0xf0);
        q4[0]=0;q4[1]=60;
        strato::PackedMatrix a(1,32,2,q4);
        const auto ar=a.row(0);
        check(ar[0]==-8&&ar[15]==-8&&ar[16]==7&&ar[31]==7);
        check(a.matvec(std::vector<float>(32,1))[0]==-16);
        std::vector<std::uint8_t> q8(34,255);
        q8[0]=0;q8[1]=60;
        strato::PackedMatrix b(1,32,8,q8);
        check(b.matvec(std::vector<float>(32,1))[0]==-32);
        std::vector<std::uint8_t> qk(144,0);
        qk[1]=60;qk[3]=60;
        std::fill(qk.begin()+4,qk.begin()+8,0x42);
        std::fill(qk.begin()+8,qk.begin()+12,0x81);
        std::fill(qk.begin()+12,qk.begin()+16,0x43);
        std::fill(qk.begin()+16,qk.end(),0x21);
        strato::PackedMatrix k(1,256,12,qk);
        const auto kr=k.row(0);
        check(kr[0]==1&&kr[32]==3&&kr[128]==-17&&kr[160]==2);
        check(k.matvec(std::vector<float>(256,1))[0]==-704);
        std::vector<std::uint8_t> q6(210,0);
        std::fill(q6.begin(),q6.begin()+128,0x21);
        std::fill(q6.begin()+128,q6.begin()+192,0xe4);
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
