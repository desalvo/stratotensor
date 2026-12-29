// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <algorithm>
#include <cstddef>
#include <vector>

namespace strato {
// A hint for greedy verification, never evidence of acceptance. Both sequences
// use the target vocabulary. Exclude the last (still changing) helper token.
struct DraftAlignment {
    std::size_t at = 0, after = 0, width = 0;
    template<class Token>
    bool apply(const std::vector<Token>& out, const std::vector<Token>& source,
               std::vector<Token>& draft, std::size_t budget) {
        draft.clear();
        if (out.empty() || source.size() < 3 || out.size()+1 >= budget) return false;
        if (!at) {
            if (out.size()+1 < source.size() && std::equal(out.begin(),out.end(),source.begin())) {
                at = after = width = out.size();
            } else {
                // Pick the unique longest match. Never choose between ties.
                std::size_t best = 2, end = 0;
                for (std::size_t i=3; i+1<source.size(); ++i) {
                    const auto cap = std::min({std::size_t{12}, i, out.size()});
                    std::size_t n = 0;
                    while (n<cap && out[out.size()-1-n]==source[i-1-n]) ++n;
                    if (n>best) { best=n; end=i; }
                    else if (n==best) end=0;
                }
                if (!end) return false;
                at=out.size();
                after=end;
                width=best;
            }
        }
        // Once anchored, forbid hopping to a different match or past a
        // correction. A revised BPE boundary must still match every used ID.
        if (out.size()<at || source.size()<=after+out.size()-at+1 ||
            !std::equal(out.begin()+at-width,out.end(),source.begin()+after-width)) return false;
        draft.assign(out.begin(),out.begin()+at);
        const auto count=std::min(budget-at,source.size()-after);
        draft.insert(draft.end(),source.begin()+after,source.begin()+after+count);
        return true;
    }
};
}
