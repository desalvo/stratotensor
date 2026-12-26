# Virtual RC · 0.1.0

**Source of truth** · [Virtual RC receipt](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml) on the exact commit of main. Check the commit in the job summary. The JSON artifact identifies every mandatory job. Use [the read-only checker](../docs/rc-criteria.md) to verify freshness. A different commit, a later failed attempt or a missing run requires fresh evidence.

The [33 required jobs](../docs/rc-criteria.md) include all three Portable Studio platforms, the four-guest replay, five accelerator build targets and three dense model sizes. The JSON receipt identifies every accepted job. A missing, failed or superseded check leaves the candidate open. This record never authorizes publication.

## 26 December 2026 · ST-147 to ST-151 · RC2 inference and RC3 recovery

RC2 adds bounded native Qwen3 8B, 14B and 32B profiles, read-only operator GGUF sets, GPU Q5_K projections, reduced last-layer work and deadline-aware XDNA2 assistance. RC3 exercises repeated cancellation, peer failures, large-model admission, hosted SDK builds and real 8B and 14B CPU chat.

The first virtual RC passed 29/29 on d578bcc. The new cycle requires 33 jobs from eight workflows on one commit, including ordered Bootstrap and macOS checks. Verify the current receipt before reporting a pass. Physical device trials, larger weights, independent hosts, production review and distribution signatures remain open. No tags, publication, deployment or CT changes.

[First receipt · 29/29](https://github.com/desalvo/stratotensor/actions/runs/51937272582) · [Current candidate](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml)

RC2 estende il decoder nativo fino al profilo 32B, il catalogo locale e i percorsi GPU e NPU. RC3 verifica il recupero dopo interruzioni e guasti e aggiunge le compilazioni HIP e CUDA e le prove CPU con pesi 8B e 14B. I 29 controlli della prima RC sono riusciti su d578bcc. Per questo ciclo verificare tutti i 33 job sulla stessa revisione. Restano aperte le prove fisiche e produttive per la stabile.
