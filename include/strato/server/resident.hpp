// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/server/linux_io.hpp"
#include <functional>
#include <optional>
namespace strato::server {
inline Json str(std::string_view s){return Json(std::string(s));}
inline Json boolean(bool x){return Json(x);}
inline void word32(std::string& o,std::size_t n){for(unsigned j=0;j<4;++j)o+=static_cast<char>((n>>(j*8))&255);}
struct GenerationRequest{
    std::string operation,payload,request_id;
    std::size_t count=0;
};
inline GenerationRequest generation_request(Json::Object o,bool stream){
    GenerationRequest r;
    if(stream){
        const auto i=o.find("request_id");
        if(i==o.end()||!hex_id(i->second.as<std::string>(),32))throw Invalid("request ID");
        r.request_id=i->second.as<std::string>();o.erase(i);
    }
    const Json j(std::move(o));if(j.as<Json::Object>().size()!=2)throw Invalid("generation fields");
    r.count=j.at("max_new_tokens").integer(256);if(!r.count)throw Invalid("generation count");
    if(j.as<Json::Object>().contains("prompt")){
        r.operation="encode";r.payload=j.at("prompt").as<std::string>();
        if(r.payload.empty()||r.payload.size()>16384)throw Invalid("prompt limit");
    }else{
        r.operation="chatml";const auto& a=j.at("messages").as<Json::Array>();
        if(a.size()<2||a.size()>32||a.size()%2)throw Invalid("chat count");
        r.payload="STRCHAT1";word32(r.payload,a.size());std::size_t total=22; // <|im_start|>assistant\n
        for(std::size_t i=0;i<a.size();++i){
            const auto& m=a[i];const std::string role=i==0?"system":i%2?"user":"assistant";
            if(m.as<Json::Object>().size()!=2||m.at("role").as<std::string>()!=role)throw Invalid("chat order");
            const auto& c=m.at("content").as<std::string>();
            if(c.empty()||c.find("<|im_start|>")!=std::string::npos||c.find("<|im_end|>")!=std::string::npos)throw Invalid("chat content");
            total+=12+role.size()+1+c.size()+10+1;
            if(total>16384)throw Invalid("rendered chat limit");
            r.payload+=static_cast<char>(i==0?0:i%2?1:2);word32(r.payload,c.size());r.payload+=c;
        }
    }return r;
}
inline std::string id_line(const std::vector<std::size_t>& ids){
    std::string s;for(auto id:ids){if(!s.empty())s+=' ';s+=std::to_string(id);}return s;
}
inline std::vector<std::size_t> parse_ids(std::string_view raw,std::size_t max,std::size_t vocab){
    std::vector<std::size_t> ids;
    while(!raw.empty()){
        const auto ws=raw.find_first_not_of(" \r\n\t");if(ws==std::string_view::npos)break;raw.remove_prefix(ws);
        const auto stop=raw.find_first_of(" \r\n\t");auto piece=raw.substr(0,stop);
        std::size_t x=0;auto [p,e]=std::from_chars(piece.data(),piece.data()+piece.size(),x);
        if(e!=std::errc{}||p!=piece.data()+piece.size()||x>=vocab||ids.size()>=max)throw Invalid("invalid token IDs");
        ids.push_back(x);raw.remove_prefix(piece.size());
    }if(ids.empty())throw Invalid("empty token sequence");return ids;
}
inline Json ids_json(const std::vector<std::size_t>& ids){Json::Array a;for(auto n:ids)a.push_back(number(n));return Json(std::move(a));}
struct ModelConfig{
    std::filesystem::path model,rust_bin,decoder;
    std::string sha,kernel="scalar",plan="serial";
    std::size_t threads=1;
    std::size_t context=128,timeout=120;
};
class Resident {
    PrivateDir tmp_;
    std::string model_,tokenizer_;
    std::size_t context_,timeout_,vocab_=0,weights_=0,kv_=0;
    std::optional<std::size_t> eos_;
    std::unique_ptr<Process> worker_;
    std::string kernel_,plan_;
    std::size_t threads_;
    void check_plan(const Json& j)const{
        if(j.at("plan").as<std::string>()!=plan_||j.at("threads").integer(8)!=threads_)
            throw Failure("decoder plan mismatch");
    }
    std::string tokenize(std::string_view op,std::string_view input,Deadline end){
        return run_tool({tokenizer_,model_,std::string(op)},input,std::min(end,Clock::now()+30s));
    }
    std::string decoded(const std::vector<std::size_t>& ids,Deadline end){
        auto raw=tokenize("decode",id_line(ids),end);
        if(raw.size()>131072)throw Failure("decoded output limit");
        return utf8_lossy(raw);
    }
    Json read(Deadline end){return parse_json(worker_->line(end));}
    bool at_eos(std::size_t id)const{return eos_&&*eos_==id;}
    Json result(Json j,const std::vector<std::size_t>& ids,std::size_t max,bool cancelled){
        const auto& a=j.at("tokens").as<Json::Array>();if(a.empty()||a.size()>max||(!ids.empty()&&a.size()!=ids.size()))throw Failure("terminal count");
        for(std::size_t i=0;i<a.size();++i){auto n=a[i].integer(vocab_-1);if(!ids.empty()&&n!=ids[i])throw Failure("terminal token mismatch");}
        if(j.at("resident").as<bool>()!=true||j.at("cancelled").as<bool>()!=cancelled||j.at("load_seconds").nonnegative()!=0||
           j.at("backend").as<std::string>()!="cpu-ggml-packed-reference"||j.at("packed_kernel").as<std::string>()!=kernel_||
           j.at("weight_payload_bytes").integer(max_model)!=weights_||j.at("kv_payload_bytes").integer(max_model)!=kv_||
           j.at("device_weight_payload_bytes").integer(0)!=0||j.at("device_workspace_bytes").integer(0)!=0||j.at("device_budget_bytes").integer(0)!=0)
            throw Failure("terminal backend mismatch");
        check_plan(j);
        (void)j.at("prefill_and_generate_seconds").nonnegative();(void)j.at("load_and_generate_seconds").nonnegative();
        if(!cancelled&&a.size()!=max&&!at_eos(a.back().integer(vocab_-1)))throw Failure("premature generation terminal");
        return j;
    }
public:
    explicit Resident(const ModelConfig& cfg):context_(cfg.context),timeout_(cfg.timeout),kernel_(cfg.kernel),plan_(cfg.plan),threads_(cfg.threads){
        if((plan_!="serial"&&plan_!="block"&&plan_!="draft"&&plan_!="layered"&&plan_!="digit8"&&plan_!="digit16"&&plan_!="digit16-draft"&&plan_!="digit16-activation")||
           !threads_||threads_>8||(plan_=="serial"&&threads_!=1))throw Invalid("CPU plan");
        if(context_<2||context_>4096||timeout_<1||timeout_>600||(kernel_!="scalar"&&kernel_!="avx2"))throw Invalid("model configuration");
        auto end=Clock::now()+std::chrono::seconds(timeout_);
        model_=tmp_.path("model.gguf").string();
        snapshot(cfg.model,model_,cfg.sha,end);
        tokenizer_=executable(cfg.rust_bin/"strato-tokenize");
        const auto exporter=executable(cfg.rust_bin/"strato-export-decoder");
        const auto decoder=executable(cfg.decoder);
        auto info=parse_json(tokenize("info","",end));
        if(!std::holds_alternative<std::nullptr_t>(info.at("eos").value))eos_=info.at("eos").integer(999999);
        const auto ref=tmp_.path("reference.bin");
        {
            Fd f(::open(ref.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600));
            Process exp({exporter,model_,std::to_string(context_),"--packed"},f.get());
            exp.close_input();exp.wait_success(end);
            struct stat st{};if(fstat(f.get(),&st)!=0||st.st_size<=0||static_cast<std::uint64_t>(st.st_size)>max_model+65536)throw Failure("reference size");
        }
        std::vector<std::string> command{decoder,ref.string(),"--worker","--packed-kernel="+kernel_,
                                         "--plan="+plan_,"--threads="+std::to_string(threads_)};
        if(eos_)command.push_back("--eos="+std::to_string(*eos_));
        worker_=std::make_unique<Process>(command);
        auto ready=read(end);
        if(ready.at("protocol").as<std::string>()!="STRWORK1"||!ready.at("ready").as<bool>()||!ready.at("streaming").as<bool>()||
           ready.at("context").integer(4096)!=context_||ready.at("backend").as<std::string>()!="cpu-ggml-packed-reference"||
           ready.at("packed_kernel").as<std::string>()!=kernel_||ready.at("device_weight_payload_bytes").integer(0)!=0||
           ready.at("device_workspace_bytes").integer(0)!=0||ready.at("device_budget_bytes").integer(0)!=0)
            throw Failure("worker handshake");
        check_plan(ready);
        vocab_=ready.at("vocab").integer(1000000);weights_=ready.at("weight_payload_bytes").integer(max_model);kv_=ready.at("kv_payload_bytes").integer(max_model);
        if(!vocab_||!weights_||!kv_||(eos_&&*eos_>=vocab_))throw Failure("worker shape");
        (void)ready.at("load_seconds").nonnegative();
        std::filesystem::remove(ref);
    }
    Deadline deadline()const{return Clock::now()+std::chrono::seconds(timeout_);}
    bool alive(){return worker_&&worker_->alive();}
    void disable(){if(worker_)worker_->terminate();}
    std::vector<std::size_t> prepare(const GenerationRequest& r,Deadline end){
        if(!alive())throw Failure("worker unavailable");
        if(r.count>=context_)throw Invalid("context limit");
        try{return parse_ids(tokenize(r.operation,r.payload,end),context_-r.count,vocab_);}
        catch(const ToolRejected&){throw Invalid("tokenizer refused prompt");}
    }
    Json generate(const GenerationRequest& r,const std::vector<std::size_t>& ids,Deadline end){
        try{
            worker_->send(std::to_string(r.count)+" "+id_line(ids)+"\n",end);
            auto j=result(read(end),{},r.count,false);
            std::vector<std::size_t> tokens;for(auto& t:j.at("tokens").as<Json::Array>())tokens.push_back(t.integer(vocab_-1));
            auto o=j.as<Json::Object>();o["prompt_format"]=str(r.operation=="chatml"?"smollm-chatml":"raw-text");o["prompt_tokens"]=number(ids.size());
            o["prompt_token_ids"]=ids_json(ids);o["text"]=str(decoded(tokens,end));o["finish_reason"]=str(at_eos(tokens.back())?"eos":"length");
            o["classification"]=str("unqualified-resident-reference");
            return Json(std::move(o));
        }catch(...){disable();throw Failure("generation failed; restart native service");}
    }
    Json stream(const GenerationRequest& r,const std::vector<std::size_t>& ids,Deadline end,
                const std::function<bool(const Json&)>& emit,const std::atomic<bool>& cancel){
        try{
            worker_->send("stream "+std::to_string(r.count)+" "+id_line(ids)+"\n",end);
            std::vector<std::size_t> tokens;std::size_t emitted=0;
            for(;;){
                auto event=read(end);if(event.as<Json::Object>().size()!=1||tokens.size()>=r.count)throw Failure("token frame");
                const auto id=event.at("token").integer(vocab_-1);tokens.push_back(id);
                bool cancelled=cancel.load();
                if(!cancelled){
                    Json record(Json::Object{{"type",str("token")},{"token_id",number(id)},{"generated_tokens",number(tokens.size())},{"text",str(decoded(tokens,end))}});
                    if(!cancel.load()&&emit(record))++emitted;else cancelled=true;
                    cancelled=cancelled||cancel.load();
                }
                worker_->send(cancelled?"cancel\n":"next\n",end);
                if(cancelled||tokens.size()==r.count||at_eos(id)){
                    auto terminal=result(read(end),tokens,r.count,cancelled);
                    return Json(Json::Object{{"type",str("done")},{"finish_reason",str(cancelled?"cancelled":at_eos(id)?"eos":"length")},
                        {"prompt_tokens",number(ids.size())},{"generated_tokens",number(emitted)},{"native_generated_tokens",number(tokens.size())},
                        {"seconds",terminal.at("prefill_and_generate_seconds")}});
                }
            }
        }catch(...){disable();throw Failure("stream failed; restart native service");}
    }
};
}
