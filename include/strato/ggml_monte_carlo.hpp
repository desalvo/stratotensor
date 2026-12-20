// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <random>
#include <vector>

namespace strato {
// Empirical rollout over continuations seen in this request, not the
// vocabulary. A fixed seed makes benchmark paths replayable. Abstain on
// insufficient observations or when the sampled paths disagree.
struct Continuations {
    using Token = std::int32_t;
    std::minstd_rand rng{173};
    int trials = 0;
    int propose(const std::vector<Token>& seq, int cap, Token * dest) {
        const int n = int(seq.size());
        if (n < 8 || cap < 1) return 0;
        std::array<int,64> starts{};
        int count = 0;
        for (int order=2; order>=1; --order) {
            count = 0;
            for (int i=n-1; i>=order && count<int(starts.size()); --i) {
                if (seq[i-1] != seq[n-1] || (order == 2 && seq[i-2] != seq[n-2])) continue;
                starts[count++] = i;
            }
            if (count >= 4) break;
        }
        if (count < 4) return 0;
        ++trials;
        std::array<int,32> paths{};
        std::uniform_int_distribution<int> sample(0,count-1);
        for (int & i : paths) i = starts[sample(rng)];
        int kept = 0;
        // The entire proposed prefix must retain 75% support across draws
        // and a majority of the original windows. Do not splice paths.
        for (; kept<std::min(3,cap); ++kept) {
            int balance = 0;
            Token candidate = 0;
            for (int i : paths) {
                if (i<0 || i+kept>=n) continue;
                if (!balance) candidate = seq[i+kept];
                balance += seq[i+kept]==candidate ? 1 : -1;
            }
            auto filter = [&](int * pool, int size) {
                int votes = 0;
                for (int j=0; j<size; ++j) {
                    const int i = pool[j];
                    if (i>=0 && i+kept<n && seq[i+kept]==candidate) ++votes;
                    else pool[j]=-1;
                }
                return votes;
            };
            if (filter(paths.data(),int(paths.size())) < 24 || filter(starts.data(),count)*2 <= count) break;
            dest[kept] = candidate;
        }
        return kept;
    }
};
}
