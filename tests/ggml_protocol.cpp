// SPDX-License-Identifier: EUPL-1.2
#include "strato/ggml_protocol.hpp"
#include <iostream>

int main() {
    strato::ggml_ready(std::cout,true,0,0,false,"CPU",0,0,"default",512,false,0);
    strato::ggml_ready(std::cout,false,256,8,true,"ROCm0",41,19861.5,"default",1024,true,0);
    strato::ggml_ready(std::cout,true,0,0,false,"CUDA0",37,2375.9,"q8_0",512,false,.125);
    strato::ggml_ready(std::cout,true,0,0,false,"ROCm0",37,2375.9,"default",512,true,0,false,true);
    strato::ggml_ready(std::cout,false,256,8,true,"ROCm0",41,19861.5,"default",512,true,0,false,true,true);
}
