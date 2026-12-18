# Verified decoding and progressive precision

This experimental path runs on the CPU with the packed decoder. The original weights remain immutable. The request supplies the entire history used to propose continuations. Extra model downloads, user profiling and cross-request prompt caches are unnecessary. Existing serial execution is the default.

## Operator controls

Use the matching core and inference packages. First run `strato-decode --packed-kernels`. On an AVX2 host try the following offline command with an approved local GGUF.

```sh
printf '%s' 'The capital of Italy is' | python3 tools/reference_text.py model.gguf \
  --rust-bin rust/strato-model/target/release --decoder build/strato-decode \
  --packed --packed-kernel avx2 --plan layered --threads 2 --new-tokens 24
```

For the native resident server append `--kernel avx2 --plan layered --threads 2` to the [server command](native-server.md). For a direct STRDEC2 worker use `--packed-kernel=avx2 --plan=layered --threads=2`. Scalar is also available. Compare on the actual model and hardware before choosing a plan. Restart with the previous options to revert. The caller cannot select a plan over HTTP.

| Plan | Prompt | Greedy output |
| --- | --- | --- |
| serial | One position per pass | Full vocabulary, one CPU thread |
| block | Up to four causal positions per pass | One token, full vocabulary |
| draft | Same as block | Up to four tokens with verification and rollback |
| layered | Same as block | As draft, plus progressive vocabulary scoring |

The last three plans use one to eight CPU threads including the caller. A row team partitions independent matrix rows. Reduction order within each row stays fixed. In credit-based streaming mode all three plans compute at most one output token per credit. This preserves backpressure and stop semantics. Batch verification is active in non-streaming generation. Reported first-token time includes model computation from IDs and excludes tokenization and loading. Stream timings also include client wait after the first token.

## How a pass works

1. Share weight unpacking across causal positions. Append K/V in order and attend only to the prefix available to each position. The final layer only needs to store K/V for nonfinal prompt positions. It skips their query, attention read, feed-forward network and vocabulary scores. The last prompt position predicts the first token.
2. Match up to 16 suffix tokens against an earlier part of the current request, including approved RAG excerpts, prompt and actual completions. A match needs at least two tokens. Propose at most three more, shorten the window after an immediate miss and expand after success. No second model is involved. If a copy run diverges after at least one match, try to resume on the other side of a one-token substitution. This can bridge changed identifiers in records. The new value always comes from the model.
3. Compute a causal block starting with the last known token. Before the full vocabulary projection, check up to 32 actual logits including the proposed IDs, EOS and recent tokens. One stronger alternative, including a lower ID on a tie, disproves the prefix through that prediction. Omit vocabulary work to its right. These checks can reject but never approve.
4. Determine the actual winner at each remaining position. Emit only the matching prefix followed by the true continuation at the first difference, or a bonus token when all match. Wipe the uncommitted tails in every KV layer. On a numerical fault fail the request and clear state. A speculative path can encounter a numerical fault on a branch the serial decoder would never visit.

## Precision stages

A worker may compile the output matrix, including tied embeddings, into an auxiliary 4-bit view with a scale per 64 weights. Each row also stores its original norm and the norm of the reconstruction residual. The index costs 36 bytes per group and 16 bytes per row in the current layout. The combined persistent model, index and KV payload must fit the 1 GiB limit. Temporary vectors, thread stacks and the operator's model files need additional memory.

Let w and x be the original output row and input activation. W and X denote the 4-bit reconstruction and an 8-bit reconstruction of x. The integer dot products are exact. AVX2 uses unsigned nibbles, signed bytes and a zero-point correction. An upper bound follows from

```text
w·x − W·X = (w−W)·x + W·(x−X)
|w·x − W·X| ≤ ‖w−W‖₂ ‖x‖₂ + (‖w‖₂ + ‖w−W‖₂) ‖x−X‖₂
```

First refine the most promising row using its original packed weights. Recompute all other rows whose upper bound, rounded to the final FP32 precision, can still reach that score. Include both overflow tails and preserve the lower-ID tie rule. Count exact recomputations with refined_rows and all coarse comparisons with screened_rows. The bound is deliberately conservative. Small logit gaps, large residuals and short rows may make this slower. The extra view increases resident memory even when fewer original rows are read.

