# StratoTensor ggml on gfx1151

## How to qualify the direct plugin

Install matching Early server and plugins. The reference server is built first from b13414. The temporary builder verifies the pinned upstream argument reduction source before substituting the [StratoTensor implementation](../src/ggml_greedy.cu) for the direct binary. It checks the reference binary digest again after linking. No changes are made to the upstream checkout or published llama.cpp server.

1. In /etc/sysconfig/stratotensor-studio set STRATO_GGML_GREEDY=verify, restart stratotensor-studio and run a single ggml benchmark. Every decision, including EOS, must match a strict host scan of the same logits. Failure stops this worker. This diagnostic transfers the full scores. Its timing is unsuitable for ranking.
2. Repeat with STRATO_GGML_GREEDY=0 for host selection and 1 for the new default graph selection. Restart after each change. In graph mode the single-output sampler exposes only one 32-bit ID per decision. On GPU the first stage scans contiguous stripes in up to 256 groups. A second block reduces at most 2 KiB of partial results. A single block suffices through 8192 scores. The direct GPU worker checks for a dispatch before returning the first result.
3. Select **Compare installed engines** in Benchmarks. Keep the CPU thread setting fixed. Studio discards one warmup, ranks median wall time over three more calls and rejects mismatched text digests, stop reasons and token counts. The clock includes tokenization, generation and output conversion, plus local transport where applicable. Model load is excluded. No benchmark gets a chat prefix. No private chat output is fingerprinted. If a profile fails parity check the separate results before drawing conclusions.
4. For interactive latency open a managed chat, send a long prompt then append a short question. Check the reused token count. The worker keeps one in-memory sequence for a matching session and chat. The controller supplies an opaque key. Only an exact extension of the previous tokenized prompt within five minutes qualifies. Compare every token, remove divergent KV entries and evaluate at least one new position. On mismatch, missing scope, failed trim or expiry the next call clears the sequence. Idle expiry limits reuse and does not imply immediate memory erasure. STRATO_GGML_PREFIX=0 disables reuse. In RC21, scoped reuse defaults to off for Qwen3 4B and Qwen4 35B A3B on gfx1151 ordinal 0. The isolated field kit opts in and compares complete interior batches against full prefill. The 35B also requires an exact append and a bounded state snapshot. Different batch boundaries can affect floating-point results.
5. For the independent native HIP worker use STRATO_HIP_LANE8=0 to disable the new eight-weight Q4_K/Q6_K candidate. On gfx1151 each shape gets warmup and three trials per candidate. Switching requires a median improvement above 3%. Submit and host synchronization are separate elapsed intervals. The wait includes GPU computation and queue time.

## Baseline before this change

Field report, 20 December 2026. Device gfx1151 ordinal 0, eight CPU threads where displayed. Both models use Q4_K_M. No build ID, warmup history or output IDs were supplied. Rates are as reported. API prompt processing and time to first generated token are different measurements.

| Model | Engine | Input / generated | Total ms | Tokens/s | Prompt or first token ms | Decode tokens/s |
|---|---|---:|---:|---:|---:|---:|
| Qwen3-4B | llama HIP | 31 / 32 | 470 | 68.02 | prompt 46.1 | 73.27 |
| Qwen3-4B | ggml HIP | 31 / 32 | 519 | 61.68 | first 94.0 | 72.98 |
| Qwen3-4B | native HIP | 31 / 32 | 4017 | 7.97 | first 1550.6 | 12.57 |
| Qwen3-4B | native digit16 | 31 / 32 | 1900 | 16.84 | first 340.7 | 19.88 |
| Qwen3-4B | native CPU | 31 / 32 | 5996 | 5.34 | first 1910.6 | 7.59 |
| Qwen3-4B | llama CPU | 31 / 32 | 1481 | 21.61 | prompt 270.1 | 25.64 |
| SmolLM2-135M-Instruct | llama HIP | 28 / 9 | 67 | 134.80 | prompt 43.7 | 367.63 |
| SmolLM2-135M-Instruct | ggml HIP | 28 / 8 | 139 | 57.39 | first 109.2 | 231.54 |
| SmolLM2-135M-Instruct | native HIP | 28 / 9 | 174 | 51.68 | first 101.9 | 110.77 |
| SmolLM2-135M-Instruct | native CPU | 28 / 9 | 58 | 155.18 | first 27.4 | 261.35 |

Both offload profiles reported 37 layers and 2375.9 MiB on Qwen3 and 31 layers and 98.9 MiB on SmolLM2. Native Qwen3 reported 15,656 projections, 4784/4784 wave32 launches and 3586.2 ms for launch plus synchronization. Mapped input and host copy took 2.3 and 7.1 ms. Native SmolLM2 reported 7569 projections, 258/1209 wave32 launches and 148.5 ms for launch plus synchronization. Mapped input and host copy took 0.2 and 0.6 ms. These are hardware startup and execution observations. Output equivalence is unknown.

## Controlled local test

Run python3 -IB tests/ggml_direct.py /path/to/strato-ggml. A synthetic one-layer Q4_0 model on two CPU threads repeated 1056 input tokens with eight generated tokens. The continuation reused 1031 positions including seven decoded output positions. Seven warm paired measurements with optimized CPU ggml yielded median worker times of 2.55 ms with reuse and 33.01 ms with full prefill. The test compares generated bytes and covers scope changes, edits, 512-position boundaries, context recovery and ties. This is a deliberately high-overlap case with tiny weights. It cannot predict GPU throughput or first-call latency.

## Prova su Strix Halo

In /etc/sysconfig/stratotensor-studio usare STRATO_GGML_GREEDY=verify per controllare ogni scelta, poi 0 e 1 per confrontare CPU e grafo a parità di modello e thread. Riavviare stratotensor-studio a ogni modifica. In Benchmarks scegliere **Compare installed engines**. La classifica usa tre chiamate dopo il riscaldamento e richiede parità di testo, conteggi e arresto. Per la cache usare due turni della stessa chat autenticata entro cinque minuti. Studio indica quanti token ha riusato. STRATO_GGML_PREFIX=0 disabilita il riuso. Nella RC21 il riuso è disattivato per impostazione iniziale su Qwen3 4B e Qwen4 35B A3B sul dispositivo gfx1151 numero 0. Il kit isolato abilita il confronto sui blocchi interni completi. Il 35B richiede anche una continuazione esatta e una copia dello stato entro il budget. I tempi della tabella precedono le modifiche. Servono nuove misure sulla GPU per quantificarne l’effetto.

## Batched verification on the direct worker

In Benchmarks select the direct ggml GPU and use **Compare ggml sampling**. Start with a device check against host greedy selection, then compare host, graph and lookahead after warm-up with three measured calls each. Compare elapsed time only when generated counts, finish condition, output digest and GPU layer counts agree. For normal use the experimental setting is `STRATO_GGML_LOOKAHEAD=1` in `/etc/sysconfig/stratotensor-studio` followed by a service restart. Leave it off until the chosen model and backend pass. A change in the batch can change the rounding of nearly tied logits.

A private request supplies the history. Decimal runs use finite differences up to degree three with extra observations. Repeated templates can copy earlier fields or advance a field. A bounded fallback samples empirical continuations with a reproducible seed. No candidate bypasses the model. One causal pass checks up to seven candidates. A single device reduction can handle eight rows. Accept the contiguous matching prefix, emit the first correction or a bonus and remove the uncommitted KV suffix. Back off after poor proposals. Counters separate passes, accepted tokens and proposals.

### CPU experiment only

Five series of tests/ggml_direct.py on the local optimized CPU worker, with 32 output tokens on a tiny synthetic model. Values are median ratios of paired timings against greedy graph decoding. The earlier series preceded the numeric and sampling additions. The range is for total time ratios in the final series.

| Generated structure | Earlier overall / decode | Final overall / decode | Final overall range |
| --- | --- | --- | --- |
| Regular stride | 2.865× / 3.459× | 3.029× / 3.516× | 2.545–4.773× |
| Repeated text | 3.015× / 3.615× | 2.469× / 3.008× | 2.060–3.892× |
| Irregular | 0.997× / 1.004× | 1.064× / 1.091× | 1.055–1.179× |

The first two cases needed five verification passes after the initial decision, the third needed 28. These very short runs are noisy. There is no gfx1151 speed claim. In a separate controlled 10,000-step sampling test with 16 equally likely symbols the stochastic predictor abstained throughout. With one dominant symbol it got 6,294 of 7,763 attempts right. The simple modal choice got 8,124 of 10,000 right. The data do not establish an advantage for Monte Carlo.

Italiano · Confrontare prima i token della GPU con il riferimento, poi i tempi a parità di risultato. La verifica in blocco riduce le scansioni sui testi ripetitivi. I dati della tabella provengono da un modello sintetico su CPU. La soglia del +200% su Qwen3 resta da provare su hardware reale.

## Interpreting the bottlenecks

On Qwen3 the two reported decode rates imply 424.8 and 423.1 ms for the 31 decisions after the first token. Only about 1.7 ms of the 49 ms wall-time difference is in that interval. Prompt evaluation and time to first token have different boundaries. Split tokenization, first graph execution, prefill, sampling and synchronization before attributing the remainder. For native HIP, 3586.2 of 4017 ms is launch plus wait, including device execution. Time individual submissions with HIP events and a trace before changing concurrency.

The 2375.9 MiB GPU model buffer is 2.491 GB. Under an illustrative one-buffer scan per token, 72.98 tokens/s implies 181.8 GB/s. The theoretical 256 GB/s at 8000 MT/s on a 256-bit bus would allow 102.8 such scans per second. A 3× target implies 545.4 GB/s or 2.13 useful decisions per scan even at peak. This is a bandwidth model. Buffer allocations include potentially unused tensors, caches may serve reads and the GPU shares traffic with other clients. Measure hardware counters on the actual machine. For a speculative block taking T ms including drafting, verification and correction, the break-even condition is more than 0.07298 × T emitted tokens per block. Tripling decode requires 0.21894 × T. Evaluate long-context KV bandwidth separately from these 31-token prompts.

Italiano · A parità di budget, il divario di Qwen3 rispetto al server di riferimento è concentrato prima del secondo token. Il tempo di lancio e attesa del motore nativo include anche il lavoro GPU. Per triplicare il decode del worker ggml bisogna ridurre i byte per token utile o verificare più token a ogni passaggio. Misurare il traffico reale e il costo delle proposte prima di scegliere il metodo.

## Separating execution, submission and blocked time

The new paths are experimental and off by default. Change one setting at a time in `/etc/sysconfig/stratotensor-studio`, restart the service and confirm the corresponding counters. Remove the setting to roll back. Restart between runs. Keep other GPU clients, power settings, model hash and prompt fixed. Compare warm medians and the first call separately. Check the same tokens, output digest, stop condition and prompt length. Rerun with event timing off for throughput.

| Setting | Engine | What to check |
| --- | --- | --- |
| `STRATO_HIP_PROFILE=1` | native gfx1151 | HIP event intervals around kernels. Instrumentation has a cost. |
| `STRATO_HIP_PIPELINE=1` | native gfx1151 | Candidate for single-token Q4_K and Q6_K. Compare with plain wave32 and grouped lane8. |
| `STRATO_HIP_FFN=1` | native gfx1151 | One host synchronization for the two kernels of a compatible feed-forward block. |
| `STRATO_HIP_GRAPHS=1` | native gfx1151 | Requires FFN. Check graph runs and capture failures. |
| `STRATO_GGML_KV=q8_0` | direct ggml | Request Q8_0 K and V with flash attention. Check accuracy independently at 32, 512, 2048 and 3968 prompt tokens with a 128-token cap. |
| `STRATO_GGML_LOOKAHEAD=1` | direct ggml | Observe decisions per pass and elapsed cost including rejected guesses. |

The persistent workgroups exist for one projection. At most 320 workgroups stride across rows. Each lane alternates two blocks of eight decoded weights so that the compiler can schedule independent work. Partial sums follow the reference order. For eligible projections the tuner retains the candidate only if its median wins by more than 3%. The count includes trials. Hardware counters are needed to determine actual register use, spills and memory overlap.

The optional native decoder runs the two SwiGLU projections and activation in one kernel. The second kernel reads the intermediate on the device. Both use a private stream and one host wait, with no CPU activation or intermediate round trip. Graph capture is bounded to 128 triples of resident addresses. Weight release invalidates the captures. Capture failure disables further capture attempts. Launch errors terminate the context. This path requires mapped input and output, lane8, wave32, enough workspace and all three supported projections in the same context. It applies to single-token steps. Prefill and mixed placements keep the existing path. The synthetic device probe compares five changing inputs against separate projections with a tolerance of 1e-5 times one plus the absolute reference. Transcendental implementations may differ across devices. Confirm greedy output on real models before enabling this in normal use.

Submission, blocking and readback are host intervals. The elapsed time between HIP events includes work on the stream and possible gaps. Do not add it to host wait. The direct worker reports tokenization and preparation outside its generation timer. The prefill call and first decision partition the time to first token. Backends may defer work until the result is read. Proposal time is included in pass time. After four ordinary passes are available, the worker temporarily stops proposing for 16 passes if four speculative blocks together cost more than 110% of the estimated ordinary time for the same number of decisions. This is separate from backing off on mismatches.

### Local trace analysis

With profiler support on the target host, isolate a single process and GPU. Replace the launch command below with the normal standalone benchmark invocation. Avoid tracing private chats. Keep raw traces local.

```sh
rocprofv3 --hip-trace --kernel-trace --output-format csv -- /path/to/bench 0 512
python3 -IB tools/hip_trace.py PID_hip_api_trace.csv PID_kernel_trace.csv
```

