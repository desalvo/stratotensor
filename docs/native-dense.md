# Native Qwen3 inference · RC2 to RC8

In Portable Studio select a pinned Qwen3 Q4_K_M download and choose `native:cpu`. This path requires the Rust tools and the native decoder. The 4B model retains its optional digit panels. The larger profiles use the bounded block plan. Native accelerator choices require the corresponding worker and an explicit device budget.

| Profile | Decoder limit including KV | KV at 2,048 tokens | KV at 4,096 tokens |
|---|---:|---:|---:|
| 4B | 3 GiB | 576 MiB | 1,152 MiB |
| 8B | 6 GiB | 576 MiB | 1,152 MiB |
| 14B | 10 GiB | 640 MiB | 1,280 MiB |
| 32B | 22 GiB | 1,024 MiB | 2,048 MiB |

The limits describe persistent decoder storage. They do not guarantee that each context fits. Add the configured reserve, workspace and room for the service and other processes. KV uses FP32, eight heads and 128 elements per key and value. For example, 40 layers at 2,048 positions require 40 × 2,048 × 8 × 128 × 2 × 4 bytes. External engines can use other cache formats.

Before loading the 8B to 32B profiles, the service checks the measured host and cgroup headroom on Linux, available temporary disk and file size. It checks the SHA-256 while creating the private snapshot. On Linux with procfs the exporter streams validated spans directly to the decoder over a separate pipe. Other hosts need disk for a second temporary copy. If admission fails, reduce context where configurable or choose a smaller profile. No automatic changes are made to memory limits or accelerator configuration.

## Evidence

Run `python3 -IB tests/dense_qwen.py 8B`, `14B` or `32B` in a Linux x86-64 AVX2 checkout with the Rust release binaries and CMake decoder built. Each trial downloads a pinned model, checks cancellation, retries the same chat, streams the answer and writes `large-quality.json`. The 8B and 14B tests include a separate serial worker. The 8B trial repeats with mapped weights. The 32B trial uses only the mapped block plan. RC5 also scores the follow-ups below. Throughput needs a sustained workload. The [operator catalogue](large-models.md) covers separate placement scenarios. See [GPU projections](gpu-stability.md) and [XDNA2 assistance](xdna-stability.md).

## Inferenza nativa Qwen3

In Portable Studio scaricare uno dei modelli Qwen3 Q4_K_M con digest verificato e scegliere `native:cpu`. Il profilo 4B conserva l’opzione dei pannelli digitali. I profili 8B, 14B e 32B usano il calcolo a blocchi. Gli acceleratori richiedono il processo dedicato e un limite di memoria esplicito.

La tabella indica il limite per pesi e cache KV, senza garantire che tutti i contesti siano utilizzabili. Vanno aggiunti la riserva configurata, lo spazio di lavoro e la memoria dei processi. La cache nativa usa FP32. Per 14B con 2.048 posizioni occupa 640 MiB. Il motore esterno può usare altri formati.

Per i nuovi profili il servizio controlla dimensione del file, spazio temporaneo e memoria disponibile, compreso il limite del cgroup Linux. Verifica il digest durante la copia privata. Su Linux con procfs i tensori passano direttamente da Rust al decoder tramite una pipe separata. Sugli altri sistemi occorre spazio per un secondo file temporaneo. In caso di rifiuto si può ridurre il contesto, dove configurabile, o scegliere un profilo più piccolo. I limiti del sistema rimangono invariati.

Le prove 8B, 14B e 32B verificano le domande indicate sotto, il fine sequenza, l’interruzione e il nuovo tentativo. Il confronto seriale riguarda 8B e 14B. Il test 8B confronta anche le due modalità di caricamento. Il 32B usa solo la mappatura in memoria. Per confermare la velocità e la qualità su più compiti servono misure dedicate.

## Linux mapped weights / Pesi mappati su Linux

Set `STRATO_NATIVE_MMAP=1` in the service environment to opt into file-backed CPU weights for pinned 8B, 14B and 32B profiles on Linux with procfs. This option is off by default. Keep disk space for the original GGUF and its private verified snapshot. The Rust exporter and C++ worker receive the same read-only file descriptor. The worker rejects mutable, multiply linked or foreign snapshots, overlapping matrices and out-of-range or malformed slices. Each tensor retains its finite-value checks. Normalization vectors and the KV cache stay in memory. At admission reserve 4 GiB for weight pages plus the full KV, workspace and operator reserve. This allowance is not a hard RSS cap. Kernel paging and storage contention can substantially increase latency. For AVX2 window sizes and overrides see RC7 below.

Su Linux con procfs l’opzione `STRATO_NATIVE_MMAP=1` abilita la mappatura per i profili CPU 8B, 14B e 32B. Di norma è disattivata. Conservare spazio per il GGUF originale e per la copia privata verificata. Rust e C++ ricevono lo stesso file aperto in sola lettura. Il decoder rifiuta file modificabili, con più collegamenti o di un altro proprietario e matrici sovrapposte o fuori limite. Controlla che i valori siano finiti. Le normalizzazioni e la cache KV restano residenti. Il controllo iniziale considera 4 GiB per le pagine dei pesi, oltre alla cache, allo spazio di lavoro e alla riserva. La memoria residente effettiva può superare questa stima. Le riletture da disco possono aumentare la latenza. Per la dimensione della finestra AVX2 e le opzioni vedere la RC7 sotto.