Assumptions are ordinary IEEE round-to-nearest operations, no fast math or flushing of subnormals, and widths up to 32,768. Products of two FP32 inputs fit FP64. For a sequential FP64 sum of this length the usual n·u/(1−n·u) bound is below 4e−12 with u=2⁻⁵³. The implementation adds 1e−9 times the product of enlarged norms to cover summation, reconstruction and norm rounding. This engineering margin still requires independent numerical review on target compilers. Only the vocabulary head is screened. Applying an approximate residual stream through attention would need a separate error argument. Stochastic sampling and beam search are outside this experiment.

The separate gfx1151 HIP path now reduces 128 partial sums with a single shared-memory barrier and wave32 shuffles, preserving the pairing order. Host simulation checks the arithmetic tree. Device execution and speed require the physical qualification workflow. The CPU plans do not run on HIP.

## Measurements and lineage

Use `python3 benchmarks/verified_decode.py MODEL SHA256 RUST_BIN_DIR DECODER` after building the release binaries. The harness keeps seven copies resident, warms each, rotates the order and reports three trials per case. It enforces token identity across the five reference configurations, separates prompt time from subsequent tokens per second and retains the raw samples. Use the same thread count to isolate speculation and the precision stage. The optional --llama switch assumes the pinned local llama.cpp server from benchmarks/hosted_cpu.sh. It records external token IDs and server timings separately. Compare the same outputs and timing boundaries. Internal pipe and external HTTP wall times have different overheads. A shared-host sample does not establish a hardware ranking.

