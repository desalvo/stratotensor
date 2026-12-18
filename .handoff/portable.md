# Studio · portable CPU and service checks · 18 December 2026

[5b03ef6](https://github.com/desalvo/stratotensor/commit/5b03ef6c5757d0aae11a96ee3de93ecb48c68402) fixed the Darwin limit search, extended automatic backend checks and added service lifecycle coverage. The subsequent [acffb51 merge](https://github.com/desalvo/stratotensor/commit/acffb51f3ff3cbc6ab51046214f17757dd5ca7e4) changed only PDF publications and their metadata. All six PDF checksums matched.

[Portable run](https://github.com/desalvo/stratotensor/actions/runs/50329331794) used pinned SmolLM2-135M-Instruct Q4_K_M. The Linux x86_64 and ARM64 jobs passed. The Rocky 10.3 run used a read-only application tree and UID 10001 in Docker. All three CPU reports show input lengths of 5, 16 and 161 tokens and eight generated tokens for each probe. The longer case took a median 460.539 ms on x86_64, 445.339 ms on Rocky and 11371.971 ms on ARM64 including tokenization. Different machines, no paired speed claim. The Studio answer named Rome. No GPU runtime was available.

The Ubuntu x86_64 user manager installed and restarted a real service using a disposable account. The process changed. Anonymous denial, fresh login, persisted exact quote, missing quote, generation and refusal to overwrite the running installation all passed. This does not test a Proxmox container, reboot, linger or hardware passthrough. Linux CI artifacts 17240608068, 17239839153, 17241846325 and 17241277239 were verified against their digests.

[macOS 15](https://github.com/desalvo/stratotensor/actions/runs/50329331794/job/155252531640) passed the extracted Apple Silicon test including the limiter, anonymous denial, login, exact and absent quotes, generation and activity. The Apple Silicon artifact 17242280727 passed checksum, revision and Mach-O arm64 checks. The CPU scalar 161-token case took 20233.901 ms on this runner. The France and Italy smoke answers contained Paris and Rome on both Linux architectures and macOS. These checks cover two short answers only.

## Portable panel change after 5b03ef6

Decode each four-feature group into signed words once per row, retaining the existing eight-lane storage and the original order of floating point operations. Reuse the expanded codes for every prompt column. No changes to the AVX2, VNNI or device kernels. The original sixteen-lane scalar reader remains an independent numerical check in tests/packed_plan.cpp.

Local GCC 14.2 x86_64 tests compared 515 by 1024 synthetic projections across eight formats, five column counts and both activation precisions. Output bit-pattern hashes matched in all 80 configurations across four alternating runs. Packed plan tests, native worker smoke and 20 benchmark tests passed. No model speed claim from the microbenchmark. The next ARM64 job compares two resident decoders on one host. See benchmarks/README.md for the measurement and strict answer criteria.

## Italiano

Il servizio ha mantenuto account e fonte attiva dopo un riavvio reale su Ubuntu. Anche il test RAG su macOS 15 è riuscito. La prova in un container Proxmox con GPU e NPU fisiche resta aperta. La nuova ottimizzazione riguarda il calcolo portabile su CPU. La verifica delle risposte numeriche è distinta dalla parità fra i due decoder.

Local ASan and UBSan packed-plan checks passed with leak detection disabled. Bootstrap run 50329331990 had ten successful jobs while the separate macOS build was queued at the time of this update. The portable macOS run completed. The next push can supersede the outstanding Bootstrap job under the existing concurrency policy.
