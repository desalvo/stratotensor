# StratoTensor 0.1.0 — Development handoff

## ST-249 · Xcode 27 · 2027-01-02

Validate Xcode 27 and the macOS SDK on Apple Silicon before CMake, Rust, the Metal probe and the portable trial. Require both SDK checks in the RC evidence reader. This branch carries no DNF or Pages publication.

Prima delle prove CMake, Rust, Metal e Studio portatile su Apple Silicon si controllano Xcode 27 e SDK macOS 27. La verifica della RC richiede entrambi i controlli. Questo ramo non pubblica su DNF o Pages.

Updated 2027-01-02 · [desalvo/stratotensor](https://github.com/desalvo/stratotensor) · main · EUPL-1.2. Development snapshot. See [current status](../HANDOFF.md) for the latest implementation estimate and [acceptance criteria](rc-criteria.md) for release blockers. Dated entries below preserve their original estimates.

## ST-247 and ST-248 · RC21 Early.100 · 2027-01-02

[Signed source](https://github.com/desalvo/stratotensor/commit/3579e3cb4647560b12ffd379692047bbb620337f) · [34/34 checks](https://github.com/desalvo/stratotensor/actions/runs/53219587688) · [Installed kit](https://github.com/desalvo/stratotensor/actions/runs/53213798468) · [Signing and rollback](https://github.com/desalvo/stratotensor/actions/runs/53220146739/job/164808560943) · [Pages](https://github.com/desalvo/stratotensor/actions/runs/53220752400/job/164811234092) · [Public Rocky 10](https://github.com/desalvo/stratotensor/actions/runs/53221185347/job/164811951112) · [Retention](https://github.com/desalvo/stratotensor/actions/runs/53221185347/job/164813202897)

The [Early channel](https://desalvo.github.io/stratotensor/early-release/) serves RC21 build 100 from 3579e3c. Both signatures match the pinned key. All 48 RPM entries in the signed inventory match the primary index. The RPMs for builds 97 and 98 kept their digests. The compressed Pages artifact is 793,128,382 bytes. Studio passed all 51 provider tests in CI. The qualification covers the source linked above. ST-176 still requires measurements on physical hardware.

La RC21 firmata usa la configurazione Early 1-15. Seguire le [istruzioni di aggiornamento](https://github.com/desalvo/stratotensor/blob/3579e3cb4647560b12ffd379692047bbb620337f/packaging/fieldkit/LEGGIMI.md). Il [lettore dei risultati](https://github.com/desalvo/stratotensor/blob/main/benchmarks/rc21_report.py) verifica per impostazione predefinita la revisione pubblicata. Servono ancora i tre rapporti della macchina Strix Halo per valutare la parità delle risposte e i tempi di GPU e NPU. Il riuso della cronologia rimane sperimentale sui due profili misurati.

## ST-247 · RC21 CPU comparison · 1 January 2027

The [first comparison](https://github.com/desalvo/stratotensor/actions/runs/53213217831/job/164786642416) on [380886d](https://github.com/desalvo/stratotensor/commit/380886d6086005b1ad4a5f2bf2a5ab32972ae7be) rejected the last successful Studio reference, RC20 Early.98, before installation. This candidate checks one matching server and one SHA-256 entry. The local fixtures cover RC11 through RC21 boundaries, including RC20, unexpected versions, duplicate files and changed bytes. The new revision requires the complete qualification sequence.

La build 99 si è fermata prima della firma. Il confronto CPU usa l’ultimo RPM Studio verificato. Il controllo accetta la RC20 e la RC21 con il numero esatto della build ed esclude file ambigui o alterati. La qualifica sul nuovo commit è in attesa della CI.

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

## ST-202 to ST-207 · RC15 · 29 December 2026

[RC14 virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52407423173) · [Early signature](https://github.com/desalvo/stratotensor/actions/runs/52407676376) · [Public installation](https://github.com/desalvo/stratotensor/actions/runs/52410082585) · [Strix Halo data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc14-90.json)

RC14 build 90 on 15330af4816d13ec5ffc08609d6d6e7dd03653e8 passed the 34 checks and public installation. On Strix Halo all eight assisted outputs matched. The GPU received no proposals and all four context selections were invalid. Device counters recorded 4,528 completed XDNA commands during assisted calls and none during controls. Three trials lacked client attribution.

RC15 checks the current GPU prefix or one unique suffix of 3–12 tokens before verification. It stops stale work, reuses numeric latency estimates, classifies intent locally and asks FLM for earlier indices only. The diagnostic reports fixed rejection codes, two adaptive turns and separate device, client and performance evidence. ST-176 remains open. Require the current 34-job receipt, installed kit, Qwen comparison, signed Early archive and public verification. No tag, stable release or CT operations.

La RC14 ha mantenuto la parità delle risposte senza proposte utili. La RC15 verifica gli agganci alla generazione in corso, interrompe il lavoro scaduto, riusa i tempi recenti e convalida solo gli indici precedenti. Il kit distingue scarti, pertinenza, scelta adattiva e contatori del dispositivo e del processo. Misurare l’effetto reale su Strix Halo prima di raccomandare il profilo sperimentale.

```bash
sudo stratotensor-rc15-bench --diagnose > stratotensor-rc15.json
```

## ST-196 to ST-201 · RC14 · 28 December 2026

[RC13 virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52371895718) · [Early signature](https://github.com/desalvo/stratotensor/actions/runs/52371996400) · [Public installation](https://github.com/desalvo/stratotensor/actions/runs/52373652371) · [Strix Halo data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc13-89.json)

RC13 build 89 on 70099d82cbe451a9a5a43c3919c1bb1f442b3bf5 passed 34 virtual checks and public installation. Its three field trials lacked client attribution. Exact GPU outputs matched, with 12 of 28 proposals accepted and four valid one-turn context selections. Full verification took 5.464 s vs 2.750 s for 4B and 9.795 s vs 4.782 s for 35B.

RC14 uses the incremental target verifier in the adaptive profile. The GPU generates once, with bounded local proposals and possible prefix repair. Slow or unused proposals lead to temporary GPU-only turns. The resident FLM inspector checks placement every time. The short diagnostic brackets four assisted calls with controls on the same four-turn conversation. Check relevance and latency within this run. Separate global activity sampled during inference from process evidence. ST-176 remains open for measured latency, relevance and attribution. Require a fresh receipt, installed kit, Qwen CPU comparison, signed Early archive, Pages and public installation on this commit. No tag, stable release or CT operations.

La RC13 ha accettato 12 proposte su 28 a parità di risposta, ma la seconda generazione ha quasi raddoppiato i tempi. La RC14 verifica le proposte durante la generazione della GPU e sospende temporaneamente FLM quando il contributo è insufficiente. Il servizio residente ricontrolla il modello a ogni richiesta. La prova in quattro turni valuta la pertinenza e distingue i campioni globali dai contatori di processo. Mantenere aperta ST-176 per la verifica sul dispositivo. È autorizzata solo la pubblicazione firmata su Early.

```bash
sudo stratotensor-rc14-bench --diagnose > stratotensor-rc14.json
```

## ST-190 to ST-195 · RC13 · 28 December 2026

[RC12 virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52349342590) · [Early signature](https://github.com/desalvo/stratotensor/actions/runs/52349786258) · [Public installation](https://github.com/desalvo/stratotensor/actions/runs/52352743066) · [Strix Halo data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc12-88.json)

RC12 build 88 on bcfd9ce921a7c696ceac156857f61d34eae3620f passed 34 virtual checks and public installation. All seven hardware trials were inconclusive with zero failures. The connected service meter could not attribute 33 XDNA and 30 GPU device samples. All eight FLM requests were late with zero proposals. The first HTTP content took 2320.673 ms with Qwen3 4B and 1836.253 ms with Qwen4 35B.

RC13 records fixed DRM visibility and counter categories, requests short FLM completions without thinking, starts drafting during the GPU control and discards late results. A separate experimental profile classifies intent and selects earlier user turns in parallel for a local extractive summary. The GPU retains control of the answer. Both new profiles require explicit opt-in. The short diagnostic measures FLM start-up and compares both profiles against matching controls. Keep ST-176 open for measured latency, attribution and useful overlap. Require a fresh receipt, installed kit, Qwen CPU comparison, signed Early archive, Pages and public installation for this commit. No tag, stable release or CT operations.

La RC12 ha superato i 34 controlli virtuali e l’installazione pubblica. Le sette prove fisiche restano inconclusive. Le otto richieste FLM sono arrivate in ritardo, senza proposte. La RC13 distingue i problemi di accesso ai contatori DRM, accorcia le richieste FLM e anticipa la bozza durante la risposta di controllo della GPU. Un profilo sperimentale separato usa la NPU per classificare la richiesta e selezionare i messaggi per un riepilogo estrattivo locale. La prova breve confronta i profili con due controlli per modello e misura l’avvio di FLM. Per ST-176 misurare ancora latenza, attribuzione e lavoro utile sulla macchina fisica. È autorizzato solo il canale di prova firmato Early.

```bash
sudo stratotensor-rc13-bench --diagnose > stratotensor-rc13.json
```

## ST-185 to ST-189 · RC12 · 28 December 2026

[RC11 virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52289777579) · [Early signature](https://github.com/desalvo/stratotensor/actions/runs/52289866671) · [Public installation](https://github.com/desalvo/stratotensor/actions/runs/52291535073) · [Strix Halo data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc11-87.json)

Build 87 on 9a7007c68e9051f4f179f7c839a86323aaa63ac7 passed 34 virtual checks and signed DNF installation. Its physical campaign had eight passes, seven inconclusive trials and no failures. On Qwen4 35B Q4_K_M full HIP decoded 39.365 tokens/s and host expert caching with eight threads decoded 38.559. Outputs matched. Activity in 33 XDNA device windows did not establish process attribution. Neither draft case proposed a token. Keep ST-176 open.

RC12 instruments the service and GPU client separately, limits the live helper stream and prefers full HIP in automatic placement when the verified payload fits the effective budget. Explicit expert placement stays available. Require a new 34-job receipt, installed kit, Qwen CPU comparison, signed Early archive, Pages and public installation on this revision. After a controlled upgrade, compare the targeted diagnostic with the archived measurements. The owner authorized signed test publication only. No tag, stable release or CT operations.

La RC11 ha superato la verifica pubblica su Rocky 10. Sulla macchina fisica otto prove sono riuscite e sette restano inconclusive. Le 33 finestre con comandi XDNA non dimostrano l’attribuzione al servizio. Il profilo con tutti i 41 strati sulla GPU ha mantenuto la parità delle risposte. La RC12 aggiunge la telemetria di servizio e di processo, il confronto con proposte FLM brevi e la preferenza HIP completa in modalità automatica. Per ST-176 acquisire ancora la prova mirata dopo l’aggiornamento autorizzato dell’ambiente.

```bash
sudo stratotensor-rc12-bench --accelerators-only > stratotensor-rc12.json
```

## ST-184 · RC11 installed GGML checks

[Build 86](https://github.com/desalvo/stratotensor/actions/runs/52270304777/job/161660900280) · Verify propagation of the NPU inspection cancellation event, no tokens or answer on early cancellation, and recovery on the next request. Log both worker checks separately on Rocky.

Build 86 passed the Rocky host checks and installed CPU benchmark. The synthetic NPU fixture rejected the cancellation keyword. The macOS trial runner was cancelled. No signing took place. Reproduced the fixture failure with the actual kit binary on CPU and verified the corrected dense and hybrid MoE tests. Repeat the full qualification on main. [Installed kit](https://github.com/desalvo/stratotensor/actions/runs/52270304797) · [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/52270304756).

Riprodotto il problema del simulatore NPU con il binario del kit 86 su CPU. Verificati annullamento, ripresa della chat e parità delle risposte con pesi sintetici, inclusa la variante MoE. Resta necessaria la verifica del canale DNF pubblico sulla nuova revisione. Nessun test fisico nel CT.

## ST-183 · RC11 Rocky host compilation

[Build 85](https://github.com/desalvo/stratotensor/actions/runs/52265705381/job/161641049286) · Align the Rocky 10 quantization and KV tests with the AVX2 no-FMA host workers. Run the same flags under x86-64-v3 before requesting the ordered workflows. Select the Qwen comparison on every virtual candidate.

Studio build 85 stopped before signing on a GCC 14 target mismatch. Reproduced locally with x86-64-v3, then verified 238336 values, 65536 binary16 conversions, 11 GGML formats and KV parity after the fix. Require fresh CI, signed staging and public DNF verification on the corrected commit. Previous [Qwen trials](https://github.com/desalvo/stratotensor/actions/runs/52265705348) and [CPU comparison](https://github.com/desalvo/stratotensor/actions/runs/52265705481) passed on 02b5003. The last fully verified virtual baseline is 665b7f9.

Su Rocky 10.3 GCC 14 ha rifiutato il test di quantizzazione durante la build 85. La prova ora usa le stesse opzioni dei worker AVX2 e del test KV. Verificare nuovamente tutti i risultati sulla revisione corretta, inclusi firma, indice pubblico e installazione. Resta autorizzato solo il canale DNF di collaudo, senza modifiche al CT.

## ST-180 to ST-182 · Signed RC11 on Early

RC11 uses the signed stratotensor-early EL10 channel for Studio, HIP and CUDA plugins, XDNA via Lemonade, embedded search and the separate JSON benchmark command. Release package 1-5 extends the allowlist. All eleven payloads share the Studio build number.

[Previous virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52219823927) · [Baseline test RPM](https://github.com/desalvo/stratotensor/actions/runs/52214319687). Baseline 665b7f9 passed 34/34 and the separate installed RPM test. Locally passed 17 DNF checks, 13 receipt tests, 25 fieldkit and 9 Qwen download tests. Require fresh CI on this commit, protected signing, Rocky upgrade and rollback, Pages and public DNF verification. Only the test channel is authorized. No new tag, stable publication or CT operation.

Use the workflow runs on the exact commit as the live record. Require a successful Early DNF archive, Pages index comparison and public installation. Check the two COMMIT files and the SHA-256 manifest before using the benchmark report. A failed stage leaves publication unconfirmed. Keep ST-176 open for physical measurements.

Per la RC11 è autorizzata la sola pubblicazione DNF di collaudo sul canale Early. Verificare che gli undici RPM corrispondano alla stessa build e che la configurazione 1-5 permetta l’installazione del kit. Controllare le firme, l’indice pubblico e l’esito di `sudo stratotensor-rc11-bench > stratotensor-rc11.json`. Il codice 2 indica risultati parziali. Nessun nuovo tag, rilascio stabile o intervento sul CT.

## ST-177 to ST-179 · RC11 installable benchmark kit

The RC11 EL10 test RPM adds one unprivileged benchmark command with JSON results for CPU, HIP, XDNA2, mixed projections, independent jobs and verified single-answer drafts. It keeps existing services, model selection and configuration intact.

[Previous virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52142461816). The preceding RC11 source passed 34/34. Local checks covered 197 benchmark tests and 135 Node tests. Recheck three private socket tests on hosted Linux. Require a fresh virtual receipt, the installed RPM trial and the separate Qwen CPU comparison on this exact revision. No tag, release, feed, deployment or CT change.

Use packaging/fieldkit/README.md or LEGGIMI.md. After installation in an authorized lab run `sudo stratotensor-rc11-bench > stratotensor-rc11.json`. Inspect the commit and each row. ST-176 remains open until the target hardware has produced matched measurements.

Il pacchetto di collaudo RC11 è separato da Studio. L’unico comando misura CPU, GPU, NPU, cooperazione e richieste indipendenti. Il codice 2 indica un rapporto parziale. Per ST-176 servono ancora misure fisiche con gli stessi pesi. Ripetere i controlli virtuali e il collaudo RPM sulla revisione esatta. Nessuna pubblicazione o modifica al CT.

## ST-170 to ST-176 · RC9, RC10 and RC11

RC9 allows exact HIP and CUDA projections to overlap with bounded CPU work. RC10 shortens divergent XDNA probes, checks split GGUF geometry and separates llama.cpp prompt and decode threads. RC11 measures native CPU scaling and compares device profiles with matched controls.

[Previous virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52073270413). RC8 passed 34/34 on a2f1904. Local checks cover mixed scheduling, recovery and numeric parity, the NPU stream, large-model metadata and comparison logic. Require a fresh 34-job receipt on this commit, check hosted Unix socket tests and review the separate Qwen CPU comparison. No tag, publication, deployment or CT change.

Use the native and GGUF trial commands on isolated machines. Keep extra CPU work off unless the same model, host and placement benefit. Confirm physical placement, throughput, power and recovery on real hardware. Large 70B and 120B deployments, external review, independent hosts, live media and production signing still require evidence.

La RC9 consente di affidare alla CPU proiezioni indipendenti mentre lavora la GPU. La RC10 riduce i tentativi FLM inutili e verifica i metadati dei GGUF divisi in parti. La RC11 confronta i profili CPU con controlli ripetuti. Tenere disattivate le opzioni aggiuntive in assenza di un vantaggio misurato. Ripetere i 34 controlli sulla stessa revisione. Restano aperte la qualifica fisica e di produzione e le prove reali 70B e 120B. Nessuna pubblicazione o modifica al CT.

## ST-169 · RC8 · Keep SIMD spill in the host compiler

Compile the HIP/CUDA spill routine in the host translation unit and bind it when constructing a CPU matrix. Keep one-pass 256-position mapped prefill and adaptive XDNA verification. Record the elapsed time of the warm 4B long API call per KV format.

[CUDA log](https://github.com/desalvo/stratotensor/actions/runs/52068387925/job/160997251896) · [Studio tests](https://github.com/desalvo/stratotensor/actions/runs/52068387897/job/160997251867). On a584fab the HIP SDK build and all 51 hosted provider tests passed. CUDA 13.1 failed to compile AVX2 intrinsics. Local host compilation, the two-unit callback probe, 11 quantization formats and six GGUF comparison tests passed after the fix. Rebuild all five device targets and verify 34 fresh jobs on the corrected commit. No physical or production claim.

Il compilatore C++ del sistema prepara il percorso SIMD dei pesi rimasti sulla CPU. La prova GGUF registra separatamente il tempo della richiesta lunga per ciascun formato KV. Ripetere la verifica virtuale su questa revisione. Restano aperte le prove fisiche e di produzione.

## ST-161 to ST-168 · RC6, RC7 and RC8

RC6 groups mixed HIP/CUDA projections and limits XDNA retries. RC7 fits GGUF context within explicit bounds, checks shard identity and expands mapped Qwen3 prefill to 256 positions. RC8 requires exact bilingual follow-ups and checks the long cache comparison, cited numbers and CPU checkpoint recovery.

[Previous virtual receipt](https://github.com/desalvo/stratotensor/actions/runs/52038045570). The RC4 and RC5 receipt on ee0c54e verified 34/34. Local checks for RC6 through RC8 passed 157 benchmark and 135 Node tests, the packed CPU and spill fixtures, 22 large-model tests and 7 training tests. The sandbox denied three private socket tests, also on the baseline. Verify these on hosted Linux and require a new 34-job receipt on the exact candidate. Keep the CPU comparison separate. No tag, publication, deployment or CT change.

Use the per-device procedures for physical qualification. The 70B and 120B tests use simulated budgets. Confirm real model answers, placement, pressure recovery, power and latency on an authorized host. Independent machines, live media, external review and production signing remain open.

La RC6 riduce le copie e le proiezioni separate e limita i tentativi NPU. La RC7 dimensiona il contesto GGUF e legge fino a 256 posizioni insieme con pesi mappati. La RC8 verifica risposte bilingui, citazioni numeriche, contesti lunghi e ripresa dell’addestramento. Ripetere i 34 controlli sul commit finale. Le prove 70B e 120B misurano il dimensionamento simulato. Restano da verificare pesi e dispositivi reali, host indipendenti e requisiti di produzione. Nessuna pubblicazione o modifica al CT.

## ST-160 · RC5 matched HIP controls and long-context validation

Match the HIP field trial projection counts without changing Studio defaults. Exercise a measured prompt beyond 4096 tokens with both 4B CPU cache profiles. Record focused full statements and a separate one-example format trial. Allow longer generation socket waits only for the offline local GGUF harness.

On 6885485 the 4B short check passed with F16 and Q8_0. Portable ARM64 reproduced 4/4 correct complete statements with focused evidence and 0/4 strict numeric answers. All 148 local benchmark tests, 16 HIP field and 16 large model tests passed on the updated sources. The final candidate requires its own CI receipt. Physical and production work is outstanding. No CT or publication.

Prove HIP con lo stesso numero di proiezioni, richieste oltre 4096 token e verifica separata del formato su ARM64. Il confronto offline per modelli locali ammette attese più lunghe. La qualifica virtuale va ripetuta sul commit finale. Restano aperte le verifiche fisiche e produttive.

## ST-159 · RC5 worker limits and repeatable local GGUF comparisons

An additional host check on 6885485 exposed a nine-thread assumption in the worker smoke test. Use the actual packed row-team limit and preserve rejection above it. The offline local GGUF harness checks repeated English and Italian replies across serially loaded CPU and accelerator profiles. Only its fixtures have run for operator models.

On 6885485 the disposable signing preview and Linux x86-64 Portable trial passed. Other CI was still running. On the follow-up build the CLI worker passed with nine threads. Local synthetic AVX2 stress compared 2048 pairs of prompts of lengths 1 to 125 with exact generated tokens and identical next logits. Require a fresh 34-job receipt on the final main commit. No production authorization.

La prova del decoder usa il limite effettivo di thread. Le 2048 coppie sintetiche hanno dato risultati identici. La prova locale con pesi GGUF richiede ancora modelli e hardware reali. Nessuna pubblicazione o modifica al CT.

## ST-154 to ST-158 · RC4 performance and RC5 stability

[RC3 receipt on 22da893](https://github.com/desalvo/stratotensor/actions/runs/51950231797) verified all 34 virtual jobs. RC4 and RC5 share a new candidate. Recheck all 34 on its exact main revision, including the two ordered manual runs. The separate CPU comparison also exercises F16 and Q8_0 on the packaged llama.cpp server. No tag, deployment, distribution signing, publication or CT changes.

RC4 releases redundant HIP/CUDA host buffers after upload, groups partial offload, expands K-quant AVX2 prefill and bounds the XDNA2 helper by the GPU answer. RC5 adds Stop during cold load and helper I/O, checks full GPU placement, compares bilingual follow-ups with real 8B–32B profiles, and verifies batches of up to 16 literal numeric fields. Review [native](native-dense.md), [GPU](gpu-stability.md), [XDNA2](xdna-stability.md), [GGUF](large-models.md) and [retrieval](rag.md) for reproduction. Physical calibration, 70B and 120B inference, independent hosts and production checks remain open.

La RC4 ottimizza le proiezioni e l’uso della memoria, la RC5 verifica annullamento, collocazione dei pesi e risposte su più turni. La prova virtuale va ripetuta sul nuovo commit. La qualifica stabile richiede ancora dispositivi fisici, host indipendenti, revisione e firme di produzione.

## Instructions to the next developer or chat
Read this file, README.md, docs/ROADMAP.md, docs/rc-criteria.md, docs/architecture.md, docs/adr/0001-language-and-kernel-strategy.md, docs/accelerators.md, docs/raspberry-pi.md, docs/native-abi.md, docs/model-optimization.md, docs/multimodal-studio.md, docs/plugins-and-updates.md, docs/SECURITY.md and compliance/. Inspect current main and GitHub Actions before editing; do not assume CI passed. User authorized direct commits and CI creation on main; use compact one-line English commit messages, avoid release tags until the RC gates actually pass. Update docs/HANDOFF.md each development cycle with implemented scope, unresolved issues, test evidence, commit references and next steps. Keep README in English, manuals IT/EN. No credentials, signing keys, personal data or model weights in source archives. User may transfer the entire repository snapshot to another chat/account; this file plus sources is the portable context. A GitHub source ZIP contains tracked files, not Git history; to preserve history use a Git bundle. CI creates a source ZIP + COMMIT + SHA256SUMS after the bootstrap gate, retained 10 days. No background work is assumed.

## Product scope and non-negotiable requirements
Hardware-aware inference, RAG, training and optimization with measurable performance improvement over Ollama, llama.cpp and vLLM; AMD Ryzen AI Max+ 395 / Radeon 8060S gfx1151 and UMA are primary. User's physical test system Rocky Linux 10.2, ROCm 7.2.4 (revalidate actual installed versions before benchmarking). NVIDIA, Intel, Apple Silicon, mobile NPUs, XDNA2, Raspberry Pi 5/CM5 and successors, ARM64, other reviewed accelerators. C++20/23 native compute with safe Rust control plane, stable C ABI, device-specific kernels chosen by measured performance, optional toolchains only after license review. Linux RedHat/Debian, Windows, macOS Apple Silicon, bare metal, Docker/Podman, LXC/Proxmox, Kubernetes, native iOS/Android remote/local/hybrid. All first-party software EUPL; optional proprietary platform SDK interfaces clearly separated from fully open distribution; review transitive dependencies, firmware, models, data and benchmark restrictions. AgID secure SSDLC traceability, GDPR, RBAC, audit, reproducibility, signed artifacts, SBOM, no default telemetry. No unmeasured speedup claims.

User requested all workload features as independently versioned, dynamically installable/removable/updateable optional plugins, including the server GUI. Core headless server and CLI must fully manage the system without GUI. Independent stable and early-release channels for app and components, GitHub release assets, signed native updates, rollback, migration, health checks and explicit policies. GUI modern bright design, light/dark, collapsible menu, responsive desktop/mobile, original licensed photographic and illustrative assets, model sources dropdown HF/ModelScope/Ollama/local/private OCI/PackSphere/S3/Ceph/HTTPS, search/download/import/admin and per-model parameters. Chat like ChatGPT, model selection/automatic routing, image/video/audio generation and editing/analysis when capable, real editable PDF/Office/ODF and common text/media formats, RAG via uploaded documents and web URLs with source citations and refresh, agents and MCP client/server incl authenticated remote connections. Quantization, adaptive precision, pruning/distillation, model derivation and response profiles for appropriate helpfulness on legitimate sensitive topics. Training from scratch foundation models, continued pretraining, full fine-tuning and LoRA/QLoRA, tokenizer/dataset, distributed training and resumable checkpoints. Separate model behavior from security policy. No actual large training on limited hardware implied.

## Implemented code (verify before claiming functional)
- C++ scalar INT4 Q4 matrix, SIMD AVX2/AVX512/NEON candidates, packed full blocks, exact cosine index, CPU/Linux sysfs device inventory, measured-cost scheduler and memory reservations, GQA online softmax, RMSNorm, bounded FP32 single-layer KV cache, RoPE/SwiGLU/greedy selection, internal 2/3/4/5/6/8-bit tensor quantizer and error benchmark. No complete LLM or real GPU/NPU execution.
- C ABI v1 static lib and Rust FFI wrapper; dependency-free Rust GGUF v3 inspector, supported tensor span validation and bounded reads. No tokenizer, full architecture loader, mmap or SafeTensors validation yet.
- Comparative CI: synthetic kernel/quant reports and mock streaming tests, real CPU Ollama/llama.cpp hosted job on [full-ci] or manual dispatch, pinned SmolLM2-135M GGUF, vLLM adapter and pre-provisioned physical runners; all reports exploratory, no StratoTensor LLM comparison. Previous real comparative run 49835847827 succeeded; later 49841788832 comparative workflow succeeded (ordinary, not proof of full comparison). Full latest CI status pending/unverified; multiple intermediate runs canceled by concurrency.
- Studio responsive static preview (apps/web + apps/shared), HF public search and revision-pinned browser download links, metadata-only local catalog, external ModelScope/Ollama catalog links, local settings, optimization estimates, response-style drafts, training drafts including random-init scratch architecture/parameter/token targets. Chat task/output/attachment metadata, lexical session text retrieval, document/URL references only, manual TXT/MD/HTML/JSON exports. No live inference, media synthesis, Office/PDF generation, PDF/Office/URL ingestion, real model installation, native apps or photographic assets.
- MCP legacy 2025-11-25 stdio preview (read-only capability, caller-supplied lexical search and text export tools). New loopback HTTP JSON response transport with bearer token, session/Host/Origin checks and bounded requests; remote via trusted TLS reverse proxy, no modern negotiation/OAuth/production scopes or runtime integration. Shared libraries extracted from GUI so MCP runs headless.
- New apps/control CLI preview: signed Ed25519 self-contained Node worker bundle verification, ID/channel/ABI/version/sequence/expiry/digest/size checks; atomic local replacement with a lock, explicit execution in a child process (NOT an OS sandbox); GitHub release asset fetch with redirect allowlist. One-shot per-plugin update policy and opt-in user systemd timer. No production trust roots, no published signed plugins or actual app self-update; no native plugin ABI loader/dependency resolution/disable/uninstall/rollback system yet. Existing features not all migrated to bundles. Node transitional, minimal production core should be native and GUI optional.
- CI tests include core/sanitizers, C ABI/Rust FFI, GGUF, Studio/workflow/artifact/MCP/control protocol tests. New component tests configured but final CI not verified. Handoff archive job configured, not yet confirmed successful. No release/tag published.

## Reproduce / verify
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
./build/strato-kernel-bench
./build/strato-quant-bench
cargo test --manifest-path rust/strato-model/Cargo.toml --locked --offline
STRATO_LIB_DIR="$PWD/build" cargo test --manifest-path rust/strato-native/Cargo.toml --locked --offline
python3 -m unittest discover -s benchmarks -p 'test_*.py' -v
node --check apps/web/app.mjs
node --test apps/web/*.test.mjs apps/mcp/*.test.mjs apps/control/*.test.mjs
node apps/control/cli.mjs info
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Open http://127.0.0.1:8765/web/. Node 22+, CMake 3.20+, Rust 1.85+ and C/C++20 compilers. Use Windows build/Release for multi-config binaries. See docs/plugins-and-updates.md and docs/multimodal-studio.md for preview operations and limitations. Do not expose the development HTTP/static servers publicly.

## Next implementation block (priority)
1. Verify newest CI, fix regressions before adding features. In particular run all new JS tests and check real CPU full-ci comparator still works. Keep test outcomes attached to precise commits. 
2. Move actual workloads to installable components, implement Rust headless server/API and CLI parity, native ABI and worker registry with manifest/dependency resolution, capabilities, disable/uninstall, job drain, health checks, isolation, trust persistence and rollback. Package GUI separately. Establish actual signed early/stable release feeds and TUF-compatible application/plugin update path, platform packages and independent component CI. Do not publish unverified release binaries.
3. Prioritize actual model execution: validated weights, tokenizer, native Transformer layer and tiny end-to-end inference, CPU numerical parity, HIP gfx1151 and Vulkan kernels, real-device tests. Maintain comparator reports and model license checks.
4. Secure model downloader, artifact rendering and ingestion plugins; persistent RAG and citation correctness. Full multimodal execution and agent/MCP authorization. 
5. Real scratch pretraining on tiny Transformer in CI, checkpoint/resume and evaluation, LoRA/QLoRA, distributed training. Hardware benchmarks; no claim based on synthetic scheduling.
6. Native desktop/mobile clients, photo assets, packaging, security/AgID gates, RC criteria. Preserve source, docs and handoff in each snapshot.

## Cluster and backup scope (2026-12-16)
Clustered mode must provide one global GUI/API from any healthy member with quorum reachable, explicit enrollment, network-aware inference/training/RAG/MCP, low-bandwidth task locality and coarse-grained strategies, no silent approximate training, export of configuration and state on-demand/scheduled with consistent encrypted restore, retention and optional content blobs. See docs/cluster.md. Initial pure planner apps/cluster/planner.mjs and tests added to CI; no actual network execution or consensus implemented. Branding request: logo and photographic A4 manual cover require user approval before adoption. Keep documentation synchronized each cycle, handoff both in GitHub and Library, maximum ten commit-pinned source snapshots in the dedicated Library folder; retain current standalone HANDOFF separately. Do not remove unrelated files. Latest tests pending, no RC.

## Encrypted metadata export preview
Added apps/cluster/snapshot.mjs, snapshot.test.mjs and export-cli.mjs: AES-256-GCM envelope, caller-supplied metadata, best-effort secret-field removal, authenticated inspection, atomic output. No live state collector, scheduled service, actual cluster consistency, full data backup or restore. See docs/cluster.md. Next: node enrollment, consensus and job leases, real state collector, scheduler/restore, then real WAN qualification. Branding proposals require approval; Library source snapshot retention max 10.


## Approved Studio identity and documentation layout
Concept B and the neon cyan/violet GUI concept are approved. Shared web/desktop/server frontend now has a responsive dashboard, local preference screens for Cluster/Plugins/Updates, real local counts and honest offline telemetry. No backend integration is implied. docs/HANDOFF.md, docs/ROADMAP.md and docs/SECURITY.md are the canonical files; README remains at root. Keep screenshots from actual running Studio in docs/gui, regenerate at GUI changes, manuals IT/EN. Library handoff and max ten commit-pinned source snapshots remain mandatory. Vector mark adapted from approved concept; photographic cover and platform artwork must be packaged separately. New GUI CI evidence pending.

## Distribution and multi-accelerator update (2026-12-16)
GitHub Pages source confirmed by administrator: GitHub Actions. CMake preview components core/server/studio/mcp, RPM/DEB amd64/arm64 build workflow, prerelease version sequence, non-root OCI CLI image smoke recipe, APT/DNF early-release staging/signing script and Proxmox rootfs design added. See docs/distribution.md. No published packages, signed feeds, GHCR image or Proxmox template yet; stable disabled until RC gates, production workflow and trust roots pending. Ubuntu-built RPMs are not qualified on EL10. Native scheduler now supports atomic group reservations of distinct accelerators accounting for shared UMA; simulated multi-GPU and NPU tests included; actual GPU kernels and collectives remain pending. GUI initial approved-theme dashboard and canonical docs relocation completed. New package CI is not yet verified. Next: verify package CI, implement real backend/headless server, native Rocky 10 and Debian qualification, signed publication with protected environment, OCI multiarch and real Proxmox rootfs, update Library handoff/source snapshots. Do not assume signed feeds are live.

## Headless service and repository qualification (2026-12-16)
Native package preview run 49858934919 succeeded for RPM and DEB on x86-64/ARM64 and OCI smoke; these are unsigned preview artifacts, not EL10-qualified packages. Bootstrap run 49859003359 failed at the gate because macOS model-parser was cancelled, while all other jobs succeeded. Added read-only localhost control service apps/control/server.mjs, optional allowlisted Studio hosting, actual device inventory via fixed strato-devices executable, strato server status and opt-in hardened systemd unit. Studio reads status/inventory; no real inference/training or cluster control yet. Added tests for route isolation and disposable-key RPM/APT signing workflow; new runs pending. APT metadata expires after seven days. Production signing/Pages/GHCR publication and Proxmox template still pending; no secrets required yet. Next priority: verify these CI runs, fix failures, build native EL10 and Debian packages and actual LXC template, complete signed release pipeline, then native end-to-end inference. Keep docs/HANDOFF.md synchronized with Library and retain <=10 committed source snapshots. No RC yet.

## Native decoder and GGUF numerical scan (2026-12-16)
Repository signing preview run 49866835218 passed with disposable test key; Native package preview run 49866827563 passed four RPM/DEB builds and OCI smoke. Prior bootstrap 49866990720: all observed jobs passed except macOS native build still queued at last check. Added complete dense FP32 token-ID decoder reference (include/strato/decoder.hpp), multi-layer GQA/RoPE/RMSNorm/SwiGLU, per-layer KV caches, bounded persistent payload, prefill and greedy/EOS generation. Synthetic two-layer fixture tests all logits against independently calculated float64 NumPy golden values, repeatability and invalid inputs. Added safe Rust GGUF scalar numerical decoding F32/F16/BF16/Q4_0/Q8_0/Q4_K/Q6_K and per-tensor combined raw/output budget; --validate-weights scans supported tensors, full hosted CPU CI now scans pinned SmolLM2 before baseline comparisons. No actual pretrained model generation, tokenizer, full architecture loader or GPU kernels yet. See docs/decoder.md. New CI pending; no performance claim or RC. Next: verify numerical and comparative tests, map real GGUF architecture metadata and tensors to decoder and implement tokenizer, then real inference parity and native accelerators; continue native EL10/LXC and signed distribution qualification. Keep Library handoff synchronized; full source ZIP download remains blocked by container DNS, do not claim a complete archive. Estimated implementation 27%.

## GGUF-to-decoder bridge and documentation drafts (2026-12-16)
Prior bootstrap 49868432394: Linux x86-64/ARM64 native build, sanitizer, Rust FFI, Linux/Windows model parser and Studio were successful; macOS jobs queued and Windows native build in progress at last inspection. Prior full comparative run 49868432369 had no jobs visible at that check. Added bounded Llama architecture metadata, exact shape/type/tensor-set validation, optional tied output, interleaved GGUF RoPE, Rust strato-export-decoder and native strato-decode CLI. Versioned temporary FP32 stream; 1 GiB persistent payload limit and 512 MiB per tensor decode budget. New CI synthetic end-to-end bridge test (tests/decoder_bridge.py) and real pinned SmolLM2 token-ID smoke before CPU baselines. No text tokenizer/chat templates, EOS metadata, validated real-model parity or production acceleration yet. New tests pending; do not claim first real inference succeeded until logs verify. Documentation drafts in docs/manuals/{en,it}: user guide, admin guide and brochure; index and editorial rules in docs/manuals/README.md. Actual screenshots, photographic cover, PDF/HTML/Office rendering and native mobile guides pending. Update both languages and actual screenshot evidence at each change. Next: qualify model bridge, fix metadata/architecture issues, implement tokenizer and parity tests, then direct quantized/GPU path; EL10/LXC and signed release pipeline remain open. Estimated implementation 28%, not qualification. Sync canonical Handoff to Library and preserve max 10 full committed snapshots; container DNS previously prevented ZIP retrieval.

## Restricted text inference and screenshot automation (2026-12-16)
Bootstrap run 49869687189 passed every Linux/Windows/macOS build and model-parser job, sanitizer, Rust FFI with synthetic GGUF decoder bridge, Studio, bootstrap gate and Handoff archive job. Full comparative run 49869686989 had no visible jobs at inspection; real-model results remain unverified. Added bounded GGUF tokenizer metadata parser, dependency-free GPT-2/SmolLM byte-level BPE reference with separate digit splitting, ASCII-only prompt validation, tokenizer CLI (stdin encode/decode and EOS/BOS info), explicit decoder EOS option and tools/reference_text.py connecting the offline GGUF export, tokenizer and native decoder. Synthetic bridge now tests text input and output (A -> AAA); full hosted comparison attempts SmolLM2 text generation and compares six ASCII tokenizer cases with pinned llama.cpp. New tests are configured, not yet verified. No Unicode pretokenization, arbitrary chat templates, real-model numerical parity, direct packed execution, or GPU backend yet. Added tools/capture-studio.sh and Documentation preview CI to capture actual desktop/narrow Overview screenshots with commit/browser/context metadata and bilingual drafts. Screenshot CI pending; no claim that covers, PDF/Office/HTML or all screen captures have been produced. Updated decoder docs and both admin manuals. Estimated implementation 29%, not qualification. Next: verify current bootstrap, documentation and full comparison logs; resolve tokenizer/model compatibility, implement Unicode and chat-template support, direct quantized native inference and real HIP device path; finish signed EL10/APT/DNF/OCI/LXC distribution. Maintain synchronized GitHub/Library Handoff and at most ten complete committed snapshots; container DNS issue remains to be rechecked.

## Packed GGML inference and verified archive recovery (2026-12-16)
Prior Bootstrap 49871318550: Linux x86-64/ARM64 and Windows C++/Rust, sanitizer, Rust FFI with synthetic text bridge and Studio passed; macOS jobs queued at inspection. Comparative runs had no visible jobs/results. Documentation preview 49871318807 succeeded: actual desktop and narrow screenshots retrieved and visually reviewed. Found page title hidden by focus-induced scrolling beneath sticky header; corrected with focus preventScroll and explicit scroll-to-top, new capture requires review. Added include/strato/packed_matrix.hpp, common templated decoder path, STRDEC2 packed reference export and CLI support, optional --packed text command. Original GGML F32/F16/BF16/Q4_0/Q8_0/Q4_K/Q6_K matrices retained, per-block scalar expansion into at most 256 floats, FP32 normalization/activations/KV, checked storage budgets. CTest known layout and numerical fixtures, end-to-end synthetic Q4_0 FP32-vs-packed token parity and memory ratio, full hosted comparison records token parity and actual payload bytes on pinned SmolLM2. No new test pass claimed yet; no external logits parity, measured speedup, GPU execution, direct GGUF mmap or optimized packed SIMD. Updated both admin manuals and decoder documentation. Estimated implementation 30% (not qualification).
Recovered source snapshot from successful Bootstrap 49869687189 via GitHub artifact ID 17031198974; verified inner ZIP SHA256 c7467ffd9a7a481c9f2349524b0df86013cf872f6d77d2be9c3b0721ac7c77e5, COMMIT 8eefb7cf189d2d444e3885356a1db04a8cf6b562, ZIP integrity and docs/HANDOFF.md presence. Uploaded complete outer archive to /StratoTensor/stratotensor-handoff-8eefb7cf189d2d444e3885356a1db04a8cf6b562.zip in Library. This is the latest retrieved gate-qualified snapshot, not current HEAD; artifact connector resolves the prior direct-DNS blocker. Keep at most ten verified complete source snapshots; use GitHub workflow artifact download, validate COMMIT/hash, upload, then prune only matching project archives if over limit. Handoff separately tracks current HEAD. Next: verify current CI (especially packed numerical and bridge tests), qualify full SmolLM2 text generation, implement Unicode and chat templates, optimize packed kernel and HIP execution, real model/server integration, signed EL10/APT/DNF/OCI/LXC, refreshed screenshot/cover/manual rendering. No RC yet.

### Full CI corrective follow-up
Comparative performance 49872974881: hosted synthetic benchmarks passed; hosted-cpu-baselines failed at the pinned GGUF numerical scan (tensor index 3, unsupported numerical tensor type; exact type not recorded). Added Q4_1, Q5_0, Q5_1 and Q5_K to the Rust scalar decoder, Llama bridge and native packed projections, with Rust/C++ golden block tests; the scanner now reports tensor name and GGML type. This is a candidate fix, not a confirmed resolution. Bootstrap 49872974796 had no jobs visible at final inspection; refreshed documentation run 49872974920 succeeded, but corrected screenshots are not yet visually reviewed. Re-run full CI with the final commit, inspect precise errors, do not bypass unknown types or claim actual pretrained inference until it passes. Implementation estimate remains 30%.

## Actual model token-ID parity, sparse tokenizer and illustrated documents (2026-12-16)
Bootstrap 49873365571: sanitizer, Linux x86-64/ARM64 native build, all model parsers, Rust FFI with bridge and Studio succeeded; Windows native build failed MSVC C4244 in packed fixture and macOS native build was cancelled. Corrected typed fill values (local g++ C++20 with -Wall -Wextra -Wconversion -Werror and packed test passed); 17 JS tests passed locally. Full comparison 49873365488 exported the pinned 135M model successfully, both native modes returned [198, 2, 198, 1] (verified report artifact 17035586667). FP32 vs packed weights 538060032 vs 103668480 bytes (-80.7%), identical KV 2949120 bytes; single load+generate wall times 1.00807 vs 3.50615 s. No speedup, no independent numerical parity, no completed text generation. Full run failed at sparse vocabulary missing byte token; corrected BPE to merge strings and resolve terminal token IDs, validate merge alphabet, refuse missing consumed bytes and test sparse alphabets/intermediates. Local Rust toolchain unavailable; Rust and full integration require hosted CI. Keep strict external parity gate. Documentation 49873365528 succeeded; verified/reviewed actual desktop and narrow screenshots with unobscured titles, source d6d5b5a89a7657f87186e8b8a65da96548d0510e. Added approved-cover-derived illustration, reproducible A4 PDF and self-contained HTML generator for all six bilingual publications, updated docs workflow. Local output rendered and reviewed; hosted render needs CI. Word and PowerPoint not produced yet. Estimate 31%, not RC/test pass rate. Continue actual text parity, Unicode and model chat handling, optimized packed kernels, HIP gfx1151, native server integration and signed platform distribution. Retain up to ten complete snapshots after gate; no new verified bootstrap snapshot yet.

## Actual text qualification and direct packed SIMD (2026-12-16)
Commit f4d2000ba4c4bdc5d24171a3345b6ca7c6626489: Bootstrap 49900826758 passed all platforms/sanitizer/Rust FFI/Studio/gate/handoff; Documentation 49900826691 succeeded; full Comparative performance 49900826641 succeeded, physical skipped. Artifact 17046304365 verified: real offline completion for "The capital of Italy is" -> " Rome.\n\nThe capital of France", eight IDs [7268,30,198,198,504,3575,282,4649]; 6/6 ASCII tokenizer parity with pinned llama.cpp; native FP32/packed token-ID parity, 538060032 vs 103668480 weight bytes and 2949120 KV bytes each. Scalar packed still slower, no cross-engine speed qualification. Snapshot f4d2000... retrieved/validated (inner SHA256 b44dd898e71c875d6550dff23e35a3c3c125f6bc954d7f2b9888f578010ae47f), saved in Library along with six A4 PDF/HTML publications.
New explicit packed AVX2 candidate: direct SIMD Q4_0/Q8_0/Q4_K/Q5_K/Q6_K, FP32 dequantization and FP64 accumulator, other formats scalar; scalar default, no CPU feature assumptions, exhaustive half-bit and randomized matrix tests. Local g++ 14 C++20 -O3 -Wall -Wextra -Wpedantic -Wconversion -Werror packed tests/decoder build succeeded; synthetic paired median benchmark 768x1536 (5 trials x8 matvecs) max absolute error 0, scalar/AVX2 seconds: Q4_0 0.038248/0.00342643, Q8_0 0.0391627/0.0029978, Q4_K 0.0380876/0.00287666, Q5_K 0.040081/0.00370077, Q6_K 0.0620512/0.00360844. Shared local VM, not production throughput or physical Strix Halo. New CLI capabilities/validation and separate load vs prefill+generate timing, hosted synthetic benchmark and strict real-model internal and independent single-prompt greedy token-ID parity with pinned llama.cpp. No new hosted pass claimed before CI. Updated manuals and decoder documentation. Estimated implementation 33%, not RC/test pass rate. Next: verify current CI including external greedy smoke; improve packed performance beyond scalar candidate with broader formats and hardware qualification, implement Unicode and chat templates, HIP gfx1151, native server integration and signed distribution. Maintain synchronized Handoff and at most ten verified source snapshots.

### AVX2 hosted evidence and manual refinement
Commit f50406a0a3044faf3719ed1276b4d5fcfde13668: Bootstrap 49919322835 fully passed all platforms, Rust FFI, sanitizer, Studio, gate and handoff; Native package preview 49919322729 and Documentation preview 49919322731 succeeded. Archived verified gate-qualified snapshot (artifact 17055536773, inner SHA256 64745e8d6d0faed560fb093323083bb0b98b79432ae4d8c8e630e79df66c6e23) in Library. Comparative performance 49919322925 hosted benchmark succeeded, artifact 17053798926: five paired trials x8 matvecs, 768x1536, all zero observed max absolute error; scalar/AVX2 median seconds Q4_0 0.0195521/0.00268893, Q8_0 0.0195948/0.00232607, Q4_K 0.0206927/0.00230065, Q5_K 0.0223395/0.00274024, Q6_K 0.0430767/0.00303356. Matrix-only speedup ~7.3x-14.2x on shared hosted CPU, not whole-model or other-engine throughput. Actual model full job still running at this checkpoint, inspect before claiming result. Added focused admin lab chapter IT/EN with commands, measured results, timing caveats, intentional page break and current actual Studio screenshots. Split performance concurrency into full vs quick groups to prevent ordinary documentation pushes cancelling full comparisons. No RC/release; physical GPU tests remain missing.
Local follow-up: eight native C++ executable suites and C ABI, five Python benchmark unit tests and 22 JS tests passed; local ASan/UBSan packed check passed with LeakSanitizer disabled because sandbox ptrace prevents LSan (full hosted sanitizer succeeded unchanged).


## Bounded multilingual BPE and completed AVX2 comparison (2026-12-16)

Full comparative run 49919322925 succeeded (physical skipped). Verified artifact 17055397612, SHA256 649394a5cf19ce80383b6f0f8a769ac36b171edca29ee07aae5c70785cf6968d: same eight greedy token IDs [7268,30,198,198,504,3575,282,4649] across FP32, packed scalar, packed AVX2 and pinned llama.cpp for the Italy capital prompt; 6/6 ASCII tokenizer parity. Prefill + generation: FP32 2.65623 s, packed scalar 4.33322 s, packed AVX2 2.80919 s (~1.54x over packed scalar), respective load 0.405749 / 0.220257 / 0.218425 s. Weight payload 538060032 / 103668480 / 103668480 bytes, KV 2949120 each. Single shared-host prompt, not isolated decode throughput, RSS, broad logits parity or comparative speed versus other engines. Commit 6b95cf19978e27fa03298efa9a9e634d087c8d0b Bootstrap 49920181742 and Documentation 49920181681 passed; verified archived source inner SHA256 05f574548326da380ac0174d85574197742f3a61df1eb30d4c27586e95ea9861 in Library.

Implemented bounded UTF-8 GPT-2/SmolLM byte-level BPE pretoken boundaries, independently generated UCD 15.0.0 letter/number categories (no runtime dependencies) and pinned White_Space, no normalization, preserved binary bytes, 16 KiB input/1024-byte pretoken controls, explicit failure for unrepresentable bytes in sparse vocabularies. Added synthetic round-trip/segmentation/limit tests and expanded strict pinned llama.cpp corpus from 6 to 14 cases including accented language samples, newline, tab, CR and nonbreaking space. External comparator reports failures per input rather than stopping at the first missing byte. Local generated-table consistency and Python syntax verified; Rust unavailable locally, expanded corpus and cross-platform Rust tests require CI. Updated README, decoder documentation and IT/EN admin/user manuals and brochures. No arbitrary chat template, broad multilingual-model or physical GPU qualification. Estimate 34% design + implementation, not RC/test pass rate. Next: verify current gate and expanded parity; resolve any discrepancies with pinned reference; implement bounded explicit chat rendering, accelerated physical HIP gfx1151 backend, native server integration and signed distribution; regenerate reviewed PDF/HTML and later Office variants. Keep synchronized handoff and ten complete verified source snapshots maximum.

## Explicit SmolLM ChatML offline reference (2026-12-16)

Commit 18dfbf937214ee682144b9c375f58f3fefdb2ccd: Bootstrap 49922090372 all native platforms/parser/sanitizer/Rust FFI/Studio/gate/handoff passed; Documentation 49922090158 succeeded; full Comparative 49922090251 succeeded (physical skipped). Verified actual-model artifact 17056376828 SHA256 c9be1bdf418f4e536862e7dbb2eea594b6ea4f500b6ab1a6e44103c35cf34127: 14/14 ASCII, multilingual and whitespace prompts token-identical to llama.cpp, original eight-token native/llama.cpp greedy parity preserved. Second shared-host timing observation varied materially (FP32 1.55583 s, scalar packed 7.50861 s, AVX2 packed 4.78239 s prefill + generation); do not generalize to production or other engines. Verified and retained gate archive inner SHA256 dbc346fdbbad8394d176822402c5a1f410a7851bd690d081cd530abce040afd4, six revised PDF and six HTML files.

Implemented explicit bounded SmolLM ChatML conversation path: native typed roles, STRCHAT1 binary frame, required system + alternating user/assistant ending user, 32 messages, 16 KiB rendered limit, direct special start/end IDs validated against GGUF control/user-defined classes and declared EOS, BOS exactly once, rejection of reserved marker injection, raw-text mode remains literal, standard-library Python JSON wrapper with duplicate-key/schema and 128 KiB input checks. No Jinja execution, tools, automatic template detection, GUI execution or remote server. Added native parser and exact ID/BOS tests, Python schema tests (4 local pass), synthetic GGUF end-to-end CLI/chat fixture and malformed-frame checks; shell/Python syntax verified locally. Full hosted comparator adds three real chat prompt parity cases against pinned llama.cpp /apply-template and /tokenize plus four greedy generated IDs for one conversation. New gates need hosted verification; local Rust toolchain absent. Updated README, decoder and six bilingual manual/brochure sources. Estimated implementation 36%, not release or measured pass rate. Next: verify current gate and real ChatML comparison; then persistent bounded native inference service integration and physical HIP gfx1151 backend, signed distributions, additional documentation formats. Maintain synchronized GitHub/Library handoff and ten complete verified source snapshots maximum.

## Resident native worker and authenticated local reference API (2026-12-16)

Commit 6fe0337b2303981ae5604340d2129b5157f53cea full hosted Comparative 49924705555 succeeded. Verified artifact 17056898131 SHA256 ed43d8bb8d5ff2e1e0e88cedc11a270b5a30760f68a92188f0f269d091b44aa1: 14/14 raw UTF-8, 3/3 ChatML prompts matched pinned llama.cpp (28, 32, 44 tokens), four generated IDs [504,1296,4683,281] matched ('The three colors in'). Documentation preview 49924705476 succeeded; Bootstrap 49924705473 Linux x86-64/ARM64, Windows, parser, sanitizer, Rust FFI with synthetic ChatML and Studio passed; macOS build/parser remained queued before this next push (do not claim a complete prior gate or archive). Six updated PDF and HTML publications and both editable two-page DOCX brochures saved in Library from prior work. Now integrated the Word brochure generator as tools/render-brochures-docx.py with pinned python-docx 1.2.0 in documentation CI; visual review still required before saving CI output.

Implemented STRWORK1 C++ worker: load FP32/packed model once, bounded request lines, ID/context limits, per-request JSON, reset logical KV state between requests, recover from semantic errors and terminate malformed/oversize frame. Python standard-library tools/reference_service.py implements separate opt-in loopback serial HTTP, 32-byte bearer secret, strict Host/Origin checks, bounded UTF-8 JSON/schema, one reviewed digest-verified private GGUF snapshot and one reference export, one native worker with bounded write/read deadline and terminal failure, raw/ChatML tokenize+decode against the same snapshot. No browser/Studio integration, no tool calls, remote auth/TLS, streaming, batching, scheduler, physical memory zeroization or production network hardening. Local g++ 14 C++20 with -Werror/-Wconversion build passed; native worker smoke FP32 + packed, one-shot parity, alternating/reset requests, malformed/oversize and semantic error isolation passed; Python service 4 tests passed (schema/duplicate-fields, digest, auth/loopback/HTTP, timeout). Local CMake and Cargo unavailable; complete native/Rust matrix delegated to CI. Updated synthetic Rust/C++ bridge to exercise resident actual fixture and hosted full comparison to exercise real authenticated HTTP raw->chat->raw with exact IDs against one-shot. No new hosted pass claimed until CI. Docs IT/EN include explicit service procedure and previous verified ChatML results. Estimate 39% design + implementation, not RC/test pass rate. Next: verify current gate and real resident comparison, integrate native service into control/Studio with explicit authorization and local session handling, then physical HIP gfx1151 and signed platforms. Keep synchronized handoff and ten complete gate-qualified archives maximum. Word manuals/PPTX still pending.

## Optional authenticated Studio conversation and headless control bridge (2026-12-17)

Commit d3d9174f7da0e6aa04fe2b0e900f0540c7bd39c8 Bootstrap 49926973261 and Documentation 49926973550 succeeded; full Comparative 49926973259 succeeded (physical skipped). Verified actual-model artifact 17059810155 SHA256 d1adbe209a5939f5233da6e0d04c72aa18f0a8340700b9356dd8b4f6c01ea188: resident-parity.json equal=true, HTTP 401 unauthenticated, 200 health, 200/200/200 raw→ChatML→raw. Raw eight IDs [7268,30,198,198,504,3575,282,4649] identical first/repeat and one-shot; chat four IDs [504,1296,4683,281] identical to one-shot. Native load 0.195308 s; per-request weight-load time 0, packed weight payload 103668480 bytes, KV 5898240 bytes, context 128. Prefill+generation 5.31143/14.0331/5.37361 s, single shared hosted CPU, not throughput or performance superiority. Gate-qualified source snapshot verified and saved in Library (outer SHA256 e2f3f923910f57bcf58fd56e600ef244bba65ba455c6c8517bd4aa0e7b428ef9); documentation artifact regenerated/reviewed six PDF, six HTML and two Word brochures. User explicitly clarified that Word manuals are not required; maintain manuals IT/EN in PDF and HTML, existing editable Word brochures, PowerPoint work still pending.

New opt-in control inference bridge (apps/control/inference-proxy.mjs), fixed loopback port and routes, independent 32-byte browser/CLI vs upstream credentials, strict Host/same-origin checks, no CORS, bounded HTTP framing and response, no redirects, one outstanding request and fail-closed transport uncertainty. Default control remains read-only. Studio local text conversation panel is separate from multimodal drafts; explicit credential/connect, full bounded alternating ChatML history held in tab only, plain text results, measured token/time feedback, reset/disconnect, no credential/history persisted, stale replies ignored. Explicit operator-selected model only, no automatic model selection or arbitrary paths. Headless CLI server health/generate reads bounded JSON from stdin and authenticates with same separate Studio secret. 29/29 local JS tests passed including 7 added tests for credential separation, hostile origin/oversize requests, serial timeout, redirects, conversation bounds, and CLI. Python benchmark syntax checked. New hosted gate exercises real model through the fixed control hop and a synthetic two-turn browser smoke (pinned Playwright test-only dependency); local Chromium wrapper lacks executable, so browser smoke could not run locally, and neither new hosted test is claimed passing yet. Updated bilingual documentation. Estimate 42% design + implementation, not RC/test pass rate. No native streaming, native cancellation, multiuser authorization, GPU/HIP, signed production packages or RC; no remote exposure or proxy/tunnel support. Next: verify current gate and real proxy parity, add native token streaming with cancellation and timeout/backpressure, qualify HIP gfx1151 physical backend and signed platforms. Keep synchronized handoff and max ten complete gate-qualified archives.

### Studio browser-gate corrective follow-up
Commit e1184bdf833675a1f166940d8cd831ec59808fa0: Bootstrap 49929686720 native platform builds, sanitizer, Rust FFI, model parsers and 29 JS tests succeeded, browser smoke failed before navigation initialized (locator timeout); Documentation preview 49929686671 succeeded. Same-origin ES module fetches can carry Origin even for a same-site script, while control previously rejected all Origin-bearing requests except inference. Permit exact same-origin GET only on explicitly allowlisted Studio assets; retain rejection of foreign origins, arbitrary file paths and non-inference API Origin requests. Regression test checks each representative module with same/foreign Origin; browser smoke now logs browser HTTP/module errors and uses stable navigation selector. Local JS tests pass; corrective hosted browser test still required. Full comparative 49929686650 was running at this checkpoint; ordinary corrective commit does not cancel the full comparator. Estimate remains 42%, no new gate-qualified source until the corrective bootstrap succeeds.


## Credit-based native token streaming and cooperative stop (2026-12-17)

Commit 49baaed0a4db0e2a40945b9e83c476f968930767 Bootstrap 49930035853 (all 13 jobs, browser included), Documentation 49930035785, quick Comparative 49930035813 and signing preview 49930035810 succeeded. Verified gate-qualified source ZIP SHA256 a474c8908e1ecbae7a5312337d6fcb60029f106b4c931940c67a6591e67fd091 saved in Library. Earlier full Comparative 49929686650 completed successfully (physical skipped); actual-model artifact 17059653432 verified SHA256 f931c09daaa64110927299eb20321972e922ff9c16e8f4038d5d0955958605d7, resident-parity.json equal=true and control_proxy.equal=true, authenticated real model ChatML through separate control hop returned 200, unauthorized 401, 4 IDs / 28 prompt tokens / identical text "The three colors in". No speed superiority claim.

Implemented native STRWORK1 opt-in stream request with one credit per generated token, same greedy loop as nonstreaming, strict next/cancel framing, terminal cancellation acknowledgment and logical KV reset; invalid/missing credit terminates worker. Python reference exposes authenticated /v1/stream and /v1/cancel, bounded four HTTP handlers with one generation lock, unique-request-ID scoped stop, bounded UTF-8 snapshot NDJSON, total stream deadline, terminal consistency checks and socket-disconnect cooperation. Stop is cooperative at token boundary, NOT mid-prefill/kernel preemption. Node control exposes only fixed loopback routes, independent credentials, strict same-origin, bounded validated NDJSON, backpressure and fail-closed uncertain transport; no automatic retry. CLI stream/cancel via bounded JSON stdin and NDJSON stdout. Studio renders full prefix snapshots (not append-only UTF-8 deltas), Stop button waits for terminal confirmation, cancelled/incomplete turn discarded from context, prompt kept for editing; reset/disconnect disabled while active, no storage of credentials or history. Streaming elapsed includes decoding and flow-control waits, not kernel time. No production networking, multi-user access, streaming on GPU, native server replacement or RC.

Local C++20 g++ strict build and actual synthetic FP32/packed native worker smoke passed streaming IDs, credit/framing rejection, acknowledged cancellation and immediate reuse without reloading. Python HTTP tests (5) cover authenticated stop, stale ID, competing generation and reuse; JS suite (33) covers stream framing, UTF-8 prefix snapshots, scoped cancellation, truncated stream fail-closed and existing routes. Added real pinned model streamed parity through control, cancelled-prefix parity and repeat after cancel to full hosted comparison; synthetic Rust/native bridge and hosted browser smoke now exercise streamed text and stop/reuse. No hosted streaming pass claimed yet. Updated bilingual manuals (PDF/HTML only, no Word manuals) and brochures (PDF/HTML/DOCX); regenerate publications after hosted gate. Estimate 46% development coverage (subjective, not test or RC readiness). Next: verify current gate and real stream/cancel report; qualify physical HIP gfx1151 before GPU claims, introduce native server, signed deployment packages, RAG and training. No release/tag; preserve synchronized GitHub/Library handoff and max ten gate-qualified source archives.

## Hybrid HIP gfx1151 source candidate (2026-12-17)

Previous full Comparative run 49952921427 succeeded; physical skipped. Artifact 17070952537 SHA256 46b64e6cabd9b05704597d145886697645366bf2cd2d35b37c89bfab953ca3f2: real-model stream parity through authenticated service and Studio control (8/8 IDs and identical text); stop HTTP 202 and cancelled terminal, one emitted token, next request identical without weight reload. No throughput claim. Previous bootstrap/documentation/signing succeeded.

Added separate opt-in Linux HIP gfx1151 projection candidate with direct 11-format GGML scalar decode on GPU, one reduction block per output row, FP64 accumulation, persistent packed device weights and reusable bounded workspace. CPU retains packed host payload, attention, KV, normalization, activations, greedy selection; transfer per projection. Explicit device ordinal, 1..4096 MiB budget, driver/runtime/device accounting, no silent fallback, device failure stops worker. Ordinary portable binary, packages and ABI retain CPU default. HIP compilation/execution not tested locally: no ROCm SDK/GPU. Host parity passes 65,536 half patterns and 238,336 decoded values across all 11 formats; C++ host-facing hybrid path compiled with strict warnings, synthetic CPU worker passed, Python service suite 6/6, packed options suite 4/4, JS 33/33. Added protected manual main-only physical HIP gate for matrix parity, allocation/cleanup and transfer-inclusive timings, verified local real-model raw/ChatML ID/text/stream/cancel/reuse comparison. No hardware run dispatched; runner availability unverified. See docs/hip-preview.md. Bilingual source manuals and brochures updated; manuals remain HTML/PDF only, brochures retain DOCX. New hosted CI pending. Estimate 50% development scope (subjective, not RC or hardware readiness). Next: physical HIP gate, optimize and measure, native inference service, RAG and signed release deployment. No tag or release.

### Documentation layout follow-up

Source candidate commit 9edb491869acbbfb2dcdcd157cc06dc24ce3ffdb: Bootstrap 49957449526 all eleven build/model-parser/sanitizer/Rust/Studio prerequisite jobs succeeded at last inspection (final gate and handoff pending). Native package preview 49957449577 and disposable-key Repository signing preview 49957449479 succeeded. Comparative 49957449528 hosted synthetic jobs passed, real CPU comparison in progress, physical skipped. Documentation 49957449545 passed; artifact 17073000606 checksum verified, visual QA found split text/caption. Condensed IT/EN brochure and user-guide content without changing the source-candidate qualification status; PDF image/caption are now grouped. Locally rendered both brochure PDFs at 2 pages each, user guides at 5 pages each, admin guides unchanged at 7 pages; DOCX brochures rendered at 2 pages each. No Word manuals. New documentation-only commit preserves full CPU comparison, which is not yet a new passed result.

## Native Linux resident service and persistent lexical index (2026-12-17)

Final prior Bootstrap 49957994634, Documentation 49957994734 and quick Comparative 49957994831 succeeded on eaa8d67d0e2925abe692c071dc1027e54b68b06c. Prior full Comparative 49957449528 succeeded (physical skipped), artifact 17071349472 SHA256 2b62f9d74e1a4f19b1be9c9bce91cedbd37fd4c81038807243a1ef06be8a013b verified: resident-parity equal, control_proxy equal and streaming equal. Packaging/signing preview succeeded; previous bootstrap cancelled by docs-only follow-up. Previous gate archive 17073123256 verified outer SHA256 5a92d6c037396417900ae86c28eb9d6c38f75c78e5530f472f89fca377e01428 and internal COMMIT/SHA256SUMS, saved in Library (9 qualified snapshots; cap 10). Hardware HIP qualification remains pending.

Added opt-in strato-native-server Linux C++ HTTP binary (OpenSSL Crypto, pthreads), no Python or Node in service runtime, native Rust tokenizer/exporter and one resident C++ decoder children. SHA256 private model snapshot, bounded pipes, direct posix_spawn without inherited environment/shell, strict JSON/UTF-8 including duplicate-key and surrogate rejection, loopback auth/Host/Origin checks, 4 workers/1 generation lock, scalar or AVX2 packed CPU backend, fixed routes matching Studio, complete token snapshots, scoped cancellation with acknowledgement and fail-closed worker state. Tokenizer launches per operation; not yet full in-process native tokenization, native HIP integration, TLS, RBAC or standard packages. Local g++ strict and ASan/UBSan tests passed actual native decoder with explicit fixture executable tools (Cargo/CMake absent); actual Rust synthetic GGUF and real-model comparison through unchanged Studio bridge added to hosted bootstrap and full comparative gate. No native real-model result claimed before hosted CI.

Added tools/knowledge_index.py local POSIX Python SQLite FTS5 persistent lexical index with owner-only directory/database, strict source bounds, transactional replacement/delete, digest/idempotence, BM25 and exact Unicode offset citations, literal bounded terms and no network or model execution. Four unit tests passed (persistence, idempotence/citations, rejection/atomicity, query and private store). This is separate from Studio and RAG generation; no encryption, production ACL, PDF/OCR ingestion, embeddings or secure erasure claim. Updated docs/native-server.md, docs/knowledge-index.md, bilingual manuals and brochure sources; no Word manuals. Estimate 55% development scope (subjective, not RC percentage). Next: verify native hosted gate and physical HIP; persist tokenizer/extend native backend, package native service, integrate index with safe ingestion and context citations, signed deployment. No tag/release.

### Post-commit hosted evidence (Library checkpoint)
Commit 0842290ba472b17861c5cbb4cdd0170421b49d7b on main. Bootstrap 50046040367 completed successfully, including Linux x86-64/ARM64, macOS and Windows builds/model parsers, sanitizer, real Rust FFI with synthetic GGUF/native HTTP smoke, Studio, bootstrap gate and handoff (13 jobs). Package preview 50046040443 succeeded (RPM and DEB both architectures, OCI); native service remains opt-in source, not a standard package. Documentation preview 50046040577 succeeded, verified artifact SHA256 000be94bcbc59b68422b26cfec6cb6aab9080be460a25e1b8276deb77d93c769; screenshot commit matches. Reviewed PDFs (7 pages admin, 5 user, 2 brochure each language) and rendered 2-page DOCX brochures; replaced the nine existing Library artifacts (six PDFs, two DOCX brochures, ZIP with six PDFs, six self-contained HTML and two DOCX brochures; archive SHA256 97ba197751f914cad7fd408c134b68493a476074fa39cbfe48704548d498e99a). No Word manuals. Verified Bootstrap ZIP artifact 17112326009 outer SHA256 395589d305242c4b639a2eaa5257fe08bd30fa5c118743b4452a64d849de0929, internal COMMIT and SHA256SUMS; saved in Library as stratotensor-handoff-0842290ba472b17861c5cbb4cdd0170421b49d7b.zip (10 qualified snapshots). Full Comparative 50046040517 hosted synthetic job succeeded, physical skipped, pretrained CPU baseline still running at checkpoint; inspect native report before claiming actual-model native service parity. Handoff Library checkpoint includes these post-commit observations beyond the archived source docs/HANDOFF.md. No tag/release.

## Opt-in persistent Studio knowledge and explicit RAG (2026-12-17)

Previous full Comparative 50046040517 succeeded (physical skipped). Verified artifact 17112521824 SHA256 8b207a6cee904a31ce1fc0e10e4d98e66bb82952decd4bad37bd3ac920271b1d: native-resident-parity.json equal=true, control_proxy.equal=true, streaming.equal=true. Actual native C++ resident model raw eight IDs [7268,30,198,198,504,3575,282,4649] and ChatML four IDs [504,1296,4683,281] matched CPU reference; stream same IDs/text, HTTP 202 stop, successful reuse, zero request weight load. Shared hosted CPU, single pinned model; no speed or physical GPU qualification.

Added fixed opt-in authenticated Knowledge bridge: distinct 64-hex operator credential, fixed absolute trusted store and Python interpreter, strict Content-Length/UTF-8/duplicate JSON schema, bounded request/response, single adapter subprocess with sanitized environment and deadline, no caller paths/SQL/URLs. Actual SQLite FTS5 ingest/replace/delete/list/search exposed via four local POST routes, and Python adapters included in the server package (optional Python/FTS5 provisioned separately). Studio manages pasted/file UTF-8 text with explicit submission, private source store, digest and offset display. Chat retrieves focused terms, previews and selects at most three excerpts (6,000 serialized bytes), adds only those to the current user message, shows supplied source snapshots, does not implicitly include them in later history. No tools, remote access, vector embeddings, arbitrary document parsers, cryptographic erasure, encryption, RBAC, or answer-quality/injection-resistance guarantee. Local 37 JS tests (including real SQLite operation/persistence/auth/bounds), four Python index tests passed; browser smoke extended with real local index and synthetic inference, locally blocked by missing Chromium executable. Full hosted test extended to actual native pinned model using browser prompt builder, digest/offset and direct-versus-control parity; hosted result pending. Updated bilingual manuals PDF/HTML only and brochures including DOCX. Subjective implementation estimate 60%, not RC/test pass rate. Next: verify current gate and RAG actual-model contract, package native inference, physical HIP, safe document extraction, model management, training, multi-user access. No tag or release.

### Browser gate correction
Commit 495f95d8e0f3df11381c59c4c28007909a4a7d4d: hosted Studio job 154297489639 passed all 37 JavaScript tests, then browser smoke failed at the newly added source-ingestion wait predicate (Playwright page-world eval blocked by strict CSP). Existing streamed conversation, cancellation and reuse checks had passed to that point. Replace dynamic waitForFunction predicates with bounded host-side locator polling and read browser storage through context.storageState; preserve the CSP and all assertions, including new RAG checks. Full Comparative 50051109325 still running; corrective ordinary commit must not cancel it. No new gate-qualified source or browser success is claimed before the corrective CI succeeds.

## Local document import and native inference package (2026-12-17)

Corrected Bootstrap 50051653687 succeeded at 81650885cb8dab239b57a424e0ca57c450d1bc9b, including the browser RAG smoke without relaxing CSP. Quick Comparative 50051653590, Documentation 50051653693, Native package preview 50051109360 (four native packages/jobs and OCI), and disposable Repository signing 50051109548 succeeded. Full RAG comparative 50051109325: hosted synthetic succeeded; real hosted CPU baseline still in progress, physical skipped. Verified gate artifact 17116622522 SHA-256 5d5f1354a6c5eb810e221952b3a462c35ed41201aba551328f6f77abda625987 and internal source ZIP checksum/COMMIT; saved gate-qualified archive in Library; pruned oldest to retain 10.

Implemented reviewed local PDF (Poppler), DOCX, PPTX, ODT and ODP text import via operator CLI. Strict bounds for regular original files, ZIP expansion, member names, XML complexity/declarations, output size and PDF subprocess resource/time limits; no archive extraction, external relationships, macros, network retrieval or HTTP binary upload. Not a parser sandbox. Schema 2 migrates schema 1 and stores original file digest/format alongside extracted digest; transactional idempotent replacement and exact extracted-text Unicode offsets. Studio validates and displays both digests. No OCR/spreadsheets/layout fidelity, multi-user access or encrypted store. Added operator importer to server package. Native inference RPM/DEB component includes native C++ service and Rust exporter/tokenizer, exact matching core dependency, extracted-package synthetic model integration smoke; no automatic service enablement, no production EL10 qualification, no Python/Node requirement for standalone inference. New package build requires CMake/Cargo/OpenSSL dev; unavailable locally, hosted qualification pending. Bilingual PDF/HTML manual sources and DOCX/PDF/HTML brochures updated; no Word manual. Local four index and five importer unit tests, 38 JS tests passed. Subjective scope estimate 64%, not a production-readiness percentage. Next: verify current gate and package smoke, review actual-model RAG, physical HIP, models and expanded ingestion/training. No tag or release.

## Public page knowledge and direct PDF publication (2026-12-17)

User explicitly requires simple text files and HTTP(S) pages to be usable RAG knowledge sources, plus PDF manuals AND PDF brochures directly browsable on GitHub, with temporary documentation branch merged into main. Retained the existing plain UTF-8 text file/paste indexed source workflow. Added explicit opt-in authenticated public web page ingestion, operator-configured exact hostname allowlist, public IPv4 DNS validation with pinned socket and TLS hostname verification, standard ports, no credentials/proxies/cookies/crawling/JS, bounded response/extracted text/redirects/deadline, no HTTPS downgrade and no implicit retrieval. HTML text extraction, plain text, schema 3 migration, canonical final URL plus original HTTP body and extracted text SHA-256, exact extracted-text offsets; failed refresh preserves prior source. CLI and Studio form, source/excerpt cards, server RPM/DEB contents. Only reviewed public HTTP(S) UTF-8/ASCII sources; no internal pages, IPv6-only targets, browser rendering, original response copies, parser sandbox or answer-quality guarantee. New local test suite exercises actual HTTP framing with a dedicated loopback test transport (policy bypass only inside the test), mock DNS and socket pinning, redirects/limits, schema migration/provenance, rejected replacement and RPC opt-in. Studio/browser test extended for real .txt selection and blocked private URL. Local browser infrastructure unavailable (chromium executable target missing), hosted check pending.

Documentation job, after generating six PDFs and verifying capture commit, stages exact PDFs plus SHA256SUMS, SCREENSHOT-COMMIT and index in docs/manuals/pdf/, on temporary docs-pdf/<run-id> branch, merges into main without force and deletes the temporary branch after verifying main. A superseded main skips publication. Git token's merge is PDF-only and does not trigger a new workflow. Local disposable Git repository verified the merge's two parents, six individual PDF files, hash check and branch deletion. This does not publish/sign repositories or make a release. IT/EN source documentation updated; no Word manual. Local four index, five document importer, four web import test cases and 40 JS tests passed; subjective scope estimate 67% before hosted qualification. Next: verify current gate and PDF merge; model management, spreadsheet import, persistent tokenizer, physical HIP/EL10, training and multiuser authorization.

## Scoped RAG and page refresh (17 December 2026)

Verified 9591b260b4ef288fcf5bfc227dfcbc1497eb8ec4 via Bootstrap 50056477461, package 50056477776, signing preview 50056477459, quick comparative 50056477534 and documentation 50056477493. All passed. Previous PDF merge 9ef370e6e9f17872941494e7a84a26736d53167a on main includes all six checked PDFs. The combined local source tree matched GitHub tree c767c5027e9ed94d6cf54d794b77124b6721b5a5. Continue using the temporary PDF branch and verify its merge into main and removal each cycle.

Source-scoped SQLite search before LIMIT in CLI, API and independent Studio Knowledge/Chat selectors. Explicit page refresh by ID and reviewed revision rechecks policy and prevents concurrent replacement during fetch, with HTTP 409 on conflict. No automatic fetch, retained old versions, access isolation or answer-quality guarantees. No new runtime dependency or schema migration. README links directly to individual EN/IT PDF manuals and brochures. Updated both language editions and CLI examples. Local 16 Python knowledge tests (including TLS with temporary certificate, hostname mismatch and concurrent edits) and 41 JS tests passed. Browser test now exercises a .txt file and a controlled local HTTP fixture through real index and separate RAG turns with synthetic inference. Browser and current package/CI results require hosted verification. Assess scope at roughly 68% as a development estimate only. Next: spreadsheets, verified model lifecycle, broader retrieval evaluation, physical HIP and EL10 validation, multi-user access and training. No tag or release.

## Workbook ingestion and review (17 December 2026)

Base main 1a36937643ea348a15d9025597ac4447014c07f1 includes the previous PDF merge and matches the local tree 25ac2b1941edda2b1fe2253e2ccf33b51c523f66. Previous five workflows were green, with a single successful retry on DEB ARM64 after a local inference proxy timeout. The native smoke now reports safe diagnostics and uses a 15-second readiness window.

Implemented standard-library XLSX and ODS value extraction for reviewed workbooks. CLI --preview never opens the index. --sheet selects one exact sheet. Each record covers one row or row fragment with quoted sheet, cell addresses and marked cached values. No spreadsheet engine, external lookups or macro execution. Empty selection includes hidden data. Studio adds a separately enabled STRATO_KNOWLEDGE_SHEETS=1 preview and commit flow on the local authenticated Knowledge service. Full workbooks up to 1 MiB are transmitted to that service for both operations, which re-extract and verify digests before indexing. Private operator only, no parser sandbox. CLI file cap 16 MiB, extracted text cap 256 KiB. No new dependencies or schema changes. Bilingual manuals and brochures updated. The temporary PDF branch must merge to main and be removed. Packaging smoke exercises both formats and uses the packaged control service.

Local 21 Knowledge Python tests, 43 JS tests and 5 benchmark tests passed. Verified workbooks produced with openpyxl, XlsxWriter and LibreOffice Calc, including formula cache differences. Native smoke passed locally with previously qualified x86-64 binaries. Browser coverage extended to preview invalidation, sheet filtering and RAG with a synthetic service. Current hosted CI and regenerated PDF publication need verification. Development estimate ~70%, separate from RC readiness. Next priorities include verified model lifecycle, embeddings and retrieval evaluation, physical HIP and EL10 tests, training and access control. No release/tag.

## Personal knowledge and server accounts · 17 December 2026

Base main 17b5e73572317431cc6939003486322250028e64 includes the PDF merge for 5fe5db2. All five prior workflows passed. See docs/accounts.md for the one-time offline migration and provider setup. Only the new STRATO_ACCOUNTS=1 mode uses account sessions. Preserve legacy single-operator deployments. Back up before migration. No live data migrated.

Implemented roles and pending approval, editable groups, MFA for local and LDAP accounts, identity adapters for LDAPS, multiple OIDC issuers, GitHub and Facebook. Administration uses Account in Studio or strato account. Only administrators can provision or approve. Group names grant no privileges. Passwords use scrypt. SQLite v4 is shared by sessions, identity mappings, grants, personal activation and indexed sources. The uploader owns and can delete a document. Only an admin owner can share it. Private and inactive on new or changed content. Activation is per account and Chat retrieval rechecks grants. Account removal with documents requires explicit purge confirmation. Disable preserves data.

Local tests passed for Knowledge (21), account rules (6) and the Node suite (46 including the Python account suite). Real SQLite, HTTP, CLI bootstrap, scrypt and synthetic signed OIDC exercised. LDAP bind mocked. Hosted Studio browser flow and packaged migration added. Verify CI and the documentation merge on main. Keep six individual PDFs and remove temporary publication branches after merge. External identities still need live qualification. Loopback preview only. MFA keys and index unencrypted, quotas shared, no provider provisioning or public gateway. Next work includes provider integration tests with controlled tenants, audit and recovery, model lifecycle and embedding evaluation, HIP and EL10 qualification. Estimated implementation ~72%, no RC or tag.

## Protected administrator, sign-in and application audit · 17 December 2026

Base main 6ae7728e1d982d6bbaa91ac1bc8073947603ca54 contains all six published PDFs and was verified at tree 922bc4041c2052a3077d0a4cc7d203a974772cf9. Previous source b4b38d4 passed all five workflows. Both desktop and mobile login mockups were explicitly approved before implementation.

Implemented the approved sign-in using the existing vector mark and manual cover, IT/EN, expandable MFA, configured SSO providers, pre-login policy links and a protected device inventory. The bilingual notices are development templates requiring operator review. STRATO_OPERATOR_NAME and STRATO_OPERATOR_CONTACT supply instance details. Optional server-side SHA-256 Gravatar lookup, STRATO_GRAVATAR=0 for offline deployments, individual opt-out, initials fallback. Name, surname and email editable. No credential read API. Only admin operators can reset other users' local passwords.

Schema 5 fixes the first login to admin. Fresh deployments use strato account bootstrap. Back up and stop existing schema 4 deployments before strato account migrate LOCAL_ADMIN [DISPLACED_LOGIN]. Explicit offline migration preserves identity and rejects ambiguous collisions. No production store touched. Admin cannot be removed, renamed, disabled or demoted. Account removal now purges owned sources by default, overriding the prior purge acknowledgment flag. Optional transfer_to must be a different active user. Transfers atomically remove shares and every activation. Existing personal documents stay private.

Account → Server audit and strato account audit / audit-verify support filters, paginated export and retained SHA-256 chain verification. An authenticated inference decision is distinct from an HTTP result. Optional STRATO_HTTP_AUDIT=1 logs HTTP route category and status without bodies or credentials. Retention configured via STRATO_AUDIT_DAYS, default 365, capped at 50,000 entries. Database operator rewrites are outside the integrity guarantee.

Local 47 Node tests including 11 Python account tests, plus 21 Knowledge tests passed. Hosted browser smoke covers the login screen, localized links, profile and audit views and the prior RAG workflow. Verify CI and actual published captures after push, always merge temporary documentation branches. Pending RC work includes live provider and Gravatar qualification, independent audit retention, protected storage and recovery, model lifecycle, embeddings and target hardware. Estimated implementation ~75%, no tag or RC.

## Encrypted standalone recovery · 17 December 2026

Base main 49999914c2b1fe35cf07d841937beb27053ff58b at tree 7fc32cf7eb41e1f16132859fbde8a69b26edc691. Previous source c481b0f passed all five workflows including Studio and all four DEB/RPM variants. Verified restore of admin identities across the schema 4 to 5 upgrade with simulated users. Six individual PDFs from that cycle merged to main.

New Linux operator CLI strato recovery keygen, backup, verify, compare and restore. See docs/recovery.md. Encrypted SQLite copies cover schemas 3–5 and exclude sessions and transient MFA data. Verify checks authentication, SQLite, FTS, references and audit. Compare checks a retained audit prefix against an independently held archive. Restore always creates a new directory. An optional systemd user timer for fixed operator identities runs daily and verifies the archive on disk. No auto-deletion. Keep the key separately. Backups can restore superseded rights, MFA and deleted material. Reconcile all revocations before switching. No changes to live data or deployment. Active stores are still plaintext. No cluster consistency or remote key management. No additional runtime library. Linux Python 3.11+ SQLite serialization and FTS5 required.

Locally passed 48 Node tests including 11 account and 4 recovery scenarios, plus 21 Python Knowledge tests. Tested round trip with group shares, MFA, personal activation, old session invalidation, wrong keys, altered backups, broken audit, diverging history, collision and schema 4 migration. Exercised the scheduled command on XLSX and ODS with temporary paths. Verify hosted packages, browser tests, actual PDF merge and portable archive after push. User timer activation on a real host, external identities, model lifecycle, semantic retrieval, training and physical accelerator validation remain open. No tag or RC. Estimated development ~76%.

## Dynamic workloads and personal workspaces · 17 December 2026

Base main e771fac333377a9b5a9abf8508196fdb69e4c687 verified at tree cd21f6b2106e89776a75f3d63d39c4722031514b. The previous macOS parser was cancelled. A retry of failed jobs completed the previous bootstrap gate and handoff. No release or tag.

RAG and MCP use separate optional packages with administrator runtime switches, disabled by default. Managed MCP uses the account bearer and explicit document selection. Knowledge operations require an active consumer. See docs/workspaces.md. Successful managed text responses are retained in private chat history with separately purgeable downloads. Sharing covers one file or a snapshot of a chat, with expiring revocable public or authenticated links. Default server sandbox policy is 7 days and 20 decimal GB. Each user gets an independent 5 GB logical Library quota, adjustable per user. Use reviewed text extracts in the next model turn. No physical preallocation. Provider config, storage encryption, space provisioning and the private temporary volume remain operator responsibilities.

Schema 5 gains additive tables in place. Stop and back up older deployments before upgrade. Keep all components at the same version. New imports retain originals. Old text reconstructed only on hash match. Reimport missing legacy originals. Backup v2 uses bounded authenticated blocks and private staging with a v1 reader. It includes chats, active files, quotas and completed Library uploads, excludes live sessions and sharing links. Local tests passed for 48 Node tests (including 11 account, 4 recovery and 4 workspace cases) and 21 separate knowledge tests. Verified CLI transfers and original workbook integrity. Check hosted browser, packages, v1 compatibility and PDF merge. Live cloud identity, remote TLS, large-scale capacity, real accelerators, training and semantic retrieval still require qualification. Development estimate ~78%.

### Library admission and sharing verification

After e754c82568d1c362eed19810252f2fd109679207 and PDF merge 7cbaf09688b9631e9f9d9d13b03ab8ba2d926921, the server checks volume capacity before approval and quota increases. Disabled owners stay reserved. Admin directory reports remaining capacity, including any deficit. No physical preallocation. Up to four concurrent managed adapter calls with serialized changes. Local 48 Node tests passed with 5 workspace cases including rollback and capacity. Prior packaged native x86-64 CPU smoke passed. Verified v1 restore and an encrypted 270 MiB Library round trip with tamper rejection. Previous hosted Studio, Windows and Linux jobs passed. Check new Chrome tests for per-user quota changes, mobile sharing in both modes and revocation, macOS queue, package hashes and final PDF merge before delivery.

## Chat document exports · 17 December 2026

Base main 7c9e541ff8b39dc6d5d0f949ffcde3a0f19a5e63 matched the 213-file local Git tree b4ca8a42f081cc55feaf04a3fae2838cba655a02. All five prior workflows succeeded. Documents is a separately packaged, administrator-controlled workload. Disabled by default, it never authorizes Knowledge. See docs/workspaces.md. Studio and CLI can render a saved reply or full transcript into seven formats. Owner isolation, explicit file sharing, retention, private Library copies and encrypted restore apply. A conversation link excludes these separate exports. Additive document_exports records tie files to their originating turns. No changes to remote deployment, no tag.

Local 49 Node tests passed including 4 document structure cases, 6 workspace cases, 11 account cases and 4 recovery cases. Another 21 Knowledge tests passed. Checked seven readers and rendered all six editable formats in LibreOffice. Verified PDF text and additional Greek/Cyrillic characters using system Pycairo. Western European PDF is dependency-free. Check hosted browser download/reuse, packaged downloads, both architectures, GitHub PDF merge and latest snapshot. No media generator, charts, model-selected tools, arbitrary markup execution, advanced script shaping or Microsoft Office qualification. Continue with hardware qualification, model provisioning and evaluated retrieval. Estimate ~80% of expanded development scope, not an RC.

### Library PDF worker correction

The first five hosted workflows for 4a30a3f53bbd9504a8d344152c0d2473188c48b9 passed including Chrome DOCX download and reuse and PDF creation. The PDF branch merged at 3e96e25d137c0b377c45f7458924b43ba638da5e. An additional managed native CLI exercise exposed a failure starting Poppler because the Library worker already had stricter limits. The reader now uses the minimum of inherited and built-in limits. A missing parser is reported separately. Malformed Office input is rejected without a service error. Local restricted extraction and all 49 Node and 22 Knowledge tests passed. Added a packaged native smoke using a disposable account, synthetic GGUF, normal and streamed replies, all seven exports, private Library copies, independent links and verified encrypted restore. No production deployment or release.

## Managed hybrid retrieval · 17 December 2026

Started from main 5cf88a8d66e55fd369b45c4ca7c3e08d9c10b47d, 219 files at tree 61c97116221b32536608767fb5743835a459ff4c. Five prior workflows green. Read docs/rag.md, docs/workspaces.md and docs/recovery.md. Use matching server, RAG and Studio packages. No schema change, release, tag or remote deployment.

Managed chat supports keyword (default), hybrid and semantic modes. The optional RAG plugin starts off. Managed BM25 statistics are confined to the authorized scope for Knowledge, MCP and chat. Account chat scores only active and visible sources. IT/EN concept vectors are available out of the box. Optional offline strato rag fit learns PPMI associations from an explicit operator corpus. strato rag check verifies the text vector file. Set STRATO_RAG_VECTORS and STRATO_RAG_SHA256 together on the server for a custom vocabulary. Keep a separate copy of the model, configuration and source license inventory. Never learn a common vocabulary from private user data. No hidden cache or cloud services. Explicit post-ranking excerpt selection remains mandatory in Studio.

Local 51 Node tests passed with 12 account, 5 retrieval, 6 workspace and 4 recovery cases plus 22 separate Knowledge tests. The curated 12-document fixture returned the expected first result on 8/18 keyword, 15/18 semantic and 18/18 hybrid queries. This exercises the built-in glossary, not general language quality. Local staged CLI and native synthetic decoder exercised custom model fitting, opt-in, hybrid retrieval, changed digest rejection and seven-format document recovery. Existing full CPU smoke now explicitly enables RAG in single-operator mode. The managed CPU experiment uses a real pinned model and two replacement sources, with separate number and citation observations. Transport first tested locally with a stub. Verify hosted output before claiming actual model answers. Check Chrome, both Linux architectures, signing, all CI, merge of six PDFs and final portable snapshot.

Current estimate ~82% of expanded development. Independent evaluation on representative documents, larger vector indexes, neural encoders, numerical and citation accuracy, model provisioning, native accelerators on physical hardware, training and multimodal workloads remain open. No RC.

## Citation review · 18 December 2026

The five workflows for c27c314 passed. Bootstrap 50175982406 passed 13/13, native packages 50175982366 passed 5/5, and the documentation merge on main was 1492492c642c01293d361810cc8d417b5b2ba51c. The full hosted CPU run 50175982332 on the verified SmolLM2-135M-Instruct Q4_K_M extracted the right source and returned the expected 17 and 43 days. Both 24-token completions cited an absent [S2] when only [S1] was supplied. That prompt included an example [S2]. A separate exploratory check of 12 Italian queries over the previous English admin and user PDFs returned the expected passage in the top five for 7 keyword, 8 semantic and 11 hybrid queries. These are small checks with no general quality claim.

The revised prompt lists only the actual excerpt numbers. Studio and the control bridge classify missing or unknown numeric references after generation and preserve the original answer. For new managed RAG turns an additive table persists only the excerpt count, allowing the same review in private and shared history. No raw excerpt is added to history. Original download and export bytes contain no warning. Matching numbers are not a factuality check. Local 53 Node tests and 22 separate Knowledge tests passed. Check the repeat hosted experiment, CLI, Chrome, packaged builds, documentation and final tree. No release or tag.

## Verified decoding and progressive precision · 18 December 2026

Started from 4bd82fb2ba1234a22cc821ea933e65c75dcb2d3c, verified 224 files at tree ed5c9e9f2748079a561776f13a9179d465b5b197. All five workflows for 0d4c01d passed. The managed CPU answers had both expected numbers, but their 24-token limit cut both citations short. Repeat with a second 64-token budget. No release, tag or live deployment.

The user wants substantially higher throughput including new architectures, vector extensions on CPU and GPU and variable precision in stages when it actually helps. Read docs/verified-decoding.md. Packed CPU and native server support opt-in block prefill, verified request-local drafts with alignment recovery and negative logit tests, and an optional low-bit vocabulary index with conservative exact refinement. Serial remains the default. No user-data cache across requests. Max four positions, one to eight threads. No speculative computation ahead of streaming credits. One-barrier wave32 reduction in the separate gfx1151 HIP path still needs real ROCm testing.

Locally validated packed matrices, AVX2 columns and mixed K-quants, synthetic GGUF and HTTP, cache rollback and staged scoring against full greedy output. ASan/UBSan passed on the plan tests. The synthetic timing varied by case and the 4-bit index can cost more than it saves. Check benchmarks/verified_decode.py and the hosted raw results before discussing speed. Review per-plan throughput, identical output IDs, time to first token, memory, comparisons to external engines and managed citation results separately. The test corpus is too small to set a new default. Check full CI, native packages, PDF merge and latest snapshot. Estimate ~83% of expanded development. Physical devices, production inference, model installation and the other RC criteria remain open.

## Integer panel decoding · 18 December 2026

Resumed from 9aedb6b8071632e252105af9118da4d71999dde9, matching the 231-file tree 310af7a0d00cc6ca0303bf47f54f04f1eee9e9af. All five workflows on cf76a80 passed. Comparative 50183584595 artifact 17178205185 SHA-256 102fa94e10a80383eefde9cc90d43ba47b806bb2e068a1ae4ba5708e2a3d268e. At 64 tokens the two managed answers included the expected numbers and [S1], but repeated their text. At 24 both citations were cut off. Two-thread draft accepted just one of twelve proposals over the three benchmark cases. See docs/verified-decoding.md.

Added digit8 and digit16 as opt-in CPU plans with precompiled integer weight panels, balanced residual digits, portable scalar and AVX2 kernels, worker, native server and offline CLI support. Both change numerical semantics. Serial is still the default. No dependencies or source model changes. The expanded benchmark preserves the original exact checks and records divergence separately. Check the real hosted outputs, startup memory and external timing boundaries before making speed claims. Test long contexts, larger models, independent quality sets, physical gfx1151 and HIP separately. No release, tag or deployment. Estimate remains ~83% with RC criteria open.

## Batched RAG and MCP quotations · 18 December 2026

Integer decoder commit 9d3c00b40dd565eaf60e0956f59fcc10f129e746, PDF merge 012cef7097c259c142f45ae32849e2a470af633f, verified tree 5365b9d293e0ddf18e9148d6beb40bec682c3609. Signing, documentation and packages succeeded. Bootstrap 50212012960 passed Linux, macOS, sanitizers, Rust FFI, Studio and parsers. MSVC rejected an implicit narrowing conversion in the boundary test. Changed that test value to an explicit byte here. The runtime being evaluated in full comparative 50212012981 is unchanged. Check actual completion and artifact on that run separately from the quick comparison triggered here.

New opt-in managed rag-quotes and strato_quote_knowledge compile up to 16 term sets into masks and scan authorized records once. Read docs/rag.md. Digest verification, Unicode offsets, access revocation, conflict abstention, resource limits and a separate zero-generation latency benchmark. Install matching server, RAG and MCP packages. No migration or new dependencies. Local 53 Node tests including managed HTTP/MCP, 8 retrieval, 22 Knowledge and 5 benchmark checks passed. Scalar, AVX2, worker, ASan and UBSan passed locally with leak detection disabled in the restricted environment. In one local synthetic 2,048-record test, 16 separate lookups took 106.16 ms versus 8.13 ms batched, medians of nine runs. This does not measure token generation. Check fresh Windows, packaged tests and all workflows before qualification. No production rollout or release.

## Compact Q4 weight panels · 18 December 2026

All five workflows passed on 2ad2160894cc630b1563bbaba26e702ea8b9d348 including Windows, 13/13 bootstrap jobs (50212682186), 5/5 package jobs (50212682085), documentation (50212682135), signing and quick comparison. Verified the pre-merge archive at tree c257b57548645d9ff62f93d19cfede1b01f39feb and all 233 files after PDF merge b03053d231aa53dbff9c92dc936f601f7cd1b360 at tree 2f715f0f94a03b03b378458d3099e47c34fd9385. Checked 28 early.30 checksums and replayed the x86-64 DEB test locally including managed quotations, exports and encrypted restore.

The optional digit plans now keep Q4 codes in pairs and move the signed correction onto the activation. See docs/verified-decoding.md for the arithmetic, memory and new six-prompt panel comparison. A local projection test with 49,152 rows and width 768 reduced Q4_0 panel payload from 42,467,328 bytes to 23,592,960. Keep the first full comparison separate from these updated kernels. Inspect per-plan generated IDs, throughput and startup bytes. No change to the default. Physical hardware and broader quality qualification are still required.

## Compact Q5/Q6 and paired worker · 18 December 2026

Resumed from dd32419b5f6cad24c38a61acceb55801ce21bef6, verified all 233 paths via Git tree 00d5e7ce2f7eae7882ce278d2e7217718f7b40d6. All five workflows on d346790 passed. Early.31 six-prompt trial 50213232564 gave median 125.61 decode tokens/s for digit16 and 16.85 for block, matching 113 IDs. Different runner and earlier code on 50212012981. Do not rank engines from those figures.

Implemented shared upper bit planes for Q5 and Q6, portable and AVX2 execution, integer boundary and size checks, bounded spinning followed by atomic wait on the two-thread digit path, and a paired CI benchmark with per-format inventory and regression checks against early.31. Read docs/verified-decoding.md. Local synthetic mixed Q5_0/Q6_K/Q8_0 panel payload fell from 154607616 to 118112256 bytes. Local repeated 24-token greedy results matched the previous digit plans. No change to CLI options, default serial, trust boundaries or source GGUF. Inspect paired CI and output IDs before any speed claim. Keep the physical ROCm, broader quality, energy and RC gates open. No tag or deployment. Implementation estimate remains ~83%.

## Fixed-prefix precision audit · 18 December 2026

Early.32 code d7294e776145c4d5c10f35f7999bebe561186fc3 and PDF merge dbe9e8cd8a04aea98f3a2e1c8498ae1b27208313, tree 60ccd9647fd384d9b700b54277bad5cbec2003bf. Bootstrap 50226844381, signing 50226844356, packaging 50226844302 and documentation 50226844312 passed. Retrieve the two-thread comparison from run 50226844323. Use matched IDs and wall times, and report differences in transport and token counting. The panel and paired experiments now have separate CI concurrency groups.

Added CPU STRSCORE1 in strato-decode, tests of nonzero divergence with large shifted logits, block parity against individual decoder steps, bounds and error recovery. Both digit plans now have a repeatable comparison against the same prefixes on four fixed samples. See docs/verified-decoding.md. Local strict C++ builds, worker tests, ASan/UBSan on plans and seven Python benchmark tests passed. Check the latest panel artifact for packed-panels.json and precision.json. No changes to the serial default, no release, no physical GPU evidence. Prioritize bandwidth on the tied output head, matched external trials and independent long-context tests. Retain the RC criteria.

## Wider prefill and shared input digits · 18 December 2026

Recovered e412d49eee16acf08fb630fd865e57a3ca4c56bf at tree b7f9915ab55e4a42e960daaf0a1b3706e684c674. All five workflows on bc4be4e passed. In paired run 50226844323 early.32 digit16 reached median 98.24 decode tokens/s against early.31 at 62.86 and native llama.cpp at 124.73. In separate run 50227653022 early.33 digit16 changed zero of 547 top-1 decisions on fixed prefixes. Treat these small tests as exploratory.

Added eight-position eligible prefill and audit, sharing of encoded inputs within each attention and gate pair, runtime VNNI dispatch and scalar layout checks. See docs/verified-decoding.md. Local AVX2 mixed-length synthetic generation preserved digit16 IDs. Hardware VNNI must be checked in CI. The paired job now uses early.33 and measures complete one-token requests plus fixed-prefix quality. Inspect digit_vnni, prefill_width, counts, timing and ID parity separately. Do not rank different runners. Serial remains default. No large-model, physical GPU, thermal or energy qualification. No release or tag. Overall estimate ~83%.

## Causal tiled keys · 18 December 2026

Early.34 code be8d8b4e4c2d7d0a274b84ec17e24a7304c5363b merged with PDF updates in 128e517c3cbac6ddd419ae6c25c73765e5a72de2, tree 59a7bcdea2eec337e4efe793efe360119eec6c09. Standalone panel job 155042346343 used VNNI and prefill width 8. Median digit16 speed 190.41 decode tokens/s, same six sequences as block. The fixed-prefix top-1 and KL results matched early.33. See run 50267849166 for the separate external comparison. Linux, Windows and sanitizer jobs passed. macOS jobs were queued before the next push.

Added tiled AVX2 keys with unchanged KV bytes, bounded causal visibility, parallel queries or heads, rewind and partial tile tests. Local mixed Q5 and Q8 synthetic prefill with two threads at 128 tokens fell from 840 ms to 621 ms in one exploratory run. At eight tokens the new path took 40.5 ms versus 37.6 ms. Check the real measurements before changing any defaults. Compare the panel job with early.34 and the paired job with early.33 and native llama.cpp. Keep raw one-token measurements distinct from streaming TTFT. No ROCm or GPU qualification yet. No tag or deployment.

## Vector encoding and consensus proposals · 18 December 2026

Recovered c7bc3cb68566ff770e1ea228c9e741feff34835a and checked the Git tree eb3fe9bd0eff3807b0cdec802d4e633a1aad0408. Early.35 paired run 50268686620 produced 127.53 vs 119.57 median decode tokens/s for digit16 vs llama.cpp on one Xeon. Four sequences matched across engines. Complete responses were slower in all four cases.

Added AVX2 balanced digit conversion, shared per-block rotation phases, parallel gate activation and an opt-in digit16-draft worker/server plan. Longest repeated suffixes vote for an agreed continuation and full digit16 greedy decisions verify the result. Single-token credits disable drafting. Tests cover ambiguous histories, rollback, forced mismatch, EOS, cancellation, width boundaries and the reciprocal range. See docs/verified-decoding.md. Local two-thread AVX2 tests with eight quantization types matched the previous decoder. Both comparison jobs now target early.35. Check extended cases, generated IDs and actual latency as well as decode throughput. No default change. Physical GPU, energy, larger-model and remaining RC criteria stay open. No tag or deployment.

## Activation-guided verification · 18 December 2026

Recovered early.36 at cf6177d58cd6f887da6b3bcae3b64a04502bdca5, tree 065b62f302b05ecee9d6abb40b1820a8113b5b9e. Its paired benchmark 50278392148 on AMD EPYC 7763 achieved a median 1.496x whole-response speedup over early.35 across five extended requests. Only two long outputs matched llama.cpp and both were repetitive.

Added digit16-activation with request-local pre-final residual retrieval, staged rollback and adaptive backoff. Added direct signed word multiplication on narrow Q8 panels only. A wider trial regressed on Q5 and was discarded. CPU comparators now test previous digit16 and digit16-draft alongside current plans. Inspect the eight long cases separately, including source fidelity, syntax and echoes. The source task uses supplied facts. The new fallback is experimental and may slow down generation. Keep serial default. See docs/verified-decoding.md. No tag or production deployment.

## Managed MCP count projection · 18 December 2026

Early.37 code f73b9da29126a8b35836acf74b03fe9500a4ce77, manuals merged at 97d2287730998828bb09481d43105cc84f4a2518. All 13 bootstrap jobs passed. In the first internal benchmark of run 50282345411, activation lookup accepted 22/51 proposals and 7/24 on the three English prose prompts. The median wall-time ratio versus suffix-only was 0.9994. The 135M model missed the requested sourced JSON. Keep the plan opt-in.

Added strato_read_counts on managed MCP only. It delegates to scoped RAG batch quotation and validates exact unsigned integer spans. The local authenticated loopback benchmark returned the expected three values and digests, with a median of 376.82 ms in one batch versus 1097.68 ms for three calls. This is RPC batching, with zero LLM tokens generated. See docs/rag.md. No tag or deployment.

## Shared prompt branches · 18 December 2026

Recovered early.38 main b55bd84b25e25ede6162f61b60fc8aeed80eac49, tree 0498ff69d40bcdee35d1fd8046380e88f13198ca. Verified all five workflows on b3e1539b9701268068adf0d29e2bf0a56cdafce8. Prior paired run 50282345411 spent 415.87 ms for one token after 192 input IDs on Xeon versus 262.12 ms on llama.cpp. Activation lookup had no consistent general gain.

Added request-local branch scheduling to the CPU digit16 and digit16-draft worker, with lexicographic traversal, prompt-only KV rewind, caller-order output and an independent control. Added in-place SwiGLU, one exponential per online attention step, parallel normalization across positions and Linux x86-64 VNNI memory broadcasts. Local AVX2 stress compared 2016 branch answers and 24192 generated IDs to early.38, including nested groups, shared subtrees, duplicates and disjoint prompts. All matched. Added --forks comparison, including the external engine's own prefix reuse. Keep serial default. This is a local worker API. Physical devices, larger models, energy and release qualification are still open.

## Guarded CPU prefill and verified fields · 18 December 2026

Recovered dd1240679d013b6429695fde0b6240b6c66e1e80 and verified both CI runs. The early.39 paired EPYC run 50288895911 measured 344.80 ms after 192 prompt IDs versus 242.37 ms for llama.cpp. Exclude the old external disjoint aggregate because its cache spanned repetitions. Use the corrected guard on main.

Added guarded AVX2 SwiGLU, RMS scaling and finite checks, Q4 word projections for four/eight positions and reset of touched KV storage. Compared the synthetic AVX2 worker to early.39 on 128 sequences, 8 cancellations, 324 fixed positions and 2016 branch answers with 24192 generated IDs. All matched. Added tools/field_plan.py for explicit fields in approved documents and extended the --forks suite to time real mixed groups. The early.39 panel answered 36 for a south station count of 28. Check numeric correctness alongside latency and count only generated IDs as model work. The field client requires an authorized pinned snapshot and template. No public API or default plan changes. Evaluate paired and panel jobs before drawing conclusions. Larger models, hardware qualification on gfx1151, energy, end-to-end quality and RC gates remain open.

## 2026-12-18 · Portable Studio and LXC server

The new packaging/trial kit connects Studio, local accounts, RAG and a resident model. The Linux x86_64 server includes user systemd installation and optional local compilation of the hybrid gfx1151 decoder. The default packed CPU path explicitly selects digit16. The model stays external and SHA pinned. Local synthetic integration and unit syntax passed. Check root HANDOFF.md for exact-commit CI results. Real GPU, Proxmox LXC lifecycle, quality, training and cluster qualification remain open. No tag or deployment.

### LXC activity and NPU diagnostics

The first kit on 0540e74 passed Linux x86_64, ARM64 and Rocky 10. macOS returned 400 on rag-quotes. Switched its RPC memory limiter to RLIMIT_DATA and retained the Linux address-space cap. The revised trial reports backend receipts, last generation time including prefill, worker load, unique DRM client engine deltas and optional separate same-user process counters in authenticated Studio. See packaging/trial/LEGGIMI.md for Proxmox mapping, monitoring and recovery. No NPU dispatch or real-device validation claimed. Consult root HANDOFF.md for the latest evidence.

### Automatic experimental Linux backends

The universal launcher selects native Linux x86_64 or aarch64 binaries. Auto probes HIP gfx1151 and gfx1103 plus NVIDIA GB10 CUDA sm_121, builds local device modules only with separately installed SDKs, checks eleven matrix formats and reference token IDs and ranks passed backends on a short warm probe. Forced GPU failure stops startup. Studio displays the decision and completed synchronized GPU projection count. NPU presence and optional per-client accounting remain distinct from model dispatch. Local tests include six synthetic discovery and receipt cases, CPU integration and C++ host syntax with each target macro. No device compiler or physical GPU was available locally. Check root HANDOFF.md for the tested revision. Use packaging/trial/universal.py with the matching Linux workflow archives. No tag or deployment.

### 2026-12-18 · Portable regression and automatic selection

The Linux jobs at f69c6c3 passed. The [macOS 15 job](https://github.com/desalvo/stratotensor/actions/runs/50304181124/job/155165543480) stopped at RLIMIT_DATA before inference. The new Darwin path searches under the inherited ceiling for the address-space limit and restricts growth to at most 384 MiB. Verify the new macOS run. Linux still limits the RPC address space to 384 MiB.

The trial checks three independent inputs per candidate including accented text and a longer ChatML case. Every warmup and timed pass must match CPU token IDs. Probe details appear in the self-test JSON. The new Linux CI test installs a user unit on a disposable account, restarts it and checks login, persistent quotes, generation and refusal to overwrite. This is separate from physical Proxmox testing. See packaging/trial/README.md and LEGGIMI.md. Local validation passed 83 Python and 54 JavaScript tests and a synthetic Q4 Studio test with f69c6c3 Linux binaries. A control-only synthetic answer was rejected. No physical GPU, NPU, Proxmox or Apple hardware here.

### 2026-12-18 · Portable CPU

See [.handoff/portable.md](../.handoff/portable.md) for the 5b03ef6 Linux, macOS and service results. The new scalar digit panel reuses integer weight unpacking across columns. The ARM64 comparison checks all output IDs on short, Unicode and longer inputs. Score complete answers separately. Inspect the new workflow before making performance claims. Physical gfx1151, gfx1103, GB10, XDNA observation and the actual Proxmox CT remain unverified. No RC.

### Personal memory and CI scope

18 December 2026. Resumed from c42e260 on main, checked against the exact Git tree. Its [Bootstrap run](https://github.com/desalvo/stratotensor/actions/runs/50334788029) stopped when the macOS build was cancelled before assignment. No repeat run of the handoff change. The last software baseline dd325b1 passed all six workflows.

[Personal memory](personal-memory.md) covers the account store, Studio, CLI, stream and generate bridge, encrypted restore and privacy text. It uses no new dependencies. Only the authenticated user's final plain question can update the profile after a successful saved reply. Selection and learning are bounded and rule-based. Profile revisions prevent stale writes after deletion. Share and export operate on the original turn. Actual replies may restate private details. The two project README files now document usage, the approved logo, hardware evidence and the limitations of historical measurements.

Local checks on the working tree passed 87 Python tests and 55 Node tests with overlapping suites. The HTTP tests use a synthetic upstream. A separate extracted Linux x86-64 trial used verified dd325b1 binaries, a synthetic Q4 GGUF and the real Rust tokenizer and C++ worker. The prompt grew from 62 to 162 tokens with one preference and returned to 62 after deletion. This verifies context delivery only. The local browser launcher lacked the Chromium executable. Check the real browser job on the new commit. No new physical accelerator results or trained-model adherence claims.

For application pushes the bootstrap workflow compares both endpoints of the push. Known Studio, documentation and selected packaging changes can skip native matrices. An unknown path, missing diff base, PR or manual run uses the full suite. The gate requires every expected job outcome. Native package preview reuses one build per Linux architecture for both package formats. Signing previews follow repository tooling and policy changes. Performance runs follow native and benchmark paths. Use manual dispatch for independent reruns. Keep release qualification separate. Inspect the new commit's checks and any automatic PDF-only merge on main. No tag or deployment.

### Verified account memory checkpoint

All four triggered runs passed on [f4bfb15](https://github.com/desalvo/stratotensor/commit/f4bfb15e556462cf031e7b1718ab93000dc1778e). [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50344077292) selected the Studio scope and passed its gate and handoff. The [browser job](https://github.com/desalvo/stratotensor/actions/runs/50344077292/job/155303986007) passed new-chat recall, pause, edit, deletion, RAG and mobile sharing with a synthetic upstream. The [package workflow](https://github.com/desalvo/stratotensor/actions/runs/50344077171) reused builds for DEB and RPM on Ubuntu x86-64 and ARM64 and passed OCI. All 28 package checksums matched. The extracted AMD64 DEBs passed the managed memory HTTP/CLI test and native server checks with actual Rust and C++ tools on a synthetic fixture. The [hosted kernel comparison](https://github.com/desalvo/stratotensor/actions/runs/50344077145) was the quick run only.

The [documentation workflow](https://github.com/desalvo/stratotensor/actions/runs/50344077061) produced [d1dac3a](https://github.com/desalvo/stratotensor/commit/d1dac3aeae7d41d1fa8b747f98b0d95a4429598b). Only six PDFs and their three metadata files changed. Verified all six checksums and the new section in both user guides. The portable kit uses the f4bfb15 application with unchanged binaries from the [dd325b1 trial](https://github.com/desalvo/stratotensor/actions/runs/50331539043). The current extracted x86-64 kit passed the synthetic Q4 test. ARM64 and Apple Silicon binaries were verified by digest, without repeating their execution here.

ST-09 remains open. Test on trained weights with an independent preference adherence set and short-context failure cases. Keep numerical QA and physical Proxmox, AMD, NVIDIA and NPU qualification separate. No release, tag or deployment. This subsequent record changes only handoff material.

## Managed CPU training and direct document reads

The [CPU reference](cpu-training.md) trains a single-head Transformer from scratch and supports full continuation, rank-two LoRA and packed 4-bit base adaptation. The plugin starts disabled. Authenticated owners can submit, monitor, stop, resume, sample, download and delete jobs. Plaintext data is stored separately from personal memory. Disable and restore pause work. The managed runner assumes one server and a local POSIX filesystem. Larger model import, GPU training and cluster scheduling remain open.

Local checks passed 93 Python and 56 Node tests with overlapping coverage. Finite differences check gradients for every weight matrix. A stopped and resumed 320-step job matched uninterrupted optimization history and the entire checkpoint digest on the same host. Both station values (28 and 43) were retrieved by literal template from the test text. Keep the 0/2 model-only score in the portable record.

The 86% implementation estimate adds one point each for training from scratch, adapting a completed checkpoint and operating private jobs. Revisit it when scope changes. Release decisions require [acceptance evidence](rc-criteria.md). The optional real-model panel uses the [memory-panel] commit marker on a native package build and measures fresh requests, explicit name corrections, conflicting instructions, context exhaustion and deletion.

## Training verification and memory selection

All three workflows succeeded at babf769. Studio used the scoped application path including the 390 px checkpoint download. The documentation merge 204082d changed only six PDF publications and metadata. Verified all 32 SHA-256 entries from the x86-64 and ARM64 DEB and RPM sets at early.48, plus an actual managed training test on the extracted amd64 DEBs. The OCI smoke passed. See [CPU training results](../.handoff/cpu-training.md).

The [first paired run](https://github.com/desalvo/stratotensor/actions/runs/50348224836) on pinned SmolLM2-135M-Instruct Q4_K_M mentioned the correct fictitious name in 4/4 personalized replies and 0/4 control replies. The exact name-only score was 0/4 for both. Median paired HTTP latency increased by 130.367 ms. A conflicting instruction exposed over-selection of the user's name. Restricted name notes to direct requests and added explicit single-turn bypass phrases. Existing early.48 server packages predate this change. Local suites passed 94 Python and 56 Node tests. A [memory-recheck] push requests a short real-model run using a successful main package with matching compiled inputs.

## Verified profile selection

[Scoped CI](https://github.com/desalvo/stratotensor/actions/runs/50349245587) passed at c13e5b5. [Measured outputs](../.handoff/personalization.md) include all four pairs, context exhaustion and a deliberate conflict. No name note reached the conflicting prompt. The model still missed the requested word. Direct requests retained all four correct name mentions, with 0/4 exact name-only replies. The median paired increase was 133.683 ms. Keep instruction following and larger bilingual workloads open. Do not equate name matching with general preference adherence.

Reusing the package decoder avoided rebuilding native artifacts for changes confined to the server's note selection. For the portable kit, use Studio, Python and CLI from the latest main with unchanged binaries from the [dd325b1 trial](https://github.com/desalvo/stratotensor/actions/runs/50331539043). The current application is newer than the early.48 server package. No signing, physical GPU, NPU inference, large-model training or cluster qualification was performed.

## Exact field batches and architecture handbook

Managed RAG accepts 1–16 templates and reconstructs and checks authorized sources once, retaining independent match status and offsets. Tests verify a single scan, absent and ambiguous fields, Unicode provenance and account isolation. The estimated implementation progress is 87%, one point above the previous cycle for the completed functional tranche. No points are assigned to documentation. The architecture handbook is generated from a bilingual chapter corpus with formulas, diagrams, measured benchmark tables, charts and source hashes. A documented source inventory highlights changes for editorial review. The documentation workflow renders and publishes individual PDF and HTML files. Hardware, large-model, distributed and multimodal RC requirements remain open.

## Handbook publication

[Scoped Bootstrap CI](https://github.com/desalvo/stratotensor/actions/runs/50353474667) and [documentation / Pages](https://github.com/desalvo/stratotensor/actions/runs/50353474693) passed on ffa8ffa. The verified PDF-only merge 905de9d includes eight individually downloadable PDF files and source inventory metadata. All eight SHA-256 checksums match the exact CI artifact. Both architecture editions comprise 44 portrait A4 pages, 18 thematic chapters, a glossary, equations, conceptual diagrams, measured benchmark plots, tables, official illustrative cover and same-commit static Studio screenshots. No new historical benchmark samples or accelerator tests were claimed. [HTML and PDF index](https://desalvo.github.io/stratotensor/). A change in the source files automatically regenerates the handbook and records changed hashes by chapter. Editorial review is necessary for semantic changes; maintain both languages in the same commit when practical.

Local regression coverage: 95 Python and 56 Node tests. The RAG batch test observes exactly one source scan for multiple fields and verifies result order, ambiguity, missing values and Unicode spans. The managed tests verify cross-account isolation and mutually exclusive request keys. This is a functional improvement, not a measured wall-clock speedup. Production hardware and larger-model gates remain outstanding.

## External Studio chat and PDF layout

ST-18 exposes authenticated text chat on the existing control server. See [client contract](ollama.md). No independent worker port, model provisioning or non-text tools were added. Local verification passed 95 Python and 61 Node tests with overlapping coverage. Using the native Linux CPU decoder and synthetic Q4 fixture derived from tests/decoder_bridge.py, managed JSON and NDJSON both returned five identical tokens. This checks transport parity only. Next validate actual third-party clients and larger-model behavior.

ST-19 removes forced section breaks and places desktop and narrow screenshots on a shared plate. The shared renderer checks at least 55% vertical frame use after the cover, including images and tables. Archived performance records were reused unchanged. No benchmark or hardware qualification was run for this documentation change.

Verified dd623637e013d50882bdbd0851200623f75ba9e2 in [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50356626169) and [Documentation](https://github.com/desalvo/stratotensor/actions/runs/50356626177). [PDF-only merge](https://github.com/desalvo/stratotensor/commit/ba050e1d29b1d771334813fc6d37979d4fc7883f) matches all eight artifact checksums. [Pages](https://desalvo.github.io/stratotensor/) deployed. 12/19 recorded tasks done, including publications. This is separate from the implementation estimate.

## Integrated Studio Server RPM

ST-20. [Installation IT/EN](../rpm/README.md). [EL10 RPM CI](https://github.com/desalvo/stratotensor/actions/runs/50361120692) and [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50361120746) passed on b2cceb3. Artifact 17254802835, stratotensor-studio-server-0.1.0-0.early.1.el10.x86_64.rpm, SHA-256 dbbdf093e33bed777b5b27eae7d1cd8eb3ac58bd709751dce0a4f30f97654d7d. Unsigned development build. CPU native binaries compiled on Ubuntu 24.04, packaged and installed with DNF inside Rocky 10.3. Verified rpm -V, non-root launcher, web page, anonymous denial, login and SmolLM2 CPU chat. Offline systemd syntax verification only. The new unit uses port 8765 and a separate state directory. Avoid running the old read-only service on the same port. Next verify interactive initialization, service lifecycle, device access and HIP on the target Proxmox guest. No performance reruns or RC designation.

## Early server RPM and first installation

ST-21. [RPM build and publication](https://github.com/desalvo/stratotensor/actions/runs/50368599521) and [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50368599770) passed at a3ada462dbf1f3c3fcc0e335bce569467b0697bf. [Channel](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early) contains stratotensor-studio-server-0.1.0-0.early.3.el10.x86_64.rpm, SHA-256 c7df087c62d40656e84dd20f457ca1563a49bd09bdb25dc4ffa270308fbc3ea2. The owner authorized unsigned early assets with individual digests. The build job installs and reinstalls the package on Rocky Linux 10, verifies private initial credentials, authenticates with the generated password and runs CPU chat. The main-only publication job checks the digest and downloads the uploaded assets again for byte comparison. See [installation](../rpm/README.md). Fresh installs with a new database and live systemd enable the service at boot and request nonblocking startup. Upgrades, reinstalls with existing data and offline image installations do not start it. The five activation decision cases were tested with mocked systemctl. Local systemd-analyze verify and an offline systemctl enable and is-enabled check passed in an isolated root. The CI container runs the actual installed server as the service user, without a running systemd manager. Early.2 at 75de04d passed the first publication run 50368159301 and used manual service startup. Signing and a persistent DNF metadata feed remain open. No stable publication, hardware qualification or progress increase.

## Signed early DNF channel

ST-22 · [Live Rocky install](https://github.com/desalvo/stratotensor/actions/runs/50376376735) on 3fe3a69d02b5208dbc5b62a374e78a8784ace33c from the public HTTPS endpoint. Signing revision 3ca5d165d4d262160f921d3839af7d3e67ba9d6e. [Signing and Rocky transactions](https://github.com/desalvo/stratotensor/actions/runs/50375853334), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50376019867), [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50375853135) and [disposable integration test](https://github.com/desalvo/stratotensor/actions/runs/50375853501). Initial signing failed because of missing key material and an invalid fingerprint. The subsequent environment check and protected signing passed. Public key fingerprint E75546DC4FA8BFBFFFF915FBF29DD42FB7AF229E. See [install guide](../rpm/README.md). GPG checks cover packages and metadata. The test changes the repository URL to a local mounted mirror in Rocky 10, verifies install, upgrade, rollback and database preservation. The separate Pages build checks the archive against the signing job digest and verifies the OpenPGP manifest before publication. No new application benchmarks. No stable or APT channel. Future tasks include key rotation, retention, expiry and live LXC qualification.

## ST-22 · DNF rejection tests

Rocky Linux 10 installed Studio from the signed public early feed and rejected modified repository metadata and a damaged release RPM payload. [Public installation and negative controls](https://github.com/desalvo/stratotensor/actions/runs/50376876496) and [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50376876442) passed at 860473b057a0a8de60041ca0dabba320b8db6455. The test appends an XML comment without changing the detached signature, flips one payload bit in a local copy, checks the failure reasons and verifies installed files. No signing key access or feed changes.

## ST-23 · Studio external name

Studio early.4 supports an admin-managed external HTTPS origin, IPv4 proxy trust and direct TLS client ranges. Rocky public DNF install and Chromium proxy login and revocation passed. [Configuration and recovery](../rpm/README.md). [RPM](https://github.com/desalvo/stratotensor/actions/runs/50379143086) and [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50379143151) on 76e503ba0ffce2d4ca13439f6574f43759b2ce7a. [Signing and rollback](https://github.com/desalvo/stratotensor/actions/runs/50379390444) and [Pages](https://github.com/desalvo/stratotensor/actions/runs/50379552000) at 682e0abe64983644603f4a47fc2927654e638b98. [Public Rocky install and tamper checks](https://github.com/desalvo/stratotensor/actions/runs/50379819692) and [Chromium](https://github.com/desalvo/stratotensor/actions/runs/50379694019) at 1a9ea1a4078413c4e353cc0b787c4b34b9b0c396. The proxy fixture terminated TLS with a disposable self-signed certificate. The direct TLS test checked its certificate and rejected forwarded headers. The browser test checked login, settings and new request denial following revocation. Existing streams are not terminated by an origin change. Verify real proxy source IP, certificate, firewall, live LXC systemd and GPU separately. No stable publication or benchmark claim.

## ST-24 · Studio process and Kubernetes HAProxy Ingress

Signed early.5 names the Studio web and API process stratotensor. Documented Kubernetes HAProxy Ingress with legacy Endpoints, EndpointSlice and actual TCP peer discovery. [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50386525010) and [Rocky](https://github.com/desalvo/stratotensor/actions/runs/50386525066) verified a22d4ba56da79bd78ea85e12365aec11147dbaf0. [Signing](https://github.com/desalvo/stratotensor/actions/runs/50386753335), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50386903870) and [public install](https://github.com/desalvo/stratotensor/actions/runs/50387088873). [Deployment notes](kubernetes-haproxy.md) at 9a562be13bdccfff2300323f1d55e006be69bddb. YAML parsing, cross-resource port and label checks, two trusted peers and untrusted peer rejection were tested locally. Validate admission, effective headers and post-NAT addresses on the target cluster. No hardware or RC progress claim.

## ST-25 · Studio root URL

Studio early.6 redirects GET and HEAD on / and /web to /web/ using a relative 307 after peer and origin validation. API and headless routes remain isolated. [Chromium](https://github.com/desalvo/stratotensor/actions/runs/50388788853) and [Rocky](https://github.com/desalvo/stratotensor/actions/runs/50388788905) verified fccc24ae21c2daa9de973196749d8cb07890a455. [Signing](https://github.com/desalvo/stratotensor/actions/runs/50388977989), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50389249766) and [public install](https://github.com/desalvo/stratotensor/actions/runs/50389473776). Use GET /api/v1/status for probes requiring HTTP 200. No ingress rewrite required. Earlier builds need /web/. Target Kubernetes and physical hardware remain untested.

## ST-26 · Studio model selection and generation rate

Signed early.8 opens Overview for all roles. Studio supports verified server downloads, per-chat model and CPU thread selection and timed generation including prefill. [Chromium](https://github.com/desalvo/stratotensor/actions/runs/50397219792) verified both titles, admin and reader landing, thread selection and benchmark rendering with synthetic input. [Rocky](https://github.com/desalvo/stratotensor/actions/runs/50397219794) verified real benchmark and streamed chat for 135M Q4_K_M at one CPU thread, 135M Q8_0 at two and 360M Q4_K_M at three. The first run failed on a missing ChatML system message, corrected at fe6902ab7c71f657e0bad16ce6e05ac7638b65f1. [Signing](https://github.com/desalvo/stratotensor/actions/runs/50397514216), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50397687413) and [public install](https://github.com/desalvo/stratotensor/actions/runs/50397867323). Downloads are admin-only and SHA-256 checked. The CPU range is 1–8 per request. Keep capacity for the primary and one cached additional worker. Model install and generation are serialized. Arbitrary Hub models, multi-GPU and physical accelerator validation remain open. No RC estimate change.

## ST-27 · Devices and model sources

Signed early.9 adds admin HF GGUF imports, service-visible CPU thread scaling, selectable qualified hybrid GPUs, local OpenAI-compatible and Lemonade chat and per-device benchmarks. NPU execution requires an external loaded model. Physical accelerator qualification and wider architecture coverage remain open.

[Rocky](https://github.com/desalvo/stratotensor/actions/runs/50401557768) built f74b76cefa2bd18a38577fef079efb1aa2639d92 and checked three SmolLM2 variants with 4, 2 and 3 CPU threads, a real pinned HF import, local HTTP fixtures and refusal of a simulated NPU to CPU switch. [Signing and rollback](https://github.com/desalvo/stratotensor/actions/runs/50401772000), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50401907281), [public install](https://github.com/desalvo/stratotensor/actions/runs/50402124022) and [portable trials](https://github.com/desalvo/stratotensor/actions/runs/50401557849) passed. The first strict build rejected mixed signedness in the new test. 6d587abf96bb01735c2b4d8e1072edbd1f821d02 fixes the test bounds. [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50401824378), [native packages](https://github.com/desalvo/stratotensor/actions/runs/50401824191) and [comparative run](https://github.com/desalvo/stratotensor/actions/runs/50401824332). Local C++ passed with nine threads. The repeated benchmark example was tested with a loopback fixture.

Studio caps CPU requests by affinity and cgroup v2. Direct decoder profiles retain compatibility with 1–8 on small hosts. Only approved admins can install public ChatML GGUFs (1 GiB, 16 imports). Provider replies are aggregate, cancellation may wait for completion. Provider timing includes the API round trip. Lemonade labels are self-reported. Collect real Strix Halo and ARM64 GB10 results with device counters, check larger weights and broaden tokenizer support before claiming wider compatibility. No RC estimate change.

## ST-28 · Bundled Qwen runtime on Rocky 10

Signed early.11 bundles a private llama.cpp OpenAI-compatible CPU provider in the Rocky 10 Studio RPM. Qwen2.5 0.5B Instruct Q4_K_M and Qwen3 0.6B Q8_0 are admin downloads with SHA-256 checks and per-chat CPU thread controls. [Initial CI](https://github.com/desalvo/stratotensor/actions/runs/50404479652) at 71dd8a88037ffdd40dd73f6c56a5a1f8c92af420 passed the cross-platform build. RPM packaging rejected mixed absolute and relative license paths. [Isolation tests](https://github.com/desalvo/stratotensor/actions/runs/50404739107) at c8a57019a070168f069056dc7837c53666fe33b0 confirmed Unix socket cleanup, worker reuse, digest and device rejection. [Rocky](https://github.com/desalvo/stratotensor/actions/runs/50405222584) tested the corrected build ef8ee2736b6b3fb7e5576f2a57459fa12e47deb2. One 32-token run on four CPU threads measured 35.32 tokens/s for Qwen2.5 and 29.51 for Qwen3 including the local completion call after worker startup. These are CI smoke results only. [DNF signing and rollback](https://github.com/desalvo/stratotensor/actions/runs/50405960257), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50406101094) and [public install](https://github.com/desalvo/stratotensor/actions/runs/50406320046) passed.

The x86_64 RPM builds ggml-org/llama.cpp b13414 at ce8635e3eeda898d63529232e5c8da116b92b875 and retains upstream notices. No public socket, account or external inference service is required for these entries. Keep the weights separate and check each license and digest before extending the catalog. Generic HF imports still use the native decoder. Lemonade and NPU drivers stay external. No new GPU/NPU qualification or RC estimate change.

## ST-29 · Qwen variants and serving path comparisons

Signed early.12 adds large Qwen3 and sharded Qwen4 text variants, background downloads and provider comparisons. Qwen3 4B was tested on Rocky 10 with Studio, standalone llama.cpp and Ollama. Qwen4 execution and real vLLM measurements remain open. [Browser and builds](https://github.com/desalvo/stratotensor/actions/runs/50407778367) and [Rocky](https://github.com/desalvo/stratotensor/actions/runs/50407778368) at 7c40af1d340219162380c99b662159830be37cd5 covered the new selector, comparison UI, Qwen3 4B download, benchmark and chat. [Signing](https://github.com/desalvo/stratotensor/actions/runs/50408446373), [Pages](https://github.com/desalvo/stratotensor/actions/runs/50408579299) and [public install](https://github.com/desalvo/stratotensor/actions/runs/50408813767) passed. [Comparison](https://github.com/desalvo/stratotensor/actions/runs/50408499061) at 04e72f689bddc370002bca01c80c7003d0608d15 measured 7.081, 7.029 and 7.873 tokens/s respectively on Qwen3 4B Q4_K_M with four CPU threads. One warmup excluded, three runs per engine, same GGUF. See [measurements](../rpm/README.md) and [plugin decision](accelerators.md).

Large downloads resume after reselecting a variant. Verify disk, memory, all three shard digests, loaded architecture and output on a capable host before claiming Qwen4 validation. Text only. Qwen runs in the bundled CPU provider. Extend model-specific native kernels only with parity and measured benefit. No new accelerator or RC readiness claim.

## Native Qwen and LXC

Studio early.16 includes experimental Qwen3 4B Q4_K_M native CPU chat with block and digit16 beside bundled llama.cpp, administrator deletion of local models and partial downloads, HIP device-open diagnostics and an opt-in three-request CPU/GPU/Lemonade NPU benchmark. Keep llama.cpp as the Qwen default. Physical accelerator validation, single-model heterogeneous scheduling and performance leadership remain open.

Rocky 10 verified removal at 01c194e. The a0150f9 build returned HTTP 503 on native model load. Removing duplicate temporary-file cleanup in 1c2f017 fixed the packaged test. The browser test now waits for catalog readiness and exercises deletion cancellation and confirmation. Bootstrap, native Qwen smoke and native packages passed at 3c2bbfb. The experimental digit16 path in that source is separate from the block path in early.15.
All six push workflows at f91c183 passed. Verified early.16 signed DNF upgrade, rollback, database preservation and installation from the public Pages feed with RPM and metadata checks enabled.

The real Qwen3 4B Q4_K_M native smoke at 99ac6e7 used 512 context positions, tied embeddings and 128-wide heads with learned per-head query/key RMS scaling fused into RoPE. The four-thread block plan and one-thread serial plan emitted [19, 151645] for the addition question. Wall times excluding load were 9.76521 s and 54.0763 s for the prompt and two output IDs including EOS. Thread count and prefill strategy both changed. One arithmetic answer does not qualify the tokenizer or semantic quality.

At 1c2f017 the installed early.15 RPM on Rocky 10 generated 32 tokens on four threads at 1.209 tokens/s with native block decoding and 7.795 tokens/s with bundled llama.cpp. Native measures prefill plus generation. The provider includes local API time. Both completed streamed chat. No single-model split across devices is enabled.

The separate Rocky comparison at 3c2bbfb on Qwen3 4B Q4_K_M measured native block 1.210 and native digit16 7.355 tokens/s with equal output IDs for one 31-input/32-output prompt over three warm runs, a 6.08× gain for an additional 3,237,806,080 bytes. Median local API rates were 7.015 for the early.13 bundled worker, 6.925 for standalone llama.cpp and 7.820 for Ollama. Timing, context capacity and cache policies differ. No vLLM result or general superiority claim.

The installed early.16 smoke at f91c183 measured block 1.289, digit16 8.012 and included llama.cpp 9.430 tokens/s in single 32-token calls on a different runner. Both native profiles streamed chat. The Rocky test verified removal of an imported GGUF, the local 4B model and a smaller preset. Local tests covered symlinks, active downloads and insufficient memory. A synthetic browser session covered dismissing and accepting removal. The simultaneous request test used simulated devices only.

Physical qualification remains open. Run --detect under the service account and collect GPU projection evidence and independent XDNA counters on the same host. Repeat separate and simultaneous requests under matched load. Do not equate reported provider placement with proof of NPU work. See the [RC roadmap](ROADMAP.md) and [operating guide](accelerators.md).

[Run 50438727923](https://github.com/desalvo/stratotensor/actions/runs/50438727923) · [Run 50438909627](https://github.com/desalvo/stratotensor/actions/runs/50438909627) · [Run 50439469542](https://github.com/desalvo/stratotensor/actions/runs/50439469542) · [Run 50439469533](https://github.com/desalvo/stratotensor/actions/runs/50439469533) · [Run 50439686394](https://github.com/desalvo/stratotensor/actions/runs/50439686394) · [Run 50439686442](https://github.com/desalvo/stratotensor/actions/runs/50439686442) · [Run 50440302286](https://github.com/desalvo/stratotensor/actions/runs/50440302286) · [Run 50440302288](https://github.com/desalvo/stratotensor/actions/runs/50440302288) · [Run 50440302296](https://github.com/desalvo/stratotensor/actions/runs/50440302296) · [Run 50440910927](https://github.com/desalvo/stratotensor/actions/runs/50440910927) · [Run 50441174677](https://github.com/desalvo/stratotensor/actions/runs/50441174677)

## ST-34 · Shared GPU

Studio early.17 adds render membership and device GID checks, native HIP/CUDA load budgets constrained by driver and system headroom, AMD memory reporting and pressure-aware routing for the default HIP chat. Explicit benchmarks stay pinned. Validate on a physical shared Strix Halo LXC before claiming throughput gains.

Runtime d2103ca passed Bootstrap and Rocky 10 packaging. The portable tests initially supplied only fixed projection receipts. At 27044c6 the tests also simulate the memory probe and reject mismatched receipts and exhausted reserves. Portable checks passed on Linux x86_64, ARM64 and macOS. Verified signed early.17 installation from public Pages.

Memory fixtures cover cgroup v2 ancestry, DRM client deduplication, unavailable counters, cooldown, budget mismatch and explicit device selection. Local C++ checks covered the host-side reserve comparison and syntax of both benchmark variants. No HIP/CUDA SDK or physical accelerator was available locally. Hardware verification remains ST-32. Validate render GIDs and actual device opens under the service identity. Compare default chat latency and recovery with simultaneous audio and Ollama traffic. Never count the estimate outside native workers as a per-process measurement.

[Run 50478492286](https://github.com/desalvo/stratotensor/actions/runs/50478492286) · [Run 50478492349](https://github.com/desalvo/stratotensor/actions/runs/50478492349) · [Run 50478657003](https://github.com/desalvo/stratotensor/actions/runs/50478657003) · [Run 50478656961](https://github.com/desalvo/stratotensor/actions/runs/50478656961) · [Run 50478657024](https://github.com/desalvo/stratotensor/actions/runs/50478657024) · [Run 50478656998](https://github.com/desalvo/stratotensor/actions/runs/50478656998) · [Run 50478980056](https://github.com/desalvo/stratotensor/actions/runs/50478980056) · [Run 50479220870](https://github.com/desalvo/stratotensor/actions/runs/50479220870)

## ST-35 · Studio chat

Studio separates Chat from Chat options. Administrators persist a 1 to 1024 token default (initially 512) in Settings. Managed chats refresh the default at send time. Native Studio context is 2048 tokens. Image and audio uploads require an explicitly configured provider.

Runtime 60b46d2 passed Rocky 10 packaging, portable trials and native Qwen3. Bootstrap passed at 6e282f1 including browser, provider and CPU tests. English guide pagination was corrected at 9056696. Verified signed early.18 installation from public Pages.

The browser smoke changes 640 to 768 during an existing session, selects 128 on mobile and checks a synthetic image upload through the control proxy. Python tests check private state reload, rejected values, provider allowlists, inline audio and image framing with a mock backend. Initial CI findings included a stale 257 rejection test, a hexadecimal privacy marker that could match random IDs, mobile navigation after returning to Chat and a short final PDF page. All were corrected. The legacy external adapter remains independent. Length is separate from reasoning effort. Next verify actual perception on local multimodal endpoints, long generation latency against deadlines and usable remaining context with RAG on the shared LXC. No physical device or live media model qualification.

[Run 50481005536](https://github.com/desalvo/stratotensor/actions/runs/50481005536) · [Run 50480641361](https://github.com/desalvo/stratotensor/actions/runs/50480641361) · [Run 50480641301](https://github.com/desalvo/stratotensor/actions/runs/50480641301) · [Run 50480641384](https://github.com/desalvo/stratotensor/actions/runs/50480641384) · [Run 50481204571](https://github.com/desalvo/stratotensor/actions/runs/50481204571) · [Run 50481312508](https://github.com/desalvo/stratotensor/actions/runs/50481312508) · [Run 50481522022](https://github.com/desalvo/stratotensor/actions/runs/50481522022)

## ST-36 · HIP SDK

Studio early.19 resolves HIP SDKs in /opt/rocm, versioned /opt/rocm-* and /usr. A custom ROCM_PATH pins the root. Ambiguous choices stop HIP qualification. See access.hip_sdk in --detect. Compiler and SDK changes invalidate the build cache.

14 local discovery tests passed including simulated compiler calls. Portable, Bootstrap, Rocky and public signed DNF checks passed. Actual gfx1151 compilation still needs the target SDK and service account. Reported EL10 LXC has ROCm runtime 7.2.4, LLVM and g++ but lacks hipcc. Install matching rocm-hip-runtime-devel and hipcc inside the container. Preserve device group access and shared ROCm links. Run IDs 50482131158, 50482131190, 50482131173, 50482796862, 50483071778.

## ST-37 · GCC 14

EL10 HIP host build fixed in early.20. Both objects tested under stratostudio. On gfx1151 check projections and Auto timing next. See state.json for CI.

## ST-38 · Hybrid inference

See root HANDOFF.md for the early.20 baseline and early.21 field checks. ST-32 remains open.

## 2026-12-19 · ST-39 / ST-40

Base f71f5b9e65ad3d1b05bed1722abdbc209fe53178. Tiled native GPU prefill, bounded Qwen3 offload, targeted CPU/GPU comparison, managed public page retrieval, local site search and dynamic read-only web templates. Local CPU simulation passed 11 projection layouts and 10 prompt lengths. 39 Python tests passed, one Unix socket fixture was denied by the sandbox. CI pending. Physical gfx1151 latency, Qwen pairing, live web reads, general indexing and authenticated connectors remain open.

## ST-41 · 2026-12-19

Hardware now labels the sampled native model above its GPU weights, workspace and budget. Startup device selection is separate and identifies SmolLM2. Overview shows the same sampled model. Model identity travels with the sampled worker. No native identity is inferred for external providers. Field report on early.22 showed 2375.2 MiB of HIP weights, 32 generated in 10.882 s and 15656 projections. Keep startup timings separate.

## ST-42 · 2026-12-19

Studio restores a validated session on same-tab reload. Single benchmarks reconnect by job ID, including after reload. Comparison samples use the same short requests. The generic browser network error does not isolate the original failure. Reload requires the tab handle, the matching HttpOnly cookie, the same control process and the original active account session. Login lifetime is unchanged. Completed results stay in process memory for five minutes. A comparison series is not restored after reload.

## ST-43 · 2026-12-19

GPU row blocks reuse weights for up to eight prompt positions. Decode specializes Q4_K and Q6_K. Benchmarks separate activation upload from kernel launch through readback and retry browser aborts with the original job ID. Local CPU simulation passed 11 layouts and partial tiles with ASan/UBSan (leak detection unavailable). 28 Python tests passed. Synthetic fetch abort and timeout recovery passed. Device compilation, physical timings and Safari validation remain open. See docs/accelerators.md for the operator measurement.

## ST-44 · Wave32 trials and mapped results

Per-shape wave32 trials preserve K accumulation order. Strix Halo can map output and report launch through synchronization separately from host staging. User baseline on gfx1151 with early.25 measured Qwen3 4B at 5.68 tokens/s with 5011.6 ms in kernel plus readback versus digit16 at 19.80 tokens/s. SmolLM2 reached 51.06 versus 167.61. Repeat warm comparisons on device and check token parity before recommending HIP over CPU.

## ST-45 · Private llama.cpp HIP benchmark

Add an offline ROCm build helper and benchmark-only private llama.cpp HIP profiles with full layer and model buffer checks for qualified gfx1151. Compare the same GGUF with separate warmups and medians. See rpm/README.md. Test Qwen3 4B Q4_K_M and SmolLM2 on physical hardware. Keep native timing separate from API round trips. Evaluate packed activation dot products with explicit quality checks before changing default precision.

## ST-46 · Prebuilt gfx1151 workers

Build and package gfx1151 llama.cpp, native decoder and probe on EL10. Use hardware half conversion and tune full prefill tiles on gfx1151. The RPM supersedes the manual ST-45 build. Verify the signed package and collect warm hardware comparisons on Strix Halo.

Link native gfx1151 host objects against the HIP runtime without embedding the builder SDK path. Run 50530393289 compiled llama.cpp HIP and the native workers but Rocky rejected versioned RUNPATH on bench and decoder. Package checks remain mandatory.

## ST-47 · HIP startup diagnostics

Check llama.cpp HIP device visibility and runtime dependencies, use the enumerated device for launch and placement checks, and show bounded errors in benchmark results. The owner reported HTTP 503 with SmolLM2 on early.29. The legacy error discarded the cause. Verify on Strix Halo and capture the GUI result. RPM CI additionally loads the pinned model through the HIP-linked server with offload disabled on the CPU runner.

Enable b13414 trace level for mandatory HIP layer and model buffer evidence. Check legacy and current verbosity with the packaged HIP server on SmolLM2. The owner confirmed ROCm0 with 114679 MiB free. Device visibility alone cannot establish offload.

## ST-48 · Dynamic GPU packages

Split native and llama.cpp GPU workers into four EL10 plugin RPMs with runtime dependencies, versioned discovery, independent benchmarks and signed DNF distribution. See rpm/README.md. Native startup workers stay resident until restart. Validate the AMD and NVIDIA builds and collect physical device tests. The GB10 portable target is separate.

## ST-49 · GPU chat and NPU workers

Use pinned llama.cpp GPU offload for Studio chat and benchmarks, add mapped HIP inputs and fused accumulation, fix CUDA routing and ship an isolated Lemonade NPU plugin. The experimental native engine remains selectable. Upgrade with explicit GPU packages. The NPU adapter requires a configured local provider and does not implement native XDNA dispatch. Validate real hardware separately.

## ST-50 · Direct ggml integration

Link independent StratoTensor HIP and CUDA inference workers directly against pinned llama and ggml, with isolated state, device receipt checks and per-request timing. Test via the StratoTensor ggml device in Chat or Benchmarks. Use the same weights and compare with the separately packaged llama.cpp server. Direct SmolLM2 CPU checks and physical GPU results are different evidence.

## ST-51 · DNF plugin visibility

Deliver the seven accelerator plugins through a signed release configuration upgrade and validate migration from the pinned bootstrap. Build 34 (50547724741) packaged all eight RPMs. Two direct ggml requests on SmolLM2 passed on CPU. The first DNF test (50550847639) failed because release 1-1 excludes plugins. Run dnf upgrade --refresh stratotensor-release-early first. Physical GPU performance remains unverified.

## ST-52 · lemonade-el10

Build Lemonade 2026.51.5 from pinned sources as a standalone Rocky 10 RPM with a loopback service and client. Public DNF for Early.34 passed run 50554884086. New server build and daemon validation pending before plugin integration. No physical NPU test.

Fix nested dependency license collection and pin the five source archive SHA-256 digests observed in the first Rocky build. Lemonade build 50555933939 failed in RPM prep because nlohmann/json LICENSES is a directory. Patched; repeat build and daemon validation pending. Public Early.34 DNF passed 50556123867. No physical NPU test.

Integrate the pinned Lemonade server RPM into Studio Early builds, make it an automatic NPU plugin dependency, gate signed DNF inclusion on tested artifacts, and verify daemon loopback and adapter health. Bootstrap, documentation and native preview passed b750a9b; public Early.34 DNF passed on 499aaf7 (50557395625). Standalone Lemonade run 50557213933 is in progress. Local DNF-selection regression 3/3 and shell/YAML/UAHP checks passed. Studio worker suite 17/20 passed; three Unix-socket tests cannot start in this sandbox (AF_UNIX denied). Integrated RPM, signed feed and physical NPU validation pending.

Correct the integrated workflow to build Lemonade as a normal prerequisite job, keep public tamper checks before bootstrap migration, and reflow bilingual manuals without reducing page-use requirements. Early.35 run 50557931811 skipped EL10 after the reusable job did not start; direct job replaces it. Public DNF 50557931787 failed because the negative reinstall followed a bootstrap upgrade; transaction order corrected. Early DNF 50557931814 and Bootstrap CI 50557931803 passed on 2ba139d. Documentation preview 50557931817 failed page-use check; both language manual and architecture renderers now pass locally with dimension-only fixtures (not publication evidence). Standalone Lemonade run 50557213933 still compiling. Integrated release and physical NPU pending.

Verify bootstrap, public signed DNF and bilingual PDF rendering on f4f205f; track fresh Early.36 compilation and eventual signed publication. Bootstrap CI 50558290669 and public Early DNF 50558290631 passed for f4f205f. Documentation preview 50558290762 rendered actual captures successfully and merged only PDF publications and metadata at 210c867; Pages deploy still pending when checked. Integrated Studio RPM Early.36 run 50558290640 has Lemonade and CUDA build jobs in progress; EL10 and signed publication remain dependent on successful compilation and daemon/integration checks. Standalone Lemonade run 50557213933 still compiling. No new RPM availability, physical NPU or HIP performance claim.

## ST-53 to ST-56 · Sparse training, chat and GPU limits

Add sparse MoE CPU training from scratch and adaptation, Qwen4 llama.cpp profiles with managed MCP retrieval, hardware-based GPU limits in Settings and bilingual architecture chapter 19. Local Python discovery passed 132 of 135 tests. The host rejects AF_UNIX sockets, blocking three private server tests. All 65 Node tests passed. C++ syntax and bilingual publication layout checks passed using local layout fixtures. Remote verification pending for the new source. Early.36 build 50558290640 belongs to f4f205f, separate from MoE.

[Instructions, sources and measured losses](moe.md). The managed reference has a learned top-2 router and 4 or 8 experts. The optional CLI uses a separate NPZ format and configurable multi-layer FP32 byte model. No Qwen weight import, GPU training or foundation quality claim. Server-side MCP uses the authenticated read-only knowledge tool. Verify three shard digests, real tokenization, citations, physical placement and startup worker memory on the target systems. For changes to the GPU cap, reload the secondary engine and restart the primary service as documented. No external provider is constrained by this local worker setting.

Italiano · Le prove sintetiche verificano calcolo, gradienti e ripresa del training. Restano da qualificare Qwen4 reale, esecuzione su acceleratori e trasferimento su dati indipendenti. L’operatore può lasciare il limite GPU automatico oppure ridurlo in Settings. La memoria condivisa non si somma alla VRAM.

## ST-57 · NPU and large-model Early

Manage supported AMD NPU backends and chat models through Lemonade, extend llama.cpp GPU profiles through Qwen3 32B and Qwen4 MoE, enforce installed sizes and gate the next Early on exact-source Bootstrap CI. Bootstrap CI 50560343670, portable, native packages, native Qwen3 and comparative workflows passed on bba79f0. PDF publications verified at 6ff4018. Pages retry found duplicate artifacts, now addressed with an attempt-specific name. Local Python tests passed 135/138 (three AF_UNIX tests blocked by the local environment), Node 65/65 and DNF preparation 3/3. Bilingual layout and YAML checks passed. Early.36 from f4f205f still building EL10 at last inspection. New build and live publication pending.

Implementation estimate 88 to 90 for sparse CPU scratch training and transfer, managed MCP retrieval, configurable GPU admission and tested large-model routing. No credit for unqualified physical execution, documents or release publication. Separate backlog count is the fraction of tasks marked done.

The optional server-side adapter restricts maintenance to the administrator, local catalog and supported backends. New backend or model downloads require confirmation. Use the same model on CPU and GPU where available. Record NPU or hybrid placement reported before and after generation and compare against independent device activity. Inspect the signed configuration upgrade and run the live DNF tests before advertising the feed.

Italiano · Il supporto disponibile dipende dai backend esposti da Lemonade. I pesi GGUF di Qwen4 usano llama.cpp. Per la NPU occorre un formato compatibile. Restano aperti la verifica fisica e il collaudo del canale firmato.

## ST-58 · Adaptive placement and XDNA evidence

Add optional CPU + GPU auto-fit for catalogued large Qwen GGUFs, extend cold-load deadlines, test local Lemonade generation from Studio and measure service-scoped Linux XDNA activity. Bootstrap 50561731598 and documentation 50561731635 passed for 9bea3b5. Verified all eight PDFs on ff475a7. Local ST-58 tests passed 66/66 Node and 25/28 private provider tests. Three fixture servers require AF_UNIX bind, denied here (EPERM). Bilingual layout passed with representative dimensions. Remote tests, Early publication and physical qualification pending. At this checkpoint EL10 early.36 and early.37 were still building.

Estimated implementation 91% from 90% for adaptive loading with bounded GPU evidence, verified generation lifecycle and device measurement code. No points for documents, publishing or physical qualification. Backlog completion is counted separately.

The fitter uses a single masked GPU. Driver availability minus the budget becomes the target margin. Host admission covers the full file set plus reserve. Check the real b13414 logs and verify peak memory externally. The NPU probe reads DRM ns for the local Lemonade service account only. Unavailable counters mean inconclusive. Keep the service isolated while measuring. No tested Qwen4 NPU or large-scale training claim.

Italiano · Misurare memoria e latenza sullo stesso GGUF con CPU, auto-fit e profilo completo dove possibile. Sul modello compatibile con Lemonade eseguire Test inference e la prova separata dei contatori XDNA. Il percorso GGUF è indipendente dalla NPU.

## ST-59/60 · Controlled transfer and evaluation

Train and evaluate multi-window CPU MoEs, compare controlled adaptation, cache incremental decoding, score private documents against parent jobs, and navigate to Chat options in the browser test before choosing hybrid Qwen. EL10 early.36 is public. Signed DNF install, metadata and package rejection, daemon inventory and automatic Lemonade dependency verified. On 216a0f9 the browser smoke failed by looking for the device outside Chat options. Its release gate must remain closed. Verified PDFs at 15e69d1. This checkpoint passed 66 Node and 24 focused Python tests and bilingual layout locally. New CI, RPM, signing and public checks pending.

Estimated implementation 93% from 91%. One point for measured MoE accumulation, transfer and cached generation. One for external scoring with access checks plus verified real plugin and daemon delivery. This is a qualitative implementation estimate, separate from backlog closure and RC evidence. No points for documents, CI launches or untested accelerator performance.

Local NumPy 2.3.5 tests on 11,944 scored bytes at 15e69d1 yielded 4.490 bits per byte for the base, 4.414 for same-corpus continuation and 4.151 for transfer. The 334,848-parameter CPU CLI measured 2.83–3.05× higher median decode rates in six comparisons within the original context. This says nothing about accelerator speed or real Qwen4 performance. Reproduce with OPENBLAS_NUM_THREADS=1 python3 -IB tests/moe_transfer.py.

Italiano · L’esperimento usa due documenti del progetto separati dai dati di training. I risultati riguardano il modello CPU di riferimento. La prova del pacchetto NPU ha verificato il demone reale senza pesi caricati. Per la RC servono ancora inferenza XDNA e Qwen4 con pesi reali.

## ST-61/63 · Direct ggml and local comparisons

Reduce greedy scores on the device in strato-ggml, reuse private chat KV continuations, rank comparable warm calls and test grouped native HIP quantization with separate submit and wait intervals. Public early.37 verified on Rocky including the daemon dependency. Early.38 correctly blocked. Bootstrap on 6f156ec passed. Current local checks passed 69 Node cases, 240 greedy reductions, quantization parity, bilingual handbook layout and real CPU ggml protocol tests. Python discovery passed 142 out of 145 with three private Unix socket startup errors in this environment. CI and signed publication for this change pending.

Qualitative implementation estimate 94 out of 100, up one point from 93 for demonstrated gfx1151 hardware startup and measured scoped prefix reuse with independent selection checks. Task counts are separate. No credit for unverified GPU speed, signing or RC qualification.

See [field measurements and settings](benchmarks-gfx1151.md). On a one-layer CPU fixture the direct worker reused 1031 of 1056 tokens. Median worker times were 2.55 ms with reuse and 33.01 ms without. Real GPU performance remains unmeasured.

Italiano · Le prove precedenti su gfx1151 confermano l’esecuzione di SmolLM2 e Qwen3. Ripetere i test sul nuovo plugin con verify, poi confrontare 0 e 1. Il riuso del prefisso richiede la stessa chat autenticata. I benchmark lo escludono.

## ST-64/66 · Selective reads and batched checks

Read routed experts on demand in reference generation, add an experimental Qwen4 cache profile, verify adaptive proposals in the direct ggml worker and compare low-rank maps offline. Public early.39 verified on Rocky. Bootstrap passed for 556b30b. Current local checks passed 70 Node tests, 8 reference MoE tests, five CPU ggml series, prediction checks and bilingual layout. Python discovery passed 145 of 148 with three private Unix socket startup errors in this environment. CI and signed publication for the new change pending.

Implementation estimate held at 94%. CPU proposals and selective reads are measured. Hardware, large MoE, NPU and release qualification are independent open criteria.

See [reference CPU and factor experiments](moe.md) and [sampling protocol](benchmarks-gfx1151.md). The low-rank tool measures approximations without writing checkpoints. Keep the new sampling path opt-in.

Italiano · La lettura su richiesta ha risparmiato il 58,7% dei pesi al primo passo. La fattorizzazione calibrata riduce il volume a costo di alcune decisioni diverse. Verificare su hardware reale cache Qwen4, selezione in blocco e plugin NPU.

## ST-65 · Browser recovery

Preserve benchmark output on partial GPU records, scope the comparison fixture to the direct worker and test the installed module. Separate first-token cost from steady-state bandwidth estimates. Bootstrap for ecbad20 stopped at the browser benchmark recovery assertion. Early.41 must stay blocked. All 71 local Node tests and the module check passed after correction. Browser CI and matching RPM qualification pending.

Italiano · La simulazione di confronto attribuiva strati GPU anche ad altri motori senza indicare la memoria. Studio ora mostra i dati disponibili. Verificare il recupero del benchmark e la pubblicazione firmata sulla revisione corretta.

## ST-67/69 · GPU pipeline and profiling

Instrument native HIP and direct ggml, gate speculation by elapsed cost, trial compact KV and per-projection ranks, and add opt-in gfx1151 pipelined rows, fused feed-forward and graph replay. Bootstrap 9625fcb including browser recovery passed. Early.40 RPM workflow passed, early.41 blocked by its browser failure. Locally passed 72 Node tests, 148 of 151 Python tests with three private socket errors, C++ host parity, decoder, HIP and CUDA host translation units, direct CPU fixture and bilingual layout. No local GPU SDK or hardware. Check new CI and signed DNF.

Implementation estimate remains 94%. Instrumentation and CPU fixtures do not qualify physical performance or release readiness.

Run the native physical probe with the requested flags. Verify fusion, graph counts, output agreement and stability across model changes. Retest direct ggml on the same GGUF with the baseline cache before comparing Q8. Collect a separate trace for each process.

Italiano · Confrontare prima gli stessi pesi e la stessa cache. Separare gli eventi GPU dalle attese del chiamante. Misurare i kernel unificati e il riuso dei grafi su gfx1151. La prova a rango adattivo resta separata dalla chat.

## ST-69 · Pipeline fixture

Preallocate the pipeline parity fixture with validated 144 and 210 byte strides and run the optimized host check before the Rocky accelerator builds. Recheck native packages on fixture edits. Early.40 signed DNF workflow passed. Early.43 blocked after GCC stringop-overflow diagnostics in the host test on x86_64 and ARM64. Corrected fixture passed optimized GCC with warnings as errors, ASan and UBSan locally. New CI, RPM, public feed and physical validation pending.

Italiano · Il test dei blocchi ora prealloca la dimensione prevista e controlla gli indici. La prova su CPU precede la compilazione dei plugin nel pacchetto Rocky. Le misure fisiche sono ancora necessarie.

## ST-70/72 · Resident BPE and accelerator trials

Keep native byte BPE resident, prewarm direct ggml, add automatic KV selection and two verified draft sources, and trial gfx1151 FP32, INT8 and WMMA with shape-local timing and error checks. Early.44 passed Bootstrap, Rocky, signed DNF and public installation. Locally passed 72 Node tests, 148 of 151 Python tests with three private socket errors, optimized host parity, decoder, direct CPU fixture and bilingual layout. New Rust, device builds, public feed and physical tests pending.

Italiano · Confrontare i tempi a caldo e a freddo sullo stesso input con identico esito. Controllare le proposte confermate, i cambi KV e i rifiuti in calibrazione. La velocità su gfx1151 resta da misurare.

## ST-73/74 · Studio benchmarks

Show optional per-turn rates, handle transient benchmark contention and add versioned mixed workloads with RAG, MCP and MoE checks. Early.45 verified publicly. Qwen3 encode plus single-token decode median 299.421 vs 0.371 ms in CI. Operator observed 98.08 tokens/s on counting with all 11 transitions accepted. Locally passed 74 JS and 150/153 Python tests. Three socket fixtures blocked by EPERM and Chromium binary absent. Architecture rendered in both languages. New CI, RPM, public feed and physical suite pending.

Italiano · Il conteggio da 32 token resta una prova storica. Confrontare le nuove prove sulla stessa macchina e verificare manualmente la qualità. Le fonti temporanee sono indipendenti dai documenti personali.

## ST-73/74 · Comparison validation

Check separate full-call rates and suppress unverifiable external ratios, validate specific package errors, and rebalance handbook references. Early.46 blocked by the obsolete external ratio assertion and a sparse Italian PDF page. Both language layouts passed locally with screenshot-sized fixtures. Verify browser, package and signed public DNF on the next revision.

Italiano · La prova browser verifica separatamente le due velocità quando non si possono confermare i pesi del provider esterno. Verificare anche la diagnostica nel pacchetto Rocky.

## ST-75 · Direct Qwen4 and expert cache

Run Qwen4 through the direct ggml worker, verify top-k metadata and full GPU placement, expose the MoE reserve and bound the experimental llama.cpp expert cache by UMA headroom. Pinned b13414 CPU build passed the synthetic Qwen4 hybrid top-2/4 test including multi-tile input and isolation. 75 JS passed, 152/155 local Python passed with three Unix socket fixtures restricted. Bilingual PDF layout checked. Verify CI, RPM, public DNF and full-size hardware.

Operator baseline for Q4_K_M, 8 threads and 32 generated tokens on gfx1151. HIP 28.65 tokens/s, auto-fit 28.40 and CPU 14.29. The cache rejection lacked same-run memory measurements. Keep the 4096 MiB additional reserve. Old direct workers lack metadata, so update the plugin along with the server. Compare both HIP baselines with the direct worker on the mixed suite and verify answers. The test model has two layers, linear and indexed attention, routed and shared experts. It does not cover the full-size lazy tables or GPU kernels.

Italiano · Su gfx1151 il modello completo è stato provato con llama.cpp. Il nuovo worker diretto richiede il plugin ggml aggiornato e verifica i metadati degli esperti. La cache separata si adatta al margine residuo. Ripetere la suite mista sul modello completo, inclusi RAG e MCP. La prova sintetica su CPU verifica lo stato ibrido, non le prestazioni della GPU.

## ST-76 · Benchmark model readiness

Report a consistent download and model snapshot for Qwen3 and split Qwen4, including slow provider inventory during installation. Early.47 stopped on a stale installation record. Reproduced done/false deterministically before the fix. Both transfers now pass locally. 153/156 local Python passed, three socket fixtures restricted. Direct Qwen4 CPU hybrid rechecked. Prior b69dec4 Bootstrap CI, manuals, comparative and native packages green. Verify this revision and public DNF.

Snapshot transfer state before checking installed files. While a transfer is running, defer eligibility until the next poll. The package check requires matching identity, installed flag and positive file size.

Italiano · Una richiesta al catalogo poteva leggere lo stato dei file prima della pubblicazione e lo stato del trasferimento subito dopo. La correzione mantiene coerente la singola risposta anche se la verifica dei provider è lenta. Il test copre Qwen3 e Qwen4 diviso in tre parti.

## ST-77 · DNF retention

Retain ten releases independently per DNF channel, including matching plugins and Lemonade. Preserve bootstrap RPMs and test rollback to the oldest retained build. Six offline DNF tests passed. Replayed 35 historical early build names. Bootstrap CI for aaaa04b passed 35 Studio provider tests and 75 JS tests including the catalog fix. Check signed DNF, Rocky upgrade and public install. Stable is staging only.

Only the unindexed copies in DNF staging rotate. Keep the installation packages, public key and archive history. Review stable inputs separately. Never promote early builds to stable automatically.

Italiano · Il limite è di dieci release per ciascun canale DNF, incluse tutte le architetture e i plugin della build. Restano disponibili le chiavi e gli RPM di configurazione. Il canale stable è predisposto solo per la preparazione, senza pubblicazione.

## ST-78 · DNF publication recovery

Recover missed Studio builds from successful main CI and transfer only the tested DNF archive, retaining its original name across retries. Early.49 passed Rocky install, upgrade and rollback but archive retry looked for attempt 2. Public install last verified at early.48. Eleven offline DNF tests passed. Verify the next signed snapshot, Pages and public installation.

[Rocky test](https://github.com/desalvo/stratotensor/actions/runs/50642791661/job/156269880886) and [archive failure](https://github.com/desalvo/stratotensor/actions/runs/50642791661/job/156271412287). The old glob uploaded 3,354,067,522 bytes including a previous snapshot. Check the actual public job and RPM version. A successful handoff job can coexist with a skipped public job.

Italiano · La build 49 ha superato i test Rocky. Dopo il timeout il secondo tentativo ha cercato il nome errato. Verificare su Pages la versione installata dal job public e la dipendenza Lemonade. Stable resta in preparazione.

## ST-79 · Memory diagnostics

Show the limiting memory pool, reserve, effective ceiling, usable budget and GGUF footprint on measured benchmark refusals. Distinguish an exhausted reserve from an invalid GPU probe. a97e789 passed Bootstrap, signed early.49 installation, upgrade and rollback on Rocky, and archive comparison. Local admission changes passed 8 JS tests and 34/37 Python provider tests. Three socket fixtures require CI. Verify public Pages, packaged Studio and physical gfx1151.

Check the [single archive](https://github.com/desalvo/stratotensor/actions/runs/50651654634/job/156295342139) and the public job separately. This snapshot retained builds 34, 36, 37, 39, 40, 42, 44, 45, 48 and 49. The new benchmark response contains only a fixed pool identifier and bounded integer counters. Auto-fit remains available when the full GGUF exceeds the cap.

Italiano · La build 49 ha superato firma e verifica dell’archivio singolo. Controllare a parte l’installazione da Pages. Il benchmark mostra il deficit misurato prima del caricamento. Con un limite inferiore ai pesi, per Qwen3 resta disponibile auto-fit e si nasconde il profilo ggml completo.

## ST-80 · Qwen4 field comparison

Compare Qwen4 GPU profiles via the local Studio API. Export timed samples and suppress ratios when placement, quality or output checks fail. Public early.49 installation with automatic Lemonade dependency passed. Bootstrap on f17019f passed all 37 provider and 76 Node tests, including browser checks in the same job. Eight local comparison tests passed. Early.50 RPM build started. Verify CI, public package and real gfx1151 measurements. See [instructions](../benchmarks/README.md#qwen4-in-a-running-studio).

[Public Rocky installation](https://github.com/desalvo/stratotensor/actions/runs/50652494154/job/156296976876) verified signed early.49 on Pages. The [Studio CI](https://github.com/desalvo/stratotensor/actions/runs/50652248820/job/156296206816) covers the three private socket tests restricted locally. [Early.50](https://github.com/desalvo/stratotensor/actions/runs/50652248874) builds the diagnostics. Verify its exact installed version separately. The comparison client lives in the repository. No field score has been collected here.

Italiano · Il test pubblico su Rocky ha installato early.49 e Lemonade. La diagnostica è nella build successiva. Lo script nel repository usa soltanto il servizio locale. Conservare il rapporto JSON con la versione RPM e le condizioni del sistema. Confrontare solo misure equivalenti. Le verifiche fisiche ST-74 e ST-75 restano aperte.

## Verified early.50 · ST-77 through ST-81

Signed early.50 from f17019f installed from Pages on Rocky 10 with automatic Lemonade dependency. Ten retained builds. Qwen4 comparison client at 693b129. 693b129 Bootstrap and 28 comparison tests passed. Early.50 passed signed upgrade, rollback, database preservation and public install. RAG and MCP package samples each passed 3/4 source checks and are ineligible. Full Qwen4 on physical HIP and CUDA remains open. [Public install](https://github.com/desalvo/stratotensor/actions/runs/50658604043/job/156316121329) · [Package tests](https://github.com/desalvo/stratotensor/actions/runs/50652248874/job/156302524523).

[Signed DNF](https://github.com/desalvo/stratotensor/actions/runs/50657775646/job/156313501697) retained 36, 37, 39, 40, 42, 44, 45, 48, 49 and 50. The archive contained a single snapshot (1,681,397,440 bytes transferred). The [comparison job](https://github.com/desalvo/stratotensor/actions/runs/50652804955/job/156297942914) exercised the client with fixtures. The RPM ran real Qwen3 CPU chat and synthetic Qwen4 hybrid top-2/4. The aggregate source count does not identify which check failed. Preserve the threshold. No physical GPU speed claim or stable release.

Italiano · Confermata early.50 su Rocky 10 da Pages con firma verificata e dipendenza Lemonade. Il canale conserva dieci build. Il test Qwen4 usa un modello sintetico. Il confronto fisico resta aperto. I due casi RAG e MCP hanno ottenuto 3/4 ciascuno. Identificare quale controllo manca senza allentare la soglia.

## ST-81 · Source checks

Separate verified retrieval from answer quality for RAG and MCP. Reject unmatched evidence and report all four checks independently. Eight Studio JS, eight comparison and two targeted provider tests passed locally. Verify installed SmolLM2 and Qwen3 results before interpreting scores.


Italiano · Verificare separatamente il recupero e i quattro controlli della risposta su SmolLM2 e Qwen3. Nessun dato privato nel rapporto.

## ST-82 · Physical field client

Run native CPU and GPU parity on pinned SmolLM2 and Qwen3 before the Qwen4 MoE trial from a single standalone client. Preserve partial evidence and refuse ratios on GPU fallback or sequence drift. 31 benchmark tests passed locally. No attached GPU. Physical trials remain open. Bootstrap CI passed at 9e056f9.


Italiano · Prova locale senza runner, con contatori GPU e confronto dei token. Resta da acquisire il report fisico.

## ST-83 · Fenced job coordination

Add an opt-in etcd job ledger with leased placement, cancellation, fenced commits, encrypted export and isolated paused recovery, plus a disposable three-member fault lab. Reflow the field handbook bibliography. Nine local cluster tests, CPU checkpoint transfer, RAG and both language layouts passed. CI must verify the live lab and screenshot edition. Production enrollment, distributed execution and cross-host qualification remain open.


Italiano · Coordinatore sperimentale, recupero cifrato e prove di perdita del quorum. Resta aperto il collaudo su host fisici.

## ST-83 / ST-84 · Quorum evidence and native previews

Three local etcd members survived leader loss, refused minority operations and recovered seven job records with one paused. Add two-architecture OCI inference tests, SPDX package inventories and build provenance. Verified cluster fault run 50691894895, Bootstrap 50691895021, three package tests, eight local fixture DEBs and bilingual layout. CI must verify actual DEB, RPM and OCI artifacts. No production cluster, final signature or RC.


Italiano · Prova di quorum superata. Verifiche aggiunte alle anteprime DEB, RPM e OCI sulle due architetture.

## ST-84 / ST-85 · Native quality

Decouple the real server smoke test from fixture-only Python imports and compare Qwen3 numeric and source answers across block and digit16, including EOS and reordered facts. Both native package jobs passed at 6aee257. The OCI harness failed importing a test-only dependency. The isolated import and two strict scorer tests now pass locally. Await fresh container and native model evidence.


Italiano · Corretto il test OCI e aggiunte cinque prove di qualità sul modello Qwen3 nativo.

## ST-84 / ST-86 · Native artifacts and signed workers

Verify OCI generation, streaming and seven export/restore paths plus eight DEB and RPM components on x86-64 and ARM64. Add signed worker status, disable, removal and one-step rollback with sequence retention and explicit resumption. Exclude fault fixtures from portable kits. Run 50692592738 passed all four package jobs. Five local plugin and policy tests passed, including disabled update, legacy migration and expired fallback. Both handbook layouts passed. Production trust rotation and sandboxing remain open.


Italiano · Test dei container e dei pacchetti superati su entrambe le architetture. Aggiunti rollback e rimozione dei worker firmati, con blocco del ripristino automatico.

## ST-87 · Scheduled job metadata export

Add a POSIX archive CLI, mutual TLS client qualification and opt-in user timer. Require a separate scope and explicit apply to restore. Keep running jobs paused. Ten local cluster tests and bilingual layouts passed. CI must verify authenticated access and the timer in a disposable user session. Plugin Bootstrap and both architecture package matrices passed at e4542de.


Italiano · Archivio dei metadati dei job con TLS reciproco e timer facoltativo. La prova in CI usa un account temporaneo.

## ST-87 / ST-88 · Native HIP long probe

Qualify the client certificate, isolated restore and scheduled ledger CLI. Reproduce the reported Qwen3 long workload across native digit16, hybrid HIP and direct ggml with device-wide DRM sampling and strict token comparison. 32 local benchmark tests passed. The reported native call took 160.9036 s with 65.7931 s of overlapping GPU events. Profile native attention separately. Cluster run 50693221233 passed the authenticated three-member fault lab and real systemd timer.


Italiano · Il comando --hip-long raccoglie i contatori sul carico lungo Qwen3. Verificati TLS reciproco e timer del registro job.

## ST-85 / ST-88 · Native HIP attention

Parallelize causal host attention over prompt positions and decode heads with a persistent quota-aware team and AVX2 KV tiling. Report host phase timings separately and keep a serial control. Qwen3 CPU exact quality passed 5/5 cases on both native plans. Three synthetic single-layer runs on Xeon reduced median attention time from 5.63521 to 0.55828 s at eight threads with byte-identical answers. Host HIP translation unit, local Python and JS checks and bilingual layout passed. Physical end-to-end timing remains open.


Italiano · Attenzione lato CPU del decoder HIP parallelizzata e misurata separatamente. La qualifica fisica del modello resta aperta.

## ST-88 · Portable host option

Use bounded getenv_s in the MSVC HIP host compilation check. Stop the long Rocky assembly early when the exact push has already failed Bootstrap. The independent final publication gate remains mandatory. cd5ccc8 passed both OCI and DEB/RPM matrices but MSVC C4996 blocked Bootstrap and publication. Four workflow filter cases passed. Local CUDA host compile, decoder and packed plans passed. ASan/UBSan KV passed with leak detection disabled because this sandbox uses ptrace. Verify new Windows CI and signed Early before installation.


Italiano · Corretto il controllo MSVC. La pubblicazione richiede la CI verde sulla stessa revisione.

## ST-81 / ST-88 · Qwen3 host replay

Replay the Studio long sequence through Qwen3 layer zero from verified weights, comparing scalar, one-thread and four-thread host attention byte for byte. Preserve the separate 512-position quality suite. Local nonzero packed fixture passed at all 1,207 positions and both handbook layouts passed. Native Qwen3 passed 5/5 at a91960f before adding replay. Early.51 identified the same failure for RAG and MCP on each model. SmolLM2 repeated a distractor (3/4). Qwen3 also missed the citation (2/4). End-to-end quality and physical HIP parity stay open.

The ordered question and evidence SHA-256 was 5f34e4c316b52e01c6cdff366227d32a2996a571189627b4a6cd582ac9d0f04a for all four early.51 measurements. Both models gave the required identifier and switch time. The 5/5 structured CPU suite uses different instructions and cannot close the free-form generation gate.
Italiano · La prova del primo strato usa il prompt lungo e la continuazione generata dalla CPU. Il recupero RAG e MCP coincide. Restano da qualificare la qualità del testo e il percorso HIP fisico.

## ST-88 / ST-89 · Signed Early.53 and layer-zero evidence

Publish signed Early.53 from a91960f after Bootstrap and Rocky verification. Refresh the public feed and check all three HIP payloads against the installed server and pinned key. Implementation estimate 95/100 includes one point for tested quorum and scheduled recovery. Run 50701004006 installed early.51 from bootstrap and upgraded to early.53 through Lemonade. Run 50700148107 passed signed rollback and database preservation with ten releases. Run 50696704515 matched all 1,207 positions on CPU. Physical HIP and free-form source quality remain open.

Release record · early.52 failed the mandatory exact-source gate. For early.53 the public server and matching NPU package were upgraded together. The original signed snapshot retains 39, 40, 42, 44, 45, 48, 49, 50, 51 and 53. No stable publication or RC tag.

On the Linux Studio host, run the pinned benchmarks/studio_moe.py at a91960f with --user admin --hip-long before and after the signed upgrade. Compare generated IDs by sequence, TTFT, decode and complete call, then inspect the two host attention timers, synchronization count and HIP events. The 7.87× CPU layer-zero result is one observation with real weights and a fixed sequence. It excludes GPU execution. Reproduce the free-form RAG and MCP deficiencies separately from numeric or JSON tests. Keep the four literal checks unchanged.
Italiano · La prima installazione pubblica ha ottenuto la .51, poi il canale aggiornato ha fornito la .53. Il test aggiuntivo verifica i tre RPM HIP. Stima di implementazione al 95% grazie al recupero pianificato e al controllo del quorum. Resta aperta la qualifica RC.

## ST-88 / ST-90 · GPU-resident prefill activation

Keep tiled SwiGLU on gfx1151 with the experimental accurate FFN path. Reuse disjoint mapped output space and key graphs by tile length. Report fused prefill tiles and layer positions. Preserve separate paths for unsupported matrices. Host quantization and tile arithmetic, ASan/UBSan with leak detection disabled, HIP host compilation, 32 benchmark tests, nine Studio UI tests and bilingual layouts passed. Three local private provider tests require blocked sockets. CI must verify the server and GPU builds. Physical equivalence and timings still require the device.


Italiano · La fusione del prefill evita il ritorno intermedio sulla CPU. La prova fisica controlla dieci blocchi di lunghezze diverse. La stima del 95% resta invariata.

## ST-89 · Managed source instructions

Use fixed citation instructions for managed knowledge and MCP selections. Keep web excerpts quoted ahead of the question to preserve local reference counts. Compare unchanged public handover checks and independent Italian and English requests on native Qwen3. 33 local web tests, two paired fixture tests and both handbook layouts passed. Bootstrap including the private providers passed at 7324a48. Await native generation evidence. The original Studio v1 workload, scoring and scope remain unchanged.


Italiano · Le fonti locali e web restano nel turno utente. Si confrontano le risposte sugli stessi estratti cambiando solo le istruzioni di sistema. Le prove sul dispositivo e il controllo della risposta libera restano aperti.

## ST-88 / ST-89 / ST-90 · Offline comparison and native source evidence

Add an offline packaged gfx1151 check for mixed kernels and matched Qwen3 CPU, serial HIP, threaded HIP and fused prefill. Keep tokens and text out of the report. Require complete outputs, stable placement, graph evidence and the expected wait delta for ratios. At cd0f335 native Qwen3 passed 5/5 exact CPU pairs. The Studio source policy passed 3/3 against 2/3 generic, including 4/4 handover checks against 2/4. Both independent requests already passed. Six field tests, the isolated CLI without plugins, shell syntax and both handbook layouts passed locally. Verify installed RPM and physical hardware separately.


Italiano · La diagnosi offline confronta quattro profili senza credenziali Studio. Qwen3 nativo supera tre prove con fonti su tre. Restano aperti il confronto fisico e gli altri criteri RC.

## ST-91 · Public DNF index verification

Give the Pages action its ten-minute sync interval plus bounded propagation time. Verify the public repomd.xml digest against the exact signed snapshot before the independent Rocky installation. Preserve ten DNF releases per channel. Bootstrap, portable Studio and native packages passed at 1e11236. The PDF merge succeeded but Pages was canceled during file synchronization at the five-minute job limit. All eleven DNF tests passed locally. Shell checks accepted the expected digest and rejected stale or malformed values. Await publication and public RPM verification.


Italiano · Il job di pubblicazione attende la sincronizzazione e controlla che l’indice pubblico coincida con quello verificato prima del trasferimento. La finestra DNF rimane di dieci versioni.

## ST-88 / ST-90 / ST-91 · Verified signed Early.55

Early.55 from 1e11236 passed Rocky packaging and the offline diagnostic without a plugin. Signed upgrade, rollback and database preservation passed across a window of ten releases. The published index matched the staged digest and public DNF resolved Early.55 with all three HIP payloads verified. Bootstrap, portable Studio and package previews passed. Native Qwen3 CPU passed 5/5 exact pairs and 3/3 grounding cases with source instructions. The packaged v1 benchmark still scores Qwen3 at 2/4. Run the offline long comparison on physical gfx1151 before interpreting throughput. Implementation estimate remains 95/100.

[Rocky native plugin and offline check](https://github.com/desalvo/stratotensor/actions/runs/50856742404/job/156983180275) · [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50856742477) · [Native source checks](https://github.com/desalvo/stratotensor/actions/runs/50853746426/job/156957207392) · [Signed install and rollback](https://github.com/desalvo/stratotensor/actions/runs/50870907649/job/157017177606) · [Pages digest](https://github.com/desalvo/stratotensor/actions/runs/50872189090/job/157023039341) · [Public install](https://github.com/desalvo/stratotensor/actions/runs/50872747042/job/157023600248) · [Previous Early.54](https://github.com/desalvo/stratotensor/actions/runs/50866866523/job/157003155216).

The signed release window includes builds 42, 44, 45, 48, 49, 50, 51, 53, 54 and 55. The 1,718,452,629-byte Pages artifact still triggered a size warning. Investigate hosting for long-term capacity without reducing retention. Stable remains unpromoted.

On an idle Strix Halo with installed Qwen3-4B-Q4_K_M and matching packages, run `sudo -u stratostudio /usr/bin/stratotensor-studio --hip-check long > hip-field.json`. Check the status, digests, wait counts and call times. The expected 2,304 eliminated waits are a prediction. A result from physical hardware remains necessary.

The last confirmed Library archive is version 69 at b28444b. The execution workspace went offline before this evidence checkpoint. Refresh the backup from main at the next connected session.

Italiano · Verificati aggiornamento, rollback e conservazione del database. Il canale pubblico fornisce la Early.55 e i tre plugin HIP corrispondenti. Eseguire --hip-check long su gfx1151 e conservare il JSON anche con esito parziale. Nessuna misura fisica aggiuntiva o promozione RC.

## ST-72 / ST-88 / ST-90 · Physical Qwen3 results and precision trials

The Early.55 gfx1151 run matched CPU token and output digests on all three HIP paths. Threaded attention with tiled KV reduced total time from 149.18 to 71.31 s. Fused prefill saved 2,304 waits but took 74.49 s, so require explicit opt-in. Add guarded FP32 prefill with accurate single-position execution and an offline precision comparison. One physical long run passed all counters and kernel checks. CPU digit16 remains 2.73 times as fast as the best native HIP profile. Nine local diagnostic tests, shared C++ quantization and policy tests, HIP bench host compilation and both layouts passed. New precision paths still require ROCm builds and physical comparison.

The private field report was rechecked with the original Early.55 comparator. Publish only aggregate observations in docs/benchmarks-gfx1151.md. ST-90 covers kernel tolerances and exact generation against the unfused prefill control. ST-92 tracks repeats. ST-72 requires the new precision command and independent workloads. No qualification for other devices, workloads or precision modes.
Italiano · La prova fisica conferma la parità e una velocità 2,09 volte superiore al percorso HIP seriale. Il prefill fuso è opzionale. Verificare FP32 e selezione automatica confrontando ogni token.

## ST-72 / ST-92 · Signed Early.56 precision comparison

Published Early.56 from 4ffc47e after Bootstrap, native package previews, portable Studio and Rocky installation passed. The signed ten-build repository supports upgrade, rollback and database preservation. The public install resolved Early.56 and verified the three matching HIP payloads. The precision experiment awaits a physical run. Run --hip-check precision with local Qwen3 and preserve partial JSON. Check exact equality, control drift and reduced execution before comparing latency. The 96/100 historical estimate includes the Early.55 physical evidence only.

[Build](https://github.com/desalvo/stratotensor/actions/runs/50908764472/job/157159923027) · [Signed rollback](https://github.com/desalvo/stratotensor/actions/runs/50917774355/job/157178468134) · [Public installation](https://github.com/desalvo/stratotensor/actions/runs/50919055783/job/157182868111). The signed index matched the staged digest. Pages still warned about the 1.72 GB site size. The stable channel remains unpromoted. The field command is described in docs/benchmarks-gfx1151.md. Local validation also passed 32 benchmark tests and the host quantization suite under ASan and UBSan with leak detection disabled.
Italiano · Il repository pubblico installa la Early.56. I tre plugin HIP corrispondono al server. Il nuovo confronto della precisione è ancora da eseguire su Strix Halo. La stima del 96% non certifica la RC.

## ST-72 / ST-92 / ST-93 · FP32 tiling and conservative automatic selection

In the Early.56 physical long test, FP32 fast matched CPU output in 46.75 s against a 71.38 s mean HIP control. Auto diverged at token 31 despite passing 152 checks. Exclude Turbo from auto. Add wide and shared FP32 kernels with bitwise calibration against fast, independent FP64 tolerance and retained-call counters. The two controls differed by 0.077%. The report is partial and covers one prompt. Twelve field tests, 32 benchmark tests, nine web tests, C++ policy and quantization with ASan and UBSan (leak detection disabled), host compilation of the bench and HIP/CUDA decoders and both handbook layouts passed. Verify the compiled ROCm kernels and run --hip-check tiles on physical hardware. Estimate remains 96/100.

The private field report matched the original Early.56 comparator and pinned model. Record aggregate evidence only in docs/benchmarks-gfx1151.md. ST-72 remains open for isolated lower precision measurements. All 48 WMMA calls are consistent with calibration. The divergent mixed run cannot identify the responsible computation by itself.
Italiano · Il profilo fast ha mantenuto i 192 token, mentre auto ha cambiato il token 31. Il nuovo confronto misura tre richieste. Auto esclude INT8 e WMMA, ancora disponibili in turbo. La verifica fisica dei nuovi kernel resta aperta.

## ST-72 / ST-92 / ST-93 · Signed Early.57 field build

Early.57 from c680f42 passed Bootstrap after the cancelled macOS parser was rerun. Native CPU Qwen3 passed 5/5 exact pairs and 3/3 grounding cases with source instructions. Rocky installation, signed upgrade, rollback and database preservation passed. Public DNF resolved Early.57 and verified all three matching HIP payloads. The revised auto policy excludes INT8 and WMMA. Run --hip-check tiles on physical gfx1151 before drawing speed or output conclusions. Check the three workloads separately. Implementation estimate remains 96/100.

[Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/50967698952) · [CPU quality](https://github.com/desalvo/stratotensor/actions/runs/50967698888/job/157345227501) · [Rocky packaging](https://github.com/desalvo/stratotensor/actions/runs/50967698909/job/157355882061) · [Signed rollback](https://github.com/desalvo/stratotensor/actions/runs/50978030425/job/157379131797) · [Published index](https://github.com/desalvo/stratotensor/actions/runs/50979094001/job/157383873444) · [Public install](https://github.com/desalvo/stratotensor/actions/runs/50979626209/job/157384317305).

The signed repository retains ten builds from Early.45 through Early.57 with gaps. Pages published the exact staged digest despite a size warning for the 1.72 GB site. Stable remains unpromoted.

With Qwen3-4B-Q4_K_M installed locally and no other board workloads, run `runuser -u stratostudio -- /usr/bin/stratotensor-studio --hip-check tiles > hip-tiles.json`. Compare retained counts, drift between the two fast controls and exact CPU parity for every candidate. Calibration matches alone are insufficient.

The last confirmed Library archive is version 73 at c680f42. The execution workspace went offline before this evidence checkpoint. Refresh the backup from main at the next connected session.

Italiano · La Early.57 è disponibile nel canale firmato con i tre plugin HIP verificati. Su Strix Halo usare --hip-check tiles e conservare il JSON anche con esito parziale. Le prestazioni delle nuove varianti FP32 restano da misurare.

## ST-92 / ST-93 / ST-94 · Native HIP input reuse

Early.57 on physical gfx1151 matched CPU across three inputs and all 15 GPU calls. On long, shared cut total time from 46.58 to 31.55 s and time to first token from 34.51 to 19.44 s. CPU finished in 26.12 s. Add opt-in shared memory and four-row register reuse for single positions and device staging for all tile lengths. Keep accurate and auto unchanged. The field comparison reproduced the submitted summary. Local tests passed for 14 field cases, 32 benchmark cases, nine web cases, host C++ quantization and policy, HIP and CUDA decoder host compilation, the bench host build and both handbook layouts. Verify the ROCm build and run --hip-check inputs on physical gfx1151. Single-run data cannot qualify the RC. Estimate remains 96/100.

The benchmark record contains aggregate data only. The new profiles are excluded from auto. Stage reserves 608 KiB on the pinned Qwen3 model. Baseline placement and sync accounting remain mandatory.
Italiano · Early.57 ha mantenuto la parità con la CPU sui tre prompt. Shared risparmia 15,07 s prima del primo token sul lungo. Le tre varianti per il riuso e la copia degli ingressi richiedono la prova inputs su gfx1151.

## ST-94 · Allow the Rocky build to finish linking

The 2957d17 Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests passed. Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. CUDA built successfully. The Early.58 Lemonade job timed out linking lemond and no packages were published. Raise the integrated and standalone Lemonade limits from 30 to 60 minutes. Parsed both workflow files and verified only the two timeouts changed. The host sanitizer run and 151,552 pre-shuffle lane comparisons passed. Await a complete signed build and physical input trials. Implementation estimate remains 96/100.


Italiano · La build Early.58 si è fermata al limite dei 30 minuti durante il collegamento di lemond. Nessuna pubblicazione. Portare il limite a 60 minuti per le due build Lemonade e ripetere le verifiche di distribuzione.

## ST-92 / ST-94 · Signed Early.59 on the public feed

Early.59 from 80dcfa5 passed Bootstrap after macOS retries and built the server, Lemonade, HIP and CUDA packages. Signed Rocky upgrade, rollback and database preservation passed. Public DNF resolved Early.59 and verified the three matching HIP payloads, the Lemonade dependency and rejection of altered metadata and packages. The signed window contains ten builds including 57 and 59. Build 58 was never published. Run --hip-check inputs on physical gfx1151. Compare each request with CPU and both shared controls before ranking decode rates. Implementation estimate remains 96/100.

Italiano · Early.59 è disponibile nel repository DNF firmato con i tre plugin HIP corrispondenti. Verificati aggiornamento, rollback, database e dipendenza Lemonade. Eseguire --hip-check inputs su gfx1151 per misurare le tre nuove varianti.

## ST-92 / ST-94 / ST-95 · Staged prompt tiles and register decode

Early.59 on physical gfx1151 matched CPU for all 15 HIP calls. Stage led on long at 26.34 s versus 27.40 s for CPU. Quad led decode on all three requests, reaching 22.21 tokens/s on long. Add opt-in hybrid, oct, stagewide and stagequad and compare each against two quad and two stage controls with exact output and retained kernel counts. Local checks reproduced both Early.57 and Early.59 summaries. Passed 15 field tests, 32 benchmark tests, nine web tests, C++ policy and quantization with ASan and UBSan, 303,104 host pre-shuffle lane comparisons, HIP and CUDA decoder host builds, bench host build and both handbook layouts. Verify the ROCm build and run --hip-check hybrid on physical gfx1151. Single ordered results do not qualify the RC. Estimate remains 96/100.

The published benchmark includes only aggregates. All new choices are explicit and consume the same second buffer as stage. No new default or hardware speed claim.
Italiano · La prova Early.59 conferma la parità con la CPU su tre richieste. Stage è il più rapido sul lungo e quad è il migliore in generazione. Verificare insieme le due ottimizzazioni con il test hybrid, confrontando i due controlli ripetuti e la CPU.

## ST-92 / ST-95 · Signed Early.60 and the native attention cost

Early.60 from 4b4aa2d passed Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests. Native Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. Rocky upgrade and rollback preserved the database. Public DNF resolved Early.60 with three matching HIP payloads and verified the Lemonade dependency. Ten signed Early builds remain available. Run --hip-check hybrid on physical gfx1151. Compare both control pairs, each decode rate and every CPU output before choosing a profile. No default change. Implementation estimate remains 96/100.

The native decoder executes host RMSNorm, RoPE and attention with an FP32 KV cache. In the Early.59 long stage run, host attention took 3.57 s in prefill and 2.85 s in decode. GPU events of 14.22 s overlap host waits of 15.50 s across 36,950 synchronizations. The direct ggml worker uses the pinned llama.cpp graph with KQV offload, up to 512 prompt tokens per block, optional Flash Attention with Q8 KV and a custom greedy reduction. The earlier 3.15 s ggml timing used different execution settings and has no paired token evidence against this run. Prioritize a device-resident attention and KV path with exact checks and measured synchronization counts before further tuning independent projections.
Italiano · Early.60 è disponibile nel repository pubblico firmato. Servono le misure fisiche con --hip-check hybrid. Nella prova Early.59 il costo della sola attenzione su CPU con stage era di 6,42 s. La priorità per il percorso nativo è mantenere sulla GPU attenzione, cache KV e risultati intermedi, verificando la parità.

## ST-92 / ST-95 / ST-96 · Direct ggml paired trials

Early.60 matched all 24 native HIP calls to CPU on gfx1151. Hybrid took 23.676 s and stagequad 23.659 s on long. Direct ggml now offers four-wide exact greedy reduction and 1024-token prefill as separate opt-ins. The offline dense and MoE trials pair each with scalar selection and unmodified llama-server at both tile sizes. Defaults remain unchanged. Host reduction passed 560 cases with optimized and sanitized builds. The accelerated worker compiled against pinned headers. Field tests (20), benchmark tests (32), web model tests (9) and both handbook layouts passed. Three local provider tests need Unix sockets forbidden in this workspace. Full CI, packaged server checks and physical comparisons remain pending. The 96-point estimate is unchanged.


Italiano · Il test HIP nativo ha riprodotto i token della CPU in 24 chiamate. Per ggml si confrontano separatamente selezione vettoriale e blocchi da 1024 token, su modello denso e MoE. Il motore predefinito resta invariato in attesa di misure ripetibili.

## ST-96 · Direct worker startup validation

The Rocky installation test rejected the startup JSON in de6f59d. An extra quote followed the numeric tile size. Early.61 was withheld. The shared writer now emits the correct type and three synthetic placements are parsed before the accelerator build. The C++17 startup test, accelerated worker compilation against pinned headers and five paired field tests passed locally. CUDA and portable builds passed on the preceding revision. A fresh complete package and physical measurements remain required.


Italiano · La verifica Rocky ha bloccato Early.61 per una virgoletta in più nel JSON di avvio. Il nuovo controllo legge tre messaggi prodotti dal codice C++ prima di compilare HIP.

## ST-96 · Early.62 signed distribution

Early.62 from f6e0e75773cb313db7e191cc2dd02c7c8c5f8a2d passed Bootstrap after macOS queue retries, hosted performance, Linux packaging, documentation and Rocky HIP and CUDA packaging. The original llama-server checksum was preserved. CPU tests parsed startup and token data, exercised direct greedy selection and repeated an uncached raw token request against the packaged server. Public DNF served the correct Studio and all three HIP plugins with both GPG checks enabled. The ten-build window excludes withheld Early.61. The signed upgrade and rollback preserved the database. Modified metadata and RPMs were rejected. Physical gfx1151 measurements remain pending. Run --hip-check ggml and --hip-check ggml-moe sequentially with the service account. Compare all matched tasks in both orders against the faster stock configuration. No default change, hardware speed claim or RC.


Italiano · Il repository DNF pubblico fornisce Early.62 e i tre plugin HIP verificati con GPG. La finestra contiene dieci versioni. Aggiornamento e ripristino preservano il database. Servono ancora i confronti fisici su Qwen3 e Qwen4 prima di scegliere il motore principale.

## ST-96 / ST-97 · Physical ggml results and MoE checkpoints

Recomputed both Early.62 reports from f6e0e75 on gfx1151. All 144 Qwen3 outputs matched. Vector1024 beat both stock configurations in both orders on long and analysis (1.91% and 2.02% over the fastest stock medians). Count reversed in the first round. Qwen4 count matched and scalar512 gained 6.52%. Exclude long and analysis due to output drift. Equal-size direct scalar and vector selections always agreed. Keep defaults unchanged. Early.62 remains installed for the standalone checkpoint experiment. Compare both stock policies with verified direct output using benchmarks/ggml_moe_probe.py. New source parallelizes GGUF shard verification within CPU limits. Six synthetic three-shard calls per method measured 498.29 and 215.93 ms median verification locally. 37 benchmark tests, 20 field tests, three direct and MoE regressions and two handbook layouts passed locally. Physical verification timing and checkpoint causality remain open. No RC change.


Italiano · Early.62 conferma il vantaggio di ggml sui due prompt Qwen3 più lunghi. Sul breve cambia il vincitore. Sul MoE i token coincidono fra motori solo nel conteggio. Il test aggiuntivo isola i checkpoint e misura la prima divergenza senza registrare i token. La verifica parallela dei file GGUF è nel sorgente, da misurare su Strix Halo.

## ST-96 / ST-97 · Paired report replay and verification

Verified source 07e4ee8a5da75afc474bf6ad7e6440942a068190 on main. Bootstrap CI passed on Linux x86_64 and ARM64, macOS and Windows. All 37 hosted benchmark tests passed. Documentation and Pages passed. The following 5bdcdcb merge only refreshed PDF publications. No new RPM was built. Keep Early.62 for the physical probe. Run benchmarks/ggml_moe_probe.py with tile 512 as stratostudio. Compare default, direct and noCheckpoints across all tasks and both orders. A matched noCheckpoints pair alone does not qualify an engine. The parallel loader is on main only. Physical HIP and paired jobs were skipped on hosted CI.

Early.62 standalone probe SHA-256 `63a33655d593c392aab47de84f5ae8ab95ba9594513c6aee42ed5735f192999f`. The timing ratios exclude divergent pairs. Preserve both stock controls.
Italiano · La CI è verde. La prova dei checkpoint usa Early.62 e non richiede un aggiornamento. La validazione del caricamento parallelo sullo Strix Halo resta aperta.

## ST-96 / ST-97 / ST-98 · Matched MoE and Studio chat selection

Early.62 on gfx1151 confirmed 24/24 calls per engine against host-verified direct output with checkpoint-free stock at 512. Stock defaults diverged at decisions 7 and 39. Direct won both orders on all three tasks by 1.16 to 1.44 percent overall. Studio auto now prefers scalar ggml for fresh chats on the measured Qwen4 Q4_K_M device and thread profile with memory checks. Other models and explicit choices retain their existing defaults. Local replay of 72 calls, 37 benchmark tests, 20 field tests, four Studio provider cases, ten web model tests, C++ worker compilation, two missing-plugin CLI checks and both handbook layouts passed. The new package includes parallel shard verification and exposes separate timing. Check CI, signed distribution and physical 1024 parity before generalising. No RC change.


Italiano · Con blocchi da 512 e checkpoint disattivati sul controllo, Qwen4 riproduce i token in tutti i casi. La nuova preferenza di Studio riguarda solo le nuove chat in modalità auto con modello, profilo e GPU verificati. Restano da misurare la verifica parallela dei file e il confronto da 1024.

## ST-98 / ST-99 · Recurrent continuation and independent XDNA jobs

Added optional exact append for Qwen4 Q4_K_M on gfx1151:0 and a public follow-up comparison against warm full prefill. Disabled by default. Added an isolated XDNA2 and HIP measurement with balanced serial and concurrent trials, strict placement, stable output checks and positive engine time requirements. Bootstrap for e3f243d passed. Locally passed 45 benchmark tests, 20 HIP and ggml field tests, two Studio tests, packaged missing-plugin and offline daemon checks, strict C++ compilation and both handbook layouts. Verify packaged CPU hybrid continuation, signed feeds and actual XDNA and Radeon timings before promotion. No measured speed claim or RC credit.


Italiano · Riuso sperimentale dello stato MoE nella stessa chat e misure separate del lavoro simultaneo su HIP e XDNA2. Servono ancora i riscontri sul dispositivo.

## ST-99 · XDNA2 service limits and model identity

XDNA2 opened in an EL10 container and Lemonade offered flm:npu. A transient 4 GiB unit initially received 8 MiB and then reached 4 GiB after host intervention. Added a bounded lemond limit, live daemon inspection, FLM checkpoint binding and phase rates, read-only preflight and three-run standalone verification.

Nel CT il dispositivo si apre e Lemonade propone FastFlowLM. Il test temporaneo è passato da 8 MiB a 4 GiB. Verificare il processo lemond dopo il riavvio, installare il backend previa revisione della licenza e misurare prima la sola NPU, poi la coppia XDNA2 e HIP. Nessun incremento di avanzamento per il solo rilevamento.

Local tests passed for 48 benchmarks, 87 Node cases, 20 HIP and ggml field cases, one activity test and 38 of 41 Studio cases including all eight NPU cases. The same three Unix socket tests failed on the clean baseline with AF_UNIX unavailable. Both handbook languages rendered. On 4461ecb Studio CI passed, macOS jobs were queued and RPM 64 was in progress at review. Check exact new CI, signed DNF and live lemond before qualification.

## ST-99 · Physical XDNA2 commands and FLM model administration

On EL10 Early.62 lemond ran at 4 GiB MEMLOCK. Qwen3 returned its FLM checkpoint, explaining the Studio rejection. Four calls agreed on the hash prefix. In a separate test three calls each advanced accel0 by 599 submitted and 599 completed commands over four stable contexts. Add optional device counts, specific admin diagnostics, confirmed removal of unloaded local FLM weights and persistent Proxmox configuration in both manuals.

Sul CT Qwen3 ha risposto con il checkpoint qwen3:0.6b. Le tre prove hanno registrato 1.797 completamenti XDNA sul dispositivo. La mediana a caldo su tre chiamate precedenti è 22,89 token/s complessivi e 41,88 token/s in decodifica. Verificare gli RPM firmati e la GUI sul CT. Restano da misurare il tempo del servizio e la concorrenza con HIP.

Local checks passed for 89 Node cases, 48 benchmark cases and 41 of 44 Studio cases including all 11 NPU tests. Three Unix socket errors also occurred on the clean baseline. Both handbook languages and admin manuals rendered. At e435b9e Studio passed but a cancelled macOS parser job blocked Bootstrap and Early.65 publication. Check exact new CI, signed DNF, the persistent service after restart and the GUI against hardware. Service engine time and paired HIP evidence remain open.

## ST-99 · Paired Qwen3 latency on Strix Halo

Replayed eight physical Strix Halo pairs on Early.62 with the 1b1e92e probe and adapters. Qwen3 4B HIP and 0.6B FLM repeated their own outputs. Parallel median fell from 4511.33 to 2853.75 ms, a 36.74% saving for both jobs. GPU calls slowed by 5.34% and NPU calls by 38.33%. The 5560 XDNA completions cover accel0. Neither engine supplied DRM times. Add offline CLI and local browser replay, regression data and optional sampling inside both requests. Keep placement policy unchanged.

Su Strix Halo le richieste indipendenti in parallelo terminano prima in tutte e quattro le coppie. La singola richiesta FLM rallenta. I tempi delle applicazioni sono riproducibili dal JSON. Il CT non permette di attribuire i comandi al processo tramite i PID rilevati. Verificare la prova con --sample e poi Qwen4 MoE. Il punteggio storico resta 97/100 fino a nuova evidenza sui requisiti aperti.

On 1b1e92e Studio, Linux, Windows, comparative performance, documentation and Pages passed. Both queued macOS jobs were cancelled and retried. Early.66 was still building at review. Check exact Bootstrap, Rocky and signed DNF before upgrading. Local tests passed for 57 benchmark cases and 91 Node cases. Both manuals, both handbooks and staged RPM replay passed. Check new browser smoke on GitHub since local Chromium is unavailable. Recheck the device windows, engine scope and MoE on hardware.

## ST-99 · Browser verification and measured latency in chapter 19

Bootstrap and hosted benchmarks passed at 44717e0. The Chrome test read the eight-pair report using a synthetic service. Document the first physical HIP and FLM request comparison and offline replay in chapter 19, with the original measurements and scope limits. Per-service hardware timing remains open.

Il rapporto con otto coppie è stato verificato anche nel browser. Il capitolo 19 descrive ora il risparmio di tempo complessivo e il rallentamento individuale. Verificare su hardware la modalità --sample e poi il caso MoE. Il confronto non modifica la scelta automatica del motore.

44717e0 passed the required Bootstrap jobs including both macOS jobs and the Studio browser run. The separate comparative suite passed. The illustrated handbook failed pagination on page 42. The revised chapter and references passed local checks for both languages with prior screenshot fixtures and without screenshots. Early.66 was blocked by the cancelled macOS parser. Early.67 is building from 44717e0. Verify Rocky packaging, signed DNF and the live CT before release claims. No tag or RC.

### ST-99 · Early.67 sampled Qwen3 and MoE admission

Early.67 returned 32 tokens in Studio and 599 XDNA completions. All four parallel Qwen3 windows contained device activity, with median pair time falling from 4.509 to 2.849 seconds and stable per-model outputs. Neither engine exposed DRM times. MoE admission was short by 5,360 MiB. Add --check-moe without loading weights, fixed startup reasons, memory diagnostics, local window replay and tests. Preserve the shared-memory limit.

Nel CT il limite effettivo di lemond è 4 GiB con override temporaneo ancora presente. La GUI mostra il comando di eliminazione. Verificare al prossimo avvio e provare la rimozione solo su un modello sacrificabile. Con FLM caricato, verificare la capacità dell’host prima di aumentare la RAM del CT. Ripetere --pair-moe --sample quando sono disponibili almeno 35.726 MiB con la riserva rilevata. Restano aperti i tempi per processo e la qualifica RC.

44717e0 passed Bootstrap, comparative performance, Rocky RPM, signed Early.67 DNF and public verification. The handbook correction at f9ca396 passed CI and merged as c3da400. New local checks passed 61 benchmark tests, 93 Node tests, 11 NPU tests and both handbook renders without screenshots. Three of the 44 Studio tests require Unix sockets denied locally. Verify hosted Studio, browser, documentation and Rocky jobs on the new revision. No RC.

### ST-100 · Rocky 10 Lemonade build dependencies

The Early.68 build at 9a4d0b3 stopped while resolving systemd build packages. Let systemd-devel select matching macros through its conditional dependency on EL10 and compare both installed versions before downloading sources. The RPM spec, service limits, checksums and signing requirements are unchanged.

La build Early.68 si è fermata prima della compilazione per versioni diverse delle macro in BaseOS e dei file di sviluppo in AppStream. La correzione riguarda soltanto il container di build. Controllare la nuova compilazione, i test Rocky e la firma prima di proporre aggiornamenti. Early.67 resta l’ultima versione verificata sul CT.

At 9a4d0b3 the comparative job, 44 Studio tests, 93 Node tests and Chrome smoke passed. The PDF merge 421b2d7 changed only publications and all eight hashes checked. The macOS build was queued at checkpoint time. Rocky job 158520176501 rejected the conflicting systemd macro versions before compilation. The corrected build script passed bash -n and isolated checks for matching, mismatched and missing packages and a failed transaction. Verify actual dependency resolution, compilation, Bootstrap and the full signed channel on the next CI run.

### ST-99 · Report an unloaded NPU model before GPU startup

The resized CT reported 62,668 MiB available against a 35,726 MiB minimum. Early.67 stopped at npu-ready with load-model and no measured pairs. The downloaded FLM model was absent from the loaded list. Preserve known interruption reasons during offline analysis and guide the operator to Load in Studio without exposing the catalog or reporting timings.

Il CT vede 64.000 MiB totali e il limite effettivo di lemond resta 4 GiB. Nel file della prova interrotta compare load-model. Usare Load sul modello FLM presente su disco e controllare --preflight prima della prova MoE. Il comando non carica automaticamente i modelli.

Bootstrap, Studio, native package preview, documentation and the Rocky Lemonade job passed on 1449744. Early.69 is still building. The new reader passed 62 benchmark tests, 94 Node tests and both local handbook renders. Verify Chrome and hosted jobs on this revision. The reader change is for a subsequent package.

### ST-99 · Measured Qwen4 MoE and Qwen3 FLM request times

On Early.67, Qwen4 MoE on 41 GPU layers and Qwen3 on XDNA2 completed eight independent pairs with repeatable outputs per model. The median fell from 6.570 to 4.789 s. All four parallel windows had device activity. Both per-engine timing counts were zero. Archive the normalized rows and show whole-call rates and the meaning of exit 2 in the terminal and Studio.

La coppia richiede il 27,11% in meno e il vantaggio resta del 26,36% escludendo le pause. Le singole richieste rallentano su GPU e NPU. Il rapporto riguarda due lavori indipendenti. Non cambiare la selezione automatica dei motori sulla base di questa sola combinazione. Restano aperti i tempi per processo e il confronto con altri carichi.

At 81213c2 the hosted benchmarks, Studio with Chrome and documentation passed. The macOS jobs were queued at review. Early.69 at 1449744 passed the Lemonade and CUDA jobs and the Rocky server build was still running. This checkpoint passed 64 local benchmark tests, 95 Node tests and both local handbook renders. Replaying the normalized data with the original 44717e0 analyzer reproduced the timings. Verify the new browser and packaging jobs separately. No RC.

### ST-101 · Independent GPU and NPU chats in managed Studio

STRATO_PAIRED_CHAT=1 opts into two independent managed text streams. One uses a warm Qwen3-4B or Qwen4-35B-A3B Q4_K_M ggml HIP worker on gfx1151:0 at eight threads. The other explicitly selects qwen3-0.6b-FLM through the local NPU plugin. The proxy scopes cancellation and conversation IDs. The resident service rechecks admission, keeps cold starts and model changes exclusive and never substitutes another model. The default stays serial to protect individual response times. Models shows readiness at refresh.

Per la prova sul CT attendere l’RPM firmato che include questa modifica. Seguire rpm/README.md, caricare FLM e scaldare la GPU con un turno di chat. Verificare due conversazioni distinte e annullarne una. Le misure Early.67 sui lavori indipendenti precedono questa modifica. Restano aperte la prova reale del percorso Studio, l’attribuzione per processo e la qualifica RC.

Bootstrap CI, comparative performance and documentation passed at 8917d25. The PDF merge b46c9c8 changed only publications. Early.69 at 1449744 passed the Lemonade and CUDA jobs with the EL10 server build still running at review. This checkpoint passed 97 local Node tests, 64 benchmark tests, seven reference tests and five paired chat tests including both HTTP hops with simulated hardware. Three older Unix socket fixtures could not start here. Recheck all 49 bundled tests, Chrome and the installed Rocky service in hosted CI. Both handbook languages rendered locally.

### ST-101 · Keep cancellation available while control replies close

With two streams and consecutive control calls, two of 50 local stress trials lost the stop connection when all four HTTP handlers were still occupied. In opt-in paired mode the accept thread now allows up to 50 ms for a slot to become free. The four-handler cap, immediate generation conflict checks and default standalone behavior remain in place. The regression covers sustained saturation and a slot released during cancellation.

La nuova prova riproduce sia la saturazione prolungata sia la liberazione di un posto durante Stop. Dopo la correzione sono passati 200 cicli con entrambi gli ordini di avvio e 15 prove mirate. I motori erano simulati. Per la prova sul CT usare una build firmata che includa questa correzione, successiva a Early.70.

At 73596dd the hosted Studio job passed all 49 bundled tests, 97 Node tests and the Chrome smoke. Comparative performance and native package preview passed. The PDF merge 711ca7b changed only publications and all eight checksums passed. At review the macOS matrix and Rocky distribution were pending. The follow-up passed six paired tests, seven service tests and 22 HIP and ggml field and trace tests locally. Verify the new packaged check and physical device behavior. No RC.

### ST-102 · Verify one GPU response with an FLM draft

The opt-in Studio device draft:hip:gfx1151:0 runs a GPU-only control and a cooperative pass for one text conversation. After confirmation FLM on XDNA2 proposes one short continuation during Qwen3-4B target processing. The dense worker uses its own tokenizer and verifies up to seven proposals per pass. It discards the suffix at the first mismatch. Only matching input IDs, target decisions including EOS, finish reason and text permit a reply. This validation mode runs the GPU twice. No physical speedup is established.

Per la prova sul CT attendere server e plugin ggml HIP firmati con supporto textDraft. Caricare solo qwen3-0.6b-FLM sulla NPU. Eseguire xdna_draft.py --bench come stratostudio con GPU libera prima della prova grafica. STRATO_XDNA_DRAFT_CHAT=1 abilita la scelta esplicita in Chat options. Non occorre STRATO_PAIRED_CHAT. Confrontare tempi, attese e accettazione sui cinque casi. Mantenere esclusi MoE e modelli ricorrenti. Il primo obiettivo è verificare la parità su hardware reale.

At 9f00180 the Studio job passed 50 bundled tests, 97 Node tests and Chrome. The macOS parser was abandoned and the required Bootstrap gate failed. The verified PDF merge 13759e8 changed publications only. Rocky build 69 passed, with signing and public repository checks tracked separately. Locally the new checkpoint passed 70 benchmark tests, 98 Node tests, seven reference tests, C++ protocol and prediction checks and both handbook renders. A CPU build against pinned llama.cpp ce8635e3 ran tests/ggml_direct.py with synthetic weights, verifying 27/27 and 3/7 draft acceptances, rejection, rollback, the Python bridge and identical target results. The three older Unix socket fixtures require hosted Linux. Verify the new Bootstrap, Chrome, packaged HIP and signed DNF results separately. No RC.

### ST-103 · Verify a single Qwen4 MoE answer with an FLM draft

The opt-in Studio draft device now also supports Qwen4-35B-A3B-Q4_K_M on gfx1151:0 with 41 GPU layers and eight threads. Only qwen3-0.6b-FLM runs on XDNA2. The plugin and worker must both support draft replay for the MoE choice in Studio. If a checked block contains an error, the worker clears hybrid memory and replays the prompt and confirmed tokens once before continuing. Full control parity remains mandatory. The --bench-moe trial adds a sixth workload and reports replay counts, tokens and time. There is no physical speed claim.

Sul CT usare server e plugin HIP aggiornati insieme dopo la firma DNF. Lasciare la GPU libera e caricare solo qwen3-0.6b-FLM in Lemonade. Confrontare xdna_draft.py --bench e --bench-moe come stratostudio. Verificare identità, accettazione, attese e costo di ricostruzione prima di valutare un solo passaggio GPU. Per Studio abilitare STRATO_XDNA_DRAFT_CHAT=1 e confermare i due destinatari. La modalità sperimentale richiede due prove GPU per turno.

Bootstrap including Chrome and both macOS jobs, performance, native packaging and documentation passed at 5d91298. PDF merge b147481 passed all eight checksums. Rocky run 51328880433 was still building EL10 at checkpoint. Local checks passed 72 benchmark tests, 98 Node tests, seven reference tests, six paired service tests, five startup records and both handbook renders. A CPU build of pinned llama.cpp ce8635e3 passed the dense and hybrid Qwen4 fixtures with the packaged Python layout. With synthetic MoE weights, 114 and 770 input tokens, all 24 output IDs matched after errors following four or twelve correct tokens. The adapter rejected an altered replay count. Check hosted Chrome, Rocky, signed DNF and physical HIP / XDNA2 separately. No RC.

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

## ST-111 / ST-106 · Credential checks and XDNA trial diagnostics

Generate remaining test credentials at runtime, redact sensitive assertions and reject blank or legacy template SSO values. Check fixed credentials and run pinned Gitleaks in Bootstrap. Reject authenticated or credential-bearing URLs before page retrieval, including redirects. Diagnose incomplete XDNA trials by phase and operation. Close expired draft workers with a bounded timeout code.

On d1b39af [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51602400203) passed all 50 bundled tests, 99 Node tests and Chromium. Native packaging, cluster, performance and documentation passed. The macOS job was cancelled. On f74132b [Early.79](https://github.com/desalvo/stratotensor/actions/runs/51594640716) produced nine RPMs. [DNF signing and the Rocky upgrade and rollback](https://github.com/desalvo/stratotensor/actions/runs/51605708339) passed. This checkout passed five credential tests, 30 Chat web tests, seven transport tests, 14 account tests, seven reference tests and 99 benchmark tests on rerun after one FLM timeout. The local pattern check reproduced both authenticated URLs at fe44ebf lines 78 and 117 and reported no findings in 427 current text files. Four candidate matches in the documentation inventory were verified source digests. The private GitGuardian incident is unverified. Local bundled tests passed 48 of 51, including both deadline branches. The sandbox rejects Unix sockets. Local Chromium lacks its executable. Hosted checks on this change are pending.

Check the exact Bootstrap, macOS, Rocky and public DNF runs. Match private alerts to their detector, commit, file and line before disposition. On an idle CT with matching packages run --check-stream and then --bench-moe only after stream-ready. Inspect failure.step on incomplete runs. No new physical result or RC qualification.

## ST-111 · Verified scans and administrator guide

Verify hosted credential and inference checks. Pair the two Studio views in the English and Italian administrator guides and document the conditional XDNA stream and MoE tests.

On 85392b1 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51606880446) passed. The [credential check](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107688) covered 427 text files. The four Gitleaks candidates matched recomputed tokenizer source digests. No unresolved local scan results. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107249) passed 51 bundled tests, 30 Chat web tests, 100 Node tests and Chromium. [Comparative performance](https://github.com/desalvo/stratotensor/actions/runs/51606880471) passed 99 tests and native checks. [Cluster recovery](https://github.com/desalvo/stratotensor/actions/runs/51606880382) passed. [Documentation](https://github.com/desalvo/stratotensor/actions/runs/51606880412/job/159509261957) failed on 53% page coverage in the Italian administrator guide. Both revised guides passed local rendering with the previous captures and the unchanged 55% threshold. Fresh capture and publication are pending. [Early.79 on the public DNF channel](https://github.com/desalvo/stratotensor/actions/runs/51606929469/job/159509272010) passed installation for Studio and three HIP plugins. [Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396) was building and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51606880373) was queued at this checkpoint.

Verify the private GitGuardian incident against its detector and location. Keep historical notifications intact. After checking signed Early.80 availability, test --check-stream and then --bench-moe on the physical XDNA2 host. No RC designation.

## ST-111 · Prompt checks and Linux service accounts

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
