// SPDX-License-Identifier: EUPL-1.2
#pragma once
// Minimal bounded JSON for the native loopback protocol. Numbers retain their
// lexemes; integer schema validation never accepts a rounded float.
#include <charconv>
#include <cmath>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>
namespace strato::server {
struct Invalid : std::runtime_error { using std::runtime_error::runtime_error; };
struct Number { std::string raw; };
struct Json {
    using Object=std::map<std::string,Json,std::less<>>;
    using Array=std::vector<Json>;
    std::variant<std::nullptr_t,bool,Number,std::string,Array,Object> value=nullptr;
    Json()=default;
    template<class T> explicit Json(T x):value(std::move(x)){}
    template<class T> const T& as()const {
        auto p=std::get_if<T>(&value);if(!p)throw Invalid("JSON type mismatch");return *p;
    }
    const Json& at(std::string_view k)const {
        const auto& o=as<Object>();auto i=o.find(k);if(i==o.end())throw Invalid("missing field");return i->second;
    }
    std::size_t integer(std::size_t max)const {
        const auto& s=as<Number>().raw;std::size_t v=0;
        auto [p,e]=std::from_chars(s.data(),s.data()+s.size(),v);
        if(e!=std::errc{}||p!=s.data()+s.size()||v>max)throw Invalid("integer out of bounds");
        return v;
    }
    double nonnegative()const{
        const auto& s=as<Number>().raw;double v=0;
        auto [p,e]=std::from_chars(s.data(),s.data()+s.size(),v);
        if(e!=std::errc{}||p!=s.data()+s.size()||!std::isfinite(v)||v<0)throw Invalid("invalid numeric field");
        return v;
    }
};
inline void append_utf8(std::string& o,std::uint32_t c){
    if(c<=0x7f)o.push_back(static_cast<char>(c));
    else if(c<=0x7ff){o.push_back(static_cast<char>(0xc0|(c>>6)));o.push_back(static_cast<char>(0x80|(c&63)));}
    else if(c<=0xffff){o.push_back(static_cast<char>(0xe0|(c>>12)));o.push_back(static_cast<char>(0x80|((c>>6)&63)));o.push_back(static_cast<char>(0x80|(c&63)));}
    else{o.push_back(static_cast<char>(0xf0|(c>>18)));o.push_back(static_cast<char>(0x80|((c>>12)&63)));o.push_back(static_cast<char>(0x80|((c>>6)&63)));o.push_back(static_cast<char>(0x80|(c&63)));}
}
// Return valid scalar length, or zero. consumed is the correct maximal prefix
// for lossy decoding of a native tokenizer's partial UTF-8 output.
inline std::size_t utf8(std::string_view s,std::size_t p,std::size_t& consumed){
    const auto b=static_cast<unsigned char>(s[p]);consumed=1;
    if(b<128)return 1;
    const unsigned n=b>=0xc2&&b<=0xdf?2u:b>=0xe0&&b<=0xef?3u:b>=0xf0&&b<=0xf4?4u:0u;
    if(!n)return 0;
    for(unsigned i=1;i<n;++i){
        if(p+i>=s.size())return 0;
        const auto x=static_cast<unsigned char>(s[p+i]);
        if(x<0x80||x>0xbf||(i==1&&((b==0xe0&&x<0xa0)||(b==0xed&&x>0x9f)||(b==0xf0&&x<0x90)||(b==0xf4&&x>0x8f))))return 0;
        ++consumed;
    }return n;
}
inline std::string utf8_lossy(std::string_view s){
    std::string out;out.reserve(s.size());
    for(std::size_t p=0;p<s.size();){std::size_t c=0;const auto n=utf8(s,p,c);if(n)out.append(s.substr(p,n));else out+="\xef\xbf\xbd";p+=c;}
    return out;
}
inline std::string quote(std::string_view s){
    std::string out="\"";constexpr char hex[]="0123456789abcdef";
    for(unsigned char c:s){
        if(c=='"'||c=='\\'){out+='\\';out+=static_cast<char>(c);}
        else if(c<32){out+="\\u00";out+=hex[c>>4];out+=hex[c&15];}
        else out+=static_cast<char>(c);
    }return out+'"';
}
class JsonParser {
    std::string_view s_;std::size_t i_=0,nodes_=0;
    void ws(){while(i_<s_.size()&&(s_[i_]==' '||s_[i_]=='\r'||s_[i_]=='\n'||s_[i_]=='\t'))++i_;}
    char peek(){ws();return i_<s_.size()?s_[i_]:'\0';}
    bool take(char c){if(peek()!=c||i_==s_.size())return false;++i_;return true;}
    void require(char c){if(!take(c))throw Invalid("JSON delimiter");}
    bool digit()const{return i_<s_.size()&&s_[i_]>='0'&&s_[i_]<='9';}
    std::uint32_t hex4(){
        std::uint32_t v=0;
        for(int j=0;j<4;++j){if(i_>=s_.size())throw Invalid("JSON Unicode escape");
            const char c=s_[i_++];unsigned d=c>='0'&&c<='9'?static_cast<unsigned>(c-'0'):c>='a'&&c<='f'?static_cast<unsigned>(c-'a'+10):c>='A'&&c<='F'?static_cast<unsigned>(c-'A'+10):16u;
            if(d>=16)throw Invalid("JSON Unicode escape");
            v=v*16+d;
        }return v;
    }
    std::string string(){
        require('"');std::string o;
        while(i_<s_.size()){
            const auto c=static_cast<unsigned char>(s_[i_++]);
            if(c=='"')return o;
            if(c<32)throw Invalid("JSON control character");
            if(c=='\\'){
                if(i_==s_.size())throw Invalid("JSON escape");
                switch(s_[i_++]){
                    case '"':o+='"';break;case '\\':o+='\\';break;case '/':o+='/';break;
                    case 'b':o+='\b';break;case 'f':o+='\f';break;case 'n':o+='\n';break;case 'r':o+='\r';break;case 't':o+='\t';break;
                    case 'u':{auto u=hex4();if(u>=0xd800&&u<=0xdbff){
                        if(s_.substr(i_,2)!="\\u")throw Invalid("unpaired surrogate");
                        i_+=2;auto l=hex4();if(l<0xdc00||l>0xdfff)throw Invalid("unpaired surrogate");u=0x10000+((u-0xd800)<<10)+(l-0xdc00);
                    }else if(u>=0xdc00&&u<=0xdfff)throw Invalid("unpaired surrogate");
                    append_utf8(o,u);break;}
                    default:throw Invalid("JSON escape");
                }
            }else if(c<128)o+=static_cast<char>(c);
            else{--i_;std::size_t consumed=0;auto n=utf8(s_,i_,consumed);if(!n)throw Invalid("invalid UTF-8");o.append(s_.substr(i_,n));i_+=n;}
        }throw Invalid("unterminated JSON string");
    }
    Json number(){
        const auto start=i_;if(s_[i_]=='-')++i_;
        if(!digit())throw Invalid("JSON number");
        if(s_[i_]=='0')++i_;else while(digit())++i_;
        if(i_<s_.size()&&s_[i_]=='.'){++i_;if(!digit())throw Invalid("JSON fraction");while(digit())++i_;}
        if(i_<s_.size()&&(s_[i_]=='e'||s_[i_]=='E')){++i_;if(i_<s_.size()&&(s_[i_]=='+'||s_[i_]=='-'))++i_;if(!digit())throw Invalid("JSON exponent");while(digit())++i_;}
        if(i_-start>64)throw Invalid("JSON number limit");
        return Json(Number{std::string(s_.substr(start,i_-start))});
    }
    Json value(unsigned depth){
        if(depth>12||++nodes_>8192)throw Invalid("JSON complexity limit");
        switch(peek()){
            case '{':{++i_;Json::Object o;if(take('}'))return Json(std::move(o));do{auto k=string();require(':');auto v=value(depth+1);if(!o.emplace(std::move(k),std::move(v)).second)throw Invalid("duplicate JSON field");}while(take(','));require('}');return Json(std::move(o));}
            case '[':{++i_;Json::Array a;if(take(']'))return Json(std::move(a));do{a.push_back(value(depth+1));}while(take(','));require(']');return Json(std::move(a));}
            case '"':return Json(string());
            case 't':if(s_.substr(i_,4)=="true"){i_+=4;return Json(true);}break;
            case 'f':if(s_.substr(i_,5)=="false"){i_+=5;return Json(false);}break;
            case 'n':if(s_.substr(i_,4)=="null"){i_+=4;return Json();}break;
            default:if(i_<s_.size()&&(digit()||s_[i_]=='-'))return number();
        }throw Invalid("invalid JSON value");
    }
public:
    explicit JsonParser(std::string_view s):s_(s){if(s.size()>262144)throw Invalid("JSON size limit");}
    Json parse(){auto v=value(0);ws();if(i_!=s_.size())throw Invalid("trailing JSON");return v;}
};
inline Json parse_json(std::string_view s){return JsonParser(s).parse();}
inline std::string dump(const Json& j){
    if(std::holds_alternative<std::nullptr_t>(j.value))return "null";
    if(auto p=std::get_if<bool>(&j.value))return *p?"true":"false";
    if(auto p=std::get_if<Number>(&j.value))return p->raw;
    if(auto p=std::get_if<std::string>(&j.value))return quote(*p);
    std::string o;
    if(auto p=std::get_if<Json::Array>(&j.value)){o="[";bool first=true;for(auto& x:*p){if(!first)o+=",";first=false;o+=dump(x);}return o+"]";}
    o="{";bool first=true;for(auto& [k,v]:j.as<Json::Object>()){if(!first)o+=",";first=false;o+=quote(k)+":"+dump(v);}return o+"}";
}
inline Json number(std::size_t n){return Json(Number{std::to_string(n)});}
inline bool hex_id(std::string_view s,std::size_t n){return s.size()==n&&s.find_first_not_of("0123456789abcdef")==std::string_view::npos;}
}
