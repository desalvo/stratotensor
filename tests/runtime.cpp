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
