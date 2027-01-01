// SPDX-License-Identifier: EUPL-1.2
// StratoTensor's single-device process. Link against the pinned MIT llama/ggml
// libraries. No HTTP, plugin search path, remote model resolution or prompt log.
#include "llama.h"
#include "../include/strato/ggml_greedy.hpp"
#include "../include/strato/ggml_lookahead.hpp"
#include "../include/strato/ggml_numeric.hpp"
#ifdef STRATO_GGML_ACCELERATED
extern "C" bool strato_argmax_dispatched();
extern "C" bool strato_vector_dispatched();
#endif
#include <algorithm>
#include <chrono>
#include <cmath>
#include <charconv>
#include <string_view>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "../include/strato/ggml_protocol.hpp"
#include "../include/strato/ggml_alignment.hpp"
#include <iostream>
#include <memory>
#include <new>
#include <string>
#include <vector>

namespace {
constexpr int context_size = 4096;
bool flag(const char * name) {
    const char * value = std::getenv(name);
    return value && std::strcmp(value, "1") == 0;
}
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

int expert_meta(const llama_model* model, const std::string& key) {
    char value[24]{};
    const int n = llama_model_meta_val_str(model, key.c_str(), value, sizeof(value));
    if (n <= 0 || n >= int(sizeof(value))) return 0;
    int count = 0;
    auto parsed = std::from_chars(value, value+n, count);
    return parsed.ec == std::errc{} && parsed.ptr == value+n && count > 0 ? count : 0;
}

// Text-only Qwen4, reasoning off. STRCHAT1 separates untrusted text (including
// retrieved documents) from control tokens. Never parse special tokens in text.
int moe_prompt(const llama_vocab* vocab, const std::string& frame, llama_token* ids) {
    std::string_view input(frame);
    if (input.size() < 12 || input.substr(0,8) != "STRCHAT1") return -1;
    input.remove_prefix(8);
    auto word = [&]() {
        uint32_t v = 0;
        for (int i=0; i<4; ++i) v |= uint32_t(uint8_t(input[i])) << (8*i);
        input.remove_prefix(4);
        return v;
    };
    const auto count = word();
    int n = 0;
    auto add = [&](std::string_view s, bool special=true) {
        if (s.empty()) return true;
        const int size = llama_tokenize(vocab,s.data(),int(s.size()),ids+n,context_size-n,false,special);
        if (size <= 0 || size > context_size-n) return false;
        n += size;
        return true;
    };
    if (count < 2 || count > 32 || count%2 ||
        !add("<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n")) return -1;
    constexpr const char* headers[] = {"<|im_start|>system\n", "<|im_start|>user\n",
                                      "<|im_start|>assistant\n<think></think>"};
    for (uint32_t i=0; i<count; ++i) {
        if (input.size()<5) return -1;
        const int role = uint8_t(input.front());
        input.remove_prefix(1);
        const auto len = word();
        if (role != (i==0 ? 0 : i%2 ? 1 : 2) || !len || len>input.size()) return -1;
        if (!add(headers[role]) || !add(input.substr(0,len),false) || !add("<|im_end|>\n")) return -1;
        input.remove_prefix(len);
    }
    return input.empty() && add(headers[2]) ? n : -1;
}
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
    for (int row = 0; row < src->ne[1]; ++row) {
        const auto * logits = static_cast<const float *>(src->data) + row*src->ne[0];
        Best best{0u, 0x7fffffff};
        for (int j = 0; j < src->ne[0]; ++j) {
            uint32_t bits;
            std::memcpy(&bits, logits + j, sizeof(bits));
            best = choose(best, candidate(bits, j));
        }
        static_cast<int32_t *>(dst->data)[row] = best.index;
    }
}
struct GraphMode {
    bool verify, check, vector;
    ggml_tensor * matrix = nullptr;
    ggml_tensor * choices = nullptr;
};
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
            return rows >= 1 && rows <= strato::Lookahead::limit+1;
        };
        i.backend_reset = [](llama_sampler * self) {
            auto & options = *static_cast<GraphMode *>(self->ctx);
            options.matrix = options.choices = nullptr;
        };
        i.backend_apply = [](llama_sampler * self, ggml_context * c, ggml_cgraph *, llama_sampler_data * d) {
            // This is the only stage, before any candidate filtering.
            auto & options = *static_cast<GraphMode *>(self->ctx);
            // b13414 presents one view per decision, including unused rows.
            // Recover only the contiguous, unpadded source of a single
            // sequence. One reduction serves all rows of this graph build.
            auto * pad = d->logits->view_src;
            auto * matrix = pad && pad->op == GGML_OP_PAD ? pad->src[0] : nullptr;
            const size_t stride = sizeof(float)*d->logits->ne[0];
            const bool joint = matrix && stride && matrix->type == GGML_TYPE_F32 &&
                ggml_is_matrix(matrix) && ggml_is_contiguous(matrix) &&
                matrix->ne[0] == d->logits->ne[0] && matrix->ne[1] > 0 &&
                matrix->ne[1] <= strato::Lookahead::limit+1 &&
                pad->nb[1] == stride && pad->ne[1] == matrix->ne[1]+1 &&
                d->logits->view_offs % stride == 0 &&
                d->logits->view_offs / stride < static_cast<size_t>(matrix->ne[1]);
            auto * scores = joint ? matrix : d->logits;
            if (scores != options.matrix) {
                options.matrix = scores;
                options.choices = options.check
                    ? ggml_custom_4d(c, GGML_TYPE_I32, scores->ne[1], 1, 1, 1, &scores, 1, check_argmax, 1, nullptr)
                    : ggml_argmax(c, scores);
                ggml_set_name(options.choices, options.vector ? "strato_vector" : "strato_greedy");
            }
            d->sampled = joint && scores->ne[1] > 1
                ? ggml_view_1d(c, options.choices, 1, sizeof(int32_t)*(d->logits->view_offs / stride))
                : options.choices;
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
    char arch[64]{};
    llama_model_meta_val_str(model.get(), "general.architecture", arch, sizeof(arch));
    const int experts = expert_meta(model.get(), std::string(arch)+".expert_count");
    const int active = expert_meta(model.get(), std::string(arch)+".expert_used_count");
    const bool sparse = experts > 1;
    const bool qwen4 = std::strcmp(arch, "qwen4exp")==0;
    if ((qwen4 && !sparse) || (sparse && (!active || active>experts))) return 5;
    // Recurrent state cannot be rewound by dropping a suffix of the KV cache.
    const bool rewindable = !sparse && !llama_model_is_recurrent(model.get()) && !llama_model_is_hybrid(model.get());
    const auto* vocab = llama_model_get_vocab(model.get());
    auto cp = llama_context_default_params();
    cp.n_ctx = context_size;
    const auto * size_opt = std::getenv("STRATO_GGML_TILE");
    const int tile = size_opt && std::strcmp(size_opt,"1024")==0 ? 1024 : 512;
    const bool audit = flag("STRATO_GGML_AUDIT");
    // Only the isolated public-case harness requests first-token receipts and IDs.
    const bool field = flag("STRATO_GGML_FIELD_TIMING");
    const bool vector = flag("STRATO_GGML_VECTOR");
    cp.n_batch = cp.n_ubatch = tile;
    if (audit || (qwen4 && flag("STRATO_GGML_F16_FLASH"))) {
        cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
        cp.type_k = cp.type_v = GGML_TYPE_F16;
    }
    cp.n_seq_max = 1;
    const char * cache_mode = std::getenv("STRATO_GGML_KV");
    const bool adaptive = cache_mode && std::strcmp(cache_mode, "auto") == 0;
    bool q8 = cache_mode && std::strcmp(cache_mode, "q8_0") == 0;
    // Opt-in canonical prefill. Reuse complete batches only: even a correct
    // causal prefix can round differently if the last batch changes shape.
    const bool canonical = flag("STRATO_GGML_CANONICAL");
    bool compact_supported = true;
    const char * mode = std::getenv("STRATO_GGML_GREEDY");
    const bool verify = mode && std::strcmp(mode, "verify") == 0;
    const bool graph = mode ? verify || std::strcmp(mode, "1") == 0 : !check;
    const char * ahead = std::getenv("STRATO_GGML_LOOKAHEAD");
    // Sparse recurrent memory only supports an exact append. Exercise the
    // same path on the synthetic dense CPU fixture without advertising rewind.
    const bool continuation = !audit && !adaptive && !q8 && graph && !vector && tile==512 &&
        ((qwen4 && flag("STRATO_GGML_F16_FLASH") && flag("STRATO_GGML_MOE_CONTINUE")) ||
         (check && rewindable && flag("STRATO_GGML_CHECK_CONTINUE")));
    // Qwen4 has recurrent state in addition to attention. Never remove
    // individual positions from it. No other recurrent model is admitted.
    const bool external = flag("STRATO_GGML_TEXT_DRAFT");
    const bool replay = external && qwen4;
    const bool rewind = rewindable && !continuation;
    const bool lookahead = rewind && graph && ahead && std::strcmp(ahead, "1") == 0;
    // Private audit worker only. Ordinary Studio processes never read a
    // second frame or expose token IDs. Recurrent state cannot be rewound.
    if (external && (!audit || (!rewind && !replay) || !graph || lookahead || vector || tile!=512)) return 6;
    GraphMode settings{verify, check, vector};
    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
        nullptr, llama_sampler_free);
    llama_sampler_seq_config config{0, nullptr};
    if (graph) {
        cp.n_outputs_max = cp.n_outputs_max_per_seq = (lookahead || external) ? strato::Lookahead::limit+1 : 1;
        cp.samplers = &config;
        cp.n_samplers = 1;
    }
    cp.n_threads = cp.n_threads_batch = threads;
    cp.offload_kqv = cp.op_offload = !check;
    std::unique_ptr<llama_context, decltype(&llama_free)> ctx(nullptr,llama_free);
    std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(nullptr,llama_batch_ext_free);
    auto configure = [&](bool compact) {
        batch.reset();
        ctx.reset();
        settings.matrix = settings.choices = nullptr;
        // Backend registration is a one-time operation on each chain.
        sampler.reset(llama_sampler_chain_init(llama_sampler_chain_default_params()));
        if (!sampler) return false;
        llama_sampler_chain_add(sampler.get(), graph ? graph_sampler(&settings) : llama_sampler_init_greedy());
        config={0,sampler.get()};
        auto params = cp;
        if (compact) {
            params.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
            params.type_k = params.type_v = GGML_TYPE_Q8_0;
        }
        ctx.reset(llama_init_from_model(model.get(),params));
        if (!ctx || !llama_get_memory(ctx.get())) return false;
        batch.reset(llama_batch_ext_init(ctx.get()));
        q8 = compact;
        return bool(batch);
    };
    if (field && (external || !graph || lookahead || q8 || adaptive || vector || tile!=512)) return 6;
    if (audit && (!graph || lookahead || q8 || adaptive)) return 6;
    if (!vocab || !configure(q8)) return 6;
    int pos = 0;
    auto evaluate = [&](const llama_token* input, int count, bool logits, bool all = false) {
        llama_batch_ext_clear(batch.get());
        for (int j = 0; j < count; ++j) {
            const int idx = llama_batch_ext_add_token(batch.get(), 0, input[j]);
            const llama_pos offset = pos++;
            if (idx < 0 || !llama_batch_ext_set_pos(batch.get(), idx, &offset) ||
                !llama_batch_ext_set_output_logits(batch.get(), idx, logits && (all || j + 1 == count))) return false;
        }
        return llama_process(ctx.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) == 0;
    };
    // Compile the initial prompt and decode graphs without user data. This
    // cost belongs to startup and must remain visible in cold comparisons.
    double warmup = 0;
    const auto * warm = std::getenv("STRATO_GGML_WARMUP");
    if (warm ? std::strcmp(warm,"1")==0 : !check) {
        const auto before = Clock::now();
        llama_token sample[32]{};
        const int size = llama_tokenize(vocab,"A",1,sample,32,false,false);
        if (size>0 && size<=32) {
            std::fill_n(sample,32,sample[0]);
            if (!evaluate(sample,32,true) || !evaluate(sample,1,true)) return 20;
            llama_synchronize(ctx.get());
            llama_memory_clear(llama_get_memory(ctx.get()),true);
            llama_sampler_reset(sampler.get());
            llama_synchronize(ctx.get());
            warmup=std::chrono::duration<double>(Clock::now()-before).count();
        }
    }
    strato::ggml_ready(std::cout, rewind, experts, active, qwen4, name, placement.layers,
                       placement.mib, adaptive ? "auto" : q8 ? "q8_0" : "default", tile, audit, warmup, continuation, external, replay);
    std::vector<llama_token> ids(context_size), out;
    std::vector<char> text(65536);
    std::vector<llama_token> cached;
    cached.reserve(context_size);
    std::string owner;
    int previous_prompt = 0, stable_prompt = 0;
    // At most one private recurrent checkpoint. Never cut a recurrent
    // sequence with seq_rm. The caller budgets host headroom after loading.
    size_t checkpoint_limit = 0;
    if (canonical && continuation) {
        if (const char* cap = std::getenv("STRATO_GGML_CHECKPOINT_BYTES")) {
            const char* end = cap + std::strlen(cap);
            const auto parsed = std::from_chars(cap, end, checkpoint_limit);
            if (parsed.ec != std::errc{} || parsed.ptr != end || checkpoint_limit > 128u*1024*1024) return 6;
        }
    }
    int boundary = 0;
    std::vector<uint8_t> checkpoint;
    Clock::time_point last{};
    int budget = 0, len = 0;
    while (std::cin >> budget >> len) {
        if (budget < 1 || budget > 1024 || len < 1 || len > 16640) return 8;
        std::string scope;
        bool request_draft = false, opportunistic = false, snapshot = false, streaming = false, realign = false, aligned = false, seed = false;
        size_t snapshot_cap = 64u*1024*1024; // Legacy S frame.
        if (std::cin.peek() == ' ') {
            std::cin.get();
            const int kind = std::cin.peek();
            if (external && (kind == 'D' || kind == 'A' || kind == 'T' || kind == 'J' || kind == 'K' || ((kind == 'S' || kind == 'B' || kind == 'R') && replay))) {
                std::cin.get();
                request_draft = true;
                realign = kind == 'R';
                seed = kind == 'K';
                aligned = kind == 'J' || seed;
                streaming = kind == 'T' || realign || aligned;
                opportunistic = kind == 'A' || streaming;
                snapshot = kind == 'S' || kind == 'B';
                if (kind == 'B') {
                    // Host-side memory only. Never accept more than 128 MiB.
                    if (std::cin.get() != ' ') return 8;
                    snapshot_cap = 0;
                    int digits = 0;
                    while (std::cin.peek() >= '0' && std::cin.peek() <= '9') {
                        if (++digits > 9) return 8;
                        snapshot_cap = snapshot_cap*10 + size_t(std::cin.get()-'0');
                        if (snapshot_cap > 128u*1024*1024) return 8;
                    }
                    if (!digits) return 8;
                }
            } else {
                if (external) return 8;
                scope.resize(64);
                if (!std::cin.read(scope.data(), 64) || scope.find_first_not_of("0123456789abcdef") != std::string::npos) return 8;
            }
        }
        if (std::cin.get() != '\n') return 8;
        std::string prompt(len, '\0');
        if (!std::cin.read(prompt.data(), len)) return 9;
        const auto request_begin = Clock::now();
        const int n = sparse ? moe_prompt(vocab, prompt, ids.data()) :
                      llama_tokenize(vocab, prompt.data(), len, ids.data(), context_size, false, true);
        const auto tokenized = Clock::now();
        // Use the exact prompt length. A format switch destroys the old
        // context before allocation and invalidates every cached position.
        const bool compact = n >= 1024 && compact_supported;
        const bool switched = adaptive && n>0 && n+budget<=context_size && compact!=q8;
        if (switched) {
            previous_prompt=0;
            if (!configure(compact)) {
                if (!compact || !configure(false)) return 6;
                compact_supported=false;
            }
        }
        auto memory = llama_get_memory(ctx.get());
        // Require an exact continuation of the previous prompt on the same
        // authenticated chat. A canonical worker restores only a full
        // interior batch and evaluates the entire remainder for new logits.
        int reused = 0;
        size_t required_checkpoint = 0, restored_checkpoint = 0;
        bool checkpoint_failed = false;
        const bool same_chat = previous_prompt > 0 && n > previous_prompt && n <= context_size-budget &&
            !scope.empty() && owner == scope && Clock::now() - last < std::chrono::minutes(5);
        if (continuation && same_chat && pos >= previous_prompt && pos < n &&
                int(cached.size()) == pos && llama_memory_seq_pos_max(memory, 0) == pos-1 &&
                std::equal(cached.begin(), cached.end(), ids.begin())) {
            // Every evaluated token, including the decoded reply, must still
            // be present. No suffix deletion, partial match or stale logits.
            if (!canonical) reused = pos;
            else if (boundary > 0 && boundary < previous_prompt && boundary % tile == 0 &&
                     !checkpoint.empty()) {
                llama_memory_clear(memory, true);
                if (llama_state_seq_set_data(ctx.get(),checkpoint.data(),checkpoint.size(),0)==checkpoint.size()
                    && llama_memory_seq_pos_max(memory,0)==boundary-1) {
                    reused = boundary;
                    restored_checkpoint = checkpoint.size();
                } else checkpoint_failed = true;
            }
        } else if (rewind && same_chat) {
            while (reused < n-1 && reused < int(cached.size()) && cached[reused] == ids[reused]) ++reused;
            if (reused < stable_prompt) reused = 0;
            if (canonical) reused = std::min(reused, previous_prompt-1)/tile*tile;
            if (reused && (!llama_memory_seq_rm(memory,0,reused,-1) ||
                           (canonical && llama_memory_seq_pos_max(memory,0)!=reused-1))) reused = 0;
        }
        // Discard the consumed snapshot on every path, including a changed
        // scope, an edit, expiry or an invalid request.
        std::fill(checkpoint.begin(),checkpoint.end(),0);
        std::vector<uint8_t>().swap(checkpoint);
        boundary = 0;
        if (!reused) llama_memory_clear(memory, true);
        // Preserve only the verified portion. Erase every displaced ID even
        // on a scope change or invalid request. Refill only the new suffix.
        std::fill(cached.begin()+reused, cached.end(), 0);
        cached.resize(reused);
        owner.clear();
        previous_prompt = 0;
        if (n <= 0 || n + budget > context_size) {
            std::cout << "{\"error\":\"context\"}" << std::endl;
            continue;
        }
        llama_sampler_reset(sampler.get());
        out.clear();
        pos = reused;
        const auto start = Clock::now();
        const int save_at = canonical && continuation && !scope.empty() ? (n-1)/tile*tile : 0;
        auto checkpoint_here = [&]() {
            if (!save_at || pos!=save_at) return;
            required_checkpoint = llama_state_seq_get_size(ctx.get(),0);
            if (!required_checkpoint || required_checkpoint > checkpoint_limit) return;
            try {
                checkpoint.resize(required_checkpoint);
                if (llama_state_seq_get_data(ctx.get(),checkpoint.data(),required_checkpoint,0)==required_checkpoint)
                    boundary = pos;
                else checkpoint_failed = true;
            } catch (const std::bad_alloc&) { checkpoint_failed = true; }
        };
        checkpoint_here();
        for (int i = reused; i < n; i += tile) {
            if (!evaluate(ids.data() + i, std::min(tile, n - i), i + tile >= n)) return 10;
            checkpoint_here();
        }
        const auto prompt_return = Clock::now();
        // D and S deliberately wait for the full proposal. A asks only
        // for ready text, after the target has already made progress.
        std::vector<llama_token> draft, source;
        strato::DraftAlignment alignment;
        int misses = 0;
        size_t source_size = 0;
        double draft_wait = 0, replay_time = 0;
        int replay_tokens = 0;
        int arrival = 0;
        size_t draft_size = 0, compared = 0, common_prefix = 0;
        int rebased_at = 0, first_at = 0;
        size_t rebase_compared = 0, rebase_common = 0;
        bool first_comparison = true;
        // T accepts cumulative, untrusted text on a private pipe. Retokenize
        // every revision from byte zero. A chunk can change the last BPE token.
        int next_poll = replay ? 5 : 1, stream_limit = 2;
        int anchor = 0, lag_checks = 0;
        std::string windows;
        const char * halted = nullptr;
        auto halt = [&](const char * why) {
            if (!streaming || halted) return;
            halted = why;
            draft.clear();
            std::cout << R"({"halt":")" << why << R"("})" << std::endl;
        };
        auto receive = [&](int after) -> bool {
            const auto before = Clock::now();
            // K is opt-in. Export exactly one short prefix from this generation
            // on the private audit pipe. No cached or reference output is read.
            if (seed && after >= 5 && after <= 15 && budget-after >= 32) {
                const int bytes = llama_detokenize(vocab,out.data(),after,text.data(),2048,true,false);
                if (bytes > 0 && bytes <= 2048) {
                    constexpr char hex[] = "0123456789abcdef";
                    std::cout << R"({"poll":)" << after << R"(,"seed":")";
                    for (int j=0; j<bytes; ++j) {
                        auto v = static_cast<unsigned char>(text[j]);
                        std::cout << hex[v >> 4] << hex[v & 15];
                    }
                    std::cout << char(34) << "}" << std::endl;
                    seed = false;
                } else std::cout << R"({"poll":)" << after << "}" << std::endl;
            } else if (after) std::cout << R"({"poll":)" << after << "}" << std::endl;
            else std::cout << R"({"draft":true})" << std::endl;
            int bytes = 0;
            if (!(std::cin >> bytes) || bytes < 0 || bytes > 4096 || std::cin.get() != '\n') return false;
            if (!bytes) {
                draft_wait += std::chrono::duration<double>(Clock::now()-before).count();
                return after > 0;
            }
            std::string proposed(bytes, '\0');
            if (!std::cin.read(proposed.data(), bytes)) return false;
            auto & incoming = aligned ? source : draft;
            incoming.resize(context_size);
            // Model-specific tokens and special control markers are never
            // imported from the helper. Only the target vocabulary is used.
            const int count = llama_tokenize(vocab, proposed.data(), bytes, incoming.data(), context_size, false, false);
            if (count < 1 || count > context_size) return false;
            incoming.resize(std::min(count, budget));
            if (aligned) source_size = std::max(source_size, source.size());
            draft_size = std::max(draft_size,draft.size());
            if (!arrival) arrival = after;
            draft_wait += std::chrono::duration<double>(Clock::now()-before).count();
            return true;
        };
        if (request_draft && !opportunistic && !receive(0)) return 21;
        // Benchmark-only, in-memory checkpoint. Never deserialize outside
        // data or reuse a checkpoint across requests. Keep full replay as fallback.
        std::vector<uint8_t> saved;
        int saved_pos = 0, restored = 0;
        double save_time = 0, restore_time = 0;
        size_t required = 0, written = 0;
        const char* save_status = "not-attempted";
        const char* restore_status = "not-needed";
        auto pass_begin = prompt_return;
        // A backend may enqueue work and finish it on the first token read.
        // Measure whole passes through the final decision, including rollback.
        double draft_time = 0, speculative_time = 0, plain_time = 0;
        int speculative_passes = 0;
        double first = 0;
        bool eos = false;
        llama_token end_id = -1;
        strato::Lookahead planner;
        strato::NumericRun numeric;
        const auto predict = [&](int cap, llama_token * dest) -> int {
            auto text_run = numeric.predict();
            if (text_run.empty()) return 0;
            llama_token guess[256];
            const int count = llama_tokenize(vocab, text_run.data(), int(text_run.size()), guess, 256, false, false);
            if (count <= 0 || count > 256) return 0;
            const int use = std::min(cap,count);
            std::copy_n(guess,use,dest);
            return use;
        };
        std::vector<llama_token> history;
        if (lookahead) {
            history.reserve(n + budget);
            history.assign(ids.begin(), ids.begin()+n);
        }
        llama_token block[strato::Lookahead::limit+1]{};
        int offered = 0, row = 0, passes = 0;
        std::vector<double> field_margins;
        while (static_cast<int>(out.size()) < budget) {
            const int output = offered ? row : -1;
            const llama_token token = graph ? llama_get_sampled_token_ith(ctx.get(), output)
                                            : llama_sampler_sample(sampler.get(), ctx.get(), -1);
            const int vocab_size = llama_vocab_n_tokens(vocab);
            if (token < 0 || token >= vocab_size) return 11;
#ifdef STRATO_GGML_ACCELERATED
            // A captured graph can run repeatedly after its first dispatch.
            if (graph && !check && !strato_argmax_dispatched()) return 17;
#endif
            if (verify) {
                const auto * scores = llama_get_sampled_logits_ith(ctx.get(), output);
                if (!scores || llama_get_sampled_logits_count_ith(ctx.get(), output) != uint32_t(vocab_size)) return 15;
                if (std::max_element(scores, scores + vocab_size) - scores != token) return 16;
                if (field) {
                    float runner = -INFINITY;
                    for (int j=0;j<vocab_size;++j) if (j!=token) runner = std::max(runner,scores[j]);
                    const double gap = double(scores[token])-runner;
                    field_margins.push_back(std::isfinite(gap) ? gap : -1);
                }
            }
            eos = llama_vocab_is_eog(vocab, token);
            if (eos) end_id = token;
            if (!eos) {
                if (out.empty()) {
                    first = std::chrono::duration<double>(Clock::now() - start).count();
                    if (field) std::cout << R"({"firstToken":true})" << std::endl;
                }
                out.push_back(token);
                if (lookahead) {
                    history.push_back(token);
                    char bytes[64];
                    const int length = llama_token_to_piece(vocab,token,bytes,sizeof(bytes),0,false);
                    const auto piece=length>0 && length<=int(sizeof(bytes))
                        ? std::string_view(bytes,size_t(length)) : std::string_view{};
                    if (!piece.empty()) numeric.append(piece);
                    else numeric.tail.clear();
                    planner.draft.observe(token,piece);
                }
                if (row < offered && block[row+1] == token) {
                    ++row;
                    continue;
                }
            }
            // Each accepted guess was already evaluated as an input. On a
            // mismatch, keep the target correction but discard its wrong KV
            // row and every later guess before decoding the correction.
            if (row < offered) {
                const int keep = pos - (offered-row);
                if (keep != n + int(out.size()) - int(!eos)) return 18;
                if (replay) {
                    // There is only one draft. Rebuild once from the original
                    // prompt and the exact accepted inputs, never the rejected
                    // row. The next pass feeds the GPU correction exactly once.
                    if (replay_tokens || !request_draft) return 18;
                    const auto before = Clock::now();
                    llama_memory_clear(memory, true);
                    llama_sampler_reset(sampler.get());
                    pos = 0;
                    if (snapshot) restore_status = "no-checkpoint";
                    if (!saved.empty()) {
                        const auto restore_begin = Clock::now();
                        if (saved_pos < n || saved_pos > keep) restore_status = "invalid-position";
                        else if (llama_state_seq_set_data(ctx.get(),saved.data(),saved.size(),0)!=saved.size())
                            restore_status = "short-read";
                        else if (llama_memory_seq_pos_max(memory,0)!=saved_pos-1) restore_status = "position-mismatch";
                        else {
                            pos = restored = saved_pos;
                            restore_status = "restored";
                        }
                        restore_time = std::chrono::duration<double>(Clock::now()-restore_begin).count();
                    }
                    if (!restored) {
                        if (!saved.empty()) llama_memory_clear(memory,true);
                        for (int i = 0; i < n; i += tile) {
                            if (!evaluate(ids.data()+i, std::min(tile,n-i), i+tile>=n)) return 18;
                        }
                    }
                    for (int i = pos-n; i < keep-n; ++i) {
                        if (!evaluate(out.data()+i, 1, true)) return 18;
                    }
                    llama_synchronize(ctx.get());
                    if (pos != keep || llama_memory_seq_pos_max(memory, 0) != keep-1) return 18;
                    replay_tokens = keep-restored;
                    replay_time = std::chrono::duration<double>(Clock::now()-before).count();
                    draft.clear();
                } else {
                    pos = keep;
                    if (!llama_memory_seq_rm(memory, 0, pos, -1)) return 18;
                }
            }
            if (streaming && offered) {
                if (!windows.empty()) windows += ',';
                windows += "["+std::to_string(anchor)+","+std::to_string(offered)+","+std::to_string(row)+"]";
                if (row < offered) halt("rejected");
                else stream_limit = std::min(strato::Lookahead::limit,stream_limit+2);
            }
            planner.feedback(offered, row);
            if (passes) {
                const double elapsed = std::chrono::duration<double>(Clock::now()-pass_begin).count();
                if (offered) {
                    ++speculative_passes;
                    speculative_time += elapsed;
                } else plain_time += elapsed;
                planner.observe(offered, row, elapsed);
                if (planner.cost_stops) halt("cost");
            }
            const int remaining = budget - static_cast<int>(out.size());
            if (eos || !remaining) break;
            row = 0;
            block[0] = token;
            pass_begin = Clock::now();
            offered = lookahead ? planner.propose(history, vocab_size, remaining, block+1, predict) : 0;
            // A keeps the Early.74 window. T polls less frequently before
            // first content, then refreshes at block boundaries. Never block
            // target work waiting for the helper to produce another chunk.
            const size_t minimum = opportunistic && replay ? 5 : 1;
            if (opportunistic && !streaming && !draft_size && remaining > 1 && out.size() >= minimum &&
                    out.size() < 16 && out.size()%2 == 1 && !receive(int(out.size()))) return 21;
            if (streaming && !halted && remaining > 1 && int(out.size()) >= next_poll) {
                const int at = int(out.size());
                if (at >= 256) halt("limit");
                else {
                    if (!receive(at)) return 21;
                    next_poll = at + ((aligned ? !arrival : draft.empty()) && at >= 15 ? 6 : 2);
                    if (aligned) {
                        if (alignment.apply(out, source, draft, budget)) {
                            draft_size = std::max(draft_size,draft.size());
                        } else if (alignment.at) {
                            halt("behind");
                        } else if (arrival) {
                            // Stop after at most 12 polls without a usable anchor.
                            draft_size = std::max(draft_size, source_size);
                            if (++misses >= 12) halt("prefix");
                        } else if (remaining <= 8) halt("late");
                    } else {
                        // Ignore the unsettled final token while the helper is behind.
                        const size_t stable = draft.empty() ? 0 : std::min(out.size(),draft.size()-1);
                        const size_t common = stable ? size_t(std::mismatch(
                            out.begin(),out.begin()+stable,draft.begin()).first-out.begin()) : 0;
                        if (stable && first_comparison) {
                            first_comparison = false;
                            first_at = at;
                            compared = stable;
                            common_prefix = common;
                        }
                        // Agreement on a short initial chunk can precede a later divergence.
                        if (common < stable) {
                            // One fresh continuation from the live target only. Never reuse
                            // a rejected suffix or consult the other benchmark pass.
                            const int bytes = realign && !rebased_at && !planner.proposed && remaining >= 32
                                ? llama_detokenize(vocab,out.data(),at,text.data(),2048,true,false) : 0;
                            if (bytes > 0 && bytes <= 2048) {
                                constexpr char digits[] = "0123456789abcdef";
                                std::cout << R"({"at":)" << at << R"(,"rebase":")";
                                for (int j=0; j<bytes; ++j) {
                                    const auto v = static_cast<unsigned char>(text[j]);
                                    std::cout << digits[v >> 4] << digits[v & 15];
                                }
                                std::cout << "\"}" << std::endl;
                                rebased_at = at;
                                rebase_compared = stable;
                                rebase_common = common;
                                draft.clear();
                                lag_checks = 0;
                            } else halt("prefix");
                        }
                        else if (draft.empty() && at >= 127) halt("late");
                        else if (!draft.empty() && at > int(draft.size())+8) {
                            if (++lag_checks >= 4) halt("behind");
                        } else lag_checks = 0;
                    }
                }
            }
            if (request_draft && !streaming && first_comparison && !draft.empty()) {
                first_comparison = false;
                compared = std::min(out.size(),draft.size());
                common_prefix = size_t(std::mismatch(out.begin(),out.begin()+compared,draft.begin()).first-out.begin());
            }
            if (request_draft && out.size() < draft.size() && remaining > 1 &&
                    std::equal(out.begin(),out.end(),draft.begin())) {
                // Leave room for the target correction or bonus. Never
                // realign a rejected continuation to a later matching suffix.
                offered = std::min({strato::Lookahead::limit, remaining-1, int(draft.size()-out.size())});
                if (streaming) {
                    anchor = int(out.size());
                    // Withhold the trailing token of a growing stream.
                    offered = std::min(stream_limit, std::min(offered, int(draft.size()-out.size())-1));
                }
                std::copy_n(draft.begin()+out.size(), offered, block+1);
                if (snapshot && !planner.proposed) {
                    const auto before = Clock::now();
                    required = llama_state_seq_get_size(ctx.get(),0);
                    if (!required) save_status = "zero-size";
                    else if (required > snapshot_cap) save_status = "over-limit";
                    else try {
                        saved.resize(required);
                        written = llama_state_seq_get_data(ctx.get(),saved.data(),required,0);
                        if (written == required) {
                            saved_pos = pos;
                            save_status = "saved";
                        } else {
                            saved.clear();
                            save_status = "short-write";
                        }
                    } catch (const std::bad_alloc &) {
                        saved.clear();
                        save_status = "allocation-failed";
                    }
                    save_time = std::chrono::duration<double>(Clock::now()-before).count();
                }
                planner.proposed += offered;
            }
            if (lookahead) draft_time += std::chrono::duration<double>(Clock::now()-pass_begin).count();
            if (!evaluate(block, 1+offered, true, true)) return 12;
            ++passes;
        }
        if (pos-n != static_cast<int>(out.size()) - int(!eos)) return 19;
        const double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        if ((rewind || continuation) && !scope.empty() && !out.empty()) {
            owner = scope;
            last = Clock::now();
            previous_prompt = stable_prompt = n;
            // Qwen3 suppresses reasoning only on the current assistant turn.
            // That marker disappears when this turn becomes chat history.
            // Never reuse a token across the changing boundary, even if a
            // tokenizer merges trailing newlines into a single token.
            constexpr char suffix[] = "<think>\n\n</think>\n\n";
            constexpr int tail = sizeof(suffix) - 1;
            if (rewind && len > tail && prompt.compare(len-tail, tail, suffix) == 0) {
                std::vector<llama_token> stable(n);
                const int m = llama_tokenize(vocab, prompt.data(), len-tail, stable.data(), n, false, true);
                if (m > 0 && m <= n) {
                    int common = 0;
                    while (common < m && stable[common] == ids[common]) ++common;
                    if (common > 1) stable_prompt = common - 1;
                }
            }
            cached.insert(cached.end(), ids.begin()+reused, ids.begin()+n);
            // The final token of a length-limited reply has not been decoded.
            cached.insert(cached.end(), out.begin(), out.begin() + (pos - n));
        }
        const int bytes = out.empty() ? 0 : llama_detokenize(vocab, out.data(), static_cast<int>(out.size()),
                                                           text.data(), static_cast<int>(text.size()), true, false);
        if (bytes < 0) return 13;
        // Private field process only. The caller retains digests, never IDs.
        bool dispatched = false;
