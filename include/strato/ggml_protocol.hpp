// SPDX-License-Identifier: EUPL-1.2
#pragma once
#include <iomanip>
#include <ostream>
#include <string_view>

namespace strato {
inline void ggml_ready(std::ostream & stream, bool prefix, int experts, int active,
                       bool qwen4, std::string_view device, int layers, double mib,
                       std::string_view kv, int tile, bool audit, double warmup, bool continuation = false, bool draft = false,
                       bool replay = false) {
    stream << std::setprecision(12) << R"({"protocol":"STGGML1","prefix":)" << (prefix ? "true" : "false")
           << R"(,"continuation":)" << (continuation ? "true" : "false")
           << R"(,"textDraft":)" << (draft ? "true" : "false")
           << R"(,"draftProtocol":)" << (draft ? 3 : 0)
           << R"(,"draftDiagnostics":)" << (draft ? 1 : 0)
           << R"(,"draftRevision":)" << (draft ? 2 : 0)
           << R"(,"draftSeed":)" << (draft ? "true" : "false")
           << R"(,"draftAlignment":)" << (draft ? "true" : "false")
           << R"(,"draftReplay":)" << (replay ? "true" : "false")
           << R"(,"expertCount":)" << experts << R"(,"activeExperts":)" << active
           << R"(,"qwen4MoE":)" << (qwen4 ? "true" : "false") << R"(,"device":")" << device
           << R"(","layers":)" << layers << R"(,"modelMiB":)" << mib
           << R"(,"kv":")" << kv << R"(","tile":)" << tile
           << R"(,"audit":)" << (audit ? "true" : "false")
           << R"(,"warmup":)" << warmup << "}" << std::endl;
}
}
