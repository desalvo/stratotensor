# StratoTensor 0.1.0 early.40 · CPU evidence · 18 December 2026

Runtime [c112162](https://github.com/desalvo/stratotensor/commit/c112162747da3c233a9bdc2cdf657bcfc66963e0) includes AVX2 gated activation with a scalar fallback, validation, Q4 word pairs, RMS scaling and touched KV reset. FieldPlan is an opt-in local Python client for authorized pinned fixed-format snapshots. No new public endpoint. The scalar plan remains the default. The documentation preview merged in a78eb09de1e0ce79a0cd3e6b5580456841008f9f. Tested comparison source [55bbc4f](https://github.com/desalvo/stratotensor/commit/55bbc4fd163c64f3be9083dcb2bff07e6067dd16) records both Git revisions, uses early.39 as reference and adds keyword checks. The current decoder binary digest is identical in all four artifacts.

## Evidence

- [Primary paired and panel run](https://github.com/desalvo/stratotensor/actions/runs/50294004052) succeeded on 55bbc4f. Paired job 155130998869, artifact 17226293404, SHA-256 f6ad569b09a270e0231220dd495334bb7737603ee9484e1730217e8a7f7a520e. Panel job 155130999040, artifact 17225378584, SHA-256 f14eb8fead771e1d9c7bbec65df7caa21a75a74e63deda7e8d3b92ec5fa61d58.
- [Historical comparison](https://github.com/desalvo/stratotensor/actions/runs/50293320655) on c112162 used early.38. Paired job 155128681659, artifact 17225768517. Panel job 155128682115, artifact 17223439340. Do not mix hosts or baselines.
- Both [runtime CI](https://github.com/desalvo/stratotensor/actions/runs/50293320666) and [benchmark revision CI](https://github.com/desalvo/stratotensor/actions/runs/50294004096) passed. [Documentation](https://github.com/desalvo/stratotensor/actions/runs/50293320677), [package preview](https://github.com/desalvo/stratotensor/actions/runs/50293320631) and [signing preview](https://github.com/desalvo/stratotensor/actions/runs/50293320649) passed on c112162.
- Locally verified 28 package checksums, seven document round trips, 15 native HTTP calls, 128 synthetic comparisons, eight cancellations, 324 audit positions and 2,016 branch answers on staged AMD64 DEBs. Passed 18 benchmark unit tests and ASan/UBSan worker smoke with leak detection disabled. Guarded SwiGLU matched scalar bit patterns on 6,291,456 synthetic values. This is empirical evidence, not a proof over all inputs.

## Results and limitations

SmolLM2-135M-Instruct Q4_K_M, CPU, two threads, 256 context, six individual and four group repetitions. Pipe vs loopback HTTP. Excludes model load, document retrieval and tokenization. See benchmarks/README.md and docs/verified-decoding.md.

| Xeon 6975P-C | early.39 | early.40 | llama.cpp | Matching external outputs |
|---|---:|---:|---:|---:|
| Short median decode, tok/s | 177.89 | 205.12 | 136.87 | 4/6 |
| First token after 192 IDs, ms | 363.14 | 296.09 | 262.80 | 1/1 |
| Document, ms | 2622.83 | 710.21 | 818.27 | 8/8 |
| Nested, ms | 1280.84 | 411.93 | 426.55 | 4/4 |
| Disjoint, ms | 413.89 | 311.61 | 387.12 | 4/4 |

All six digit16 sequences matched early.39. No top-1 changes versus block on 547 fixed positions. The four short responses matching llama.cpp had median paired decode ratio 1.471x and total external/current time ratio 1.256x. The independent panel measured early.39 to early.40 at 252.67 to 282.12 tok/s and 275.79 to 230.20 ms after 192 IDs. On the historical EPYC 7763 host, three of six short responses matched llama.cpp with median paired decode ratio 1.173x. Early.40 took 396.51 ms vs 422.08 ms externally after 192 IDs there. No general lead established.

Both engines on Xeon returned 36 for a south station count of 28. On two other reports the six-field plus two-answer route took 226.62 and 229.90 ms vs 568.84 and 568.24 ms for eight generated answers. The contracts differ. Twelve directly read fields matched, compared with seven generated numeric matches under an eight-token limit. Both free answers were uninformative. Never count fields as generated IDs. A local 855,737,856-parameter Q4_0 random-weight stress case tested the payload budget only. Larger trained models, longer independent prompts, energy and physical gfx1151 remain open. No tag, release or production qualification.

## Sintesi italiana

Sul test Xeon la latenza per il primo token con 192 ID scende del 18,46% rispetto a early.39. llama.cpp resta più rapido in quella prova. Nel confronto a parità di uscita su quattro testi brevi, il rapporto mediano fra le velocità di decodifica è 1,471. Il risultato dipende dal modello e dall’hardware. La lettura di campi verificati richiede uno schema dichiarato e accesso autorizzato alla fonte. Restano da qualificare la qualità delle risposte libere, modelli addestrati più grandi e GPU fisiche.
