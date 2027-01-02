# First release candidate acceptance

## ST-249 · Xcode 27 · 2027-01-02

Validate Xcode 27 and the macOS SDK on Apple Silicon before CMake, Rust, the Metal probe and the portable trial. Require both SDK checks in the RC evidence reader. This branch carries no DNF or Pages publication.

Prima delle prove CMake, Rust, Metal e Studio portatile su Apple Silicon si controllano Xcode 27 e SDK macOS 27. La verifica della RC richiede entrambi i controlli. Questo ramo non pubblica su DNF o Pages.

No RC tag is permitted until the required functionality and evidence exist. RC2 through RC21 are development checkpoints. RC9, RC10 and RC11 share one verification cycle. The receipt is bound to the exact candidate.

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

### RC18 offline review / Verifica offline RC18

Use the repository checkout containing both report readers. The signed kit generates the input files. The offline tool expects build 96 from commit `5164383a82416324675c21794bfcc6514ca8afdc`. Exit code 2 from the kit indicates a partial result. Keep both originals and compare the file digests with `sourceSha256`. The reader checks consistency, with no access to the CT or to the models.

Eseguire questi comandi dalla radice del repository con entrambi i lettori presenti. Il kit firmato genera i file di ingresso. Conservare gli originali anche se il benchmark termina con codice 2. Il lettore verifica la coerenza delle misure. Verificare separatamente l’origine dei file e confrontare le impronte con `sourceSha256`.

```bash
sha256sum stratotensor-rc18.json stratotensor-rc18-full.json
python3 -IB benchmarks/rc18_report.py stratotensor-rc18.json
python3 -IB benchmarks/rc18_report.py stratotensor-rc18-full.json
```

| Field / Campo | What to check | Come leggerlo |
| --- | --- | --- |
| `extraction` | Require all eight correct responses over reused SSE connections before comparing first content and total latency. | Confrontare le latenze soltanto con otto risposte corrette e connessioni SSE riutilizzate. |
| `service` | Read client activity separately from CPU time charged to Lemonade. Missing CPU windows stay unknown. | Il consumo CPU di Lemonade da solo non prova l’uso della NPU. Una finestra mancante lascia il confronto indeterminato. |
| `cpuExact` | Count exact context selections on the diagnostic inputs. | Conta le selezioni esatte del contesto sugli esempi di prova. |
| `queue` | Require equal output, client activity and overlap. Each trial must gain at least 5% even excluding serial gaps, with at most 10% extra GPU request time. | Controllare le tre ripetizioni. Il dato riguarda richieste indipendenti. Il guadagno minimo è il 5% anche senza intervalli e il tempo GPU può crescere al massimo del 10%. |
| `pairedFFN` | Compare native 4B with both fused controls, identical token IDs and kernel counters. An inconclusive run leaves the benefit unknown. | Confrontare il kernel nativo 4B con entrambi i controlli, a parità di token. Il risultato non basta per sostituire ggml HIP. |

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

### Offline report review / Verifica offline del rapporto

Run this from a checkout containing the report reader. Use an ordinary account on the analysis machine. The reader needs only Python 3.10+ and the local JSON file. It does not contact the server or change routing. The RPM and reader have separate revisions.

Dalla copia dei sorgenti che contiene il lettore, eseguire il comando sul computer di analisi con un utente ordinario. Sono sufficienti Python 3.10 o successivo e il file JSON locale. Il lettore opera offline, lascia inalterato il server e ha una revisione distinta dal pacchetto misurato.

```bash
python3 -IB benchmarks/rc17_report.py stratotensor-rc17.json > rc17-summary.json
```

The reader expects the RC17 build 95 diagnostic from `f0a0eb281a461adb5d6e74f08698cf245a061768`. It accepts complete results and partial reports with exit code 2. A successful read says only that the data passed the consistency checks. Verify the source independently. Match `sourceSha256` to the input file before sharing the summary. Keep the original file for review. The reader emits only selected measurements and known categories.

Il lettore accetta la diagnostica della RC17 build 95 completa oppure parziale con codice 2. Il codice 0 del lettore conferma soltanto la coerenza dei dati esaminati. Verificare separatamente la provenienza e confrontare `sourceSha256` con il file di ingresso. Conservare il rapporto originale. Il riepilogo include solo misure selezionate e categorie note.

