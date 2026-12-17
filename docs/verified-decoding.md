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

Use `python3 benchmarks/verified_decode.py MODEL SHA256 RUST_BIN_DIR DECODER` after building the release binaries. The harness keeps five copies resident, warms each, rotates the order and reports three trials per case. It enforces token identity across plans, separates prompt time from subsequent tokens per second and retains the raw samples. Use the same thread count to isolate speculation and the precision stage. The optional --llama switch assumes the pinned local llama.cpp server from benchmarks/hosted_cpu.sh. It records external token IDs and server timings separately. Compare the same outputs and timing boundaries. Internal pipe and external HTTP wall times have different overheads. A shared-host sample does not establish a hardware ranking.

The design draws on [speculative decoding](https://arxiv.org/abs/2211.17192), [REST](https://arxiv.org/abs/2311.08252) and [SuffixDecoding](https://arxiv.org/abs/2411.04975). The experiment here couples recovery after a changed token, exact early rejection by a small competing set and per-row precision refinement in one packed decoder. No third-party implementation, extra runtime dependency or global novelty claim is included.
