/* SPDX-License-Identifier: EUPL-1.2 */
#ifndef STRATO_ABI_H
#define STRATO_ABI_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define STRATO_ABI_VERSION 1u
typedef struct strato_q4 strato_q4;
typedef int32_t strato_status;
enum { STRATO_OK=0, STRATO_INVALID=1, STRATO_LIMIT=2, STRATO_UNSUPPORTED=3, STRATO_INTERNAL=4 };
enum { STRATO_SCALAR=0, STRATO_AVX2=1, STRATO_AVX512=2, STRATO_NEON=3, STRATO_AUTO=4 };
uint32_t strato_abi_version(void);
int32_t strato_kernel_supported(int32_t kernel);
/* All buffers must be valid for their declared length. Caller owns output.
 * On failure create sets *out=NULL; matvec does not modify output.
 * Budget bounds quantized weight payload, not allocator or input overhead.
 * Handle immutable after create; caller must synchronize destruction. */
strato_status strato_q4_create(size_t rows,size_t cols,const float* weights,size_t count,
                               size_t budget,strato_q4** out);
strato_status strato_q4_matvec(const strato_q4* matrix,const float* x,size_t count,
                               float* y,size_t output_count,int32_t kernel);
void strato_q4_destroy(strato_q4* matrix);
#ifdef __cplusplus
}
#endif
#endif
