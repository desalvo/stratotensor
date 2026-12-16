// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <stdexcept>
#include <thread>
#include <vector>

namespace strato {
inline std::size_t checked_product(std::size_t a, std::size_t b) {
    if (b && a > std::numeric_limits<std::size_t>::max() / b)
        throw std::overflow_error("tensor size overflow");
    return a * b;
}
inline const char* architecture() noexcept {
#if defined(__aarch64__) || defined(_M_ARM64)
    return "arm64";
#elif defined(__x86_64__) || defined(_M_X64)
    return "x86_64";
#else
    return "unknown";
#endif
}
inline unsigned cpu_threads() noexcept { return std::thread::hardware_concurrency(); }

// Internal reference format; not GGUF-compatible.
struct Q4Block {
    static constexpr std::size_t width = 32;
    float scale{};
    std::array<std::uint8_t, width / 2> packed{};
    int code(std::size_t i) const {
        if (i >= width) throw std::out_of_range("block index");
        return static_cast<int>((packed[i / 2] >> ((i % 2) * 4)) & 15u) - 8;
    }
};
class Q4Matrix {
    std::size_t rows_, cols_, blocks_per_row_;
    std::vector<Q4Block> blocks_;
public:
    Q4Matrix(std::size_t rows, std::size_t cols, std::span<const float> data)
        : rows_(rows), cols_(cols), blocks_per_row_(cols / Q4Block::width + (cols % Q4Block::width != 0)) {
        if (!rows || !cols || data.size() != checked_product(rows, cols))
            throw std::invalid_argument("invalid matrix dimensions");
        blocks_.reserve(checked_product(rows_, blocks_per_row_));
        for (std::size_t r = 0; r < rows_; ++r) {
            for (std::size_t j = 0; j < blocks_per_row_; ++j) {
                Q4Block b{};
                const auto offset = j * Q4Block::width;
                const auto count = std::min(Q4Block::width, cols_ - offset);
                float peak = 0;
                for (std::size_t i = 0; i < count; ++i) {
                    const float x = data[r * cols_ + offset + i];
                    if (!std::isfinite(x)) throw std::invalid_argument("nonfinite weight");
                    peak = std::max(peak, std::abs(x));
                }
                b.scale = peak / 7.0f;
                if (peak > 0 && b.scale == 0) b.scale = peak;
                for (std::size_t i = 0; i < Q4Block::width; ++i) {
                    const int q = i < count && b.scale > 0
                        ? std::clamp(static_cast<int>(std::round(data[r * cols_ + offset + i] / b.scale)), -7, 7) : 0;
                    b.packed[i / 2] |= static_cast<std::uint8_t>((q + 8) << ((i % 2) * 4));
                }
                blocks_.push_back(b);
            }
        }
    }
    std::size_t storage_bytes() const { return checked_product(blocks_.size(), sizeof(Q4Block)); }
    template<class Dot>
    std::vector<float> matvec_with(std::span<const float> x, Dot dot) const {
        if (x.size() != cols_) throw std::invalid_argument("vector size mismatch");
        for (float v : x) if (!std::isfinite(v)) throw std::invalid_argument("nonfinite input");
        std::vector<float> y(rows_, 0.0f);
        for (std::size_t r = 0; r < rows_; ++r) {
            double sum = 0;
            for (std::size_t j = 0; j < blocks_per_row_; ++j) {
                const auto& b = blocks_[r * blocks_per_row_ + j];
                const auto offset = j * Q4Block::width;
                const auto count = std::min(Q4Block::width, cols_ - offset);
                const double partial = dot(b, x.data() + offset, count);
                sum += static_cast<double>(b.scale) * partial;
            }
            if (!std::isfinite(sum) || std::abs(sum) > std::numeric_limits<float>::max())
                throw std::overflow_error("matvec result out of range");
            y[r] = static_cast<float>(sum);
        }
        return y;
    }
    std::vector<float> matvec(std::span<const float> x) const {
        return matvec_with(x, [](const Q4Block& b, const float* p, std::size_t n) {
            double sum=0;
            for(std::size_t i=0;i<n;++i) sum+=static_cast<double>(b.code(i))*p[i];
            return sum;
        });
    }
};
inline double cosine(std::span<const float> a, std::span<const float> b) {
    if (a.empty() || a.size() != b.size()) throw std::invalid_argument("embedding size mismatch");
    double dot = 0, aa = 0, bb = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        const double x = a[i], y = b[i];
        if (!std::isfinite(x) || !std::isfinite(y)) throw std::invalid_argument("nonfinite embedding");
        dot += x * y; aa += x * x; bb += y * y;
    }
    if (aa == 0 || bb == 0) throw std::invalid_argument("zero embedding norm");
    return std::clamp(dot / (std::sqrt(aa) * std::sqrt(bb)), -1.0, 1.0);
}
struct Match { std::size_t index; double score; };
inline std::vector<Match> retrieve(std::span<const float> query,
                                  const std::vector<std::vector<float>>& documents,
                                  std::size_t k) {
    std::vector<Match> matches;
    matches.reserve(documents.size());
    for (std::size_t i = 0; i < documents.size(); ++i)
        matches.push_back({i, cosine(query, documents[i])});
    const auto n = std::min(k, matches.size());
    const auto compare = [](const Match& a, const Match& b) {
        return a.score == b.score ? a.index < b.index : a.score > b.score;
    };
    std::partial_sort(matches.begin(), matches.begin() + static_cast<std::ptrdiff_t>(n), matches.end(), compare);
    matches.resize(n);
    return matches;
}
}
