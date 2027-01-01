// SPDX-License-Identifier: EUPL-1.2
#include "strato/gpu_target.hpp"
#include "strato/precision_audit.hpp"
#include <memory>
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
#include "strato/hip_matrix.hpp"
#include "strato/host_spill.hpp"
#endif
#if defined(__linux__)
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <map>
#endif
#include <bit>
#include <charconv>
#include <cstdlib>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string_view>
#include <sstream>
#include <utility>
namespace {
constexpr std::size_t budget=1024ull*1024*1024;
std::uint32_t word(std::istream& in){
    std::array<unsigned char,4> b{};
    if(!in.read(reinterpret_cast<char*>(b.data()),4))throw std::runtime_error("truncated stream");
    return static_cast<std::uint32_t>(b[0])|(static_cast<std::uint32_t>(b[1])<<8)|
        (static_cast<std::uint32_t>(b[2])<<16)|(static_cast<std::uint32_t>(b[3])<<24);
}
std::vector<float> tensor(std::istream& in,std::size_t n,std::size_t& remaining){
    const auto bytes=strato::checked_product(n,sizeof(float));
    if(bytes>remaining)throw std::length_error("reference weight budget exceeded");
    remaining-=bytes;
    std::vector<float> out(n);
    if constexpr(std::endian::native==std::endian::little){
        if(!in.read(reinterpret_cast<char*>(out.data()),static_cast<std::streamsize>(bytes)))throw std::runtime_error("truncated weights");
    }else{for(auto& x:out)x=std::bit_cast<float>(word(in));}
    return out;
}
strato::PackedMatrix packed_tensor(std::istream& in,std::size_t rows,std::size_t cols,std::size_t& remaining,strato::PackedKernel kernel=strato::PackedKernel::scalar){
    const auto type=word(in);
    const auto bytes=strato::PackedMatrix::required_bytes(rows,cols,type);
    if(bytes>remaining)throw std::length_error("packed reference weight budget exceeded");
    remaining-=bytes;
    std::vector<std::uint8_t> data(bytes);
    if(!in.read(reinterpret_cast<char*>(data.data()),static_cast<std::streamsize>(bytes)))throw std::runtime_error("truncated packed weights");
    return strato::PackedMatrix(rows,cols,type,std::move(data),kernel);
}
#if defined(__linux__)
// Only the parent opens the private, digest-verified snapshot. Matrix views
// alias one read-only mapping. No untrusted file path enters the index.
class MappedWeights {
    std::shared_ptr<const std::uint8_t> base_;
    std::size_t length_;
    std::map<std::size_t,std::size_t> spans_;
    static std::uint64_t wide(std::istream& in){
        const std::uint64_t low=word(in);
        return low|(std::uint64_t{word(in)}<<32);
    }
public:
    MappedWeights(int fd,std::size_t capacity){
        struct stat st{};
        if(::fstat(fd,&st)!=0||!S_ISREG(st.st_mode)||st.st_uid!=::geteuid()||
           (st.st_mode&0777)!=0400||st.st_nlink!=1||st.st_size<24||
           static_cast<std::uintmax_t>(st.st_size)>capacity+128*1024*1024||
           (::fcntl(fd,F_GETFL)&O_ACCMODE)!=O_RDONLY)
            throw std::invalid_argument("invalid mapped snapshot");
        length_=static_cast<std::size_t>(st.st_size);
        void* ptr=::mmap(nullptr,length_,PROT_READ,MAP_PRIVATE,fd,0);
        ::close(fd);
        if(ptr==MAP_FAILED)throw std::runtime_error("cannot map weights");
        base_=std::shared_ptr<const std::uint8_t>(static_cast<const std::uint8_t*>(ptr),
            [size=length_](const std::uint8_t* data){::munmap(const_cast<std::uint8_t*>(data),size);});
        if(strato::ggml_word(base_.get())!=0x46554747u)
            throw std::invalid_argument("mapped GGUF expected");
    }
    strato::PackedMatrix matrix(std::istream& in,std::size_t rows,std::size_t cols,
                                std::size_t& remaining,strato::PackedKernel kernel){
        const auto type=word(in);
        const auto start=wide(in),length=wide(in);
        const auto bytes=strato::PackedMatrix::required_bytes(rows,cols,type);
        if(start<24||start>length_||length!=bytes||bytes>remaining||bytes>length_-start)
            throw std::length_error("mapped tensor outside snapshot or budget");
        const auto end=start+bytes;
        const auto next=spans_.lower_bound(start);
        if((next!=spans_.end()&&next->first<end)||(next!=spans_.begin()&&std::prev(next)->second>start))
            throw std::invalid_argument("overlapping mapped weights");
        spans_.emplace_hint(next,start,end);
        remaining-=bytes;
        return strato::PackedMatrix::view(rows,cols,type,
            std::shared_ptr<const std::uint8_t>(base_,base_.get()+start),bytes,kernel);
    }
};
#endif
std::vector<float> packed_norm(std::istream& in,std::size_t n,std::size_t& remaining){
    auto temp=remaining;
    const auto m=packed_tensor(in,1,n,temp);
    const auto bytes=strato::checked_product(n,sizeof(float));
    if(bytes>temp)throw std::length_error("packed norm decode budget exceeded");
    remaining-=bytes;
    return m.row(0);
}
std::size_t parse(std::string_view s){
    std::size_t n=0;const auto [end,ec]=std::from_chars(s.data(),s.data()+s.size(),n);
    if(ec!=std::errc{}||end!=s.data()+s.size())throw std::invalid_argument("invalid integer argument");
    return n;
}
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
std::size_t host_option(const char* key,std::size_t fallback){
#if defined(_MSC_VER)
    char storage[8]{};
    std::size_t length=0;
    if(getenv_s(&length,storage,sizeof(storage),key)!=0)throw std::invalid_argument("invalid CPU setting");
    const char* text=length?storage:nullptr;
#else
    const auto* text=std::getenv(key);
#endif
    return text?parse(text):fallback;
}
#endif
struct ExecutionBackend {
    bool packed=false,hip=false,vnni=false;
    std::size_t prefill_width=1;
    std::string_view plan="serial";
    std::size_t threads=1,index_bytes=0;
    strato::PackedKernel kernel=strato::PackedKernel::scalar;
    bool file_backed=false;
    std::size_t device_weights=0,device_workspace=0,device_budget=0;
    int device=-1,runtime=0,driver=0;
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
    std::size_t host_threads=1,key_stride=0,cpu_keys=0,host_projections=0,host_bytes=0;
    const strato::HipProjectionContext* gpu=nullptr;
    strato::HybridAttention* attention=nullptr;
    std::uint64_t before=0,launch_start=0;
    std::uint64_t wave_start=0;
    strato::HipCounters counters{};
    std::uint64_t grouped_start=0;
    double submit_start=0,wait_start=0;
    double upload_start=0,compute_return_start=0;
#endif
};
void backend_fields(const ExecutionBackend& backend){
    std::cout<<"\"backend\":\""<<(backend.hip?STRATO_GPU_NAME "-ggml-hybrid-reference":
        (backend.packed?"cpu-ggml-packed-reference":"cpu-fp32-reference"))<<"\",\"packed_kernel\":";
    if(backend.hip)std::cout<<"\"" STRATO_GPU_NAME "-" STRATO_GPU_ARCH "\"";
    else if(backend.packed)std::cout<<'"'<<strato::packed_kernel_name(backend.kernel)<<'"';
    else std::cout<<"null";
    std::cout<<",\"plan\":\""<<backend.plan<<"\",\"threads\":"<<backend.threads<<",\"index_bytes\":"<<backend.index_bytes;
    std::cout<<",\"prefill_width\":"<<backend.prefill_width<<",\"digit_vnni\":"<<(backend.vnni?"true":"false");
    std::cout<<",\"device_weight_payload_bytes\":"<<backend.device_weights
             <<",\"device_workspace_bytes\":"<<backend.device_workspace
             <<",\"device_budget_bytes\":"<<backend.device_budget;
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
    if(backend.gpu)std::cout<<",\"device_only_weight_payload_bytes\":"<<backend.gpu->device_only_weight_bytes()
        <<",\"gpu_cpu_threads\":"<<backend.host_threads
        <<",\"gpu_cpu_key_stride\":"<<backend.key_stride
        <<",\"gpu_cpu_keys\":"<<backend.cpu_keys
        <<",\"gpu_cpu_matrices\":"<<backend.host_projections
        <<",\"gpu_cpu_payload_bytes\":"<<backend.host_bytes;
#endif
    if(backend.hip)std::cout<<",\"" STRATO_GPU_NAME "_device\":"<<backend.device
        <<",\"" STRATO_GPU_NAME "_architecture\":\"" STRATO_GPU_ARCH "\",\"" STRATO_GPU_NAME "_runtime_version\":"<<backend.runtime
        <<",\"" STRATO_GPU_NAME "_driver_version\":"<<backend.driver;
}
void emit_result(const ExecutionBackend& backend,double load,double generate,
                 std::size_t weights,std::size_t cache,const std::vector<std::size_t>& result,bool resident,bool cancelled,double first,const strato::PlanStats& stats){
    std::cout<<'{';backend_fields(backend);
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
    if(backend.attention)std::cout<<",\"gpu_attention_threads\":"<<backend.attention->threads()
                             <<",\"gpu_attention_tiled\":"<<(backend.attention->tiled()?"true":"false")
                             <<",\"gpu_attention_prefill_seconds\":"<<backend.attention->prefill_seconds()
                             <<",\"gpu_attention_decode_seconds\":"<<backend.attention->decode_seconds();
    if(backend.gpu)std::cout<<",\"gpu_projections\":"<<(backend.gpu->completed()-backend.before)
                             <<",\"gpu_cpu_overlap\":"<<(backend.gpu->counters().cpu_overlap-backend.counters.cpu_overlap)
                             <<",\"gpu_cpu_overlap_decode\":"<<(backend.gpu->counters().cpu_overlap_decode-backend.counters.cpu_overlap_decode)
                             <<",\"gpu_launches\":"<<(backend.gpu->launches()-backend.launch_start)
                             <<",\"gpu_wave_launches\":"<<(backend.gpu->wave_launches()-backend.wave_start)
                             <<",\"gpu_mapped_input\":"<<backend.gpu->mapped_input()
                             <<",\"gpu_mapped_output\":"<<backend.gpu->mapped_output()
                             <<",\"gpu_lane8_launches\":"<<(backend.gpu->grouped_launches()-backend.grouped_start)
                             <<",\"gpu_fp32\":"<<(backend.gpu->counters().fp32-backend.counters.fp32)
                             <<",\"gpu_fast_used\":"<<(backend.gpu->counters().fast_used-backend.counters.fast_used)
                             <<",\"gpu_wide_used\":"<<(backend.gpu->counters().wide_used-backend.counters.wide_used)
                             <<",\"gpu_shared_used\":"<<(backend.gpu->counters().shared_used-backend.counters.shared_used)
                             <<",\"gpu_reuse_used\":"<<(backend.gpu->counters().reuse_used-backend.counters.reuse_used)
                             <<",\"gpu_quad_used\":"<<(backend.gpu->counters().quad_used-backend.counters.quad_used)
                             <<",\"gpu_stage_used\":"<<(backend.gpu->counters().stage_used-backend.counters.stage_used)
                             <<",\"gpu_stage_single\":"<<(backend.gpu->counters().stage_single-backend.counters.stage_single)
                             <<",\"gpu_oct_used\":"<<(backend.gpu->counters().oct_used-backend.counters.oct_used)
                             <<",\"gpu_stage_quad_used\":"<<(backend.gpu->counters().stage_quad_used-backend.counters.stage_quad_used)
                             <<",\"gpu_stage_wide_used\":"<<(backend.gpu->counters().stage_wide_used-backend.counters.stage_wide_used)
                             <<",\"gpu_int8_dot\":"<<(backend.gpu->counters().int8_dot-backend.counters.int8_dot)
                             <<",\"gpu_wmma\":"<<(backend.gpu->counters().wmma-backend.counters.wmma)
                             <<",\"gpu_checks\":"<<(backend.gpu->counters().checks-backend.counters.checks)
                             <<",\"gpu_rejected\":"<<(backend.gpu->counters().rejected-backend.counters.rejected)
                             <<",\"gpu_paired\":"<<(backend.gpu->counters().paired-backend.counters.paired)
                             <<",\"gpu_tile_width\":"<<backend.gpu->counters().tile_width
                             <<",\"gpu_tile_registers\":"<<backend.gpu->counters().tile_registers
                             <<",\"gpu_tile_blocks_per_cu\":"<<backend.gpu->counters().tile_blocks_per_cu
                             <<",\"gpu_tile_local_bytes\":"<<backend.gpu->counters().tile_local_bytes
                             <<",\"gpu_tile_tails\":"<<(backend.gpu->counters().tile_tails-backend.counters.tile_tails)
                             <<",\"gpu_tile_specialized\":"<<(backend.gpu->counters().tile_specialized-backend.counters.tile_specialized)
                             <<",\"gpu_tile_weight_bytes\":"<<(backend.gpu->counters().tile_weight_bytes-backend.counters.tile_weight_bytes)
                             <<",\"gpu_tile_input_values\":"<<(backend.gpu->counters().tile_input_values-backend.counters.tile_input_values)
                             <<",\"gpu_tile_graphs\":"<<(backend.gpu->counters().tile_graphs-backend.counters.tile_graphs)
                             <<",\"gpu_paired_prefill\":"<<(backend.gpu->counters().paired_prefill-backend.counters.paired_prefill)
                             <<",\"gpu_fused\":"<<(backend.gpu->counters().fused-backend.counters.fused)
                             <<",\"gpu_prefill_fused\":"<<(backend.gpu->counters().prefill_fused-backend.counters.prefill_fused)
                             <<",\"gpu_prefill_positions\":"<<(backend.gpu->counters().prefill_positions-backend.counters.prefill_positions)
                             <<",\"gpu_pipelined\":"<<(backend.gpu->counters().pipelined-backend.counters.pipelined)
                             <<",\"gpu_syncs\":"<<(backend.gpu->counters().syncs-backend.counters.syncs)
                             <<",\"gpu_graph_full\":"<<(backend.gpu->counters().graph_full-backend.counters.graph_full)
                             <<",\"gpu_graph_tail_full\":"<<(backend.gpu->counters().graph_tail_full-backend.counters.graph_tail_full)
                             <<",\"gpu_graph_direct\":"<<(backend.gpu->counters().graph_direct-backend.counters.graph_direct)
                             <<",\"gpu_graph_builds\":"<<(backend.gpu->counters().graph_builds-backend.counters.graph_builds)
                             <<",\"gpu_graph_capacity\":"<<backend.gpu->counters().graph_capacity
                             <<",\"gpu_graph_entries\":"<<backend.gpu->counters().graph_entries
                             <<",\"gpu_graph_runs\":"<<(backend.gpu->counters().graph_runs-backend.counters.graph_runs)
                             <<",\"gpu_graph_failures\":"<<(backend.gpu->counters().graph_failures-backend.counters.graph_failures)
                             <<",\"gpu_intervals\":"<<(backend.gpu->counters().intervals-backend.counters.intervals)
                             <<",\"gpu_event_seconds\":"<<(backend.gpu->counters().event_seconds-backend.counters.event_seconds)
                             <<",\"gpu_submit_seconds\":"<<(backend.gpu->submit_seconds()-backend.submit_start)
                             <<",\"gpu_wait_seconds\":"<<(backend.gpu->wait_seconds()-backend.wait_start)
                             <<",\"gpu_upload_seconds\":"<<(backend.gpu->upload_seconds()-backend.upload_start)
                             <<",\"gpu_compute_return_seconds\":"<<(backend.gpu->compute_return_seconds()-backend.compute_return_start);
#endif
    std::cout<<",\"screened_rows\":"<<stats.screened<<",\"refined_rows\":"<<stats.refined;
    std::cout<<",\"first_token_seconds\":"<<first<<",\"decode_seconds\":"<<generate-first
             <<",\"prefill_blocks\":"<<stats.prefill_blocks<<",\"decode_blocks\":"<<stats.decode_blocks
             <<",\"proposed\":"<<stats.proposed<<",\"accepted\":"<<stats.accepted
             <<",\"activation_proposed\":"<<stats.activation_proposed
             <<",\"activation_accepted\":"<<stats.activation_accepted
             <<",\"probe_rejections\":"<<stats.rejected_by_probe<<",\"pruned_heads\":"<<stats.pruned_heads
             <<",\"bridges\":"<<stats.bridges<<",\"bridge_accepts\":"<<stats.bridge_accepts;
    std::cout<<",\"load_and_generate_seconds\":"<<load+generate
             <<",\"load_seconds\":"<<load<<",\"prefill_and_generate_seconds\":"<<generate
             <<",\"weight_payload_bytes\":"<<weights<<",\"kv_payload_bytes\":"<<cache
             <<",\"resident\":"<<(resident?"true":"false")<<",\"cancelled\":"<<(cancelled?"true":"false")<<",\"tokens\":[";
    for(std::size_t i=0;i<result.size();++i){if(i)std::cout<<',';std::cout<<result[i];}
    std::cout<<"]}\n"<<std::flush;
}
using Clock=std::chrono::steady_clock;
template<class Decoder>
void execute(Decoder& decoder,const strato::DecoderShape& s,bool worker,ExecutionBackend backend,
             std::size_t weights,std::size_t cache,
             std::size_t eos,const std::vector<std::size_t>& prompt,std::size_t count,
             Clock::time_point begin){
    std::unique_ptr<strato::PackedPlan> plan;
    const bool digit=backend.plan=="digit8"||backend.plan=="digit16"||backend.plan=="digit16-draft"||backend.plan=="digit16-activation";
    if(backend.plan!="serial")plan=std::make_unique<strato::PackedPlan>(
        backend.threads,digit,backend.prefill_width>=64,backend.prefill_width>=64?backend.prefill_width:64);
    if constexpr(std::is_same_v<Decoder,strato::PackedDecoder>){
        if(digit)
            plan->compile(decoder,s.qwen_dim?4*budget:budget-cache-weights,backend.plan!="digit8",backend.kernel==strato::PackedKernel::avx2);
        if(backend.plan=="layered")plan->build_index(decoder,budget-cache-weights,backend.kernel==strato::PackedKernel::avx2);
    }
    if(plan){
        backend.index_bytes=plan->index_bytes();
        backend.prefill_width=plan->prefill_width();
        backend.vnni=plan->uses_vnni();
    }
    const auto load=std::chrono::duration<double>(Clock::now()-begin).count();
    auto request=[&](const std::vector<std::size_t>& ids,std::size_t n,bool resident,bool streaming=false){
        const auto start=Clock::now();
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
        if(backend.gpu){
            if(backend.attention)backend.attention->clear_times();
            backend.before=backend.gpu->completed();
            backend.launch_start=backend.gpu->launches();
            backend.wave_start=backend.gpu->wave_launches();
            backend.counters=backend.gpu->counters();
            backend.grouped_start=backend.gpu->grouped_launches();
            backend.submit_start=backend.gpu->submit_seconds();
            backend.wait_start=backend.gpu->wait_seconds();
            backend.upload_start=backend.gpu->upload_seconds();
            backend.compute_return_start=backend.gpu->compute_return_seconds();
        }
#endif
        bool cancelled=false;
        double first=0;
        bool seen=false;
        strato::PlanStats stats;
        auto on_token=[&](std::size_t id){
            if(!seen){
                first=std::chrono::duration<double>(Clock::now()-start).count();
                seen=true;
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
                // A short last prompt tile can also be one position wide.
                if(backend.gpu)backend.counters.cpu_overlap_decode=backend.gpu->counters().cpu_overlap_decode;
#endif
            }
            if(!streaming)return true;
            std::cout<<"{\"token\":"<<id<<"}\n"<<std::flush;
            // Each token consumes exactly one credit. Invalid/truncated credits are
            // fatal, not recoverable request lines. Never compute ahead of the receiver.
            std::string credit;char ch{};
            while(std::cin.get(ch)&&ch!='\n'){
                if(credit.size()>=6)throw std::runtime_error("invalid stream credit");
                credit.push_back(ch);
            }
            if(!std::cin|| (credit!="next"&&credit!="cancel"))throw std::runtime_error("invalid stream credit");
            cancelled=credit=="cancel";
            return !cancelled;
        };
        std::vector<std::size_t> result;
        if constexpr(std::is_same_v<Decoder,strato::PackedDecoder>){
            if(plan)result=plan->generate(decoder,ids,n,eos,(backend.plan=="draft"||backend.plan=="layered"||backend.plan=="digit16-draft"||backend.plan=="digit16-activation")&&!streaming,stats,on_token,
                backend.plan=="digit16-activation"&&!streaming);
            else result=decoder.generate(ids,n,eos,on_token);
        }else result=decoder.generate(ids,n,eos,on_token);
        if(!plan){
            stats.prefill_blocks=ids.size();
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
            if(backend.hip)stats.prefill_blocks=(ids.size()+strato::HipPackedMatrix::tile-1)/strato::HipPackedMatrix::tile;
#endif
            stats.decode_blocks=result.empty()?0:result.size()-1;
        }
        const auto seconds=std::chrono::duration<double>(Clock::now()-start).count();
        decoder.reset(); // No session/prefix cache survives a request.
        emit_result(backend,resident?0.0:load,seconds,weights,cache,result,resident,cancelled,first,stats);
    };
    if(!worker){request(prompt,count,false);return;}
    const bool branches=backend.plan=="digit16"||backend.plan=="digit16-draft";
    std::cout<<"{\"protocol\":\"STRWORK1\",\"ready\":true,\"context\":"<<s.context
             <<",\"streaming\":true,\"vocab\":"<<s.vocab<<",\"load_seconds\":"<<load
             <<",\"weight_payload_bytes\":"<<weights<<",\"kv_payload_bytes\":"<<cache<<',';
    std::cout<<"\"branches\":"<<(branches?"true":"false")<<',';
    if(backend.packed&&!backend.hip)std::cout<<"\"row_team_limit\":"<<strato::row_team_limit()<<',';
    if(backend.file_backed)std::cout<<"\"file_backed\":true,";
    backend_fields(backend);std::cout<<"}\n"<<std::flush;
    // One bounded ASCII request per line: NEW_TOKENS PROMPT_ID ... .
    // Oversized/unterminated frames are fatal; semantic errors are isolated.
    std::string line;
    char c{};
    while(std::cin.get(c)){
        if(c!='\n'){
            if(line.size()>=65536)throw std::length_error("worker frame too large");
            line.push_back(c);continue;
        }
        bool streaming=false,started=false;
        try{
            std::istringstream fields(line);
            std::string field;
            if(!(fields>>field))throw std::invalid_argument("empty request");
            if(field=="fork"||field=="separate"){
                if constexpr(std::is_same_v<Decoder,strato::PackedDecoder>){
                    if(!branches||!plan)throw std::invalid_argument("unsupported plan");
                    const bool share=field=="fork";
                    auto number=[&](){
                        if(!(fields>>field))throw std::invalid_argument("incomplete group");
                        return parse(field);
                    };
                    const auto limit=number(),size=number();
                    if(!limit||limit>256||limit>=s.context||!size||size>16||limit*size>1024)
                        throw std::length_error("branch limits");
                    std::vector<std::vector<std::size_t>> prompts(size);
                    for(auto& ids:prompts){
                        const auto length=number();
                        if(!length||length>s.context-limit)throw std::length_error("branch context");
                        for(std::size_t j=0;j<length;++j)ids.push_back(number());
                    }
                    if(fields>>field)throw std::invalid_argument("trailing branch fields");
                    const auto start=Clock::now();
                    const auto rows=plan->branches(decoder,prompts,limit,eos,backend.plan=="digit16-draft",share);
                    const auto elapsed=std::chrono::duration<double>(Clock::now()-start).count();
                    std::ostringstream result;
                    result<<"{\"seconds\":"<<elapsed<<",\"branches\":[";
                    for(std::size_t j=0;j<size;++j){
                        const auto& row=rows[j];
                        if(j)result<<',';
                        result<<"{\"reused\":"<<row.reused<<",\"prefill_blocks\":"<<row.stats.prefill_blocks
                              <<",\"decode_blocks\":"<<row.stats.decode_blocks<<",\"accepted\":"<<row.stats.accepted
                              <<",\"tokens\":[";
                        for(std::size_t i=0;i<row.tokens.size();++i)result<<(i?",":"")<<row.tokens[i];
                        result<<"]}";
                    }
                    std::cout<<result.str()<<"]}\n"<<std::flush;
                    line.clear();
                    continue;
                }else throw std::invalid_argument("unsupported decoder");
            }
            streaming=field=="stream";
            if(streaming&&!(fields>>field))throw std::invalid_argument("missing stream budget");
            const auto n=parse(field);
            if(!n||n>(streaming?1024u:256u)||n>=s.context)throw std::length_error("worker generation limit");
            std::vector<std::size_t> ids;
            while(fields>>field){
                if(ids.size()>=s.context-n)throw std::length_error("worker context limit");
                const auto id=parse(field);
                if(id>=s.vocab)throw std::out_of_range("worker token outside vocabulary");
                ids.push_back(id);
            }
            if(ids.empty())throw std::invalid_argument("empty prompt");
            started=true;request(ids,n,true,streaming);
        }catch(const std::exception&){
            decoder.reset();
            if(streaming||(backend.hip&&started))throw; // never reuse a failed accelerator or uncertain stream
            std::cout<<"{\"error\":\"invalid or failed worker request\"}\n"<<std::flush;
        }
        line.clear();
    }
    if(!line.empty()||!std::cin.eof())throw std::runtime_error("incomplete worker frame");
}

template<class Matrix,class Load>
strato::DecoderWeightsT<Matrix> load_packed(std::istream& in,const strato::DecoderShape& s,
                                          bool tied,std::size_t& left,Load matrix){
    const auto kv=s.kv_heads*s.head_dim();
    strato::DecoderWeightsT<Matrix> w;
    w.embedding=matrix(s.vocab,s.hidden);w.final_norm=packed_norm(in,s.hidden,left);
    if(!tied)w.output=matrix(s.vocab,s.hidden);
    for(std::size_t i=0;i<s.layers;++i){
        w.layers.push_back({packed_norm(in,s.hidden,left),matrix(s.heads*s.head_dim(),s.hidden),
            matrix(kv,s.hidden,i+1),matrix(kv,s.hidden),matrix(s.hidden,s.heads*s.head_dim()),
            packed_norm(in,s.hidden,left),matrix(s.ff,s.hidden),matrix(s.ff,s.hidden),
            matrix(s.hidden,s.ff)});
        if(s.qwen_dim){
            w.layers.back().q_norm=packed_norm(in,s.qwen_dim,left);
            w.layers.back().k_norm=packed_norm(in,s.qwen_dim,left);
        }
    }
    if(in.peek()!=std::char_traits<char>::eof())throw std::invalid_argument("unexpected trailing data");
    return w;
}
}
int main(int argc,char** argv){
    try{
        if(argc==2&&std::string_view(argv[1])=="--packed-kernels"){
            std::cout<<"{\"scalar\":true,\"avx2\":"<<(strato::packed_kernel_supported(strato::PackedKernel::avx2)?"true":"false")<<",\"" STRATO_GPU_NAME "_compiled\":"
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
                     <<"true"
#else
                     <<"false"
#endif
                     <<"}\n";
            return 0;
        }
        if(argc<3){std::cerr<<"Usage: strato-decode REFERENCE.bin NEW_TOKENS|--worker|--audit-digits [--eos=ID] [--packed-kernel=scalar|avx2|" STRATO_GPU_NAME "] [--plan=serial|block|draft|layered|digit8|digit16|digit16-draft|digit16-activation] [--threads=N] [--prefill-width=4|64|256] [--" STRATO_GPU_NAME "-device=N --" STRATO_GPU_NAME "-budget-mib=N] [PROMPT_TOKEN ...]\n";return 2;}
        // An inherited Linux pipe keeps model bytes separate from worker commands.
        std::string source(argv[1]);
        bool piped=false;
#if defined(__linux__)
        int inherited=-1;
        if(std::string_view(source).starts_with("--packed-fd=")){
            const auto fd=parse(std::string_view(source).substr(12));
            if(fd<3||fd>1048575||std::string_view(argv[2])!="--worker")
                throw std::invalid_argument("invalid packed descriptor");
            source="/proc/self/fd/"+std::to_string(fd);
            if(!std::filesystem::is_fifo(source))throw std::invalid_argument("expected packed pipe");
            inherited=static_cast<int>(fd);
            piped=true;
        }
#endif
        if(!piped&&!std::filesystem::is_regular_file(source))throw std::invalid_argument("invalid reference file");
        std::ifstream in(source,std::ios::binary);
#if defined(__linux__)
        if(piped)::close(inherited);
#endif
        std::array<char,8> magic{};
        if(!in.read(magic.data(),8))throw std::invalid_argument("invalid reference magic");
        const bool indexed=magic==std::array<char,8>{'S','T','R','I','D','X','3','\0'}||
                           magic==std::array<char,8>{'S','T','R','I','D','X','2','\0'};
        if(indexed){
            if(!piped)throw std::invalid_argument("index requires private pipe");
            magic[3]='D';magic[4]='E';magic[5]='C';
        }
        const bool qwen=magic==std::array<char,8>{'S','T','R','D','E','C','3','\0'};
        const bool packed=qwen||magic==std::array<char,8>{'S','T','R','D','E','C','2','\0'};
        if(!packed&&magic!=std::array<char,8>{'S','T','R','D','E','C','1','\0'})throw std::invalid_argument("invalid reference magic");
        strato::DecoderShape s{word(in),word(in),word(in),word(in),word(in),word(in),word(in)};
        s.theta=std::bit_cast<float>(word(in));s.epsilon=std::bit_cast<float>(word(in));s.interleaved_rope=true;
        const auto tied=word(in);
        if(piped&&!packed)throw std::invalid_argument("expected packed model");
        std::size_t capacity=budget;
        if(qwen){
            s.interleaved_rope=false;
            s.qwen_dim=word(in);
            if(s.qwen_dim!=128||s.kv_heads!=8)throw std::invalid_argument("unsupported Qwen3 attention");
            const auto match=[&](std::size_t h,std::size_t heads,std::size_t layers,std::size_t ff){
                return s.hidden==h&&s.heads==heads&&s.layers==layers&&s.ff==ff;
            };
            if(match(2560,32,36,9728))capacity=3*budget;
            else if(sizeof(std::size_t)<8||s.vocab!=151936||tied)throw std::invalid_argument("invalid large Qwen3 head");
            else if(match(4096,32,36,12288))capacity=6*budget;
            else if(match(5120,40,40,17408))capacity=10*budget;
            else if(match(5120,64,64,25600))capacity=22*budget;
            else throw std::invalid_argument("unsupported Qwen3 layout");
        }
        if(!piped&&std::filesystem::file_size(source)>capacity+52+4*(3+256*11))
            throw std::invalid_argument("invalid reference size");
        if(tied>1||!s.vocab||s.vocab>1000000||!s.hidden||s.hidden>32768||!s.heads||s.heads>256||
            !s.kv_heads||s.heads%s.kv_heads||s.hidden%s.heads||(s.hidden/s.heads)%2||
            !s.ff||s.ff>131072||!s.layers||s.layers>256||!s.context||s.context>32768)throw std::invalid_argument("invalid reference shape");
        const bool worker=std::string_view(argv[2])=="--worker";
        if(worker&&s.context>4096)throw std::invalid_argument("worker context limit");
        const bool audit=std::string_view(argv[2])=="--audit-digits";
        const auto n=(worker||audit)?std::size_t{0}:parse(argv[2]);
        std::vector<std::size_t> prompt;
        std::size_t eos=std::numeric_limits<std::size_t>::max();
        int first=3;
        auto kernel=strato::PackedKernel::scalar;
        std::string_view plan="serial";
        std::size_t threads=1;
        bool plan_set=false,threads_set=false;
        std::size_t prefill_override=0;
        bool eos_set=false,kernel_set=false,hip=false;
        std::size_t hip_device=std::numeric_limits<std::size_t>::max(),hip_budget_mib=0;
        bool hip_device_set=false,hip_budget_set=false;
        int mapped_fd=-1;
        while(first<argc&&std::string_view(argv[first]).starts_with("--")){
            const std::string_view option(argv[first++]);
            if(option.starts_with("--mapped-gguf-fd=")&&mapped_fd<0&&indexed){
                const auto fd=parse(option.substr(option.find('=')+1));
                if(fd<3||fd>1048575)throw std::invalid_argument("invalid mapped descriptor");
                mapped_fd=static_cast<int>(fd);
            }else if(option.starts_with("--eos=")&&!eos_set){
                eos_set=true;eos=parse(option.substr(6));
                if(eos>=s.vocab)throw std::invalid_argument("EOS outside vocabulary");
            }else if(option.starts_with("--packed-kernel=")&&!kernel_set&&packed){
                kernel_set=true;
                const auto k=option.substr(16);
                if(k=="avx2")kernel=strato::PackedKernel::avx2;
                else if(k==STRATO_GPU_NAME)hip=true;
                else if(k!="scalar")throw std::invalid_argument("unknown packed kernel");
                if(!strato::packed_kernel_supported(kernel))throw std::invalid_argument("unsupported packed kernel");
            }else if(option.starts_with("--plan=")&&!plan_set&&packed){
                plan_set=true;plan=option.substr(7);
                if(plan!="serial"&&plan!="draft"&&plan!="block"&&plan!="layered"&&plan!="digit8"&&plan!="digit16"&&plan!="digit16-draft"&&plan!="digit16-activation")throw std::invalid_argument("invalid CPU plan");
            }else if(option.starts_with("--prefill-width=")&&!prefill_override){
                prefill_override=parse(option.substr(16));
                if(prefill_override!=4&&prefill_override!=64&&prefill_override!=256)
                    throw std::invalid_argument("invalid prefill width");
            }else if(option.starts_with("--threads=")&&!threads_set&&packed){
                threads_set=true;threads=parse(option.substr(10));
                if(!threads||threads>strato::row_team_limit())throw std::invalid_argument("invalid thread count");
            }else if(option.starts_with("--" STRATO_GPU_NAME "-device=")&&!hip_device_set){
                hip_device_set=true;hip_device=parse(option.substr(option.find('=')+1));
            }else if(option.starts_with("--" STRATO_GPU_NAME "-budget-mib=")&&!hip_budget_set){
                hip_budget_set=true;hip_budget_mib=parse(option.substr(option.find('=')+1));
            }else throw std::invalid_argument("invalid, duplicate or incompatible decoder option");
        }
        const bool large_block=qwen&&s.hidden>2560&&plan=="block"&&!hip&&kernel==strato::PackedKernel::avx2;
        if(prefill_override&&!large_block)
            throw std::invalid_argument("prefill override requires large Qwen3 AVX2 block plan");
        if(indexed&&(mapped_fd<0||hip||plan!="block"||!worker))
            throw std::invalid_argument("index requires mapped block worker");
        if(qwen&&s.hidden>2560&&plan=="digit16")throw std::invalid_argument("large Qwen requires bounded block or serial plan");
        if(qwen&&(audit||(plan!="serial"&&plan!="block"&&plan!="digit16")))throw std::invalid_argument("Unsupported Qwen3 execution plan");
        if((hip&&(plan_set||threads_set))||(plan=="serial"&&threads!=1))
            throw std::invalid_argument("plan incompatible with backend or thread count");
        if(hip){
#if !defined(STRATO_HAS_HIP) && !defined(STRATO_HAS_CUDA)
            throw std::invalid_argument("HIP not compiled; build the separate opt-in decoder");
#endif
            if(!hip_device_set||hip_device>255||!hip_budget_set||!hip_budget_mib||hip_budget_mib>1048576)
                throw std::invalid_argument("GPU requires explicit device 0..255 and budget 1..1048576 MiB");
        }else if(hip_device_set||hip_budget_set)throw std::invalid_argument("GPU options require a matching kernel");
        for(int i=first;i<argc;++i)prompt.push_back(parse(argv[i]));
        if(audit){
            if(!packed||hip||plan_set||threads_set||eos_set||!prompt.empty())
                throw std::invalid_argument("audit requires packed CPU and IDs on stdin only");
            std::string line;
            char ch;
            while(std::cin.get(ch)){
                if(line.size()>=65536)throw std::length_error("score input");
                line.push_back(ch);
            }
            if(!std::cin.eof())throw std::runtime_error("score input failure");
            std::istringstream input(line);
            for(std::string value;input>>value;){
                if(prompt.size()>=4096||prompt.size()>=s.context)throw std::length_error("score length");
                prompt.push_back(parse(value));
            }
            if(prompt.size()<2)throw std::length_error("score needs two or more IDs");
        }else if(worker){
            if(!prompt.empty())throw std::invalid_argument("worker takes no command-line prompt");
        }else{
            if(prompt.empty())throw std::invalid_argument("empty prompt");
            if(prompt.size()>s.context||n>s.context-prompt.size())throw std::length_error("context exhausted");
        }
        const auto kv=s.kv_heads*s.head_dim();
        const auto cache=strato::checked_product(strato::checked_product(strato::checked_product(s.context,kv),s.layers),2*sizeof(float));

        if(cache>capacity)throw std::length_error("reference cache budget exceeded");
        std::size_t left=capacity-cache;
        const auto begin=Clock::now();
        ExecutionBackend backend;backend.packed=packed;backend.kernel=kernel;backend.hip=hip;
        backend.plan=plan;backend.threads=threads;
        // Only known large Qwen shapes have the workspace allowance for 256.
        // On mapped models this avoids traversing gigabytes of weights four times.
        if(indexed||large_block)
            backend.prefill_width=prefill_override?prefill_override:((indexed&&large_block)?256:64);
        if(packed){
#if defined(STRATO_HAS_HIP) || defined(STRATO_HAS_CUDA)
            if(hip){
                auto context=std::make_shared<strato::HipProjectionContext>(static_cast<int>(hip_device),
                    strato::checked_product(hip_budget_mib,std::size_t{1024*1024}),std::max(s.hidden,s.ff),
                    std::max({s.vocab,s.hidden,s.ff}),true);
                // K is the only explicit placement override. Zero means
                // ordinary budget placement. Layer numbers start at one.
                backend.key_stride=host_option("STRATO_GPU_CPU_K_STRIDE",0);
                backend.host_threads=host_option("STRATO_GPU_CPU_THREADS",1);
                if(backend.key_stride>64||(!qwen&&backend.key_stride))
                    throw std::invalid_argument("invalid CPU key projection stride");
                strato::HostSpill pool(backend.host_threads);
                bool embedding=true;
                const auto host_kernel=qwen&&strato::packed_kernel_supported(strato::PackedKernel::avx2)?
                    strato::PackedKernel::avx2:strato::PackedKernel::scalar;
                auto w=load_packed<strato::HipPackedMatrix>(in,s,tied!=0,left,[&](std::size_t rows,std::size_t cols,std::size_t key_layer=0){
                    auto host=packed_tensor(in,rows,cols,left,host_kernel);
                    const bool lookup=embedding;
                    embedding=false;
                    // Keep the host lookup table and overflow tensors on CPU for Qwen.
                    const auto room=context->budget_bytes()-context->workspace_bytes()-context->device_weight_bytes();
                    const bool key_on_cpu=key_layer&&backend.key_stride&&(key_layer-1)%backend.key_stride==0;
                    if(qwen&&((lookup&&!tied)||host.storage_bytes()>room||key_on_cpu)){
                        if(!lookup||tied){
                            ++backend.host_projections;
                            backend.host_bytes+=host.storage_bytes();
                            if(key_layer)++backend.cpu_keys;
                        }
                        return strato::HipPackedMatrix(std::move(host));
                    }
                    using Role=strato::HipPackedMatrix::Role;
                    return strato::HipPackedMatrix(std::move(host),context,lookup?Role::lookup:Role::projection);
                });
                in.close();
                if(!context->device_weight_bytes())throw std::length_error("no GPU tensors fit");
                backend.gpu=context.get();
                backend.device_weights=context->device_weight_bytes();backend.device_workspace=context->workspace_bytes();
                backend.device_budget=context->budget_bytes();backend.device=context->device().ordinal;
                backend.runtime=context->device().runtime_version;backend.driver=context->device().driver_version;
#if defined(STRATO_HAS_HIP)
#if defined(_MSC_VER)
                char value[2]{};
                std::size_t length=0;
                if(getenv_s(&length,value,sizeof(value),"STRATO_HIP_ATTENTION_THREADS")!=0)
                    throw std::invalid_argument("invalid HIP attention thread count");
                const char* raw=length?value:nullptr;
#else
                const auto* raw=std::getenv("STRATO_HIP_ATTENTION_THREADS");
#endif
                const auto helpers=raw?parse(raw):std::size_t{1};
                if(helpers>8)throw std::invalid_argument("HIP attention expects 0..8 threads");
                strato::HybridAttention attention(helpers);
                backend.attention=&attention;
#endif
                strato::BasicDecoder<strato::HipPackedMatrix> decoder(s,std::move(w),capacity,backend.attention);
                execute(decoder,s,worker,backend,capacity-cache-left,cache,eos,prompt,n,begin);
                return 0;
            }
#endif
#if defined(__linux__)
            std::unique_ptr<MappedWeights> mapped;
            if(indexed){
                mapped=std::make_unique<MappedWeights>(mapped_fd,capacity);
                backend.file_backed=true;
            }
#endif
            auto w=load_packed<strato::PackedMatrix>(in,s,tied!=0,left,[&](std::size_t rows,std::size_t cols,std::size_t=0){
#if defined(__linux__)
                if(mapped)return mapped->matrix(in,rows,cols,left,kernel);
#endif
                return packed_tensor(in,rows,cols,left,kernel);
            });
            in.close();
            strato::PackedDecoder decoder(s,std::move(w),capacity);
            if(audit){
                strato::audit_digits(decoder,s,prompt,left,kernel==strato::PackedKernel::avx2,std::cout);
                return 0;
            }
            execute(decoder,s,worker,backend,capacity-cache-left,cache,eos,prompt,n,begin);
        }else{
        strato::DecoderWeights w;
        const auto emb=strato::checked_product(s.vocab,s.hidden);
        w.embedding=tensor(in,emb,left);w.final_norm=tensor(in,s.hidden,left);
        if(!tied)w.output=tensor(in,emb,left);
        for(std::size_t i=0;i<s.layers;++i){
            const auto hh=strato::checked_product(s.hidden,s.hidden),kh=strato::checked_product(kv,s.hidden),fh=strato::checked_product(s.ff,s.hidden);
            w.layers.push_back({tensor(in,s.hidden,left),tensor(in,hh,left),tensor(in,kh,left),
                tensor(in,kh,left),tensor(in,hh,left),tensor(in,s.hidden,left),tensor(in,fh,left),
                tensor(in,fh,left),tensor(in,fh,left)});
        }
        if(in.peek()!=std::char_traits<char>::eof())throw std::invalid_argument("unexpected trailing data");
        in.close();
        strato::ReferenceDecoder decoder(s,std::move(w),capacity);
        execute(decoder,s,worker,backend,capacity-cache-left,cache,eos,prompt,n,begin);
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
