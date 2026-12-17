// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_columns.hpp"
#include <cfenv>

namespace strato {
// Only the vocabulary projection is screened. No approximated activation
// enters the residual stream, KV cache or the authoritative argmax.
class LayeredHead {
    static constexpr std::size_t group=64;
    struct Tile {std::uint8_t code[32]{};float scale=0;};
    struct Bounds {double residual=0,norm=0;};
    struct Input {std::int8_t code[64]{};int correction=0;};
    const PackedMatrix& head_;
    std::size_t groups_;
    std::vector<Tile> tiles_;
    std::vector<Bounds> bounds_;
    using Dot=int(*)(const Tile&,const Input&);
    Dot dot_;
    static int scalar(const Tile& w,const Input& x){
        int sum=0;
        for(std::size_t j=0;j<32;++j){
            sum+=int(w.code[j]&15)*x.code[j]+int(w.code[j]>>4)*x.code[j+32];
        }
        return sum-x.correction;
    }
#ifdef STRATO_X86_TARGETS
    __attribute__((target("avx2"))) static int simd(const Tile& w,const Input& x){
        const auto v=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(w.code));
        const auto m=_mm256_set1_epi8(15);
        const auto a=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(x.code));
        const auto b=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(x.code+32));
        // At most 4*15*127 in a signed halfword, so no saturation.
        const auto pairs=_mm256_add_epi16(_mm256_maddubs_epi16(_mm256_and_si256(v,m),a),
            _mm256_maddubs_epi16(_mm256_and_si256(_mm256_srli_epi16(v,4),m),b));
        const auto sums=_mm256_madd_epi16(pairs,_mm256_set1_epi16(1));
        auto z=_mm_add_epi32(_mm256_castsi256_si128(sums),_mm256_extracti128_si256(sums,1));
        z=_mm_hadd_epi32(z,z);
        return _mm_cvtsi128_si32(_mm_hadd_epi32(z,z))-x.correction;
    }
#endif
    static void environment(){
#if defined(__FAST_MATH__) || defined(_M_FP_FAST)
        throw std::invalid_argument("layered scoring requires strict floating point");
#endif
        if(!std::numeric_limits<float>::is_iec559||!std::numeric_limits<double>::is_iec559||
           std::fegetround()!=FE_TONEAREST)
            throw std::invalid_argument("unsupported rounding mode");
    }
public:
    LayeredHead(const PackedMatrix& w,RowTeam& team,std::size_t budget,bool vectorized)
        :head_(w),groups_((w.cols()+group-1)/group),dot_(scalar){
        environment();
        if(w.empty()||w.cols()>32768)throw std::invalid_argument("invalid vocabulary matrix");
        if(bytes()>budget)throw std::length_error("layered index exceeds model budget");
        if(vectorized){
            if(!packed_kernel_supported(PackedKernel::avx2))throw std::invalid_argument("AVX2 unavailable");
#ifdef STRATO_X86_TARGETS
            dot_=simd;
#endif
        }
        tiles_.resize(groups_*w.rows());
        bounds_.resize(w.rows());
        team.rows(w.rows(),w.cols(),[&](std::size_t first,std::size_t last){
            for(auto r=first;r<last;++r){
                const auto row=w.row(r);
                double error=0,mass=0;
                for(std::size_t g=0;g<groups_;++g){
                    auto& tile=tiles_[r*groups_+g];
                    const auto width=std::min(group,w.cols()-g*group);
                    auto values=row.data()+g*group;
                    double scale=std::numeric_limits<float>::min();
                    for(std::size_t j=0;j<width;++j)
                        scale=std::max(scale,values[j]/(values[j]<0?-8.0:7.0));
                    tile.scale=static_cast<float>(scale);
                    for(std::size_t j=0;j<width;++j){
                        const double v=values[j];
                        const int q=std::clamp(static_cast<int>(std::nearbyint(v/tile.scale)),-8,7);
                        tile.code[j%32]|=static_cast<std::uint8_t>((q+8)<<(j<32?0:4));
                        const auto e=v-q*double(tile.scale);
                        error+=e*e;
                        mass+=v*v;
                    }
                }
                bounds_[r]={std::sqrt(error),std::sqrt(mass)};
            }
        });
    }
    std::size_t bytes()const{
        return checked_product(head_.rows(),groups_*sizeof(Tile)+sizeof(Bounds));
    }
    std::size_t winner(const Columns& column,RowTeam& team,std::size_t& refined)const{
        environment();
        if(column.size()!=1||column[0].size()!=head_.cols())throw std::invalid_argument("layered input shape");
        const auto& x=column[0];
        double peak=0,mass=0,err=0;
        for(double v:x){
            if(!std::isfinite(v))throw std::invalid_argument("nonfinite activation");
            peak=std::max(peak,std::abs(v));
            mass+=v*v;
        }
        const double scale=peak==0?1:peak/127;
        std::vector<Input> input(groups_);
        for(std::size_t i=0;i<x.size();++i){
            auto& g=input[i/group];
            const auto code=static_cast<std::int8_t>(std::nearbyint(x[i]/scale));
            g.code[i%group]=code;
            g.correction+=8*code;
            const double e=x[i]-scale*code;
            err+=e*e;
        }
        const double nx=std::sqrt(mass),ex=std::sqrt(err);
        std::vector<double> approximate(head_.rows()),upper(head_.rows());
        team.rows(head_.rows(),head_.cols(),[&](std::size_t first,std::size_t last){
            for(auto r=first;r<last;++r){
                double a=0;
                for(std::size_t g=0;g<groups_;++g){
                    auto& tile=tiles_[r*groups_+g];
                    a+=double(tile.scale)*dot_(tile,input[g]);
                }
                a*=scale;
                const auto [ew,nw]=bounds_[r];
                // w.x - W.X = (w-W).x + W.(x-X). Triangle + Cauchy.
                // 1e-9 covers double roundoff for <=32768 terms. The final
                // FP32 conversion is monotone. Refine both overflow tails.
                const double margin=ew*nx+(nw+ew)*ex+1e-9*(nw+ew)*(nx+ex);
                approximate[r]=a;
                upper[r]=std::abs(a)+margin>=std::numeric_limits<float>::max()
                    ?std::numeric_limits<double>::infinity():a+margin;
            }
        });
        auto best=static_cast<std::size_t>(std::max_element(approximate.begin(),approximate.end())-approximate.begin());
        const std::array<std::size_t,1> seed{best};
        auto score=project_columns(head_,column,team,seed)[0][0];
        std::vector<std::size_t> active;
        for(std::size_t r=0;r<upper.size();++r)
            if(r!=best&&(!std::isfinite(upper[r])||static_cast<float>(upper[r])>=score))active.push_back(r);
        refined+=active.size()+1;
        if(!active.empty()){
            const auto exact=project_columns(head_,column,team,active);
            for(std::size_t i=0;i<active.size();++i){
                const auto v=exact[0][i];
                if(v>score||(v==score&&active[i]<best)){best=active[i];score=v;}
            }
        }
        return best;
    }
};
}
