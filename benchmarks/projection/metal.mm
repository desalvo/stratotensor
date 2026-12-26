// SPDX-License-Identifier: EUPL-1.2
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "panel.hpp"
#include <cstring>

int main(int argc,char** argv){
    @autoreleasepool {
        if(argc!=2) return 2;
        id<MTLDevice> device=MTLCreateSystemDefaultDevice();
        if(!device){
            std::cout<<"{\"api\":\"Metal\",\"status\":\"skipped\",\"reason\":\"no Metal device\"}\n";
            return 77;
        }
        // Compile the same reviewed kernel body used on Vulkan, with native casts.
        NSError* error=nil;
        NSString* body=[NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[1]]
                                               encoding:NSUTF8StringEncoding error:&error];
        if(!body) { NSLog(@"%@",error); return 1; }
        NSString* prefix=@
        "#include <metal_stdlib>\nusing namespace metal;\n"
        "#define LOW_HALF(a) float(as_type<half2>(a).x)\n"
        "#define HIGH_HALF(a) float(as_type<half2>(a).y)\n"
        "#define TO_FLOAT(a) as_type<float>(a)\n"
        "#define TO_UINT(a) as_type<uint>(a)\n"
        "kernel void project(device uint *buf [[buffer(0)]], uint index [[thread_position_in_grid]]) {\n";
        NSString* source=[[prefix stringByAppendingString:body] stringByAppendingString:@"\n}\n"];
        id<MTLLibrary> lib=[device newLibraryWithSource:source options:nil error:&error];
        if(!lib){ NSLog(@"%@",error); return 1; }
        id<MTLFunction> fn=[lib newFunctionWithName:@"project"];
        if(!fn) return 1;
        id<MTLComputePipelineState> pipeline=[device newComputePipelineStateWithFunction:fn error:&error];
        id<MTLCommandQueue> queue=[device newCommandQueue];
        if(!pipeline || !queue){ NSLog(@"%@",error); return 1; }
        std::cerr<<"Metal device: "<<device.name.UTF8String<<"\n";
        for(unsigned n : {1u,panel::tokens}){
            const auto original=panel::fixture(n);
            id<MTLBuffer> data=[device newBufferWithBytes:original.data() length:sizeof(original)
                                                  options:MTLResourceStorageModeShared];
            id<MTLCommandBuffer> command=[queue commandBuffer];
            id<MTLComputeCommandEncoder> encoder=[command computeCommandEncoder];
            if(!data || !encoder) return 1;
            [encoder setComputePipelineState:pipeline];
            [encoder setBuffer:data offset:0 atIndex:0];
            [encoder dispatchThreadgroups:MTLSizeMake((panel::rows*n+31)/32,1,1)
                    threadsPerThreadgroup:MTLSizeMake(32,1,1)];
            [encoder endEncoding];
            auto start=panel::Clock::now();
            [command commit];
            [command waitUntilCompleted];
            auto ms=panel::elapsed(start);
            if(command.status!=MTLCommandBufferStatusCompleted){ NSLog(@"%@",command.error); return 1; }
            panel::Buffer result;
            std::memcpy(result.data(),data.contents,sizeof(result));
            panel::verify(original,result,"Metal","default",ms);
        }
        return 0;
    }
}
