// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <string_view>

namespace strato {
// Decimal values only. Two or more out-of-fit observations must agree.
// Proposals never modify model parameters or the committed context.
struct NumericRun {
    std::string tail;
    int degree = 0;
    void append(std::string_view piece) {
        if (piece.empty() || piece.size() > 64) { tail.clear(); return; }
        tail.append(piece);
        if (tail.size() > 256) tail.erase(0,tail.size()-256);
    }
    static bool digit(char c) { return c >= '0' && c <= '9'; }
    static bool separator(char c) {
        return c==' ' || c=='\n' || c=='\t' || c==',' || c==';' || c=='|' || c=='/' || c==':';
    }
    std::string predict() {
        degree = 0;
        size_t pos = tail.size();
        if (!pos || (!digit(tail.back()) && !separator(tail.back()))) return {};
        while (pos && separator(tail[pos-1])) --pos;
        const std::string suffix = tail.substr(pos);
        std::string sep;
        std::array<int64_t,8> rev{};
        int count = 0;
        while (count < 8 && pos && digit(tail[pos-1])) {
            const size_t end = pos;
            while (pos && digit(tail[pos-1])) --pos;
            if (end-pos > 8 || (end-pos > 1 && tail[pos]=='0') ||
                (pos && (tail[pos-1]=='-' || tail[pos-1]=='.'))) return {};
            int64_t value = 0;
            for (size_t j=pos; j<end; ++j) value = value*10 + tail[j]-'0';
            rev[count++] = value;
            const size_t stop = pos;
            while (pos && separator(tail[pos-1])) --pos;
            if (pos == stop || stop-pos > 12) break;
            if (count == 1) sep = tail.substr(pos,stop-pos);
            else if (tail.compare(pos,stop-pos,sep)) break;
        }
        if (count < 4 || sep.empty() || sep.compare(0,suffix.size(),suffix)) return {};
        // rev[0] is the newest value. Store newest backward differences.
        std::array<int64_t,4> d{rev[0],0,0,0};
        for (int k=1; k<=3 && count>=k+3; ++k) {
            bool constant = true;
            for (int j=0; j<count-k; ++j) {
                rev[j] -= rev[j+1];
                if (rev[j]!=rev[0]) constant = false;
            }
            d[k] = rev[0];
            if (constant) { degree=k; break; }
        }
        if (!degree || !d[degree]) return {};
        std::string proposal;
        for (int j=0; j<7; ++j) {
            for (int k=degree; k>0; --k) d[k-1]+=d[k];
            if (d[0] < 0 || d[0] > 99999999) break;
            proposal += j ? sep : sep.substr(suffix.size());
            proposal += std::to_string(d[0]);
        }
        return proposal;
    }
};
}