## RC4 and RC5 · Prefill and quality

The AVX2 block plan for 8B, 14B and 32B processes up to 64 positions for both resident and mapped weights. At 16 to 64 positions it expands each Q4_K, Q5_K or Q6_K block once and uses stripes of eight positions with the same FP64 reduction order. Use the decoder option `--prefill-width=4` on that plan to reproduce the earlier tiling. The 8B trial compares the four-position resident baseline with the mapped 64-position plan, so timing differences combine both effects. The separate `strato-packed-bench` test isolates the projection.

The same live block worker answers English and Italian follow-ups after the short cancellation test. Each history has 20 records and a previous question about a different station. The target moves from position 11 to position 2 and its value changes. The report scores exact text with EOS separately from token parity. No lookup result replaces the generated answer.

Il piano AVX2 a blocchi per 8B, 14B e 32B elabora fino a 64 posizioni con pesi residenti o mappati. Da 16 a 64 posizioni espande una volta ogni blocco Q4_K, Q5_K o Q6_K e usa gruppi di otto posizioni conservando l’ordine delle somme FP64. Per il confronto precedente usare `--prefill-width=4` nel decoder. La prova 8B cambia sia la mappatura sia la dimensione della finestra. Per isolare la proiezione usare `strato-packed-bench`.

Dopo la prova di interruzione, lo stesso processo risponde in inglese e italiano su 20 record con una domanda precedente riferita a una stazione diversa. Il dato cercato cambia valore e passa dalla posizione 11 alla 2. Il rapporto distingue la risposta esatta con fine sequenza dalla parità dei token. Valuta il testo generato senza sostituzioni.

The packed CPU worker advertises its CLI row-team limit in `row_team_limit`. The smoke test checks rejection just above this boundary and exercises nine threads where supported. Studio still enforces the process quota. Il processo CPU comunica il limite di thread della riga di comando in `row_team_limit`. La prova verifica il rifiuto oltre la soglia e usa nove thread dove disponibili. Studio applica anche la quota del processo.

## RC7 and RC8 · Fewer passes over mapped weights

For large Qwen3 AVX2 block plans, the default window is now 256 positions with mapped weights and 64 with resident weights. A 252-token prompt traverses the mapped weights once instead of four times during prefill. Generation still needs its own passes. More positions require larger activation buffers. The dispatcher can use AVX-512F for windows over 64 when supported. It keeps the order of the four FP64 partial sums and processes the final incomplete stripe with zero padding. Unsupported hosts retain their existing paths.

Use `STRATO_NATIVE_PREFILL_WIDTH=4`, `64`, `256` or `auto` in the service environment before loading. For the corresponding decoder use `--prefill-width=4`, `--prefill-width=64` or `--prefill-width=256`. Omit the option for automatic selection. Keep the model, storage, mapping, prompts and thread count constant when comparing settings. Watch first-token latency, memory pressure and peak RSS. The 8B CI pair uses four resident positions versus 256 mapped. The 14B uses 64 resident and the 32B uses 256 mapped. Both follow-ups require the exact answer, EOS and expected number of traversals for each block worker.

Local x86-64 synthetic projection, 768 × 1,536, one thread, median of five trials in milliseconds. All three methods returned identical vectors. The `long_prefill` record from `strato-packed-bench` isolates projection time. End-to-end results also depend on paging and attention.

| Format | 4 × 64 | 256 AVX2 | 256 AVX-512F |
|---|---:|---:|---:|
| Q4_K | 27.38 | 26.63 | 23.94 |
| Q5_K | 28.13 | 27.71 | 23.12 |
| Q6_K | 31.92 | 30.01 | 23.58 |

Per i piani a blocchi AVX2 dei Qwen3 grandi, la finestra automatica arriva a 256 posizioni con pesi mappati e 64 con pesi residenti. Il prompt da 252 token richiede una lettura dei pesi durante il prefill. La generazione richiede ancora passaggi separati. Oltre 64 posizioni il decoder può usare AVX-512F, mantenendo lo stesso ordine di somma e completando con zeri l’ultimo gruppo. Le attivazioni richiedono più memoria.

Impostare `STRATO_NATIVE_PREFILL_WIDTH` a `4`, `64`, `256` oppure `auto` prima del caricamento. Nel decoder si può specificare `--prefill-width` con uno dei tre valori numerici. Il confronto in tabella misura la sola proiezione sintetica su un thread, in millisecondi, come mediana di cinque prove. I vettori coincidono. Confrontare anche il tempo al primo token e il picco di memoria nelle stesse condizioni. La prova bilingue richiede risposte esatte, fine sequenza e numero di passaggi previsto anche sul secondo turno.
