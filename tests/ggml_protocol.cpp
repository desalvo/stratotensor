// SPDX-License-Identifier: EUPL-1.2
#include "strato/ggml_protocol.hpp"
#include <iostream>
#include "strato/ggml_alignment.hpp"

int main() {
    // Mismatched and ambiguous suggestions must never produce a block.
    strato::DraftAlignment match;
    const std::vector<int> prefix{0,1,2,3,4};
    std::vector<int> draft;
    if (match.apply(prefix, {7,2,3,4,8,2,3,4,9,10}, draft, 32) || !draft.empty()) return 1;
    if (match.apply(prefix, {1,2,3,4,8}, draft, 32) || !draft.empty()) return 2;
    if (!match.apply(prefix, {9,1,2,3,4,8,2,3,4,9,10}, draft, 32) || match.width!=4) return 3;
    if (match.apply(std::vector<int>{0,1,2,3,4,9}, {9,1,2,3,4,8,2,3,4,9,10,11}, draft, 32)
        || !draft.empty()) return 4;
    strato::ggml_ready(std::cout,true,0,0,false,"CPU",0,0,"default",512,false,0);
    strato::ggml_ready(std::cout,false,256,8,true,"ROCm0",41,19861.5,"default",1024,true,0);
    strato::ggml_ready(std::cout,true,0,0,false,"CUDA0",37,2375.9,"q8_0",512,false,.125);
    strato::ggml_ready(std::cout,true,0,0,false,"ROCm0",37,2375.9,"default",512,true,0,false,true);
    strato::ggml_ready(std::cout,false,256,8,true,"ROCm0",41,19861.5,"default",512,true,0,false,true,true);
}
