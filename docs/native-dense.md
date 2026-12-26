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

Run `python3 -IB tests/dense_qwen.py 8B` or `14B` in a Linux x86-64 AVX2 checkout with the Rust release binaries and CMake decoder built. Each trial downloads a pinned model, compares a cancelled and retried chat with streaming and a new serial worker, and writes `large-quality.json`. This checks one answer and EOS. Wider quality and throughput require separate tests. The 32B profile has structural tests. The [operator catalogue](large-models.md) covers separate placement scenarios. See [GPU projections](gpu-stability.md) and [XDNA2 assistance](xdna-stability.md).

## Inferenza nativa Qwen3

In Portable Studio scaricare uno dei modelli Qwen3 Q4_K_M con digest verificato e scegliere `native:cpu`. Il profilo 4B conserva l’opzione dei pannelli digitali. I profili 8B, 14B e 32B usano il calcolo a blocchi. Gli acceleratori richiedono il processo dedicato e un limite di memoria esplicito.

La tabella indica il limite per pesi e cache KV, senza garantire che tutti i contesti siano utilizzabili. Vanno aggiunti la riserva configurata, lo spazio di lavoro e la memoria dei processi. La cache nativa usa FP32. Per 14B con 2.048 posizioni occupa 640 MiB. Il motore esterno può usare altri formati.

Per i nuovi profili il servizio controlla dimensione del file, spazio temporaneo e memoria disponibile, compreso il limite del cgroup Linux. Verifica il digest durante la copia privata. Su Linux con procfs i tensori passano direttamente da Rust al decoder tramite una pipe separata. Sugli altri sistemi occorre spazio per un secondo file temporaneo. In caso di rifiuto si può ridurre il contesto, dove configurabile, o scegliere un profilo più piccolo. I limiti del sistema rimangono invariati.

Le prove 8B e 14B confrontano una risposta breve, il fine sequenza, l’interruzione, il nuovo tentativo e il percorso seriale. Il test strutturale 32B verifica forma e limiti dei tensori. Per confermare la velocità e la qualità su più compiti servono misure dedicate.
