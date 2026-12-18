// SPDX-License-Identifier: EUPL-1.2
// Native Linux loopback HTTP preview: no Python or Node in the inference
// service. Native Rust tokenizer/exporter and C++ resident worker are children.
#include "strato/server/resident.hpp"
#include <arpa/inet.h>
#include <iostream>
#include <mutex>
#include <netinet/in.h>
#include <thread>
namespace {
using namespace strato::server;
constexpr std::size_t max_body=131072,max_header=16384,max_reply=262144,max_stream=8u*1024u*1024u;
struct Request{
    std::string method,path,buffer;
    std::map<std::string,std::string,std::less<>> headers;
};
bool header_name(std::string_view s){
    return !s.empty()&&s.size()<=64&&s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")==std::string_view::npos;
}
std::string lower(std::string s){
    for(auto& c:s)if(c>='A'&&c<='Z')c=static_cast<char>(c-'A'+'a');
    return s;
}
std::string_view trim(std::string_view s){
    const auto first=s.find_first_not_of(" \t");if(first==std::string_view::npos)return {};
    return s.substr(first,s.find_last_not_of(" \t")-first+1);
}
std::size_t decimal(std::string_view s,std::size_t max){
    if(s.empty()||s.size()>10||s.find_first_not_of("0123456789")!=std::string_view::npos)throw Invalid("invalid number");
    std::size_t n=0;auto [p,e]=std::from_chars(s.data(),s.data()+s.size(),n);
    if(e!=std::errc{}||p!=s.data()+s.size()||n>max)throw Invalid("numeric limit");
    return n;
}
Request headers(int fd,Deadline end){
    Request r;std::string data;std::size_t boundary;
    while((boundary=data.find("\r\n\r\n"))==std::string::npos){
        if(data.size()>=max_header)throw Invalid("header limit");
        char b[4096];auto n=read_some(fd,b,sizeof b,end);if(!n)throw Failure("peer closed");
        data.append(b,n);
    }
    if(boundary>max_header)throw Invalid("header limit");
    r.buffer=data.substr(boundary+4);std::string_view h(data.data(),boundary);
    auto nl=h.find("\r\n");auto line=h.substr(0,nl);
    const auto a=line.find(' ');const auto b=a==std::string_view::npos?a:line.find(' ',a+1);
    if(a==std::string_view::npos||b==std::string_view::npos||line.size()>256||
       (line.substr(b+1)!="HTTP/1.1"&&line.substr(b+1)!="HTTP/1.0"))throw Invalid("invalid request line");
    r.method=std::string(line.substr(0,a));r.path=std::string(line.substr(a+1,b-a-1));
    if(r.method!="GET"&&r.method!="POST")throw Invalid("unsupported method");
    h=nl==std::string_view::npos?std::string_view{}:h.substr(nl+2);
    while(!h.empty()){
        nl=h.find("\r\n");line=h.substr(0,nl);const auto col=line.find(':');
        if(col==std::string_view::npos||!header_name(line.substr(0,col))||r.headers.size()>=48)throw Invalid("invalid header");
        const auto v=trim(line.substr(col+1));
        for(unsigned char c:v)if(c<32||c>=127)throw Invalid("invalid header value");
        if(!r.headers.emplace(lower(std::string(line.substr(0,col))),std::string(v)).second)throw Invalid("duplicate header");
        h=nl==std::string_view::npos?std::string_view{}:h.substr(nl+2);
    }return r;
}
std::string_view field(const Request& r,std::string_view key){
    auto i=r.headers.find(key);return i==r.headers.end()?std::string_view{}:std::string_view(i->second);
}
std::string receive_body(int fd,Request& r,Deadline end){
    if(r.headers.contains("transfer-encoding")||r.headers.contains("expect")||
       field(r,"content-type")!="application/json"||!r.headers.contains("content-length"))throw Invalid("body framing");
    const auto n=decimal(field(r,"content-length"),max_body);
    if(!n||r.buffer.size()>n)throw Invalid("body length");
    while(r.buffer.size()<n){char b[4096];auto k=read_some(fd,b,std::min(sizeof b,n-r.buffer.size()),end);
        if(!k)throw Invalid("truncated body");
        r.buffer.append(b,k);
    }return std::move(r.buffer);
}
std::string_view reason(int status){
    switch(status){case 200:return "OK";case 202:return "Accepted";case 400:return "Bad Request";
    case 401:return "Unauthorized";case 403:return "Forbidden";case 404:return "Not Found";
    case 408:return "Request Timeout";case 409:return "Conflict";case 429:return "Too Many Requests";
    default:return "Service Unavailable";}
}
void reply(int fd,int status,std::string_view body,Deadline end){
    if(body.size()>max_reply)throw Failure("reply limit");
    std::string h="HTTP/1.0 "+std::to_string(status)+" "+std::string(reason(status))+
        "\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\nContent-Length: "+std::to_string(body.size())+"\r\n\r\n";
    write_all(fd,h,end);write_all(fd,body,end);
}
void safe_reply(int fd,int status,std::string_view body)noexcept{
    try{reply(fd,status,body,Clock::now()+2s);}catch(...){}
}
bool peer_closed(int fd){
    pollfd p{fd,POLLIN,0};const auto r=poll(&p,1,0);return r>0&&p.revents!=0; // extra input also violates single-request framing
}
class Server{
    Resident model_;
    std::string secret_,host_,localhost_;
    std::mutex generation_,state_;
    std::string active_id_;
    std::shared_ptr<std::atomic<bool>> cancel_;
public:
    Server(const ModelConfig& cfg,std::string secret,std::size_t port):model_(cfg),secret_("Bearer "+secret),
        host_("127.0.0.1:"+std::to_string(port)),localhost_("localhost:"+std::to_string(port)){}
    void handle(int fd)noexcept{
        bool streaming=false,responded=false;
        try{
            const auto body_end=Clock::now()+10s;
            auto r=headers(fd,body_end);
            const auto host=field(r,"host");const auto token=field(r,"authorization");
            if((host!=host_&&host!=localhost_)||r.headers.contains("origin")){
                safe_reply(fd,403,"{\"error\":\"loopback API only\"}");return;
            }
            if(token.size()!=secret_.size()||CRYPTO_memcmp(token.data(),secret_.data(),secret_.size())!=0){
                safe_reply(fd,401,"{\"error\":\"unauthorized\"}");return;
            }
            if(r.method=="GET"&&r.path=="/health"){
                if(!r.buffer.empty()||r.headers.contains("transfer-encoding")||r.headers.contains("expect")||
                   (r.headers.contains("content-length")&&field(r,"content-length")!="0"))throw Invalid("health framing");
                std::unique_lock lock(generation_,std::try_to_lock);
                if(!lock){safe_reply(fd,429,"{\"ready\":false,\"mode\":\"resident-reference\"}");return;}
                const bool ready=model_.alive();
                safe_reply(fd,ready?200:503,ready?"{\"ready\":true,\"mode\":\"resident-reference\",\"backend\":\"cpu-ggml-packed-reference\",\"service\":\"native-cpp\"}":"{\"ready\":false,\"mode\":\"resident-reference\"}");
                return;
            }
            if(r.method!="POST"||(r.path!="/v1/generate"&&r.path!="/v1/stream"&&r.path!="/v1/cancel")){
                safe_reply(fd,404,"{\"error\":\"not found\"}");return;
            }
            auto o=parse_json(receive_body(fd,r,body_end)).as<Json::Object>();
            if(r.path=="/v1/cancel"){
                const Json j(std::move(o));if(j.as<Json::Object>().size()!=1||!hex_id(j.at("request_id").as<std::string>(),32))throw Invalid("invalid cancel request");
                bool accepted=false;
                {std::lock_guard lock(state_);if(cancel_&&active_id_==j.at("request_id").as<std::string>()){cancel_->store(true);accepted=true;}}
                safe_reply(fd,accepted?202:409,accepted?"{\"accepted\":true}":"{\"accepted\":false}");return;
            }
            streaming=r.path=="/v1/stream";
            auto req=generation_request(std::move(o),streaming);
            std::unique_lock lock(generation_,std::try_to_lock);
            if(!lock){safe_reply(fd,429,"{\"error\":\"inference busy\"}");return;}
            auto end=model_.deadline();
            // The tokenization stage is bounded and does not mutate the decoder.
            auto ids=model_.prepare(req,end);
            if(!streaming){
                auto data=dump(model_.generate(req,ids,end));
                responded=true;reply(fd,200,data,std::min(end,Clock::now()+10s));return;
            }
            auto cancel=std::make_shared<std::atomic<bool>>(false);
            {std::lock_guard state(state_);active_id_=req.request_id;cancel_=cancel;}
            struct Clear{Server& server;~Clear(){std::lock_guard lock(server.state_);server.cancel_.reset();server.active_id_.clear();}}clear{*this};
            responded=true;
            write_all(fd,"HTTP/1.0 200 OK\r\nContent-Type: application/x-ndjson\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n",std::min(end,Clock::now()+10s));
            std::size_t sent=0;bool disconnected=false;
            auto emit=[&](const Json& j){
                if(disconnected)return false;
                try{
                    if(peer_closed(fd))throw Failure("peer closed");
                    const auto line=dump(j)+"\n";
                    if(line.size()>max_reply||line.size()>max_stream-sent)throw Failure("stream limit");
                    write_all(fd,line,std::min(end,Clock::now()+10s));sent+=line.size();return true;
                }catch(...){disconnected=true;cancel->store(true);return false;}
            };
            if(!emit(Json(Json::Object{{"type",str("start")},{"request_id",str(req.request_id)}})))return;
            try{
                auto terminal=model_.stream(req,ids,end,emit,*cancel);
                {std::lock_guard state(state_);cancel_.reset();active_id_.clear();}
                emit(terminal);
            }catch(...){emit(Json(Json::Object{{"type",str("error")},{"error",str("inference unavailable")}}));}
        }catch(const Invalid&){if(!responded)safe_reply(fd,400,"{\"error\":\"invalid or unsupported generation request\"}");}
         catch(const Timeout&){if(!responded)safe_reply(fd,408,"{\"error\":\"request timeout\"}");}
         catch(...){if(!responded)safe_reply(fd,503,"{\"error\":\"inference unavailable\"}");}
    }
};
}
int main(int argc,char** argv){
    using namespace strato::server;
    try{
        if(argc<2)throw Invalid("usage");
        // Preserve the invariants of the spawn file-action descriptor layout.
        for(int fd:{0,1,2})if(fcntl(fd,F_GETFD)<0)throw Failure("standard descriptors required");
        std::signal(SIGPIPE,SIG_IGN);std::signal(SIGTERM,stop_signal);std::signal(SIGINT,stop_signal);
        ModelConfig cfg;cfg.model=argv[1];std::size_t port=8766;
        std::map<std::string,std::string> opts;
        for(int i=2;i<argc;i+=2){
            if(i+1>=argc||!opts.emplace(argv[i],argv[i+1]).second)throw Invalid("invalid options");
        }
        auto take=[&](const char* key,std::string fallback={}){
            auto it=opts.find(key);if(it==opts.end()){if(fallback.empty())throw Invalid("required option");return fallback;}
            auto v=it->second;opts.erase(it);return v;
        };
        cfg.sha=take("--sha256");cfg.rust_bin=take("--rust-bin");cfg.decoder=take("--decoder");
        cfg.context=decimal(take("--context","128"),4096);cfg.timeout=decimal(take("--timeout","120"),600);
        port=decimal(take("--port","8766"),65535);cfg.kernel=take("--kernel","scalar");
        cfg.plan=take("--plan","serial");cfg.threads=decimal(take("--threads","1"),8);
        const char* env=getenv("STRATO_REFERENCE_TOKEN");std::string secret=env?env:"";
        unsetenv("STRATO_REFERENCE_TOKEN");
        if(!opts.empty()||!hex_id(secret,64)||port<1024)throw Invalid("invalid options");
        // Bind before loading the reviewed model, but accept only after ready.
        Fd listener(socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0));
        int one=1;if(setsockopt(listener.get(),SOL_SOCKET,SO_REUSEADDR,&one,sizeof one)!=0)throw Failure("socket setup failed");
        sockaddr_in addr{};addr.sin_family=AF_INET;addr.sin_port=htons(static_cast<uint16_t>(port));addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        if(bind(listener.get(),reinterpret_cast<sockaddr*>(&addr),sizeof addr)!=0||listen(listener.get(),8)!=0)throw Failure("loopback bind failed");
        Server server(cfg,std::move(secret),port);
        std::cout<<"StratoTensor native reference on 127.0.0.1:"<<port<<std::endl;
        std::vector<std::jthread> handlers;
        try{for(int i=0;i<4;++i)handlers.emplace_back([&]{
            while(!stopping.load()){
                try{
                    wait_fd(listener.get(),POLLIN,Clock::now()+1s);
                    const int fd=accept4(listener.get(),nullptr,nullptr,SOCK_CLOEXEC|SOCK_NONBLOCK);
                    if(fd<0){if(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)continue;throw Failure("accept failed");}
                    Fd client(fd);server.handle(client.get());
                }catch(const Timeout&){}catch(...){stopping.store(true);}
            }
        });}catch(...){stopping.store(true);throw;}
        while(!stopping.load())std::this_thread::sleep_for(50ms);
        handlers.clear(); // join bounded handlers before destroying the resident worker
        return 0;
    }catch(...){
        std::cerr<<"Native reference startup failed. Usage: strato-native-server MODEL --sha256 DIGEST --rust-bin DIR --decoder FILE [--context N] [--port N] [--timeout N] [--kernel scalar|avx2] [--plan serial|block|draft|layered|digit8|digit16|digit16-draft|digit16-activation] [--threads 1..8]; set STRATO_REFERENCE_TOKEN.\n";
        return 1;
    }
}
