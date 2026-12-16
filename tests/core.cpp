// SPDX-License-Identifier: EUPL-1.2
#include "strato/core.hpp"
#include <iostream>
void require(bool ok) { if (!ok) throw std::runtime_error("test failure"); }
template<class E, class F> void rejects(F f) {
    try { f(); } catch (const E&) { return; }
    throw std::runtime_error("expected rejection");
}
int main() {
    try {
        require(strato::checked_product(2, 3) == 6);
        rejects<std::overflow_error>([]{ strato::checked_product(std::numeric_limits<std::size_t>::max(), 2); });
        std::vector<float> w(33, 7.0f), x(33, 1.0f);
        strato::Q4Matrix m(1, 33, w);
        require(std::abs(m.matvec(x)[0] - 231.0f) < 0.001f);
        require(m.storage_bytes() == 2 * sizeof(strato::Q4Block));
        w.assign(33, 0.0f);
        require(strato::Q4Matrix(1, 33, w).matvec(x)[0] == 0);
        w.assign(33, -7.0f);
        require(std::abs(strato::Q4Matrix(1, 33, w).matvec(x)[0] + 231.0f) < 0.001f);
        rejects<std::invalid_argument>([&]{ strato::Q4Matrix(2, 33, w); });
        rejects<std::invalid_argument>([&]{ m.matvec(std::span<const float>(x).first(1)); });
        w[0] = std::numeric_limits<float>::infinity();
        rejects<std::invalid_argument>([&]{ strato::Q4Matrix(1, 33, w); });
        x[0] = std::numeric_limits<float>::quiet_NaN();
        rejects<std::invalid_argument>([&]{ m.matvec(x); });
        const std::vector<float> query{1, 0};
        const std::vector<std::vector<float>> docs{{0,1},{1,0},{-1,0},{2,0}};
        auto results = strato::retrieve(query, docs, 2);
        require(results.size() == 2 && results[0].index == 1 && results[1].index == 3);
        require(strato::retrieve(query, docs, 0).empty());
        require(strato::retrieve(query, docs, 9).size() == 4);
        rejects<std::invalid_argument>([&]{ strato::cosine(query, std::vector<float>{0,0}); });
        std::cout << "Core reference checks passed\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
