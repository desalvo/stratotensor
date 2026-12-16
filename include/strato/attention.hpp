// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
namespace strato {
// Scalar causal scaled-dot-product attention with grouped query heads.
// Layout: [tokens, heads, head_dim]. No materialized T x T matrix.
// Online softmax uses double accumulation for the numerical reference.
inline std::vector<float> causal_attention(std::span<const float> q, std::span<const float> k,
    std::span<const float> v, std::size_t tokens, std::size_t heads,
    std::size_t kv_heads, std::size_t dim) {
    if (!tokens || !heads || !kv_heads || !dim || heads % kv_heads)
        throw std::invalid_argument("invalid attention shape");
    const auto q_stride = checked_product(heads, dim);
    const auto kv_stride = checked_product(kv_heads, dim);
    if (q.size() != checked_product(tokens, q_stride) ||
        k.size() != checked_product(tokens, kv_stride) || v.size() != k.size())
        throw std::invalid_argument("attention buffer mismatch");
    for (auto data : {q,k,v})
        for (auto x : data) if (!std::isfinite(x)) throw std::invalid_argument("nonfinite attention input");
    std::vector<float> out(q.size());
    std::vector<double> acc(dim);
    const double scale = 1.0 / std::sqrt(static_cast<double>(dim));
    const auto group = heads / kv_heads;
    for (std::size_t t=0; t<tokens; ++t) {
        for (std::size_t h=0; h<heads; ++h) {
            std::fill(acc.begin(),acc.end(),0.0);
            double maximum = -std::numeric_limits<double>::infinity(), mass=0;
            const auto qi=t*q_stride+h*dim;
            for (std::size_t s=0; s<=t; ++s) {
                const auto ki=s*kv_stride+(h/group)*dim;
                double score=0;
                for (std::size_t d=0; d<dim; ++d)
                    score += static_cast<double>(q[qi+d])*k[ki+d];
                score*=scale;
                const double next=std::max(maximum,score);
                const double old_weight=std::exp(maximum-next), weight=std::exp(score-next);
                mass=mass*old_weight+weight;
                for (std::size_t d=0; d<dim; ++d)
                    acc[d]=acc[d]*old_weight+weight*v[ki+d];
                maximum=next;
            }
            for (std::size_t d=0; d<dim; ++d)
                out[qi+d]=static_cast<float>(std::clamp(acc[d]/mass,
                    -static_cast<double>(std::numeric_limits<float>::max()),
                    static_cast<double>(std::numeric_limits<float>::max())));
        }
    }
    return out;
}
inline std::vector<float> rmsnorm(std::span<const float> x, std::span<const float> weight, double eps=1e-5) {
    if (x.empty() || x.size()!=weight.size() || !std::isfinite(eps) || eps<=0)
        throw std::invalid_argument("invalid RMSNorm");
    double sum=0;
    for (std::size_t i=0;i<x.size();++i) {
        if (!std::isfinite(x[i]) || !std::isfinite(weight[i])) throw std::invalid_argument("nonfinite norm input");
        sum+=static_cast<double>(x[i])*x[i];
    }
    const double denominator=std::sqrt(sum/static_cast<double>(x.size())+eps);
    std::vector<float> out(x.size());
    for (std::size_t i=0;i<x.size();++i) {
        const double y=static_cast<double>(x[i])*weight[i]/denominator;
        if (!std::isfinite(y) || std::abs(y)>std::numeric_limits<float>::max())
            throw std::overflow_error("RMSNorm output out of range");
        out[i]=static_cast<float>(y);
    }
    return out;
}
}