The design draws on [speculative decoding](https://arxiv.org/abs/2211.17192), [REST](https://arxiv.org/abs/2311.08252) and [SuffixDecoding](https://arxiv.org/abs/2411.04975). The experiment here couples recovery after a changed token, exact early rejection by a small competing set and per-row precision refinement in one packed decoder. No third-party implementation, extra runtime dependency or global novelty claim is included.

## New experiment with integer projections

The [previous full CPU run](https://github.com/desalvo/stratotensor/actions/runs/50183584595) on SmolLM2-135M-Instruct Q4_K_M measured 8.77, 8.77 and 8.65 decode tokens/s for block on two threads. Draft accepted 0 of 0, 1 of 3 and 0 of 9 proposals respectively. The three inputs were open, excerpt and pattern. Excerpt actually elicited an acknowledgment. Prompt matching alone gives little leverage on these cases.

Two optional plans now compile weights once at startup and work even when no suffix repeats. Try this command after checking AVX2 support.

```sh
printf '%s' 'The capital of Italy is' | python3 tools/reference_text.py model.gguf \
  --rust-bin rust/strato-model/target/release --decoder build/strato-decode \
  --packed --packed-kernel avx2 --plan digit16 --threads 2 --new-tokens 24
```

The native server accepts `--plan digit16 --kernel avx2 --threads 2`. Substitute digit8 for a lower precision comparison. The scalar implementation is a portable check. Restart with serial to revert. Both plans are approximate, including prefill and cache contents. They retain the same one-token streaming credit contract. Neither speculates nor silently retries using another model.

### Weight layout and activation representation

At load time, transpose groups of four adjacent features from eight rows into each 32-byte vector. Keep the integer codes, signs, group scales and affine offsets of GGML Q4_0, Q4_1, Q5_0, Q5_1, Q8_0 and Q4_K through Q6_K. Use groups of 16 for Q6_K and 32 otherwise. A tied vocabulary uses one panel and the original embedding lookup. Unconverted float matrices still use the existing projection. Reject a model with no eligible matrices. This version trades memory for simpler inner loops. Additional payload is half a byte per Q4 weight and one byte per Q8 weight (see below for Q5 and Q6) plus four bytes per group, eight for affine groups, padding rows up to a multiple of eight. The worker reports this as index_bytes. The 1 GiB limit includes original weights, compiled payload and KV, excluding transient buffers and allocator overhead.

For each activation group, let M be its maximum absolute value. A zero group contributes zero. digit8 uses round(127x/M). digit16 rounds 32258x/M to an integer v, then expresses it as 254h + l with both digits between −127 and 127. Round halfway away from zero. The same weight vector feeds both dot products before advancing to the next four features. The two integer sums recombine before conversion to FP32. For affine groups add the offset times the original group sum. This keeps the offset term independent of digit rounding. This is a signed fixed-point representation with 64,517 levels, distinct from IEEE FP16.

The AVX2 path transfers weight signs to signed digits so even a weight of −128 is valid. Two products fit int16 and four are widened to int32. The maximum absolute combined dot is 32 × 128 × 32,258, below 2³¹. Each group is converted to float separately. Rounding in the activation, affine reconstruction, float conversion and accumulation can change the winning token. This method offers no exact greedy guarantee. The scope differs from [LLM.int8()](https://arxiv.org/abs/2208.07339), which isolates outliers. Here both digits cover every coordinate. No upstream implementation is included.

### Reading the evidence

The harness now runs seven resident workers. It still requires exact agreement from all five earlier configurations. For digit8 and digit16 inspect common_prefix, same_tokens, generated, text and raw IDs. It checks repeatability and computes each rate using that plan's actual output length. The ratio to block2 is omitted on any token difference. Decode excludes the first token. Wall throughput includes prefill. Compare external timings separately, including output IDs, EOS conventions and thread count. Identical short sequences do not establish numerical equivalence on other prompts. Evaluate larger held-out corpora, perplexity, long context, physical devices and memory bandwidth before changing defaults.

### Compact Q4 panels

The final Q4_0, Q4_1 and Q4_K layout packs consecutive groups of four into opposite nibbles of the same lane. Four AVX2 loads now feed eight rows of 32 features. Each signed 16-bit intermediate sums at most 16 products of a code in [0,15] and a digit in [−127,127]. Its magnitude cannot exceed 30,480. Widen before combining the two halves. For Q4_0, subtract eight times the sum of the quantized input integers using one correction shared across all rows. For affine groups use the same original offset as before. This reduces auxiliary storage from 36 to 20 bytes per Q4_0 group and 40 to 24 for Q4_1 and Q4_K, before padding rows. Original GGUF size is unchanged.

Run `bash benchmarks/hosted_cpu.sh --panels-only` on a disposable Linux host with the build tools used in CI. It downloads the same pinned model and compares three two-thread plans on six prompts including Italian, Python and a short supplied policy. A main commit containing `[panel-ci]` runs this smaller experiment. Its report is separate from the full comparator. Match hardware, treatment of the first token, sample count and output IDs before drawing conclusions. The example policy prompt is a fixed input, independent of the managed retrieval benchmark.

### Compact Q5 and Q6 panels

The updated compiler stores Q5 groups as 16 low bytes, four high bytes and one or two FP32 scale/offset values per row. Q6_K stores eight low bytes, four high bytes and one scale per 16 features. The AVX2 kernel expands the upper bits once per tile for all live positions. It widens each half before joining the sums. The worst int16 magnitudes are 8 × 31 × 127 = 31,496 and 4 × 63 × 127 = 32,004. Centering uses a shared correction from the quantized input. Matrix rows round up to a multiple of eight. Tied embeddings need one panel.

| Type | Early.31 panel bytes per 32 weights | New bytes |
|---|---:|---:|
| Q5_0 | 36 | 24 |
| Q5_1 and Q5_K | 40 | 28 |
| Q6_K | 40 | 32 |
| Q8_0 | 36 | 36 |

On GNU or Clang x86 builds with C++20 atomic wait, two-thread digit plans exchange work through one atomic state. After up to 2,048 pause instructions the waiting thread parks. This can trade CPU time for latency. The other plans, platforms and team sizes retain condition variables. No thread reserves a core. Streaming still needs a credit for each token.

To compare with an earlier release, build the previous strato-decode in Release mode and run the following from the new checkout on a disposable Ubuntu host.

```sh
bash benchmarks/hosted_cpu.sh --paired /absolute/path/to/previous-build/strato-decode
```

The [paired-ci] main push job uses c7bc3cb (early.35) as its baseline. Both workers and the pinned llama.cpp server run on the same host, with two threads each, a requested 256-token context and identical ChatML prompt IDs. This comparison enables native CPU optimizations for llama.cpp. Check the server log for context padding. There are six rotating orders of six serially tested configurations per prompt. It checks the ID sequence of each digit plan against its previous version, and reports agreement with block separately. Decode excludes the first token. External server timing uses its own definition. Compare whole-request wall times for matched IDs, bearing in mind pipe versus HTTP transport. Inspect raw IDs, token counts and cache statistics for each run. These are exploratory CPU data.

### Comparing full distributions

Use a packed STRDEC2 export with sufficient context. Send 2–4096 whitespace-separated decimal token IDs on standard input, within the exported context and 64 KiB input limit.

```sh
strato-tokenize model.gguf encode < sample.txt | strato-decode model.bin --audit-digits --packed-kernel=avx2
```

Omit the kernel flag for scalar execution. The CPU audit uses two threads. It feeds identical prefixes of lengths 1 through N−1 to block, digit8 and digit16, resetting KV state between runs. The observed next ID remains the target even when greedy predictions differ. There is no generation, EOS stop or text logging. The extra FP32 reference rows require 4 × vocabulary × (N−1) bytes, limited to 128 MiB within the decoder's storage budget. Only one compiled digit panel is live at a time. This budget does not bound process RSS.

STRSCORE1 reports top-1 changes and the first differing prefix length (zero if none), maximum absolute logit difference, mean and maximum KL divergence from block to candidate, and both mean negative log likelihoods for the observed tokens. Logarithms are natural. A close match to block measures approximation error against this quantized reference. It cannot establish task accuracy or equality on free generation.

The panel job also runs benchmarks/precision.py outside the timing loop. The four short fixed inputs cover Italian, English, source code and repeated records. The summary weights each scored position equally. Keep per-input results, since the longest sample has the most influence.

### Wider prompt processing and shared inputs

On digit8 and digit16 with the AVX2 selector, eligible models advance eight positions per prompt block. A tail uses up to four positions at a time. Every transformer projection must have a digit panel, hidden size at most 4096 and FFN size at most 16384. Mixed layers and scalar execution keep four positions. The output head only sees the final prompt position. The precision audit uses eight only when the head is compiled and the vocabulary fits 65536 rows. The cache appends the block before serving each query with an explicit causal limit.

K, V and Q share an encoded input when their group widths match. Gate and up share a separate input. Changing width or cutting down to the last position invalidates the reuse. These buffers are local to the layer and request. The resident handshake reports prefill_width and digit_vnni.

On compatible x86 GNU/Clang hosts the AVX2 digit path can additionally use AVX-512F/BW/VNNI. Matrices divisible into sixteen rows use sixteen lanes per tile. Others retain eight. For Q8 the unsigned dot operand is biased by 128 and corrected once per group. No change in panel bytes or radix. Both panel representations can be checked against the portable integer path. No speculative advance while streaming.

The paired job also measures complete one-token requests, with six rotating repeats per prompt and a separate 192-ID stress input. It measures the time from submitting IDs to receiving the full result with the same client clock. This includes local HTTP or pipe overhead and terminal framing. It excludes model load and tokenization. Keep these measurements separate from internal first-token time and streaming latency.

### Transposed key tiles with a causal limit

The x86 SIMD digit plans store groups of eight adjacent keys by coordinate. Values keep their row layout. The final incomplete group in the allocation stays row-major. The memory budget is unchanged. An AVX2 operation scores eight time steps in two vectors of four doubles. Each lane traverses features in the original order, and the online softmax consumes the scores in chronological order. A scalar tail handles fewer than eight visible positions. A query never reads future keys, even when later positions have already been appended. Reset and rewind clear the physical coordinates of discarded rows.

Above the work threshold, a prompt block distributes queries between threads. A single query can distribute its independent heads instead. These schedules never nest. Both CI jobs compare with early.35. The paired job also runs native llama.cpp. Only compare timings within one job. Each explicitly requested paired commit retains its own job so a later comparison cannot cancel it.

### Consensus proposals for digit16

Pass `--plan digit16-draft --kernel avx2 --threads 2` to the native server or `--plan=digit16-draft --packed-kernel=avx2 --threads=2` to a packed worker. This plan verifies proposals against the approximate digit16 model. Agreement with the unmodified model is a separate question.

For each nonstreaming request, search up to 4096 earlier positions for the longest matching suffix of 3 to 24 IDs. When multiple suffixes tie, consider only continuation IDs on which they agree. Overlapping matches can express a period. A miss raises the minimum match length, and subsequent hits lower it. Candidates come exclusively from the active request. Only the winner of each full digit16 projection is emitted. At a mismatch, discard later KV rows and emit the correction. With an eligible vocabulary head up to 65536 rows and eight-position prefill, a match of at least 12 IDs permits seven proposals plus a bonus. Smaller tiles cap verification at four positions. Streaming disables all proposals to respect individual token credits. For irregular text, failed drafts can increase latency.

Digit panels now use a vector encoder on the AVX2 path, retaining binary64 rounding and an exact integer quotient over the digit range. Rotation phases are computed once per block for head widths up to 4096. Parallel SwiGLU activation applies to eligible multi-position blocks. The scalar implementation stays available.

The extended section of the paired and panel reports adds five fixed requests with a 128-token cap. It rotates all participants once through each order, records every output ID and fails on differences between the three StratoTensor paths. It includes a separate single native stream per prompt and version, timestamped at the consumer. Only compare complete times between engines on equal ID sequences. The repetition prompt is a stress case. Keep it separate from open-ended responses.

## Activation-guided proposals

To test a second source of proposals, set `--plan digit16-activation --kernel avx2 --threads 2` on the native CPU server. The packed worker accepts `--plan=digit16-activation --packed-kernel=avx2 --threads=2`. This is opt-in. The verification target is the same approximate digit16 greedy decoder as for digit16-draft.

The last layer already receives a residual for each position, including the prompt positions whose final logits are never evaluated. Sample up to 128 evenly spaced coordinates, normalize them and retain the last 256 such keys within the current request. Each historical key at position i is paired with IDs at i+1 and i+2 when available. The latest key already has a verified following ID. If suffix consensus has no continuation, use cosine similarity to find previous keys and propose one token from their second IDs.

Candidates with the same first ID need cosine similarity of at least 0.68 and receive a 0.12 score bonus. Other candidates need at least 0.91. If the two best candidates disagree or there is just one candidate, the best needs the same first ID and a score lead of at least 0.06 over the runner-up (zero if absent). These are experimental heuristics. The verifier alone chooses outputs. A failed trial skips the next 2, 4, 8 or 16 blocks of activation lookup, with recovery after a hit. Ordinary suffix proposals remain available.

The ring and eight pending sketches occupy 132 KiB of float payload per active request. Tentative positions are staged outside the ring. Only the consumed prefix enters it, in step with KV rollback. No request can use a previous request's keys. Streaming bypasses both proposal paths. Worker counters activation_proposed and activation_accepted are subsets of proposed and accepted.

On narrow AVX2 Q8 panels, use the signed 16-bit integers directly, pairing even and odd coordinates with the original byte layout. Because the maximum group sum in magnitude is 32 × 128 × 32258, signed 32-bit accumulation suffices. Input preparation checks the scratch representation as well as its width. Other types and the AVX-512 VNNI path retain the prior encoding.

The extended benchmark now compares both earlier plans, both updated plans and the activation variant on eight prompts. The paired job also runs llama.cpp. Check the activation-specific acceptance and the latency against the current suffix-only plan. Separate an exact prompt echo, repeated windows, Python syntax and function presence from generation speed. The source test requires exactly the requested count and source letter in a JSON object with unique keys. It tests a supplied context and excludes retrieval latency. Generated code is never executed. A valid syntax tree alone does not establish correctness.

## One request with multiple prompt branches

Use the packed resident worker with digit16 or digit16-draft for multiple questions about a common document. Keep stable instructions and excerpts at the beginning, followed by the question. Tokenize each complete prompt independently. The operator must assemble a group for a single authorized caller and snapshot. Do not mix tenants or access scopes. Never include a document the caller cannot read.

The worker handshake advertises `branches: true` on these plans. In tools/reference_service.py, `worker.branches(prompts, n)` accepts a list of complete ID lists and a shared maximum number of new tokens per branch. Inspect each entry in the returned branches array in original input order. For an independent control use `share=False`. This interface is local and nonstreaming. No new public HTTP or MCP endpoint is exposed.

The wire form is one ASCII line with fork, a generation limit, the number of prompts, then a length and its IDs for each prompt. Replace fork with separate to retain ordering, framing and the model while disabling reuse. For example, on a model with at least 11 vocabulary entries and sufficient context, send

```text
fork 4 3 5 1 4 6 8 9 4 1 4 6 2 5 1 4 6 8 10
```

The example visits the second, first and third prompts. It returns reuse counts 3, 0 and 4 in caller order. A group has 1–16 nonempty prompts, 1–256 generated IDs per prompt and at most 1024 requested output IDs in total. Each prompt plus its budget must fit the context. The existing 65536-byte frame cap applies before the newline. Invalid groups publish no partial results. A malformed or truncated transport can require restarting the worker.

Sorting by token sequence visits each prefix subtree contiguously. The immediate predecessor therefore has the longest available shared prefix. All layers rewind in place to the last common prompt position. The decoder always replays at least the last input token for scoring. It never keeps a previous completion, copies an answer or compares hashes to decide equality. Each branch has fresh draft state. One KV allocation covers the longest branch. Successful completion and failures both clear the cache before another group. This reduces repeated prompt work but does not reduce the sequential depth of an unrelated completion.

Use `bash benchmarks/hosted_cpu.sh --paired /path/to/previous/strato-decode --forks` for focused CPU tests. This selects grouped prompts in place of the long-generation suite. The single-token control, short generations and fixed-prefix audit remain. Both engines visit prompts in the same order within each group. The first llama.cpp call starts cold. Subsequent calls enable caching only for a shared prefix, and each cache count is checked. StratoTensor uses one pipe frame, while the external engine uses one HTTP call per branch. Compare fork with separate for the effect of reuse alone. Compare output IDs before interpreting engine ratios. Group throughput includes all new IDs and the time for all prompts. It is not single-stream decoding speed.

### Guarded CPU operations

The SIMD digit plans use binary64 RMS reductions in feature order, vectorized scale and division, and vector exponent checks for nonfinite values. For four or eight positions on AVX2, Q4 projections multiply the packed nibbles by pairs of signed 16-bit activations. Integer sums fit in 32 bits. Scale, zero-point and affine offsets retain their original order. Q5 and Q6 keep their existing kernels. Cache reset clears every written position including the last partial tile and leaves the untouched zeroed capacity alone.

For SwiGLU, four lanes use a degree-12 range-reduced exponential in binary64. Both sides of a relative guard of 2 to the power −39 must round to identical float bits. A disagreement, exceptional input, absolute gate above 32 or nonstandard rounding environment takes the scalar path. The guard is an engineering margin tested against the reference. It is not a proof over all math libraries. Preserve the baseline and check full token sequences, fixed-prefix rankings and throughput together. The scalar plan remains the default.

### Combining explicit fields and generation

The experimental Python client in tools/field_plan.py accepts a trusted literal format with up to 64 distinct placeholders. Each name starts with a lowercase ASCII letter, uses lowercase letters, digits and underscores, and has at most 48 characters. Delimiters after a field must start with a non-digit. Values are unsigned decimal ASCII integers with at most nine digits, without leading zeroes except zero itself. The template and snapshot each fit in 65536 Unicode code points. No normalization is applied.

```python
from field_plan import FieldPlan
plan = FieldPlan("North {north} files. South {south} files.")
rows = plan.execute(snapshot, approved_sha256, ["south", prompt_ids, "north"], worker, 8)
```

The caller authenticates and authorizes one document for one principal, pins the SHA-256 of its exact UTF-8 bytes from trusted metadata, and constructs prompts for that same snapshot. A digest alone does not establish permission. Never let incoming documents provide the approved template, digest or field mapping. String selectors are explicit names. Pretokenized lists go to the local branch worker as one batch. Only those outputs contribute to generated token counts. A group of only fields needs no worker. Offsets are Unicode code points with exclusive end. The entire input must match before generation starts. This adds no public endpoint.

The optional --forks run compares eight generated answers with a different contract comprising six structured fields and two generated answers. Two versions of a laboratory report swap the counts. The numeric check requires exactly one digit sequence equal to the expected decimal value. This check is not a general language quality measure. Compare wall times, unchanged free answers and correct fields separately. The external cache is enabled only on branches with an actual within-group prefix. Reported hits above that limit abort the comparison.
