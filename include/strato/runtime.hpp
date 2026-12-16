// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include "strato/core.hpp"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
namespace strato {
enum class DeviceKind { cpu, gpu, npu, accelerator };
enum class Operation { q4_matvec, retrieval, embedding, generation, training };
struct Device {
    std::string id, name, memory_domain;
    DeviceKind kind;
    bool executable;
    std::vector<Operation> operations;
};
inline std::string read_small(const std::filesystem::path& path) {
    std::ifstream in(path);
    std::string result;
    char c;
    while (result.size() < 128 && in.get(c) && c != '\n') result += c;
    return result;
}
inline std::vector<Device> discover(const std::filesystem::path& sys = "/sys") {
    std::vector<Device> out{{"cpu:0", architecture(), "host", DeviceKind::cpu, true,
                             {Operation::q4_matvec, Operation::retrieval}}};
#if defined(__linux__)
    for (const auto& entry : {std::pair{"class/drm", "renderD"}, std::pair{"class/accel", "accel"}}) {
        std::error_code ec;
        for (std::filesystem::directory_iterator it(sys / entry.first, ec), end;
             !ec && it != end; it.increment(ec)) {
            const auto name = it->path().filename().string();
            if (!name.starts_with(entry.second)) continue;
            const auto vendor = read_small(it->path() / "device/vendor");
            const auto device = read_small(it->path() / "device/device");
            std::error_code link_error;
            const auto driver = std::filesystem::read_symlink(it->path() / "device/driver", link_error).filename().string();
            const auto kind = entry.second == std::string_view("renderD") ? DeviceKind::gpu :
                (driver == "amdxdna" || driver == "intel_vpu" || driver == "ivpu" || driver == "rocket"
                 ? DeviceKind::npu : DeviceKind::accelerator);
            out.push_back({std::string(entry.first) + "/" + name,
                           vendor + ":" + device + (link_error ? "" : " " + driver),
                           "", kind, false, {}});
        }
    }
#else
    (void)sys;
#endif
    std::sort(out.begin() + 1, out.end(), [](const Device& a, const Device& b){ return a.id < b.id; });
    return out;
}
struct Profile { std::string device; Operation operation; double execution_ms; double transfer_ms; };
struct Request { Operation operation; std::size_t bytes; bool allow_cpu; };
struct Selection { std::string device, memory_domain; double predicted_ms; };
class Scheduler {
    std::vector<Device> devices_;
    std::vector<Profile> profiles_;
    struct Pool { std::size_t limit, used; };
    std::unordered_map<std::string, Pool> pools_;
    std::unordered_map<std::uint64_t, std::pair<std::string, std::size_t>> active_;
    std::uint64_t next_ = 1;
    mutable std::mutex lock_;
public:
    Scheduler(std::vector<Device> devices, std::vector<Profile> profiles,
              const std::unordered_map<std::string, std::size_t>& limits)
        : devices_(std::move(devices)), profiles_(std::move(profiles)) {
        for (const auto& [id, limit] : limits) pools_.emplace(id, Pool{limit, 0});
        std::unordered_map<std::string, bool> ids;
        for (const auto& d : devices_) {
            if (d.id.empty() || !ids.emplace(d.id,true).second) throw std::invalid_argument("duplicate or empty device ID");
        }
        for (const auto& p : profiles_) {
            if (!std::isfinite(p.execution_ms) || !std::isfinite(p.transfer_ms) ||
                p.execution_ms < 0 || p.transfer_ms < 0 ||
                !std::isfinite(p.execution_ms + p.transfer_ms))
                throw std::invalid_argument("invalid measured profile");
        }
    }
    struct Reservation { std::uint64_t ticket; Selection selection; };
    std::optional<Reservation> reserve(Request req) {
        std::lock_guard guard(lock_);
        std::optional<Selection> best;
        for (const auto& d : devices_) {
            if (!d.executable || (!req.allow_cpu && d.kind == DeviceKind::cpu) ||
                std::find(d.operations.begin(), d.operations.end(), req.operation) == d.operations.end())
                continue;
            const auto pool = pools_.find(d.memory_domain);
            if (pool == pools_.end() || req.bytes > pool->second.limit - pool->second.used) continue;
            for (const auto& p : profiles_) {
                if (p.device != d.id || p.operation != req.operation) continue;
                const double cost = p.execution_ms + p.transfer_ms;
                if (!best || cost < best->predicted_ms ||
                    (cost == best->predicted_ms && d.id < best->device))
                    best = Selection{d.id, d.memory_domain, cost};
            }
        }
        if (!best) return std::nullopt;
        if (next_ == std::numeric_limits<std::uint64_t>::max()) throw std::overflow_error("ticket exhaustion");
        const auto ticket = next_++;
        active_.emplace(ticket, std::make_pair(best->memory_domain, req.bytes));
        pools_.at(best->memory_domain).used += req.bytes;
        return Reservation{ticket, std::move(*best)};
    }
    // Atomically reserve a homogeneous workload on distinct eligible devices.
    // bytes is the per-device requirement; shared UMA domains are charged once
    // per allocation, not once per physical device's reported capacity.
    // This is placement only, not a collective communication implementation.
    std::optional<std::vector<Reservation>> reserve_group(Request req, std::size_t count) {
        std::lock_guard guard(lock_);
        if (!count || count > devices_.size()) return std::nullopt;
        std::vector<Selection> candidates;
        for (const auto& d : devices_) {
            if (!d.executable || (!req.allow_cpu && d.kind == DeviceKind::cpu) ||
                std::find(d.operations.begin(),d.operations.end(),req.operation)==d.operations.end() ||
                !pools_.contains(d.memory_domain)) continue;
            std::optional<double> cost;
            for (const auto& p : profiles_) {
                if (p.device==d.id && p.operation==req.operation) {
                    const double v=p.execution_ms+p.transfer_ms;
                    if (!cost || v<*cost) cost=v;
                }
            }
            if (cost) candidates.push_back({d.id,d.memory_domain,*cost});
        }
        std::sort(candidates.begin(),candidates.end(),[](const Selection& a,const Selection& b){
            return a.predicted_ms==b.predicted_ms ? a.device<b.device : a.predicted_ms<b.predicted_ms;
        });
        auto pools=pools_;
        std::vector<Selection> selected;
        for (const auto& d : candidates) {
            auto& pool=pools.at(d.memory_domain);
            if (req.bytes>pool.limit-pool.used) continue;
            pool.used+=req.bytes;
            selected.push_back(d);
            if (selected.size()==count) break;
        }
        if (selected.size()!=count) return std::nullopt;
        if (count>std::numeric_limits<std::uint64_t>::max()-next_) throw std::overflow_error("ticket exhaustion");
        auto active=active_;
        auto next=next_;
        std::vector<Reservation> reservations;
        reservations.reserve(count);
        for (auto& d : selected) {
            const auto ticket=next++;
            active.emplace(ticket,std::make_pair(d.memory_domain,req.bytes));
            reservations.push_back({ticket,std::move(d)});
        }
        pools_.swap(pools);
        active_.swap(active);
        next_=next;
        return reservations;
    }
    bool release(std::uint64_t ticket) {
        std::lock_guard guard(lock_);
        const auto it = active_.find(ticket);
        if (it == active_.end()) return false;
        pools_.at(it->second.first).used -= it->second.second;
        active_.erase(it);
        return true;
    }
    std::size_t used(const std::string& domain) const {
        std::lock_guard guard(lock_);
        return pools_.at(domain).used;
    }
};
// Exact, normalized index. No model or document parser is implied.
class CosineIndex {
    std::size_t dimension_;
    std::vector<std::vector<double>> vectors_;
    static std::vector<double> normalize(std::span<const float> x, std::size_t dimension) {
        if (x.size() != dimension) throw std::invalid_argument("embedding size mismatch");
        double norm = 0;
        for (const auto v : x) {
            if (!std::isfinite(v)) throw std::invalid_argument("nonfinite embedding");
            norm += static_cast<double>(v) * v;
        }
        if (norm == 0) throw std::invalid_argument("zero embedding norm");
        norm = std::sqrt(norm);
        std::vector<double> out;
        out.reserve(dimension);
        for (const auto v : x) out.push_back(v / norm);
        return out;
    }
public:
    explicit CosineIndex(std::size_t dimension) : dimension_(dimension) {
        if (!dimension) throw std::invalid_argument("zero dimension");
    }
    void add(std::span<const float> x) { vectors_.push_back(normalize(x, dimension_)); }
    std::vector<Match> search(std::span<const float> query, std::size_t k) const {
        const auto q = normalize(query, dimension_);
        std::vector<Match> results;
        results.reserve(vectors_.size());
        for (std::size_t i = 0; i < vectors_.size(); ++i) {
            double dot = 0;
            for (std::size_t j = 0; j < dimension_; ++j) dot += q[j] * vectors_[i][j];
            results.push_back({i, std::clamp(dot, -1.0, 1.0)});
        }
        const auto n = std::min(k, results.size());
        std::partial_sort(results.begin(), results.begin() + static_cast<std::ptrdiff_t>(n), results.end(),
            [](const Match& a, const Match& b){ return a.score == b.score ? a.index < b.index : a.score > b.score; });
        results.resize(n);
        return results;
    }
};
}
