// SPDX-License-Identifier: EUPL-1.2
#include "strato/abi.h"
#include "strato/simd.hpp"
#include <new>
struct strato_q4 {
    strato::Q4Matrix matrix;
    std::size_t rows,cols;
};
namespace {
bool valid_kernel(int32_t k) noexcept {return k>=STRATO_SCALAR && k<=STRATO_AUTO;}
strato_status exception_status() noexcept {
    try {throw;}
    catch(const std::invalid_argument&) {return STRATO_INVALID;}
    catch(const std::overflow_error&) {return STRATO_LIMIT;}
    catch(const std::length_error&) {return STRATO_LIMIT;}
    catch(const std::bad_alloc&) {return STRATO_LIMIT;}
    catch(...) {return STRATO_INTERNAL;}
}
}
extern "C" uint32_t strato_abi_version(void) {return STRATO_ABI_VERSION;}
extern "C" int32_t strato_kernel_supported(int32_t k) {
    return valid_kernel(k) && strato::kernel_supported(static_cast<strato::Kernel>(k));
}
extern "C" strato_status strato_q4_create(size_t rows,size_t cols,const float* weights,size_t count,
                                          size_t budget,strato_q4** out) {
    if(!out) return STRATO_INVALID;
    *out=nullptr;
    try {
        if(!rows || !cols || !weights || strato::checked_product(rows,cols)!=count ||
           count>static_cast<size_t>(PTRDIFF_MAX)/sizeof(float)) return STRATO_INVALID;
        const auto blocks=cols/32+(cols%32!=0);
        if(strato::checked_product(strato::checked_product(rows,blocks),sizeof(strato::Q4Block))>budget)
            return STRATO_LIMIT;
        *out=new strato_q4{strato::Q4Matrix(rows,cols,std::span<const float>(weights,count)),rows,cols};
        return STRATO_OK;
    } catch(...) {return exception_status();}
}
extern "C" strato_status strato_q4_matvec(const strato_q4* m,const float* x,size_t count,
                                          float* y,size_t output_count,int32_t k) {
    if(!m || !x || !y || count!=m->cols || output_count!=m->rows || !valid_kernel(k))
        return STRATO_INVALID;
    if(!strato_kernel_supported(k)) return STRATO_UNSUPPORTED;
    try {
        const auto result=strato::matvec(m->matrix,std::span<const float>(x,count),static_cast<strato::Kernel>(k));
        std::copy(result.begin(),result.end(),y);
        return STRATO_OK;
    } catch(...) {return exception_status();}
}
extern "C" void strato_q4_destroy(strato_q4* matrix) {delete matrix;}