| Field / Campo | Interpretation | Interpretazione |
| --- | --- | --- |
| `backend` | Compare direct and proxy totals only with matching replies. SSE first content is a separate measurement. Missing prefill stays null. | Confrontare i tempi dei due percorsi solo a parità di risposta. Il primo contenuto SSE è una misura distinta. Il prefill assente rimane nullo. |
| `drafts.*.changePct` | A negative value means lower median time. Each run must accept tokens and beat the fastest control by over 2% for `fasterWithAcceptance`. | Un valore negativo indica una mediana più bassa. Ogni prova deve accettare token e migliorare di oltre il 2% il controllo più veloce per ottenere `fasterWithAcceptance`. |
| `hybrid.corrections` | CPU corrections prevent credit for NPU classification. The first four CPU-only rows are excluded from the FLM speed comparison. | Una correzione CPU impedisce di attribuire il risultato alla NPU. Il confronto dei tempi FLM esclude le prime quattro prove sulla sola CPU. |
| `pairSpeedup` | Ratio of serial to concurrent median time for a pair of jobs. A missing overlap or incorrect classification gives null. | Rapporto tra i tempi mediani seriali e concorrenti per una coppia di attività. Senza sovrapposizione o con una classificazione errata il valore è nullo. |
| `clientActivityConfirmed` | Read this separately for each strategy. Faster work alone cannot identify the device that contributed. | Verificare il dato per ciascuna strategia. La sola riduzione dei tempi non identifica il dispositivo che ha contribuito. |

## ST-215 to ST-220 · RC17 · 29 December 2026

