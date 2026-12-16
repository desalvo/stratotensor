/* SPDX-License-Identifier: EUPL-1.2 */
#include "strato/abi.h"
#include <math.h>
#include <stdio.h>
#define CHECK(v) do { if(!(v)) {fprintf(stderr,"ABI failure at %d\n",__LINE__);return 1;} } while(0)
int main(void) {
    float w[66],x[33],reference[2],y[2];
    strato_q4* m=NULL;
    size_t i;
    CHECK(strato_abi_version()==STRATO_ABI_VERSION);
    for(i=0;i<66;++i) w[i]=(float)((int)(i%15)-7);
    for(i=0;i<33;++i) x[i]=(float)((int)(i%7)-3)/3.0f;
    CHECK(strato_q4_create(2,33,w,66,1,&m)==STRATO_LIMIT && m==NULL);
    CHECK(strato_q4_create(2,33,w,65,4096,&m)==STRATO_INVALID && m==NULL);
    CHECK(strato_q4_create(2,33,w,66,4096,&m)==STRATO_OK && m!=NULL);
    CHECK(strato_q4_matvec(m,x,33,reference,2,STRATO_SCALAR)==STRATO_OK);
    for(int32_t k=STRATO_SCALAR;k<=STRATO_AUTO;++k) {
        y[0]=y[1]=123.0f;
        strato_status status=strato_q4_matvec(m,x,33,y,2,k);
        if(strato_kernel_supported(k)) {
            CHECK(status==STRATO_OK);
            CHECK(fabsf(y[0]-reference[0])<1e-4f && fabsf(y[1]-reference[1])<1e-4f);
        } else CHECK(status==STRATO_UNSUPPORTED && y[0]==123.0f && y[1]==123.0f);
    }
    y[0]=123.0f;
    CHECK(strato_q4_matvec(m,x,32,y,2,STRATO_SCALAR)==STRATO_INVALID && y[0]==123.0f);
    CHECK(strato_q4_matvec(m,x,33,y,2,99)==STRATO_INVALID && y[0]==123.0f);
    strato_q4_destroy(m);
    strato_q4_destroy(NULL);
    return 0;
}