#ifdef STRATO_GGML_ACCELERATED
        dispatched = strato_vector_dispatched();
#endif
        std::cout << "{\"vectorDispatched\":" << (dispatched ? "true" : "false")
                  << ",\"prefillBlocks\":" << (n-reused+tile-1)/tile;
        if (request_draft) {
            std::cout << R"(,"draftTokens":)" << draft_size << R"(,"draftWait":)" << draft_wait;
            std::cout << R"(,"firstCompared":)" << compared << R"(,"firstCommon":)" << common_prefix
                      << R"(,"rebasedAt":)" << rebased_at;
            if (opportunistic) std::cout << R"(,"draftAfter":)" << arrival;
            if (aligned) {
                std::cout << R"(,"alignedAt":)" << alignment.at << R"(,"sourceAfter":)" << alignment.after
                          << R"(,"anchorWidth":)" << alignment.width << R"(,"sourceTokens":)" << source_size
                          << R"(,"missedAnchors":)" << misses;
            }
            if (streaming) {
                std::cout << R"(,"firstAt":)" << first_at << R"(,"rebaseCompared":)" << rebase_compared
                          << R"(,"rebaseCommon":)" << rebase_common;
                std::cout << R"(,"windows":[)" << windows << ']';
                if (halted) std::cout << R"(,"halted":")" << halted << '"';
            }
            if (snapshot) {
                std::cout << R"(,"snapshotLimitBytes":)" << snapshot_cap;
                std::cout << R"(,"savedBytes":)" << saved.size() << R"(,"saveSeconds":)" << save_time
                          << R"(,"restoredTokens":)" << restored
                          << R"(,"requiredBytes":)" << required << R"(,"writtenBytes":)" << written
                          << R"(,"saveStatus":")" << save_status << R"(","restoreStatus":")" << restore_status
                          << R"(","restoreSeconds":)" << restore_time;
            }
            if (replay) {
                std::cout << R"(,"replayTokens":)" << replay_tokens << R"(,"replaySeconds":)" << replay_time;
            }
        }
        if (field) {
            std::cout << R"(,"alignedPrefix":)" << (canonical ? "true" : "false")
                      << R"(,"checkpointRequired":)" << required_checkpoint
                      << R"(,"checkpointSaved":)" << (boundary ? checkpoint.size() : 0)
                      << R"(,"checkpointRestored":)" << restored_checkpoint
                      << R"(,"checkpointFailed":)" << (checkpoint_failed ? "true" : "false");
            if (verify) {
                std::cout << R"(,"margins":[)";
                for (size_t j=0;j<field_margins.size();++j)
                    std::cout << (j ? "," : "") << field_margins[j];
                std::cout << ']';
            }
        }
        if (audit || field) {
            std::string evidence = ",\"inputIds\":[";
            for (int i=0;i<n;++i) {
                if (i) evidence += ',';
                evidence += std::to_string(ids[i]);
            }
            evidence += "],\"outputIds\":[";
            for (size_t i=0;i<out.size();++i) {
                if (i) evidence += ',';
                evidence += std::to_string(out[i]);
            }
            if (eos) {
                if (!out.empty()) evidence += ',';
                evidence += std::to_string(end_id);
            }
            std::cout << evidence << ']';
        }
        std::cout << ",\"selection\":\"" << (verify ? "verify" : graph ? "graph" : "host")
                  << "\",\"decisions\":" << out.size() + int(eos)
                  << ",\"lookahead\":" << (lookahead ? "true" : "false") << ",\"passes\":" << passes
                  << ",\"proposed\":" << planner.proposed << ",\"accepted\":" << planner.accepted
                  << ",\"mcTrials\":" << planner.simulations.trials << ",\"mcDrawn\":" << planner.draws
                  << ",\"mcKept\":" << planner.draws_kept
                  << ",\"polynomial\":" << planner.polynomial << ",\"polyKept\":" << planner.polynomial_kept
                  << ",\"transitions\":" << planner.transitions << ",\"transitionKept\":" << planner.transition_kept
                  << ",\"neural\":" << planner.neural << ",\"neuralKept\":" << planner.neural_kept
                  << ",\"activeKV\":\"" << (q8 ? "q8_0" : "default") << "\",\"kvReset\":" << (switched ? "true" : "false")
                  << ",\"regular\":" << planner.regular << ",\"copied\":" << planner.copied
                  << ",\"reused\":" << reused << ",\"prompt\":" << n << ",\"generated\":" << out.size() << ",\"first\":" << first
                  << ",\"tokenize\":" << std::chrono::duration<double>(tokenized-request_begin).count()
                  << ",\"prepare\":" << std::chrono::duration<double>(start-tokenized).count()
                  << ",\"prefillCall\":" << std::chrono::duration<double>(prompt_return-start).count()
                  << ",\"draftTime\":" << draft_time << ",\"specTime\":" << speculative_time
                  << ",\"plainTime\":" << plain_time << ",\"specPasses\":" << speculative_passes
                  << ",\"costStops\":" << planner.cost_stops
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
