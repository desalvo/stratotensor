// SPDX-License-Identifier: EUPL-1.2
// StratoTensor's single-device process. Link against the pinned MIT llama/ggml
// libraries. No HTTP, plugin search path, remote model resolution or prompt log.
#include "llama.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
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
    cp.n_threads = cp.n_threads_batch = threads;
    cp.offload_kqv = cp.op_offload = !check;
    std::unique_ptr<llama_context, decltype(&llama_free)> ctx(
        llama_init_from_model(model.get(), cp), llama_free);
    if (!ctx || !llama_get_memory(ctx.get()) || !vocab) return 6;
    std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(
        llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
        llama_sampler_init_greedy(), llama_sampler_free);
    if (!batch || !sampler) return 7;
    std::cout << std::setprecision(12) << "{\"protocol\":\"STGGML1\",\"device\":\"" << name
              << "\",\"layers\":" << placement.layers << ",\"modelMiB\":" << placement.mib << "}" << std::endl;
    std::vector<llama_token> ids(context_size), out;
    std::vector<char> text(65536);
    int budget = 0, len = 0;
    while (std::cin >> budget >> len) {
        if (budget < 1 || budget > 1024 || len < 1 || len > 16640 || std::cin.get() != '\n') return 8;
        std::string prompt(len, '\0');
        if (!std::cin.read(prompt.data(), len)) return 9;
        const int n = llama_tokenize(vocab, prompt.data(), len, ids.data(), context_size, false, true);
        if (n <= 0 || n + budget > context_size) {
            std::cout << "{\"error\":\"context\"}" << std::endl;
            continue;
        }
        // Never reuse another request's prompt or sequence state.
        llama_memory_clear(llama_get_memory(ctx.get()), true);
        llama_sampler_reset(sampler.get());
        out.clear();
        int pos = 0;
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
        for (int i = 0; i < n; i += tile) {
            if (!evaluate(ids.data() + i, std::min(tile, n - i), i + tile >= n)) return 10;
        }
        double first = 0;
        bool eos = false;
        while (static_cast<int>(out.size()) < budget) {
            const llama_token token = llama_sampler_sample(sampler.get(), ctx.get(), -1);
            if (token < 0) return 11;
            if (llama_vocab_is_eog(vocab, token)) { eos = true; break; }
            if (out.empty()) first = std::chrono::duration<double>(Clock::now() - start).count();
            out.push_back(token);
            if (static_cast<int>(out.size()) < budget && !evaluate(&token, 1, true)) return 12;
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        const int bytes = out.empty() ? 0 : llama_detokenize(vocab, out.data(), static_cast<int>(out.size()),
                                                           text.data(), static_cast<int>(text.size()), true, false);
        if (bytes < 0) return 13;
        std::cout << "{\"prompt\":" << n << ",\"generated\":" << out.size() << ",\"first\":" << first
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
