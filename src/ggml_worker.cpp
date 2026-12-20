// SPDX-License-Identifier: EUPL-1.2
// StratoTensor's single-device process. Link against the pinned MIT llama/ggml
// libraries. No HTTP, plugin search path, remote model resolution or prompt log.
#include "llama.h"
#include "../include/strato/ggml_greedy.hpp"
#ifdef STRATO_GGML_ACCELERATED
extern "C" bool strato_argmax_dispatched();
#endif
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

namespace {
constexpr int context_size = 4096;
constexpr int tile = 512;
using Clock = std::chrono::steady_clock;
struct Placement {
    std::string device;
    int layers = 0;
    double mib = 0;
};
void receipt(ggml_log_level level, const char* text, void* state) {
    if (level != GGML_LOG_LEVEL_INFO || !text || !state) return;
    auto& p = *static_cast<Placement*>(state);
    int layers = 0, total = 0;
    if (const char* off = std::strstr(text, "offloaded ")) {
        if (std::sscanf(off, "offloaded %d/%d layers to GPU", &layers, &total) == 2)
            p.layers = layers == total ? layers : 0;
    }
    const char* name = std::strstr(text, p.device.c_str());
    double mib = 0;
    if (name && std::sscanf(name + p.device.size(), " model buffer size = %lf MiB", &mib) == 1 && mib > 0)
        p.mib += mib;
}
void quiet(ggml_log_level, const char*, void*) {}
ggml_backend_dev_t single_gpu() {
    ggml_backend_dev_t result = nullptr;
    for (size_t i = 0; i < ggml_backend_dev_count(); ++i) {
        auto dev = ggml_backend_dev_get(i);
        const auto kind = ggml_backend_dev_type(dev);
        if (kind != GGML_BACKEND_DEVICE_TYPE_GPU && kind != GGML_BACKEND_DEVICE_TYPE_IGPU) continue;
        if (result) return nullptr;
        result = dev;
    }
    return result;
}
// Single-sequence, deterministic sampling. Keep the token as the only graph
// output unless the operator explicitly wants a full per-step comparison.
// The pinned CPU ggml argmax returns the last tied maximum. Exercise the
// identical first-maximum comparator as the GPU during CPU-only qualification.
void check_argmax(ggml_tensor * dst, int, int, void *) {
    using namespace strato_greedy;
    const auto * src = dst->src[0];
    const auto * logits = static_cast<const float *>(src->data);
    Best best{0u, 0x7fffffff};
    for (int j = 0; j < src->ne[0]; ++j) {
        uint32_t bits;
        std::memcpy(&bits, logits + j, sizeof(bits));
        best = choose(best, candidate(bits, j));
    }
    *static_cast<int32_t *>(dst->data) = best.index;
}
struct GraphMode { bool verify, check; };
llama_sampler * graph_sampler(GraphMode * mode) {
    static llama_sampler_i iface = [] {
        llama_sampler_i i{};
        i.name = [](const llama_sampler *) { return "strato_greedy"; };
        i.apply = [](llama_sampler *, llama_token_data_array * a) {
            a->selected = 0;
            for (size_t j = 1; j < a->size; ++j)
                if (a->data[j].logit > a->data[a->selected].logit) a->selected = j;
        };
        i.backend_init = [](llama_sampler *, ggml_backend_buffer_type_t, uint32_t rows) {
            return rows == 1;
        };
        i.backend_apply = [](llama_sampler * self, ggml_context * c, ggml_cgraph *, llama_sampler_data * d) {
            // This is the only stage, before any candidate filtering.
            const auto & options = *static_cast<GraphMode *>(self->ctx);
            d->sampled = options.check
                ? ggml_custom_4d(c, GGML_TYPE_I32, 1, 1, 1, 1, &d->logits, 1, check_argmax, 1, nullptr)
                : ggml_argmax(c, d->logits);
            ggml_set_name(d->sampled, "strato_greedy");
            if (!options.verify) d->logits = nullptr;
        };
        return i;
    }();
    return llama_sampler_init(&iface, mode);
}
int run(int argc, char** argv) {
    const bool check = argc == 4 && std::string(argv[1]) == "--cpu-check";
    auto gpu = check ? nullptr : single_gpu();
    if (!check && !gpu) return 2;
    const std::string name = check ? "CPU" : ggml_backend_dev_name(gpu);
    if (argc == 2 && std::string(argv[1]) == "--list-devices") {
        size_t free = 0, total = 0;
        ggml_backend_dev_memory(gpu, &free, &total);
        std::cout << name << ": ggml (" << (total >> 20) << " MiB, " << (free >> 20) << " MiB free)\n";
        return 0;
    }
    if (argc != 4 || (!check && name != argv[1])) return 3;
    const int threads = std::stoi(argv[3]);
    if (threads < 1 || threads > 4096) return 4;
    ggml_backend_dev_t devices[] = {gpu, nullptr};
    auto mp = llama_model_default_params();
    mp.devices = devices;
    mp.split_mode = LLAMA_SPLIT_MODE_NONE;
    mp.main_gpu = 0;
    mp.n_gpu_layers = check ? 0 : 10000;
    Placement placement{name};
    llama_log_set(receipt, &placement);
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
        llama_model_load_from_file(argv[2], mp), llama_model_free);
    llama_log_set(quiet, nullptr);
    if (!model || (!check && (placement.layers <= 0 || placement.mib <= 0))) return 5;
    const auto* vocab = llama_model_get_vocab(model.get());
    auto cp = llama_context_default_params();
    cp.n_ctx = context_size;
    cp.n_batch = cp.n_ubatch = tile;
    cp.n_seq_max = 1;
    const char * mode = std::getenv("STRATO_GGML_GREEDY");
    const bool verify = mode && std::strcmp(mode, "verify") == 0;
    const bool graph = mode ? verify || std::strcmp(mode, "1") == 0 : !check;
    GraphMode settings{verify, check};
    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
        llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
    if (!sampler) return 7;
    llama_sampler_chain_add(sampler.get(), graph ? graph_sampler(&settings) : llama_sampler_init_greedy());
    llama_sampler_seq_config config{0, sampler.get()};
    if (graph) {
        cp.n_outputs_max = cp.n_outputs_max_per_seq = 1;
        cp.samplers = &config;
        cp.n_samplers = 1;
    }
    cp.n_threads = cp.n_threads_batch = threads;
    cp.offload_kqv = cp.op_offload = !check;
    std::unique_ptr<llama_context, decltype(&llama_free)> ctx(
        llama_init_from_model(model.get(), cp), llama_free);
    if (!ctx || !llama_get_memory(ctx.get()) || !vocab) return 6;
    std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(
        llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
    if (!batch) return 7;
    std::cout << std::setprecision(12) << "{\"protocol\":\"STGGML1\",\"prefix\":true,\"device\":\"" << name
              << "\",\"layers\":" << placement.layers << ",\"modelMiB\":" << placement.mib << "}" << std::endl;
    std::vector<llama_token> ids(context_size), out;
    std::vector<char> text(65536);
    std::vector<llama_token> cached;
    std::string owner;
    int previous_prompt = 0;
    Clock::time_point last{};
    int budget = 0, len = 0;
    while (std::cin >> budget >> len) {
        if (budget < 1 || budget > 1024 || len < 1 || len > 16640) return 8;
        std::string scope;
        if (std::cin.peek() == ' ') {
            std::cin.get();
            scope.resize(64);
            if (!std::cin.read(scope.data(), 64) || scope.find_first_not_of("0123456789abcdef") != std::string::npos) return 8;
        }
        if (std::cin.get() != '\n') return 8;
        std::string prompt(len, '\0');
        if (!std::cin.read(prompt.data(), len)) return 9;
        const int n = llama_tokenize(vocab, prompt.data(), len, ids.data(), context_size, false, true);
        auto memory = llama_get_memory(ctx.get());
        // Require an exact continuation of the previous prompt on the same
        // authenticated chat. Re-evaluate the last input for fresh logits.
        int reused = 0;
        if (n > previous_prompt && n + budget <= context_size && previous_prompt > 0 &&
                !scope.empty() && owner == scope && Clock::now() - last < std::chrono::minutes(5)) {
            while (reused < n-1 && reused < int(cached.size()) && cached[reused] == ids[reused]) ++reused;
            if (reused < previous_prompt || !llama_memory_seq_rm(memory, 0, reused, -1)) reused = 0;
        }
        if (!reused) llama_memory_clear(memory, true);
        std::fill(cached.begin(), cached.end(), 0);
        cached.clear();
        owner.clear();
        previous_prompt = 0;
        if (n <= 0 || n + budget > context_size) {
            std::cout << "{\"error\":\"context\"}" << std::endl;
            continue;
        }
        llama_sampler_reset(sampler.get());
        out.clear();
        int pos = reused;
        auto evaluate = [&](const llama_token* input, int count, bool logits) {
            llama_batch_ext_clear(batch.get());
            for (int j = 0; j < count; ++j) {
                const int idx = llama_batch_ext_add_token(batch.get(), 0, input[j]);
                const llama_pos offset = pos++;
                if (idx < 0 || !llama_batch_ext_set_pos(batch.get(), idx, &offset) ||
                    !llama_batch_ext_set_output_logits(batch.get(), idx, logits && j + 1 == count)) return false;
            }
            return llama_process(ctx.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) == 0;
        };
        const auto start = Clock::now();
        for (int i = reused; i < n; i += tile) {
            if (!evaluate(ids.data() + i, std::min(tile, n - i), i + tile >= n)) return 10;
        }
        double first = 0;
        bool eos = false;
        while (static_cast<int>(out.size()) < budget) {
            const llama_token token = graph ? llama_get_sampled_token_ith(ctx.get(), -1)
                                            : llama_sampler_sample(sampler.get(), ctx.get(), -1);
            const int vocab_size = llama_vocab_n_tokens(vocab);
            if (token < 0 || token >= vocab_size) return 11;
#ifdef STRATO_GGML_ACCELERATED
            // A captured graph can run repeatedly after its first dispatch.
            if (graph && !check && !strato_argmax_dispatched()) return 17;
#endif
            if (verify) {
                const auto * scores = llama_get_sampled_logits_ith(ctx.get(), -1);
                if (!scores || llama_get_sampled_logits_count_ith(ctx.get(), -1) != uint32_t(vocab_size)) return 15;
                if (std::max_element(scores, scores + vocab_size) - scores != token) return 16;
            }
            if (llama_vocab_is_eog(vocab, token)) { eos = true; break; }
            if (out.empty()) first = std::chrono::duration<double>(Clock::now() - start).count();
            out.push_back(token);
            if (static_cast<int>(out.size()) < budget && !evaluate(&token, 1, true)) return 12;
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        if (!scope.empty() && !out.empty()) {
            owner = scope;
            last = Clock::now();
            previous_prompt = n;
            cached.assign(ids.begin(), ids.begin() + n);
            // The final token of a length-limited reply has not been decoded.
            cached.insert(cached.end(), out.begin(), out.begin() + (pos - n));
        }
        const int bytes = out.empty() ? 0 : llama_detokenize(vocab, out.data(), static_cast<int>(out.size()),
                                                           text.data(), static_cast<int>(text.size()), true, false);
        if (bytes < 0) return 13;
        std::cout << "{\"selection\":\"" << (verify ? "verify" : graph ? "graph" : "host")
                  << "\",\"decisions\":" << out.size() + int(eos)
                  << ",\"reused\":" << reused << ",\"prompt\":" << n << ",\"generated\":" << out.size() << ",\"first\":" << first
                  << ",\"seconds\":" << seconds << ",\"stop\":" << (eos ? "true" : "false") << ",\"hex\":\"";
        constexpr char hex[] = "0123456789abcdef";
        for (int i = 0; i < bytes; ++i) {
            const auto v = static_cast<unsigned char>(text[i]);
            std::cout << hex[v >> 4] << hex[v & 15];
        }
        std::cout << "\"}" << std::endl;
    }
    return 0;
}
} // namespace
int main(int argc, char** argv) {
    llama_log_set(quiet, nullptr);
    llama_backend_init();
    int status = 1;
    try { status = run(argc, argv); } catch (...) { status = 14; }
    llama_log_set(quiet, nullptr);
    llama_backend_free();
    return status;
}
