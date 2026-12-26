# Virtual RC · 0.1.0

**Source of truth** · [Virtual RC receipt](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml) on the exact commit of main. Check the commit in the job summary. The JSON artifact identifies every mandatory job. Use [the read-only checker](../docs/rc-criteria.md) to verify freshness. A different commit, a later failed attempt or a missing run requires fresh evidence.

The [34 required jobs](../docs/rc-criteria.md) include all three Portable Studio platforms, the four-guest replay, five accelerator build targets and four dense model sizes. The JSON receipt identifies each accepted job. The [Qwen CPU comparison](https://github.com/desalvo/stratotensor/actions/workflows/qwen-comparison.yml) separately compares a previously built Studio RPM with local providers and the native candidate. A missing, failed or superseded mandatory check leaves the candidate open. This record never authorizes publication.

## 26 December 2026 · ST-152 and ST-153 · RC3 Linux mapped weights and CPU comparison

The optional Linux CPU path maps a private GGUF read-only. Rust sends checked matrix offsets and inline norms through a private pipe. A 64-position prefill window reuses each matrix before proceeding. The 34-job matrix now requires real Qwen3 32B chat, cancellation and reuse, plus an 8B comparison with resident weights. The additional CPU comparison installs only the verified Studio server RPM on a disposable Rocky 10 guest.

On e85e937, native 4B passed 5/5, grounded answers scored 2/3 plain and 3/3 with policy. The 8B and 14B CPU trials on real weights returned 4 and EOS after cancellation and matched serial generation. All three Portable trials, Bootstrap push, four-guest recovery and five GPU build targets passed. The separate CPU comparison failed during install because it included optional HIP packages. Repeat on this candidate. Only a fresh ordered 34/34 receipt qualifies its virtual RC checks. No publication or CT changes.

[Native Qwen3](https://github.com/desalvo/stratotensor/actions/runs/51944092214) · [Accelerator builds](https://github.com/desalvo/stratotensor/actions/runs/51944092150) · [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/51944092126) · [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51944092134) · [Cluster](https://github.com/desalvo/stratotensor/actions/runs/51944092132) · [CPU comparison failure](https://github.com/desalvo/stratotensor/actions/runs/51944977999)

RC3 permette di mappare i pesi in sola lettura su Linux. La verifica richiede ora una risposta reale del 32B dopo interruzione e il confronto tra memoria residente e file mappato su 8B. Su e85e937 sono riuscite le prove 8B e 14B, le compilazioni GPU e i tre trial. Il confronto CPU aggiuntivo ha tentato di installare anche i plugin HIP. La correzione seleziona il solo server verificato. Per la stabile restano le verifiche di produzione, le firme di distribuzione e le prove fisiche.
