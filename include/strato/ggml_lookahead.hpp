// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "ggml_monte_carlo.hpp"
#include "ggml_draft.hpp"
#include <algorithm>
#include <cstdint>
#include <vector>

namespace strato {
// Only proposals. The caller commits target predictions until the first
// disagreement and removes all speculative KV entries from that point.
struct Lookahead {
    using Token = std::int32_t;
    static constexpr int limit = 7;
    int window = limit, misses = 0, cooldown = 0;
    int proposed = 0, accepted = 0, regular = 0, copied = 0;
    int polynomial = 0, polynomial_kept = 0;
    bool numeric = false, sampled = false;
    LocalDraft draft;
    int transitions=0, transition_kept=0, neural=0, neural_kept=0;
    bool edge=false, learned=false;
    Continuations simulations;
    int draws = 0, draws_kept = 0;

    // Estimate the cost per committed decision on this request only.
    // Avoid extrapolating from cold prefill or a single short batch.
    double single = 0, batch_cost = 0;
    int singles = 0, batches = 0, committed = 0, cost_stops = 0;
    void observe(int offered, int kept, double elapsed) {
        if (!offered) {
            single = singles ? .75*single+.25*elapsed : elapsed;
            ++singles;
            return;
        }
        // Every offered block leaves room for one correction or bonus.
        batch_cost += elapsed;
        committed += 1+kept;
        if (++batches < 4) return;
        if (singles >= 4 && single > 0 && batch_cost > 1.10*single*committed) {
            cooldown = std::max(cooldown, 16);
            ++cost_stops;
        }
        batch_cost = 0;
        batches = committed = 0;
    }

    // Induce a short repeating template with at most one moving field.
    // Infer a stride only from three complete periods. A token ID need
    // not encode a number. The target checks every extrapolation.
    static int pattern(const std::vector<Token>& seq, int vocab, int cap, Token * dest) {
        const int n = int(seq.size());
        for (int p = 1; p <= 16 && p*3 <= n; ++p) {
            int changes = 0;
            for (int i = n-p; i < n; ++i) {
                const auto d = int64_t(seq[i]) - seq[i-p];
                if (d != int64_t(seq[i-p])-seq[i-2*p] || d < -32 || d > 32 || (d && ++changes > 1)) {
                    changes = 2;
                    break;
                }
            }
            if (changes > 1) continue;
            for (int j = 0; j < cap; ++j) {
                const int k = n-p+j%p;
                const auto id = seq[k] + (int64_t(seq[k])-seq[k-p])*(1+j/p);
                if (id < 0 || id >= vocab) return j;
                dest[j] = static_cast<Token>(id);
            }
            return cap;
        }
        return 0;
    }
    // Longest recent suffix with an observed continuation, including
    // overlapping copies. The search is confined to this request.
    int match(const std::vector<Token>& seq, int cap, Token * dest) {
        const int n = int(seq.size());
        int best = 2, end = 0;
        for (int i = n-1; i >= 3; --i) {
            if (seq[i-1] != seq[n-1]) continue;
            int k = 1;
            while (k < 32 && k < i && seq[i-k-1] == seq[n-k-1]) ++k;
            if (k > best) { best = k; end = i; }
            if (best == 32) break;
        }
        // After a long verified run a wrap may return to a single
        // earlier symbol. Use it only when its successor is unambiguous.
        if (!end && n>=4 && accepted>=4) {
            for (int i=n-1; i>0; --i) {
                if (seq[i-1]!=seq[n-1]) continue;
                if (end && seq[i]!=seq[end]) return 0;
                end=i;
            }
        }
        if (!end) return 0;
        for (int j=0; j<cap; ++j) dest[j] = seq[end+j%(n-end)];
        return cap;
    }
    template<class Predict>
    int propose(const std::vector<Token>& seq, int vocab, int remaining, Token * dest, Predict predict) {
        edge = learned = numeric = sampled = false;
        if (cooldown > 0) { --cooldown; return 0; }
        const int cap = std::min(window, remaining-1);
        if (cap <= 0) return 0;
        int n = predict(cap, dest);
        numeric = n > 0;
        if (numeric) polynomial += n;
        else if ((n = pattern(seq, vocab, cap, dest))) regular += n;
        else if ((n = match(seq, cap, dest))) copied += n;
        else {
            Token id=draft.transition();
            edge=id>=0 && id<vocab;
            if (!edge) {
                id=draft.neural();
                learned=id>=0 && id<vocab;
            }
            if (edge || learned) {
                ++(edge ? transitions : neural);
                ++proposed;
                *dest=id;
                return 1;
            }
            n = simulations.propose(seq,cap,dest);
            sampled = n > 0;
            draws += n;
        }
        proposed += n;
        return n;
    }
    void feedback(int offered, int kept) {
        if (!offered) return;
        accepted += kept;
        if (numeric) polynomial_kept += kept;
        if (sampled) draws_kept += kept;
        if (edge) transition_kept+=kept;
        if (learned) neural_kept+=kept;
        if (kept == offered) { misses = 0; window = limit; }
        else if (kept * 2 < offered) {
            window = std::max(1, window / 2);
            if (++misses >= 2) { cooldown = std::min(32, 1 << std::min(misses,5)); }
        } else { window = std::max(2, kept); misses = 0; }
    }
};
}
