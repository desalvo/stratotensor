// SPDX-License-Identifier: EUPL-1.2
#include "strato/ggml_lookahead.hpp"
#include "strato/ggml_numeric.hpp"
#include <iostream>

static bool check(std::string_view input, std::string_view prefix, int degree) {
    strato::NumericRun run;
    for (char c : input) run.append({&c,1});
    const auto text = run.predict();
    return run.degree==degree && (prefix.empty() ? text.empty() : text.starts_with(prefix));
}
int main() {
    strato::LocalDraft d;
    for (int i=0;i<5;++i) {
        d.observe(100+i*31," field");
        if (i==4 && d.transition()!=7) return 9;
        d.observe(7,",");
    }
    d.observe(999," word");
    d.observe(8,"|");
    d.observe(1000," other");
    if (d.transition()!=-1) return 10;
    strato::LocalDraft net;
    for (int i=0;i<20;++i) {
        net.observe(30,"alpha"); net.observe(52,"beta");
        net.observe(75,"gamma"); net.observe(33,"delta");
    }
    net.observe(30,"alpha");
    if (net.neural()!=52 || net.transition()!=-1 || strato::LocalDraft{}.neural()!=-1) return 11;
    for (bool neural : {false,true}) {
        strato::Lookahead planner;
        planner.draft=neural?net:d;
        if (!neural) {
            for (int i=0;i<4;++i) {
                planner.draft.observe(7,",");
                planner.draft.observe(200+i," field");
            }
        }
        int32_t guess[7]{};
        auto none=[](int, int32_t*){return 0;};
        if (planner.propose({71,500},600,1,guess,none)!=0 ||
            planner.propose({71,500},600,2,guess,none)!=1 || guess[0]!=(neural?52:7)) return 12;
        planner.feedback(1,1);
        if (planner.accepted!=1 || planner.transition_kept!=int(!neural) || planner.neural_kept!=int(neural)) return 13;
    }
    for (double cost : {2.,5.}) {
        strato::Lookahead planner;
        for (int i=0;i<4;i++) planner.observe(0,0,1.);
        for (int i=0;i<4;i++) planner.observe(3,2,cost);
        if (planner.cooldown != (cost>3 ? 16 : 0) || planner.cost_stops != int(cost>3)) return 8;
    }
    if (!check("1, 4, 9, 16, 25",", 36, 49, 64",2) ||
        !check("1, 4, 9, 16, 25,"," 36, 49",2) ||
        !check("1 8 27 64 125 216 ","343 512",3) ||
        !check("100|98|96|94","|92|90",1) ||
        !check("1 4 9 16","",0) || !check("1 4 9 16 26","",0) ||
        !check("1 4 9 16 025","",0) || !check("1 2 -3 -4 -5","",0) ||
        !check("2.50 3.50 4.50 5.50","",0) || !check("3 5 7 9 11 123456789","",0)) return 1;
    // The target is independent of every estimator and its random stream.
    // 24 historical samples and a held-out next symbol from a 16-way source.
    for (bool skew : {false,true}) {
        std::minstd_rand source(831), guesses(915);
        strato::Continuations mc;
        std::uniform_int_distribution<int> value(0,15), coin(0,9);
        auto draw = [&]() {return skew && coin(source)<8 ? 7 : value(source);};
        int offered=0, correct=0, last=0, uniform=0, plurality=0;
        for (int i=0; i<10000; ++i) {
            std::vector<int32_t> x;
            int counts[16]{};
            for (int j=0; j<24; ++j) {
                x.push_back(20); x.push_back(21); x.push_back(draw());
                ++counts[x.back()];
            }
            const auto previous=x.back();
            x.push_back(20); x.push_back(21);
            const int target=draw();
            last += previous==target;
            uniform += value(guesses)==target;
            plurality += std::max_element(counts,counts+16)-counts==target;
            int32_t guess[3]{};
            if (mc.propose(x,1,guess)) {
                ++offered;
                correct += guess[0]==target;
            }
        }
        std::cout << (skew?"conditional":"uniform") << " /10000 random=" << uniform
                  << " recent=" << last << " mode=" << plurality << " MC=" << correct << "/" << offered << "\n";
        if (skew ? (offered<5000 || correct*10 < offered*7) : offered>10) return 2;
    }
    strato::Lookahead a;
    a.feedback(4,0); a.feedback(2,0);
    if (!a.cooldown || a.window != 1) return 3;
    std::cout << "Polynomial, abstention and backoff passed\n";
}
