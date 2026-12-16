// SPDX-License-Identifier: EUPL-1.2
#include "strato/runtime.hpp"
#include <iostream>
using namespace strato;
void check(bool value) { if (!value) throw std::runtime_error("runtime test failed"); }
int main() {
    try {
        const auto devices = discover();
        check(!devices.empty() && devices[0].executable && devices[0].kind == DeviceKind::cpu);
        Scheduler s({{"cpu","CPU","uma",DeviceKind::cpu,true,{Operation::retrieval}},
                     {"gpu","GPU","uma",DeviceKind::gpu,true,{Operation::retrieval,Operation::generation}},
                     {"npu","NPU","uma",DeviceKind::npu,false,{Operation::retrieval}}},
                    {{"cpu",Operation::retrieval,5,0},{"gpu",Operation::retrieval,1,1},
                     {"gpu",Operation::generation,10,0},{"npu",Operation::retrieval,0,0}},{{"uma",100}});
        auto a=s.reserve({Operation::retrieval,60,true});
        check(a && a->selection.device=="gpu" && s.used("uma")==60);
        check(!s.reserve({Operation::generation,41,true}));
        auto b=s.reserve({Operation::generation,40,false});
        check(b && s.used("uma")==100);
        check(s.release(a->ticket) && !s.release(a->ticket) && s.used("uma")==40);
        check(s.release(b->ticket) && s.used("uma")==0);
        check(!s.reserve({Operation::training,1,true}));
        Scheduler cpu({{"cpu","CPU","host",DeviceKind::cpu,true,{Operation::retrieval}}},
                      {{"cpu",Operation::retrieval,2,0}},{{"host",10}});
        check(!cpu.reserve({Operation::retrieval,1,false}));
        check(cpu.reserve({Operation::retrieval,1,true}).has_value());
        Scheduler multi({{"gpu0","GPU0","uma",DeviceKind::gpu,true,{Operation::generation}},
                         {"gpu1","GPU1","uma",DeviceKind::gpu,true,{Operation::generation}},
                         {"gpu2","GPU2","vram",DeviceKind::gpu,true,{Operation::generation}},
                         {"npu0","NPU0","uma",DeviceKind::npu,true,{Operation::embedding}}},
                        {{"gpu0",Operation::generation,1,0},{"gpu1",Operation::generation,2,0},
                         {"gpu2",Operation::generation,3,0},{"npu0",Operation::embedding,1,0}},
                        {{"uma",100},{"vram",100}});
        check(!multi.reserve_group({Operation::generation,60,false},3));
        check(multi.used("uma")==0 && multi.used("vram")==0);
        auto group=multi.reserve_group({Operation::generation,60,false},2);
        check(group && group->size()==2 && (*group)[0].selection.device=="gpu0" &&
              (*group)[1].selection.device=="gpu2");
        check(multi.used("uma")==60 && multi.used("vram")==60);
        auto embed=multi.reserve({Operation::embedding,40,false});
        check(embed && embed->selection.device=="npu0" && multi.used("uma")==100);
        for(const auto& item:*group) check(multi.release(item.ticket));
        check(multi.release(embed->ticket) && multi.used("uma")==0 && multi.used("vram")==0);
        const std::vector<float> q{1,0}, other{0,1}, negative{-1,0};
        CosineIndex index(2);
        index.add(other); index.add(q); index.add(negative); index.add(q);
        const auto results=index.search(q,2);
        check(results.size()==2 && results[0].index==1 && results[1].index==3);
        check(index.search(q,0).empty());
        check(index.search(q,10).size()==4);
        std::cout << "Runtime checks passed\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
