// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/packed_plan.hpp"
#include <iomanip>
#include <ostream>

namespace strato {
// Paired full-vocabulary statistics on the same prefixes. No text, IDs or
// raw logits are written to the report. All logarithms are natural.
class PrecisionAudit {
    std::size_t positions_=0,changed_=0,first_=0;
    double kl_=0,peak_kl_=0,max_abs_=0,base_nll_=0,trial_nll_=0;
public:
    void observe(std::span<const float> base,std::span<const float> trial,std::size_t target){
        if(base.size()!=trial.size()||target>=base.size())throw std::invalid_argument("score dimensions");
        const auto best=greedy_token(base),candidate=greedy_token(trial);
        const double a=base[best],b=trial[candidate];
        double z=0,u=0,weighted=0;
        for(std::size_t i=0;i<base.size();++i){
            const double x=base[i]-a,y=trial[i]-b,mass=std::exp(x);
            z+=mass;
            u+=std::exp(y);
            weighted+=mass*(x-y);
            max_abs_=std::max(max_abs_,std::abs(double(base[i])-trial[i]));
        }
        // Subtract maxima before normalization, including in the KL term.
        const auto divergence=std::max(0.,weighted/z+std::log(u)-std::log(z));
        kl_+=divergence;
        peak_kl_=std::max(peak_kl_,divergence);
        base_nll_+=(a-base[target])+std::log(z);
        trial_nll_+=(b-trial[target])+std::log(u);
        ++positions_;
        if(best!=candidate){
            if(!changed_)first_=positions_;
            ++changed_;
        }
    }
    void write(std::ostream& out)const{
        if(!positions_)throw std::logic_error("empty scores");
        auto n=static_cast<double>(positions_);
        out<<std::setprecision(14)<<"{\"positions\":"<<positions_<<",\"changed\":"<<changed_
           <<",\"first_change\":"<<first_<<",\"mean_kl\":"<<kl_/n<<",\"max_kl\":"<<peak_kl_
           <<",\"max_abs_logit\":"<<max_abs_<<",\"reference_nll\":"<<base_nll_/n
           <<",\"candidate_nll\":"<<trial_nll_/n<<"}";
    }
};

inline void audit_digits(PackedDecoder& d,const DecoderShape& s,std::span<const std::size_t> ids,
                         std::size_t remaining,bool avx,std::ostream& out){
    if(ids.size()<2||ids.size()>4096||ids.size()>s.context)throw std::length_error("score length");
    const auto bytes=checked_product(checked_product(ids.size()-1,s.vocab),sizeof(float));
    if(bytes>128*1024*1024||bytes>remaining)throw std::length_error("score logit budget");
    for(auto id:ids)if(id>=s.vocab)throw std::out_of_range("score token");
    const auto prefix=ids.first(ids.size()-1);
    Columns reference;
    reference.reserve(prefix.size());
    {
        PackedPlan exact(2);
        exact.teacher_force(d,prefix,[&](std::vector<float>& row){reference.push_back(std::move(row));});
    }
    PrecisionAudit reports[2];
    std::size_t panel_bytes=0;
    for(std::size_t k=0;k<2;++k){
        PackedPlan plan(2,true);
        plan.compile(d,remaining-bytes,k==1,avx);
        panel_bytes=plan.index_bytes();
        std::size_t pos=0;
        plan.teacher_force(d,prefix,[&](const std::vector<float>& row){
            reports[k].observe(reference.at(pos),row,ids[pos+1]);
            ++pos;
        });
        if(pos!=prefix.size())throw std::logic_error("incomplete scoring");
    }
    out<<"{\"protocol\":\"STRSCORE1\",\"reference\":\"block\",\"threads\":2,\"kernel\":\""
       <<(avx?"avx2":"scalar")<<"\",\"logit_bytes\":"<<bytes<<",\"index_bytes\":"<<panel_bytes
       <<",\"digit8\":";
    reports[0].write(out);
    out<<",\"digit16\":";
    reports[1].write(out);
    out<<"}\n";
}
}
