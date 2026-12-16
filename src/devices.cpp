// SPDX-License-Identifier: EUPL-1.2
#include "strato/runtime.hpp"
#include <iostream>
int main() {
    try {
        for (const auto& d : strato::discover())
            std::cout << d.id << '\t' << d.name << '\t' << (d.executable ? "ready" : "detected-only") << '\n';
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
