# 0.1.0 roadmap

## ST-249 · Xcode 27 · 2027-01-02

Validate Xcode 27 and the macOS SDK on Apple Silicon before CMake, Rust, the Metal probe and the portable trial. Require both SDK checks in the RC evidence reader. This branch carries no DNF or Pages publication.

Prima delle prove CMake, Rust, Metal e Studio portatile su Apple Silicon si controllano Xcode 27 e SDK macOS 27. La verifica della RC richiede entrambi i controlli. Questo ramo non pubblica su DNF o Pages.

## ST-247 and ST-248 · RC21 Early.100 · 2027-01-02

[Signed source](https://github.com/desalvo/stratotensor/commit/3579e3cb4647560b12ffd379692047bbb620337f) · [34/34 checks](https://github.com/desalvo/stratotensor/actions/runs/53219587688) · [Installed kit](https://github.com/desalvo/stratotensor/actions/runs/53213798468) · [Signing and rollback](https://github.com/desalvo/stratotensor/actions/runs/53220146739/job/164808560943) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/53220752400/job/164811234092) · [Public Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/53221185347/job/164811951112) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/53221185347/job/164813202897)

The [Early channel](https://desalvo.github.io/stratotensor/early-release/) serves RC21 build 100 from 3579e3c. Both signatures match the pinned key. All 48 RPM entries in the signed inventory match the primary index. The RPMs for builds 97 and 98 kept their digests. The compressed Pages artifact is 793,128,382 bytes. Studio passed all 51 provider tests in CI. The qualification covers the source linked above. ST-176 still requires measurements on physical hardware.

La RC21 firmata usa la configurazione Early 1-15. Seguire le [istruzioni di aggiornamento](https://github.com/desalvo/stratotensor/blob/3579e3cb4647560b12ffd379692047bbb620337f/packaging/fieldkit/LEGGIMI.md). Il [lettore dei risultati](https://github.com/desalvo/stratotensor/blob/main/benchmarks/rc21_report.py) verifica per impostazione predefinita la revisione pubblicata. Servono ancora i tre rapporti della macchina Strix Halo per valutare la parità delle risposte e i tempi di GPU e NPU. Il riuso della cronologia rimane sperimentale sui due profili misurati.

## ST-241 to ST-247 · 0.1.0 RC21 candidate · 1 January 2027

[RC20 measured baseline](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc20-98.json) · [Test instructions](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Prove in italiano](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC20 failed the two history tests. Five of six unchanged history cases diverged. The public labels also exposed a constant FLM response. RC21 requires explicit prefix opt-in on the affected gfx1151 profiles. It adds aligned dense and recurrent comparisons, the matched 35B trial, 128 and 160 HIP graph entries, separate FLM role and hint controls and held-out scheduling checks. Keep full computation and local intent as references. All hardware improvements remain unverified.

Il candidato RC21 conserva gli esiti negativi della RC20. Le prove locali comprendono 323 test dei benchmark, 136 test Node e i controlli DNF. Tre prove del provider su socket Unix falliscono anche sulla base RC20 per i vincoli del sistema di prova. Restano da verificare la CI sullo stesso commit, la firma Early, l’installazione su Rocky e le prestazioni fisiche. Nessun tag, versione stabile o intervento sul CT.

## ST-239 and ST-240 · RC20 Early.98 · 31 December 2026

[Signed source](https://github.com/desalvo/stratotensor/commit/b7ed1ee0955ea5562c660885d72b4d92b07169b3) · [34/34 checks](https://github.com/desalvo/stratotensor/actions/runs/52898293058) · [Installed kit](https://github.com/desalvo/stratotensor/actions/runs/52891624597) · [Signed upgrade and rollback](https://github.com/desalvo/stratotensor/actions/runs/52898431251/job/163767076470) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52898871812/job/163769112526) · [Public Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/52899140619/job/163769386231) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/52899140619/job/163769857132)

The [Early channel](https://desalvo.github.io/stratotensor/early-release/) serves build 98 from b7ed1ee. The two signatures and the inventory of 47 RPMs match. Builds 96 and 97 retained their original hashes. The Pages archive is 806,010,880 bytes. The kit supports the standard and diagnostic reports plus a separate extended run. Validate each file locally with `python3 -IB benchmarks/rc20_report.py REPORT.json` from the checkout containing the reader. This evidence checkpoint does not change installed payloads.

La RC20 firmata è installabile con la configurazione Early 1-14. Seguire le [istruzioni di aggiornamento](https://github.com/desalvo/stratotensor/blob/b7ed1ee0955ea5562c660885d72b4d92b07169b3/packaging/fieldkit/LEGGIMI.md). Eseguire anche `sudo stratotensor-rc20-bench --sustained > stratotensor-rc20-sustained.json`. Per ST-176 servono i risultati fisici per misurare la latenza, l’attività dei client e il vantaggio sotto carico. Nessuna modifica al CT, nuovo tag o release stabile.

## ST-234 to ST-239 · 0.1.0 RC20 · 31 December 2026

[RC19 field data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc19-97.json) · [Evaluation](https://github.com/desalvo/stratotensor/blob/main/docs/accelerators.md) · [Rocky Linux 10](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC19 Early.97 reduced first-token time by at least 15.2% against the two tiled controls. Neither model verified a draft proposal. Independent GPU/NPU queues reached 1.58× and 1.35× throughput with unresolved attribution. RC20 adds a separate sustained campaign for scoped GGML history, native prompt widths and graphs, FLM timing and balanced labels, GPU-first scheduling and per-request evidence. The 5% rule is advisory. ST-176 remains open for physical measurements. Keep GGML HIP, CPU selection and the existing Studio defaults.

La RC20 introduce il confronto prolungato con 20 misure per variante, in ordine alternato. La prova verifica gli ID generati e il p95 della chat. L’avvio della NPU può attendere il primo token GPU. Il filtro delle bozze in ritardo scade e riprova. La configurazione Early 1-14 abilita il kit RC20. Verificare la stessa revisione per CI, ricevuta virtuale, RPM, firme, rollback, Pages sotto 1 GB e installazione pubblica. Nessun nuovo tag, stabile o intervento sul CT.

## ST-229 to ST-233 · 0.1.0 RC19 · 30–31 December 2026

[RC18 field data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc18-96.json) · [Evaluation](https://github.com/desalvo/stratotensor/blob/main/docs/accelerators.md) · [Rocky 10](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC19 extends paired native HIP projection to four prompt positions, measures first-token latency with decode held constant, stops invalid compact labels and limits repeated late FLM probes. A separate exact two-digit trial keeps the JSON controls. The RC18 decode result does not establish a prompt speedup. Keep GGML HIP as the default. ST-176 still needs sustained trials and client-level accelerator counters.

La RC19 confronta il tempo al primo token con due controlli e misura separatamente le risposte NPU a due cifre. Le prove locali verificano il calcolo e la gestione delle risposte. Per misurare i tempi reali servono i due rapporti del kit RC19. L’autorizzazione riguarda il solo canale Early firmato, con configurazione 1-13 e tre build complete. Nessun nuovo tag, rilascio stabile o intervento sul CT.

**Verified 31 December 2026** · [Early.97 source](https://github.com/desalvo/stratotensor/commit/e3fac6882a2ccb2aff0706bf91b558354e4957c7) · [CI](https://github.com/desalvo/stratotensor/actions/runs/52849546220) · [macOS](https://github.com/desalvo/stratotensor/actions/runs/52849546200) · [Comparison](https://github.com/desalvo/stratotensor/actions/runs/52849546460) · [Kit](https://github.com/desalvo/stratotensor/actions/runs/52849546199) · [Studio](https://github.com/desalvo/stratotensor/actions/runs/52849546326) · [Receipt](https://github.com/desalvo/stratotensor/actions/runs/52859617473) · [Signing](https://github.com/desalvo/stratotensor/actions/runs/52859710253/job/163637816789) · [Archive](https://github.com/desalvo/stratotensor/actions/runs/52859710253/job/163639106894) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52860245907/job/163640505107) · [Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/52860616118/job/163640895392) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/52860616118/job/163641315542)

All 34 virtual checks passed on the packaged commit. The Early signing run verified the upgrade from RC18, rollback and database preservation. The public Rocky 10 check installed Studio and the matching kit. The signed repository holds 46 RPMs for builds 95, 96 and 97 including all 13 configuration revisions. The Pages archive used 805,898,240 bytes before compression. Superseded files were retired after the public check.

La RC19 Early.97 è disponibile sul [canale firmato](https://desalvo.github.io/stratotensor/early-release/). Usare la configurazione 1-13. Il lettore offline verifica il commit del kit e le misure aggregate. Eseguire `python3 -IB benchmarks/rc19_report.py stratotensor-rc19.json` e ripetere sul file `stratotensor-rc19-full.json`. Le misure fisiche restano aperte. Il lettore e questo resoconto non modificano i pacchetti distribuiti.

## ST-227 and ST-228 · RC18 field results and Early retention · 30 December 2026

[RC18 measurements](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc18-96.json) · [Distribution](https://github.com/desalvo/stratotensor/blob/main/docs/distribution.md#dnf-release-retention)

Both reports match build 96. The full run returned eight passes and seven inconclusive results. All three diagnostics were inconclusive. Native paired HIP improved Qwen3 decode by at least 9.74% over the faster fused control per prompt with identical token IDs. Queues improved batch throughput by 1.35–1.59×. FLM scored 0/8 on structured extraction. Keep ggml HIP as the default pending sustained trials and per-client counters under ST-176.

**ST-228 verified** · [Maintenance 09081fd](https://github.com/desalvo/stratotensor/commit/09081fd2fb465deff79dccfe523fae5ac81c73c4) · [CI](https://github.com/desalvo/stratotensor/actions/runs/52820115528) · [macOS](https://github.com/desalvo/stratotensor/actions/runs/52820115548) · [Comparison](https://github.com/desalvo/stratotensor/actions/runs/52820115490) · [Signing](https://github.com/desalvo/stratotensor/actions/runs/52820115558/job/163503422085) · [Archive](https://github.com/desalvo/stratotensor/actions/runs/52820115558/job/163546907702) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52833111597/job/163554958250) · [Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/52835625124/job/163556120938) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/52835625124/job/163558526597)

Pages fell from 2,451,767,415 to 792,736,952 bytes. The signed index lists 45 RPMs across builds 92, 95 and 96 including twelve configuration packages. All package digests match the previous inventory. Rocky 10 verified upgrade, rollback, database preservation and installation from the public feed. Retirement removed 49 obsolete release files. The Early release now holds 25 files totaling 921,829,090 bytes. No new application build, tag, stable publication or CT change.

Le due prove confermano il vantaggio del kernel HIP abbinato sulle due domande Qwen3. I tempi delle code riguardano richieste indipendenti. I contatori non confermano il lavoro della NPU per processo. Early passa a tre build complete con ripristino fino alla RC16 e limite di 1 GB per il sito. L’installazione pubblica su Rocky 10 e le firme sono state verificate. Dopo la pulizia restano 45 RPM, per 758.449.760 byte. Le 12 versioni del pacchetto di configurazione sono comprese nel conteggio. Le misure della pubblicazione iniziale riportate sotto sono storiche.

## ST-226 · RC18 Early.96 · 2026-12-30

[Source 5164383](https://github.com/desalvo/stratotensor/commit/5164383a82416324675c21794bfcc6514ca8afdc) · [34/34](https://github.com/desalvo/stratotensor/actions/runs/52647335136) · [Studio](https://github.com/desalvo/stratotensor/actions/runs/52639519308) · [Kit](https://github.com/desalvo/stratotensor/actions/runs/52639519130) · [Qwen CPU](https://github.com/desalvo/stratotensor/actions/runs/52639519261) · [Signing](https://github.com/desalvo/stratotensor/actions/runs/52648534012/job/162927769898) · [Archive](https://github.com/desalvo/stratotensor/actions/runs/52648534012/job/162929550720) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52649527163/job/162932724737) · [Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/52650252811/job/162933511014) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/52650252811/job/162933890891)

Rocky 10 installed Studio and the matching kit from signed Early. It rejected modified metadata and a modified RPM. The public check verified six GPU packages and the NPU plugin. Offline upgrade and rollback preserved the database. Rotation retained ten builds including 95 and 96. Pages deployed with a size warning (2,451,767,415 bytes). Review distribution capacity before the next build.

La RC18 è disponibile sul canale Early firmato per EL10 x86_64. Aggiornare prima la configurazione del repository alla versione 1-12. Studio e plugin usano `0.early.96.rc18`, il kit usa `0.rc18.96`. Il server Lemonade ha la propria numerazione. La pubblicazione è riuscita con un avviso di Pages per il superamento di 1 GB. Nessun intervento sul CT, nuovo tag o rilascio stabile.

[Install and test](https://github.com/desalvo/stratotensor/blob/5164383a82416324675c21794bfcc6514ca8afdc/packaging/fieldkit/README.md) · [Guida in italiano](https://github.com/desalvo/stratotensor/blob/5164383a82416324675c21794bfcc6514ca8afdc/packaging/fieldkit/LEGGIMI.md) · [Offline analysis / Analisi offline](https://github.com/desalvo/stratotensor/blob/main/docs/rc-criteria.md#rc18-offline-review--verifica-offline-rc18)

Keep ggml HIP as the reference until ST-176 confirms parity, device activity and repeatable gains on Strix Halo. The offline reader is separate from the signed RPM.

Per ST-176 conservare entrambi i JSON, anche con codice 2. Verificare su Strix Halo parità, attività per processo e vantaggio ripetibile prima di cambiare il profilo predefinito ggml HIP.

```bash
sudo stratotensor-rc18-bench --diagnose > stratotensor-rc18.json
sudo stratotensor-rc18-bench > stratotensor-rc18-full.json
```

## ST-221 to ST-226 · RC18 · 30 December 2026

[RC17 Early.95 field measurements](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc17-95.json) show 1.60× and 1.36× throughput for three independent jobs. No usable speculative proposals reached either GPU model in the diagnostic. Client attribution remains unresolved. The reports contain aggregate measurements only.

RC18 adds an opt-in exact paired FFN kernel on gfx1151, one ordered queue per resident backend, two structured FLM cases, local CPU message ranking and separate Lemonade host CPU measurements. Keep ggml HIP as the default. Recheck parity, service attribution and sustained latency on hardware under ST-176. The receipt and signed public install above apply to build 96.

I dati RC17 riguardano richieste indipendenti. La RC18 verifica il kernel a parità di modello e misura il costo della coda sulla GPU. Studio permette di classificare la domanda e selezionare i messaggi sulla CPU. La prova FLM controlla anche la correttezza degli array. I tempi CPU del servizio non dimostrano l’uso della NPU. Il ciclo autorizza solo DNF Early firmato. Nessun nuovo tag, rilascio stabile o intervento sul CT.

## ST-220 · RC17 Early.95 · 2026-12-29

[Source f0a0eb2](https://github.com/desalvo/stratotensor/commit/f0a0eb281a461adb5d6e74f08698cf245a061768) · [34/34](https://github.com/desalvo/stratotensor/actions/runs/52616138698) · [Studio](https://github.com/desalvo/stratotensor/actions/runs/52595842704) · [Kit](https://github.com/desalvo/stratotensor/actions/runs/52595842602) · [Qwen CPU](https://github.com/desalvo/stratotensor/actions/runs/52595842707) · [Signing](https://github.com/desalvo/stratotensor/actions/runs/52616242670/job/162818904921) · [Archive](https://github.com/desalvo/stratotensor/actions/runs/52616242670/job/162820844375) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52616963420/job/162822997221) · [Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/52617681109/job/162823875702) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/52617681109/job/162824401926)

Rocky 10 installed Studio and the matching kit from signed Early. The offline upgrade and rollback preserved the database. The independent kit loaded its FLM adapter after removal of the optional Studio plugin. The public check verified six GPU packages and the NPU plugin. Pages deployed successfully with a size warning (2,368,076,927 bytes). Rotation retained ten builds including 92 and 95. Builds 93 and 94 were withheld.

La RC17 è disponibile sul canale Early firmato per EL10 x86_64. Studio e plugin usano `0.early.95.rc17`, il kit usa `0.rc17.95`. Aggiornare prima la configurazione del repository alla versione 1-11. Il kit sostituisce le versioni precedenti. Pages ha completato la pubblicazione segnalando il superamento di 1 GB. Il server Lemonade ha la propria numerazione. Nessun intervento sul CT, nuovo tag o rilascio stabile.

[Install and test](https://github.com/desalvo/stratotensor/blob/f0a0eb281a461adb5d6e74f08698cf245a061768/packaging/fieldkit/README.md) · [Guida in italiano](https://github.com/desalvo/stratotensor/blob/f0a0eb281a461adb5d6e74f08698cf245a061768/packaging/fieldkit/LEGGIMI.md) · [Offline analysis / Analisi offline](https://github.com/desalvo/stratotensor/blob/main/docs/rc-criteria.md#offline-report-review--verifica-offline-del-rapporto)

ST-176 remains open. Keep ggml HIP as the reference until same-model trials confirm parity, useful work and a sustained gain on Strix Halo. The reader runs separately from the signed kit and cannot certify a hardware result.

Per ST-176 conservare il JSON completo, anche con codice 2. Verificare su Strix Halo parità, contributo del singolo processo e vantaggio ripetibile prima di cambiare il profilo predefinito ggml HIP.

```bash
sudo stratotensor-rc17-bench --diagnose > stratotensor-rc17.json
```

## ST-220 · RC17 package boundaries · 29 December 2026

[Build 94](https://github.com/desalvo/stratotensor/actions/runs/52594976169/job/162745873824) was withheld. The offline Rocky test removes the optional Studio plugin before it installs the standalone kit. Verify the installed plugin and the standalone adapter in separate interpreters before signing. Verify the independent kit again during both DNF transactions. Existing application and benchmark code is unchanged.

La build 94 ha superato i 34 controlli virtuali. La prova DNF ha bloccato la pubblicazione perché cercava il modulo del kit nel percorso di Studio. Le verifiche ora riproducono entrambi gli ambienti separatamente. La nuova revisione richiede una CI completa e una nuova firma.

## ST-220 · RC17 verification · 29 December 2026

[Build 93](https://github.com/desalvo/stratotensor/actions/runs/52581959828/job/162700894888) stopped on the synthetic malformed URL test. The next revision tests an invalid authority without a password. It also checks two distinct loopback connections and reuse on both paths. All release and credential gates remain in force.

La build 93 è esclusa. La nuova verifica usa un indirizzo di prova privo di password e due connessioni HTTP reali su loopback. Attendere la CI sul nuovo commit prima della firma. Restano esclusi tag, versione stabile e modifiche al CT.

## ST-215 to ST-220 · RC17 · 29 December 2026

[RC16 field evidence](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc16-92.json) · [EL10 test](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Guida in italiano](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC16 preserved target parity but the two accepted MoE tokens required an expensive head start. All eight independent labels were incorrect. Raw concurrent times cannot support a throughput claim. The four context selections were invalid. Device progress did not establish per-client work. Keep ggml HIP as the default.

RC17 checks per-request FLM prefill and compares verified local sessions using one fixed public question. The hybrid trial separates CPU-only, agreement and correction. The GPU starts without a head start and checks grouped revisions. Diagnostics distinguish service visibility from engine time. The previous RC16 receipt covers only RC16. Require new CI and signed Early verification. Keep ST-176 open for physical measurements.

La RC17 misura i tempi interni dichiarati da FLM, confronta il percorso locale diretto con il proxy e verifica le classificazioni durante la generazione GPU. Il kit separa le correzioni CPU dai successi NPU, raggruppa le bozze senza anticipo e indica i limiti dei contatori disponibili. Il ciclo autorizza solo il canale Early firmato. Nessun nuovo tag, versione stabile o intervento sul CT.

```bash
sudo stratotensor-rc17-bench --diagnose > stratotensor-rc17.json
```

## ST-214 · Signed RC16 build 92 · 29 December 2026

[34/34 virtual checks](https://github.com/desalvo/stratotensor/actions/runs/52573619315) · [Studio](https://github.com/desalvo/stratotensor/actions/runs/52560516169) · [EL10 test kit](https://github.com/desalvo/stratotensor/actions/runs/52560516038) · [Qwen CPU](https://github.com/desalvo/stratotensor/actions/runs/52560516136) · [Signing](https://github.com/desalvo/stratotensor/actions/runs/52573731566/job/162672268971) · [Archive](https://github.com/desalvo/stratotensor/actions/runs/52573731566/job/162674572646) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52574564515/job/162677321061) · [Public Rocky install](https://github.com/desalvo/stratotensor/actions/runs/52575515883/job/162678521352) · [Rotation](https://github.com/desalvo/stratotensor/actions/runs/52575515883/job/162679126111)

The installed Studio and kit source is `3691305df73107a034cc3eaa13474c066300ee42`. The current checkpoint records evidence only. Both ARM64 macOS checks and Portable Studio passed after runner retries. The signed Rocky transaction replaced the RC15 test kit, exercised rollback and preserved the database. Public Rocky verified build 92, repository configuration 1-10, the diagnostic, six HIP/CUDA payloads, Lemonade and SearXNG. Altered metadata and package content were rejected. The deployed repomd.xml SHA-256 is `47a3392714132aa4c869655e1cb857c451a82f8c2f9daa9e8fb3dd0d498d06d1`.

The compressed build contains 11 RPMs in 252,063,774 bytes. The transfer reused 1,995,487,372 bytes. The public Pages artifact reached 2,284,467,392 bytes and triggered the 1 GB warning. Monitor hosting capacity. Post-verification rotation removed 21 obsolete assets and one transfer (589,950,732 bytes). All 108 protected asset IDs, digests and sizes matched on readback. The ten retained builds are 81–84 and 87–92. No new tag, stable publication or CT operation.

La RC16 è disponibile su DNF Early. Aggiornare prima stratotensor-release-early alla versione 1-10 e poi Studio, i plugin e il kit stratotensor-rc16. Il collaudo ha verificato la sostituzione del vecchio kit. Restano da misurare latenza, utilità della bozza, pertinenza e rendimento delle richieste concorrenti sul dispositivo reale con `sudo stratotensor-rc16-bench --diagnose > stratotensor-rc16.json`. Mantenere ggml HIP come riferimento. ST-176 rimane aperta. Non sono stati modificati il CT o la configurazione dei servizi.

## ST-209 to ST-214 · RC16 · 29 December 2026

[RC15 field evidence](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc15-91.json) · [EL10 guide](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Istruzioni](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC15 produced matching outputs on both models. All four incremental probes missed twelve anchors each. Four context replies failed JSON validation. The device completed 4,666 commands across the assisted probes and zero in controls. Client counters were missing. Continue to prefer ggml HIP.

RC16 charges the full head start and tests a distinct continuation from the running target. It reports client intervals, optional provider prefill, compact context selection and an independent two-job workload. Require exact GPU parity. Check classification and overlap before comparing job rates. Only the diagnostic exercises the new schedules. Retain the single-turn acceptance and latency gate. ST-214 needs fresh CI on this commit, signed Early and verified public installation. ST-176 remains open.

La RC16 misura i tempi FLM, prova l’anticipo e il prefisso GPU corrente e limita la selezione del contesto a due indici. La prova indipendente confronta elaborazione seriale e concorrente di una risposta e della preparazione della domanda successiva. Le misure sul CT restano da raccogliere. È autorizzata la sola pubblicazione firmata su Early dopo i controlli, senza tag, versione stabile o interventi sul CT.

```bash
sudo stratotensor-rc16-bench --diagnose > stratotensor-rc16.json
```

## ST-208 · Verified Early storage rotation · 29 December 2026

[Public verification](https://github.com/desalvo/stratotensor/actions/runs/52532297433/job/162528594325) · [Cleanup and audit](https://github.com/desalvo/stratotensor/actions/runs/52532297433/job/162531669430)

Public Rocky installation of build 91 passed a second time. Verified the removal of 73 superseded snapshots and 600 outdated RPM or checksum files (77,326,377,816 bytes), plus 76 temporary DNF transfers (94,894,394,062 bytes). This is the sum of removed file sizes across two stores. All 126 protected prerelease assets retained their IDs and digests, including compressed builds 80–84 and 87–91. Keep the ten-build rollback window and seeds 2, 3 and 34. The temporary Pages upload serves all signed packages and has a separate lifecycle.

The credential scan at 3bb2478 identified the public RPM signing file digest in the storage helper. The constant now states that it pins the signer's file. Verify against the public installer and signer. The digest, scanner and signature checks are unchanged.

La pulizia è terminata dopo il collaudo pubblico. Eliminati 749 file per 172,22 GB complessivi, con 126 file protetti conservati sulla prerelease. Verificare sempre gli esiti di installazione, le firme e l'inventario corrente prima di ogni rotazione. Il contatore riguarda le dimensioni logiche dei file eliminati. Il CT e le prove hardware restano invariati.

## ST-207 and ST-208 · Signed RC15 build 91 · 29 December 2026

[Verified archive](https://github.com/desalvo/stratotensor/actions/runs/52528333273) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/52530510377) · [Public Rocky installation](https://github.com/desalvo/stratotensor/actions/runs/52531621540/job/162526268253) · [Storage checks](https://github.com/desalvo/stratotensor/actions/workflows/dnf-live.yml)

ST-207 passed. The source of Studio and the installed RC15 kit is `78086a7146bb1afd61f28c97b272c9145a7f586e`. Distribution recovery at `2ddb1bf` verified 124 files across ten builds, both signatures, exact metadata, all six GPU payloads, the NPU dependency, embedded search, the diagnostic and rejection of changed content. The public repomd.xml digest is `7ea3f2f996e6e1a683dbaf1ef47fddaf4369e31a3ca04832ccb850b3044a3a12`. The 2.20 GB Pages deployment succeeded with a 1 GB size warning. Clients still require individual signed RPMs. ST-176 needs independent device evidence. No tag, stable publication or CT change.

ST-208 reuses compressed objects with matching size and digest. After the public job, recheck the published signatures and file list before rotating old Early storage. Keep ten builds, bootstrap inputs, test outputs and receipts. Check the retention job and its JSON inventory for the observed result. A simulated second pass selected zero files.

La RC15 è disponibile su Early. Il collaudo Rocky ha verificato la build 91 di Studio e del kit, i plugin e le firme. La prima pulizia usa un elenco di identificativi verificati. Le successive preservano dieci build, i pacchetti di avvio e i risultati dei collaudi. I trasferimenti temporanei già archiviati vengono eliminati solo dopo la verifica pubblica. Il sito ha superato la soglia di dimensione segnalata da Pages. Mantenere il controllo sull'hosting e sulle misure fisiche, senza modifiche al CT.

## ST-207 · RC15 build 91 distribution recovery · 29 December 2026

[Virtual CI](https://github.com/desalvo/stratotensor/actions/runs/52494809888) passed 34/34 at `78086a7146bb1afd61f28c97b272c9145a7f586e`. [Signing and Rocky transactions](https://github.com/desalvo/stratotensor/actions/runs/52499331745/job/162416902286) passed before the [archive upload](https://github.com/desalvo/stratotensor/actions/runs/52499331745/job/162419248223) exceeded the per-file limit. Recover the original signed payload by SHA-256. Store each build once as a reproducible gzip archive and publish the index only after downloading and checking each object. Restore and verify every file before publishing Pages. Keep ST-207 open until Rocky installs the public kit and Studio from that exact source. ST-176 still needs device measurements.

Il controllo virtuale e le prove RPM della build 91 sono riusciti. Per recuperare la distribuzione verificare il contenuto firmato originale, i dieci archivi compressi delle build e i metadati. Conservare il bootstrap e la possibilità di ripristino. Verificare su Rocky Linux la pubblicazione Early e l'identità di Studio e del kit senza intervenire sul CT.

## RC15 · Draft alignment and adaptive evidence

[RC14 field report](../benchmarks/field/strix-halo-rc14-90.json) · [Diagnostic](../packaging/fieldkit/README.md) · [Istruzioni](../packaging/fieldkit/LEGGIMI.md)

Retain the RC14 parity and two-probe performance criteria. Require an unambiguous live anchor before shifted verification. Report context validation, relevance and the local intent separately. Verify two adaptive turns and distinguish device correlation from per-request client counters. A skipped helper cannot demonstrate acceleration. The signed Early build requires the full virtual receipt and matching package tests.

Verificare il riallineamento con la risposta GPU in corso, gli scarti del contesto, due turni adattivi e i contatori di processo per richiesta. Conservare i criteri di parità e prestazioni della RC14. Un turno di sola GPU non dimostra un vantaggio della NPU. La qualifica fisica resta aperta.

## RC14 · Incremental verification and context relevance

[RC13 field report](../benchmarks/field/strix-halo-rc13-89.json) · [Diagnostic](../packaging/fieldkit/README.md) · [Istruzioni](../packaging/fieldkit/LEGGIMI.md)

Compare the same four-turn workload with two independent GPU controls. Require token and stop parity. For an incremental recommendation both probes must accept tokens and take over 2% less time than the faster control. Check intent, precision and recall against two relevant messages and a distractor. Keep device activity independent from service attribution. The original two-pass profile remains available. Only signed Early distribution is authorized.

Confrontare lo stesso dialogo di quattro turni con due controlli GPU indipendenti e verificare la parità dei token e dell’arresto. Entrambe le prove incrementali devono accettare token e impiegare oltre il 2% in meno del controllo più veloce per raccomandare quel profilo. Valutare intento e pertinenza, distinguendo l’attività del dispositivo dai dati di processo. La qualifica fisica resta aperta.

## RC13 · Parallel context and early drafting

[RC12 hardware report](../benchmarks/field/strix-halo-rc12-88.json) · [RC13 diagnostic](../packaging/fieldkit/README.md) · [Istruzioni](../packaging/fieldkit/LEGGIMI.md)

Use the short diagnostic to compare FLM first content under two limits and to test early verified drafts and extractive context selection during GPU inference. Record DRM access and counter categories separately. Preserve exact GPU output and report latency including verification. Require attributable activity, accepted proposals or useful context selection as applicable before claiming a benefit. Validate relevance separately. Only signed Early distribution is authorized.

La prova breve confronta due limiti FLM e verifica la bozza anticipata e la selezione del contesto in parallelo alla GPU. Conservare la parità della risposta e misurare anche il costo di verifica. Distinguere accesso a DRM, contatori attribuibili e contributo utile. Valutare la pertinenza del contesto separatamente. La qualifica fisica resta aperta.

## RC12 · Focused accelerator checks

RC12 may be published on signed Early DNF after the complete virtual matrix and matching package checks. No new tag, stable release or CT access. [Run the focused checks](../packaging/fieldkit/README.md) with the RC11 control data available for comparison. Missing service activity or a zero-offer draft cannot establish a speedup.

Sono autorizzati la CI completa e il canale di prova firmato Early. Nessun nuovo tag, rilascio stabile o intervento sul CT. [Usare la prova mirata](../packaging/fieldkit/LEGGIMI.md). Attribuzione dei contatori e vantaggio della generazione assistita richiedono riscontri separati.

## RC11 · Signed Early channel

Use [the signed DNF procedure](../packaging/fieldkit/README.md) for Studio and its plugins. Require the exact commit in the two installed packages and the report. Physical checks still apply to stable.

Seguire la [procedura DNF firmata](../packaging/fieldkit/LEGGIMI.md). Verificare che Studio, il kit e il rapporto identifichino la stessa revisione. Restano aperte le prove fisiche per la stabile.

## RC11 · Installable trial

Use the [standalone test RPM](../packaging/fieldkit/README.md) to collect a single JSON report on the target hardware. Verify token parity and compare each proposed change to its own control. Retain the previous configuration if the evidence is inconclusive.

L’[RPM di collaudo](../packaging/fieldkit/LEGGIMI.md) genera un unico rapporto JSON. Verificare l’identità dei token e confrontare ciascuna variante con il suo controllo. Mantenere la configurazione precedente quando mancano riscontri sufficienti.

## RC9 through RC11 · CPU assistance

Compare [native CPU and GPU projections](gpu-stability.md), [XDNA2 verification](xdna-stability.md) and [large split models](large-models.md). Review digit16Scaling in the 4B comparison and blockScaling in the 8B artifact separately. Each uses a different CPU plan and prompt. The required receipt covers one commit. No additional device path is enabled by a hosted CPU result.

Le prove 4B e 8B usano piani e prompt diversi. Confrontare ciascun profilo multicore con i controlli dello stesso modello. La verifica virtuale è legata a un solo commit. La cooperazione con gli acceleratori richiede prove sul dispositivo.

## RC6 through RC8 · One candidate

Follow [GPU](gpu-stability.md), [XDNA2](xdna-stability.md), [native inference](native-dense.md) and [large model trials](large-models.md) to compare the new paths with the retained controls. Require one fresh [virtual receipt](../.handoff/virtual-rc.md). Next measure matched device timings, memory pressure recovery and real operator weights. The physical and production criteria below remain open.

RC6, RC7 e RC8 condividono la stessa revisione. Dopo la verifica virtuale restano il confronto fisico a parità di carico, il recupero sotto pressione di memoria, i pesi reali 70B e 120B e le verifiche di produzione.

## RC sequence and native alternatives

1. Keep the existing engines available through Studio. Qualify the pinned Qwen3 4B Q4_K_M native CPU path against identical weights, templates and token IDs. Extend the quality panel beyond short arithmetic to Italian, code, multi-turn prompts and long contexts. Gate larger dense variants on explicit tensor layouts and memory bounds. Treat Qwen4 MoE routing, expert placement and split weight validation as separate work.
2. On Strix Halo in LXC, verify service device opens, actual HIP projections and parity. Exercise the shared GPU policy with simultaneous audio and inference workloads. Check the observed device budget against driver and cgroup counters, measure pressure-triggered CPU fallback and recovery time. Measure the effect of CPU affinity, thread count, UMA pressure, prefill block width and fused Q/K scaling. Test independent CPU, GPU and provider NPU requests together and separately. Record actual XDNA counters before claiming NPU acceleration. Prototype GPU prefill with CPU sampling and a small NPU draft model with exact target verification. Reject speculative routing if transfer, contention or rejection costs exceed the measured saving.
3. Compare warm and cold latency, TTFT, decode tokens/s, p95 request latency, power and peak memory against standalone llama.cpp, Ollama, Lemonade and vLLM where supported. Publish prompt IDs, model digest, precision, hardware, context, concurrency, cache policy and distributions. Require equal output quality and a reproducible gain over the fastest eligible baseline before promoting an optimization. Keep the previous path selectable on regressions. All [other RC requirements](rc-criteria.md) remain in force.

### After RC qualification

- `stratotensor-native` will own model lifecycle, continuous batching, KV reuse, cancellation and an OpenAI-compatible endpoint. Preserve existing client contracts and compare against the separate reference service.
- `stratotensor-llamacpp` will evaluate direct library calls with an isolated worker fallback. Retain the current bundled process until parity, ABI, licensing and fault isolation are verified.
- `stratotensor-rocm`, `stratotensor-cuda` and `stratotensor-xdna` will expose capability discovery, allocation, measured device work and backend-specific scheduling. Test shared-memory bandwidth and transfer costs on gfx1151 before enabling mixed execution automatically.
- `stratotensor-plugin-npu-lemonade` and independently packaged `stratotensor-lemonade-server` retain provider interoperability as a baseline while native device discovery, model placement and hybrid scheduling mature. Keep vendor drivers and supported runtime libraries. Require independent signed installation, disable, rollback and compatibility checks for all plugins.

The 0.1.0 preview has a resident CPU model and measured [CPU comparisons](../.handoff/early.40.md). Full acceptance remains open.

- [x] Opt-in account memory across chats with editable preferences, bounded topic selection, per-conversation pause, CLI management and encrypted backup round trip.
- [ ] Evaluate adherence to personal preferences with trained models, conflicting instructions, longer conversations and fixed quality probes. Measure retrieval overhead separately from prefill.
- [ ] Foundation: secure CI, EUPL, SSDLC, reproducible builds, policy.
- [ ] Headless server and CLI, optional independently versioned plugins for all capabilities, GUI separately packaged, dynamic registry, dependency and lifecycle management, isolation, signed updates for core and plugins with independent stable/early-release channels. Preview signed plugin CLI and opt-in update timer exist. Native Linux C++ resident HTTP service source candidate added; hosted synthetic and pinned real-model parity passed; standard packaging pending.
- [ ] Hardware discovery, bandwidth probes, CPU/GPU/NPU memory accounting.
- [ ] Native tensor runtime, UMA, AVX and NEON.
- [ ] HIP gfx1151 (hybrid source candidate; hardware gate pending), Vulkan (including Raspberry Pi 5/CM5), CUDA, Metal, autotuning.
- [ ] Model loaders, transformer, KV cache, prefill/decode, batching.
- [ ] RAG, hybrid search, safe ingestion and persistent cache; document/text uploads, PDF/Office/OpenDocument parsing, OCR, URLs and versioned web snapshots with citations, refresh, ACL and injection-resistant ingestion. Session-only lexical preview plus opt-in operator-local persistent SQLite FTS5 CRUD, search and explicit per-turn Studio RAG with digest/offset source snapshots, UTF-8 files, allowlisted public HTTP(S) page import, explicit conflict-checked refresh and single-source filtering implemented. XLSX and ODS have bounded preview, sheet selection and row retrieval with cell references; managed hybrid search now combines scoped BM25 with local concept or learned word vectors. Independent corpus evaluation, neural retrieval, OCR and answer-quality qualification remain open. Managed accounts enforce document grants and personal activation.
- [x] [Small CPU Transformer](cpu-training.md) with training from scratch, continuation, rank-two adapters, packed 4-bit base, held-out loss and restart through managed Jobs.
- [ ] LoRA/QLoRA, full fine-tuning, continued pretraining, foundation model pretraining from random initialization, tokenizer and datasets, distributed training and evaluation.
- [ ] Optimization Studio: multi-bit and mixed-precision quantization, validated model conversion, KV compression, optional pruning/distillation, quality and performance gates, immutable originals and versioned derivatives.
- [ ] Response styles and helpfulness tuning on legitimate prompts, model import, appropriate-refusal and safety regression evaluation; application security policy remains separate. See docs/model-optimization.md.
- [ ] API, RBAC, audit, quotas, SDK and dashboard. Local profiles, groups, MFA, provider adapters and audit are in preview. Standalone encrypted [backup and recovery](recovery.md) with a user timer and audit continuity checks is available for testing.
- [ ] Multimodal model capability registry and pipeline orchestration: vision and video analysis, text/image-to-image and video, TTS, ASR, audio/music, multimodal embeddings; task selection and attachment validation, media jobs, live previews and export.
- [ ] Artifact engine: real PDF, DOCX, PPTX, XLSX, ODF, HTML, Markdown, CSV, JSON, TXT and media outputs, editable structured documents, secure rendering and downloadable versioned files.
- [ ] Agents and MCP: client and server, stdio and Streamable HTTP, modern and legacy negotiation, tool/resource/prompt discovery, approval and permission gates, audit, sandbox and bounded agent workflows. Local read-only preview server and disabled endpoint drafts are available.
- [ ] Studio: shared responsive desktop/mobile UX, collapsible navigation, accessible light/dark theme, original photographic and illustrated assets, bounded local chat streaming and cooperative stop (implemented preview; pinned real-model CPU parity verified), RAG, job monitor and training controls.
- [ ] Multi-source model management: Hugging Face, ModelScope, Ollama import, local files/directories, configurable private OCI/PackSphere/S3/HTTPS registries; browse/search/filter and version selection, license review, digest verification, download queue with resume/cancel/progress, atomic install and uninstall, model compatibility, per-model settings. Preview supports HF public search and revision-pinned browser downloads, local references and external catalog links only.
- [ ] Portable Studio qualification on Apple Silicon and Linux. Verify the three-input Auto panel and user service restart in an unprivileged Proxmox CT on physical hardware.
- [x] Signed early RPM/DNF for Rocky Linux 10 x86_64 with install, rollback and tamper tests.
- [ ] Stable RPM/DNF, signed DEB/APT, OCI ARM64/x86_64, LXC, Helm.
- [ ] Windows/macOS packages, native iOS and Android local/remote clients.
- [ ] Optional clustered mode: single global GUI/API from any healthy member, quorum/fencing, network-aware inference/training/RAG/MCP placement, low-bandwidth coarse-grained execution, content-addressed transfer and replication. On-demand/scheduled consistent encrypted export, verified restore and retention. See docs/cluster.md.
- [ ] Distributed compute, disaster recovery and RC.
Compare matched models, quantization, quality and hardware against llama.cpp, Ollama, vLLM and SGLang; training against appropriate PyTorch/Unsloth baselines. Track TTFT, prefill/decode, p95/p99, cache cold/warm, training throughput, peak memory and energy when available. Hardware evidence is mandatory. Early and stable releases require future production and performance gates.

## Open field checks · ST-39 / ST-40

Repeat matched Qwen and SmolLM2 measurements on gfx1151. Profile decode synchronization. Extend local search coverage and add per-user, scoped service connectors.

## ST-52 · Local Lemonade RPM
- Verify standalone pinned source build, automatic dependency resolution from the signed Early DNF repository, loopback-only daemon, clean RPM install and provider inventory. Test real NPU model loading and counters on Strix Halo separately; do not infer native execution from adapter discovery.

## Sparse models and memory / Modelli sparsi e memoria

- ST-53 and ST-55 deliver CPU MoE training and configurable GPU admission. See [measurements](moe.md).
- ST-54 requires physical Qwen4 tests on CPU, Strix Halo and CUDA, including trusted source revocation and citations.
- ST-56 requires corpus governance, independent quality evaluation and distributed accelerator training.
- Prossime verifiche su pesi reali, memoria unificata e dedicata, qualità di trasferimento e parallelismo degli esperti. Nessuna dichiarazione RC.

### ST-57 · Early hardware acceptance

Check the installed Lemonade worker against the local daemon and validate NPU loading, inference, hybrid reporting and unloading on Strix Halo. Repeat Qwen4 with all three shards, restricted sources and the GPU limit set from Studio. Verify the signed plugin upgrade including Lemonade on a host starting at early.34.

Verificare su Strix Halo il ciclo completo NPU, il modello Qwen4 con fonti protette, i limiti GPU e la migrazione DNF da early.34.

### ST-58 · Runtime delivered, acceptance continues in ST-54/57

Compare the same three-shard file set with two GPU limits, first under the full weight size. Record peak usage, startup, GPU buffer size, layer counts, generated answer, citations and cold/warm timing. Measure isolated XDNA work separately.

Confrontare gli stessi tre file con due limiti GPU, uno sotto la dimensione totale dei pesi. Registrare picco, avvio, buffer, strati, risposta, fonti e tempi a freddo e a caldo. Misurare separatamente il lavoro XDNA.

### ST-59/60 · Transfer and private evaluation

Extend the controlled experiment to unrelated documents, larger architectures and compatible accelerator backends. Confirm service-level XDNA counters independently from Qwen4 CPU/GPU testing.

Estendere il confronto a testi di altri domini, modelli più grandi e acceleratori compatibili. Verificare i contatori XDNA separatamente dalle prove Qwen4 CPU/GPU.

### ST-61/63 · Direct ggml

Measure fixed prompt parity, warm calls and long chat continuations on gfx1151 and NVIDIA after installing the matching signed plugins. Confirm independent NPU and large MoE results.

Verificare parità sul prompt fisso, richieste a caldo e continuazioni lunghe su gfx1151 e NVIDIA con i plugin firmati corrispondenti. Qualificare separatamente NPU e grandi MoE.

### ST-64/66 · Routed weights

Compare cache eviction, active bytes, output quality and single-user decode against the same quantized model on real accelerators. Retain the simple path where factorization or proposals lose time.

Misurare espulsioni, byte attivi, qualità e velocità in decode sullo stesso modello quantizzato. Conservare il percorso semplice quando fattorizzazione o proposte rallentano la risposta.

### ST-67/69 · Physical qualification

Record launch-to-start gaps, actual memory traffic, request medians and exact generated IDs on gfx1151. Measure the direct GPU path independently of native fusion. Validate long-context quality with and without quantized KV.

Registrare attese, traffico reale e identificativi dei token sulla 8060S. Verificare separatamente worker diretto e fusione nativa. Confrontare la qualità su contesti lunghi con e senza cache KV quantizzata.

### ST-70/72 · Device measurements

Compare BPE startup, direct prefill, accepted transitions and neural drafts, cache switches and native precision modes on held-out prompts.

Confrontare avvio BPE, prefill, proposte confermate, cambi di cache e precisione nativa su richieste indipendenti.

### ST-74 · Physical workload suite

Record warm distributions and matched responses on the 8060S with Qwen3 dense and Qwen4 MoE. Include retrieval accuracy and tool latency.

Misurare le distribuzioni a caldo sulla 8060S con Qwen3 e Qwen4 MoE, verificando risultati delle ricerche, risposte e latenza degli strumenti.

### ST-75 · Direct Qwen4 MoE

Verify full-size direct Qwen4 on HIP and CUDA. Measure per-phase timings, top-k metadata, real memory pressure, and the separate expert cache on the same weights. Require equivalent results before attempting hybrid-state speculation.

Verificare il modello completo su HIP e CUDA, confrontare i tempi per fase e la memoria effettiva con i profili llama.cpp. Prima di introdurre proposte speculative sullo stato ibrido, verificare l’equivalenza dei risultati.

### ST-78 · DNF delivery

Confirm early.49 or later by installing from Pages after recovery. Keep the two channels independent.

Verificare il recupero con installazione da Pages di early.49 o successiva. Mantenere separati i due canali.

### ST-79 · Benchmark diagnostics

Verify the reported pre-load headroom on gfx1151 using the experimental Qwen4 cache with the operator ceiling and automatic sizing.

Confrontare il budget indicato su gfx1151 con il limite dell’operatore e il dimensionamento automatico della cache sperimentale di Qwen4.

### ST-80 · Reproducible measurements

Use [the Studio client](../benchmarks/README.md#qwen4-in-a-running-studio) to collect the pending ST-74/75 measurements. Check every exclusion before interpreting a throughput ratio.

Usare il client locale per le misure ST-74 e ST-75. Controllare i motivi di esclusione prima di interpretare i rapporti di velocità.

### ST-81 · Source checks

Both early.50 smoke samples scored 3/4. Identify failed fields separately for RAG and MCP and compare retrieval with generation without lowering the threshold.

Entrambi i casi di early.50 hanno ottenuto 3/4. Distinguere il recupero dei testi dalla generazione e identificare il campo mancante per ciascun caso.

### ST-81 · Source checks

Separate verified retrieval from answer quality for RAG and MCP. Reject unmatched evidence and report all four checks independently.

Verificare separatamente il recupero e i quattro controlli della risposta su SmolLM2 e Qwen3. Nessun dato privato nel rapporto.

### ST-82 · Physical field client

Run native CPU and GPU parity on pinned SmolLM2 and Qwen3 before the Qwen4 MoE trial from a single standalone client. Preserve partial evidence and refuse ratios on GPU fallback or sequence drift.

Prova locale senza runner, con contatori GPU e confronto dei token. Resta da acquisire il report fisico.

### ST-83 · Fenced job coordination

Add an opt-in etcd job ledger with leased placement, cancellation, fenced commits, encrypted export and isolated paused recovery, plus a disposable three-member fault lab. Reflow the field handbook bibliography.

Coordinatore sperimentale, recupero cifrato e prove di perdita del quorum. Resta aperto il collaudo su host fisici.

### ST-83 / ST-84 · Quorum evidence and native previews

Three local etcd members survived leader loss, refused minority operations and recovered seven job records with one paused. Add two-architecture OCI inference tests, SPDX package inventories and build provenance.

Prova di quorum superata. Verifiche aggiunte alle anteprime DEB, RPM e OCI sulle due architetture.

### ST-84 / ST-85 · Native quality

Decouple the real server smoke test from fixture-only Python imports and compare Qwen3 numeric and source answers across block and digit16, including EOS and reordered facts.

Corretto il test OCI e aggiunte cinque prove di qualità sul modello Qwen3 nativo.

### ST-84 / ST-86 · Native artifacts and signed workers

Verify OCI generation, streaming and seven export/restore paths plus eight DEB and RPM components on x86-64 and ARM64. Add signed worker status, disable, removal and one-step rollback with sequence retention and explicit resumption. Exclude fault fixtures from portable kits.

Test dei container e dei pacchetti superati su entrambe le architetture. Aggiunti rollback e rimozione dei worker firmati, con blocco del ripristino automatico.

### ST-87 · Scheduled job metadata export

Add a POSIX archive CLI, mutual TLS client qualification and opt-in user timer. Require a separate scope and explicit apply to restore. Keep running jobs paused.

Archivio dei metadati dei job con TLS reciproco e timer facoltativo. La prova in CI usa un account temporaneo.

### ST-87 / ST-88 · Native HIP long probe

Qualify the client certificate, isolated restore and scheduled ledger CLI. Reproduce the reported Qwen3 long workload across native digit16, hybrid HIP and direct ggml with device-wide DRM sampling and strict token comparison.

Il comando --hip-long raccoglie i contatori sul carico lungo Qwen3. Verificati TLS reciproco e timer del registro job.

### ST-85 / ST-88 · Native HIP attention

Parallelize causal host attention over prompt positions and decode heads with a persistent quota-aware team and AVX2 KV tiling. Report host phase timings separately and keep a serial control.

Attenzione lato CPU del decoder HIP parallelizzata e misurata separatamente. La qualifica fisica del modello resta aperta.

### ST-88 · Portable host option

Use bounded getenv_s in the MSVC HIP host compilation check. Stop the long Rocky assembly early when the exact push has already failed Bootstrap. The independent final publication gate remains mandatory.

Corretto il controllo MSVC. La pubblicazione richiede la CI verde sulla stessa revisione.

### ST-81 / ST-88 · Qwen3 host replay

Replay the Studio long sequence through Qwen3 layer zero from verified weights, comparing scalar, one-thread and four-thread host attention byte for byte. Preserve the separate 512-position quality suite.

La prova del primo strato usa il prompt lungo e la continuazione generata dalla CPU. Il recupero RAG e MCP coincide. Restano da qualificare la qualità del testo e il percorso HIP fisico.

### ST-88 / ST-89 · Signed Early.53 and layer-zero evidence

Publish signed Early.53 from a91960f after Bootstrap and Rocky verification. Refresh the public feed and check all three HIP payloads against the installed server and pinned key. Implementation estimate 95/100 includes one point for tested quorum and scheduled recovery.

La prima installazione pubblica ha ottenuto la .51, poi il canale aggiornato ha fornito la .53. Il test aggiuntivo verifica i tre RPM HIP. Stima di implementazione al 95% grazie al recupero pianificato e al controllo del quorum. Resta aperta la qualifica RC.

### ST-88 / ST-90 · GPU-resident prefill activation

Keep tiled SwiGLU on gfx1151 with the experimental accurate FFN path. Reuse disjoint mapped output space and key graphs by tile length. Report fused prefill tiles and layer positions. Preserve separate paths for unsupported matrices.

La fusione del prefill evita il ritorno intermedio sulla CPU. La prova fisica controlla dieci blocchi di lunghezze diverse. La stima del 95% resta invariata.

### ST-89 · Managed source instructions

Use fixed citation instructions for managed knowledge and MCP selections. Keep web excerpts quoted ahead of the question to preserve local reference counts. Compare unchanged public handover checks and independent Italian and English requests on native Qwen3.

Le fonti locali e web restano nel turno utente. Si confrontano le risposte sugli stessi estratti cambiando solo le istruzioni di sistema. Le prove sul dispositivo e il controllo della risposta libera restano aperti.

### ST-88 / ST-89 / ST-90 · Offline comparison and native source evidence

Add an offline packaged gfx1151 check for mixed kernels and matched Qwen3 CPU, serial HIP, threaded HIP and fused prefill. Keep tokens and text out of the report. Require complete outputs, stable placement, graph evidence and the expected wait delta for ratios.

La diagnosi offline confronta quattro profili senza credenziali Studio. Qwen3 nativo supera tre prove con fonti su tre. Restano aperti il confronto fisico e gli altri criteri RC.

### ST-91 · Public DNF index verification

Give the Pages action its ten-minute sync interval plus bounded propagation time. Verify the public repomd.xml digest against the exact signed snapshot before the independent Rocky installation. Preserve ten DNF releases per channel.

Il job di pubblicazione attende la sincronizzazione e controlla che l’indice pubblico coincida con quello verificato prima del trasferimento. La finestra DNF rimane di dieci versioni.

### ST-88 / ST-90 / ST-91 · Verified signed Early.55

Early.55 from 1e11236 passed Rocky packaging and the offline diagnostic without a plugin. Signed upgrade, rollback and database preservation passed across a window of ten releases. The published index matched the staged digest and public DNF resolved Early.55 with all three HIP payloads verified.

Verificati aggiornamento, rollback e conservazione del database. Il canale pubblico fornisce la Early.55 e i tre plugin HIP corrispondenti. Eseguire --hip-check long su gfx1151 e conservare il JSON anche con esito parziale. Nessuna misura fisica aggiuntiva o promozione RC.

### ST-72 / ST-88 / ST-90 · Physical Qwen3 results and precision trials

The Early.55 gfx1151 run matched CPU token and output digests on all three HIP paths. Threaded attention with tiled KV reduced total time from 149.18 to 71.31 s. Fused prefill saved 2,304 waits but took 74.49 s, so require explicit opt-in. Add guarded FP32 prefill with accurate single-position execution and an offline precision comparison.

La prova fisica conferma la parità e una velocità 2,09 volte superiore al percorso HIP seriale. Il prefill fuso è opzionale. Verificare FP32 e selezione automatica confrontando ogni token.

### ST-72 / ST-92 · Signed Early.56 precision comparison

Published Early.56 from 4ffc47e after Bootstrap, native package previews, portable Studio and Rocky installation passed. The signed ten-build repository supports upgrade, rollback and database preservation. The public install resolved Early.56 and verified the three matching HIP payloads.

Il repository pubblico installa la Early.56. I tre plugin HIP corrispondono al server. Il nuovo confronto della precisione è ancora da eseguire su Strix Halo. La stima del 96% non certifica la RC.

### ST-72 / ST-92 / ST-93 · FP32 tiling and conservative automatic selection

In the Early.56 physical long test, FP32 fast matched CPU output in 46.75 s against a 71.38 s mean HIP control. Auto diverged at token 31 despite passing 152 checks. Exclude Turbo from auto. Add wide and shared FP32 kernels with bitwise calibration against fast, independent FP64 tolerance and retained-call counters.

Il profilo fast ha mantenuto i 192 token, mentre auto ha cambiato il token 31. Il nuovo confronto misura tre richieste. Auto esclude INT8 e WMMA, ancora disponibili in turbo. La verifica fisica dei nuovi kernel resta aperta.

### ST-72 / ST-92 / ST-93 · Signed Early.57 field build

Early.57 from c680f42 passed Bootstrap after the cancelled macOS parser was rerun. Native CPU Qwen3 passed 5/5 exact pairs and 3/3 grounding cases with source instructions. Rocky installation, signed upgrade, rollback and database preservation passed. Public DNF resolved Early.57 and verified all three matching HIP payloads.

La Early.57 è disponibile nel canale firmato con i tre plugin HIP verificati. Su Strix Halo usare --hip-check tiles e conservare il JSON anche con esito parziale. Le prestazioni delle nuove varianti FP32 restano da misurare.

### ST-92 / ST-93 / ST-94 · Native HIP input reuse

Early.57 on physical gfx1151 matched CPU across three inputs and all 15 GPU calls. On long, shared cut total time from 46.58 to 31.55 s and time to first token from 34.51 to 19.44 s. CPU finished in 26.12 s. Add opt-in shared memory and four-row register reuse for single positions and device staging for all tile lengths. Keep accurate and auto unchanged.

Early.57 ha mantenuto la parità con la CPU sui tre prompt. Shared risparmia 15,07 s prima del primo token sul lungo. Le tre varianti per il riuso e la copia degli ingressi richiedono la prova inputs su gfx1151.

### ST-94 · Allow the Rocky build to finish linking

The 2957d17 Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests passed. Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. CUDA built successfully. The Early.58 Lemonade job timed out linking lemond and no packages were published. Raise the integrated and standalone Lemonade limits from 30 to 60 minutes.

La build Early.58 si è fermata al limite dei 30 minuti durante il collegamento di lemond. Nessuna pubblicazione. Portare il limite a 60 minuti per le due build Lemonade e ripetere le verifiche di distribuzione.

### ST-92 / ST-94 · Signed Early.59 on the public feed

Early.59 from 80dcfa5 passed Bootstrap after macOS retries and built the server, Lemonade, HIP and CUDA packages. Signed Rocky upgrade, rollback and database preservation passed. Public DNF resolved Early.59 and verified the three matching HIP payloads, the Lemonade dependency and rejection of altered metadata and packages.

Early.59 è disponibile nel repository DNF firmato con i tre plugin HIP corrispondenti. Verificati aggiornamento, rollback, database e dipendenza Lemonade. Eseguire --hip-check inputs su gfx1151 per misurare le tre nuove varianti.

### ST-92 / ST-94 / ST-95 · Staged prompt tiles and register decode

Early.59 on physical gfx1151 matched CPU for all 15 HIP calls. Stage led on long at 26.34 s versus 27.40 s for CPU. Quad led decode on all three requests, reaching 22.21 tokens/s on long. Add opt-in hybrid, oct, stagewide and stagequad and compare each against two quad and two stage controls with exact output and retained kernel counts.

La prova Early.59 conferma la parità con la CPU su tre richieste. Stage è il più rapido sul lungo e quad è il migliore in generazione. Verificare insieme le due ottimizzazioni con il test hybrid, confrontando i due controlli ripetuti e la CPU.

### ST-92 / ST-95 · Signed Early.60 and the native attention cost

Early.60 from 4b4aa2d passed Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests. Native Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. Rocky upgrade and rollback preserved the database. Public DNF resolved Early.60 with three matching HIP payloads and verified the Lemonade dependency.

Early.60 è disponibile nel repository pubblico firmato. Servono le misure fisiche con --hip-check hybrid. Nella prova Early.59 il costo della sola attenzione su CPU con stage era di 6,42 s. La priorità per il percorso nativo è mantenere sulla GPU attenzione, cache KV e risultati intermedi, verificando la parità.

### ST-92 / ST-95 / ST-96 · Direct ggml paired trials

Early.60 matched all 24 native HIP calls to CPU on gfx1151. Hybrid took 23.676 s and stagequad 23.659 s on long. Direct ggml now offers four-wide exact greedy reduction and 1024-token prefill as separate opt-ins. The offline dense and MoE trials pair each with scalar selection and unmodified llama-server at both tile sizes. Defaults remain unchanged.

Il test HIP nativo ha riprodotto i token della CPU in 24 chiamate. Per ggml si confrontano separatamente selezione vettoriale e blocchi da 1024 token, su modello denso e MoE. Il motore predefinito resta invariato in attesa di misure ripetibili.

### ST-96 · Direct worker startup validation

The Rocky installation test rejected the startup JSON in de6f59d. An extra quote followed the numeric tile size. Early.61 was withheld. The shared writer now emits the correct type and three synthetic placements are parsed before the accelerator build.

La verifica Rocky ha bloccato Early.61 per una virgoletta in più nel JSON di avvio. Il nuovo controllo legge tre messaggi prodotti dal codice C++ prima di compilare HIP.

### ST-96 · Early.62 signed distribution

Early.62 from f6e0e75773cb313db7e191cc2dd02c7c8c5f8a2d passed Bootstrap after macOS queue retries, hosted performance, Linux packaging, documentation and Rocky HIP and CUDA packaging. The original llama-server checksum was preserved. CPU tests parsed startup and token data, exercised direct greedy selection and repeated an uncached raw token request against the packaged server. Public DNF served the correct Studio and all three HIP plugins with both GPG checks enabled. The ten-build window excludes withheld Early.61.

Il repository DNF pubblico fornisce Early.62 e i tre plugin HIP verificati con GPG. La finestra contiene dieci versioni. Aggiornamento e ripristino preservano il database. Servono ancora i confronti fisici su Qwen3 e Qwen4 prima di scegliere il motore principale.

### ST-96 / ST-97 · Physical ggml results and MoE checkpoints

Recomputed both Early.62 reports from f6e0e75 on gfx1151. All 144 Qwen3 outputs matched. Vector1024 beat both stock configurations in both orders on long and analysis (1.91% and 2.02% over the fastest stock medians). Count reversed in the first round. Qwen4 count matched and scalar512 gained 6.52%. Exclude long and analysis due to output drift. Equal-size direct scalar and vector selections always agreed. Keep defaults unchanged.

Early.62 conferma il vantaggio di ggml sui due prompt Qwen3 più lunghi. Sul breve cambia il vincitore. Sul MoE i token coincidono fra motori solo nel conteggio. Il test aggiuntivo isola i checkpoint e misura la prima divergenza senza registrare i token. La verifica parallela dei file GGUF è nel sorgente, da misurare su Strix Halo.

### ST-96 / ST-97 · Paired report replay and verification

Verified source 07e4ee8a5da75afc474bf6ad7e6440942a068190 on main. Bootstrap CI passed on Linux x86_64 and ARM64, macOS and Windows. All 37 hosted benchmark tests passed. Documentation and Pages passed. The following 5bdcdcb merge only refreshed PDF publications. No new RPM was built.

La CI è verde. La prova dei checkpoint usa Early.62 e non richiede un aggiornamento. La validazione del caricamento parallelo sullo Strix Halo resta aperta.

### ST-96 / ST-97 / ST-98 · Matched MoE and Studio chat selection

Early.62 on gfx1151 confirmed 24/24 calls per engine against host-verified direct output with checkpoint-free stock at 512. Stock defaults diverged at decisions 7 and 39. Direct won both orders on all three tasks by 1.16 to 1.44 percent overall. Studio auto now prefers scalar ggml for fresh chats on the measured Qwen4 Q4_K_M device and thread profile with memory checks. Other models and explicit choices retain their existing defaults.

Con blocchi da 512 e checkpoint disattivati sul controllo, Qwen4 riproduce i token in tutti i casi. La nuova preferenza di Studio riguarda solo le nuove chat in modalità auto con modello, profilo e GPU verificati. Restano da misurare la verifica parallela dei file e il confronto da 1024.

### ST-98 / ST-99 · Recurrent continuation and independent XDNA jobs

Added optional exact append for Qwen4 Q4_K_M on gfx1151:0 and a public follow-up comparison against warm full prefill. Disabled by default. Added an isolated XDNA2 and HIP measurement with balanced serial and concurrent trials, strict placement, stable output checks and positive engine time requirements.

Riuso sperimentale dello stato MoE nella stessa chat e misure separate del lavoro simultaneo su HIP e XDNA2. Servono ancora i riscontri sul dispositivo.

### ST-99 · XDNA2 service limits and model identity

XDNA2 opened in an EL10 container and Lemonade offered flm:npu. A transient 4 GiB unit initially received 8 MiB and then reached 4 GiB after host intervention. Added a bounded lemond limit, live daemon inspection, FLM checkpoint binding and phase rates, read-only preflight and three-run standalone verification.

Nel CT il dispositivo si apre e Lemonade propone FastFlowLM. Il test temporaneo è passato da 8 MiB a 4 GiB. Verificare il processo lemond dopo il riavvio, installare il backend previa revisione della licenza e misurare prima la sola NPU, poi la coppia XDNA2 e HIP. Nessun incremento di avanzamento per il solo rilevamento.

### ST-99 · Physical XDNA2 commands and FLM model administration

On EL10 Early.62 lemond ran at 4 GiB MEMLOCK. Qwen3 returned its FLM checkpoint, explaining the Studio rejection. Four calls agreed on the hash prefix. In a separate test three calls each advanced accel0 by 599 submitted and 599 completed commands over four stable contexts. Add optional device counts, specific admin diagnostics, confirmed removal of unloaded local FLM weights and persistent Proxmox configuration in both manuals.

Sul CT Qwen3 ha risposto con il checkpoint qwen3:0.6b. Le tre prove hanno registrato 1.797 completamenti XDNA sul dispositivo. La mediana a caldo su tre chiamate precedenti è 22,89 token/s complessivi e 41,88 token/s in decodifica. Verificare gli RPM firmati e la GUI sul CT. Restano da misurare il tempo del servizio e la concorrenza con HIP.

### ST-99 · Paired Qwen3 latency on Strix Halo

Replayed eight physical Strix Halo pairs on Early.62 with the 1b1e92e probe and adapters. Qwen3 4B HIP and 0.6B FLM repeated their own outputs. Parallel median fell from 4511.33 to 2853.75 ms, a 36.74% saving for both jobs. GPU calls slowed by 5.34% and NPU calls by 38.33%. The 5560 XDNA completions cover accel0. Neither engine supplied DRM times. Add offline CLI and local browser replay, regression data and optional sampling inside both requests. Keep placement policy unchanged.

Su Strix Halo le richieste indipendenti in parallelo terminano prima in tutte e quattro le coppie. La singola richiesta FLM rallenta. I tempi delle applicazioni sono riproducibili dal JSON. Il CT non permette di attribuire i comandi al processo tramite i PID rilevati. Verificare la prova con --sample e poi Qwen4 MoE. Il punteggio storico resta 97/100 fino a nuova evidenza sui requisiti aperti.

### ST-99 · Browser verification and measured latency in chapter 19

Bootstrap and hosted benchmarks passed at 44717e0. The Chrome test read the eight-pair report using a synthetic service. Document the first physical HIP and FLM request comparison and offline replay in chapter 19, with the original measurements and scope limits. Per-service hardware timing remains open.

Il rapporto con otto coppie è stato verificato anche nel browser. Il capitolo 19 descrive ora il risparmio di tempo complessivo e il rallentamento individuale. Verificare su hardware la modalità --sample e poi il caso MoE. Il confronto non modifica la scelta automatica del motore.

### ST-99 · Early.67 sampled Qwen3 and MoE admission

Early.67 returned 32 tokens in Studio and 599 XDNA completions. All four parallel Qwen3 windows contained device activity, with median pair time falling from 4.509 to 2.849 seconds and stable per-model outputs. Neither engine exposed DRM times. MoE admission was short by 5,360 MiB. Add --check-moe without loading weights, fixed startup reasons, memory diagnostics, local window replay and tests. Preserve the shared-memory limit.

Nel CT il limite effettivo di lemond è 4 GiB con override temporaneo ancora presente. La GUI mostra il comando di eliminazione. Verificare al prossimo avvio e provare la rimozione solo su un modello sacrificabile. Con FLM caricato, verificare la capacità dell’host prima di aumentare la RAM del CT. Ripetere --pair-moe --sample quando sono disponibili almeno 35.726 MiB con la riserva rilevata. Restano aperti i tempi per processo e la qualifica RC.

### ST-100 · Rocky 10 Lemonade build dependencies

The Early.68 build at 9a4d0b3 stopped while resolving systemd build packages. Let systemd-devel select matching macros through its conditional dependency on EL10 and compare both installed versions before downloading sources. The RPM spec, service limits, checksums and signing requirements are unchanged.

La build Early.68 si è fermata prima della compilazione per versioni diverse delle macro in BaseOS e dei file di sviluppo in AppStream. La correzione riguarda soltanto il container di build. Controllare la nuova compilazione, i test Rocky e la firma prima di proporre aggiornamenti. Early.67 resta l’ultima versione verificata sul CT.

### ST-99 · Report an unloaded NPU model before GPU startup

The resized CT reported 62,668 MiB available against a 35,726 MiB minimum. Early.67 stopped at npu-ready with load-model and no measured pairs. The downloaded FLM model was absent from the loaded list. Preserve known interruption reasons during offline analysis and guide the operator to Load in Studio without exposing the catalog or reporting timings.

Il CT vede 64.000 MiB totali e il limite effettivo di lemond resta 4 GiB. Nel file della prova interrotta compare load-model. Usare Load sul modello FLM presente su disco e controllare --preflight prima della prova MoE. Il comando non carica automaticamente i modelli.

### ST-99 · Measured Qwen4 MoE and Qwen3 FLM request times

On Early.67, Qwen4 MoE on 41 GPU layers and Qwen3 on XDNA2 completed eight independent pairs with repeatable outputs per model. The median fell from 6.570 to 4.789 s. All four parallel windows had device activity. Both per-engine timing counts were zero. Archive the normalized rows and show whole-call rates and the meaning of exit 2 in the terminal and Studio.

La coppia richiede il 27,11% in meno e il vantaggio resta del 26,36% escludendo le pause. Le singole richieste rallentano su GPU e NPU. Il rapporto riguarda due lavori indipendenti. Non cambiare la selezione automatica dei motori sulla base di questa sola combinazione. Restano aperti i tempi per processo e il confronto con altri carichi.

### ST-101 · Independent GPU and NPU chats in managed Studio

STRATO_PAIRED_CHAT=1 opts into two independent managed text streams. One uses a warm Qwen3-4B or Qwen4-35B-A3B Q4_K_M ggml HIP worker on gfx1151:0 at eight threads. The other explicitly selects qwen3-0.6b-FLM through the local NPU plugin. The proxy scopes cancellation and conversation IDs. The resident service rechecks admission, keeps cold starts and model changes exclusive and never substitutes another model. The default stays serial to protect individual response times. Models shows readiness at refresh.

Per la prova sul CT attendere l’RPM firmato che include questa modifica. Seguire rpm/README.md, caricare FLM e scaldare la GPU con un turno di chat. Verificare due conversazioni distinte e annullarne una. Le misure Early.67 sui lavori indipendenti precedono questa modifica. Restano aperte la prova reale del percorso Studio, l’attribuzione per processo e la qualifica RC.

### ST-101 · Keep cancellation available while control replies close

With two streams and consecutive control calls, two of 50 local stress trials lost the stop connection when all four HTTP handlers were still occupied. In opt-in paired mode the accept thread now allows up to 50 ms for a slot to become free. The four-handler cap, immediate generation conflict checks and default standalone behavior remain in place. The regression covers sustained saturation and a slot released during cancellation.

La nuova prova riproduce sia la saturazione prolungata sia la liberazione di un posto durante Stop. Dopo la correzione sono passati 200 cicli con entrambi gli ordini di avvio e 15 prove mirate. I motori erano simulati. Per la prova sul CT usare una build firmata che includa questa correzione, successiva a Early.70.

### ST-102 · Verify one GPU response with an FLM draft

The opt-in Studio device draft:hip:gfx1151:0 runs a GPU-only control and a cooperative pass for one text conversation. After confirmation FLM on XDNA2 proposes one short continuation during Qwen3-4B target processing. The dense worker uses its own tokenizer and verifies up to seven proposals per pass. It discards the suffix at the first mismatch. Only matching input IDs, target decisions including EOS, finish reason and text permit a reply. This validation mode runs the GPU twice. No physical speedup is established.

Per la prova sul CT attendere server e plugin ggml HIP firmati con supporto textDraft. Caricare solo qwen3-0.6b-FLM sulla NPU. Eseguire xdna_draft.py --bench come stratostudio con GPU libera prima della prova grafica. STRATO_XDNA_DRAFT_CHAT=1 abilita la scelta esplicita in Chat options. Non occorre STRATO_PAIRED_CHAT. Confrontare tempi, attese e accettazione sui cinque casi. Mantenere esclusi MoE e modelli ricorrenti. Il primo obiettivo è verificare la parità su hardware reale.

### ST-103 · Verify a single Qwen4 MoE answer with an FLM draft

The opt-in Studio draft device now also supports Qwen4-35B-A3B-Q4_K_M on gfx1151:0 with 41 GPU layers and eight threads. Only qwen3-0.6b-FLM runs on XDNA2. The plugin and worker must both support draft replay for the MoE choice in Studio. If a checked block contains an error, the worker clears hybrid memory and replays the prompt and confirmed tokens once before continuing. Full control parity remains mandatory. The --bench-moe trial adds a sixth workload and reports replay counts, tokens and time. There is no physical speed claim.

Sul CT usare server e plugin HIP aggiornati insieme dopo la firma DNF. Lasciare la GPU libera e caricare solo qwen3-0.6b-FLM in Lemonade. Confrontare xdna_draft.py --bench e --bench-moe come stratostudio. Verificare identità, accettazione, attese e costo di ricostruzione prima di valutare un solo passaggio GPU. Per Studio abilitare STRATO_XDNA_DRAFT_CHAT=1 e confermare i due destinatari. La modalità sperimentale richiede due prove GPU per turno.

### ST-104 · Let the GPU advance during FLM generation

Early.73 matched all 48 timed Qwen4 calls on Strix Halo. Assisted calls took 36.29% longer overall. Only 12 of 84 proposals outside counting matched. The new draft protocol reuses a local FLM adapter while checking plugin identity and placement on each request. The GPU advances during generation and only checks a matching prefix after at least five tokens on MoE or one on dense. Late helpers are still validated and timed. Full control parity remains mandatory. A bounded in-memory hybrid checkpoint is a separate blocking CLI experiment.

Prior 34e291f checks and signed Early.73 publication passed. Local checks passed 76 benchmark tests, 98 Node tests, seven reference tests, five startup records, pinned header C++ syntax and bilingual architecture builds. The actual C++ generation loop with simulated model and memory functions passed the hybrid bridge scenarios. Three of 50 bundled tests could not create Unix sockets locally. Check hosted bootstrap, linked dense and hybrid RPM fixtures, signed DNF and field measurements before qualification.

After signed publication update Studio and both plugins together. Keep only qwen3-0.6b-FLM loaded in Lemonade and the GPU idle. Run xdna_draft.py --bench-moe as stratostudio. Compare summary latency, outcomes, helper cost, tail and replay with the [Early.73 measurements](benchmarks-gfx1151.md#same-answer-draft-trial). Run --sync and --snapshot separately for a controlled comparison. Keep ggml HIP as the normal device. No measured improvement or RC designation yet.

### ST-105 · Separate macOS validation from Early RPM publication

Separate Apple Silicon validation from the Early EL10 publication path. Compile C++, run CTest and test the Rust model parser on one macos-26 runner per full validation. Keep Linux x86-64, ARM64, Windows, Studio and the exact Bootstrap SHA check for RPM publication. The independent portable trial also moves to macOS 26 with Python 3.12. RC evidence requires both full workflows on the same candidate.

Early.74 source 8651c02 passed Bootstrap on attempt four. The Rocky package tests verified dense and hybrid replay and snapshot restoration with synthetic weights. Rerunning only the publication job succeeded. The Early DNF signing job verified installation, upgrade, rollback and database preservation. Local checks for the new CI policy passed scope tests, YAML and shell syntax and 17 simulated RC cases. Check hosted macOS validation independently and verify public DNF before upgrading the CT.

Use the macOS validation dispatch with require_rc_evidence after a successful manual Bootstrap on the candidate SHA. A cancelled Apple job blocks RC evidence. No RC is declared. ST-104 still needs a physical --bench-moe report with the new RPMs.

### ST-106 / ST-107 · Streaming verification and NPU restart

On Strix Halo all 48 timed Early.74 outputs agreed with the previous run. All 24 FLM replies missed the final poll and assisted calls took 3.18% longer. The new opt-in experiment streams one FLM draft, checks the entire generated prefix and verifies adaptive windows with GPU recovery on disagreement. It can skip a late helper. The NPU RPM plugin saves one ready NPU language model at clean lemond shutdown and attempts one local restore on startup. Unload clears the intent. No downloads or automatic replacement.

Prior Bootstrap, Portable and Docs checks passed at 875e4f4. Independent macOS 26 validation passed on retry. The signed Early.74 channel passed publication checks. Local checks for this change passed 87 benchmark tests, 98 Node tests, the reference and field suites, C++ protocol and syntax checks, simulated verification with mock model primitives and both handbook renders. The bundled suite passed 47 tests with three AF_UNIX permission errors in this environment. Hosted CI, packaged Rocky execution and physical validation are pending.

After verifying signed matching RPMs, restart lemond with one ready FLM model and inspect the journal for saved and restored. Repeat after Unload and verify it stays empty. Run the preflight and xdna_draft.py --bench-moe with Qwen loaded. Compare helperCalls, bypassed, windows, output parity and total time. Use --force-stream for an unconditional comparison. The blocking snapshot comparison and same-commit RC evidence remain open. No performance gain or RC claim.

### ST-108 · Automatic web search in managed Chat

Managed Studio Chat now routes public lookups from the current question. Local Italian and English rules distinguish public links, repositories, current facts, explicit searches and offline turns. Admins control connectors, domains, configured sites, DuckDuckGo HTML or a public SearXNG JSON endpoint in Plugin Manager. Older settings carry over. Search terms may leave the server automatically. No private cloud account is connected. Up to three quoted passages have inspectable links. Request failures leave a visible warning.

Prior c6158fa passed Bootstrap, independent macOS, performance, preview and documentation. Early.75 packaging was in progress at the last check. This change passed 11 chat web tests, six knowledge web tests and an authenticated loopback search with a simulated provider. Local Node tests passed across runs after correcting a test identifier and rerunning a transport timeout test separately. Both handbook languages rendered with 43 pages. The local browser launcher lacked its binary. Hosted browser, Rocky package and real public provider validation are pending.

Check the managed browser smoke and the new signed Early build. Verify search terms and public network policy from the CT, then inspect Web sources and repeat with senza web and a blocked connector. DuckDuckGo may throttle HTML requests. Check ST-106 and ST-107 independently on physical hardware. No RC designation.

### ST-108 · Private follow-ups and product numbers

Keep questions about personal messages and chat history on the server. Suppress ambiguous date-only follow-ups and preserve single-digit version and model numbers during public search. Prefer the updated build over Early.76.

All 12 chat search tests passed in isolation and the authenticated HTTP fixture verified automatic source selection, an offline turn and denial of a disabled connector. At fe44ebf, the Studio Node and browser tests passed on GitHub. Hosted validation on the new revision, signed RPM verification and real provider availability from the CT remain open.

### ST-106 / ST-108 · FLM stop recovery, ordered web sources and clarification

After an interrupted FLM stream, retry only the same healthy in_use NPU binding until ready and expose a text-free --check-stream probe. Managed Chat supports drag ordering and keyboard controls for search providers, Google and Bing via SearXNG, Brave, Wikipedia and Open-Meteo. Clarify duplicate locations before fetching a forecast and show alternative web matches separately.

Prior ef274cb passed Bootstrap, signed Early.77 packaging and public DNF verification. Its independent macOS job was cancelled. On Early.77 the CT reported in_use 1 ms after FLM stop and ready at 51 ms. DuckDuckGo returned 202 and both weather services returned 200. Local checks passed 93 benchmark tests, 17 overlapping pipe tests in a staged install layout, 11 bundled NPU checks, seven reference tests, 28 Chat web tests, six web transport tests and 45 web UI unit tests. Simulated target comparisons matched across four policies. An authenticated HTTP fixture exercised place selection and offline handling. Local Chromium was missing. Hosted browser, signed packages, real provider responses and physical stream parity on this change still need verification.

Check the new CI and signed feed. Install matching packages on a free CT, run --check-stream with only Qwen3 FLM loaded, then --bench-moe if stream-ready. Verify search order persistence and location choice in managed Chat. See rpm/README.md for provider prerequisites.

### ST-109 · Studio session recovery

Restore managed Studio sessions after reload and service restart using the original SQLite session, an origin-bound tab handle and an HttpOnly cookie. Check validity on return to a tab. Retry transient errors without dropping the handle. Web sign-ins last 24 hours by default or seven days with explicit personal-device consent. CLI stays at eight hours.

On 501d886, Bootstrap including browser, documentation and macOS passed. Early.78 packaging was still running at the last check. On this change 14 account tests, six control tests including restart and revocation, 45 web unit tests and the local authenticated Chat fixture passed. Hosted Chromium and the installed RPM checks are pending. The CT has not yet been tested with these changes.

Verify the hosted browser and signed EL10 jobs. After upgrading from Early.78 or older, sign in once on the same origin. On the CT, reload and return to the tab without opting into longer access. Check logout separately.

### ST-110 · Disposable test credentials

Generate disposable passwords, bearer tokens, API keys, URL credentials, OTPs and provider secrets at test runtime across Python, Node, browser, packaging and documentation fixtures. Assert that an authenticated URL is rejected both in managed Chat and as a SearXNG endpoint before DNS or connections. Production credentials and alert policies are unchanged.

For f74132b the hosted Studio browser tests confirmed restore after a transient 503, revalidation on focus, HTTPS device recovery and sign-out. Early.79 EL10 was building at the last check. On this checkpoint 29 search, six web transport, seven reference, twelve workspace and twelve benchmark tests passed locally, plus the packaging bootstrap/login and provider configuration checks. Of 50 bundled tests, 47 passed locally. This sandbox denies Unix sockets, affecting three fake worker tests. Recheck those on the hosted runner. A local pattern review of 18 changed test and fixture files found no static credentials. The private GitGuardian incident remains unverified.

Inspect hosted Bootstrap and native packaging checks. The old test examples from fe44ebf remain in history. This checkpoint does not change installed Studio behavior or request a new Studio RPM.

### ST-111 / ST-106 · Credential checks and XDNA trial diagnostics

Generate remaining test credentials at runtime, redact sensitive assertions and reject blank or legacy template SSO values. Check fixed credentials and run pinned Gitleaks in Bootstrap. Reject authenticated or credential-bearing URLs before page retrieval, including redirects. Diagnose incomplete XDNA trials by phase and operation. Close expired draft workers with a bounded timeout code.

On d1b39af [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51602400203) passed all 50 bundled tests, 99 Node tests and Chromium. Native packaging, cluster, performance and documentation passed. The macOS job was cancelled. On f74132b [Early.79](https://github.com/desalvo/stratotensor/actions/runs/51594640716) produced nine RPMs. [DNF signing and the Rocky upgrade and rollback](https://github.com/desalvo/stratotensor/actions/runs/51605708339) passed. This checkout passed five credential tests, 30 Chat web tests, seven transport tests, 14 account tests, seven reference tests and 99 benchmark tests on rerun after one FLM timeout. The local pattern check reproduced both authenticated URLs at fe44ebf lines 78 and 117 and reported no findings in 427 current text files. Four candidate matches in the documentation inventory were verified source digests. The private GitGuardian incident is unverified. Local bundled tests passed 48 of 51, including both deadline branches. The sandbox rejects Unix sockets. Local Chromium lacks its executable. Hosted checks on this change are pending.

Check the exact Bootstrap, macOS, Rocky and public DNF runs. Match private alerts to their detector, commit, file and line before disposition. On an idle CT with matching packages run --check-stream and then --bench-moe only after stream-ready. Inspect failure.step on incomplete runs. No new physical result or RC qualification.

### ST-111 · Verified scans and administrator guide

Verify hosted credential and inference checks. Pair the two Studio views in the English and Italian administrator guides and document the conditional XDNA stream and MoE tests.

On 85392b1 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51606880446) passed. The [credential check](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107688) covered 427 text files. The four Gitleaks candidates matched recomputed tokenizer source digests. No unresolved local scan results. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107249) passed 51 bundled tests, 30 Chat web tests, 100 Node tests and Chromium. [Comparative performance](https://github.com/desalvo/stratotensor/actions/runs/51606880471) passed 99 tests and native checks. [Cluster recovery](https://github.com/desalvo/stratotensor/actions/runs/51606880382) passed. [Documentation](https://github.com/desalvo/stratotensor/actions/runs/51606880412/job/159509261957) failed on 53% page coverage in the Italian administrator guide. Both revised guides passed local rendering with the previous captures and the unchanged 55% threshold. Fresh capture and publication are pending. [Early.79 on the public DNF channel](https://github.com/desalvo/stratotensor/actions/runs/51606929469/job/159509272010) passed installation for Studio and three HIP plugins. [Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396) was building and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51606880373) was queued at this checkpoint.

Verify the private GitGuardian incident against its detector and location. Keep historical notifications intact. After checking signed Early.80 availability, test --check-stream and then --bench-moe on the physical XDNA2 host. No RC designation.

### ST-111 · Prompt checks and Linux service accounts

Check password labels in multiline test prompts and escaped newlines. Mock the Linux account lookup by its full name with explicit service UIDs. Test that neither device starts a worker when its service account maps to root.

On e3cc481 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51607915989) and [documentation](https://github.com/desalvo/stratotensor/actions/runs/51607916051) passed. The eb5548d merge changed only publications. All eight PDFs and 283 source hashes matched. [macOS ARM64](https://github.com/desalvo/stratotensor/actions/runs/51606880373) passed at 85392b1. [Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396) was building at this checkpoint. Six credential checks and 100 benchmark tests passed locally. The added rule reproduced the password label at fe44ebf in the Chat test. No findings in the current 427 text files. Hosted verification of this change is pending.

The two test reports were individually reviewed. The historical Chat input was synthetic and the XDNA lookup was a Python function name. No detector exclusions or history changes. After confirming signed Early.80 availability, verify stream stop and reuse, then MoE parity on the physical CT. RC qualification remains open.

### ST-112 · Early.81 optional XDNA2 assistance

Add bounded MoE checkpoint diagnostics, FLM first-content and token-prefix probes, one live prefix retry, adaptive GPU-only chat and parallel extractive context selection. NPU performance is optional for RC.

[Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396), [signed DNF](https://github.com/desalvo/stratotensor/actions/runs/51616730616) and [public verification](https://github.com/desalvo/stratotensor/actions/runs/51618618607) passed. On 65839d3 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51611085664) passed and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51611085498) failed after runner cancellation. Locally passed 111 benchmark tests, 45 web tests, six credential tests, five native protocol records and strict C++ syntax with the pinned headers in both modes. Of 231 application tests, 228 passed and three could not start a Unix socket provider in this sandbox. Check the hosted Studio tests, packaged synthetic MoE run and signed repository for the new revision.

Early.80 on the CT matched 144 measured rows. All 20 streamed prefixes diverged and 16 snapshot attempts saved no state. See the [field suite](benchmarks-gfx1151.md#early81-field-suite). After signed publication, run --suite-moe on idle hardware. Review parity, restore reasons, time to first content, valid SSE pairs, source selection and answer facts. No Early.81 device or performance claim yet. Keep normal HIP, mandatory RC hardware, platform and security checks unchanged. The separate RAG experiment accepts supplied excerpts only and is CLI-only.

### ST-113 · Early.82 MoE recovery and source selection

Validate initial prefix agreement and subsequent divergence independently. Bound MoE snapshots by available host and cgroup memory up to 128 MiB. Require structured RAG selections, retain the HIP chat preference and keep NPU assistance optional.

Early.81 on ff1b83f passed [Rocky packaging](https://github.com/desalvo/stratotensor/actions/runs/51649002987), [DNF signing](https://github.com/desalvo/stratotensor/actions/runs/51658065185), [public installation](https://github.com/desalvo/stratotensor/actions/runs/51659497413), [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51649002905) and [macOS 26 ARM64 on retry](https://github.com/desalvo/stratotensor/actions/runs/51649003020/job/159704959123). The 7a12604 merge changed only publication files. Local Early.82 checks passed 115 benchmark, 100 Node, ten RAG and six credential tests. Both C++ modes passed strict syntax checks with the pinned headers. The worker loop passed a simulated protocol exercise. Hosted tests and signed packages for this change still require verification.

The Early.81 CT report matched 152 completed rows. All 16 snapshots exceeded 64 MiB. Context ranking fell back and one of four fact checks failed. Realignment stopped on analysis trial 2. Synthetic tests reproduce a validator fault consistent with that failure. After signed publication, run [--check-moe-recovery](benchmarks-gfx1151.md#early82-recovery) with matching packages. Check saved state, GPU parity, rankingValid and contextFacts independently. No performance gain or physical Early.82 validation claimed. RC still requires candidate-specific manual CI, physical platforms and remaining product criteria. NPU speed is tracked separately.

### ST-114–118 · Software checks after Early.82

Extend private document exports and approved web imports, add a read-only MCP client, verify cluster identity before ledger writes and expose warm benchmark comparability.

Early.82 source d8a3bf5 passed [Rocky](https://github.com/desalvo/stratotensor/actions/runs/51666654910), [signed DNF](https://github.com/desalvo/stratotensor/actions/runs/51675683687), [public install](https://github.com/desalvo/stratotensor/actions/runs/51677333195), [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51666654958), [macOS ARM64](https://github.com/desalvo/stratotensor/actions/runs/51666654894). The cd7407e merge changed only publication files. Rocky installed systemd build dependencies and ran the packaged MoE admission assertions. Signed installation passed. Close ST-100. Local development checks passed 107 Node and 116 benchmark tests. Of 234 Python application tests, 231 passed and three bundled worker cases require Unix sockets denied locally. The credential guard found zero fixed credentials. Hosted runs for this checkpoint are pending.

The Documents plugin now handles 12 formats. Reviewed URL imports cover five binary document types in Studio and two additional workbook formats in the operator CLI. Automatic chat lookup stays text-only. An isolated account exercised direct MCP quote retrieval and plugin denial. Check the packaged flow on x86_64 and ARM64, Chromium exports, the three-process etcd lab and cross-platform builds on the new revision. The previously signed Early.82 packages remain the reference for the ongoing CT benchmark.

Keep ST-113 open for physical MoE recovery. NPU throughput is informational. RC still needs the required platforms, multimodal execution, distributed training and recovery across independent hosts, release supply-chain checks and exact-candidate manual CI. No RC designation, deployment or new signed Early build.

IT · Esportazione privata in 12 formati, importazione esplicita di documenti web, client MCP in sola lettura, letture del registro su più nodi e confronto p95/p99 con verifica delle risposte. Il benchmark sul CT resta sulla Early.82. Il risultato della prima richiesta non dimostra lo stato della cache. Restano da verificare i dispositivi fisici e i requisiti della RC.

### ST-119–120 · Embedded search and Early.82 evidence

Embed optional SearXNG search for Google and Bing, distinguish provider failures, record Early.82 MoE parity and diagnose rejected NPU rankings. Fit both export guides. See [configuration](rpm/README.md#embedded-searxng) and [field results](docs/benchmarks-gfx1151.md#early82-field-results-on-strix-halo). The new local suites passed 32 chat web, 117 benchmark and 107 Node tests. The Rocky plugin build and live upstream behavior require separate verification.

ST-114–118 · Hosted verification

7efce0d passed [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51683601988), [native packages and OCI](https://github.com/desalvo/stratotensor/actions/runs/51683601897), [cluster](https://github.com/desalvo/stratotensor/actions/runs/51683601949), [comparisons](https://github.com/desalvo/stratotensor/actions/runs/51683601977). The [macOS ARM64 job](https://github.com/desalvo/stratotensor/actions/runs/51683601849) was queued at this checkpoint. The [manuals build](https://github.com/desalvo/stratotensor/actions/runs/51683601907) rejected a sparse final page. Both guides now fit seven pages. All six local PDFs passed the original layout check with prior screenshots. Hosted documentation needs a fresh build.

The worker tests unavailable in the local sandbox passed on Linux. Chromium exercised the managed exports. The fixed credential check and Gitleaks passed. Both x86_64 and ARM64 verified eight packages per format (DEB and RPM) plus OCI. Each exercised all 12 exports, byte-identical recovery and authorized MCP queries. The three-voter lab verified reading and backing up after leader loss, refused minority operations and restored the encrypted ledger. These are native preview artifacts. Early.82 is still the signed Studio channel build.

IT · Le prove dei worker sono riuscite su Linux. Confermati i pacchetti di anteprima per entrambe le architetture, il ripristino dei dodici formati e il recupero del registro con tre processi etcd su un host. La qualifica fisica su più macchine e le prove specifiche per la RC rimangono aperte. Stima invariata.

### ST-119 · Rocky runtime installation

Pin 35 Python dependencies for the embedded worker and provision CPython 3.12 before switching the disposable installation test offline. The plugin needs no listening service.

On 69b8e0b, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51685041255), native package preview and comparative tests passed. The PDF-only merge is 97a668a. The [first plugin build](https://github.com/desalvo/stratotensor/actions/runs/51685041275) produced the RPM but installation rejected the Python dependency. Recheck offline engine startup and both request paths. Apple runner pending.

IT · Il test isolato installa prima Python di sistema e disabilita la rete durante la verifica. Resta da controllare il plugin installato.

### ST-119 · Isolated worker readiness

Verify all 35 wheel digests, cross-check upstream requirements and terminate the one-shot engine after closing its response socket. Exercise both live worker readiness and offline dispatch in the RPM test.

On bc96a81, native package preview passed. The [EL10 test](https://github.com/desalvo/stratotensor/actions/runs/51685511318) installed the RPM and built and scored Google and Bing requests with simulated responses. The separate process readiness check failed. The bf9151f merge changed publications only. Local web tests passed 32 chat and eight import cases. Recheck the installed plugin and external provider availability separately.

IT · La verifica delle richieste simulate ha superato i controlli in processo. Ripetere la verifica del processo isolato prima di proporre il pacchetto.

### ST-119 · Early.83 embedded search delivery

Package optional SearXNG with the Studio RPM workflow. Check its payload before signing, deliver the DNF 1-4 filter with the plugin and verify local readiness and removal as part of channel testing.

On a8a4f3f the [EL10 plugin](https://github.com/desalvo/stratotensor/actions/runs/51685969038) passed isolated startup and offline Google and Bing dispatch. Bootstrap, native preview, documentation and macOS validation passed, the latter on retry. The f5ddc9a merge changed publications only. All 12 local DNF tests passed. Signed Early.83 publication and public installation await CI. Live search still needs verification on the deployment network. NPU throughput remains nonblocking. No RC designation.

IT · Il controllo del processo isolato è riuscito. Per Early.83 verificare firma e installazione pubblica, poi provare le ricerche dalla rete di destinazione. Aggiornare prima il pacchetto di configurazione DNF.

### ST-119 · Signed Early.83 available on Rocky Linux 10

The Early DNF channel now carries all ten signed EL10 x86_64 RPMs built from fa9cb49, including the optional embedded SearXNG worker. Upgrade stratotensor-release-early to 1-4 in its own transaction before updating Studio and installing the plugin. See the [installation steps](https://github.com/desalvo/stratotensor/blob/fa9cb49/rpm/README.md#embedded-searxng).

[Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51704754091), macOS ARM64 and the [RPM build](https://github.com/desalvo/stratotensor/actions/runs/51704753978) passed on fa9cb49. The bb38bd4 merge changed only PDF publications and metadata. [Signing](https://github.com/desalvo/stratotensor/actions/runs/51713887076) verified all ten packages and tested the Early.74 to .83 upgrade and rollback with database preservation. The [public Rocky 10 test](https://github.com/desalvo/stratotensor/actions/runs/51715243890/job/159868612293) rejected tampered inputs, installed Studio and SearXNG Early.83, checked plugin startup as stratostudio, removed the plugin and verified Studio. Google and Bing dispatch used offline fixtures. Verify live provider behavior from the target network. NPU throughput remains nonblocking. No CT changes or RC designation.

IT · Early.83 è disponibile sul canale firmato. Aggiornare prima la configurazione DNF alla 1-4, poi Studio e i plugin installati. Il plugin SearXNG è facoltativo e include il motore. Restano da verificare le risposte reali di Google e Bing dalla rete del CT.

### ST-119 · ST-121 · Early.84 accelerator paths and provider checks

Reduce GPU partial maxima with one 32-lane group per row, exchange ggml and FLM frames in bounded chunks and keep both NPU binding checks in one worker. Skip redundant cooperative runs for short live answers. Add opt-in admin checks for saved internal engines and report failed fallback attempts.

The Early.83 channel passed its public test. A deployed Google-only general search reported access denied while local readiness passed. Cause unknown. From 3174c3c, 34 web tests, 21 pipe tests, 55 XDNA tests, 27 Node tests and 560 CPU selection checks passed locally. Three fixture launches in the full Studio suite require Unix sockets denied here. Verify those in CI. See the [synthetic comparison](https://github.com/desalvo/stratotensor/blob/main/docs/benchmarks-gfx1151.md#early84-software-overhead--costi-software). Physical speed, output parity and real provider access remain unverified. NPU throughput is outside RC blockers. Early.84 signing awaits CI.

IT · Ottimizzati il calcolo dei massimi sulla GPU e lo scambio dati con GPU e NPU. Il test locale del plugin non verifica l’accesso a Google. Salvare i motori autorizzati e testarli separatamente. Le misure locali riguardano il software, la verifica fisica resta aperta.

### ST-119 · ST-121 · Early.84 signed channel verification

Early.84 is available through the signed DNF channel. The release includes the GPU reduction, bounded ggml and FLM transport, single-process Lemonade binding checks, short-answer bypass and separate Google and Bing tests. To test web access, save enabled engines in Plugin Manager and run each named test. Open-Meteo cannot substitute for general web search.

All six push workflows passed at 90f0765 including [Studio](https://github.com/desalvo/stratotensor/actions/runs/51719902855/job/159883798776) with all 51 bundled tests and browser smoke. The [EL10 test](https://github.com/desalvo/stratotensor/actions/runs/51719902853/job/159889837042) rejected a simulated NPU to CPU switch. The 54ec737 merge touched only publications. [Signing](https://github.com/desalvo/stratotensor/actions/runs/51726612808) verified ten Early.84 RPMs and the Early.75 upgrade and rollback. [Public installation](https://github.com/desalvo/stratotensor/actions/runs/51727949178/job/159909952644) verified the embedded worker as stratostudio, HIP payloads, Lemonade dependency and tamper rejection. The synthetic timing comparison measures software overhead only. Hardware parity and live provider responses remain open. No CT changes or RC designation.

IT · Versione firmata pubblicata e installata in prova su Rocky Linux 10. Prestazioni reali di GPU e NPU e risposte dei motori sulla rete di destinazione restano da misurare. La velocità NPU non blocca la RC.

### ST-122 · Early.84 results and targeted checks

Early.84 matched Early.82 across all 96 measured rows. Neither assisted policy beat GPU alone. ST-122 adds an optional adaptive retry check, direct selection for unambiguous context and separate local search filter diagnostics.

Local tests against dd3fd02 plus this change passed 59 XDNA, 21 pipe, 36 chat search, 8 knowledge web and 20 Node cases. Both new CLI options reached the account check in an isolated package layout. Push CI pending. No new package, tag or deployment.

Retain GPU routing. On a future authorized build compare --check-source with --check-assist and test --bench-moe --adaptive-realign. Verify actual Google and Bing responses on the deployment network. Per-process placement and RC criteria remain open.

IT · Confermata la parità su 96 righe. La GPU da sola rimane più veloce. Il nuovo controllo evita rilanci tardivi e distingue gli indici non validi dalle classificazioni omesse. Verificare i percorsi modificati sul prossimo pacchetto autorizzato e i motori di ricerca sulla rete di destinazione.

### ST-124 and ST-125 · Recovery and authenticated streaming

Renewable job leases, verified training checkpoint migration, constrained TCP tests and bounded MCP SSE are implemented. Early.84 remains the installed-channel baseline. No release or tag.

All four push workflows passed for 040aa02345caf2fb67426ebf5ce8f1be997c2839 including [macOS ARM64 attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51798619855/job/160150149092). The first macOS job was cancelled. The subsequent 0566747 merge changed PDF publications only. On the new changes, 56 Node and 172 Python tests passed locally. Compare the new push and cluster runs before qualifying the ledger.

Keep the 98/100 historical engineering estimate separate from release approval. Verify three independent hosts, physical accelerator coverage including Metal, large and distributed training, multimedia backends, mobile devices, signed stable delivery, supply-chain checks and manual Bootstrap and macOS RC jobs on a single candidate.

IT · Il secondo tentativo macOS su 040aa02 è riuscito. Il registro supporta rinnovo, pausa e migrazione con checkpoint verificati. Il client MCP legge JSON ed eventi SSE con limiti. Le prove locali non sostituiscono le verifiche fisiche, la distribuzione firmata e i controlli manuali sulla revisione candidata.

### ST-127 · Recovery evidence on ad6dad2

The [three-voter test](https://github.com/desalvo/stratotensor/actions/runs/51804206979/job/160154160997) on ad6dad2 passed leader loss, minority isolation, lease replacement, stale-owner rejection, checkpoint recovery and the systemd user timer. One client path at 1 Mbit/s and 40 ms per direction transferred 28,159 bytes upstream and 35,308 downstream in 2,034 ms for the full read, submit, claim and finish sequence. The deterministic CPU checkpoint matched 120 uninterrupted steps after a 60-step pause, encrypted archive, restore and reassignment. Managed MCP read the same three counts and source digests over JSON and SSE.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207152) · [Cluster fault recovery (success)](https://github.com/desalvo/stratotensor/actions/runs/51804206979) · [Comparative performance (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207202) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207134) · [macOS validation (queued at checkpoint)](https://github.com/desalvo/stratotensor/actions/runs/51804207162). The [first macOS job](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160154204019) was cancelled in queue. Check [attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) for its final outcome.

The five push workflows refer to source revision ad6dad2. A push does not invoke the manual RC gate. Keep the 98/100 historical engineering estimate separate from qualification.

IT · La prova ha usato tre processi etcd su un host. Il traffico mTLS limitato a 1 Mbit/s con ritardo di 40 ms per direzione ha richiesto 2,034 s per l’intera sequenza. Dopo migrazione e ripresa, lo stato al passo 120 coincide byte per byte con quello continuo. I tre valori e le impronte delle fonti MCP coincidono fra JSON e SSE. Restano necessari host indipendenti e verifiche manuali sulla stessa revisione candidata.

### ST-128 and ST-129 · Audio clips and captions

Studio now trims and measures private or local PCM recordings, imports and rebases captions, renders waveforms and stages a selected excerpt for an audio-capable chat. Browser playback and real-time WebM require end-to-end verification.

All five push workflows passed on ad6dad2, including [macOS 26 ARM64 attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) after a queue cancellation. The later documentation merge at 6598b55 is the base of this change. Local regression checks passed 67 Node and 172 Python tests. FFprobe read WAV, PNG, SRT and WebVTT from the local canvas harness. A one-second selection matched all 44,100 stereo frames. The local Chromium launcher lacks its browser binary. Check the new Bootstrap browser run separately.

Verify WebM audio and video tracks, cancellation and scoped provider consent in Chromium, then repeat on physical devices with an approved model. Keep the 98/100 historical implementation estimate separate from qualification. Remaining RC work includes accelerator coverage, independent cluster hosts, distributed training, signed stable delivery and the manual candidate gates. No package or tag change.

IT · Studio ritaglia WAV PCM locali o privati, misura i canali, importa e riallinea sottotitoli e prepara gli allegati alla chat. Le prove locali hanno verificato quattro formati e 44.100 campioni per canale. Restano da verificare riproduzione, WebM, consenso nella chat, dispositivi e modelli reali. Il secondo tentativo macOS è riuscito sulla precedente revisione ad6dad2.

### ST-130 · Studio media evidence on e501671

The [Chromium test](https://github.com/desalvo/stratotensor/actions/runs/51809162344/job/160169899385) on e501671 exercised local and private input, an SRT import, PCM selection, playback cancellation, WAV, PNG, WebVTT and SRT downloads, and a real-time WebM recording with VP8 and Opus track identifiers. The browser rejected an incompatible model, honored a dismissed confirmation and sent only the selected WAV after approval to a synthetic provider.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162344) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162353) · [macOS validation (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162342). The macOS workflow classified this as a Studio change. Both native ARM64 and rc-evidence were skipped. The prior [native job on ad6dad2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) succeeded.

The test checks the WebM header and codec identifiers. It does not evaluate synchronization or speech quality. Separate physical trials and a manual RC gate on one candidate remain necessary.

IT · Su e501671 Chromium ha verificato cinque percorsi di esportazione e il consenso all’invio del solo ritaglio. WebM è stato controllato tramite intestazione e identificativi delle tracce. Restano da misurare sincronizzazione e qualità su dispositivi e modelli reali. Per questo aggiornamento di Studio il flusso macOS ha eseguito soltanto la selezione delle prove.

### ST-131 and ST-132 · Synchronous CPU MoE training

The optional CPU MoE trainer now distributes causal windows across two to eight mutually authenticated workers with a per-step transfer ceiling. A single coordinator commits Adam updates and can resume on a different worker count. The compare command checks all model and optimizer tensors before held-out evaluation.

Local checks passed 16 MoE and six small Transformer tests. With five windows per step the process count changed from three to two after step six. At step 12 all 135 tensors matched serial execution byte for byte. Killing one worker left the last checkpoint usable and the incomplete step unapplied. Tests also rejected incorrect certificate pins, invalid receipts, a changed moment and an insufficient transfer budget.

A separate 334,848-parameter CPU run used accounts.md and recovery.md for 24 steps with four 96-byte windows per step. On docs/it/README.md and docs/architecture.md both paths scored 5.123211 bits per byte over 11,944 prediction targets. One local run measured 0.438 s serial and 0.783 s over three loopback workers, excluding startup. Application traffic totaled 203,082,184 bytes. This result is specific to one host and shows no speed advantage. The separate transfer regression passed 350 + 125 + 125 steps and six cached decoding comparisons.

Previous Studio source e501671 passed [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51809162344) and documentation. The macOS workflow classified that push as Studio only. Check the CI runs for this new source separately. The [feed-only] marker suppresses the automatic PDF and Pages publication for this cycle. No package publication, tag or CT change.

Still required are independent physical hosts and accelerators, realistic corpora and performance trials, remaining model and device coverage, signed stable delivery and the manual candidate gates. Preserve the historical 98/100 engineering estimate separately from release qualification.

IT · La CLI MoE distribuisce le finestre su CPU con TLS reciproco e limite di traffico. Passando da tre processi a due, tutti i 135 tensori hanno coinciso con l’esecuzione seriale. Dopo un guasto il passo incompleto non è stato applicato. Su un solo host la prova da 334.848 parametri ha dato 5,123211 bit per byte in entrambi i casi, con 203.082.184 byte di traffico. Il percorso seriale è risultato più veloce. Restano da qualificare macchine e acceleratori indipendenti.

### ST-134 · Six-layer replay and native checks on 2ea948d

The six-layer CPU trial reproduced the complete 3,643,392-parameter checkpoint after changing from three to two worker processes on one host. The 387 tensors and the NPZ SHA-256 matched a separate serial run. See the [replay commands](https://github.com/desalvo/stratotensor/blob/main/docs/moe.md#six-layer-replay--26-december-2026).

On 2ea948d, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51879789323) passed Linux x86-64, ARM64 and Windows builds. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51879789323/job/160396226005) reproduced 5.123211 bits per byte and 203,082,184 application bytes for the smaller 334,848-parameter trial. Training took 0.226 s serial and 0.294 s over loopback on that runner. [macOS 26 ARM64](https://github.com/desalvo/stratotensor/actions/runs/51879789325/job/160396271244) passed all 18 CTest and 12 Rust tests. [DEB, RPM and OCI previews](https://github.com/desalvo/stratotensor/actions/runs/51879789358) passed on x86-64 and ARM64. [PDF and Pages jobs](https://github.com/desalvo/stratotensor/actions/runs/51879789384) were deliberately skipped. The manual rc-evidence gate did not run.

The engineering estimate remains 98/100. Validate independent machines, real accelerator workloads, model and device coverage, signed distribution and manual gates for a single candidate before RC designation.

IT · La prova locale a sei strati ha riprodotto i 387 tensori e l’impronta dell’intero archivio dopo il cambio del numero di processi. Sul commit 2ea948d sono riusciti Bootstrap, macOS ARM64, le prove dei pacchetti e le immagini OCI. La CI ha confermato il risultato del modello più piccolo. Nessuna pubblicazione. Restano necessari i test su host fisici indipendenti e i controlli manuali sulla revisione candidata.

### ST-135 to ST-138 · Recovery, provenance and candidate checks

The CPU MoE recovery lab now supports a private Docker bridge and loopback. Native evidence can be rebuilt from a pinned Git archive. The preview verifier checks package contents against separate build records and ties the OCI software inventory to an image configuration. The manual CI checker validates both workflows for a single main commit.

54 local tests passed, including eight generated DEBs, tamper detection and simulated Actions responses. On x86-64, scalar, AVX2 and AVX-512 Q4 and five packed AVX2 formats had zero maximum absolute error on the fixed inputs. In a separate loopback trial the third worker stopped during step five. Two workers resumed from step four. All 135 tensors and the checkpoint digest matched serial training at step 12, with 5.306523 bits per byte over 11,944 prediction targets.

On 6a6a0f0, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51880536018) and the [macOS scope decision](https://github.com/desalvo/stratotensor/actions/runs/51880536068) completed successfully. The application-only scope skipped the native matrices on that commit. Check the [new runs](https://github.com/desalvo/stratotensor/actions) against the current SHA before recording their results. The [feed-only] marker suppresses PDF and Pages updates.

The 98/100 engineering estimate is separate from RC acceptance. A single host cannot qualify multi-host resilience. Physical accelerators, broader model and media trials, distribution signatures, and both manual CI checks require independent evidence. No tag or publication.

IT · Superati 54 test locali. Dopo la perdita di un processo al quinto passo, due processi hanno ripreso dal quarto e riprodotto tutti i 135 tensori e il digest del controllo seriale. Il laboratorio può isolare i nodi in quattro contenitori su un solo host. Le nuove verifiche coprono il contenuto dei pacchetti, la provenienza delle immagini, i calcoli nativi e la corrispondenza delle revisioni in CI. Le verifiche fisiche e le firme restano separate.

### ST-139 · Review and measure the exported recording

Studio now offers local playback of a WebM recording using a temporary Blob URL. The player pauses on a hidden tab and releases the preview on edit or close. The Chromium test decodes the exported Opus pulse, reads the moving playhead from VP8 video frames and requires less than 180 ms of offset. It stages a WAV excerpt from a private Library entry for explicit confirmation against a synthetic endpoint.

The local run passed 114 Node tests across Studio, control, MCP and cluster, plus 77 Python tests for accounts, web, retrieval, workspace and recovery. A one-second cut preserved both full-scale samples. The browser test requires Chrome in CI because the local launcher has no installed binary.

On 9007029, [three-member quorum recovery](https://github.com/desalvo/stratotensor/actions/runs/51884300559/job/160410746514) and [132 benchmark tests and native CPU kernels](https://github.com/desalvo/stratotensor/actions/runs/51884300508/job/160410747108) passed. The [existing Early repository check](https://github.com/desalvo/stratotensor/actions/runs/51884322577) passed. [Package previews](https://github.com/desalvo/stratotensor/actions/runs/51884300513), [Docker recovery](https://github.com/desalvo/stratotensor/actions/runs/51884300559), [baseline comparison](https://github.com/desalvo/stratotensor/actions/runs/51884300508) and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51884300524) have separate results. Review the latest Bootstrap matrix on the new commit. Push concurrency replaces a pending [earlier Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51884300576).

Keep ST-129 open for physical devices and actual audio inference. Keep ST-133 open for independent training hosts. The 98/100 historical engineering estimate remains separate from the mandatory manual CI, model, accelerator, licensing and signed delivery criteria. No publication.

IT · Studio consente di rivedere la registrazione WebM in locale. Il test confronta un impulso audio con il cursore del video e controlla che per inviare un estratto privato occorra confermare. Superati 114 test Node e 77 Python. Restano da verificare il comportamento sui dispositivi fisici e il risultato di modelli audio reali.

### ST-140 to ST-145 · Virtual RC matrix

The owner accepts virtual trials and disposable test signatures for the RC. Physical and production qualification remains mandatory for stable. The read-only --virtual-rc check requires 29 jobs on one SHA across eight workflows. No release, deployment or CT changes.

On d5cd3ee all 23 extended checks passed, including the three extracted kits, Rocky 10.3 and a real systemd user restart. The ARM64 comparison preserved token parity but neither free numeric answer passed strict scoring. Check the current commit independently. Local checks passed 18 CTest, 133 benchmark tests, 65 mapped technical controls and 36 wheel records. Three provider tests require Unix sockets denied locally. The focused Chromium trial recognized all four words and measured 35.2 ms WebM offset. Vulkan on llvmpipe matched 222 scalar values exactly.

[ci.yml](https://github.com/desalvo/stratotensor/actions/runs/51886986796) · [macos.yml](https://github.com/desalvo/stratotensor/actions/runs/51887377461) · [trial.yml](https://github.com/desalvo/stratotensor/actions/runs/51928018919) · [cluster.yml](https://github.com/desalvo/stratotensor/actions/runs/51887045977) · [package-preview.yml](https://github.com/desalvo/stratotensor/actions/runs/51887076449)

La RC ammette prove virtuali e firme di test. Le prove fisiche e produttive sono obbligatorie per la stabile. La revisione d5cd3ee ha superato i 23 controlli precedenti. Ripetere i controlli sulla nuova revisione con la matrice di 29 job. I risultati numerici del modello restano distinti dall’estrazione esatta. Nessuna pubblicazione o modifica al CT.

### ST-146 · Repeatable guest profiles and a read-only RC receipt

The four Linux guests use the same CPU and BLAS profile and check FP32 before training. Portable Studio verifies four direct readings, including two crossed controls. The Virtual RC receipt workflow can attest all 29 jobs on one main commit without changing that revision.

On a49e867 the Bootstrap push passed, including 51 provider tests, 128 Node tests, the speech consent check and 65 mapped technical controls. Qwen3 passed 5/5 native cases. Vulkan software and paravirtual Metal each matched 222/222 outputs. DEB, RPM and OCI passed on two architectures with disposable test signatures and APT/DNF verification. Docker matched 135 tensors and quorum passed. The guest coordinator exited on SIGSEGV after three listeners started. Its cause requires an instrumented replay. SmolLM2 matched decoder tokens but failed the four free numeric responses. See the run links for the snapshot at checkpoint time.

[Portable Studio trial (queued)](https://github.com/desalvo/stratotensor/actions/runs/51929736575) · [Comparative performance (in_progress)](https://github.com/desalvo/stratotensor/actions/runs/51929736526) · [Native package preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736527) · [macOS validation (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736534) · [Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736577) · [Repository signing preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736520) · [Native Qwen3 (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736525) · [Cluster fault recovery (failure)](https://github.com/desalvo/stratotensor/actions/runs/51929736604)

Le quattro VM condividono un profilo CPU e BLAS con verifica FP32 iniziale. Il trial controlla la lettura esatta su quattro combinazioni di ordine e valore. Su a49e867 restano quattro errori numerici di SmolLM2 in generazione libera. La ripresa Docker ha confermato 135 tensori, mentre il coordinatore nelle VM si è arrestato. La verifica della revisione corrente si legge su GitHub Actions. Restano esclusi tag, pubblicazione e modifiche al CT.

### ST-147 to ST-151 · RC2 inference and RC3 recovery

RC2 adds bounded native Qwen3 8B, 14B and 32B profiles, read-only operator GGUF sets, GPU Q5_K projections, reduced last-layer work and deadline-aware XDNA2 assistance. RC3 exercises repeated cancellation, peer failures, large-model admission, hosted SDK builds and real 8B and 14B CPU chat.

The first virtual RC passed 29/29 on d578bcc. The new cycle requires 33 jobs from eight workflows on one commit, including ordered Bootstrap and macOS checks. Verify the current receipt before reporting a pass. Physical device trials, larger weights, independent hosts, production review and distribution signatures remain open. No tags, publication, deployment or CT changes.

[First receipt · 29/29](https://github.com/desalvo/stratotensor/actions/runs/51937272582) · [Current candidate](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml)

RC2 estende il decoder nativo fino al profilo 32B, il catalogo locale e i percorsi GPU e NPU. RC3 verifica il recupero dopo interruzioni e guasti e aggiunge le compilazioni HIP e CUDA e le prove CPU con pesi 8B e 14B. I 29 controlli della prima RC sono riusciti su d578bcc. Per questo ciclo verificare tutti i 33 job sulla stessa revisione. Restano aperte le prove fisiche e produttive per la stabile.

### ST-152 and ST-153 · RC3 Linux mapped weights and CPU comparison

The optional Linux CPU path maps a private GGUF read-only. Rust sends checked matrix offsets and inline norms through a private pipe. A 64-position prefill window reuses each matrix before proceeding. The 34-job matrix now requires real Qwen3 32B chat, cancellation and reuse, plus an 8B comparison with resident weights. The additional CPU comparison installs only the verified Studio server RPM on a disposable Rocky 10 guest.

On e85e937, native 4B passed 5/5, grounded answers scored 2/3 plain and 3/3 with policy. The 8B and 14B CPU trials on real weights returned 4 and EOS after cancellation and matched serial generation. All three Portable trials, Bootstrap push, four-guest recovery and five GPU build targets passed. The separate CPU comparison failed during install because it included optional HIP packages. Repeat on this candidate. Only a fresh ordered 34/34 receipt qualifies its virtual RC checks. No publication or CT changes.

[Native Qwen3](https://github.com/desalvo/stratotensor/actions/runs/51944092214) · [Accelerator builds](https://github.com/desalvo/stratotensor/actions/runs/51944092150) · [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/51944092126) · [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51944092134) · [Cluster](https://github.com/desalvo/stratotensor/actions/runs/51944092132) · [CPU comparison failure](https://github.com/desalvo/stratotensor/actions/runs/51944977999)

RC3 permette di mappare i pesi in sola lettura su Linux. La verifica richiede ora una risposta reale del 32B dopo interruzione e il confronto tra memoria residente e file mappato su 8B. Su e85e937 sono riuscite le prove 8B e 14B, le compilazioni GPU e i tre trial. Il confronto CPU aggiuntivo ha tentato di installare anche i plugin HIP. La correzione seleziona il solo server verificato. Per la stabile restano le verifiche di produzione, le firme di distribuzione e le prove fisiche.