The analyzer merges overlapping kernel and synchronization intervals before measuring their intersection. It also reports gaps between the first and last kernel, and the median lag from a correlated launch return to kernel start, clipped at zero. Graph dependencies and earlier work can contribute to lag. A gap can contain copies, another process or untraced work. This trace alone cannot identify DRAM stalls. To test the bandwidth hypothesis measure read bytes and execution counters supported by the actual chip, then normalize by emitted tokens. See [AMD application tracing](https://rocm.docs.amd.com/projects/rocprofiler-sdk/en/latest/how-to/using-rocprofv3.html).

### Local regression evidence

With the cost guard and timing enabled, five CPU series on the same tiny synthetic tasks gave median overall/decode ratios of 3.382×/3.998× for stride, 3.417×/4.165× for copy and 1.016×/1.037× for irregular data. Each series compared 18 measured calls per mode. One preliminary irregular run was 0.750× overall. Small timings fluctuate. These ratios compare proposals against graph selection in this build. They do not measure an improvement over the previous release or over Qwen3. The compact cache passed synthetic continuation, context and output checks. Real Q8 attention performance and accuracy are unverified.

Italiano · Le opzioni sono indipendenti salvo i grafi che richiedono FFN. Provare una modifica alla volta e togliere la misura degli eventi per la prova finale. Il kernel unificato evita il ritorno alla CPU fra attivazione e proiezione finale. I gruppi di lavoro riusano le stesse corsie su più righe nella singola proiezione. La traccia distingue attesa CPU sovrapposta ai kernel e attesa esterna. Per misurare la saturazione della memoria servono i contatori fisici. In ggml il costo di preparazione è separato dalla generazione. La cache Q8 e la verifica di più token vanno qualificate separatamente su testi reali.

## Qwen3 4B Q4_K_M · 20 December 2026

Operator observations on gfx1151, eight CPU threads, 31 prompt tokens and 32 generated. Single observations with no output digests. Reported rates exclude some request work.

| Engine | Full call ms | Generation incl. prefill tokens/s | Decode tokens/s |
| --- | ---: | ---: | ---: |
| llama.cpp HIP fit | 470.9 | 68.03 | 73.35 |
| llama.cpp HIP | 484.7 | 66.11 | 73.40 |
| StratoTensor ggml HIP Q8 KV | 554.6 | 58.01 | 69.90 |
| Native HIP with event timing | 4259.2 | 7.84 | 12.21 |
| Native digit16 | 2403.1 | 14.35 | 16.62 |
| Native CPU | 5720.0 | 5.76 | 7.90 |
| llama.cpp CPU | 1481.4 | 21.61 | 25.27 |

The direct worker spent 103.08 ms in prefill and 5.07 ms on its first decision. It proposed no tokens. The fit reference reported 46.5 ms of prompt processing under a different timing definition. For native HIP, 3595.91 ms of GPU events overlapped 3657.1 ms of host wait. The 175 ms outside native generation needs separate measurement. Do not assign all of it to tokenization.

### Repeatable comparisons

In /etc/sysconfig/stratotensor-studio change one setting at a time and restart stratotensor-studio. Record startup, calibration, first call and median of five warm calls separately. Compare the same input, thread count, layer placement, budget, token IDs or output digest, and stopping reason. Keep the public workload separate from a held-out prompt set. Compare accuracy on the latter before enabling reduced precision. A 200% increase over 58.01 requires 174.03 tokens/s on the same measurement.

* Native BPE uses a framed resident process by default. STRATO_RESIDENT_BPE=0 restores separate processes. Check both encode and detokenization.
* STRATO_HIP_PRECISION defaults to accurate. On gfx1151, fast enables FP32 and turbo tests signed integer dot products with symmetric 32-element activation blocks for one position, FP32 for 2–7, and FP16 WMMA with FP32 sums for 8–16. Mapped input/output, wave32, lane8 and Q4_K or Q6_K are required. The FFN graph is disabled for these trials. Disable STRATO_HIP_PROFILE for throughput.
* Auto (STRATO_HIP_PRECISION=auto) checks one warmup and three timed comparisons per shape. After Early.56, only FP32 variants compete with FP64 in auto. INT8 and WMMA require explicit turbo. It requires over 3% lower median latency including packing and synchronization. Relative L2 error limits per projection are 0.0001 for FP32, 0.02 for INT8 and 0.005 for WMMA. Checks return reference results and count actual launches. These local bounds do not certify downstream tokens.
* Direct ggml prewarms 32 synthetic tokens and one decode at startup. STRATO_GGML_WARMUP=0 disables this. STRATO_GGML_KV=auto selects Q8 for prompts of at least 1024 tokens when available. It recreates the context on a switch. This threshold is a heuristic. Compare default and q8_0 separately.
* STRATO_GGML_LOOKAHEAD=1 checks new proposals from repeated transitions between piece classes or a 32-unit network with a 64-token online classifier. All learning is request-local and uses committed output only. Each new method proposes at most one token. The target checks every proposal. Compare against graph-only on the same cache format. Speculative batching can affect floating-point results.

### Riproduzione

Le misure singole della tabella precedono le modifiche. I tempi GPU e di attesa CPU si sovrappongono. Ripetere i test sullo stesso hardware e sullo stesso testo, controllando anche l’esito e il contenuto. Tenere separati avvio, calibrazione, prima chiamata e mediana di cinque chiamate a caldo. Modificare una variabile per volta in /etc/sysconfig/stratotensor-studio e riavviare il servizio. Usare anche richieste indipendenti.

Il tokenizer BPE nativo rimane in memoria. STRATO_RESIDENT_BPE=0 ripristina i processi separati. STRATO_HIP_PRECISION accetta accurate, prefill, fast, wide, shared, turbo e auto. Dopo la Early.56 auto confronta FP64 soltanto con varianti FP32 per forma su gfx1151. Turbo usa INT8 in decode, FP32 per 2–7 posizioni e WMMA per 8–16. Durante queste prove il grafo FFN è escluso. Disattivare STRATO_HIP_PROFILE quando si misura la velocità. Le soglie locali di errore non garantiscono la qualità finale.

Il preriscaldamento di ggml usa dati sintetici e si esclude con STRATO_GGML_WARMUP=0. STRATO_GGML_KV=auto sceglie Q8 da 1024 token di ingresso se disponibile e ricrea il contesto al cambio. STRATO_GGML_LOOKAHEAD=1 aggiunge proposte da transizioni ripetute e da una rete locale di 32 unità e fino a 64 classi. Impara dai soli token confermati nella risposta. Verificare quante proposte vengono accettate e il costo per decisione a parità di cache.

## Studio workload suite v1 · 20 December 2026

On the operator's gfx1151, early.45 reported 98.08 tokens/s and 104.12 decode tokens/s on Qwen3-4B Q4_K_M. The 31-token prompt asked for counting in English and all 11 transition predictions were correct. The full call took 328.7 ms after a separate 143.6 ms startup warmup. These data describe this short pattern only. They cannot establish a general advantage over the 475.6 ms llama.cpp auto-fit result.

The default interactive task is capacity planning. Other public tasks cover Python review, Italian writing and a 4,884-character incident log. RAG and MCP use a fresh, isolated six-record lexical index with stale and unrelated entries. The MCP client initializes a local session and calls strato_search_knowledge. Model-directed tool selection and remote transport are outside the test. The answer must contain the release code, time and citation and omit two distracting codes. This simple check cannot establish overall correctness. Only enabled plugins run. No private sources, previous turns or user-specified destinations are read.

A mixed suite runs one warmup and three measured calls per enabled task, up to 192 generated tokens per call. Each row represents the median full-call throughput, including tokenization. Retrieval time includes the index build, search, bridge and any retry. The combined time adds the model call, excluding model load and browser polling. Exclude samples with fewer than 64 generated tokens, more than 25% repeated word four-grams, failed source checks or unstable or missing output fingerprints. The suite does not produce a cross-task ranking. The single-run view remains useful for diagnostics. API profiles without a workload retain the historical count task with 32 tokens. The CPU + GPU + NPU concurrency check remains a separate test.

For MoE select Qwen4-35B-A3B-Q4_K_M (three verified parts, 31,386 MiB of weights rounded down) with llama.cpp HIP auto-fit. The mixed-domain task moves across mathematics, SQL and Italian. Use the same model for RAG and MCP. Record actual layers and memory. This workload does not instrument expert routing. A full allocation also requires cache and workspace. Direct ggml requires a Qwen4-capable plugin. The native Qwen3 path remains separate.

Chat speed is an optional browser setting. Prompt input includes system, history and supplied evidence. Native and direct ggml use newly evaluated tokens through the first decision (≈). Subsequent decode rate excludes that first token and can include streaming backpressure. llama.cpp and Ollama use provider timing when available. Missing or cancelled measurements are not derived from total elapsed time.

## Suite di Studio v1

Il conteggio storico da 32 token serve come verifica rapida. Le 11 predizioni corrette su 11 e i 98,08 token/s osservati con early.45 riguardano quella prova. In Benchmarks si parte dall’analisi di capacità. La suite mista comprende revisione Python, scrittura in italiano, analisi di un incidente con contesto lungo e, se abilitati, RAG e MCP. Selezionando Qwen4-35B-A3B si aggiunge una prova che combina matematica, SQL e italiano. Per il budget osservato sulla 8060S consigliamo Q4_K_M con llama.cpp HIP auto-fit. Registrare quanti layer sono effettivamente sulla GPU. La suite non misura il router dei singoli esperti.

Ogni caso usa una chiamata di riscaldamento e tre misure, fino a 192 token ciascuna. La mediana usa il tempo di chiamata completo. Si segnalano risposte sotto i 64 token, oltre il 25% di sequenze di quattro parole ripetute, testi instabili o non verificabili e controlli delle fonti falliti. Il tempo di ricerca include la costruzione dell’indice, la ricerca e il passaggio attraverso il servizio. Il totale somma questa fase alla chiamata al modello, esclusi il caricamento e le interrogazioni periodiche del browser.

RAG e MCP usano gli stessi sei documenti sintetici. Il client MCP chiama localmente strato_search_knowledge. Si controllano il codice, l’ora, la citazione e l’assenza di codici obsoleti. Restano da verificare la qualità semantica, la scelta autonoma degli strumenti e i collegamenti remoti.

In Chat, tok/s mostra le velocità per turno. Il prompt include storico, istruzioni e fonti. Per i motori nativo e ggml la stima ≈ conta i token elaborati fino alla prima decisione, esclusi quelli riusati. La risposta misura le decisioni successive e può includere attese di streaming. Per gli altri motori si usano le misure dichiarate dal provider. n/a indica l’assenza di un tempo separato.

### Qwen4-35B-A3B-Q4_K_M · gfx1151

Operator measurements on the counting task, 8 threads, 42 input and 32 generated tokens. These are individual runs. The two GPU placements loaded 41/41 layers with a 19,861.5 MiB model buffer.

| Profile | Full call ms | Generation tokens/s | Prompt ms | Decode tokens/s |
| --- | ---: | ---: | ---: | ---: |
| llama.cpp CPU | 2240.3 | 14.29 | 690.0 | 20.03 |
| llama.cpp HIP | 1117.6 | 28.65 | 314.2 | 38.80 |
| llama.cpp HIP auto-fit | 1127.2 | 28.40 | 359.6 | 40.47 |

The experimental cache failed admission. The 34,350 MiB budget is from the auto-fit run. Using it in the regression with the catalog byte estimate gives 31,387 MiB of rounded weights and 2,963 MiB left for the cache versus the previous 3,923 MiB request. The failing run did not record its free memory. Re-run the mixed suite with the same model on direct ggml MoE and both HIP baselines. Match prompt and output counts, compare responses and check citations before reporting a speedup.

Le misure singole confermano il caricamento completo con entrambi i profili HIP. Il budget di 34.350 MiB appartiene alla prova auto-fit. Usandolo come esempio con i file a catalogo, restano 2.963 MiB per la cache invece dei 3.923 MiB richiesti in precedenza. La memoria libera durante il rifiuto resta da verificare. Confrontare ggml MoE diretto con i due profili HIP sulla suite mista, controllando lunghezze, contenuti e citazioni.

## Inspecting source checks

Studio confirms that the public test retrieved three distinct original records with the production record first. It fingerprints the question and ordered excerpts. Only comparisons with identical inputs and all four answer checks can qualify. The four flags cover the identifier, time, citation and absence of obsolete identifiers. No model response or private document appears in this diagnostic. The package test records separate results for SmolLM2 and Qwen3 4B. A successful package installation alone says nothing about answer quality.

Studio verifica che la prova abbia recuperato tre record originali distinti con quello di produzione al primo posto. Calcola l’impronta della domanda e degli estratti ordinati. Il confronto richiede gli stessi dati e quattro verifiche della risposta superate. I campi identificano codice, ora, citazione e assenza di codici obsoleti. I test del pacchetto registrano separatamente SmolLM2 e Qwen3 4B. La riuscita dell’installazione non certifica la qualità delle risposte.

## Standalone field check / Prova locale

```sh
python3 -I studio_moe.py --user admin --field > strix.json
```

Run the single file from benchmarks on the machine running trusted Studio at 127.0.0.1:8765. Use a private terminal and a quiet server. Append --otp for MFA or --port for another loopback port. The client never enables plugins, installs weights or changes caps. It loads models and occupies the inference queue. No runner or Python dependencies are required. Attach only the reviewed JSON. Exit 2 indicates incomplete evidence, including missing models, refusals or disagreements. Exit 1 indicates an interruption. Empty or partial reports cannot qualify a device.

The public count task compares three measured calls after a separately reported initial call, which may be cached. The native CPU reference is packed SmolLM2 or Qwen3 digit16. The GPU must report actual projections, launches and device bytes. Ratios require matching prompt and output token IDs on all eight calls. Qwen4 Q4 then uses its own four-profile protocol. Add --suite for seven MoE tasks including RAG and MCP when already enabled. A complete report applies only to the selected tasks. No inference about the NPU, simultaneous load, thermal stability, cold start or tail percentiles follows from this sample.

Nel terminale del server Studio fidato, a macchina scarica, eseguire il singolo file Python. Per MFA aggiungere --otp. Password e codice si digitano nel terminale. Nessuna installazione o modifica dei limiti. I test occupano la coda e caricano i modelli già presenti. Dopo il confronto nativo su SmolLM2 e Qwen3 vengono provati i quattro profili Qwen4 Q4. Il codice 2 segnala prove incomplete. Allegare solo il JSON dopo averlo controllato. Per le sette prove MoE aggiungere --suite con RAG e MCP già abilitati. La presenza dell’adattatore NPU non dimostra l’esecuzione su NPU.

### Native CPU controls for the field trial

The Native Qwen3 workflow adds a separate synthetic test on the pinned Qwen3-4B Q4_K_M weights. It submits the two unchanged station questions from portable_cpu.quality, then three JSON extraction prompts with different identifiers, times and source positions. Only the first set of excerpts comes directly from retrieval. The two counterfactual variants test the generator. Each case must reach EOS, return the exact expected answer and match every token between four-thread AVX2 block and digit16 workers. Duplicate keys, added prose, incomplete numbers and contradictory counts fail. The raw artifact contains only these public test prompts as token IDs and their outputs. This is separate from the Studio v1 handover note, real HIP execution and MCP interoperability.

Il controllo CPU nativo usa due domande numeriche e tre casi JSON con dati e ordine diversi. Ogni risposta deve terminare con EOS e coincidere con il risultato atteso. I due percorsi devono produrre gli stessi token. Le prove sintetiche restano distinte dal benchmark v1 di Studio.

### Qwen3 long · field report · 21 December 2026

One reported long run on gfx1151, Qwen3-4B-Q4_K_M, 1,016 prompt and 192 generated tokens. Native HIP took 160.9036 s including 109.570 s to first token and 3.72 tokens/s in decode. It reported 30,036 synchronizations, 36,912 launches and 6,876 fused FFNs. The 65.7931 s HIP event total covers 40.89% of call time. Host wait of 66.7381 s overlaps it. This fraction is not GPU occupancy. The independent observation of GPU utilization at or below 40% is consistent with gaps. CPU attention cost still requires separate measurement. The digit16 call took 24.975 s and direct ggml HIP 3.1545 s. These are individual observations without matched hashes. The Qwen4 direct ggml HIP observation of 34.62 tokens/s uses a different execution path.

For the matching long workload use `python3 -I studio_moe.py --user admin --hip-long > hip-long.json` in a private terminal on the server. Add --otp for MFA. Run once with existing settings and no other work. It measures Qwen3 digit16, native HIP and direct ggml once each. The server may load and evict models. Each DRM summary samples readable device-wide busy files at 250 ms intervals including server setup and polling. No correspondence to HIP ordinals is assumed. Empty results mean no readable counters. Exit 2 includes mismatched native token sequences or missing evidence. Inspect the JSON before sharing. Neither event spans nor sysfs samples quantify memory bandwidth.

Italiano · La prova --hip-long confronta i token nativi, separa gli intervalli HIP dalle attese e campiona l’attività complessiva delle schede visibili. Non sommare tempi sovrapposti. La misura singola serve alla diagnosi. Per classificare le prestazioni occorrono prove ripetute con output verificati.

### Native HIP host attention · 21 December 2026

For the tiled hybrid decoder, append the layer's complete key/value tile, then evaluate queries against immutable prefixes. Position t sees exactly past+t+1 keys. Across decode, split independent heads. One persistent host team handles both phases. Each head keeps the original reduction order. Only the submitting thread calls HIP. The worker reports host attention prefill and decode time separately from the GPU event intervals. These counters omit projection, RoPE, cache append and tokenization. They are subsets of the existing wall time.

Studio selects up to eight logical CPUs within the process affinity and cgroup limit for native HIP. STRATO_HIP_ATTENTION_THREADS=0 selects the serial scalar control, 1 selects one thread and SIMD where supported, and 2–8 limit the team including the caller. A standalone HIP executable without the Studio launcher defaults to one. The direct ggml, llama.cpp and CUDA workers do not enable this team. Keep hardware, model, event settings, thread quota and background load fixed for paired trials. Compare the same native sequence across builds separately from CPU versus GPU agreement.

One synthetic layer on Xeon Platinum 8573C, Linux x86-64, GCC -O3 -mno-fma -ffp-contract=off, 32 query and 8 KV heads of width 128, 1,016 prompt positions then 191 single-token steps. Three local runs in fixed order. The table shows medians of independently timed attention calls summed within each phase per run and the median of each run's total. The exact test compares all output bytes to a serial row-major cache after every query. Command after building the KV test is strato_kv_tests --measure.

| Host policy | Prefill s | Decode s | Total s |
|---|---:|---:|---:|
| Serial scalar | 3.90554 | 1.80918 | 5.63521 |
| AVX2, 1 thread | 1.27075 | 0.62443 | 1.88574 |
| AVX2, 2 threads | 0.67691 | 0.33395 | 1.01887 |
| AVX2, 4 threads | 0.59668 | 0.31642 | 0.91310 |
| AVX2, 8 threads | 0.34975 | 0.19185 | 0.55828 |

No model weights or GPU operations are part of this test. No end-to-end gain or accelerator utilization follows from this ratio.

Italiano · Il percorso HIP nativo usa fino a otto thread per l’attenzione CPU, nei limiti del servizio. STRATO_HIP_ATTENTION_THREADS=0 ripristina il riferimento scalare. Il confronto verifica ogni byte del risultato su dati sintetici. Il miglioramento della sola attenzione su Xeon non indica la velocità finale su Strix Halo.

### Real-weight host replay

The Native Qwen3 job also builds tests/qwen_attention.cpp. After the 512-position suite it exports a separate 1,536-position packed snapshot of the same verified Q4_K_M weights. The full digit16 CPU model generates 192 decisions for the Studio long prompt. The SHA-256 covers both ID arrays in the Studio sequence format. Reconstruct layer-zero queries, keys and values from embeddings, packed projections, learned normalization and RoPE. Feed the 1,016 prompt tokens in blocks of 16, then feed the first 191 decisions individually. Compare every float byte with the scalar host reference for both one and four AVX2 threads. Timers exclude cache appends, projections and model loading. This tests the host reduction on realistic inputs. It cannot certify GPU projections or final HIP token parity.

Italiano · Il modello CPU genera la continuazione per la prova lunga di Studio. Il test ricostruisce Q, K e V del primo strato dai pesi reali e confronta ogni byte dell’attenzione su 1.207 posizioni. Le misure escludono proiezioni, scritture KV e caricamento del modello. La parità dei token HIP richiede ancora la prova fisica.

[Native Qwen3 run 50696704515](https://github.com/desalvo/stratotensor/actions/runs/50696704515/job/156436048006) passed on 63c439c. The CPU digit16 sequence digest was 4fa6eb618c31a5b960439b82d18f00980360aa9eb5c6ad08726da4e7ac2ae0f9. Both tiled runs matched every scalar byte over 1,207 positions. One observation per configuration on the same hosted CPU in fixed order.

| Layer zero | Prefill s | Decode s | Sum s |
|---|---:|---:|---:|
| Scalar | 2.640360 | 1.094230 | 3.734590 |
| AVX2, 1 thread | 0.749371 | 0.314476 | 1.063847 |
| AVX2, 4 threads | 0.327754 | 0.147032 | 0.474786 |

Italiano · Una misura per configurazione, in ordine fisso. Il rapporto 7,87× riguarda solo l’attenzione CPU del primo strato. La sequenza completa sulla GPU e il tempo dell’intera chiamata restano da verificare.

### Tiled native HIP feed-forward · gfx1151

With STRATO_HIP_FFN=1 and explicit STRATO_HIP_PREFILL_FFN=1 in accurate mode, supported Q4_K and Q6_K layers use one wait for each eligible multi-position feed-forward tile. The first kernel reuses each unpacked weight over up to eight inputs and computes the gated activation. The second kernel reads it from a disjoint suffix of the mapped output workspace. Both use the same stream. The graph cache distinguishes the exact position count as well as the three weight addresses. No additional device memory is reserved. A small workspace, host-only weight, different device or unsupported quantization retains the original batch path. Set STRATO_HIP_PREFILL_FFN=0 to keep only single-token fusion. Restart the service after changing settings.

For a 1,016-token prompt with 16-position batches and 36 eligible layers there are 64 × 36 = 2,304 opportunities to avoid an intermediate host wait. The maximum predicted reduction from 30,036 is 7.67% at unchanged placement and dispatch settings. This is a count, not a time estimate. gpuPrefillFused counts tiles across layers and gpuPrefillPositions sums their lengths. Compare output digests and native token IDs before interpreting timing. Physical tests compare mixed Q4_K and Q6_K with the unfused result, including partial tiles and repeated lengths. An inactive test must not be counted as evidence.

Italiano · Con STRATO_HIP_FFN=1, STRATO_HIP_PREFILL_FFN=1 e precisione accurata, i blocchi idonei da 2 a 16 posizioni usano un’unica attesa CPU. I due kernel condividono la memoria già allocata. STRATO_HIP_PREFILL_FFN=0 mantiene la sola fusione in generazione. I contatori sommano blocchi e posizioni su tutti gli strati. In assenza di misure sul dispositivo non si può dedurre un guadagno di velocità dal conteggio delle attese.

### Offline Qwen3 comparison on EL10

Install matching server and native HIP RPMs. Use an idle Strix Halo with gfx1151 at HIP index 0 and the pinned Qwen3-4B-Q4_K_M already installed in Studio. Allow at least 6 GiB free temporary storage and 6 GiB memory plus the reserve. Avoid concurrent inference. The command starts its own workers without changing service settings, using a GPU cap of 4 GiB or a lower configured limit.

```bash
sudo -u stratostudio /usr/bin/stratotensor-studio --hip-check long > hip-field.json
```

The quick mode runs only the mixed-quantization checks. Long adds CPU digit16 and three HIP runs on this same build. Serial uses scalar host attention. Control enables up to eight attention threads and the tiled KV layout. Both fuse only decode. Tiled adds FFN prefill fusion. Repeat runs CPU, serial, control, tiled, tiled, control. Use repeat to check order effects. No login, model download or prompt entry is required.

Compare call times only when status is matched. The report checks token and text digests, device placement, graph counts, timings and 2,304 eliminated waits. Ratios above one favor the newer path. Loading and hashing are outside each call. Board counters are sampled every 250 ms when visible and grouped using the estimated first token boundary. They can include other processes. Missing counters yield an empty array. Event, wait and host times overlap. Exit 2 preserves partial results, including the failing stage for setup errors. Only return the JSON, which omits model text, tokens, file paths and credentials.

Italiano · Eseguire il comando su Strix Halo libero da altri carichi con server e plugin HIP nativo della stessa versione, Qwen3-4B-Q4_K_M già installato, almeno 6 GiB temporanei e 6 GiB di RAM libera oltre alla riserva. La modalità quick verifica solo i kernel. La modalità long confronta CPU, HIP con attenzione seriale, HIP con attenzione parallela e infine la fusione nel prefill. La modalità repeat ripete le ultime due prove in ordine inverso. Il confronto richiede token e testo identici. Le misure della scheda sono facoltative e comprendono eventuali altri processi. Conservare il JSON anche con uscita 2.


### Early.55 physical field result · 21 December 2026

One operator run on gfx1151 device 0 at source 1e11236788250a1cf796c3f9a3285b750441aff7 used pinned Qwen3-4B-Q4_K_M, 1,016 prompt tokens, 192 generated tokens and an eight-thread limit. The CPU and all three HIP profiles produced identical token and text digests. The ten mixed kernel comparisons covered 86 layer positions. Each HIP run had 304,356 projections, 36,912 launches and no graph failures. No reduced precision paths ran.

| Profile | Full call (s) | First token (s) | Call tok/s | Decode tok/s | Host attention (s) | Event time (s) | Mean board busy to first token / decode |
|---|---:|---:|---:|---:|---:|---:|---:|
| CPU digit16 | 26.118 | 13.258 | 7.351 | 14.873 | — | — | 0% / 0% |
| Serial HIP | 149.182 | 100.194 | 1.287 | 3.900 | 77.440 | 66.015 | 46.22% / 41.64% |
| Threaded HIP | 71.315 | 53.646 | 2.692 | 10.823 | 6.745 | 59.273 | 84.11% / 80.30% |
| Threaded HIP with tiled FFN | 74.488 | 56.854 | 2.578 | 10.845 | 6.695 | 65.284 | 89.64% / 80.77% |

The threaded path with tiled KV achieved 2.09 times the serial rate. Adding tiled FFN raised the sampled peak to 96% and reduced waits from 30,036 to 27,732. Time to first token rose by 3.208 s and total time by 4.45%. One ordered run cannot establish a typical regression. Keep decode fusion and prefill fusion independent. As of the next build after Early.55, setting FFN alone enables only decode fusion. On Early.55 explicitly set STRATO_HIP_PREFILL_FFN=0 for that behavior.

### Precision comparison

Run `sudo -u stratostudio /usr/bin/stratotensor-studio --hip-check precision > hip-precision.json` under the same conditions. The order is CPU, threaded accurate control, prefill, fast, auto, and another threaded accurate control. STRATO_HIP_PRECISION=prefill checks FP32 on eligible multi-position projections against the accurate path. The first call per shape returns the reference. Single positions, including any prompt tail and output head, keep accurate math with optional decode graphs. This setting takes priority over tiled FFN. The full fast and auto trials disable FFN graphs. Graph workspace and calibration launch counts can therefore differ.

Only compare matched candidates against the mean of both controls. Review controlDriftPercent, rejected checks and kernel counts. A partial report can include valid individual comparisons. firstDifferentToken counts from one. The report retains no token values or answer text. Calibration is included and one prompt does not establish general model quality.

Italiano · Nella singola prova Early.55 su gfx1151 le quattro sequenze coincidono. Con otto thread e cache KV a blocchi la velocità è salita da 1,287 a 2,692 token/s. Aggiungendo la fusione nel prefill si risparmiano 2.304 attese ma il primo token arriva 3,208 s dopo. Sulla .55 usare STRATO_HIP_PREFILL_FFN=0 per limitare la fusione alla generazione. Dalla build successiva la fusione nel prefill richiede un consenso esplicito tramite STRATO_HIP_PREFILL_FFN=1.

La modalità precision confronta CPU, controllo HIP, prefill, fast, auto e un secondo controllo. Con STRATO_HIP_PRECISION=prefill le proiezioni a più posizioni provano FP32 mentre le singole posizioni mantengono il calcolo accurato. Un risultato parziale può includere confronti validi. Verificare lo scostamento tra i controlli e il primo token divergente prima di interpretare i tempi.


### Early.56 precision field result

On 22 December 2026 a single run at 4ffc47e3db5e245e82004b9fa2e449a8b03ba398 compared the same public long prompt and pinned Qwen3-4B-Q4_K_M on gfx1151 device 0 with eight host threads. All six profiles used the same 1,016 prompt tokens. Each generated 192 tokens. The HIP runs used 2,490,539,520 bytes of resident weights and performed 304,356 projections. Both accurate controls matched CPU output and differed by 0.077% in elapsed time.

| Profile in run order | Call (s) | First token (s) | Call tok/s | Decode tok/s | CPU token and text digest |
|---|---:|---:|---:|---:|---|
| CPU digit16 | 27.598 | 14.956 | 6.96 | 15.13 | Reference |
| Accurate before | 71.354 | 53.718 | 2.69 | 10.84 | Match |
| Prefill | 52.371 | 34.781 | 3.67 | 10.87 | Match |
| Fast | 46.753 | 34.604 | 4.11 | 15.75 | Match |
| Auto in Early.56 | 44.194 | 35.175 | 4.34 | 21.23 | Diverged at token 31 |
| Accurate after | 71.409 | 53.771 | 2.69 | 10.84 | Match |

Fast delivered 52.68% more tokens per second than the rate calculated from the mean control time. CPU still completed the call sooner. Board activity during the CPU trial reached 74% before the first token. The counters cover the whole board. No energy or sustained speed claim follows from this sample.

All 152 local checks in the former auto profile passed. It counted 9,244 FP32, 27,696 INT8 and 48 WMMA launches including calibration. Twelve prefill shapes with four calibration passes account for all 48 WMMA launches. Calibration returns the reference. These counts do not prove which computation caused the first differing token. Treat the result as partial and exclude auto from matched speed comparisons.

### FP32 tile comparison

With the matching Early server and native HIP plugin, the existing local model and an idle device, run the following command.

```bash
sudo -u stratostudio /usr/bin/stratotensor-studio --hip-check tiles > hip-tiles.json
```

The test first checks both kernels on mixed Q4_K and Q6_K projections with 201 output rows, 768 columns and every tile length from five through sixteen. The old fast kernel uses four positions per wave for prefill. Wide reuses a weight across up to eight or sixteen positions. Shared also loads an activation tile into workgroup memory for eight output rows. Short tails retain fast. During calibration both new variants must match fast bit for bit and pass the relative L2 test against the accurate result. Automatic selection keeps the reference when no candidate clears its speed threshold. The default remains accurate.

CPU, fast, wide, shared, auto and a second fast control each run long, count and analysis in one worker per profile. Requests reset KV state. Later cases can reuse calibrated choices. The report compares each workload separately against the mean of both fast controls after checking CPU parity, actual kernel use and equal placement. A different sequence or inactive candidate gets no speed ratio. Inspect control drift and retained calls separately from calibration. A missing or failed test can return exit code 2 with useful partial JSON. The CLI leaves service settings unchanged.

Italiano · Nella prova Early.56 fast ha mantenuto identici testo e 192 token, migliorando il throughput del 52,68% rispetto alla media dei tempi HIP di controllo. Auto ha cambiato l’uscita dal token 31 pur superando 152 verifiche locali. Il test tiles confronta CPU, fast, wide, shared, auto e un secondo controllo fast su tre richieste. Wide riusa i pesi su blocchi più ampi e shared riusa anche gli ingressi fra otto righe. Le varianti nuove devono riprodurre i bit di fast durante la calibrazione. Controllare i risultati effettivamente utilizzati, la variazione fra i controlli e la parità delle risposte. Conservare il JSON anche con uscita 2.

### Early.57 physical tile results

On 22 December 2026 a single ordered run of c680f42 on gfx1151, eight threads, local Qwen3 4B Q4_K_M passed both mixed-matrix sweeps (12 shapes and 24 comparisons each). Each of the 15 GPU requests matched its CPU reference in prompt, token sequence, finish reason and output digest. No rejected probes, INT8 or WMMA launches were reported. The GPU weight payload was 2,490,539,520 bytes throughout. Both fast controls bracket the candidates. Values in the first three columns are full seconds.

| Profile | Long 1016 + 192 | Count 31 + 32 | Analysis 276 + 192 | Long first token (s) | Long decode (tokens/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU digit16 | 26.121 | 1.632 | 13.512 | 14.157 | 15.99 |
| Fast before | 46.582 | 2.426 | 18.596 | 34.511 | 15.86 |
| Wide | 45.621 | 2.422 | 18.410 | 33.567 | 15.87 |
| Shared | 31.548 | 1.992 | 14.514 | 19.439 | 15.81 |
| Auto | 31.740 | 2.175 | 14.542 | 19.611 | 15.77 |
| Fast after | 46.580 | 2.432 | 18.637 | 34.503 | 15.84 |

Fast control drift stayed below 0.25% in magnitude. Shared delivered 47.65%, 21.92% and 28.26% more tokens/s than the corresponding rate from mean fast control time. CPU finished first in all three cases. On long, shared saved 15.07 s to first token and 15.03 s overall. The board counter averaged 58.28% through first token and 68.21% during decode. First fast control averages were 75.92% and 69.83%. The CPU trial itself saw a board peak of 75%. These are whole-board samples. Neither attribution to this process nor sustained performance follows from this run.

### Input reuse and staging

Run `/usr/bin/stratotensor-studio --hip-check inputs > hip-inputs.json` as stratostudio on an otherwise idle machine. Use matching server and native HIP plugin builds and the same local Qwen3. The controls now use shared. The order is CPU, shared, reuse, quad, stage, shared. Each worker processes long, count and analysis. Keep partial JSON on exit 2.

* Reuse applies shared memory to single positions as well, including the output head. Eight waves consume the same 256 activations.
* Quad handles four rows per wave using registers for the common input. Both paths preserve the shared control for longer tiles.
* Stage copies pinned input to a device allocation before each candidate projection on the same stream. The event covers the copy. The kernels match the shared control. The extra 608 KiB of workspace counts against the configured budget. Weights must remain unchanged.
* The mixed-matrix check covers lengths 1 through 16 with a partial final workgroup and reverses the input sign after calibration. Each new path must pass the FP64 tolerance and bitwise FP32 comparison on calibration. The field comparison checks retained single-position calls, including seven initial shape probes on the long request, and compares decode rates separately. The three experiments require explicit selection and are excluded from auto.

Italiano · Nella prova Early.57 tutti i profili HIP hanno riprodotto i token della CPU su tre richieste. Sul prompt lungo shared ha ridotto il tempo da 46,58 a 31,55 s, quasi interamente prima del primo token. La CPU resta più veloce. Il test inputs confronta due controlli shared con il riuso della memoria condivisa in generazione, il riuso nei registri su quattro righe e una copia nella memoria della GPU. Il tempo della copia e i 608 KiB aggiuntivi rientrano nella misura e nel limite di memoria. Le tre varianti sono sperimentali.

### Early.59 physical input results

One ordered run on 22 December 2026 used 80dcfa5 on gfx1151, eight threads, local Qwen3 4B Q4_K_M and a 4 GiB device cap. Each input path passed 16 mixed-matrix cases, including all short tails. The 15 GPU responses matched their CPU references in prompt, token sequence, finish reason and output digest. No rejected probes, INT8 or WMMA launches were reported. The retained single-position count on long was 27,689 for quad. Stage retained 36,893 calls including 27,689 single positions. The additional 608 KiB stayed within budget with identical weight placement.

| Profile | Long 1016 + 192 (s) | Count 31 + 32 (s) | Analysis 276 + 192 (s) | Long first token (s) | Long decode (tokens/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU digit16 | 27.397 | 1.894 | 12.657 | 14.596 | 14.94 |
| Shared before | 31.374 | 1.986 | 14.562 | 19.247 | 15.78 |
| Reuse | 31.958 | 1.975 | 14.954 | 19.213 | 15.01 |
| Quad | 27.875 | 1.410 | 10.846 | 19.250 | 22.21 |
| Stage | 26.335 | 1.694 | 12.503 | 15.164 | 17.14 |
| Shared after | 31.546 | 1.991 | 14.582 | 19.268 | 15.59 |

Shared control drift stayed below 0.55% on each request. Against the mean shared control time, stage saved 4.09 s to first token and delivered 19.46% more tokens/s on long. Quad delivered 41.61%, 64.20% and 57.12% more decode tokens/s on long, count and analysis respectively, using the harmonic mean of the two shared decode rates. Quad took the lead in full-call throughput on count and analysis. Stage led on long by 4.03% over CPU. Ranking different paths on each prompt gives no measurement of a combined path.

On long the board averaged 47.79% through first token with stage and 58.82% during quad decode. CPU alone coincided with a board peak of 75%. These board counters include other activity. The results describe native HIP on this model and exclude ggml, llama.cpp and MoE. Individual candidates need replication.

### Hybrid input comparison

Run `/usr/bin/stratotensor-studio --hip-check hybrid > hip-hybrid.json` as stratostudio with matching server and native HIP plugin packages on an idle device. Keep the report on exit 2. CPU precedes quad and stage controls. Four experimental workers follow. Stage and quad run again in reverse order. Each worker processes long, count and analysis with a fresh KV state per request.

| Explicit precision mode | Two or more positions | Single position, including the output head |
| --- | --- | --- |
| hybrid | Staged shared tiles | Four rows per wave |
| oct | Staged shared tiles | Eight rows per wave |
| stagewide | Staged wide tiles | Four rows per wave |
| stagequad | Staged shared tiles | Staged four rows per wave |

Two to four positions use staged fast. All four modes reserve the same input buffer as stage. The first call per shape returns the FP64 reference. Each new kernel must match fast bitwise and pass the independent relative tolerance during calibration. Automatic selection excludes these modes. The comparison requires both control pairs, CPU parity, expected retained calls and unchanged device placement except for the explicit input buffer. It reports full time against the faster mean control, first token against stage and decode against quad. Check control drift before interpreting speed. No setting changes persist after the diagnostic.

Italiano · Nella prova Early.59 le 15 chiamate HIP hanno riprodotto i token della CPU. Stage ha vinto sul lungo con 26,34 s, quad sulle altre due richieste e nella generazione su tutte e tre. Il test hybrid misura direttamente la combinazione fra prefill con copia su GPU e generazione su quattro righe. Le varianti confrontano otto righe, blocchi più ampi e copia anche durante la generazione. Entrambi i controlli si ripetono in ordine inverso. Le nuove opzioni richiedono una scelta esplicita.

## Early.60 native results and direct ggml comparison

On gfx1151 with eight threads and Qwen3 4B Q4_K_M, all 24 native HIP calls matched the CPU token sequence. Hybrid took 23.676 s on the 1016 + 192 case, against 26.313 and 26.299 s for stage. Stagequad took 23.659 s. A single 17 ms difference cannot establish their order. Hybrid finished the short and analysis calls in 1.286 and 9.664 s. These results concern the native decoder only.

Run the following sequentially as the Studio service account on an idle device with the indicated models already installed. Leave the service configuration unchanged. The dense test limits admission to 4096 MiB and the three-part Qwen4 35B A3B Q4_K_M test to 40960 MiB. Lower operator and service limits still apply.

```sh
stratotensor-studio --hip-check ggml > ggml.json
stratotensor-studio --hip-check ggml-moe > ggml-moe.json
```

The packaged stock llama-server is built before patching ggml and its checksum is checked afterward. Both engines request Flash Attention with F16 K and V, context 4096, all layers, one sequence, greedy decoding and no prompt reuse. A separate direct pass checks every sampled ID against the host maximum. Stock receives those input IDs on its private completion route. The measured clock includes local transport. Direct also tokenizes the prompt. Server prompt timing and direct first-token timing are diagnostic and have different boundaries.

At each of 512 and 1024 tokens compare stock, direct scalar and direct four-wide selection. Reverse the order for round two. Every worker runs long, analysis and count, each with a discarded warm call and three measured calls. Inspect all 144 rows including warm calls for matching input and output digests, terminal decisions, placement and actual path. Exit 2 means incomplete evidence or a mismatch. Keep the JSON for diagnosis. A matched result only establishes comparability. Check the median call time against both stock controls in each round and repeat on the target machine before changing defaults. No runtime promotion occurs.

Italiano · Le 24 chiamate HIP native riproducono i token CPU. Sul lungo hybrid impiega 23,676 s e stagequad 23,659 s. I 17 ms di scarto richiedono altre prove. Per ggml eseguire in sequenza i due comandi con l’utente di Studio sulla GPU libera e con i modelli già installati. I limiti massimi di 4096 e 40960 MiB rispettano eventuali vincoli locali più bassi.

Il confronto usa la stessa sequenza di ingresso, contesto 4096, KV F16, Flash Attention richiesto, tutti i livelli sulla GPU e nessun riuso. Il server originale riceve gli ID già pronti. Il tempo completo di ggml comprende la tokenizzazione. Per ogni blocco da 512 o 1024 token si provano llama.cpp e ggml scalare e vettoriale in entrambi gli ordini. Ogni prova scarta il primo tempo e misura tre chiamate. Il codice 2 segnala risultati incompleti o diversi. Conservare il JSON. Prima di scegliere il motore principale verificare le mediane contro entrambe le configurazioni di llama.cpp in ciascun ordine e ripetere sul dispositivo reale.

## Early.62 physical comparison, 22 December 2026

The gfx1151 runs used source `f6e0e75`, eight CPU threads, 4096 context positions and F16 KV. All 288 rows passed input, placement and path checks. Each group contains six measured calls plus two warm calls. The table uses one fixed direct profile per model and the faster of the two stock medians per task. The rate gain is stock time divided by direct time minus one. The order check compares each round with **both** stock configurations.

| Model and task | Direct | Decisions | Stock ms | Direct ms | Rate gain | Won both orders |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Qwen3 long | vector1024 | 192 | 3171.72 | 3112.20 | 1.91% | Yes |
| Qwen3 analysis | vector1024 | 192 | 2769.01 | 2714.12 | 2.02% | Yes |
| Qwen3 count | vector1024 | 32 | 454.78 | 448.47 | 1.41% | No |
| Qwen4 count | graph512 | 32 | 879.67 | 825.86 | 6.52% | Yes |

All Qwen3 output digests matched. On count, stock 512 won the first round by 0.79 ms against vector1024. The Qwen3 long gain over the existing direct 512 scalar profile was only 0.16%. No profile qualifies as an unconditional replacement.

Qwen4 long yielded four stable outputs, one per engine and tile size. Analysis yielded two, one per engine. Direct scalar and vector always agreed at equal tile size. All groups generated the requested number of tokens. Different digests exclude both tasks from cross-engine speed claims. Digests alone cannot locate a divergence or tell which answer is better.

### Checkpoint experiment

The [pinned server](https://github.com/ggml-org/llama.cpp/blob/ce8635e3eeda898d63529232e5c8da116b92b875/tools/server/server-context.cpp#L4440-L4578) can split the last four prompt tokens into a separate evaluation for recurrent state, even with no prompt cache hits. This is a hypothesis for the MoE mismatch. Run the [pinned probe from 07e4ee8](https://github.com/desalvo/stratotensor/blob/07e4ee8a5da75afc474bf6ad7e6440942a068190/benchmarks/ggml_moe_probe.py) from that revision against **installed Early.62**, on an idle device, as root in the LXC guest.

```sh
runuser -u stratostudio -- /usr/bin/python3 -IB - 512 < benchmarks/ggml_moe_probe.py > ggml-checkpoints.json
```

The probe keeps stock defaults as a control and adds a second unmodified server process with only `--ctx-checkpoints 0` changed. Each is compared with scalar direct inference in opposite orders after a separate host-verified direct pass. Use 1024 for a separate experiment. It reports one-based first differing decision positions and no raw IDs. Only matched pairs receive timing ratios. A partial result keeps differences visible. Exit 2 indicates incomplete evidence. No service restart or configuration change is needed.

### Shard verification

The follow-up loader checks independent shards concurrently on up to three CPUs and still validates every file on each successful launch. Early.62 spent 332.97 s in 13 MoE launches including load and verification. The isolated development-host test used three cached synthetic 128 MiB parts and six calls per mode in repeated ABBA order. Median verification took 498.29 ms with one thread and 215.93 ms with three. This does not measure GPU generation speed or predict total startup on gfx1151.

### Italiano

Con Qwen3 le 144 chiamate producono gli stessi token. Il profilo vettoriale da 1024 migliora la velocità della chiamata completa dell’1,91% sul lungo e del 2,02% sull’analisi rispetto alla migliore mediana di llama.cpp. Sul conteggio il vantaggio si inverte nel primo turno. Sul lungo il guadagno rispetto a ggml scalare da 512 è soltanto dello 0,16%.

Con Qwen4 il conteggio migliora del 6,52% con ggml scalare da 512. Escludiamo dal confronto di velocità il lungo e l’analisi perché le sequenze divergono. A parità di blocco ggml scalare e vettoriale concordano sempre. La prova sopra confronta il server standard con un secondo processo che disabilita i checkpoint e riporta la prima posizione diversa a partire da uno. Si esegue su Early.62, senza riavviare Studio. Il nuovo controllo parallelo dei tre file GGUF riguarda l’avvio del modello. La misura con file sintetici va confermata sulla macchina reale.

## Early.62 physical checkpoint control

On gfx1151:0 Qwen4-35B-A3B-Q4_K_M ran with eight threads, 41 GPU layers, 19861.46 MiB of model buffers, F16 KV, Flash Attention requested, 4096 context positions and scalar greedy selection. Replaying all 72 calls against the host-checked proof at 512 tokens confirmed a stable first difference with stock defaults at decision 7 on long and 39 on analysis. The direct and checkpoint-free stock outputs matched on all 24 calls per engine, including six warm calls per engine. No prompt reuse was allowed. The only stock control change was `--ctx-checkpoints 0`.

| Task | Input / decisions | Stock without checkpoints, ms | Direct, ms | Rate gain | Direct wins by order |
| --- | --- | ---: | ---: | ---: | --- |
| Long | 1046 / 192 | 5530.19 | 5466.61 | 1.16% | Both |
| Analysis | 288 / 192 | 4829.97 | 4761.53 | 1.44% | Both |
| Count | 42 / 32 | 837.96 | 827.68 | 1.24% | Both |

Each result uses six timed full local calls. The peak direct time was below the minimum comparable stock time in every task. The earlier roughly 6.5% count advantage included the cost of default checkpoints. These tests establish equality of generated IDs for the compared settings. They do not rank the semantic quality of other outputs or establish a universal speedup.

### Packaged follow-up

With the server in auto mode, Studio preselects the above direct profile for a new chat when that model, device, memory headroom, MoE plugin and eight CPU threads are available. An explicit device selection, benchmark, other quantization, manual backend or incompatible greedy, vector or tile setting keeps its existing behavior. The GPU admission check still runs at worker launch. The verification pass runs only for diagnostics. Normal matched chats request F16 Flash Attention without exporting token arrays.

Run one command at a time on an idle GPU. Each report shows load time including verification and its separate verification component. Compare the latter across releases only with comparable storage and cache conditions.

```sh
runuser -u stratostudio -- /usr/bin/stratotensor-studio --hip-check ggml-moe-512 > ggml-512.json
runuser -u stratostudio -- /usr/bin/stratotensor-studio --hip-check ggml-moe-1024 > ggml-1024.json
```

A different default output still yields `status: partial`. The two packaged modes exit successfully when `alignedMatch` confirms complete direct and checkpoint-free parity. Inspect `alignedWinsBothOrders` separately. Every tile has its own verified baseline. Compare the output digests between tile sizes before interpreting a cross-tile speed difference. The stock server remains unchanged outside this experiment.

### Italiano

Con blocchi da 512, llama.cpp standard diverge alla settima decisione sul lungo e alla trentanovesima sull’analisi. Disabilitando i checkpoint nel solo processo di confronto, le 24 risposte coincidono con quelle di ggml. Il vantaggio sulla chiamata completa va dall’1,16% all’1,44% nei tre casi. Il precedente 6,5% sul conteggio comprendeva il costo dei checkpoint.

In modalità auto, aprendo una nuova chat con questo modello Studio propone ggml scalare su gfx1151:0 con otto thread se il plugin e la memoria lo consentono. Restano valide le scelte manuali. Nei comandi sopra, `alignedMatch` segnala la parità fra ggml e il controllo senza checkpoint anche se il profilo standard produce risultati diversi. Per confrontare blocchi diversi controllare anche le impronte delle risposte dei due file.

## Recurrent follow-up and XDNA trials

Use an idle EL10 host with the current matching server and plugins. Run from a private root shell. No other requests should use Lemonade or the GPU. Keep enough free shared memory for both resident models. Neither command installs weights or changes service settings.

```sh
umask 077
runuser -u stratostudio -- /usr/bin/stratotensor-studio --hip-check ggml-followup > followup.json
/usr/bin/python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_pair.py --pair-moe > xdna.json
```

The first command requires eight available threads, Qwen4-35B-A3B-Q4_K_M and ggml HIP on gfx1151:0. Two warm pairs are discarded. Four full and four continued follow-ups alternate in balanced order. The worker starts each conversation with the public long task and appends the actual reply and a fixed question. `firstRatio` compares median worker first-token time. `callRatio` compares the entire local follow-up. Both divide full by continued time. Require matching UTF-8 output, counts and finish reasons on both turns and complete reuse of evaluated positions. Text equality alone does not certify decision IDs. The control is the same resident ggml worker with fresh state. Do a separate matched run against cache-enabled llama.cpp before claiming a competitive advantage.

The default MoE policy still clears state. For a qualified experimental chat, set `STRATO_GGML_MOE_CONTINUE=1` in the Studio environment and restart the service. Remove it to return to full prefill. The measured profile uses scalar greedy selection, F16 KV and 512-token tiles. The owner must match the private authenticated session and chat. The worker keeps at most one sequence. Within five minutes an exact extension can append tokens after the last evaluated position. Any edited evaluated token, missing scope, incompatible profile or missing capability forces fresh prefill. Changing batch boundaries can change rounding and generated text even when the input tokens match.

For the second command install the Lemonade plugin and start lemond. In Studio Models use Manage AMD NPU to install FastFlowLM when available, review model terms and load one eligible small local chat model exclusively on XDNA2. With no arguments the probe runs only NPU inference. Use `--pair` for Qwen3-4B-Q4_K_M or `--pair-moe` for Qwen4. The parent starts two isolated processes under the respective service accounts. Only the fixed public tasks reach the workers. The GPU answers the engineering task while the NPU writes an Italian announcement. Each engine must repeat its own result. GPU decision hashes and NPU text hashes are checked separately.

The probe compares four serial and four parallel pairs after warm-up. `pairThroughputRatio` divides median serial pair time by parallel time. `gpuCallRatio` above one indicates a GPU slowdown during coexistence. These describe two distinct requests. A request overlap and rising DRM engine times do not establish cycle-level overlap. XDNA counters cover the whole lemond service. Missing counters or client churn make activity inconclusive. Exit 2 preserves diagnostic JSON even when a test cannot qualify. Inspect the stage, device permissions, recipes and loaded placement before sharing the file.

### Italiano

Il primo comando confronta il secondo turno di una chat Qwen4 con e senza riuso dello stato. Misura il tempo al primo token e la chiamata completa dopo due riscaldamenti. I rapporti maggiori di uno indicano un vantaggio sullo stesso motore con ricalcolo integrale. Il riuso rimane spento salvo attivazione esplicita di `STRATO_GGML_MOE_CONTINUE=1`. Serve la stessa chat autenticata entro cinque minuti e devono coincidere tutti i token già elaborati. Il frazionamento dei calcoli può cambiare il testo. Prima di dichiarare un vantaggio su llama.cpp va provata anche la sua cache.

Il secondo comando richiede un solo modello chat locale caricato su NPU in Studio tramite Lemonade. Eseguirlo a macchina libera. Confronta quattro coppie di lavori in serie e quattro in parallelo. `pairThroughputRatio` misura il vantaggio complessivo. Un valore di `gpuCallRatio` superiore a uno indica che Qwen rallenta. I due modelli rispondono a domande diverse. Il test richiede incrementi dei contatori su entrambi i dispositivi e risultati stabili per ciascun modello. Senza opzioni verifica solo XDNA. Il codice di uscita 2 conserva la diagnostica nel JSON.

### XDNA2 standalone verification

After a CT restart, run --preflight before allocating a GPU worker. On Early.67 a 64,000 MiB CT reported 62,668 MiB available against a 35,726 MiB minimum. The paired trial still stopped at npu-ready with zero rows. The model was downloaded and the loaded list was empty. In Models → Manage AMD NPU, choose Load for qwen3-0.6b-FLM and wait for lemonade:npu. No new download is needed. A 4 GiB MEMLOCK limit alone does not load a model.

The updated offline reader returns incomplete with the recorded stage and a known reason or error class, without timing results. On earlier builds --analyze can return invalid-report for a stopped trial. In that case inspect the original file. The following command prints only the relevant fields.

~~~bash
python3 -IB -c 'import json,sys
d=json.load(sys.stdin)
print(d.get("stage"),d.get("error"),len(d.get("rows",[])))
for k in ("npu","gpu"):
    print(k,d.get(k,{}).get("reason"))' < xdna.json
~~~

Dopo il riavvio del CT eseguire --preflight. Se il file indica npu-ready con load-model e zero righe, la prova si è fermata prima dell’avvio della GPU. In Models → Manage AMD NPU usare Load per il modello già scaricato. Attendere lemonade:npu e verificare che --preflight restituisca catalog-ready. In Early.67 --analyze può riportare invalid-report anche in questo caso. Il lettore aggiornato distingue le prove interrotte dai file non validi, senza produrre tempi per quelle interrotte.

Check [LXC limits](accelerators.md#fastflowlm-1015-in-proxmox-lxc) first. Run the new packaged probe as root on an idle host. An incomplete report can identify an absent daemon, missing backend, pending download or unloaded model. The probe leaves all configuration unchanged. With --preflight it only inspects the catalog and service. The status catalog-ready means a single eligible model is loaded. It gives no inference or counter evidence.

```bash
/usr/bin/python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_pair.py --preflight
/usr/bin/python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_pair.py > xdna-only.json
```

After warm-up, all three calls must have identical text digests, input and output token counts and stop reasons. Timings must be ordered and XDNA engine time must increase on a stable client set. The end-to-end rate includes provider and placement checks. The optional promptTps and decodeTps come from FastFlowLM. A null value means unavailable. Engine counters cover lemond and its workers. Keep other clients idle.

Con --preflight si controllano solo il servizio e il catalogo. Lo stato catalog-ready conferma la selezione del modello. Senza opzioni viene eseguita la prova. Dopo il riscaldamento si confrontano tre risposte tramite hash, conteggi dei token e motivo di arresto. Servono intervalli ordinati e tempi XDNA in aumento sugli stessi client. La velocità complessiva include i controlli del dispositivo. Le velocità di prefill e generazione provengono da FastFlowLM quando disponibili. I contatori comprendono gli altri processi del servizio. Eseguire la prova a macchina libera.

### Qwen3 0.6B on XDNA2 · 23 December 2026

On Studio Early.62 with lemond at 4 GiB effective MEMLOCK, an operator downloaded, loaded, unloaded and reloaded qwen3-0.6b-FLM. Two direct requests to Lemonade returned HTTP 200 with 21 input and 32 generated tokens, 112 visible characters and a length stop, both with the default settings and with think disabled. Health reported ready, npu and checkpoint qwen3:0.6b before and after. The response used that checkpoint as its model ID. Early.62 rejected this reply because it required the public ID. The regression test reproduces the metadata using synthetic text. These two calls establish provider responses and reported placement only.

Sul CT con MEMLOCK effettivo di 4 GiB, entrambe le richieste hanno prodotto 32 token su 21 in ingresso. Lemonade ha restituito il checkpoint qwen3:0.6b mentre il catalogo espone qwen3-0.6b-FLM. Il controllo precedente in Early.62 rifiutava tale risposta. La prova automatica riproduce i metadati con testo sintetico. La verifica del tempo motore XDNA è separata.

The follow-up sent the same fixed counting request four times through loopback with the model already loaded. All four 32-token replies had the same 12-character SHA-256 prefix. Timings exclude the two health checks. The first call took 1.5673 s. The three subsequent calls took 1.3966, 1.3980 and 1.4041 s. The median wall rate was 22.89 tokens/s. FLM reported 41.88, 42.02 and 41.68 decode tokens/s, with a median of 41.88. These short repeated prompts do not measure uncached prefill or a performance advantage over another engine.

The FLM process held the device open and its fdinfo was readable, but the service exposed no DRM engine fields. Consequently the engine time is unknown. The field tools also read [Linux XDNA hardware context counts](https://github.com/torvalds/linux/blob/v7.0/include/uapi/drm/amdxdna_accel.h) on x86-64. The deviceCommands field reports submitted and completed command deltas over unchanged contexts on accel0. Unavailable data, errors, a reset or changed context keys produce null. Counts are device-wide and cannot qualify the per-service timing gate or a concurrent throughput ratio.

Quattro risposte da 32 token hanno prodotto lo stesso prefisso di 12 caratteri dell’hash SHA-256. Esclusa la prima chiamata, la mediana delle tre successive è stata 1,3980 s, pari a 22,89 token/s sulla chiamata locale e 41,88 token/s in decodifica secondo FLM. Il processo apriva il dispositivo ma fdinfo non esponeva i tempi DRM. I conteggi deviceCommands coprono tutto accel0 e restano separati dai tempi del servizio.

A separate device check used the same loaded FLM model and prompt. Three calls each advanced the submitted and completed counters by 599 across four stable contexts, for 1,797 commands completed in total. The operator ran the Linux GET_ARRAY probe under the Lemonade account. The model remained on the reported NPU throughout. This establishes physical activity during the requests. Other clients on the accelerator can contribute. No per-process utilization, exclusive placement or GPU speedup follows from these counts.

Con la stessa domanda, in tre ulteriori prove, ogni richiesta ha prodotto 599 invii e 599 completamenti su quattro contesti stabili. I 1.797 completamenti misurati sul dispositivo confermano attività XDNA durante le richieste. I contatori comprendono anche eventuali altri client. Non si può attribuire una percentuale di utilizzo al singolo processo.

### Comparing request times in a CT without XDNA engine time

One check on the Proxmox CT found four XDNA contexts with no errors and a single owner. One service process held the device open. Zero of the four reported owner IDs matched the process IDs visible in the CT. Linux [amdxdna](https://github.com/torvalds/linux/blob/v7.0/drivers/accel/amdxdna/amdxdna_pci_drv.c) uses pid_nr for the client. A container can use a different PID namespace. Never infer ownership from a single client count or expose host process IDs to Studio.

Use the same loaded FLM model throughout and leave both devices otherwise idle. Save a normal trial first. For a separate diagnostic trial add --sample to --pair or --pair-moe. Both service accounts perform two additional reads in every measured call, including serial controls. They target 125 ms after starting the sampling thread and 500 ms after the first read. Keep these trials separate because sampling can affect latency. The offline analyzer reads a saved report on standard input and needs neither devices nor root.

```bash
probe=/usr/libexec/stratotensor-studio/tools/xdna_pair.py
umask 077
python3 -IB "$probe" --pair > pair.json
python3 -IB "$probe" --pair --sample > sampled.json
python3 -IB "$probe" --analyze < pair.json
```

The report must have the complete balanced schedule, consistent counts, stop reasons and output hashes per engine, valid monotonic clocks and overlapping requests only in the parallel trials. Offline analysis recomputes the numbers from individual rows. It cannot authenticate the file. The following fields express different measurements.

| Field | Interpretation |
|---|---|
| requestTiming.serialOverParallel | Median serial pair span divided by median parallel pair span. Above one means faster completion of the two independent jobs in parallel. |
| requestTiming.excludingSerialGaps | Same comparison with the gap between serial calls removed before taking the median. |
| requestTiming.blockRatios | Ratios for the first four and last four pairs separately. Check both orders before relying on the overall median. |
| requestTiming.gpuCallRatio and npuCallRatio | Parallel over serial median duration for each request. Above one means that request slowed down. |
| engineSamples | Number of positive per-worker GPU and per-service NPU engine-time deltas. Only complete coverage qualifies pairThroughputRatio. |
| deviceActivity | Sums across the entire accel0 device. Missing or inactive samples leave this null. |
| parallelWindowsWithActivity | Number of parallel pairs with overlapping measurement windows entirely inside both calls and positive GPU engine time and XDNA device command deltas. This does not resolve simultaneous hardware cycles. |
| parallelWindowsWithDeviceActivity | Same window check using two positive gpu_busy_percent readings on one AMD render device and rising XDNA commands. Unrelated graphics or compute clients can contribute. |

Exit 2 with status inconclusive can still include requestTiming. Never substitute command counts for milliseconds or sum token rates from different model tokenizers.

### Confronto delle richieste nel CT senza tempi motore XDNA

Nel CT Proxmox i quattro contesti XDNA non mostravano errori e avevano un solo proprietario. Un processo del servizio teneva aperto accel0. Nessun identificativo dei quattro contesti coincideva con il PID visibile nel CT. La numerazione dei processi può cambiare fra host e container. I comandi restano attribuiti all’intero dispositivo.

Conservare il JSON della prova ordinaria. Usare --sample in una prova separata per leggere due volte i contatori durante ciascuna chiamata, compresi i controlli in serie. Con --analyze si possono ricalcolare i tempi dal JSON anche senza privilegi, modelli o acceleratori. Il file deve contenere tutte le otto coppie nell’ordine previsto e risultati stabili per ciascun modello. Il programma controlla gli intervalli e ricalcola le mediane. L’autenticità del file resta da verificare separatamente.

In requestTiming, serialOverParallel maggiore di uno indica che le due richieste indipendenti terminano prima in parallelo. Controllare anche il rapporto senza pause tra le chiamate seriali e i due blocchi da quattro coppie. Per gpuCallRatio e npuCallRatio un valore sopra uno indica un rallentamento del singolo lavoro. Il conteggio parallelWindowsWithActivity richiede finestre sovrapposte interne alle due chiamate con incrementi dei contatori GPU e XDNA. Il campo parallelWindowsWithDeviceActivity considera invece due letture positive di gpu_busy_percent sulla stessa scheda AMD e comandi XDNA in aumento. I dati dei dispositivi possono includere altri client. Il codice 2 con stato inconclusive conserva i tempi delle richieste se validi. La qualifica del rapporto tra motori richiede i tempi DRM di entrambi.

### Strix Halo paired requests

On 23 December 2026 a Proxmox EL10 container ran [Early.62](https://github.com/desalvo/stratotensor/commit/f6e0e75773cb313db7e191cc2dd02c7c8c5f8a2d) with the [1b1e92e probe and two provider modules](https://github.com/desalvo/stratotensor/commit/1b1e92e31e5554df2309021eebd26fc801b04200) in a temporary directory. The only probe edit selected that directory for the adapter imports. The service had 4 GiB effective MEMLOCK. The direct ggml HIP worker on gfx1151 loaded 37 layers of Qwen3-4B-Q4_K_M with eight threads. FLM reported qwen3-0.6b-FLM on XDNA2. After one warm-up per worker the probe ran eight pairs in two balanced blocks. Each model produced an identical digest on its own task across all eight requests. HIP used 276 input tokens and 192 output decisions. FLM used 299 input and 64 output tokens. Both stopped at the length limit. This trial checks repeatability and elapsed time. It does not grade the answers.

| Median over four pairs per mode | Serial | Parallel | Change |
|---|---:|---:|---:|
| Time to finish both jobs | 4,511.33 ms | 2,853.75 ms | −36.74% |
| HIP request | 2,709.01 ms | 2,853.75 ms | +5.34% |
| FLM request | 1,799.17 ms | 2,488.80 ms | +38.33% |
| FLM reported decode | 57.85 tokens/s | 42.31 tokens/s | −26.87% |

The request spans overlapped for a median 2,488.78 ms. All four parallel pairs finished sooner than any serial pair. The ratio of median serial to parallel time was 1.58085, with block ratios of 1.58078 and 1.60147. One serial handoff took 156.87 ms. Removing every serial gap gave 1.58043. Keep latency-sensitive work separate when the individual slowdown matters. The trial does not justify changing automatic placement.

Each FLM call advanced the accel0 submitted and completed counters by 695, or 5,560 completions over the eight measured pairs. Neither engine reported usable DRM deltas. There were no samples inside the shared request window in this run. The hardware result remains inconclusive. The [replay data](../benchmarks/field/strix-halo-xdna-20261223.json) retain the original intervals with a common clock offset, model metadata, output digests and raw counters. To reproduce the wall-time result from the source checkout, use the following command and expect exit 2.

```bash
python3 -IB benchmarks/xdna_pair.py --analyze < benchmarks/field/strix-halo-xdna-20261223.json
```

Nel CT con Early.62 e i tre moduli di prova della revisione 1b1e92e, la durata mediana delle due richieste indipendenti scende da 4,511 s a 2,854 s. Il risparmio è del 36,74%. La singola richiesta Qwen3-4B su HIP richiede il 5,34% in più e Qwen3-0.6B su FLM il 38,33% in più. Il rapporto resta 1,58 anche eliminando le pause tra le chiamate seriali. Per ciascun modello gli otto risultati coincidono. I 5.560 completamenti XDNA si riferiscono a tutto accel0. In questa prova mancano sia i tempi motore DRM sia letture interne all’intervallo comune. Il risultato riguarda i tempi osservati dalle applicazioni e non giustifica una modifica all’instradamento automatico.

### Early.67 sampled Qwen3 trial

On 23 December 2026 the same EL10 CT ran the [packaged probe](https://github.com/desalvo/stratotensor/commit/44717e0ef69ff61e18a1585d5fd42c3efc56347f) with --pair --sample. The [eight recorded pairs](../benchmarks/field/strix-halo-xdna-sampled-20261223.json) have the same model IDs, tasks, lengths, stop conditions and per-model output hashes as the earlier trial. All four parallel pairs finished before the fastest serial pair. Analyze the trials separately because the second one sampled both devices.

| Median over four pairs per mode | Serial | Parallel | Change |
|---|---:|---:|---:|
| Time to finish both jobs | 4,508.79 ms | 2,849.02 ms | −36.81% |
| HIP request | 2,707.13 ms | 2,849.01 ms | +5.24% |
| FLM request | 1,800.97 ms | 2,463.24 ms | +36.77% |

The ratio of median times was 1.58258, or 1.58204 excluding serial gaps. The two blocks yielded 1.58278 and 1.58340. In all four parallel windows both card readings were positive and XDNA completed 148, 144, 148 and 147 commands respectively. There were 5,560 completions over the eight full FLM calls. Other clients can contribute to device counters. Neither service exposed usable DRM engine time. The analyzer returns 2 and preserves the request timings. Studio recomputes positive windows locally when opening the file.

~~~bash
python3 -IB benchmarks/xdna_pair.py --analyze < benchmarks/field/strix-halo-xdna-sampled-20261223.json
~~~

Nel CT con Early.67 le quattro coppie parallele terminano tutte prima della coppia seriale più rapida. Il risparmio mediano è del 36,81% per due richieste indipendenti. La singola richiesta rallenta su entrambi i dispositivi. Le due letture della GPU sono positive e i comandi XDNA avanzano in ognuna delle quattro finestre parallele. I contatori comprendono eventuali altri client. Il codice 2 segnala che manca il tempo DRM per processo. I risultati riguardano il modello denso sulla GPU. La prova MoE si è fermata prima della prima coppia.

### Checking MoE memory in a CT

In the same CT, Early.67 reported 4 GiB effective MEMLOCK for lemond and the vendor unit requested 4 GiB. A matching runtime override was still present. The Studio test returned 32 tokens in 1.382 s and 599 submissions and completions on accel0. Delete from disk was visible. Cold boot and destructive deletion were not tested.

The separate Qwen4-35B-A3B-Q4_K_M probe found a supported plugin and 32,897,838,496 bytes of model parts. HIP reported 114,679 MiB free, while the host/CT probe saw 30,366 MiB available. The shared-memory check took the smaller reading, subtracted 4,352 MiB and applied the 40,960 MiB probe ceiling. This left 26,014 MiB for 31,374 MiB of weights, a 5,360 MiB shortfall. No MoE timing was collected. The later CT snapshot reported 40,000 MiB total and approximately 8.12 GiB charged to lemond. The root cgroup reported max. Check the actual host reservation and available memory before changing the CT allocation.

With the updated probe, run this check as root on the Studio server. It uses stratostudio, checks for model parts and queries the HIP worker without loading weights, starting FLM or generating text. A budget-ok result is a snapshot. The real trial rechecks admission and verifies the weights. A refusal returns 2 and gpu.reason. For budget, gpu.admission lists the values in MiB. The web reader also recognizes the older generic startup failure without inventing a cause.

~~~bash
probe=/usr/libexec/stratotensor-studio/tools/xdna_pair.py
umask 077
python3 -IB "$probe" --check-moe && python3 -IB "$probe" --pair-moe --sample > xdna-moe-sampled.json
~~~

Con Early.67 la prova della GUI ha restituito 32 token in 1,382 s con 599 comandi inviati e completati sul dispositivo. Il limite di lemond era 4 GiB. Il pulsante di eliminazione era visibile. Restano da verificare un avvio completo senza override temporaneo e la rimozione effettiva di un modello sacrificabile.

Per il MoE sono necessari almeno 35.726 MiB disponibili sia per HIP sia nel CT con la riserva rilevata. Il CT ne mostrava 30.366. Alzare il limite del worker non aumenta la RAM disponibile. Verificare la capacità dell’host prima di assegnare più memoria al CT. Con il nuovo comando --check-moe si può controllare il margine senza caricare i pesi. Il test vero ripete il controllo e verifica i file. Il risultato budget-ok non garantisce il caricamento.

### Early.67 sampled Qwen4 MoE and Qwen3 FLM

On 23 December 2026 the resized Proxmox CT exposed 64,000 MiB total. After the operator loaded qwen3-0.6b-FLM, the [Early.67 probe](https://github.com/desalvo/stratotensor/commit/44717e0ef69ff61e18a1585d5fd42c3efc56347f) ran --pair-moe --sample. The [eight pairs](../benchmarks/field/strix-halo-xdna-moe-20261223.json) retain the original timing intervals with a common clock offset. HIP used ggml, 41 GPU layers and eight threads for Qwen4-35B-A3B-Q4_K_M. The analysis task had 288 prompt tokens and 192 output decisions. FLM used 299 input and 64 output tokens for the Italian task. Each model reached the length limit and repeated its own output digest throughout. The FLM digest also matched the earlier dense trial. These are independent requests.

| Median over four pairs per mode | Serial | Parallel | Time change |
|---|---:|---:|---:|
| Both requests | 6,569.61 ms | 4,788.54 ms | −27.11% |
| GPU request | 4,711.59 ms | 4,788.53 ms | +1.63% |
| NPU request | 1,791.21 ms | 2,220.87 ms | +23.99% |

Even the slowest parallel pair (4,809.33 ms) finished sooner than the fastest serial pair (6,467.83 ms). The median serial span divided by the parallel median was 1.37195, with block ratios of 1.37623 and 1.36876. Two serial handoffs exceeded 130 ms. Removing every serial handoff before computing the median gives 6,502.80 ms and a 26.36% reduction. The typical request overlap was 2,220.87 ms. These measurements favor concurrent service for independent jobs when the longer individual wait is acceptable. They do not measure a single model split across devices.

For each call the reader divides generated decisions or tokens by elapsed wall time and then takes the median for each mode. GPU rates were 40.75 and 40.10 decisions/s. NPU rates were 35.73 and 28.82 tokens/s. FLM separately reported median decode rates of 58.15 and 47.67 tokens/s. Never add rates from different tokenizers. The updated terminal reader prints a short explanation on standard error and keeps the JSON on standard output. Studio recalculates both rates from the rows.

All four parallel windows had two positive AMD card readings and XDNA completed 166, 166, 158 and 163 commands in the respective sampled intervals. Across eight whole FLM calls, accel0 completed 5,560 commands. Other clients can contribute. Neither engine exposed a positive per-process DRM delta. Expect exit 2 with status inconclusive. To replay without touching either accelerator, run the following command.

~~~bash
python3 -IB benchmarks/xdna_pair.py --analyze < benchmarks/field/strix-halo-xdna-moe-20261223.json
~~~

Con Early.67, dopo il caricamento di Qwen3-0.6B su FLM, il test MoE ha completato quattro coppie seriali e quattro parallele. I 41 layer di Qwen4-35B-A3B-Q4_K_M erano sulla GPU. La mediana per la coppia scende da 6,570 a 4,789 s, con un risparmio del 27,11% che resta del 26,36% escludendo le pause. Le singole richieste rallentano dell’1,63% su GPU e del 23,99% su NPU. Il parallelismo conviene per smaltire lavori indipendenti quando il maggior tempo di attesa individuale è accettabile.

Per la chiamata completa la GPU passa da 40,75 a 40,10 decisioni/s e la NPU da 35,73 a 28,82 token/s. Il lettore calcola la velocità di ogni chiamata prima della mediana. Il terminale separa il riepilogo dal JSON e Studio ricalcola i valori localmente. Gli output coincidono nelle otto prove di ciascun modello. Tutte le finestre parallele mostrano attività di entrambi i dispositivi. I 5.560 completamenti XDNA si riferiscono a tutto accel0. Il codice 2 segnala la mancanza di tempi motore per processo.

### Same-answer draft trial

On an idle RPM server with matching plugins and only qwen3-0.6b-FLM loaded in Lemonade, run the following command as root in the CT. No change to Studio settings is required. The probe launches its own GPU worker under the Studio service account. Keep the GPU free, including weights resident in other processes. Recheck the memory budget if admission fails.

Su un server RPM libero con plugin allineati e solo qwen3-0.6b-FLM caricato in Lemonade eseguire il comando da root nel CT. La prova avvia un processo GPU separato con l’utente di Studio. Non servono modifiche alla configurazione del servizio. Controllare il budget se altri processi mantengono pesi in memoria.

```bash
(
  umask 077
  f=$(mktemp /root/xdna-draft-XXXXXX.json) || exit 1
  rc=0
  runuser -u stratostudio -- /usr/bin/python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_draft.py --bench >"$f" || rc=$?
  echo "exit=$rc $f"
)
```

The two local models get the same messages with their own templates. The original helper supplied one draft of up to 16 FLM tokens. See protocol 3 below for streaming. The target tokenizes it without interpreting special markers. Every target token already emitted must match the draft prefix before a continuation qualifies. The GPU checks blocks of up to seven, retains its own decisions, rolls back rejected cache entries and stops using the draft on divergence. A target correction or bonus always fits the budget. Dense workers discard only the rejected suffix. The Qwen4 hybrid path below reconstructs state.

The five public workloads are count, analysis, Italian, code and long context. Discard one warm call of each kind per case after checking equality. Four calls per mode follow in balanced order. Each cooperative call starts the helper during target processing and includes its startup, placement checks and synchronization in elapsed time. The median GPU-only time divided by the cooperative median is gpuOverDraft. Values above one favor the cooperative run alone. This ratio excludes the extra control run required by the experimental Studio profile. waitMs includes retokenization. The acceptance fraction counts offered target tokens only and is null when no proposals qualify. A zero numerator is a valid observation. Timings alone cannot demonstrate simultaneous hardware execution. The benchmark report retains digests and metrics, never prompts, answers or raw IDs. Exit 2 indicates incomplete evidence or divergence. The separate --chat mode deliberately sends UTF-8 standard input to both local models and writes the verified answer as JSON to standard output. Keep that output private.

La prova originale usava una bozza di massimo 16 token FLM. Per lo streaming vedere il protocollo 3. La GPU applica il proprio tokenizer, confronta tutto il prefisso generato e verifica fino a sette proposte alla volta. Alla prima differenza elimina le posizioni speculative dalla cache e prosegue da sola. Sul modello denso basta eliminare il suffisso. Per Qwen4 si applica la ricostruzione descritta sotto. Per ciascuno dei cinque casi pubblici si scartano due chiamate di riscaldamento dopo il confronto e si misurano quattro prove per modalità. gpuOverDraft è il rapporto tra le mediane GPU da sola e GPU con bozza, inclusa l’attesa di FLM. Oltre uno è più veloce la singola prova cooperativa. Studio aggiunge il costo della risposta di controllo. waitMs include la nuova tokenizzazione. acceptance vale null se nessun token è stato proposto. I tempi non attribuiscono l’attività ai singoli dispositivi. Il rapporto --bench contiene impronte e metriche. Il codice 2 segnala una prova incompleta o una divergenza. Con --chat l’ingresso standard va a entrambi i modelli e l’uscita contiene la risposta privata in JSON.

Local synthetic evidence on 2026-12-23 used the pinned llama.cpp revision ce8635e3 and the CPU-check path. With 32 decisions a matching run accepted 27 of 27 offered tokens. A forced mismatch accepted 3 of 7. A wrong initial token produced zero offers. All target IDs matched the control after rollback. These are protocol tests. The Strix Halo timing and useful acceptance rate remain open.

#### Qwen4 MoE draft trial

Use the same CT command above with `--bench-moe` in place of `--bench`. The target is Qwen4-35B-A3B-Q4_K_M with 41 GPU layers on gfx1151:0, eight threads, all model parts verified and the MoE memory reserve applied. Keep only qwen3-0.6b-FLM loaded in Lemonade. Install matching Studio and ggml HIP packages with draftReplay support. The separate `--chat-moe` switch shares stdin with both local models and writes the verified answer. The Studio setting is optional for the CLI.

Qwen4 combines attention and recurrent memory. When a speculative block contains a rejected token, the worker clears both, repeats the original prefill, then feeds the confirmed output prefix before consuming the correction. A mismatch on the first token needs no replay because no draft input has entered the target. At most one replay occurs per turn. The control checks the complete result, including EOS. Any difference suppresses the answer.

The six public cases include the mixed-domain MoE prompt. Each has two warmups and eight timed calls. Each assisted row reports replayTokens and replayMs. The case totals replays and replayMs count recoveries and their cumulative cost across the four timed assisted calls. Recovery is already included in draftMs. The synthetic CPU test in rpm/check_qwen4.py used two layers and two active experts out of four. With 114 and 770 input tokens, all 24 output IDs matched after deliberate errors following four or twelve correct tokens. See the field results below.

**Prova sul CT**. Usare il comando precedente sostituendo `--bench` con `--bench-moe`. Servono il modello Qwen4-35B-A3B-Q4_K_M completo su disco, 41 layer sulla GPU libera, otto thread, pacchetti compatibili con draftReplay e solo qwen3-0.6b-FLM caricato in Lemonade. Per la CLI non occorre abilitare la funzione in Studio. `--chat-moe` invia il testo in ingresso a entrambi i modelli locali e stampa la risposta verificata.

Se un blocco contiene un token errato, il motore azzera lo stato ricorrente e la cache di attenzione, ricalcola il prompt e reinserisce il prefisso confermato prima della correzione. Se diverge il primo token, la bozza non è ancora entrata nel modello e non serve ricalcolare. Il confronto include la fine della risposta. Una divergenza blocca la risposta.

I sei casi includono il compito multidisciplinare MoE, per 12 riscaldamenti e 48 misure. Ogni riga assistita indica i token ricalcolati e i millisecondi impiegati. Per ciascun caso replays e replayMs sommano ricostruzioni e durata sulle quattro prove assistite misurate. Il tempo è già incluso in draftMs. Il test CPU con pesi sintetici ha confermato tutti i 24 token dopo errori inseriti nel primo o secondo blocco. Seguono i risultati su Strix Halo.

#### Qwen4 on Strix Halo, Early.73

With the original blocking helper, all 48 timed calls matched the reference for their workload. Each mode produced 3,968 tokens. Total wall time rose from 100.90 s to 137.52 s (+36.29%), reducing throughput from 39.32 to 28.85 tokens/s. This excludes warmups and compares the two arms separately. Studio verification pays for both. Twelve rejected blocks required 6,400 replayed tokens and 6.46 s of recovery. The counting case supplied 56 of the 68 accepted proposals. Only 12 of 84 were accepted elsewhere. The following times are medians of four calls per mode in milliseconds.

| Case | GPU | GPU with FLM | Accepted / offered |
| --- | ---: | ---: | ---: |
| Count | 812 | 1848 | 56 / 56 |
| Analysis | 4754 | 6399 | 12 / 28 |
| Italian | 4762 | 6392 | 0 / 28 |
| Code | 4720 | 6058 | 0 / 0 |
| Long | 5468 | 7649 | 0 / 28 |
| MoE | 4711 | 6069 | 0 / 0 |

Sul CT con Radeon 8060S e XDNA2 le 48 prove a tempo hanno confermato il risultato di riferimento. Con Early.73 il tempo totale delle sole chiamate assistite è aumentato del 36,29%. Escludendo il conteggio, la GPU ha accettato 12 proposte su 84. Per l’uso ordinario conviene mantenere ggml HIP finché una nuova misura dimostri un vantaggio.

#### Draft protocol 2 (Early.74)

Install matching server, HIP and Lemonade plugin builds, restart Studio when idle and repeat the CT command with `--bench-moe`. The default policy polls a persistent local adapter after odd target positions through 15, starting at one on dense or five on MoE. Two budget slots must remain. The five-token threshold is experimental. A miss continues GPU generation immediately. The caller still drains the single FLM request and validates placement before returning. A short answer can end before any poll. The assistant generates no further proposals that turn.

The `studio-xdna-draft-2` report aggregates measured calls only in `summary`. Positive `latencyChangePct` means slower. Per assisted call, `after` counts target tokens before receipt. `too-short` means no eligible poll, `expired` means no reply at the last poll and `no-offer` means no usable continuation. A partial match is `rejected` if any offered token failed. `targetMs` plus `tailMs` gives `callMs`. The helper's HTTP time (`requestMs`), placement checks and adapter overhead overlap GPU work. Poll time includes retokenization. Verification includes any state save and recovery. Do not add these intervals. No timing here proves physical engine overlap.

For separate blocking controls use `--bench-moe --sync` and `--bench-moe --snapshot`. Both wait after prefill using the same persistent adapter. The latter saves one request-local hybrid state in RAM before the first offer, capped at 64 MiB through Early.81. See [Early.82](#early82-recovery) for the dynamic cap. Compare `savedBytes`, `saveMs`, `restoredTokens` and replay cost against the synchronous control. A missing or unusable checkpoint falls back to full reconstruction. Studio never enables this experiment.

Aggiornare insieme il server e i plugin HIP e Lemonade. Riavviare Studio a macchina libera e ripetere la prova con `--bench-moe`. La GPU procede mentre FLM prepara la bozza. Con Qwen4 la prima verifica avviene dopo cinque token. Se FLM arriva tardi la GPU prosegue da sola. Il tempo finale include l’attesa residua e il controllo della NPU. In `summary` un valore positivo di `latencyChangePct` indica un rallentamento. Per misurare il costo del salvataggio in RAM confrontare separatamente `--bench-moe --sync` e `--bench-moe --snapshot`. Entrambi attendono la bozza dopo il prefill. Il salvataggio resta escluso dalla chat.

#### Early.74 on physical Strix Halo

Every timed prompt and output digest matched the corresponding Early.73 row. Per mode the six cases produced 3,968 tokens. The control took 100.410 s (39.52 tokens/s). With FLM the total fell from 137.524 s to 103.599 s (38.30 tokens/s), still 3.18% slower than the new control. All 24 helper replies missed the final poll at position 15. The target offered zero proposals. The 2.512 s helper tail accounts for 78.74% of the 3.190 s penalty. Excluding counting, the penalty was 0.62%. A separate local streaming probe saw the first event at 1.374 s and the final event at 1.516 s. An event can contain only a role. The counting control median was 0.813 s.

Sul CT Early.74 ha confermato tutti i risultati di Early.73. La penalità è scesa dal 36,29% al 3,18%. Tutte le 24 bozze sono arrivate dopo l’ultimo controllo. Nessun token NPU ha contribuito alla generazione. Senza il conteggio la penalità è stata dello 0,62%.

#### Draft protocol 3

Use the same CT command with `--bench-moe`. The default opens one local SSE stream per eligible turn, bounded by the requested budget and 256 FLM tokens. Each update is retokenized from the beginning. All emitted target IDs must match. One trailing draft token is withheld to allow tokenizer merges. Verification windows grow from two to four, six and seven on success. A disagreement, excessive lag or measured block cost ends proposals. The worker asks the adapter to close the stream on the next content delta and rechecks placement. This does not guarantee immediate backend cancellation. After a rejection the target recovers once and continues alone. No helper text reaches the UI. The control run remains mandatory.

`summary.helperCalls` and `bypassed` distinguish measured NPU calls from second GPU-only passes. A previous first-content measurement on the same worker expires after 60 seconds. If the control is faster, the default can skip FLM. Total times include those passes. For an unconditional streaming comparison use `--bench-moe --force-stream`. To reproduce the original 16-token window use `--bench-moe --opportunistic`. Blocking controls are unchanged. `firstContentMs` measures HTTP time to the first nonempty text delta, including server overhead. `chunks` is a frame count. Missing stream usage gives null helper tokens. `windows` lists the target position, proposed count and accepted count per block. `stops` gives the reasons for ending proposals. `transport` records SSE, a buffered JSON reply or a bounded non-streaming retry on explicit request rejection. No hardware gain is assumed.

Sul CT eseguire `--bench-moe` con i pacchetti allineati. La GPU continua a generare durante lo streaming e ritokenizza ogni aggiornamento. Verifica blocchi da due a sette token solo se tutto il prefisso coincide. In caso di ritardo, divergenza o costo eccessivo interrompe le proposte. Il confronto integrale con la GPU resta obbligatorio. `helperCalls` conta le richieste effettive e `bypassed` le prove concluse con la sola GPU. La stima del primo contenuto scade dopo 60 secondi. Per forzare lo streaming usare `--bench-moe --force-stream`. Per ripetere la politica Early.74 usare `--bench-moe --opportunistic`. I frammenti ricevuti non equivalgono a token. Occorre una nuova misura fisica.

#### FLM after an interrupted stream

On Early.77 the GPU control completed with 41 layers. FLM returned a valid first content delta and the verifier stopped the stream. At 1 ms after the stop the same live NPU binding reported `in_use`. At 51 ms it reported `ready`. The original immediate check failed before the first case was recorded. Those two samples bound the transition in that observation only.

Studio now retries the health read only after an interrupted SSE response and only for that same live FLM binding while it reports `in_use`. It allows seven retries within a 500 ms window. Each HTTP read retains the local transport timeout. The time is included in `placementMs`. It never repeats the completion. Changed identity or placement, watchdog resets and persistent occupation still fail. The adapter reports bounded error categories such as `flm-stop-timeout`, `flm-placement` and `flm-invalid-stream`.

With compatible Studio and NPU plugin packages installed and only the Qwen3 helper loaded, first run

```bash
runuser -u stratostudio -- python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_draft.py --check-stream
```

Look for `stream-ready`, one interrupted content chunk and a complete second SSE call on the same adapter. The report excludes generated text. Only then run `--bench-moe` with a free GPU. The check cannot establish a speedup or output parity.

Con Early.77 il controllo GPU ha completato la prova con 41 layer. Dopo il primo frammento valido, lo stesso modello FLM sulla NPU risultava `in_use` a 1 ms dallo stop e `ready` a 51 ms. Il controllo immediato interrompeva il test. Ora Studio può ripetere soltanto la lettura dello stato dopo uno stop SSE, fino a sette volte nella finestra di 500 ms. Ogni lettura conserva il timeout del trasporto. Il tempo rientra in `placementMs`. Se cambiano modello o dispositivo, se interviene il watchdog o se il modello resta occupato, la prova fallisce.

Con Studio e plugin aggiornati e solo Qwen3 sulla NPU, usare il comando precedente. `stream-ready` indica una prima risposta interrotta e una seconda completa sulla stessa sessione. Il JSON esclude il testo generato. Per misurare prestazioni ed equivalenza eseguire poi `--bench-moe` a GPU libera.

#### Diagnosing an incomplete draft run / Diagnosi di una prova incompleta

Read `status`, `stage` and `reason` first. For a failed case, `failure.phase` separates warmup from measurement. Only measured calls have `trial` (1–8 within the case). `mode` identifies the GPU control or draft run. If `bypassed` is true the draft pass ran on the GPU alone. `step` records preparation, the target call, a helper poll or drain, evidence validation, metrics, parity or case aggregation. For example, `flm-drain` means the target returned and the trial was waiting for the helper to finish. A draft deadline closes the target worker and reports `benchmark-hip-timeout`. A failed shutdown leaves the benchmark incomplete even after six matching MoE cases. Compare timings only for a complete matched run.

Leggere prima `status`, `stage` e `reason`. Per un caso fallito, `failure.phase` distingue il riscaldamento dalla misura. Il campo `trial` è presente solo per le otto chiamate misurate di ogni caso. `mode` identifica il controllo GPU o la prova assistita. Se `bypassed` è vero, ha lavorato solo la GPU. `step` individua preparazione, chiamata GPU, lettura o attesa finale di FLM, validazione dei dati, metriche, confronto o aggregazione. Ad esempio, `flm-drain` indica che la GPU ha risposto e la prova attendeva la conclusione di FLM. Alla scadenza del tempo per la bozza, Studio chiude il worker e segnala `benchmark-hip-timeout`. Un errore in chiusura lascia la prova incompleta anche dopo sei casi MoE concordi. Confrontare i tempi solo con esito `matched`.

### Early.80 · Physical CT / Prova sul CT

Six Qwen4 MoE cases per mode, 24 controls and 24 comparisons each. All 144 measured rows matched the corresponding reference. Each side generated 3968 tokens per mode. Results apply only to this run.

Sei richieste Qwen4 MoE per modalità, ognuna con quattro controlli e quattro confronti. Le 144 misure coincidono con i rispettivi riferimenti. Ogni lato ha generato 3968 token per modalità. I risultati riguardano questa prova.

| Mode / Modalità | Latency / Latenza | Accepted / Offered | Replay | Replayed tokens | Replay ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stream | +0.24% | 0/0 | 0 | 0 | 0 |
| Sync | +32.58% | 68/140 | 12 | 6400 | 6502 |
| Snapshot | +33.07% | 68/140 | 12 | 6400 | 6570 |

Streaming reached 39.40 tokens/s against 39.49 on HIP alone. Four calls bypassed FLM. All 20 SSE prefixes diverged after 51–69 target decisions. Median first content took 1767 ms. Excluding counting, synchronous acceptance was 12/84. None of the 16 snapshot attempts saved or restored state. Early.80 could not distinguish a zero size, an excessive size or an incomplete write.

Lo streaming ha raggiunto 39,40 token/s contro 39,49 sulla sola GPU. Quattro richieste hanno saltato FLM. Tutti i 20 prefissi SSE divergevano dopo 51–69 decisioni. Mediana al primo contenuto di 1767 ms. Escluso il conteggio, il percorso sincrono ha accettato 12 token su 84. Nessun salvataggio o ripristino in 16 tentativi. I dati Early.80 non distinguono dimensione nulla, dimensione eccessiva e scrittura incompleta.

### Early.81 field suite

With matching Early.81 packages and weights, the GPU idle and only qwen3-0.6b-FLM loaded in Lemonade, run as root. The command uses fixed public cases and loads each GPU policy separately. It stops on the first operational error or parity failure. Preserve the partial JSON on failure.

Con pacchetti e pesi corrispondenti, GPU libera e solo qwen3-0.6b-FLM caricato in Lemonade, eseguire come root. La prova usa esempi pubblici fissi e ricarica la GPU per ciascuna modalità. Al primo errore operativo o di parità si ferma. Conservare anche il JSON parziale.

```bash
draft=/usr/libexec/stratotensor-studio/tools/xdna_draft.py
out=$(mktemp /tmp/xdna-81-XXXXXX.json) || exit 1
runuser -u stratostudio -- python3 -IB "$draft" --suite-moe >"$out"
rc=$?
printf 'exit=%s report=%s\n' "$rc" "$out"
```

| runs | Interpretation | Lettura |
| --- | --- | --- |
| stream-stop | Interrupt and reuse the same adapter. | Arresto e riuso dello stesso adattatore. |
| template | --check-template compares default and requested thinking-off in ABBA order at 32 tokens. Compare first content only on complete SSE. The provider may ignore the option. | ABBA a 32 token, tempo al primo contenuto confrontabile solo su SSE completo. Il provider può ignorare la richiesta. |
| context | --check-assist runs local retrieval and checks facts and citation. overlapMs measures overlapping calls, including adapter time. | Prova RAG con riscontro di fatti e citazione. overlapMs include gli adattatori e non prova attività simultanea dei motori. |
| snapshot | --bench-moe --snapshot reports requiredBytes, writtenBytes, saveStatus, restoreStatus and restoreMs. Replay remains available above 64 MiB. | Dimensioni, esito di salvataggio e ripristino e tempo. Oltre 64 MiB si usa il ricalcolo se necessario. |
| stream | --bench-moe records adaptive skips and compares first stable tokens after target tokenization. | Salti adattivi e confronto iniziale dei token stabili con il vocabolario GPU. |
| fast-stream | --bench-moe --fast-stream requests thinking off and limits FLM to 32 tokens without adaptive skips. | Richiede ragionamento disattivato e limita FLM a 32 token senza salti adattivi. |
| realign | --bench-moe --realign retries once on an early mismatch before any offer with at least 32 decisions left. Up to 2048 bytes of the current target response go back to FLM. | Un nuovo tentativo prima della prima proposta con almeno 32 decisioni residue. FLM riceve fino a 2048 byte del prefisso GPU corrente. |

The verifier retokenizes the new continuation with the target vocabulary. A rejected proposal cannot be reused. No future target tokens or control text are provided to FLM. Compare firstCommon with firstCompared on each row. This measures prefix agreement across different models, not identity of their vocabularies. Check factsPassed, comparable, fallback and timings separately even when the suite completes.

La GPU tokenizza di nuovo la continuazione. Una proposta respinta viene abbandonata. FLM non riceve token futuri né testo del controllo. Confrontare firstCommon e firstCompared per ogni misura. Indicano la concordanza dei prefissi tra modelli diversi. Anche a prova completata verificare separatamente factsPassed, comparable, fallback e tempi.

### Early.81 CT results / Risultati sul CT

Qwen4-35B-A3B-Q4_K_M on gfx1151 with 41 GPU layers, eight threads and qwen3-0.6b-FLM on XDNA2. Each completed policy covered six cases, 48 measured rows and 3968 generated tokens per mode. All 144 rows plus the eight completed counting rows for realignment matched the corresponding reference digests, stop and counts.

Qwen4 con 41 strati sulla GPU, otto thread e Qwen3 FLM su XDNA2. Ogni modalità completata copre sei casi, 48 misure e 3968 token per lato. Le 144 misure e le otto righe di conteggio completate nel riallineamento coincidono con i riferimenti per impronte, arresto e conteggi.

| Policy | GPU tok/s | Assisted tok/s | Latency / Latenza | Accepted / Offered |
| --- | ---: | ---: | ---: | ---: |
| Snapshot | 39.34 | 29.55 | +33.10% | 68/140 |
| Adaptive stream | 39.34 | 39.34 | +0.016% | 0/0 |
| Fast stream | 39.48 | 38.62 | +2.24% | 0/0 |

All 16 attempted snapshots required 64.12–88.68 MiB, above 64 MiB. Twelve replays took 6.48 s in total. The adaptive path skipped 17 of 24 calls. The four template measurements had identical output and median first content of 1134 vs 1141 ms. The RAG trial fell back to local ranking, passed three literal checks and repeated a distractor. Realignment stopped at analysis trial 2 with benchmark-hip-generation. The failed frame was unavailable. Two observed prefix patterns reproduced the old validator error with synthetic replies.

I 16 snapshot richiedevano 64,12–88,68 MiB, oltre il limite di 64 MiB. Dodici ricalcoli hanno richiesto 6,48 s complessivi. Il percorso adattivo ha saltato 17 chiamate su 24. I quattro campioni del template hanno prodotto la stessa risposta, con mediana al primo contenuto di 1134 e 1141 ms. La prova RAG ha usato la selezione locale e ha superato tre controlli, ripetendo un dato estraneo. Il riallineamento si è fermato alla seconda misura di analysis. Mancava il messaggio esatto dell'errore. Due sequenze osservate hanno riprodotto il difetto con risposte sintetiche.

### Early.82 recovery

Use matching Studio, HIP and Lemonade packages, an idle GPU, installed MoE weights and only qwen3-0.6b-FLM loaded in Lemonade. Run as root. The shorter check uses the public cases and runs stop/reuse, RAG, snapshot and realignment in that order. Keep the report even on failure.

Con Studio e plugin HIP e Lemonade aggiornati, GPU libera, pesi MoE installati e solo qwen3-0.6b-FLM caricato, eseguire come root. La prova breve usa i casi pubblici ed esegue arresto e riuso, RAG, snapshot e riallineamento. Conservare il file anche in caso di errore.

```bash
draft=/usr/libexec/stratotensor-studio/tools/xdna_draft.py
out=$(mktemp /tmp/xdna-82-XXXXXX.json) || exit 1
runuser -u stratostudio -- python3 -IB "$draft" --check-moe-recovery >"$out"
rc=$?
printf 'exit=%s report=%s\n' "$rc" "$out"
```

- `suite-complete` confirms execution. Inspect `rankingValid` and `contextFacts` independently. The NPU must return exactly one JSON object with intent and one to three distinct in-range integer source positions. Truncation or malformed output activates local ranking. Only original excerpts reach the GPU as evidence.
- `snapshotLimitBytes` is sampled per request after loading the model. The cap is the remaining visible host and cgroup headroom after the configured reserve and 4096 MiB MoE margin, bounded to 0–128 MiB. Missing headroom disables saving. An over-limit or failed allocation preserves full replay. Compare saved bytes, restored tokens and total time before judging the benefit.
- `firstAt` and `firstCompared` describe the initial stable prefix. `rebasedAt`, `rebaseCompared` and `rebaseCommon` describe the actual divergence. A complete initial match can precede a later mismatch. No answer is accepted on that observation alone. Compare all GPU decisions and decoded output.

- `suite-complete` conferma l'esecuzione. Verificare a parte `rankingValid` e `contextFacts`. La NPU deve produrre un solo oggetto JSON con intento e da una a tre posizioni intere distinte e valide. In caso di troncamento o formato errato interviene la ricerca locale. Solo gli estratti originali costituiscono le fonti della GPU.
- `snapshotLimitBytes` viene calcolato a ogni richiesta dopo il caricamento. Dal minimo della memoria disponibile visibile su host e cgroup si tolgono la riserva configurata e 4096 MiB per MoE. Il limite è compreso fra 0 e 128 MiB. Se manca la misura si salta il salvataggio. Se lo spazio è insufficiente o l'allocazione fallisce resta il ricalcolo completo.
- `firstAt` e `firstCompared` descrivono il primo prefisso stabile. `rebasedAt`, `rebaseCompared` e `rebaseCommon` descrivono la divergenza effettiva. Dopo una prima concordanza può comparire una differenza. Restano obbligatori i confronti delle decisioni GPU e della risposta completa.

### Early.82 field results on Strix Halo

The operator report (SHA-256 a28ed768bc3275b1bdbf3653b093ee51d9f31bcb475f6bd2dbb9b99b4de58236) completed stream interruption and reuse, context, snapshot and realignment with Qwen4-35B-A3B-Q4_K_M and qwen3-0.6b-FLM. Across six cases and 48 rows per policy, output digests, decision counts and stop reasons matched the GPU for every run. Snapshot saved 16 of 16 attempts and restored all 12 required checkpoints. Peak size was 92,987,564 bytes under the 128 MiB cap. Throughput was 30.87 versus 39.35 GPU tokens/s. Realignment ran 20 continuations with zero offered tokens, 38.26 versus 39.43 GPU tokens/s. No speedup.

Context passed the four fact, time, citation and distractor checks through the explicit source fallback. The helper ranking was invalid. New reports distinguish valid, truncated, invalid-json, size-or-depth, schema, indices and unavailable in rankingStatus. No generated text is retained. The cause of the earlier failure cannot be inferred.

IT · Le 96 misure concordano con la GPU. Riusciti 16 salvataggi su 16 e 12 ripristini su 12. Il riallineamento ha eseguito 20 continuazioni senza proporre token. I quattro controlli sulle fonti sono riusciti grazie alla selezione di riserva. La classificazione NPU rimane non valida. Le nuove misure distinguono la causa senza conservare il testo generato. La velocità della NPU non blocca la RC.

### Early.84 software overhead / Costi software

Run `python3 -IB benchmarks/accelerator_overhead.py` from the source root on Linux. The adapter test uses synthetic HTTP replies on loopback. It measures the entire completion call including process startup. The pipe test uses a Python child with fixed JSON responses. It excludes two warmups per batch. Each comparison alternates execution order. These medians describe one development environment and cannot establish accelerator throughput.

Eseguire il comando dalla radice del progetto su Linux. Le risposte HTTP simulate misurano il costo della chiamata completa, incluso l’avvio dei processi. Per le pipe un processo Python restituisce JSON di lunghezza prestabilita. Si escludono due esecuzioni iniziali per blocco e si alterna l’ordine. Le mediane riguardano un singolo ambiente di sviluppo. Per misurare i token al secondo occorrono i modelli e i dispositivi fisici.

| Operation / Operazione | Samples per path / Campioni | Legacy ms | Early.84 ms |
| --- | ---: | ---: | ---: |
| Synthetic Lemonade / Lemonade simulato | 10 | 369.27 | 117.72 |
| 48 B payload | 60 | 0.276 | 0.027 |
| 8192 B payload | 60 | 3.060 | 0.046 |
| 32768 B payload | 60 | 11.468 | 0.134 |

The C++ reference test checks 560 greedy selections and all 256 partial counts across eight rows. Repeat on the physical GPU to assess dispatch, output parity and tokens per second. / Il test C++ confronta 560 selezioni e tutti i 256 conteggi parziali su otto righe. Sulla GPU fisica restano da verificare esecuzione, parità delle risposte e velocità.

### Early.84 field results on Strix Halo

The operator's focused report from 25 December (SHA-256 `fba3336410c5f6b5dffcba7132e51325e19a494485d5416b7fc2072a4f9349fa`) used Qwen4-35B-A3B-Q4_K_M, 41 layers, eight threads, a 40960 MiB budget and qwen3-0.6b-FLM. SSE stopped after one chunk and delivered 32 on reuse. For each policy we recomputed the summary from six cases, four target and four assisted measurements per case, 3968 generated tokens per mode. All 96 rows match Early.82 in mode, input and output digests, decision and prompt counts and stop reason. These reports do not isolate kernel costs or supply per-process device counters.

| Policy / Modalità | GPU tok/s | GPU + FLM tok/s | Latency / Latenza | Accepted / Offered |
| --- | ---: | ---: | ---: | ---: |
| Snapshot | 39.40 | 30.89 | +27.57% | 68 / 140 |
| Realign | 39.50 | 38.40 | +2.88% | 0 / 0 |

All 16 snapshot saves and 12 required restores succeeded. Helper waits totaled 33.65 s. Realignment used 44 requests, including 20 continuations. As a sensitivity check, substituting each measured average decode rate for the live poll rate and assuming zero drain delay would exclude 19 of 20 retries in isolation. This estimate excludes cooldown and cannot predict hardware speedup. The context test passed all four checks using the cited source after rejecting the ranking (`indices`). Ranking took 1979 ms, overlapping 1083 ms of planning. The report does not distinguish an invalid type, range, count or repeated index.

IT · Le 96 righe corrispondono alla Early.82 per input, output, conteggi, arresto e modalità. Sono riusciti 16 salvataggi e i 12 ripristini necessari. Il riallineamento ha inviato 44 richieste senza proporre token. Applicando la velocità media di decodifica a ogni tentativo, senza tempo di chiusura né pausa adattiva, 19 rilanci su 20 risulterebbero tardivi. Il risultato va verificato sul dispositivo. I quattro controlli RAG sono riusciti grazie alla fonte citata dopo il rifiuto degli indici. Mancano contatori per processo e misure isolate del kernel.
