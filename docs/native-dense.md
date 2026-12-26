# Native Qwen3 inference · RC2 and RC3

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

Run `python3 -IB tests/dense_qwen.py 8B`, `14B` or `32B` in a Linux x86-64 AVX2 checkout with the Rust release binaries and CMake decoder built. Each trial downloads a pinned model, checks cancellation, retries the same chat, streams the answer and writes `large-quality.json`. The 8B and 14B tests include a separate serial worker. The 8B trial repeats with mapped weights. The 32B trial uses only the mapped block plan. This checks one answer and EOS. Wider quality and throughput require separate tests. The [operator catalogue](large-models.md) covers separate placement scenarios. See [GPU projections](gpu-stability.md) and [XDNA2 assistance](xdna-stability.md).

## Inferenza nativa Qwen3

In Portable Studio scaricare uno dei modelli Qwen3 Q4_K_M con digest verificato e scegliere `native:cpu`. Il profilo 4B conserva l’opzione dei pannelli digitali. I profili 8B, 14B e 32B usano il calcolo a blocchi. Gli acceleratori richiedono il processo dedicato e un limite di memoria esplicito.

La tabella indica il limite per pesi e cache KV, senza garantire che tutti i contesti siano utilizzabili. Vanno aggiunti la riserva configurata, lo spazio di lavoro e la memoria dei processi. La cache nativa usa FP32. Per 14B con 2.048 posizioni occupa 640 MiB. Il motore esterno può usare altri formati.

Per i nuovi profili il servizio controlla dimensione del file, spazio temporaneo e memoria disponibile, compreso il limite del cgroup Linux. Verifica il digest durante la copia privata. Su Linux con procfs i tensori passano direttamente da Rust al decoder tramite una pipe separata. Sugli altri sistemi occorre spazio per un secondo file temporaneo. In caso di rifiuto si può ridurre il contesto, dove configurabile, o scegliere un profilo più piccolo. I limiti del sistema rimangono invariati.

Le prove 8B, 14B e 32B verificano una risposta breve, il fine sequenza, l’interruzione e il nuovo tentativo. Il confronto seriale riguarda 8B e 14B. Il test 8B confronta anche le due modalità di caricamento. Il 32B usa solo la mappatura in memoria. Per confermare la velocità e la qualità su più compiti servono misure dedicate.

## Linux mapped weights / Pesi mappati su Linux

Set `STRATO_NATIVE_MMAP=1` in the service environment to opt into file-backed CPU weights for pinned 8B, 14B and 32B profiles on Linux with procfs. This option is off by default. Keep disk space for the original GGUF and its private verified snapshot. The Rust exporter and C++ worker receive the same read-only file descriptor. The worker rejects mutable, multiply linked or foreign snapshots, overlapping matrices and out-of-range or malformed slices. Each tensor retains its finite-value checks. Normalization vectors and the KV cache stay in memory. At admission reserve 4 GiB for weight pages plus the full KV, workspace and operator reserve. This allowance is not a hard RSS cap. Kernel paging and storage contention can substantially increase latency. A 64-position window reduces repeated reads during prefill. The projection still handles four columns at a time.

Su Linux con procfs l’opzione `STRATO_NATIVE_MMAP=1` abilita la mappatura per i profili CPU 8B, 14B e 32B. Di norma è disattivata. Conservare spazio per il GGUF originale e per la copia privata verificata. Rust e C++ ricevono lo stesso file aperto in sola lettura. Il decoder rifiuta file modificabili, con più collegamenti o di un altro proprietario e matrici sovrapposte o fuori limite. Controlla che i valori siano finiti. Le normalizzazioni e la cache KV restano residenti. Il controllo iniziale considera 4 GiB per le pagine dei pesi, oltre alla cache, allo spazio di lavoro e alla riserva. La memoria residente effettiva può superare questa stima. Le riletture da disco possono aumentare la latenza. Il prefill raggruppa fino a 64 posizioni mantenendo proiezioni di quattro colonne.
