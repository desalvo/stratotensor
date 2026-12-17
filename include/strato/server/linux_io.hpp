// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/server/json.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <filesystem>
#include <memory>
#include <thread>
#include <utility>
#include <fcntl.h>
#include <poll.h>
#include <spawn.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <openssl/crypto.h>
#include <openssl/evp.h>
namespace strato::server {
using Clock=std::chrono::steady_clock;
using Deadline=Clock::time_point;
using namespace std::chrono_literals;
struct Failure:std::runtime_error{using std::runtime_error::runtime_error;};
struct Timeout:Failure{using Failure::Failure;};
struct ToolRejected:Failure{using Failure::Failure;};
inline std::atomic<bool> stopping=false;
static_assert(std::atomic<bool>::is_always_lock_free);
inline void stop_signal(int){stopping.store(true,std::memory_order_relaxed);}
inline void check_deadline(Deadline end){
    if(stopping.load(std::memory_order_relaxed)||Clock::now()>=end)throw Timeout("deadline");
}
inline void wait_fd(int fd,short events,Deadline end){
    for(;;){check_deadline(end);pollfd p{fd,events,0};
        const auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(end-Clock::now()).count();
        const int ret=::poll(&p,1,static_cast<int>(std::clamp<decltype(ms)>(ms,1,100)));
        if(ret>0){if(p.revents&POLLNVAL)throw Failure("invalid descriptor");return;}
        if(ret<0&&errno!=EINTR)throw Failure("poll failed");
    }
}
class Fd {
    int v_=-1;
public:
    Fd()=default;explicit Fd(int v):v_(v){if(v<0)throw Failure("descriptor open failed");}
    Fd(const Fd&)=delete;Fd& operator=(const Fd&)=delete;
    Fd(Fd&& x)noexcept:v_(std::exchange(x.v_,-1)){}
    Fd& operator=(Fd&& x)noexcept{if(this!=&x){reset();v_=std::exchange(x.v_,-1);}return *this;}
    ~Fd(){reset();}
    void reset()noexcept{if(v_>=0){::close(v_);v_=-1;}}
    int get()const noexcept{return v_;}
    void nonblock(){const int f=fcntl(v_,F_GETFL);if(f<0||fcntl(v_,F_SETFL,f|O_NONBLOCK)<0)throw Failure("nonblocking setup failed");}
};
inline std::array<Fd,2> pipe_pair(){
    int p[2];if(pipe2(p,O_CLOEXEC)<0)throw Failure("pipe failed");return {Fd(p[0]),Fd(p[1])};
}
inline void write_all(int fd,std::string_view s,Deadline end){
    while(!s.empty()){wait_fd(fd,POLLOUT,end);auto n=::write(fd,s.data(),s.size());
        if(n<0&&(errno==EINTR||errno==EAGAIN||errno==EWOULDBLOCK))continue;
        if(n<=0)throw Failure("write failed");
        s.remove_prefix(static_cast<std::size_t>(n));
    }
}
inline std::size_t read_some(int fd,char* out,std::size_t cap,Deadline end){
    for(;;){wait_fd(fd,POLLIN,end);auto n=::read(fd,out,cap);
        if(n<0&&(errno==EINTR||errno==EAGAIN||errno==EWOULDBLOCK))continue;
        if(n<0)throw Failure("read failed");
        return static_cast<std::size_t>(n);
    }
}
inline void require_ok(int e){if(e!=0)throw Failure("spawn setup failed");}
class Process{
    pid_t pid_=-1;
    Fd in_,out_;
    std::string pending_;
public:
    Process(const std::vector<std::string>& args,int redirect=-1){
        if(args.empty()||args[0].empty()||args[0][0]!='/')throw Failure("absolute executable required");
        auto input=pipe_pair();auto output=pipe_pair();
        Fd null(::open("/dev/null",O_RDWR|O_CLOEXEC));
        input[1].nonblock();output[0].nonblock(); // parent endpoints only
        posix_spawn_file_actions_t actions;
        require_ok(posix_spawn_file_actions_init(&actions));
        struct Guard{posix_spawn_file_actions_t* p;~Guard(){posix_spawn_file_actions_destroy(p);}}guard{&actions};
        require_ok(posix_spawn_file_actions_adddup2(&actions,input[0].get(),STDIN_FILENO));
        require_ok(posix_spawn_file_actions_adddup2(&actions,redirect>=0?redirect:output[1].get(),STDOUT_FILENO));
        require_ok(posix_spawn_file_actions_adddup2(&actions,null.get(),STDERR_FILENO));
        std::vector<char*> argv;for(auto& x:args)argv.push_back(const_cast<char*>(x.c_str()));argv.push_back(nullptr);
        // No API credential, model settings, loader overrides or caller PATH in children.
        char* env[]={nullptr};
        const int result=posix_spawn(&pid_,args[0].c_str(),&actions,nullptr,argv.data(),env);
        if(result!=0){pid_=-1;throw Failure("native executable startup failed");}
        in_=std::move(input[1]);out_=std::move(output[0]);
    }
    Process(const Process&)=delete;Process& operator=(const Process&)=delete;
    ~Process(){terminate();}
    void close_input(){in_.reset();}
    void terminate()noexcept{
        in_.reset();out_.reset();
        if(pid_>0){::kill(pid_,SIGKILL);int st;while(::waitpid(pid_,&st,0)<0&&errno==EINTR){}pid_=-1;}
    }
    bool alive(){
        if(pid_<=0)return false;
        int st=0;const auto r=::waitpid(pid_,&st,WNOHANG);
        if(r==0)return true;
        if(r<0&&errno==EINTR)return true;
        pid_=-1;return false;
    }
    void wait_success(Deadline end){
        if(pid_<=0)throw Failure("child unavailable");
        for(;;){check_deadline(end);int st=0;const auto r=::waitpid(pid_,&st,WNOHANG);
            if(r==pid_){pid_=-1;if(!WIFEXITED(st))throw Failure("native tool terminated");if(WEXITSTATUS(st)!=0)throw ToolRejected("native tool refused input");return;}
            if(r<0&&errno!=EINTR){pid_=-1;throw Failure("child wait failed");}
            std::this_thread::sleep_for(5ms);
        }
    }
    void send(std::string_view s,Deadline end){write_all(in_.get(),s,end);}
    std::string line(Deadline end,std::size_t cap=262144){
        for(;;){
            const auto nl=pending_.find('\n');
            if(nl!=std::string::npos){if(nl>=cap)throw Failure("frame limit");auto result=pending_.substr(0,nl);pending_.erase(0,nl+1);return result;}
            if(pending_.size()>=cap)throw Failure("frame limit");
            char buf[4096];auto n=read_some(out_.get(),buf,sizeof buf,end);
            if(!n)throw Failure("native pipe closed");
            pending_.append(buf,n);
        }
    }
    std::string collect(Deadline end,std::size_t cap){
        std::string data;char buf[4096];
        for(;;){const auto n=read_some(out_.get(),buf,sizeof buf,end);if(!n)break;
            if(n>cap-data.size())throw Failure("native output limit");
            data.append(buf,n);
        }
        wait_success(end);return data;
    }
};
inline std::string run_tool(const std::vector<std::string>& args,std::string_view input,Deadline end,std::size_t cap=262144){
    Process p(args);p.send(input,end);p.close_input();return p.collect(end,cap);
}
inline std::string executable(std::filesystem::path p){
    auto path=std::filesystem::canonical(p);
    if(!std::filesystem::is_regular_file(path)||access(path.c_str(),X_OK)!=0)throw Failure("operator executable unavailable");
    return path.string();
}
inline constexpr std::size_t max_model=1024u*1024u*1024u;
class PrivateDir{
    std::filesystem::path p_;
public:
    PrivateDir(){auto t=(std::filesystem::temp_directory_path()/"strato-native-XXXXXX").string();if(!mkdtemp(t.data()))throw Failure("private temp directory unavailable");p_=t;}
    ~PrivateDir(){std::error_code e;std::filesystem::remove_all(p_,e);}
    PrivateDir(const PrivateDir&)=delete;PrivateDir& operator=(const PrivateDir&)=delete;
    auto path(std::string_view name)const{return p_/name;}
};
inline void snapshot(const std::filesystem::path& source,const std::filesystem::path& dest,std::string_view digest,Deadline end){
    if(!hex_id(digest,64))throw Invalid("expected SHA256");
    Fd src(::open(source.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK));
    struct stat s{};if(fstat(src.get(),&s)!=0||!S_ISREG(s.st_mode)||s.st_size<=0||static_cast<std::uint64_t>(s.st_size)>max_model)throw Invalid("model must be bounded regular file");
    Fd dst(::open(dest.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600));
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> md(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    if(!md||EVP_DigestInit_ex(md.get(),EVP_sha256(),nullptr)!=1)throw Failure("SHA256 init failed");
    std::array<char,65536> b{};std::size_t size=0;
    for(;;){auto n=read_some(src.get(),b.data(),b.size(),end);if(!n)break;
        if(n>max_model-size)throw Invalid("model exceeds snapshot cap");
        size+=n;if(EVP_DigestUpdate(md.get(),b.data(),n)!=1)throw Failure("SHA256 update failed");
        write_all(dst.get(),std::string_view(b.data(),n),end);
    }
    std::array<unsigned char,EVP_MAX_MD_SIZE> hash{};unsigned len=0;
    if(EVP_DigestFinal_ex(md.get(),hash.data(),&len)!=1||len!=32)throw Failure("SHA256 final failed");
    std::string actual;constexpr char hex[]="0123456789abcdef";
    for(unsigned j=0;j<len;++j){actual+=hex[hash[j]>>4];actual+=hex[hash[j]&15];}
    if(!size||CRYPTO_memcmp(actual.data(),digest.data(),64)!=0)throw Invalid("model digest mismatch");
    if(fchmod(dst.get(),0400)!=0)throw Failure("model snapshot permissions failed");
}
}
