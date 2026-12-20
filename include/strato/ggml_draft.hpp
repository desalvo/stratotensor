// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <string_view>

namespace strato {
// Only committed output from this request is training data. No vocabulary
// scan, persistent weights, prompt cache, or model-specific token IDs.
struct LocalDraft {
    using Token = std::int32_t;
    enum Kind { unknown, word, number, space, line, mark, kinds };
    static Kind classify(std::string_view s) {
        if (s.empty()) return unknown;
        if (s.find('\n')!=s.npos) return line;
        const auto first=s.find_first_not_of(" \t\r");
        if (first==s.npos) return space;
        const auto c=static_cast<unsigned char>(s[first]);
        if (c>='0' && c<='9') return number;
        if ((c>='A'&&c<='Z') || (c>='a'&&c<='z') || c>=128) return word;
        return mark;
    }
    // Demand an unambiguous recent sequence
    // of two-class contexts, e.g. alternating changing fields and a separator.
    struct Edge { Token id=-1; unsigned run=0; };
    Edge edges[kinds][kinds]{};
    Kind prior=unknown,last=unknown;
    Token prev=-1;
    static constexpr int width=32, capacity=64;
    using Hidden=std::array<float,width>;
    Hidden hidden{};
    struct Class { Token id=-1; int seen=0; Hidden weight{}; };
    Class classes[capacity]{};
    int used=0,steps=0;
    static float sign(unsigned key, unsigned j) {
        unsigned v=key*0x9e3779b9u+j*0x85ebca6bu;
        v=(v^(v>>16))*0x7feb352du;
        return (v^(v>>15))>>31 ? 1.f : -1.f;
    }
    // Fixed nonlinear hidden layer, online softmax classifier. One extra
    // zero-logit output retains probability mass for unseen tokens.
    int scores(float * prob) const {
        float peak=0;
        int best=0;
        for (int i=0;i<used;++i) {
            float s=0;
            for (int j=0;j<width;++j) s+=classes[i].weight[j]*hidden[j];
            prob[i]=s;
            peak=std::max(peak,s);
            if (s>prob[best]) best=i;
        }
        float mass=std::exp(-peak);
        for (int i=0;i<used;++i) mass+=(prob[i]=std::exp(prob[i]-peak));
        for (int i=0;i<used;++i) prob[i]/=mass;
        return best;
    }
    void observe(Token token, std::string_view piece) {
        if (last!=unknown) {
            auto & edge=edges[prior][last];
            edge.run=edge.id==token ? edge.run+1 : 1;
            edge.id=token;
            int k=0;
            while (k<used && classes[k].id!=token) ++k;
            if (k==used && used<capacity) classes[used++].id=token;
            if (k<used) ++classes[k].seen;
            float prob[capacity]{};
            scores(prob);
            for (int i=0;i<used;++i) {
                const float delta=.12f*((i==k ? 1.f : 0.f)-prob[i]);
                for (int j=0;j<width;++j) classes[i].weight[j]+=delta*hidden[j];
            }
            ++steps;
        }
        prior=last;
        last=classify(piece);
        for (int j=0;j<width;++j) {
            const float a=sign(unsigned(token),j);
            const float b=sign(unsigned(prev)^0x12345678u,j);
            const float c=sign(0xab000000u+prior*kinds+last,j);
            hidden[j]=std::tanh(a+.55f*b+.7f*c);
        }
        prev=token;
    }
    Token transition() const {
        const auto & e=edges[prior][last];
        return last!=unknown && e.run>=3 ? e.id : -1;
    }
    Token neural() const {
        if (steps<8 || last==unknown) return -1;
        float prob[capacity]{};
        const int i=scores(prob);
        return classes[i].seen>=3 && prob[i]>=.70f ? classes[i].id : -1;
    }
};
}
