# Native decoder reference
For the new optional packed CPU execution plans, see [verified decoding](verified-decoding.md). The following checkpoints describe the earlier reference implementation at each milestone.

The first complete token-level path is implemented in include/strato/decoder.hpp: a dense, bias-free, decoder-only FP32 Transformer with learned embeddings, per-layer RMSNorm, Q/K/V projections, split-half RoPE, grouped-query attention and per-layer KV caches, output projection, residuals, SwiGLU, final normalization and vocabulary logits. Prefill is sequential and greedy generation supports optional EOS. The decoder owns the weights; it checks shapes, finite values and persistent weight/KV payload budget. The budget excludes temporary activations, vector overhead and allocations made by the caller before construction. Failed partial computation resets every layer cache. No batching, speculative decoding or parallel GPU execution yet.
The two-layer synthetic fixture has vocabulary 8, hidden width 8, two query heads, one KV head, FF width 12 and context 16. Tests compare all logits for three token positions against an independent float64 NumPy calculation (tolerance 3e-5), validate repeatability, EOS and invalid shapes/budgets/context. Synthetic weights are not trained, and token IDs are not natural language. Do not claim real LLM inference or performance comparison yet.
Next: connect validated GGUF tensor loading and tokenizer, first actual open model, reference parity with llama.cpp, then optimized quantized kernels and actual HIP/Vulkan execution. Avoid cross-tenant cache reuse.

