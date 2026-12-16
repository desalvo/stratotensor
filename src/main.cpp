// SPDX-License-Identifier: EUPL-1.2
#include "strato/core.hpp"
#include <chrono>
#include <iostream>
#include <string_view>
int main(int argc, char** argv) {
    try {
        if (argc != 2) { std::cerr << "Usage: stratotensor info|bench\n"; return 2; }
        const std::string_view command(argv[1]);
        if (command == "info") {
            std::cout << "{\"version\":\"0.1.0-dev\",\"backend\":\"cpu-reference\",\"architecture\":\""
                      << strato::architecture() << "\",\"logical_cpus\":" << strato::cpu_threads() << "}\n";
            return 0;
        }
        if (command == "bench") {
            constexpr std::size_t rows = 256, cols = 512, repeats = 20;
            std::vector<float> weights(rows * cols), x(cols, 0.25f);
            for (std::size_t i = 0; i < weights.size(); ++i)
                weights[i] = static_cast<float>(static_cast<int>(i % 15) - 7) / 7.0f;
            const strato::Q4Matrix m(rows, cols, weights);
            double checksum = 0;
            const auto start = std::chrono::steady_clock::now();
            for (std::size_t i = 0; i < repeats; ++i) {
                auto y = m.matvec(x);
                checksum += y[i % rows];
            }
            const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
            std::cout << "{\"benchmark\":\"q4_matvec_reference\",\"rows\":" << rows
                      << ",\"cols\":" << cols << ",\"iterations\":" << repeats
                      << ",\"weight_bytes\":" << m.storage_bytes() << ",\"seconds\":" << seconds
                      << ",\"checksum\":" << checksum << "}\n";
            return 0;
        }
        std::cerr << "Unknown command\n"; return 2;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