[RC16 field evidence](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc16-92.json) · [EL10 test](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Guida in italiano](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC16 preserved target parity but the two accepted MoE tokens required an expensive head start. All eight independent labels were incorrect. Raw concurrent times cannot support a throughput claim. The four context selections were invalid. Device progress did not establish per-client work. Keep ggml HIP as the default.

RC17 checks per-request FLM prefill and compares verified local sessions using one fixed public question. The hybrid trial separates CPU-only, agreement and correction. The GPU starts without a head start and checks grouped revisions. Diagnostics distinguish service visibility from engine time. The previous RC16 receipt covers only RC16. Require new CI and signed Early verification. Keep ST-176 open for physical measurements.

La RC17 misura i tempi interni dichiarati da FLM, confronta il percorso locale diretto con il proxy e verifica le classificazioni durante la generazione GPU. Il kit separa le correzioni CPU dai successi NPU, raggruppa le bozze senza anticipo e indica i limiti dei contatori disponibili. Il ciclo autorizza solo il canale Early firmato. Nessun nuovo tag, versione stabile o intervento sul CT.

```bash
sudo stratotensor-rc17-bench --diagnose > stratotensor-rc17.json
```

## ST-209 to ST-214 · RC16 · 29 December 2026

[RC15 field evidence](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc15-91.json) · [EL10 guide](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Istruzioni](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC15 produced matching outputs on both models. All four incremental probes missed twelve anchors each. Four context replies failed JSON validation. The device completed 4,666 commands across the assisted probes and zero in controls. Client counters were missing. Continue to prefer ggml HIP.

RC16 charges the full head start and tests a distinct continuation from the running target. It reports client intervals, optional provider prefill, compact context selection and an independent two-job workload. Require exact GPU parity. Check classification and overlap before comparing job rates. Only the diagnostic exercises the new schedules. Retain the single-turn acceptance and latency gate. ST-214 needs fresh CI on this commit, signed Early and verified public installation. ST-176 remains open.

La RC16 misura i tempi FLM, prova l’anticipo e il prefisso GPU corrente e limita la selezione del contesto a due indici. La prova indipendente confronta elaborazione seriale e concorrente di una risposta e della preparazione della domanda successiva. Le misure sul CT restano da raccogliere. È autorizzata la sola pubblicazione firmata su Early dopo i controlli, senza tag, versione stabile o interventi sul CT.

```bash
sudo stratotensor-rc16-bench --diagnose > stratotensor-rc16.json
```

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

## RC11 test channel · 28 December 2026

The owner separately authorized signed EL10 test packages on Early for this RC11 cycle. On the authorized main push, [Studio RPM](../.github/workflows/studio-rpm.yml) requests the two ordered dispatches and the receipt. [Early DNF](../.github/workflows/early-dnf.yml) rechecks the matrix and pulls the exact tested artifacts. The only release asset added is a signed DNF snapshot on the existing Early prerelease. Verify Pages and the public installation separately. The historical qualification decision below remains independent of publication.

L’autorizzazione riguarda il solo canale DNF Early della RC11. Restano esclusi nuovi tag, rilascio stabile e interventi sul CT. La matrice virtuale e il collaudo dei pacchetti firmati hanno esiti separati.

## Virtual qualification for 0.1.0 / Qualifica virtuale della 0.1.0

On 26 December 2026 the owner accepted virtual trials and disposable test signatures for the RC. Physical and production checks move to stable. This decision supersedes earlier timing requirements below, including physical Metal. Keep the two ordered manual checks on the identical source SHA. No tag, publication, deployment or CT change is authorized.

| Workflow | Required jobs | Scope |
|---|---:|---|
| Bootstrap CI, manual | 12 | Studio, browser consent and speech, scoped security controls, CPU matrices, parsers, sanitizer, FFI and gate |
| macOS validation, manual | 3 | ARM64 native build and tests, Metal build, same-SHA validation |
| Portable Studio | 3 | Linux x86-64 and ARM64, macOS 26, pinned GGUF, Rocky 10 and systemd |
| Cluster fault recovery | 3 | Quorum, private Docker bridge and [four Linux guests](moe-vm-lab.md) |
| Native package preview | 4 | AMD64 and ARM64 DEB, RPM and OCI including disposable signature tests |
| Comparative performance | 4 | HIP and CUDA cross-builds, software Vulkan, CPU kernels and model baselines |
| Repository signing preview | 1 | Isolated test signatures for APT and DNF |
| Native Qwen3 | 4 | Dense 4B CPU quality, grounding, attention replay, 8B and 14B serial parity, 8B mapped replay and [32B mapped generation and recovery](native-dense.md), bilingual multi-turn scoring on 8B, 14B and 32B |

Run `python3 -IB tools/rc_checks.py "$(git rev-parse HEAD)" --virtual-rc` for the 34-job matrix. The command reads the latest eligible runs on main and does not dispatch. The narrower `--extended` mode preserves the 23-job comparison with d5cd3ee. Never add duplicate push runs to the denominator. The virtual CI percentage counts successful required jobs on the same SHA only. Failed checks, missing results, a changed revision or an incomplete job list block a positive receipt. The two manual workflows must be ordered as below. The other workflows accept main push or manual runs. Use the hosted CPU option when dispatching performance manually.

The runtime scope includes supported CPU inference, authenticated retrieval and read-only MCP, managed training, local audio, image-conditioned rendering and WebM, local speech recognition in the test harness and explicit refusal of unsupported combinations. Keep unconstrained model accuracy separate from exact field extraction. Record remaining feature limitations even on a green matrix. Lab signatures do not establish production trust. Never infer accelerator support from a CPU or virtual result.

Per decisione del 26 dicembre 2026 la RC accetta prove virtuali e firme di prova. Restano obbligatorie sulla stessa revisione le verifiche manuali ordinate, compresa macOS 26 ARM64. La percentuale della matrice virtuale conta i 34 job della tabella. La stima storica di sviluppo è separata. Le prove hardware su acceleratori e dispositivi multimediali, gli host fisici indipendenti, i consumi e le condizioni termiche reali, la revisione produttiva e le firme di distribuzione restano obbligatori per la stabile. Nessun risultato virtuale autorizza tag, pubblicazione o interventi sul CT.

## Recording the result / Registrazione del risultato

Update the [candidate record](../.handoff/virtual-rc.md) in the same commit as candidate fixes to select the six extra workflows. Include `[full-ci]` in the commit message for the four hosted performance jobs. After both manual checks have passed, run [Virtual RC receipt](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml) on main. This read-only summary records workflow links and job identifiers for the checked revision without advancing main. It adds no job to the 34 under test. Inspect the latest runs again if main moves or any workflow is repeated.

Aggiornare la scheda della revisione insieme alle modifiche da qualificare e includere `[full-ci]` nel messaggio del commit. Dopo i due controlli manuali, avviare Virtual RC receipt su main. Il riepilogo raccoglie i collegamenti alle otto esecuzioni e il JSON conserva gli identificativi dei job per 30 giorni. Ripetere la verifica se cambia main o se si ripete un controllo.

## Verifying one candidate / Verifica di una revisione candidata

After all push checks finish, use an authenticated GitHub CLI in a trusted checkout. Compare the full SHA with the authorized main revision. Run the first command for read-only inspection. Use the second only when authorized to start both manual checks.

```sh
sha=$(git rev-parse HEAD)
python3 -IB tools/rc_checks.py "$sha"
python3 -IB tools/rc_checks.py "$sha" --start
```

The second command starts Bootstrap, waits for success, then requests macOS with the evidence check enabled. It reports links and job IDs in JSON. The checker rejects an incomplete matrix, a changed main branch, superseded runs and a skipped evidence step. A timeout does not cancel running jobs. Inspect Actions before retrying. This command never tags or publishes.

Con GitHub CLI autenticata, verificare lo SHA completo di main e attendere la fine delle prove automatiche. Il primo comando legge i risultati. Il secondo avvia Bootstrap e, solo dopo il successo, macOS con il controllo della stessa revisione. Conservare il JSON con gli indirizzi delle esecuzioni. Alla scadenza del tempo controllare lo stato prima di ripetere il comando. Nessun tag e nessuna pubblicazione.

[Native hardware / Hardware nativo](rc-hardware.md) · [Worker recovery / Ripristino del training](moe-lab.md) · [Preview provenance / Provenienza dei pacchetti](supply-chain-evidence.md)

## macOS validation for every RC

Before tagging an RC, manually run **Bootstrap CI** on the exact candidate commit. After it passes, dispatch **macOS validation** on the same commit with `require_rc_evidence` enabled. Require the `rc-evidence` job to pass. It checks the latest manually dispatched Bootstrap run for that SHA. Record both run URLs and verify both source SHAs. Require a successful **macOS 26 ARM64 build and model parser** job with passing CMake, CTest and offline Cargo steps. A skipped, cancelled, pending or failed job blocks the RC. A successful Early RPM publication alone cannot qualify a candidate. Physical Apple Metal evidence is required for stable.

For ordinary pushes the two workflows use the same scope classifier. Pull requests and manual dispatches receive full native validation. Early EL10 packages still require successful Bootstrap CI on the exact push, Rocky and CUDA package checks, and signed repository verification. They can proceed independently of Apple runner availability.

Per ogni RC eseguire manualmente **Bootstrap CI**. Dopo il successo avviare **macOS validation** sullo stesso commit candidato con `require_rc_evidence` attivo e verificare che `rc-evidence` sia superato. Registrare gli URL e verificare gli SHA. CMake, CTest e Cargo sul runner ARM64 devono riuscire. Se il controllo manca, è in coda, viene annullato o fallisce, la RC resta bloccata. La prova fisica Apple Metal è obbligatoria per la stabile. La pubblicazione Early per EL10 segue i controlli dedicati e può procedere indipendentemente da macOS.

## Required evidence across RC and stable

Use the virtual substitutes above for physical and production work until stable. Functional gaps and unavailable combinations must remain visible.

- Complete end-to-end inference for at least one openly licensed transformer model, verified tokenizer and weights, numerical parity and reproducible prompts.
- CPU reference plus native Strix Halo HIP/Vulkan, with real-device prefill/decode, memory budget and fallback tests. NVIDIA CUDA, Apple Metal and ARM64/Raspberry Vulkan coverage; other accelerator backends must be labeled unsupported until qualified. XDNA2 is a priority, not an assumed capability.
- RAG ingestion of PDF/text/Office/OpenDocument and approved web URLs, retrieval, model generation, provenance/citations, access control, cache correctness and quality evaluation.
- Multimodal image/audio/video generation and analysis (including image-conditioned workflows), capability-based routing and hardware tests; unsupported combinations must fail explicitly.
- Real downloadable media and PDF/DOCX/PPTX/XLSX/ODF/common text artifacts, with editable structure, safe rendering and file-format validation.
- MCP client and server interoperability (stdio and authenticated remote Streamable HTTP), scoped tools, consent, authentication, injection/egress protections, agent budgets and audit; see docs/multimodal-studio.md.
- LoRA/QLoRA, continued pretraining and foundation training from random initialization with tokenizer/dataset configuration, loss/evaluation, reproducible checkpoints and restart; real tiny Transformer training in CI and hardware/distributed qualification.
- Headless server fully manageable by CLI without GUI; independently installable/disableable/removable/updateable optional plugins, ABI/dependency resolution and isolation, GUI package optional; signed core/plugin stable and early-release feeds, rollback and health checks, update security verification.
- Secure API, auth, resource limits, audit and isolation; mobile and desktop targets verified according to the agreed support matrix.
- Studio desktop/mobile: responsive accessible menus, original licensed artwork and photography, live chat, real job submission/cancellation and metrics, authenticated model administration, multi-source browsing and verified resumable installation. Separate preview drafts from actual runtime state; browser and native-device E2E evidence required.
- Signed native packages and OCI; least-privilege bare metal/LXC/container tests.
- AgID SSDLC traceability, threat model, vulnerability and license gates, SBOM, reproducibility and provenance.
- Comparative performance: matched model, quantization, workload, hardware, thermal state, quality; report cold/warm TTFT, prefill/decode, p95/p99, training throughput and energy where measurable. No claim based on simulated device profiles.
- Cluster mode: three-node validation, arbitrary healthy gateway and global state, network-aware training/inference/RAG/MCP, partition/failover safety, low-bandwidth tests and on-demand/scheduled encrypted export and restore. See docs/cluster.md.
- Self-hosted GPU/NPU runners require explicit setup, isolation and trusted code only.

## Personalization checks

Verify isolation across accounts and shared links, consent changes, deletion during inference, backup recovery, prompt budgets and response quality on a trained model. [Personal memory](personal-memory.md) documents the local rules and their limits.

## macOS recovery · 24 December 2026

[Attempt 2 on ff1b83f](https://github.com/desalvo/stratotensor/actions/runs/51649003020/job/159704959123) passed the macOS 26 ARM64 build, CTest and offline Rust parser tests. [Bootstrap CI](https://github.com/desalvo/stratotensor/actions/runs/51649002905) passed on the same Early.81 SHA. Both runs originated from a push. The manually dispatched candidate checks and physical Metal evidence remain open.

La seconda esecuzione su ff1b83f ha superato compilazione macOS 26 ARM64, CTest e prove Rust offline. Bootstrap ha superato i controlli sulla stessa revisione Early.81. Servono ancora i controlli manuali sulla revisione candidata e la prova fisica Metal.

## Current evidence · 22 December 2026

This historical evidence predates the virtual RC decision above. The [handoff](../HANDOFF.md) uses a historical 100-point implementation estimate. A green run applies only to its own workload, environment and source revision.

| Area | Verified scope | Still required |
|---|---|---|
| Inference | [Qwen3 4B](https://github.com/desalvo/stratotensor/actions/runs/50853746426/job/156957207392) matched exact answers, EOS and tokens on both native CPU plans for five cases. Layer-zero host attention matched the scalar reference at 1,207 positions. One [Early.55 gfx1151 field run](benchmarks-gfx1151.md#early55-physical-field-result--21-december-2026) matched CPU and three native HIP outputs for 192 tokens. Threaded HIP took 71.31 s versus 26.12 s for CPU. [Early.56 FP32](benchmarks-gfx1151.md#early56-precision-field-result) matched all 192 tokens in 46.75 s. Its mixed auto policy diverged at token 31. [Early.57](benchmarks-gfx1151.md#early57-physical-tile-results) matched CPU on three inputs with the revised auto and all FP32 profiles. Shared took 31.55 s against 26.12 s for CPU on long. In [Early.59](benchmarks-gfx1151.md#early59-physical-input-results) staged HIP took 26.34 s against 27.40 s for CPU. Quad led decode on all three requests. Each candidate ran once per request. | Repeat the physical comparison with independent inputs, precision checks and controlled timing. Qualify memory limits, fallback, Vulkan, CUDA, Metal, ARM devices and the NPU where claimed. |
| Grounded generation | [Packaged Studio](https://github.com/desalvo/stratotensor/actions/runs/50856742404/job/156983180275) retrieved identical ordered evidence for RAG and MCP. SmolLM2 passed 3/4 literal checks and Qwen3 passed 2/4 on both v1 paths. [Native Qwen3 CPU](https://github.com/desalvo/stratotensor/actions/runs/50853746426/job/156957207392) passed 3/3 with Studio source instructions and 2/3 with generic instructions. | Test additional corpora, providers, citation validity, account boundaries, personalization and remote tool interoperability. |
| Coordination | [Three local voters](https://github.com/desalvo/stratotensor/actions/runs/50693221233/job/156425018035) exercised mutual TLS, failover, loss of quorum, stale writers, timer and isolated encrypted recovery. | Three separate hosts, enrollment, distributed execution, constrained networking and complete cluster restore. |
| Distribution | [CPU OCI, DEB and RPM jobs](https://github.com/desalvo/stratotensor/actions/runs/50692592738) passed on Linux x86-64 and ARM64. [Early.55](https://github.com/desalvo/stratotensor/actions/runs/50872747042/job/157023600248) installed from public DNF with all three HIP payloads verified. [Signed rollback](https://github.com/desalvo/stratotensor/actions/runs/50870907649/job/157017177606) preserved the database. | Production isolation, stable feeds, signed OCI, complete transitive SBOM and provenance, reproducibility, security and license review. |
| [Audio clips](multimodal-studio.md#local-audio-clips-and-captions) | Local PCM and subtitle checks, four formats read by FFprobe, sample equality over 44,100 stereo frames. | WebM synchronization, physical devices and real model results. |
| Applications | [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/50692902219) and restricted container export/restore cover selected CPU workflows. | Real multimedia devices and models, desktop and mobile end-to-end trials, accessibility and remaining headless workflows. |

The [gfx1151 benchmark procedure](benchmarks-gfx1151.md) distinguishes board-wide samples from device events, overlapping host waits and wall time. Performance claims still require replicated matched comparisons.

## Training evidence

[CPU data parallelism](moe.md#synchronous-cpu-training-over-mutual-tls) · Local checks passed 16 MoE and six small Transformer tests. With five windows per step the process count changed from three to two after step six. At step 12 all 135 tensors matched serial execution byte for byte. Killing one worker left the last checkpoint usable and the incomplete step unapplied. Tests also rejected incorrect certificate pins, invalid receipts, a changed moment and an insufficient transfer budget.

A separate 334,848-parameter CPU run used accounts.md and recovery.md for 24 steps with four 96-byte windows per step. On docs/it/README.md and docs/architecture.md both paths scored 5.123211 bits per byte over 11,944 prediction targets. One local run measured 0.438 s serial and 0.783 s over three loopback workers, excluding startup. Application traffic totaled 203,082,184 bytes. This result is specific to one host and shows no speed advantage. The separate transfer regression passed 350 + 125 + 125 steps and six cached decoding comparisons.

IT · La CLI MoE distribuisce le finestre su CPU con TLS reciproco e limite di traffico. Passando da tre processi a due, tutti i 135 tensori hanno coinciso con l’esecuzione seriale. Dopo un guasto il passo incompleto non è stato applicato. Su un solo host la prova da 334.848 parametri ha dato 5,123211 bit per byte in entrambi i casi, con 203.082.184 byte di traffico. Il percorso seriale è risultato più veloce. Restano da qualificare macchine e acceleratori indipendenti.

[Small CPU training](cpu-training.md) covers scratch, continued training, low-rank updates, a frozen 4-bit base, held-out loss, private job controls and restart. The fixed-size reference model only accepts its own checkpoints. Larger models, practical throughput, hardware and distributed runs remain open. Direct RAG integer lookup is separate from the generative quality gate.

## XDNA2 field evidence

The owner excluded NPU throughput, latency, speculative acceptance and hardware speedup from RC blockers on 2026-12-24. Use the qualified GPU path for normal requests. Keep experimental XDNA2 paths opt-in. Track physical attribution and performance separately. Incorrect outputs, unsupported placement claims, data exposure and failures of the required release checks remain actionable.

Dal 24 dicembre 2026 la RC può procedere indipendentemente da latenza, velocità e tasso di accettazione della NPU. I profili XDNA2 restano sperimentali e facoltativi. Proseguono le verifiche di correttezza, sicurezza, dispositivo effettivo e tutti i controlli di rilascio previsti.

The [December 23 Qwen3 trial](benchmarks-gfx1151.md#qwen3-06b-on-xdna2--23-december-2026) recorded physical activity on accel0 across three calls. Device-wide counts cannot establish service engine time, exclusive placement or concurrent HIP throughput. The [paired request trial](benchmarks-gfx1151.md#strix-halo-paired-requests) measures wall time with stable outputs for each model. ST-99 remains open for service attribution, per-engine counters and tests across independent workloads.

The [Early.67 sampled run](benchmarks-gfx1151.md#early67-sampled-qwen3-trial) found GPU and XDNA device activity in four of four parallel windows. Both per-engine sample counts remained zero. The [MoE memory check](benchmarks-gfx1151.md#checking-moe-memory-in-a-ct) refused loading before measurement. Keep ST-99 open.

After resizing the CT and loading the NPU model, the [Early.67 Qwen4 MoE trial](benchmarks-gfx1151.md#early67-sampled-qwen4-moe-and-qwen3-flm) completed all eight pairs with stable per-model outputs and device activity in four parallel windows. Both engine-time counts remained zero. Per-process attribution and broader workload coverage remain open.

## Recovery and interoperability checks · 25 December 2026

[Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51798619839) and [macOS 26 ARM64 attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51798619855/job/160150149092) passed on 040aa02. This was push validation. The manual RC jobs remain outstanding.

- On the new source, the fixed CPU fixture produced byte-identical state after 120 uninterrupted steps and after a 60-step save followed by 60 resumed steps. The cluster workflow exercises lease rotation, mTLS traffic over a constrained client link, encrypted backup, isolated restore and reassignment. Verify its exact run before attributing these checks to a commit. Multiple independent hosts remain untested.
- The local managed MCP client retrieved the same three approved counts and evidence digests over JSON and SSE. This covers authenticated read-only POST responses. External interoperability, remote agent permissions and modern lifecycle negotiation remain open.

IT · Le prove automatiche del commit 040aa02 sono riuscite al secondo tentativo macOS. Il test CPU ha prodotto lo stesso stato finale con e senza ripresa. Su dati locali il client MCP ha restituito gli stessi tre valori e le stesse impronte in JSON e SSE. Restano aperte la qualificazione su host indipendenti, l’interoperabilità esterna e le verifiche manuali della RC.

## ST-127 · Recovery evidence on ad6dad2

The [three-voter test](https://github.com/desalvo/stratotensor/actions/runs/51804206979/job/160154160997) on ad6dad2 passed leader loss, minority isolation, lease replacement, stale-owner rejection, checkpoint recovery and the systemd user timer. One client path at 1 Mbit/s and 40 ms per direction transferred 28,159 bytes upstream and 35,308 downstream in 2,034 ms for the full read, submit, claim and finish sequence. The deterministic CPU checkpoint matched 120 uninterrupted steps after a 60-step pause, encrypted archive, restore and reassignment. Managed MCP read the same three counts and source digests over JSON and SSE.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207152) · [Cluster fault recovery (success)](https://github.com/desalvo/stratotensor/actions/runs/51804206979) · [Comparative performance (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207202) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51804207134) · [macOS validation (queued at checkpoint)](https://github.com/desalvo/stratotensor/actions/runs/51804207162). The [first macOS job](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160154204019) was cancelled in queue. Check [attempt 2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) for its final outcome.

The five push workflows refer to source revision ad6dad2. A push does not invoke the manual RC gate. Keep the 98/100 historical engineering estimate separate from qualification.

IT · La prova ha usato tre processi etcd su un host. Il traffico mTLS limitato a 1 Mbit/s con ritardo di 40 ms per direzione ha richiesto 2,034 s per l’intera sequenza. Dopo migrazione e ripresa, lo stato al passo 120 coincide byte per byte con quello continuo. I tre valori e le impronte delle fonti MCP coincidono fra JSON e SSE. Restano necessari host indipendenti e verifiche manuali sulla stessa revisione candidata.

## ST-130 · Studio media evidence on e501671

The [Chromium test](https://github.com/desalvo/stratotensor/actions/runs/51809162344/job/160169899385) on e501671 exercised local and private input, an SRT import, PCM selection, playback cancellation, WAV, PNG, WebVTT and SRT downloads, and a real-time WebM recording with VP8 and Opus track identifiers. The browser rejected an incompatible model, honored a dismissed confirmation and sent only the selected WAV after approval to a synthetic provider.

[Bootstrap CI (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162344) · [Documentation preview (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162353) · [macOS validation (success)](https://github.com/desalvo/stratotensor/actions/runs/51809162342). The macOS workflow classified this as a Studio change. Both native ARM64 and rc-evidence were skipped. The prior [native job on ad6dad2](https://github.com/desalvo/stratotensor/actions/runs/51804207162/job/160160282697) succeeded.

The test checks the WebM header and codec identifiers. It does not evaluate synchronization or speech quality. Separate physical trials and a manual RC gate on one candidate remain necessary.

IT · Su e501671 Chromium ha verificato cinque percorsi di esportazione e il consenso all’invio del solo ritaglio. WebM è stato controllato tramite intestazione e identificativi delle tracce. Restano da misurare sincronizzazione e qualità su dispositivi e modelli reali. Per questo aggiornamento di Studio il flusso macOS ha eseguito soltanto la selezione delle prove.

## ST-134 · Six-layer replay and native checks on 2ea948d

The six-layer CPU trial reproduced the complete 3,643,392-parameter checkpoint after changing from three to two worker processes on one host. The 387 tensors and the NPZ SHA-256 matched a separate serial run. See the [replay commands](https://github.com/desalvo/stratotensor/blob/main/docs/moe.md#six-layer-replay--26-december-2026).

On 2ea948d, [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51879789323) passed Linux x86-64, ARM64 and Windows builds. [Studio](https://github.com/desalvo/stratotensor/actions/runs/51879789323/job/160396226005) reproduced 5.123211 bits per byte and 203,082,184 application bytes for the smaller 334,848-parameter trial. Training took 0.226 s serial and 0.294 s over loopback on that runner. [macOS 26 ARM64](https://github.com/desalvo/stratotensor/actions/runs/51879789325/job/160396271244) passed all 18 CTest and 12 Rust tests. [DEB, RPM and OCI previews](https://github.com/desalvo/stratotensor/actions/runs/51879789358) passed on x86-64 and ARM64. [PDF and Pages jobs](https://github.com/desalvo/stratotensor/actions/runs/51879789384) were deliberately skipped. The manual rc-evidence gate did not run.

The engineering estimate remains 98/100. Validate independent machines, real accelerator workloads, model and device coverage, signed distribution and manual gates for a single candidate before RC designation.

IT · La prova locale a sei strati ha riprodotto i 387 tensori e l’impronta dell’intero archivio dopo il cambio del numero di processi. Sul commit 2ea948d sono riusciti Bootstrap, macOS ARM64, le prove dei pacchetti e le immagini OCI. La CI ha confermato il risultato del modello più piccolo. Nessuna pubblicazione. Restano necessari i test su host fisici indipendenti e i controlli manuali sulla revisione candidata.

## ST-139 · WebM timing trial

Studio now offers local playback of a WebM recording using a temporary Blob URL. The player pauses on a hidden tab and releases the preview on edit or close. The Chromium test decodes the exported Opus pulse, reads the moving playhead from VP8 video frames and requires less than 180 ms of offset. It stages a WAV excerpt from a private Library entry for explicit confirmation against a synthetic endpoint. Verify a moving playhead in at least three frames, a 960 × 540 image, a one-second recording and a pulse within 120 ms of its midpoint. Read the actual measured offset from the Studio log. This is a short fixture with a test tolerance, not a general synchronization guarantee.

IT · Studio consente di rivedere la registrazione WebM in locale. Il test confronta un impulso audio con il cursore del video e controlla che per inviare un estratto privato occorra confermare. Superati 114 test Node e 77 Python. Restano da verificare il comportamento sui dispositivi fisici e il risultato di modelli audio reali.