## GGUF numerical decoding
Safe Rust scalar decoder supports F32, F16, BF16, Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q4_K, Q5_K and Q6_K from validated tensor spans. Unknown types fail closed, malformed or nonfinite decoded values are rejected, and combined raw and FP32 output sizes are budgeted. Optional `strato-model FILE.gguf --validate-weights` streams one tensor at a time with a 512 MiB raw/output budget per tensor. Hosted full comparative CI now scans every supported tensor in the pinned SmolLM2-135M-Instruct Q4_K_M model before starting baselines. This is a numerical scan, not inference parity or evidence of speed. C++ decoder integration, architecture metadata and tokenizer are pending. Format reference: [pinned GGML block layouts](https://github.com/ggml-org/llama.cpp/blob/123d31f7860916dead7eb13753be014a36ee9e43/ggml/src/ggml-common.h) and [dequantization semantics](https://github.com/ggml-org/llama.cpp/blob/123d31f7860916dead7eb13753be014a36ee9e43/ggml/src/ggml-quants.c), MIT upstream. Independent scalar implementation; no bundled upstream code or models.

## Restricted real-model bridge
The reference loader retains and validates Llama metadata, accepts only the supported dense, bias-free architecture and exact tensor names/shapes, rejects unknown architecture-specific metadata, supports tied embeddings and GGUF interleaved rotary layout. The internal FP32 stream has a versioned magic and fixed little-endian header. It is a temporary reference representation, not a standardized export format. Both exporter and decoder limit persistent weight/KV payload to 1 GiB; the exporter also limits per-tensor decoded and packed buffers to 512 MiB. Temporary activation/allocator memory is not included. Do not use the expanded format for large models or production; it deliberately does not preserve quantized execution.

```sh
cmake --build build --target strato-decode
cargo run --release --manifest-path rust/strato-model/Cargo.toml --locked --offline --bin strato-export-decoder -- model.gguf 64 > reference.bin
./build/strato-decode reference.bin 4 1 2 3
```
The caller must validate model provenance and delete partial output if export fails. The decoder takes explicit token IDs and emits JSON token IDs; it does not tokenize or render natural language, apply chat templates or automatically stop at model-specific EOS. CI now runs a synthetic GGUF end-to-end bridge test and attempts token generation with the pinned SmolLM2 fixture in full hosted comparison CI. Until these runs pass, real-model support remains unqualified. The generated token IDs are a smoke test, not a parity or speedup benchmark. Next: verify real-model compatibility and independent logits/token parity, tokenizer and chat templates, memory-mapped direct quantized kernels, physical GPU execution.

## Text reference and tokenizer qualification
The dependency-free Rust ByteBpe reference reads bounded GGUF tokenizer tables and explicit special-token metadata for GPT-2 and SmolLM pretokenizer variants. It implements the byte alphabet, ranked pair merges, distinct SmolLM single-number splitting and decoding. The expanded UTF-8 pretokenizer uses pinned Unicode 15.0.0 General_Category L*/N* ranges and White_Space, keeps original UTF-8 bytes without normalization, and limits input to 16384 bytes and each pretoken to 1024 bytes. Sparse model vocabularies may not represent every input; those inputs fail explicitly. The table is reproducible with Python 3.12 using tools/generate-tokenizer-unicode.py --check. Raw-text input never parses special tokens; the separate explicit ChatML mode is described below. It rejects unsupported variants, malformed tables and input rather than silently falling back. The decoder CLI accepts an optional --eos=ID; reference_text.py reads the declared EOS, applies the tokenizer BOS policy and returns generated token IDs and decoded UTF-8 text. Truncated UTF-8 sequences are represented by replacement characters. Only the single declared EOS is handled, not every model-specific stop token. The reference expands weights to FP32 and reloads for each invocation; not production throughput.

```sh
cargo build --release --manifest-path rust/strato-model/Cargo.toml --locked --offline --bins
cmake --build build --target strato-decode
printf %s 'The capital of Italy is' | python3 tools/reference_text.py model.gguf --rust-bin rust/strato-model/target/release --decoder build/strato-decode --context 64 --new-tokens 8
```
The model must be a reviewed immutable local GGUF. Use only supported architecture/tokenizer combinations; the above is an experimental invocation, not proof of quality. The synthetic bridge now tests text round-trip and generation. Hosted full CI attempts actual SmolLM2 text generation and compares tokenizer IDs for 14 ASCII, accented multilingual and mixed-whitespace prompts with the pinned llama.cpp /tokenize endpoint. These tests are separate from logits/quality and performance qualification. The widened tokenizer corpus passed all 14 cases in full CI 49922090251. Broader model support and further kernel work remain next steps.

## Packed CPU reference (STRDEC2)
The optional `--packed` exporter preserves original GGML matrix payloads instead of expanding the entire model to FP32. The native decoder uses a common Transformer execution path for packed and FP32 weights. F32, F16, BF16, Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q4_K, Q5_K and Q6_K are accepted. Each projection expands only a fixed-size block (at most 256 floats) into a stack buffer; embedding rows and normalization vectors are decoded separately. Accumulation uses double precision and produces FP32 activations. All payload sizes, matrix shapes, finite values and KV allocations are checked. STRDEC1 remains available as the FP32 numerical reference. The 1 GiB persistent payload ceiling remains; allocator/temporary memory and the private temporary model file are not included. Individual exporter reads are limited to 512 MiB. An opt-in AVX2 candidate for selected formats is described below. No mmap, GPU acceleration or persistent model residency yet.
```sh
cargo build --release --manifest-path rust/strato-model/Cargo.toml --locked --offline --bins
cmake --build build --target strato-decode
printf %s 'The capital of Italy is' | python3 tools/reference_text.py model.gguf --rust-bin rust/strato-model/target/release --decoder build/strato-decode --context 64 --new-tokens 8 --packed
```
The command reports actual weight and KV payload bytes and load-plus-generation wall time (not peak RSS, TTFT or decode throughput). A 256-value Q4_K block uses 144 bytes versus 1024 FP32 bytes; Q6_K uses 210 bytes. Actual whole-model ratios depend on tensor mix. Tests cover known block values, invalid inputs and synthetic Q4_0 generation equivalence. Full comparative CI attempts token parity on the same pinned pretrained GGUF between the two native paths. This is not independent logits parity or comparative speed qualification; scalar unpacking may be slower than FP32. New tests require CI verification.

The hosted comparison at commit a606618f failed before native inference because tensor index 3 used an unsupported numerical type. The exact type was not recorded. Added Q4_1, Q5_0, Q5_1 and Q5_K to both Rust and C++ paths and enhanced tensor name/type diagnostics; whether this resolves the pinned model remains to be verified by the next full CI.

## Pinned actual-model qualification checkpoint
Full comparison [49873365488](https://github.com/desalvo/stratotensor/actions/runs/49873365488), commit d6d5b5a89a7657f87186e8b8a65da96548d0510e, completed the real GGUF scan and the native reference/packed token-ID path. Verified artifact `strato-packed-parity.json`: both output [198, 2, 198, 1] from token IDs [1, 2, 3]; weight payload 538060032 vs 103668480 bytes, KV payload 2949120 bytes each; single load-plus-generation wall times 1.00807 vs 3.50615 seconds. The packed scalar path is slower in this observation. This is internal parity only, not text quality, independent llama.cpp logits parity or speedup. The job stopped at the tokenizer with missing byte token. The sparse-vocabulary correction now merges alphabet symbols before resolving terminal IDs, allows unused missing byte symbols and fails explicitly if consumed bytes cannot be represented. Printable ASCII scope and external parity gate unchanged; new Rust implementation requires CI verification.

## Successful pretrained text and tokenizer parity
Full hosted comparison [49900826641](https://github.com/desalvo/stratotensor/actions/runs/49900826641), commit f4d2000ba4c4bdc5d24171a3345b6ca7c6626489, succeeded (physical runner skipped). Verified artifact 17046304365: the native FP32 path completed the prompt `The capital of Italy is` with eight generated token IDs [7268, 30, 198, 198, 504, 3575, 282, 4649], decoded as ` Rome.\n\nThe capital of France`; all six ASCII tokenizer cases exactly matched the pinned llama.cpp. FP32 and packed token-ID smoke produced identical four tokens and 538060032 / 103668480 bytes of weight payload. This is actual pretrained offline inference on the pinned model, not broad quality, speed or logits qualification. The comparators executed on CPU; no measured superiority over Ollama or llama.cpp.

## Explicit packed AVX2 candidate
`strato-decode --packed-kernels` reports availability; `--packed-kernel=avx2` requires STRDEC2. The text wrapper accepts `--packed --packed-kernel avx2`. Default remains scalar. On supported x86 GCC/Clang, Q4_0, Q8_0, Q4_K, Q5_K and Q6_K use direct AVX2 unpack, FP32 dequantization and FP64 dot-product reduction, with no full matrix expansion or quantized-activation approximation. Other GGML types fall back to scalar. Unsupported CPU/compiler combinations reject the explicit AVX2 request. Binary16 normal conversion is bit-exact and subnormals remain exact; exhaustive 65536-pattern test plus varied scales, randomized multi-row tests and overflow validation. Vector accumulation order differs from scalar; do not assume bitwise parity universally. `strato-packed-bench` reports paired median synthetic matrix-vector timings; no cross-engine speed claim. `load_seconds` and `prefill_and_generate_seconds` separate weight loading/validation from prompt and token execution, not isolated decode tokens/s. Full hosted comparison now adds packed scalar/AVX2 text generation, internal ID parity, and strict single-prompt greedy token parity with pinned llama.cpp /completion. No independent full-logit test, GPU/AVX512/NEON GGML optimization or arbitrary chat-template support yet. See the qualified single-prompt results below.

Hosted synthetic candidate report [49919322925](https://github.com/desalvo/stratotensor/actions/runs/49919322925) artifact 17053798926: all five GGML forms succeeded with zero observed maximum absolute output error (paired median, 768 × 1536, eight matvecs per trial, five trials). Scalar/AVX2 time ratios Q4_0 7.3x, Q8_0 8.4x, Q4_K 9.0x, Q5_K 8.2x, Q6_K 14.2x. Isolated projections only; see the completed real-model comparison below. Bootstrap 49919322835 passed, including sanitizer and native/Rust bridge.


## Completed full hosted AVX2 comparison

Run [49919322925](https://github.com/desalvo/stratotensor/actions/runs/49919322925) on f50406a0a3044faf3719ed1276b4d5fcfde13668 succeeded. Verified artifact 17055397612, SHA-256 649394a5cf19ce80383b6f0f8a769ac36b171edca29ee07aae5c70785cf6968d. On the single prompt “The capital of Italy is”, all three native modes and the pinned llama.cpp returned the same eight greedy IDs [7268,30,198,198,504,3575,282,4649]; 6/6 original ASCII tokenizer cases matched. Timing (seconds, one shared hosted CPU observation):

| Native mode | Load | Prefill + generate | Weight payload bytes |
|---|---:|---:|---:|
| FP32 | 0.405749 | 2.65623 | 538060032 |
| Packed scalar | 0.220257 | 4.33322 | 103668480 |
| Packed AVX2 | 0.218425 | 2.80919 | 103668480 |

Packed AVX2 is 1.54× faster than packed scalar for prefill + generation in this observation, still slightly slower than expanded FP32 in that phase. Weight payload is ~80.7% smaller; this is not peak RAM. No broader logits parity, physical accelerator or cross-engine performance conclusion is warranted. The next comparison expands tokenizer inputs without changing the generation prompt.

## Explicit SmolLM ChatML reference

The complete hosted comparison [49922090251](https://github.com/desalvo/stratotensor/actions/runs/49922090251) for 18dfbf937214ee682144b9c375f58f3fefdb2ccd verified 14/14 UTF-8 tokenizer cases and the original eight-token independent greedy smoke. The verified artifact 17056376828 has SHA256 c9be1bdf418f4e536862e7dbb2eea594b6ea4f500b6ab1a6e44103c35cf34127. Results apply only to the pinned SmolLM2 fixture and observed prompts, not all languages/models.

An explicit offline conversation mode accepts JSON messages from stdin and validates both JSON and the bounded STRCHAT1 native frame. Use a reviewed SmolLM-compatible instruct model containing distinct special ChatML marker IDs with declared EOS equal to the end-of-turn marker. Supply a nonempty explicit system message, alternating user and assistant messages, and a final user message. The tokenizer inserts special IDs directly and applies BOS once. Message content is encoded as literal text; reserved ChatML delimiters in a message are rejected. No model-supplied Jinja processing, model-specific default system prompt, tool roles, automatic template detection, conversation storage or remote service.

```sh
printf '%s' '[{"role":"system","content":"Rispondi in italiano."},{"role":"user","content":"Qual è la capitale d Italia?"}]' |
  python3 tools/reference_text.py model.gguf \
  --rust-bin rust/strato-model/target/release --decoder build/strato-decode \
  --context 128 --new-tokens 16 --packed --chatml
```

JSON input is limited to 128 KiB; rendered conversation to 16 KiB, 32 messages and 1024 bytes per pretoken, plus the existing prompt-token/context budget. The output JSON identifies prompt_format as smollm-chatml and includes token IDs, decoded UTF-8 text, payload and timing. It stops on the model-declared EOS or token budget. The Python wrapper invokes local binaries using argument arrays, not a shell. Unsupported markers/metadata, malformed messages, roles or frames fail closed. These controls distinguish message framing from application-level authorization or prompt injection defenses.

The bridge CI uses a synthetic chat vocabulary to verify exact marker IDs and raw-text isolation. Full comparative CI compares three explicit conversations with pinned llama.cpp /apply-template + /tokenize and four greedy generation IDs on one conversation. These are new gates and require a successful hosted result before external parity is claimed.


Full hosted comparative run [49924705555](https://github.com/desalvo/stratotensor/actions/runs/49924705555) passed. Verified artifact 17056898131, SHA256 ed43d8bb8d5ff2e1e0e88cedc11a270b5a30760f68a92188f0f269d091b44aa1: 14/14 plain UTF-8 prompt parity, 3/3 ChatML prompt parity (28, 32, 44 model tokens) and identical four greedy IDs [504,1296,4683,281], decoded as 'The three colors in'. Single pinned model and finite prompts only; no general chat or quality qualification.

## Resident worker candidate

`strato-decode reference.bin --worker [--eos=ID] [--packed-kernel=scalar|avx2]` loads once, emits a STRWORK1 readiness JSON line, then accepts bounded lines `NEW_TOKENS PROMPT_ID ...`. Each result is one JSON line; resident=true and load_seconds=0 are per-request fields, not total startup cost. Readiness reports startup load and weight/KV payload. Context max 4096, new-token max 256, strict maximum line 65536 bytes. Semantic errors reset the decoder and emit a generic error; oversized or incomplete frames terminate the worker. Requests are serial, independent and reset logical KV state after use; no prefix caching, session reuse or physical memory zeroization claim. CLI one-shot output remains compatible (additional resident field). The separate [loopback reference service](reference-service.md) snapshots and verifies the local GGUF, exports once, starts the worker and tokenizes each request against that private snapshot. Actual HTTP resident parity is a new full-CI gate; local FP32/packed synthetic worker tests pass.

## Hybrid HIP projection candidate

See [HIP preview](hip-preview.md). The optional gfx1151 binary offloads packed matrix-vector projections, while the CPU retains attention and KV. Host numerical parity is not physical GPU qualification.
