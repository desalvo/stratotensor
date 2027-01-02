# stratotensor — portable handoff

**UAHP v1.0 • 2027-01-02**

Repository: [desalvo/stratotensor](https://github.com/desalvo/stratotensor)  
Authorized development branch: `ci/xcode-27`
Baseline source commit: [`37ddd830a36b452656e5e8fb1cc3e99e14c413ff`](https://github.com/desalvo/stratotensor/commit/37ddd830a36b452656e5e8fb1cc3e99e14c413ff).

## ST-249 · Xcode 27 · 2027-01-02

Validate Xcode 27 and the macOS SDK on Apple Silicon before CMake, Rust, the Metal probe and the portable trial. Require both SDK checks in the RC evidence reader. This branch carries no DNF or Pages publication.

Prima delle prove CMake, Rust, Metal e Studio portatile su Apple Silicon si controllano Xcode 27 e SDK macOS 27. La verifica della RC richiede entrambi i controlli. Questo ramo non pubblica su DNF o Pages.

The baseline 37ddd83 passed Bootstrap and macOS validation. Check both new ARM64 jobs on ci/xcode-27. The existing main RC receipts and the released Studio build remain unchanged.

[Current virtual RC evidence](.handoff/virtual-rc.md) · [Check the receipt for the exact main commit](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml)

[Studio and Linux server trial](packaging/trial/README.md) · [Istruzioni in italiano](packaging/trial/LEGGIMI.md). [Linux and Rocky evidence](.handoff/lxc-trial.md) verified on b3182a8. [Linux Auto verification](.handoff/auto.md) passed for x86_64, ARM64 and Rocky 10.3 at 7289d3b. [Portable Studio validation](.handoff/portable.md) passed on dd325b1 including macOS 15 and the Linux systemd user service restart. ARM64 latency dropped by 66.7–80.4% on three fixed inputs. Both numeric questions failed on both revisions. Linux GPU candidates require physical validation. NPU inference and model management use the local Lemonade adapter. Physical placement needs independent verification. No RC designation.

[Personal memory](docs/personal-memory.md) is available in managed Chat and the CLI. It defaults to off. This checkpoint includes per-chat pause, Italian and English preference learning, server-side context selection and backup restore checks. Local suites passed 87 Python and 55 Node tests, with overlapping coverage. All four triggered CI workflows passed. The d1dac3a merge changed only the six PDF publications and their metadata. See [CI scope and validation](docs/HANDOFF.md#personal-memory-and-ci-scope).

[Managed CPU training](docs/cpu-training.md) includes sample generation and opt-in adaptation. [Training measurements](.handoff/cpu-training.md) cover both adaptation and replay. Local verification now covers 94 Python and 56 Node tests. [Verified integer lookup](docs/rag.md#reading-an-integer-verbatim) is separate from generative quality.

The historical implementation estimate was 98/100. One point above 97 for five locally tested software changes across artifact, retrieval, MCP, cluster and comparison criteria. This is a judgment, not a weighted task count or RC pass rate. Physical qualification belongs to stable. The virtual CI matrix is measured independently. See [criteria and open evidence](docs/rc-criteria.md).

[Prior application CI](https://github.com/desalvo/stratotensor/actions/runs/50349245587) passed with the revised profile selection. Use c13e5b5 or newer for that behavior. The [early.48 native packages](https://github.com/desalvo/stratotensor/actions/runs/50348224836) contain the earlier application at babf769. The updated trial kit uses the new application with unchanged native executables. No RC, tag or signed release.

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

RC4 releases redundant HIP/CUDA host buffers after upload, groups partial offload, expands K-quant AVX2 prefill and bounds the XDNA2 helper by the GPU answer. RC5 adds Stop during cold load and helper I/O, checks full GPU placement, compares bilingual follow-ups with real 8B–32B profiles, and verifies batches of up to 16 literal numeric fields. Review [native](docs/native-dense.md), [GPU](docs/gpu-stability.md), [XDNA2](docs/xdna-stability.md), [GGUF](docs/large-models.md) and [retrieval](docs/rag.md) for reproduction. Physical calibration, 70B and 120B inference, independent hosts and production checks remain open.

La RC4 ottimizza le proiezioni e l’uso della memoria, la RC5 verifica annullamento, collocazione dei pesi e risposte su più turni. La prova virtuale va ripetuta sul nuovo commit. La qualifica stabile richiede ancora dispositivi fisici, host indipendenti, revisione e firme di produzione.

## ST-152 and ST-153 · RC3 Linux mapped weights and CPU comparison

The optional Linux CPU path maps a private GGUF read-only. Rust sends checked matrix offsets and inline norms through a private pipe. A 64-position prefill window reuses each matrix before proceeding. The 34-job matrix now requires real Qwen3 32B chat, cancellation and reuse, plus an 8B comparison with resident weights. The additional CPU comparison installs only the verified Studio server RPM on a disposable Rocky 10 guest.

On e85e937, native 4B passed 5/5, grounded answers scored 2/3 plain and 3/3 with policy. The 8B and 14B CPU trials on real weights returned 4 and EOS after cancellation and matched serial generation. All three Portable trials, Bootstrap push, four-guest recovery and five GPU build targets passed. The separate CPU comparison failed during install because it included optional HIP packages. Repeat on this candidate. Only a fresh ordered 34/34 receipt qualifies its virtual RC checks. No publication or CT changes.

[Native Qwen3](https://github.com/desalvo/stratotensor/actions/runs/51944092214) · [Accelerator builds](https://github.com/desalvo/stratotensor/actions/runs/51944092150) · [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/51944092126) · [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51944092134) · [Cluster](https://github.com/desalvo/stratotensor/actions/runs/51944092132) · [CPU comparison failure](https://github.com/desalvo/stratotensor/actions/runs/51944977999)

RC3 permette di mappare i pesi in sola lettura su Linux. La verifica richiede ora una risposta reale del 32B dopo interruzione e il confronto tra memoria residente e file mappato su 8B. Su e85e937 sono riuscite le prove 8B e 14B, le compilazioni GPU e i tre trial. Il confronto CPU aggiuntivo ha tentato di installare anche i plugin HIP. La correzione seleziona il solo server verificato. Per la stabile restano le verifiche di produzione, le firme di distribuzione e le prove fisiche.

## ST-147 to ST-151 · RC2 inference and RC3 recovery

RC2 adds bounded native Qwen3 8B, 14B and 32B profiles, read-only operator GGUF sets, GPU Q5_K projections, reduced last-layer work and deadline-aware XDNA2 assistance. RC3 exercises repeated cancellation, peer failures, large-model admission, hosted SDK builds and real 8B and 14B CPU chat.

The first virtual RC passed 29/29 on d578bcc. The new cycle requires 33 jobs from eight workflows on one commit, including ordered Bootstrap and macOS checks. Verify the current receipt before reporting a pass. Physical device trials, larger weights, independent hosts, production review and distribution signatures remain open. No tags, publication, deployment or CT changes.

[First receipt · 29/29](https://github.com/desalvo/stratotensor/actions/runs/51937272582) · [Current candidate](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml)

RC2 estende il decoder nativo fino al profilo 32B, il catalogo locale e i percorsi GPU e NPU. RC3 verifica il recupero dopo interruzioni e guasti e aggiunge le compilazioni HIP e CUDA e le prove CPU con pesi 8B e 14B. I 29 controlli della prima RC sono riusciti su d578bcc. Per questo ciclo verificare tutti i 33 job sulla stessa revisione. Restano aperte le prove fisiche e produttive per la stabile.

[Native models](docs/native-dense.md) · [Local GGUF](docs/large-models.md) · [GPU](docs/gpu-stability.md) · [XDNA2](docs/xdna-stability.md)

## ST-146 · Repeatable guest profiles and a read-only RC receipt

The four Linux guests use the same CPU and BLAS profile and check FP32 before training. Portable Studio verifies four direct readings, including two crossed controls. The Virtual RC receipt workflow can attest all 29 jobs on one main commit without changing that revision.

On a49e867 the Bootstrap push passed, including 51 provider tests, 128 Node tests, the speech consent check and 65 mapped technical controls. Qwen3 passed 5/5 native cases. Vulkan software and paravirtual Metal each matched 222/222 outputs. DEB, RPM and OCI passed on two architectures with disposable test signatures and APT/DNF verification. Docker matched 135 tensors and quorum passed. The guest coordinator exited on SIGSEGV after three listeners started. Its cause requires an instrumented replay. SmolLM2 matched decoder tokens but failed the four free numeric responses. See the run links for the snapshot at checkpoint time.

[Portable Studio trial (queued)](https://github.com/desalvo/stratotensor/actions/runs/51929736575) · [Comparative performance (in_progress)](https://github.com/desalvo/stratotensor/actions/runs/51929736526) · [Native package preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736527) · [macOS validation (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736534) · [Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736577) · [Repository signing preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736520) · [Native Qwen3 (success)](https://github.com/desalvo/stratotensor/actions/runs/51929736525) · [Cluster fault recovery (failure)](https://github.com/desalvo/stratotensor/actions/runs/51929736604)

Le quattro VM condividono un profilo CPU e BLAS con verifica FP32 iniziale. Il trial controlla la lettura esatta su quattro combinazioni di ordine e valore. Su a49e867 restano quattro errori numerici di SmolLM2 in generazione libera. La ripresa Docker ha confermato 135 tensori, mentre il coordinatore nelle VM si è arrestato. La verifica della revisione corrente si legge su GitHub Actions. Restano esclusi tag, pubblicazione e modifiche al CT.

## ST-140 to ST-145 · Virtual RC matrix

The owner accepts virtual trials and disposable test signatures for the RC. Physical and production qualification remains mandatory for stable. The read-only --virtual-rc check requires 29 jobs on one SHA across eight workflows. No release, deployment or CT changes.

On d5cd3ee all 23 extended checks passed, including the three extracted kits, Rocky 10.3 and a real systemd user restart. The ARM64 comparison preserved token parity but neither free numeric answer passed strict scoring. Check the current commit independently. Local checks passed 18 CTest, 133 benchmark tests, 65 mapped technical controls and 36 wheel records. Three provider tests require Unix sockets denied locally. The focused Chromium trial recognized all four words and measured 35.2 ms WebM offset. Vulkan on llvmpipe matched 222 scalar values exactly.

[ci.yml](https://github.com/desalvo/stratotensor/actions/runs/51886986796) · [macos.yml](https://github.com/desalvo/stratotensor/actions/runs/51887377461) · [trial.yml](https://github.com/desalvo/stratotensor/actions/runs/51928018919) · [cluster.yml](https://github.com/desalvo/stratotensor/actions/runs/51887045977) · [package-preview.yml](https://github.com/desalvo/stratotensor/actions/runs/51887076449)

La RC ammette prove virtuali e firme di test. Le prove fisiche e produttive sono obbligatorie per la stabile. La revisione d5cd3ee ha superato i 23 controlli precedenti. Ripetere i controlli sulla nuova revisione con la matrice di 29 job. I risultati numerici del modello restano distinti dall’estrazione esatta. Nessuna pubblicazione o modifica al CT.

## ST-139 · Review and measure the exported recording

Studio now offers local playback of a WebM recording using a temporary Blob URL. The player pauses on a hidden tab and releases the preview on edit or close. The Chromium test decodes the exported Opus pulse, reads the moving playhead from VP8 video frames and requires less than 180 ms of offset. It stages a WAV excerpt from a private Library entry for explicit confirmation against a synthetic endpoint.

The local run passed 114 Node tests across Studio, control, MCP and cluster, plus 77 Python tests for accounts, web, retrieval, workspace and recovery. A one-second cut preserved both full-scale samples. The browser test requires Chrome in CI because the local launcher has no installed binary.

On 9007029, [three-member quorum recovery](https://github.com/desalvo/stratotensor/actions/runs/51884300559/job/160410746514) and [132 benchmark tests and native CPU kernels](https://github.com/desalvo/stratotensor/actions/runs/51884300508/job/160410747108) passed. The [existing Early repository check](https://github.com/desalvo/stratotensor/actions/runs/51884322577) passed. [Package previews](https://github.com/desalvo/stratotensor/actions/runs/51884300513), [Docker recovery](https://github.com/desalvo/stratotensor/actions/runs/51884300559), [baseline comparison](https://github.com/desalvo/stratotensor/actions/runs/51884300508) and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51884300524) have separate results. Review the latest Bootstrap matrix on the new commit. Push concurrency replaces a pending [earlier Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51884300576).

Keep ST-129 open for physical devices and actual audio inference. Keep ST-133 open for independent training hosts. The 98/100 historical engineering estimate remains separate from the mandatory manual CI, model, accelerator, licensing and signed delivery criteria. No publication.

IT · Studio consente di rivedere la registrazione WebM in locale. Il test confronta un impulso audio con il cursore del video e controlla che per inviare un estratto privato occorra confermare. Superati 114 test Node e 77 Python. Restano da verificare il comportamento sui dispositivi fisici e il risultato di modelli audio reali.

## ST-135 to ST-138 · Recovery, provenance and candidate checks

The CPU MoE recovery lab now supports a private Docker bridge and loopback. Native evidence can be rebuilt from a pinned Git archive. The preview verifier checks package contents against separate build records and ties the OCI software inventory to an image configuration. The manual CI checker validates both workflows for a single main commit.

54 local tests passed, including eight generated DEBs, tamper detection and simulated Actions responses. On x86-64, scalar, AVX2 and AVX-512 Q4 and five packed AVX2 formats had zero maximum absolute error on the fixed inputs. In a separate loopback trial the third worker stopped during step five. Two workers resumed from step four. All 135 tensors and the checkpoint digest matched serial training at step 12, with 5.306523 bits per byte over 11,944 prediction targets.

On 6a6a0f0, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51880536018) and the [macOS scope decision](https://github.com/desalvo/stratotensor/actions/runs/51880536068) completed successfully. The application-only scope skipped the native matrices on that commit. Check the [new runs](https://github.com/desalvo/stratotensor/actions) against the current SHA before recording their results. The [feed-only] marker suppresses PDF and Pages updates.

The 98/100 engineering estimate is separate from RC acceptance. A single host cannot qualify multi-host resilience. Physical accelerators, broader model and media trials, distribution signatures, and both manual CI checks require independent evidence. No tag or publication.

IT · Superati 54 test locali. Dopo la perdita di un processo al quinto passo, due processi hanno ripreso dal quarto e riprodotto tutti i 135 tensori e il digest del controllo seriale. Il laboratorio può isolare i nodi in quattro contenitori su un solo host. Le nuove verifiche coprono il contenuto dei pacchetti, la provenienza delle immagini, i calcoli nativi e la corrispondenza delle revisioni in CI. Le verifiche fisiche e le firme restano separate.

## ST-134 · Six-layer replay and native checks on 2ea948d

The six-layer CPU trial reproduced the complete 3,643,392-parameter checkpoint after changing from three to two worker processes on one host. The 387 tensors and the NPZ SHA-256 matched a separate serial run. See the [replay commands](https://github.com/desalvo/stratotensor/blob/main/docs/moe.md#six-layer-replay--26-december-2026).

On 2ea948d, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51879789323) passed Linux x86-64, ARM64 and Windows builds. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51879789323/job/160396226005) reproduced 5.123211 bits per byte and 203,082,184 application bytes for the smaller 334,848-parameter trial. Training took 0.226 s serial and 0.294 s over loopback on that runner. [macOS 26 ARM64](https://github.com/desalvo/stratotensor/actions/runs/51879789325/job/160396271244) passed all 18 CTest and 12 Rust tests. [DEB, RPM and OCI previews](https://github.com/desalvo/stratotensor/actions/runs/51879789358) passed on x86-64 and ARM64. [PDF and Pages jobs](https://github.com/desalvo/stratotensor/actions/runs/51879789384) were deliberately skipped. The manual rc-evidence gate did not run.

The engineering estimate remains 98/100. Validate independent machines, real accelerator workloads, model and device coverage, signed distribution and manual gates for a single candidate before RC designation.

IT · La prova locale a sei strati ha riprodotto i 387 tensori e l’impronta dell’intero archivio dopo il cambio del numero di processi. Sul commit 2ea948d sono riusciti Bootstrap, macOS ARM64, le prove dei pacchetti e le immagini OCI. La CI ha confermato il risultato del modello più piccolo. Nessuna pubblicazione. Restano necessari i test su host fisici indipendenti e i controlli manuali sulla revisione candidata.

## ST-131 and ST-132 · Synchronous CPU MoE training

The optional CPU MoE trainer now distributes causal windows across two to eight mutually authenticated workers with a per-step transfer ceiling. A single coordinator commits Adam updates and can resume on a different worker count. The compare command checks all model and optimizer tensors before held-out evaluation.

Local checks passed 16 MoE and six small Transformer tests. With five windows per step the process count changed from three to two after step six. At step 12 all 135 tensors matched serial execution byte for byte. Killing one worker left the last checkpoint usable and the incomplete step unapplied. Tests also rejected incorrect certificate pins, invalid receipts, a changed moment and an insufficient transfer budget.

A separate 334,848-parameter CPU run used accounts.md and recovery.md for 24 steps with four 96-byte windows per step. On docs/it/README.md and docs/architecture.md both paths scored 5.123211 bits per byte over 11,944 prediction targets. One local run measured 0.438 s serial and 0.783 s over three loopback workers, excluding startup. Application traffic totaled 203,082,184 bytes. This result is specific to one host and shows no speed advantage. The separate transfer regression passed 350 + 125 + 125 steps and six cached decoding comparisons.

Previous Studio source e501671 passed [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51809162344) and documentation. The macOS workflow classified that push as Studio only. Check the CI runs for this new source separately. The [feed-only] marker suppresses the automatic PDF and Pages publication for this cycle. No package publication, tag or CT change.

Still required are independent physical hosts and accelerators, realistic corpora and performance trials, remaining model and device coverage, signed stable delivery and the manual candidate gates. Preserve the historical 98/100 engineering estimate separately from release qualification.

IT · La CLI MoE distribuisce le finestre su CPU con TLS reciproco e limite di traffico. Passando da tre processi a due, tutti i 135 tensori hanno coinciso con l’esecuzione seriale. Dopo un guasto il passo incompleto non è stato applicato. Su un solo host la prova da 334.848 parametri ha dato 5,123211 bit per byte in entrambi i casi, con 203.082.184 byte di traffico. Il percorso seriale è risultato più veloce. Restano da qualificare macchine e acceleratori indipendenti.

## ST-130 · Studio media evidence on e501671

The [Chromium test](https://github.com/desalvo/stratotensor/actions/runs/51809162344/job/160169899385) on e501671 exercised local and private input, an SRT import, PCM selection, playback cancellation, WAV, PNG, WebVTT and SRT downloads, and a real-time WebM recording with VP8 and Opus track identifiers. The browser rejected an incompatible model, honored a dismissed confirmation and sent only the selected WAV after approval to a synthetic provider.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162344) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162353) · [macOS validation (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162342). The macOS workflow classified this as a Studio change. Both native ARM64 and rc-evidence were skipped. The prior [native job on ad6dad2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) succeeded.

The test checks the WebM header and codec identifiers. It does not evaluate synchronization or speech quality. Separate physical trials and a manual RC gate on one candidate remain necessary.

IT · Su e501671 Chromium ha verificato cinque percorsi di esportazione e il consenso all’invio del solo ritaglio. WebM è stato controllato tramite intestazione e identificativi delle tracce. Restano da misurare sincronizzazione e qualità su dispositivi e modelli reali. Per questo aggiornamento di Studio il flusso macOS ha eseguito soltanto la selezione delle prove.

## ST-128 and ST-129 · Audio clips and captions

Studio now trims and measures private or local PCM recordings, imports and rebases captions, renders waveforms and stages a selected excerpt for an audio-capable chat. Browser playback and real-time WebM require end-to-end verification.

All five push workflows passed on ad6dad2, including [macOS 26 ARM64 attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) after a queue cancellation. The later documentation merge at 6598b55 is the base of this change. Local regression checks passed 67 Node and 172 Python tests. FFprobe read WAV, PNG, SRT and WebVTT from the local canvas harness. A one-second selection matched all 44,100 stereo frames. The local Chromium launcher lacks its browser binary. Check the new Bootstrap browser run separately.

Verify WebM audio and video tracks, cancellation and scoped provider consent in Chromium, then repeat on physical devices with an approved model. Keep the 98/100 historical implementation estimate separate from qualification. Remaining RC work includes accelerator coverage, independent cluster hosts, distributed training, signed stable delivery and the manual candidate gates. No package or tag change.

IT · Studio ritaglia WAV PCM locali o privati, misura i canali, importa e riallinea sottotitoli e prepara gli allegati alla chat. Le prove locali hanno verificato quattro formati e 44.100 campioni per canale. Restano da verificare riproduzione, WebM, consenso nella chat, dispositivi e modelli reali. Il secondo tentativo macOS è riuscito sulla precedente revisione ad6dad2.

## ST-127 · Recovery evidence on ad6dad2

The [three-voter test](https://github.com/desalvo/stratotensor/actions/runs/51804206979/job/160154160997) on ad6dad2 passed leader loss, minority isolation, lease replacement, stale-owner rejection, checkpoint recovery and the systemd user timer. One client path at 1 Mbit/s and 40 ms per direction transferred 28,159 bytes upstream and 35,308 downstream in 2,034 ms for the full read, submit, claim and finish sequence. The deterministic CPU checkpoint matched 120 uninterrupted steps after a 60-step pause, encrypted archive, restore and reassignment. Managed MCP read the same three counts and source digests over JSON and SSE.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207152) · [Cluster fault recovery (success)](https://github.com/desalvo/stratotensor/actions/runs/51804206979) · [Comparative performance (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207202) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207134) · [macOS validation (queued at checkpoint)](https://github.com/desalvo/stratotensor/actions/runs/51804207162). The [first macOS job](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160154204019) was cancelled in queue. Check [attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) for its final outcome.

The five push workflows refer to source revision ad6dad2. A push does not invoke the manual RC gate. Keep the 98/100 historical engineering estimate separate from qualification.

IT · La prova ha usato tre processi etcd su un host. Il traffico mTLS limitato a 1 Mbit/s con ritardo di 40 ms per direzione ha richiesto 2,034 s per l’intera sequenza. Dopo migrazione e ripresa, lo stato al passo 120 coincide byte per byte con quello continuo. I tre valori e le impronte delle fonti MCP coincidono fra JSON e SSE. Restano necessari host indipendenti e verifiche manuali sulla stessa revisione candidata.

## ST-124 and ST-125 · Recovery and authenticated streaming

Renewable job leases, verified training checkpoint migration, constrained TCP tests and bounded MCP SSE are implemented. Early.84 remains the installed-channel baseline. No release or tag.

All four push workflows passed for 040aa02345caf2fb67426ebf5ce8f1be997c2839 including [macOS ARM64 attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51798619855/job/160150149092). The first macOS job was cancelled. The subsequent 0566747 merge changed PDF publications only. On the new changes, 56 Node and 172 Python tests passed locally. Compare the new push and cluster runs before qualifying the ledger.

Keep the 98/100 historical engineering estimate separate from release approval. Verify three independent hosts, physical accelerator coverage including Metal, large and distributed training, multimedia backends, mobile devices, signed stable delivery, supply-chain checks and manual Bootstrap and macOS RC jobs on a single candidate.

IT · Il secondo tentativo macOS su 040aa02 è riuscito. Il registro supporta rinnovo, pausa e migrazione con checkpoint verificati. Il client MCP legge JSON ed eventi SSE con limiti. Le prove locali non sostituiscono le verifiche fisiche, la distribuzione firmata e i controlli manuali sulla revisione candidata.

## ST-122 · Early.84 results and targeted checks

Early.84 matched Early.82 across all 96 measured rows. Neither assisted policy beat GPU alone. ST-122 adds an optional adaptive retry check, direct selection for unambiguous context and separate local search filter diagnostics.

Local tests against dd3fd02 plus this change passed 59 XDNA, 21 pipe, 36 chat search, 8 knowledge web and 20 Node cases. Both new CLI options reached the account check in an isolated package layout. Push CI pending. No new package, tag or deployment.

Retain GPU routing. On a future authorized build compare --check-source with --check-assist and test --bench-moe --adaptive-realign. Verify actual Google and Bing responses on the deployment network. Per-process placement and RC criteria remain open.

IT · Confermata la parità su 96 righe. La GPU da sola rimane più veloce. Il nuovo controllo evita rilanci tardivi e distingue gli indici non validi dalle classificazioni omesse. Verificare i percorsi modificati sul prossimo pacchetto autorizzato e i motori di ricerca sulla rete di destinazione.

## ST-119 · ST-121 · Early.84 signed channel verification

Early.84 is available through the signed DNF channel. The release includes the GPU reduction, bounded ggml and FLM transport, single-process Lemonade binding checks, short-answer bypass and separate Google and Bing tests. To test web access, save enabled engines in Plugin Manager and run each named test. Open-Meteo cannot substitute for general web search.

All six push workflows passed at 90f0765 including [Studio](https://github.com/desalvo/stratotensor/actions/runs/51719902855/job/159883798776) with all 51 bundled tests and browser smoke. The [EL10 test](https://github.com/desalvo/stratotensor/actions/runs/51719902853/job/159889837042) rejected a simulated NPU to CPU switch. The 54ec737 merge touched only publications. [Signing](https://github.com/desalvo/stratotensor/actions/runs/51726612808) verified ten Early.84 RPMs and the Early.75 upgrade and rollback. [Public installation](https://github.com/desalvo/stratotensor/actions/runs/51727949178/job/159909952644) verified the embedded worker as stratostudio, HIP payloads, Lemonade dependency and tamper rejection. The synthetic timing comparison measures software overhead only. Hardware parity and live provider responses remain open. No CT changes or RC designation.

IT · Versione firmata pubblicata e installata in prova su Rocky Linux 10. Prestazioni reali di GPU e NPU e risposte dei motori sulla rete di destinazione restano da misurare. La velocità NPU non blocca la RC.

## ST-119 · ST-121 · Early.84 accelerator paths and provider checks

Reduce GPU partial maxima with one 32-lane group per row, exchange ggml and FLM frames in bounded chunks and keep both NPU binding checks in one worker. Skip redundant cooperative runs for short live answers. Add opt-in admin checks for saved internal engines and report failed fallback attempts.

The Early.83 channel passed its public test. A deployed Google-only general search reported access denied while local readiness passed. Cause unknown. From 3174c3c, 34 web tests, 21 pipe tests, 55 XDNA tests, 27 Node tests and 560 CPU selection checks passed locally. Three fixture launches in the full Studio suite require Unix sockets denied here. Verify those in CI. See the [synthetic comparison](https://github.com/desalvo/stratotensor/blob/main/docs/benchmarks-gfx1151.md#early84-software-overhead--costi-software). Physical speed, output parity and real provider access remain unverified. NPU throughput is outside RC blockers. Early.84 signing awaits CI.

IT · Ottimizzati il calcolo dei massimi sulla GPU e lo scambio dati con GPU e NPU. Il test locale del plugin non verifica l’accesso a Google. Salvare i motori autorizzati e testarli separatamente. Le misure locali riguardano il software, la verifica fisica resta aperta.

## ST-119 · Signed Early.83 available on Rocky Linux 10

The Early DNF channel now carries all ten signed EL10 x86_64 RPMs built from fa9cb49, including the optional embedded SearXNG worker. Upgrade stratotensor-release-early to 1-4 in its own transaction before updating Studio and installing the plugin. See the [installation steps](https://github.com/desalvo/stratotensor/blob/fa9cb49/rpm/README.md#embedded-searxng).

[Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51704754091), macOS ARM64 and the [RPM build](https://github.com/desalvo/stratotensor/actions/runs/51704753978) passed on fa9cb49. The bb38bd4 merge changed only PDF publications and metadata. [Signing](https://github.com/desalvo/stratotensor/actions/runs/51713887076) verified all ten packages and tested the Early.74 to .83 upgrade and rollback with database preservation. The [public Rocky 10 test](https://github.com/desalvo/stratotensor/actions/runs/51715243890/job/159868612293) rejected tampered inputs, installed Studio and SearXNG Early.83, checked plugin startup as stratostudio, removed the plugin and verified Studio. Google and Bing dispatch used offline fixtures. Verify live provider behavior from the target network. NPU throughput remains nonblocking. No CT changes or RC designation.

IT · Early.83 è disponibile sul canale firmato. Aggiornare prima la configurazione DNF alla 1-4, poi Studio e i plugin installati. Il plugin SearXNG è facoltativo e include il motore. Restano da verificare le risposte reali di Google e Bing dalla rete del CT.

## ST-119 · Early.83 embedded search delivery

Package optional SearXNG with the Studio RPM workflow. Check its payload before signing, deliver the DNF 1-4 filter with the plugin and verify local readiness and removal as part of channel testing.

On a8a4f3f the [EL10 plugin](https://github.com/desalvo/stratotensor/actions/runs/51685969038) passed isolated startup and offline Google and Bing dispatch. Bootstrap, native preview, documentation and macOS validation passed, the latter on retry. The f5ddc9a merge changed publications only. All 12 local DNF tests passed. Signed Early.83 publication and public installation await CI. Live search still needs verification on the deployment network. NPU throughput remains nonblocking. No RC designation.

IT · Il controllo del processo isolato è riuscito. Per Early.83 verificare firma e installazione pubblica, poi provare le ricerche dalla rete di destinazione. Aggiornare prima il pacchetto di configurazione DNF.

## ST-119 · Isolated worker readiness

Verify all 35 wheel digests, cross-check upstream requirements and terminate the one-shot engine after closing its response socket. Exercise both live worker readiness and offline dispatch in the RPM test.

On bc96a81, native package preview passed. The [EL10 test](https://github.com/desalvo/stratotensor/actions/runs/51685511318) installed the RPM and built and scored Google and Bing requests with simulated responses. The separate process readiness check failed. The bf9151f merge changed publications only. Local web tests passed 32 chat and eight import cases. Recheck the installed plugin and external provider availability separately.

IT · La verifica delle richieste simulate ha superato i controlli in processo. Ripetere la verifica del processo isolato prima di proporre il pacchetto.

## ST-119 · Rocky runtime installation

Pin 35 Python dependencies for the embedded worker and provision CPython 3.12 before switching the disposable installation test offline. The plugin needs no listening service.

On 69b8e0b, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51685041255), native package preview and comparative tests passed. The PDF-only merge is 97a668a. The [first plugin build](https://github.com/desalvo/stratotensor/actions/runs/51685041275) produced the RPM but installation rejected the Python dependency. Recheck offline engine startup and both request paths. Apple runner pending.

IT · Il test isolato installa prima Python di sistema e disabilita la rete durante la verifica. Resta da controllare il plugin installato.

## ST-119–120 · Embedded search and Early.82 evidence

Embed optional SearXNG search for Google and Bing, distinguish provider failures, record Early.82 MoE parity and diagnose rejected NPU rankings. Fit both export guides. See [configuration](rpm/README.md#embedded-searxng) and [field results](docs/benchmarks-gfx1151.md#early82-field-results-on-strix-halo). The new local suites passed 32 chat web, 117 benchmark and 107 Node tests. The Rocky plugin build and live upstream behavior require separate verification.

ST-114–118 · Hosted verification

7efce0d passed [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51683601988), [native packages and OCI](https://github.com/desalvo/stratotensor/actions/runs/51683601897), [cluster](https://github.com/desalvo/stratotensor/actions/runs/51683601949), [comparisons](https://github.com/desalvo/stratotensor/actions/runs/51683601977). The [macOS ARM64 job](https://github.com/desalvo/stratotensor/actions/runs/51683601849) was queued at this checkpoint. The [manuals build](https://github.com/desalvo/stratotensor/actions/runs/51683601907) rejected a sparse final page. Both guides now fit seven pages. All six local PDFs passed the original layout check with prior screenshots. Hosted documentation needs a fresh build.

The worker tests unavailable in the local sandbox passed on Linux. Chromium exercised the managed exports. The fixed credential check and Gitleaks passed. Both x86_64 and ARM64 verified eight packages per format (DEB and RPM) plus OCI. Each exercised all 12 exports, byte-identical recovery and authorized MCP queries. The three-voter lab verified reading and backing up after leader loss, refused minority operations and restored the encrypted ledger. These are native preview artifacts. Early.82 is still the signed Studio channel build.

IT · Le prove dei worker sono riuscite su Linux. Confermati i pacchetti di anteprima per entrambe le architetture, il ripristino dei dodici formati e il recupero del registro con tre processi etcd su un host. La qualifica fisica su più macchine e le prove specifiche per la RC rimangono aperte. Stima invariata.

## ST-114–118 · Software checks after Early.82

Extend private document exports and approved web imports, add a read-only MCP client, verify cluster identity before ledger writes and expose warm benchmark comparability.

Early.82 source d8a3bf5 passed [Rocky](https://github.com/desalvo/stratotensor/actions/runs/51666654910), [signed DNF](https://github.com/desalvo/stratotensor/actions/runs/51675683687), [public install](https://github.com/desalvo/stratotensor/actions/runs/51677333195), [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51666654958), [macOS ARM64](https://github.com/desalvo/stratotensor/actions/runs/51666654894). The cd7407e merge changed only publication files. Rocky installed systemd build dependencies and ran the packaged MoE admission assertions. Signed installation passed. Close ST-100. Local development checks passed 107 Node and 116 benchmark tests. Of 234 Python application tests, 231 passed and three bundled worker cases require Unix sockets denied locally. The credential guard found zero fixed credentials. Hosted runs for this checkpoint are pending.

The Documents plugin now handles 12 formats. Reviewed URL imports cover five binary document types in Studio and two additional workbook formats in the operator CLI. Automatic chat lookup stays text-only. An isolated account exercised direct MCP quote retrieval and plugin denial. Check the packaged flow on x86_64 and ARM64, Chromium exports, the three-process etcd lab and cross-platform builds on the new revision. The previously signed Early.82 packages remain the reference for the ongoing CT benchmark.

Keep ST-113 open for physical MoE recovery. NPU throughput is informational. RC still needs the required platforms, multimodal execution, distributed training and recovery across independent hosts, release supply-chain checks and exact-candidate manual CI. No RC designation, deployment or new signed Early build.

IT · Esportazione privata in 12 formati, importazione esplicita di documenti web, client MCP in sola lettura, letture del registro su più nodi e confronto p95/p99 con verifica delle risposte. Il benchmark sul CT resta sulla Early.82. Il risultato della prima richiesta non dimostra lo stato della cache. Restano da verificare i dispositivi fisici e i requisiti della RC.

## ST-113 · Early.82 MoE recovery and source selection

Validate initial prefix agreement and subsequent divergence independently. Bound MoE snapshots by available host and cgroup memory up to 128 MiB. Require structured RAG selections, retain the HIP chat preference and keep NPU assistance optional.

Early.81 on ff1b83f passed [Rocky packaging](https://github.com/desalvo/stratotensor/actions/runs/51649002987), [DNF signing](https://github.com/desalvo/stratotensor/actions/runs/51658065185), [public installation](https://github.com/desalvo/stratotensor/actions/runs/51659497413), [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51649002905) and [macOS 26 ARM64 on retry](https://github.com/desalvo/stratotensor/actions/runs/51649003020/job/159704959123). The 7a12604 merge changed only publication files. Local Early.82 checks passed 115 benchmark, 100 Node, ten RAG and six credential tests. Both C++ modes passed strict syntax checks with the pinned headers. The worker loop passed a simulated protocol exercise. Hosted tests and signed packages for this change still require verification.

The Early.81 CT report matched 152 completed rows. All 16 snapshots exceeded 64 MiB. Context ranking fell back and one of four fact checks failed. Realignment stopped on analysis trial 2. Synthetic tests reproduce a validator fault consistent with that failure. After signed publication, run [--check-moe-recovery](docs/benchmarks-gfx1151.md#early82-recovery) with matching packages. Check saved state, GPU parity, rankingValid and contextFacts independently. No performance gain or physical Early.82 validation claimed. RC still requires candidate-specific manual CI, physical platforms and remaining product criteria. NPU speed is tracked separately.

## ST-112 · Early.81 optional XDNA2 assistance

Add bounded MoE checkpoint diagnostics, FLM first-content and token-prefix probes, one live prefix retry, adaptive GPU-only chat and parallel extractive context selection. NPU performance is optional for RC.

[Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396), [signed DNF](https://github.com/desalvo/stratotensor/actions/runs/51616730616) and [public verification](https://github.com/desalvo/stratotensor/actions/runs/51618618607) passed. On 65839d3 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51611085664) passed and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51611085498) failed after runner cancellation. Locally passed 111 benchmark tests, 45 web tests, six credential tests, five native protocol records and strict C++ syntax with the pinned headers in both modes. Of 231 application tests, 228 passed and three could not start a Unix socket provider in this sandbox. Check the hosted Studio tests, packaged synthetic MoE run and signed repository for the new revision.

Early.80 on the CT matched 144 measured rows. All 20 streamed prefixes diverged and 16 snapshot attempts saved no state. See the [field suite](docs/benchmarks-gfx1151.md#early81-field-suite). After signed publication, run --suite-moe on idle hardware. Review parity, restore reasons, time to first content, valid SSE pairs, source selection and answer facts. No Early.81 device or performance claim yet. Keep normal HIP, mandatory RC hardware, platform and security checks unchanged. The separate RAG experiment accepts supplied excerpts only and is CLI-only.

## ST-111 · Prompt checks and Linux service accounts

Check password labels in multiline test prompts and escaped newlines. Mock the Linux account lookup by its full name with explicit service UIDs. Test that neither device starts a worker when its service account maps to root.

On e3cc481 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51607915989) and [documentation](https://github.com/desalvo/stratotensor/actions/runs/51607916051) passed. The eb5548d merge changed only publications. All eight PDFs and 283 source hashes matched. [macOS ARM64](https://github.com/desalvo/stratotensor/actions/runs/51606880373) passed at 85392b1. [Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396) was building at this checkpoint. Six credential checks and 100 benchmark tests passed locally. The added rule reproduced the password label at fe44ebf in the Chat test. No findings in the current 427 text files. Hosted verification of this change is pending.

The two test reports were individually reviewed. The historical Chat input was synthetic and the XDNA lookup was a Python function name. No detector exclusions or history changes. After confirming signed Early.80 availability, verify stream stop and reuse, then MoE parity on the physical CT. RC qualification remains open.

## ST-111 · Verified scans and administrator guide

Verify hosted credential and inference checks. Pair the two Studio views in the English and Italian administrator guides and document the conditional XDNA stream and MoE tests.

On 85392b1 [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51606880446) passed. The [credential check](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107688) covered 427 text files. The four Gitleaks candidates matched recomputed tokenizer source digests. No unresolved local scan results. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51606880446/job/159509107249) passed 51 bundled tests, 30 Chat web tests, 100 Node tests and Chromium. [Comparative performance](https://github.com/desalvo/stratotensor/actions/runs/51606880471) passed 99 tests and native checks. [Cluster recovery](https://github.com/desalvo/stratotensor/actions/runs/51606880382) passed. [Documentation](https://github.com/desalvo/stratotensor/actions/runs/51606880412/job/159509261957) failed on 53% page coverage in the Italian administrator guide. Both revised guides passed local rendering with the previous captures and the unchanged 55% threshold. Fresh capture and publication are pending. [Early.79 on the public DNF channel](https://github.com/desalvo/stratotensor/actions/runs/51606929469/job/159509272010) passed installation for Studio and three HIP plugins. [Early.80](https://github.com/desalvo/stratotensor/actions/runs/51606880396) was building and [macOS](https://github.com/desalvo/stratotensor/actions/runs/51606880373) was queued at this checkpoint.

Verify the private GitGuardian incident against its detector and location. Keep historical notifications intact. After checking signed Early.80 availability, test --check-stream and then --bench-moe on the physical XDNA2 host. No RC designation.

## ST-111 / ST-106 · Credential checks and XDNA trial diagnostics

Generate remaining test credentials at runtime, redact sensitive assertions and reject blank or legacy template SSO values. Check fixed credentials and run pinned Gitleaks in Bootstrap. Reject authenticated or credential-bearing URLs before page retrieval, including redirects. Diagnose incomplete XDNA trials by phase and operation. Close expired draft workers with a bounded timeout code.

On d1b39af [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51602400203) passed all 50 bundled tests, 99 Node tests and Chromium. Native packaging, cluster, performance and documentation passed. The macOS job was cancelled. On f74132b [Early.79](https://github.com/desalvo/stratotensor/actions/runs/51594640716) produced nine RPMs. [DNF signing and the Rocky upgrade and rollback](https://github.com/desalvo/stratotensor/actions/runs/51605708339) passed. This checkout passed five credential tests, 30 Chat web tests, seven transport tests, 14 account tests, seven reference tests and 99 benchmark tests on rerun after one FLM timeout. The local pattern check reproduced both authenticated URLs at fe44ebf lines 78 and 117 and reported no findings in 427 current text files. Four candidate matches in the documentation inventory were verified source digests. The private GitGuardian incident is unverified. Local bundled tests passed 48 of 51, including both deadline branches. The sandbox rejects Unix sockets. Local Chromium lacks its executable. Hosted checks on this change are pending.

Check the exact Bootstrap, macOS, Rocky and public DNF runs. Match private alerts to their detector, commit, file and line before disposition. On an idle CT with matching packages run --check-stream and then --bench-moe only after stream-ready. Inspect failure.step on incomplete runs. No new physical result or RC qualification.

## ST-110 · Disposable test credentials

Generate disposable passwords, bearer tokens, API keys, URL credentials, OTPs and provider secrets at test runtime across Python, Node, browser, packaging and documentation fixtures. Assert that an authenticated URL is rejected both in managed Chat and as a SearXNG endpoint before DNS or connections. Production credentials and alert policies are unchanged.

For f74132b the hosted Studio browser tests confirmed restore after a transient 503, revalidation on focus, HTTPS device recovery and sign-out. Early.79 EL10 was building at the last check. On this checkpoint 29 search, six web transport, seven reference, twelve workspace and twelve benchmark tests passed locally, plus the packaging bootstrap/login and provider configuration checks. Of 50 bundled tests, 47 passed locally. This sandbox denies Unix sockets, affecting three fake worker tests. Recheck those on the hosted runner. A local pattern review of 18 changed test and fixture files found no static credentials. The private GitGuardian incident remains unverified.

Inspect hosted Bootstrap and native packaging checks. The old test examples from fe44ebf remain in history. This checkpoint does not change installed Studio behavior or request a new Studio RPM.

## ST-109 · Studio session recovery

Restore managed Studio sessions after reload and service restart using the original SQLite session, an origin-bound tab handle and an HttpOnly cookie. Check validity on return to a tab. Retry transient errors without dropping the handle. Web sign-ins last 24 hours by default or seven days with explicit personal-device consent. CLI stays at eight hours.

On 501d886, Bootstrap including browser, documentation and macOS passed. Early.78 packaging was still running at the last check. On this change 14 account tests, six control tests including restart and revocation, 45 web unit tests and the local authenticated Chat fixture passed. Hosted Chromium and the installed RPM checks are pending. The CT has not yet been tested with these changes.

Verify the hosted browser and signed EL10 jobs. After upgrading from Early.78 or older, sign in once on the same origin. On the CT, reload and return to the tab without opting into longer access. Check logout separately.

## ST-106 / ST-108 · FLM stop recovery, ordered web sources and clarification

After an interrupted FLM stream, retry only the same healthy in_use NPU binding until ready and expose a text-free --check-stream probe. Managed Chat supports drag ordering and keyboard controls for search providers, Google and Bing via SearXNG, Brave, Wikipedia and Open-Meteo. Clarify duplicate locations before fetching a forecast and show alternative web matches separately.

Prior ef274cb passed Bootstrap, signed Early.77 packaging and public DNF verification. Its independent macOS job was cancelled. On Early.77 the CT reported in_use 1 ms after FLM stop and ready at 51 ms. DuckDuckGo returned 202 and both weather services returned 200. Local checks passed 93 benchmark tests, 17 overlapping pipe tests in a staged install layout, 11 bundled NPU checks, seven reference tests, 28 Chat web tests, six web transport tests and 45 web UI unit tests. Simulated target comparisons matched across four policies. An authenticated HTTP fixture exercised place selection and offline handling. Local Chromium was missing. Hosted browser, signed packages, real provider responses and physical stream parity on this change still need verification.

Check the new CI and signed feed. Install matching packages on a free CT, run --check-stream with only Qwen3 FLM loaded, then --bench-moe if stream-ready. Verify search order persistence and location choice in managed Chat. See rpm/README.md for provider prerequisites.

## ST-108 · Private follow-ups and product numbers

Keep questions about personal messages and chat history on the server. Suppress ambiguous date-only follow-ups and preserve single-digit version and model numbers during public search. Prefer the updated build over Early.76.

All 12 chat search tests passed in isolation and the authenticated HTTP fixture verified automatic source selection, an offline turn and denial of a disabled connector. At fe44ebf, the Studio Node and browser tests passed on GitHub. Hosted validation on the new revision, signed RPM verification and real provider availability from the CT remain open.

## ST-108 · Automatic web search in managed Chat

Managed Studio Chat now routes public lookups from the current question. Local Italian and English rules distinguish public links, repositories, current facts, explicit searches and offline turns. Admins control connectors, domains, configured sites, DuckDuckGo HTML or a public SearXNG JSON endpoint in Plugin Manager. Older settings carry over. Search terms may leave the server automatically. No private cloud account is connected. Up to three quoted passages have inspectable links. Request failures leave a visible warning.

Prior c6158fa passed Bootstrap, independent macOS, performance, preview and documentation. Early.75 packaging was in progress at the last check. This change passed 11 chat web tests, six knowledge web tests and an authenticated loopback search with a simulated provider. Local Node tests passed across runs after correcting a test identifier and rerunning a transport timeout test separately. Both handbook languages rendered with 43 pages. The local browser launcher lacked its binary. Hosted browser, Rocky package and real public provider validation are pending.

Check the managed browser smoke and the new signed Early build. Verify search terms and public network policy from the CT, then inspect Web sources and repeat with senza web and a blocked connector. DuckDuckGo may throttle HTML requests. Check ST-106 and ST-107 independently on physical hardware. No RC designation.

## ST-106 / ST-107 · Streaming verification and NPU restart

On Strix Halo all 48 timed Early.74 outputs agreed with the previous run. All 24 FLM replies missed the final poll and assisted calls took 3.18% longer. The new opt-in experiment streams one FLM draft, checks the entire generated prefix and verifies adaptive windows with GPU recovery on disagreement. It can skip a late helper. The NPU RPM plugin saves one ready NPU language model at clean lemond shutdown and attempts one local restore on startup. Unload clears the intent. No downloads or automatic replacement.

Prior Bootstrap, Portable and Docs checks passed at 875e4f4. Independent macOS 26 validation passed on retry. The signed Early.74 channel passed publication checks. Local checks for this change passed 87 benchmark tests, 98 Node tests, the reference and field suites, C++ protocol and syntax checks, simulated verification with mock model primitives and both handbook renders. The bundled suite passed 47 tests with three AF_UNIX permission errors in this environment. Hosted CI, packaged Rocky execution and physical validation are pending.

After verifying signed matching RPMs, restart lemond with one ready FLM model and inspect the journal for saved and restored. Repeat after Unload and verify it stays empty. Run the preflight and xdna_draft.py --bench-moe with Qwen loaded. Compare helperCalls, bypassed, windows, output parity and total time. Use --force-stream for an unconditional comparison. The blocking snapshot comparison and same-commit RC evidence remain open. No performance gain or RC claim.

## ST-105 · Separate macOS validation from Early RPM publication

Separate Apple Silicon validation from the Early EL10 publication path. Compile C++, run CTest and test the Rust model parser on one macos-26 runner per full validation. Keep Linux x86-64, ARM64, Windows, Studio and the exact Bootstrap SHA check for RPM publication. The independent portable trial also moves to macOS 26 with Python 3.12. RC evidence requires both full workflows on the same candidate.

Early.74 source 8651c02 passed Bootstrap on attempt four. The Rocky package tests verified dense and hybrid replay and snapshot restoration with synthetic weights. Rerunning only the publication job succeeded. The Early DNF signing job verified installation, upgrade, rollback and database preservation. Local checks for the new CI policy passed scope tests, YAML and shell syntax and 17 simulated RC cases. Check hosted macOS validation independently and verify public DNF before upgrading the CT.

Use the macOS validation dispatch with require_rc_evidence after a successful manual Bootstrap on the candidate SHA. A cancelled Apple job blocks RC evidence. No RC is declared. ST-104 still needs a physical --bench-moe report with the new RPMs.

## ST-104 · Let the GPU advance during FLM generation

Early.73 matched all 48 timed Qwen4 calls on Strix Halo. Assisted calls took 36.29% longer overall. Only 12 of 84 proposals outside counting matched. The new draft protocol reuses a local FLM adapter while checking plugin identity and placement on each request. The GPU advances during generation and only checks a matching prefix after at least five tokens on MoE or one on dense. Late helpers are still validated and timed. Full control parity remains mandatory. A bounded in-memory hybrid checkpoint is a separate blocking CLI experiment.

Prior 34e291f checks and signed Early.73 publication passed. Local checks passed 76 benchmark tests, 98 Node tests, seven reference tests, five startup records, pinned header C++ syntax and bilingual architecture builds. The actual C++ generation loop with simulated model and memory functions passed the hybrid bridge scenarios. Three of 50 bundled tests could not create Unix sockets locally. Check hosted bootstrap, linked dense and hybrid RPM fixtures, signed DNF and field measurements before qualification.

After signed publication update Studio and both plugins together. Keep only qwen3-0.6b-FLM loaded in Lemonade and the GPU idle. Run xdna_draft.py --bench-moe as stratostudio. Compare summary latency, outcomes, helper cost, tail and replay with the [Early.73 measurements](docs/benchmarks-gfx1151.md#same-answer-draft-trial). Run --sync and --snapshot separately for a controlled comparison. Keep ggml HIP as the normal device. No measured improvement or RC designation yet.

## ST-103 · Verify a single Qwen4 MoE answer with an FLM draft

The opt-in Studio draft device now also supports Qwen4-35B-A3B-Q4_K_M on gfx1151:0 with 41 GPU layers and eight threads. Only qwen3-0.6b-FLM runs on XDNA2. The plugin and worker must both support draft replay for the MoE choice in Studio. If a checked block contains an error, the worker clears hybrid memory and replays the prompt and confirmed tokens once before continuing. Full control parity remains mandatory. The --bench-moe trial adds a sixth workload and reports replay counts, tokens and time. There is no physical speed claim.

Sul CT usare server e plugin HIP aggiornati insieme dopo la firma DNF. Lasciare la GPU libera e caricare solo qwen3-0.6b-FLM in Lemonade. Confrontare xdna_draft.py --bench e --bench-moe come stratostudio. Verificare identità, accettazione, attese e costo di ricostruzione prima di valutare un solo passaggio GPU. Per Studio abilitare STRATO_XDNA_DRAFT_CHAT=1 e confermare i due destinatari. La modalità sperimentale richiede due prove GPU per turno.

## ST-102 · Verify one GPU response with an FLM draft

The opt-in Studio device draft:hip:gfx1151:0 runs a GPU-only control and a cooperative pass for one text conversation. After confirmation FLM on XDNA2 proposes one short continuation during Qwen3-4B target processing. The dense worker uses its own tokenizer and verifies up to seven proposals per pass. It discards the suffix at the first mismatch. Only matching input IDs, target decisions including EOS, finish reason and text permit a reply. This validation mode runs the GPU twice. No physical speedup is established.

Per la prova sul CT attendere server e plugin ggml HIP firmati con supporto textDraft. Caricare solo qwen3-0.6b-FLM sulla NPU. Eseguire xdna_draft.py --bench come stratostudio con GPU libera prima della prova grafica. STRATO_XDNA_DRAFT_CHAT=1 abilita la scelta esplicita in Chat options. Non occorre STRATO_PAIRED_CHAT. Confrontare tempi, attese e accettazione sui cinque casi. Mantenere esclusi MoE e modelli ricorrenti. Il primo obiettivo è verificare la parità su hardware reale.

## ST-101 · Keep cancellation available while control replies close

With two streams and consecutive control calls, two of 50 local stress trials lost the stop connection when all four HTTP handlers were still occupied. In opt-in paired mode the accept thread now allows up to 50 ms for a slot to become free. The four-handler cap, immediate generation conflict checks and default standalone behavior remain in place. The regression covers sustained saturation and a slot released during cancellation.

La nuova prova riproduce sia la saturazione prolungata sia la liberazione di un posto durante Stop. Dopo la correzione sono passati 200 cicli con entrambi gli ordini di avvio e 15 prove mirate. I motori erano simulati. Per la prova sul CT usare una build firmata che includa questa correzione, successiva a Early.70.

## ST-101 · Independent GPU and NPU chats in managed Studio

STRATO_PAIRED_CHAT=1 opts into two independent managed text streams. One uses a warm Qwen3-4B or Qwen4-35B-A3B Q4_K_M ggml HIP worker on gfx1151:0 at eight threads. The other explicitly selects qwen3-0.6b-FLM through the local NPU plugin. The proxy scopes cancellation and conversation IDs. The resident service rechecks admission, keeps cold starts and model changes exclusive and never substitutes another model. The default stays serial to protect individual response times. Models shows readiness at refresh.

Per la prova sul CT attendere l’RPM firmato che include questa modifica. Seguire rpm/README.md, caricare FLM e scaldare la GPU con un turno di chat. Verificare due conversazioni distinte e annullarne una. Le misure Early.67 sui lavori indipendenti precedono questa modifica. Restano aperte la prova reale del percorso Studio, l’attribuzione per processo e la qualifica RC.

## ST-99 · Measured Qwen4 MoE and Qwen3 FLM request times

On Early.67, Qwen4 MoE on 41 GPU layers and Qwen3 on XDNA2 completed eight independent pairs with repeatable outputs per model. The median fell from 6.570 to 4.789 s. All four parallel windows had device activity. Both per-engine timing counts were zero. Archive the normalized rows and show whole-call rates and the meaning of exit 2 in the terminal and Studio.

La coppia richiede il 27,11% in meno e il vantaggio resta del 26,36% escludendo le pause. Le singole richieste rallentano su GPU e NPU. Il rapporto riguarda due lavori indipendenti. Non cambiare la selezione automatica dei motori sulla base di questa sola combinazione. Restano aperti i tempi per processo e il confronto con altri carichi.

## ST-99 · Report an unloaded NPU model before GPU startup

The resized CT reported 62,668 MiB available against a 35,726 MiB minimum. Early.67 stopped at npu-ready with load-model and no measured pairs. The downloaded FLM model was absent from the loaded list. Preserve known interruption reasons during offline analysis and guide the operator to Load in Studio without exposing the catalog or reporting timings.

Il CT vede 64.000 MiB totali e il limite effettivo di lemond resta 4 GiB. Nel file della prova interrotta compare load-model. Usare Load sul modello FLM presente su disco e controllare --preflight prima della prova MoE. Il comando non carica automaticamente i modelli.

## ST-100 · Rocky 10 Lemonade build dependencies

The Early.68 build at 9a4d0b3 stopped while resolving systemd build packages. Let systemd-devel select matching macros through its conditional dependency on EL10 and compare both installed versions before downloading sources. The RPM spec, service limits, checksums and signing requirements are unchanged.

La build Early.68 si è fermata prima della compilazione per versioni diverse delle macro in BaseOS e dei file di sviluppo in AppStream. La correzione riguarda soltanto il container di build. Controllare la nuova compilazione, i test Rocky e la firma prima di proporre aggiornamenti. Early.67 resta l’ultima versione verificata sul CT.

## ST-99 · Early.67 sampled Qwen3 and MoE admission

Early.67 returned 32 tokens in Studio and 599 XDNA completions. All four parallel Qwen3 windows contained device activity, with median pair time falling from 4.509 to 2.849 seconds and stable per-model outputs. Neither engine exposed DRM times. MoE admission was short by 5,360 MiB. Add --check-moe without loading weights, fixed startup reasons, memory diagnostics, local window replay and tests. Preserve the shared-memory limit.

Nel CT il limite effettivo di lemond è 4 GiB con override temporaneo ancora presente. La GUI mostra il comando di eliminazione. Verificare al prossimo avvio e provare la rimozione solo su un modello sacrificabile. Con FLM caricato, verificare la capacità dell’host prima di aumentare la RAM del CT. Ripetere --pair-moe --sample quando sono disponibili almeno 35.726 MiB con la riserva rilevata. Restano aperti i tempi per processo e la qualifica RC.

## ST-99 · Browser verification and measured latency in chapter 19

Bootstrap and hosted benchmarks passed at 44717e0. The Chrome test read the eight-pair report using a synthetic service. Document the first physical HIP and FLM request comparison and offline replay in chapter 19, with the original measurements and scope limits. Per-service hardware timing remains open.

Il rapporto con otto coppie è stato verificato anche nel browser. Il capitolo 19 descrive ora il risparmio di tempo complessivo e il rallentamento individuale. Verificare su hardware la modalità --sample e poi il caso MoE. Il confronto non modifica la scelta automatica del motore.

## ST-99 · Paired Qwen3 latency on Strix Halo

Replayed eight physical Strix Halo pairs on Early.62 with the 1b1e92e probe and adapters. Qwen3 4B HIP and 0.6B FLM repeated their own outputs. Parallel median fell from 4511.33 to 2853.75 ms, a 36.74% saving for both jobs. GPU calls slowed by 5.34% and NPU calls by 38.33%. The 5560 XDNA completions cover accel0. Neither engine supplied DRM times. Add offline CLI and local browser replay, regression data and optional sampling inside both requests. Keep placement policy unchanged.

Su Strix Halo le richieste indipendenti in parallelo terminano prima in tutte e quattro le coppie. La singola richiesta FLM rallenta. I tempi delle applicazioni sono riproducibili dal JSON. Il CT non permette di attribuire i comandi al processo tramite i PID rilevati. Verificare la prova con --sample e poi Qwen4 MoE. Il punteggio storico resta 97/100 fino a nuova evidenza sui requisiti aperti.

[Trial and replay](docs/benchmarks-gfx1151.md#strix-halo-paired-requests)

## ST-99 · Physical XDNA2 commands and FLM model administration

On EL10 Early.62 lemond ran at 4 GiB MEMLOCK. Qwen3 returned its FLM checkpoint, explaining the Studio rejection. Four calls agreed on the hash prefix. In a separate test three calls each advanced accel0 by 599 submitted and 599 completed commands over four stable contexts. Add optional device counts, specific admin diagnostics, confirmed removal of unloaded local FLM weights and persistent Proxmox configuration in both manuals.

Sul CT Qwen3 ha risposto con il checkpoint qwen3:0.6b. Le tre prove hanno registrato 1.797 completamenti XDNA sul dispositivo. La mediana a caldo su tre chiamate precedenti è 22,89 token/s complessivi e 41,88 token/s in decodifica. Verificare gli RPM firmati e la GUI sul CT. Restano da misurare il tempo del servizio e la concorrenza con HIP.

## ST-99 · XDNA2 service limits and model identity

XDNA2 opened in an EL10 container and Lemonade offered flm:npu. A transient 4 GiB unit initially received 8 MiB and then reached 4 GiB after host intervention. Added a bounded lemond limit, live daemon inspection, FLM checkpoint binding and phase rates, read-only preflight and three-run standalone verification.

Nel CT il dispositivo si apre e Lemonade propone FastFlowLM. Il test temporaneo è passato da 8 MiB a 4 GiB. Verificare il processo lemond dopo il riavvio, installare il backend previa revisione della licenza e misurare prima la sola NPU, poi la coppia XDNA2 e HIP. Nessun incremento di avanzamento per il solo rilevamento.

## ST-98 / ST-99 · Recurrent continuation and independent XDNA jobs

Added optional exact append for Qwen4 Q4_K_M on gfx1151:0 and a public follow-up comparison against warm full prefill. Disabled by default. Added an isolated XDNA2 and HIP measurement with balanced serial and concurrent trials, strict placement, stable output checks and positive engine time requirements. Bootstrap for e3f243d passed. Locally passed 45 benchmark tests, 20 HIP and ggml field tests, two Studio tests, packaged missing-plugin and offline daemon checks, strict C++ compilation and both handbook layouts. Verify packaged CPU hybrid continuation, signed feeds and actual XDNA and Radeon timings before promotion. No measured speed claim or RC credit.

## ST-96 / ST-97 / ST-98 · Matched MoE and Studio chat selection

Early.62 on gfx1151 confirmed 24/24 calls per engine against host-verified direct output with checkpoint-free stock at 512. Stock defaults diverged at decisions 7 and 39. Direct won both orders on all three tasks by 1.16 to 1.44 percent overall. Studio auto now prefers scalar ggml for fresh chats on the measured Qwen4 Q4_K_M device and thread profile with memory checks. Other models and explicit choices retain their existing defaults. Local replay of 72 calls, 37 benchmark tests, 20 field tests, four Studio provider cases, ten web model tests, C++ worker compilation, two missing-plugin CLI checks and both handbook layouts passed. The new package includes parallel shard verification and exposes separate timing. Check CI, signed distribution and physical 1024 parity before generalising. No RC change.

## ST-96 / ST-97 · Paired report replay and verification

Verified source 07e4ee8a5da75afc474bf6ad7e6440942a068190 on main. Bootstrap CI passed on Linux x86_64 and ARM64, macOS and Windows. All 37 hosted benchmark tests passed. Documentation and Pages passed. The following 5bdcdcb merge only refreshed PDF publications. No new RPM was built. Keep Early.62 for the physical probe. Run benchmarks/ggml_moe_probe.py with tile 512 as stratostudio. Compare default, direct and noCheckpoints across all tasks and both orders. A matched noCheckpoints pair alone does not qualify an engine. The parallel loader is on main only. Physical HIP and paired jobs were skipped on hosted CI.

## ST-96 / ST-97 · Physical ggml results and MoE checkpoints

Recomputed both Early.62 reports from f6e0e75 on gfx1151. All 144 Qwen3 outputs matched. Vector1024 beat both stock configurations in both orders on long and analysis (1.91% and 2.02% over the fastest stock medians). Count reversed in the first round. Qwen4 count matched and scalar512 gained 6.52%. Exclude long and analysis due to output drift. Equal-size direct scalar and vector selections always agreed. Keep defaults unchanged. Early.62 remains installed for the standalone checkpoint experiment. Compare both stock policies with verified direct output using benchmarks/ggml_moe_probe.py. New source parallelizes GGUF shard verification within CPU limits. Six synthetic three-shard calls per method measured 498.29 and 215.93 ms median verification locally. 37 benchmark tests, 20 field tests, three direct and MoE regressions and two handbook layouts passed locally. Physical verification timing and checkpoint causality remain open. No RC change.

## ST-96 · Early.62 signed distribution

Early.62 from f6e0e75773cb313db7e191cc2dd02c7c8c5f8a2d passed Bootstrap after macOS queue retries, hosted performance, Linux packaging, documentation and Rocky HIP and CUDA packaging. The original llama-server checksum was preserved. CPU tests parsed startup and token data, exercised direct greedy selection and repeated an uncached raw token request against the packaged server. Public DNF served the correct Studio and all three HIP plugins with both GPG checks enabled. The ten-build window excludes withheld Early.61. The signed upgrade and rollback preserved the database. Modified metadata and RPMs were rejected. Physical gfx1151 measurements remain pending. Run --hip-check ggml and --hip-check ggml-moe sequentially with the service account. Compare all matched tasks in both orders against the faster stock configuration. No default change, hardware speed claim or RC.

## ST-96 · Direct worker startup validation

The Rocky installation test rejected the startup JSON in de6f59d. An extra quote followed the numeric tile size. Early.61 was withheld. The shared writer now emits the correct type and three synthetic placements are parsed before the accelerator build. The C++17 startup test, accelerated worker compilation against pinned headers and five paired field tests passed locally. CUDA and portable builds passed on the preceding revision. A fresh complete package and physical measurements remain required.

## ST-92 / ST-95 / ST-96 · Direct ggml paired trials

Early.60 matched all 24 native HIP calls to CPU on gfx1151. Hybrid took 23.676 s and stagequad 23.659 s on long. Direct ggml now offers four-wide exact greedy reduction and 1024-token prefill as separate opt-ins. The offline dense and MoE trials pair each with scalar selection and unmodified llama-server at both tile sizes. Defaults remain unchanged. Host reduction passed 560 cases with optimized and sanitized builds. The accelerated worker compiled against pinned headers. Field tests (20), benchmark tests (32), web model tests (9) and both handbook layouts passed. Three local provider tests need Unix sockets forbidden in this workspace. Full CI, packaged server checks and physical comparisons remain pending. The 96-point estimate is unchanged.

## ST-92 / ST-95 · Signed Early.60 and the native attention cost

Early.60 from 4b4aa2d passed Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests. Native Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. Rocky upgrade and rollback preserved the database. Public DNF resolved Early.60 with three matching HIP payloads and verified the Lemonade dependency. Ten signed Early builds remain available. Run --hip-check hybrid on physical gfx1151. Compare both control pairs, each decode rate and every CPU output before choosing a profile. No default change. Implementation estimate remains 96/100.

## ST-92 / ST-94 / ST-95 · Staged prompt tiles and register decode

Early.59 on physical gfx1151 matched CPU for all 15 HIP calls. Stage led on long at 26.34 s versus 27.40 s for CPU. Quad led decode on all three requests, reaching 22.21 tokens/s on long. Add opt-in hybrid, oct, stagewide and stagequad and compare each against two quad and two stage controls with exact output and retained kernel counts. Local checks reproduced both Early.57 and Early.59 summaries. Passed 15 field tests, 32 benchmark tests, nine web tests, C++ policy and quantization with ASan and UBSan, 303,104 host pre-shuffle lane comparisons, HIP and CUDA decoder host builds, bench host build and both handbook layouts. Verify the ROCm build and run --hip-check hybrid on physical gfx1151. Single ordered results do not qualify the RC. Estimate remains 96/100.

## ST-92 / ST-94 · Signed Early.59 on the public feed

Early.59 from 80dcfa5 passed Bootstrap after macOS retries and built the server, Lemonade, HIP and CUDA packages. Signed Rocky upgrade, rollback and database preservation passed. Public DNF resolved Early.59 and verified the three matching HIP payloads, the Lemonade dependency and rejection of altered metadata and packages. The signed window contains ten builds including 57 and 59. Build 58 was never published. Run --hip-check inputs on physical gfx1151. Compare each request with CPU and both shared controls before ranking decode rates. Implementation estimate remains 96/100.

## ST-94 · Allow the Rocky build to finish linking

The 2957d17 Bootstrap, portable Studio after a macOS retry, Linux packages, documentation, hosted comparison and native CPU tests passed. Qwen3 passed 5/5 exact pairs and 3/3 grounding cases. CUDA built successfully. The Early.58 Lemonade job timed out linking lemond and no packages were published. Raise the integrated and standalone Lemonade limits from 30 to 60 minutes. Parsed both workflow files and verified only the two timeouts changed. The host sanitizer run and 151,552 pre-shuffle lane comparisons passed. Await a complete signed build and physical input trials. Implementation estimate remains 96/100.

## ST-92 / ST-93 / ST-94 · Native HIP input reuse

Early.57 on physical gfx1151 matched CPU across three inputs and all 15 GPU calls. On long, shared cut total time from 46.58 to 31.55 s and time to first token from 34.51 to 19.44 s. CPU finished in 26.12 s. Add opt-in shared memory and four-row register reuse for single positions and device staging for all tile lengths. Keep accurate and auto unchanged. The field comparison reproduced the submitted summary. Local tests passed for 14 field cases, 32 benchmark cases, nine web cases, host C++ quantization and policy, HIP and CUDA decoder host compilation, the bench host build and both handbook layouts. Verify the ROCm build and run --hip-check inputs on physical gfx1151. Single-run data cannot qualify the RC. Estimate remains 96/100.

## ST-72 / ST-92 / ST-93 · Signed Early.57 field build

Early.57 from c680f42 passed Bootstrap after the cancelled macOS parser was rerun. Native CPU Qwen3 passed 5/5 exact pairs and 3/3 grounding cases with source instructions. Rocky installation, signed upgrade, rollback and database preservation passed. Public DNF resolved Early.57 and verified all three matching HIP payloads. The revised auto policy excludes INT8 and WMMA. Run --hip-check tiles on physical gfx1151 before drawing speed or output conclusions. Check the three workloads separately. Implementation estimate remains 96/100.

## ST-72 / ST-92 / ST-93 · FP32 tiling and conservative automatic selection

In the Early.56 physical long test, FP32 fast matched CPU output in 46.75 s against a 71.38 s mean HIP control. Auto diverged at token 31 despite passing 152 checks. Exclude Turbo from auto. Add wide and shared FP32 kernels with bitwise calibration against fast, independent FP64 tolerance and retained-call counters. The two controls differed by 0.077%. The report is partial and covers one prompt. Twelve field tests, 32 benchmark tests, nine web tests, C++ policy and quantization with ASan and UBSan (leak detection disabled), host compilation of the bench and HIP/CUDA decoders and both handbook layouts passed. Verify the compiled ROCm kernels and run --hip-check tiles on physical hardware. Estimate remains 96/100.

## ST-72 / ST-92 · Signed Early.56 precision comparison

Published Early.56 from 4ffc47e after Bootstrap, native package previews, portable Studio and Rocky installation passed. The signed ten-build repository supports upgrade, rollback and database preservation. The public install resolved Early.56 and verified the three matching HIP payloads. The precision experiment awaits a physical run. Run --hip-check precision with local Qwen3 and preserve partial JSON. Check exact equality, control drift and reduced execution before comparing latency. The 96/100 historical estimate includes the Early.55 physical evidence only.

## ST-72 / ST-88 / ST-90 · Physical Qwen3 results and precision trials

The Early.55 gfx1151 run matched CPU token and output digests on all three HIP paths. Threaded attention with tiled KV reduced total time from 149.18 to 71.31 s. Fused prefill saved 2,304 waits but took 74.49 s, so require explicit opt-in. Add guarded FP32 prefill with accurate single-position execution and an offline precision comparison. One physical long run passed all counters and kernel checks. CPU digit16 remains 2.73 times as fast as the best native HIP profile. Nine local diagnostic tests, shared C++ quantization and policy tests, HIP bench host compilation and both layouts passed. New precision paths still require ROCm builds and physical comparison.

## ST-88 / ST-90 / ST-91 · Verified signed Early.55

Early.55 from 1e11236 passed Rocky packaging and the offline diagnostic without a plugin. Signed upgrade, rollback and database preservation passed across a window of ten releases. The published index matched the staged digest and public DNF resolved Early.55 with all three HIP payloads verified. Bootstrap, portable Studio and package previews passed. Native Qwen3 CPU passed 5/5 exact pairs and 3/3 grounding cases with source instructions. The packaged v1 benchmark still scores Qwen3 at 2/4. Run the offline long comparison on physical gfx1151 before interpreting throughput. Implementation estimate remains 95/100.

## ST-91 · Public DNF index verification

Give the Pages action its ten-minute sync interval plus bounded propagation time. Verify the public repomd.xml digest against the exact signed snapshot before the independent Rocky installation. Preserve ten DNF releases per channel. Bootstrap, portable Studio and native packages passed at 1e11236. The PDF merge succeeded but Pages was canceled during file synchronization at the five-minute job limit. All eleven DNF tests passed locally. Shell checks accepted the expected digest and rejected stale or malformed values. Await publication and public RPM verification.

## ST-88 / ST-89 / ST-90 · Offline comparison and native source evidence

Add an offline packaged gfx1151 check for mixed kernels and matched Qwen3 CPU, serial HIP, threaded HIP and fused prefill. Keep tokens and text out of the report. Require complete outputs, stable placement, graph evidence and the expected wait delta for ratios. At cd0f335 native Qwen3 passed 5/5 exact CPU pairs. The Studio source policy passed 3/3 against 2/3 generic, including 4/4 handover checks against 2/4. Both independent requests already passed. Six field tests, the isolated CLI without plugins, shell syntax and both handbook layouts passed locally. Verify installed RPM and physical hardware separately.

## ST-89 · Managed source instructions

Use fixed citation instructions for managed knowledge and MCP selections. Keep web excerpts quoted ahead of the question to preserve local reference counts. Compare unchanged public handover checks and independent Italian and English requests on native Qwen3. 33 local web tests, two paired fixture tests and both handbook layouts passed. Bootstrap including the private providers passed at 7324a48. Await native generation evidence. The original Studio v1 workload, scoring and scope remain unchanged.

## ST-88 / ST-90 · GPU-resident prefill activation

Keep tiled SwiGLU on gfx1151 with the experimental accurate FFN path. Reuse disjoint mapped output space and key graphs by tile length. Report fused prefill tiles and layer positions. Preserve separate paths for unsupported matrices. Host quantization and tile arithmetic, ASan/UBSan with leak detection disabled, HIP host compilation, 32 benchmark tests, nine Studio UI tests and bilingual layouts passed. Three local private provider tests require blocked sockets. CI must verify the server and GPU builds. Physical equivalence and timings still require the device.

## ST-88 / ST-89 · Signed Early.53 and layer-zero evidence

Publish signed Early.53 from a91960f after Bootstrap and Rocky verification. Refresh the public feed and check all three HIP payloads against the installed server and pinned key. Implementation estimate 95/100 includes one point for tested quorum and scheduled recovery. Run 50701004006 installed early.51 from bootstrap and upgraded to early.53 through Lemonade. Run 50700148107 passed signed rollback and database preservation with ten releases. Run 50696704515 matched all 1,207 positions on CPU. Physical HIP and free-form source quality remain open.

## ST-81 / ST-88 · Qwen3 host replay

Replay the Studio long sequence through Qwen3 layer zero from verified weights, comparing scalar, one-thread and four-thread host attention byte for byte. Preserve the separate 512-position quality suite. Local nonzero packed fixture passed at all 1,207 positions and both handbook layouts passed. Native Qwen3 passed 5/5 at a91960f before adding replay. Early.51 identified the same failure for RAG and MCP on each model. SmolLM2 repeated a distractor (3/4). Qwen3 also missed the citation (2/4). End-to-end quality and physical HIP parity stay open.

## ST-88 · Portable host option

Use bounded getenv_s in the MSVC HIP host compilation check. Stop the long Rocky assembly early when the exact push has already failed Bootstrap. The independent final publication gate remains mandatory. cd5ccc8 passed both OCI and DEB/RPM matrices but MSVC C4996 blocked Bootstrap and publication. Four workflow filter cases passed. Local CUDA host compile, decoder and packed plans passed. ASan/UBSan KV passed with leak detection disabled because this sandbox uses ptrace. Verify new Windows CI and signed Early before installation.

## ST-85 / ST-88 · Native HIP attention

Parallelize causal host attention over prompt positions and decode heads with a persistent quota-aware team and AVX2 KV tiling. Report host phase timings separately and keep a serial control. Qwen3 CPU exact quality passed 5/5 cases on both native plans. Three synthetic single-layer runs on Xeon reduced median attention time from 5.63521 to 0.55828 s at eight threads with byte-identical answers. Host HIP translation unit, local Python and JS checks and bilingual layout passed. Physical end-to-end timing remains open.

## ST-87 / ST-88 · Native HIP long probe

Qualify the client certificate, isolated restore and scheduled ledger CLI. Reproduce the reported Qwen3 long workload across native digit16, hybrid HIP and direct ggml with device-wide DRM sampling and strict token comparison. 32 local benchmark tests passed. The reported native call took 160.9036 s with 65.7931 s of overlapping GPU events. Profile native attention separately. Cluster run 50693221233 passed the authenticated three-member fault lab and real systemd timer.

## ST-87 · Scheduled job metadata export

Add a POSIX archive CLI, mutual TLS client qualification and opt-in user timer. Require a separate scope and explicit apply to restore. Keep running jobs paused. Ten local cluster tests and bilingual layouts passed. CI must verify authenticated access and the timer in a disposable user session. Plugin Bootstrap and both architecture package matrices passed at e4542de.

## ST-84 / ST-86 · Native artifacts and signed workers

Verify OCI generation, streaming and seven export/restore paths plus eight DEB and RPM components on x86-64 and ARM64. Add signed worker status, disable, removal and one-step rollback with sequence retention and explicit resumption. Exclude fault fixtures from portable kits. Run 50692592738 passed all four package jobs. Five local plugin and policy tests passed, including disabled update, legacy migration and expired fallback. Both handbook layouts passed. Production trust rotation and sandboxing remain open.

## ST-84 / ST-85 · Native quality

Decouple the real server smoke test from fixture-only Python imports and compare Qwen3 numeric and source answers across block and digit16, including EOS and reordered facts. Both native package jobs passed at 6aee257. The OCI harness failed importing a test-only dependency. The isolated import and two strict scorer tests now pass locally. Await fresh container and native model evidence.

## ST-83 / ST-84 · Quorum evidence and native previews

Three local etcd members survived leader loss, refused minority operations and recovered seven job records with one paused. Add two-architecture OCI inference tests, SPDX package inventories and build provenance. Verified cluster fault run 50691894895, Bootstrap 50691895021, three package tests, eight local fixture DEBs and bilingual layout. CI must verify actual DEB, RPM and OCI artifacts. No production cluster, final signature or RC.

## ST-83 · Fenced job coordination

Add an opt-in etcd job ledger with leased placement, cancellation, fenced commits, encrypted export and isolated paused recovery, plus a disposable three-member fault lab. Reflow the field handbook bibliography. Nine local cluster tests, CPU checkpoint transfer, RAG and both language layouts passed. CI must verify the live lab and screenshot edition. Production enrollment, distributed execution and cross-host qualification remain open.

## ST-82 · Physical field client

Run native CPU and GPU parity on pinned SmolLM2 and Qwen3 before the Qwen4 MoE trial from a single standalone client. Preserve partial evidence and refuse ratios on GPU fallback or sequence drift. 31 benchmark tests passed locally. No attached GPU. Physical trials remain open. Bootstrap CI passed at 9e056f9.

## ST-81 · Source checks

Separate verified retrieval from answer quality for RAG and MCP. Reject unmatched evidence and report all four checks independently. Eight Studio JS, eight comparison and two targeted provider tests passed locally. Verify installed SmolLM2 and Qwen3 results before interpreting scores.

## Verified early.50 · ST-77 through ST-81

Signed early.50 from f17019f installed from Pages on Rocky 10 with automatic Lemonade dependency. Ten retained builds. Qwen4 comparison client at 693b129. 693b129 Bootstrap and 28 comparison tests passed. Early.50 passed signed upgrade, rollback, database preservation and public install. RAG and MCP package samples each passed 3/4 source checks and are ineligible. Full Qwen4 on physical HIP and CUDA remains open. [Public install](https://github.com/desalvo/stratotensor/actions/runs/50658604043/job/156316121329) · [Package tests](https://github.com/desalvo/stratotensor/actions/runs/50652248874/job/156302524523).

## ST-80 · Qwen4 field comparison

Compare Qwen4 GPU profiles via the local Studio API. Export timed samples and suppress ratios when placement, quality or output checks fail. Public early.49 installation with automatic Lemonade dependency passed. Bootstrap on f17019f passed all 37 provider and 76 Node tests, including browser checks in the same job. Eight local comparison tests passed. Early.50 RPM build started. Verify CI, public package and real gfx1151 measurements. See [instructions](benchmarks/README.md#qwen4-in-a-running-studio).

## ST-79 · Memory diagnostics

Show the limiting memory pool, reserve, effective ceiling, usable budget and GGUF footprint on measured benchmark refusals. Distinguish an exhausted reserve from an invalid GPU probe. a97e789 passed Bootstrap, signed early.49 installation, upgrade and rollback on Rocky, and archive comparison. Local admission changes passed 8 JS tests and 34/37 Python provider tests. Three socket fixtures require CI. Verify public Pages, packaged Studio and physical gfx1151.

## ST-78 · DNF publication recovery

Recover missed Studio builds from successful main CI and transfer only the tested DNF archive, retaining its original name across retries. Early.49 passed Rocky install, upgrade and rollback but archive retry looked for attempt 2. Public install last verified at early.48. Eleven offline DNF tests passed. Verify the next signed snapshot, Pages and public installation.

## ST-77 · DNF retention

Retain ten releases independently per DNF channel, including matching plugins and Lemonade. Preserve bootstrap RPMs and test rollback to the oldest retained build. Six offline DNF tests passed. Replayed 35 historical early build names. Bootstrap CI for aaaa04b passed 35 Studio provider tests and 75 JS tests including the catalog fix. Check signed DNF, Rocky upgrade and public install. Stable is staging only.

## ST-76 · Benchmark model readiness

Report a consistent download and model snapshot for Qwen3 and split Qwen4, including slow provider inventory during installation. Early.47 stopped on a stale installation record. Reproduced done/false deterministically before the fix. Both transfers now pass locally. 153/156 local Python passed, three socket fixtures restricted. Direct Qwen4 CPU hybrid rechecked. Prior b69dec4 Bootstrap CI, manuals, comparative and native packages green. Verify this revision and public DNF.

## ST-75 · Direct Qwen4 and expert cache

Run Qwen4 through the direct ggml worker, verify top-k metadata and full GPU placement, expose the MoE reserve and bound the experimental llama.cpp expert cache by UMA headroom. Pinned b13414 CPU build passed the synthetic Qwen4 hybrid top-2/4 test including multi-tile input and isolation. 75 JS passed, 152/155 local Python passed with three Unix socket fixtures restricted. Bilingual PDF layout checked. Verify CI, RPM, public DNF and full-size hardware.

## ST-73/74 · Comparison validation

Check separate full-call rates and suppress unverifiable external ratios, validate specific package errors, and rebalance handbook references. Early.46 blocked by the obsolete external ratio assertion and a sparse Italian PDF page. Both language layouts passed locally with screenshot-sized fixtures. Verify browser, package and signed public DNF on the next revision.

## ST-73/74 · Chat timing and mixed benchmarks

Show optional per-turn rates, handle transient benchmark contention and add versioned mixed workloads with RAG, MCP and MoE checks. Early.45 verified publicly. Qwen3 encode plus single-token decode median 299.421 vs 0.371 ms in CI. Operator observed 98.08 tokens/s on counting with all 11 transitions accepted. Locally passed 74 JS and 150/153 Python tests. Three socket fixtures blocked by EPERM and Chromium binary absent. Architecture rendered in both languages. New CI, RPM, public feed and physical suite pending. See [workloads and limits](docs/benchmarks-gfx1151.md). Run dense and MoE separately. Protect private knowledge and retain plugin opt-in.

## ST-70/72 · Resident tokenizer, direct ggml and native HIP

Keep native byte BPE resident, prewarm direct ggml, add automatic KV selection and two verified draft sources, and trial gfx1151 FP32, INT8 and WMMA with shape-local timing and error checks. Early.44 passed Bootstrap, Rocky, signed DNF and public installation. Locally passed 72 Node tests, 148 of 151 Python tests with three private socket errors, optimized host parity, decoder, direct CPU fixture and bilingual layout. New Rust, device builds, public feed and physical tests pending. See [comparison procedure](docs/benchmarks-gfx1151.md). Reduced precision and automatic KV are opt-in. Repeat on the 8060S with event timing off before claiming gains.

## ST-69 · Optimized pipeline check

Early.43 stopped at a GCC warning in the parity fixture. The fixed host check now runs during Rocky packaging as well. Confirm CI and the exact public feed before qualifying device runs.

## ST-67/69 · GPU pipeline and profiling

[Measurements, flags and rollback](docs/benchmarks-gfx1151.md). Validate the exact installed release before using new switches. Native HIP events and direct ggml phases have different boundaries. Keep experimental flags off until real output and latency comparisons. [Adaptive factor evidence](docs/moe.md) remains offline.

## ST-65 · Browser recovery

A missing GPU buffer size must not erase a valid result. Recheck lost-response recovery and the direct comparison after installing the next verified build. See [bottleneck calculations](docs/benchmarks-gfx1151.md).

## ST-64/66 · Selective reads and batched checks

[Reference MoE evidence](docs/moe.md) covers cache misses, conditional low-rank maps and quality costs. These experiments are distinct from the optional Qwen4 expert cache. [Direct ggml tests](docs/benchmarks-gfx1151.md) include all three synthetic distributions. Verify on GPU before enabling lookahead. Check public DNF for the exact build.

## ST-61/63 · Direct ggml and local comparisons

[Hardware baseline and verification](docs/benchmarks-gfx1151.md). Direct greedy reduction and private prefix reuse are separate from the llama.cpp reference server. Measure first token and warm full calls with and without the new paths. Validate the exact release and public DNF before installation.

## ST-59/60 · Transfer and independent evaluation

[MoE experiment](docs/moe.md) and [Jobs](docs/cpu-training.md) measure next-token loss on separate text. [Public Rocky verification](https://github.com/desalvo/stratotensor/actions/runs/50563572656/job/156019389014) passed on early.36. Upgrade the release configuration before the plugin. Early.38 failed browser CI. Only use a later build after the exact revision and signed public DNF pass.

## ST-58 · Adaptive placement and XDNA evidence

[Check the NPU](rpm/README.md#controllo-npu-su-rocky--rocky-npu-check) with a loaded model and an isolated workload. [Auto-fit](docs/accelerators.md#qwen-cpu--gpu-auto-fit) is an explicit choice separate from full offload. Positive layer and buffer evidence is mandatory. Physical tests and published DNF validation are still required.

## ST-57 · NPU administration and large models

[EL10 setup, hardware prerequisites and operation](rpm/README.md#gpu-chat-and-npu-adapters). Test signed DNF, model loading and counters on a physical XDNA2 host before claiming full support. The private llama.cpp GPU profile supports catalogued Qwen3 and Qwen4 files subject to actual capacity. External providers manage their own memory.

## ST-53 to ST-56 · MoE and GPU memory

[MoE training and inference](docs/moe.md) covers the managed CPU reference, offline multilayer pretraining, Qwen4 profiles and read-only MCP retrieval. [GPU memory](docs/accelerators.md) is configurable in Settings. Physical GPU, real Qwen4 and large-scale training qualification remain open. No new RPM or RC claim.

## Authoritative detailed project records
- [docs/HANDOFF.md](docs/HANDOFF.md)
- [docs/ROADMAP.md](docs/ROADMAP.md)
- [docs/rc-criteria.md](docs/rc-criteria.md)

[Architecture and AI engineering handbook](docs/manuals/architecture/README.md) contains 19 bilingual chapters with reproducible figures and source references. Both PDF editions are published directly in [docs/manuals/pdf](docs/manuals/pdf/README.md); both HTML editions are live on [GitHub Pages](https://desalvo.github.io/stratotensor/). See [scope and publication evidence](docs/HANDOFF.md#handbook-publication).

[External chat](docs/ollama.md) is available through the Studio control server. 41 of 69 handoff tasks are complete, including documentation. See [current state](.handoff/state.json) for validation.

[Rocky Linux Studio Server RPM](rpm/README.md) includes the authenticated application, CPU decoder and optional HIP sources. [Early prerelease](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early) includes the auto-initializing RPM and checksum. [Signed early DNF setup](rpm/README.md) is preferred for Rocky 10. [Rocky tamper tests](https://github.com/desalvo/stratotensor/actions/runs/50376876496) cover metadata and RPM payload rejection. [ST-23](rpm/README.md) delivers external HTTPS access in signed early.4 with local defaults. [ST-24](docs/kubernetes-haproxy.md) covers the shared stratotensor listener in early.5 and Kubernetes proxy trust. [ST-25](rpm/README.md) fixes the root URL for local and proxied Studio in signed early.6. [ST-26](rpm/README.md) adds server model downloads, CPU threads and model-specific chat and benchmarks in early.8. [ST-27](docs/accelerators.md) adds device selection, local model providers, CPU scaling and HF import in early.9. [ST-28](rpm/README.md) bundles the Qwen CPU engine with signed early.11. [ST-29](rpm/README.md) expands the catalog and records a same-file comparison in early.12. Verify Qwen4, vLLM, systemd, NPU and GPU on a physical host next.

## ST-38 · Native hybrid inference

Studio early.21 groups QKV and gate/up projections, skips unused prefill logits, adds experimental bounded Qwen3 4B Q4_K_M offload, tunes default CPU threads against qualified GPUs and separates worker counters from live board activity. [Instructions and limitations](docs/accelerators.md).

The operator measured SmolLM2 on early.20 at 139.07 tokens/s with 12 CPU threads versus 20.80 with HIP gfx1151. The short run had 28 input tokens, 9 output tokens and 7596 projections. In a separate local CPU simulation with matching token counts, the new grouping required 4329 launches and matched the synthetic CPU sequence. ST-32 remains open. Recheck the new kernel on Strix Halo, compare equal output sequences in Benchmarks and inspect the accel0 node inside the container.

## ST-37 · GCC host compilation

Studio early.20 fixes the EL10 GCC intrinsic target mismatch. The x86 host compiler disables FMA while retaining AVX2. HIP and CUDA device compiler flags stay unchanged. [Service instructions](rpm/README.md).

## ST-36 · HIP SDK

Studio early.19 resolves HIP SDKs in /opt/rocm, versioned /opt/rocm-* and /usr. A custom ROCM_PATH pins the root. Ambiguous choices stop HIP qualification. See access.hip_sdk in --detect. Compiler and SDK changes invalidate the build cache. [Service instructions](rpm/README.md).

## ST-35 · Studio chat

Studio separates Chat from Chat options. Administrators persist a 1 to 1024 token default (initially 512) in Settings. Managed chats refresh the default at send time. Native Studio context is 2048 tokens. Image and audio uploads require an explicitly configured provider. [Settings and limitations](rpm/README.md).

## ST-34 · Shared GPU

Studio early.17 adds render membership and device GID checks, native HIP/CUDA load budgets constrained by driver and system headroom, AMD memory reporting and pressure-aware routing for the default HIP chat. Explicit benchmarks stay pinned. Validate on a physical shared Strix Halo LXC before claiming throughput gains. [Settings and limitations](docs/accelerators.md).

## ST-30 through ST-33

Studio early.16 includes experimental Qwen3 4B Q4_K_M native CPU chat with block and digit16 beside bundled llama.cpp, administrator deletion of local models and partial downloads, HIP device-open diagnostics and an opt-in three-request CPU/GPU/Lemonade NPU benchmark. Keep llama.cpp as the Qwen default. Physical accelerator validation, single-model heterogeneous scheduling and performance leadership remain open.

[Device access and model management](docs/accelerators.md) · [Test record](docs/HANDOFF.md#native-qwen-and-lxc) · [RC sequence](docs/ROADMAP.md).

## ST-52 · Lemonade EL10 dependency

Verify bootstrap, public signed DNF and bilingual PDF rendering on f4f205f; track fresh Early.36 compilation and eventual signed publication. Bootstrap CI 50558290669 and public Early DNF 50558290631 passed for f4f205f. Documentation preview 50558290762 rendered actual captures successfully and merged only PDF publications and metadata at 210c867; Pages deploy still pending when checked. Integrated Studio RPM Early.36 run 50558290640 has Lemonade and CUDA build jobs in progress; EL10 and signed publication remain dependent on successful compilation and daemon/integration checks. Standalone Lemonade run 50557213933 still compiling. No new RPM availability, physical NPU or HIP performance claim. See [RPM instructions](rpm/README.md#gpu-chat-and-npu-adapters).

## ST-51 · DNF plugin visibility

Deliver the seven accelerator plugins through a signed release configuration upgrade and validate migration from the pinned bootstrap. Build 34 (50547724741) packaged all eight RPMs. Two direct ggml requests on SmolLM2 passed on CPU. The first DNF test (50550847639) failed because release 1-1 excludes plugins. Run dnf upgrade --refresh stratotensor-release-early first. Physical GPU performance remains unverified.

## ST-50 · Direct ggml integration

Link independent StratoTensor HIP and CUDA inference workers directly against pinned llama and ggml, with isolated state, device receipt checks and per-request timing. Test via the StratoTensor ggml device in Chat or Benchmarks. Use the same weights and compare with the separately packaged llama.cpp server. Direct SmolLM2 CPU checks and physical GPU results are different evidence.

## ST-49 · GPU chat and NPU workers

Use pinned llama.cpp GPU offload for Studio chat and benchmarks, add mapped HIP inputs and fused accumulation, fix CUDA routing and ship an isolated Lemonade NPU plugin. The experimental native engine remains selectable. Upgrade with explicit GPU packages. The NPU adapter requires a configured local provider and does not implement native XDNA dispatch. Validate real hardware separately.

## ST-48 · Dynamic GPU packages

Split native and llama.cpp GPU workers into four EL10 plugin RPMs with runtime dependencies, versioned discovery, independent benchmarks and signed DNF distribution. See rpm/README.md. Native startup workers stay resident until restart. Validate the AMD and NVIDIA builds and collect physical device tests. The GB10 portable target is separate.

## ST-47 · HIP startup diagnostics

Enable b13414 trace level for mandatory HIP layer and model buffer evidence. Check legacy and current verbosity with the packaged HIP server on SmolLM2.

Check llama.cpp HIP device visibility and runtime dependencies, use the enumerated device for launch and placement checks, and show bounded errors in benchmark results. The owner reported HTTP 503 with SmolLM2 on early.29. The legacy error discarded the cause. Verify on Strix Halo and capture the GUI result. RPM CI additionally loads the pinned model through the HIP-linked server with offload disabled on the CPU runner.

## ST-46 · Prebuilt gfx1151 workers

Link native gfx1151 host objects against the HIP runtime without embedding the builder SDK path.

Build and package gfx1151 llama.cpp, native decoder and probe on EL10. Use hardware half conversion and tune full prefill tiles on gfx1151. The RPM supersedes the manual ST-45 build. Verify the signed package and collect warm hardware comparisons on Strix Halo.

## ST-45 · Private llama.cpp HIP benchmark

Add an offline ROCm build helper and benchmark-only private llama.cpp HIP profiles with full layer and model buffer checks for qualified gfx1151. Compare the same GGUF with separate warmups and medians. See rpm/README.md. Test Qwen3 4B Q4_K_M and SmolLM2 on physical hardware. Keep native timing separate from API round trips. Evaluate packed activation dot products with explicit quality checks before changing default precision.

## ST-44 · Wave32 trials and mapped results

Per-shape wave32 trials preserve K accumulation order. Strix Halo can map output and report launch through synchronization separately from host staging. User baseline on gfx1151 with early.25 measured Qwen3 4B at 5.68 tokens/s with 5011.6 ms in kernel plus readback versus digit16 at 19.80 tokens/s. SmolLM2 reached 51.06 versus 167.61. Repeat warm comparisons on device and check token parity before recommending HIP over CPU.

## ST-43 · Projection reuse and interrupted benchmarks

GPU row blocks reuse weights for up to eight prompt positions. Decode specializes Q4_K and Q6_K. Benchmarks separate activation upload from kernel launch through readback and retry browser aborts with the original job ID. Local CPU simulation passed 11 layouts and partial tiles with ASan/UBSan (leak detection unavailable). 28 Python tests passed. Synthetic fetch abort and timeout recovery passed. Device compilation, physical timings and Safari validation remain open.

## ST-42 · Reload and benchmarks

Studio restores a validated session on same-tab reload. Single benchmarks reconnect by job ID, including after reload. Comparison samples use the same short requests. Test a physical Qwen HIP run on iOS with the same proxy path.

## ST-41 · Resident model identity

Hardware now labels the sampled native model above its GPU weights, workspace and budget. Startup device selection is separate and identifies SmolLM2. Overview shows the same sampled model. Early.22 signed DNF install passed. Verify the updated RPM after publication.

## ST-39 and ST-40 · 2026-12-19

Tiled native GPU prefill, bounded Qwen3 offload, targeted CPU/GPU comparison, managed public page retrieval, local site search and dynamic read-only web templates. Local CPU simulation passed 11 projection layouts and 10 prompt lengths. 39 Python tests passed, one Unix socket fixture was denied by the sandbox. Bootstrap and comparative CI passed. The first manual build missed two section titles, corrected in both languages. Physical gfx1151 latency, Qwen pairing, live web reads, general indexing and authenticated connectors remain open.

## Next steps / Prossimi passi

- **ST-16** Implemented one-scan numeric batch lookup.
- **ST-17** Completed PDF and HTML publication. Keep the two editorial texts, measured evidence and source reference map aligned with implementation.

- **ST-14** Qualify larger model adaptation, tokenizer compatibility and real hardware.
- **ST-11, ST-12, ST-13** Implemented private CPU training, lifecycle controls and source-backed numeric reads.
- **ST-10** Verified the f4bfb15 Studio, mobile, packaging and documentation workflows.
- **ST-15** Qualify bilingual preferences and instruction following on larger models.
- **ST-09** Completed the [SmolLM2 measurement](.handoff/personalization.md). The four name mentions all matched with memory on. Exact formatting failed in all four cases.
- **ST-08** Implemented personal memory and recovery.
- **ST-05:** Repeat the user service restart on an unprivileged Proxmox CT with gfx1151.
- **ST-06:** Exercise automatic selection on Ryzen 9 7940HS, Strix Halo, DGX Spark and confirm NPU counters.
- **ST-04:** Completed extracted Studio tests on Linux x86_64, ARM64, Rocky 10.3 and macOS 15.
- **ST-01:** Completed early.40 paired, panel and grouped CPU measurements.
- **ST-03:** Investigate the 0/2 numeric results and continue VNNI prefill work.
- **ST-02:** Qualify larger models, gfx1151 physical GPU, energy and remaining RC gates.

## Continuing work / Riprendere
Follow [AGENTS.md](AGENTS.md), [protocol](.handoff/PROTOCOL.md), [structured state](.handoff/state.json), [tasks](.handoff/tasks.json), [history](.handoff/history.jsonl) and [resume prompts](AI_RESUME_PROMPTS.md). Always inspect current GitHub branch, commit differences and exact-commit CI before edits. In ChatGPT, refresh `StratoTensor-HANDOFF-GitHub.md` from GitHub after verification; never treat it as the source of truth. If another model cannot access ChatGPT Library, defer this refresh and report it.
