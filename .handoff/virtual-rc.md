# Virtual RC · 0.1.0

**Source of truth** · [Virtual RC receipt](https://github.com/desalvo/stratotensor/actions/workflows/virtual-rc.yml) on the exact commit of main. Check the commit in the job summary. The JSON artifact identifies every mandatory job. Use [the read-only checker](../docs/rc-criteria.md) to verify freshness. A different commit, a later failed attempt or a missing run requires fresh evidence.

The [34 required jobs](../docs/rc-criteria.md) include all three Portable Studio platforms, the four-guest replay, five accelerator build targets and four dense model sizes. The JSON receipt identifies each accepted job. The [Qwen CPU comparison](https://github.com/desalvo/stratotensor/actions/workflows/qwen-comparison.yml) separately compares a previously built Studio RPM with local providers and the native candidate. A missing, failed or superseded mandatory check leaves the candidate open. This record never authorizes publication.

## ST-247 · RC21 CPU comparison · 1 January 2027

The [first comparison](https://github.com/desalvo/stratotensor/actions/runs/53213217831/job/164786642416) on [380886d](https://github.com/desalvo/stratotensor/commit/380886d6086005b1ad4a5f2bf2a5ab32972ae7be) rejected the last successful Studio reference, RC20 Early.98, before installation. This candidate checks one matching server and one SHA-256 entry. The local fixtures cover RC11 through RC21 boundaries, including RC20, unexpected versions, duplicate files and changed bytes. The new revision requires the complete qualification sequence.

La build 99 si è fermata prima della firma. Il confronto CPU usa l’ultimo RPM Studio verificato. Il controllo accetta la RC20 e la RC21 con il numero esatto della build ed esclude file ambigui o alterati. La qualifica sul nuovo commit è in attesa della CI.

## ST-241 to ST-247 · 0.1.0 RC21 candidate · 1 January 2027

[RC20 measured baseline](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc20-98.json) · [Test instructions](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Prove in italiano](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC20 failed the two history tests. Five of six unchanged history cases diverged. The public labels also exposed a constant FLM response. RC21 requires explicit prefix opt-in on the affected gfx1151 profiles. It adds aligned dense and recurrent comparisons, the matched 35B trial, 128 and 160 HIP graph entries, separate FLM role and hint controls and held-out scheduling checks. Keep full computation and local intent as references. All hardware improvements remain unverified.

Il candidato RC21 conserva gli esiti negativi della RC20. Le prove locali comprendono 323 test dei benchmark, 136 test Node e i controlli DNF. Tre prove del provider su socket Unix falliscono anche sulla base RC20 per i vincoli del sistema di prova. Restano da verificare la CI sullo stesso commit, la firma Early, l’installazione su Rocky e le prestazioni fisiche. Nessun tag, versione stabile o intervento sul CT.

## ST-234 to ST-239 · 0.1.0 RC20 · 31 December 2026

[RC19 field data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc19-97.json) · [Evaluation](https://github.com/desalvo/stratotensor/blob/main/docs/accelerators.md) · [Rocky Linux 10](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC19 Early.97 reduced first-token time by at least 15.2% against the two tiled controls. Neither model verified a draft proposal. Independent GPU/NPU queues reached 1.58× and 1.35× throughput with unresolved attribution. RC20 adds a separate sustained campaign for scoped GGML history, native prompt widths and graphs, FLM timing and balanced labels, GPU-first scheduling and per-request evidence. The 5% rule is advisory. ST-176 remains open for physical measurements. Keep GGML HIP, CPU selection and the existing Studio defaults.

La RC20 introduce il confronto prolungato con 20 misure per variante, in ordine alternato. La prova verifica gli ID generati e il p95 della chat. L’avvio della NPU può attendere il primo token GPU. Il filtro delle bozze in ritardo scade e riprova. La configurazione Early 1-14 abilita il kit RC20. Verificare la stessa revisione per CI, ricevuta virtuale, RPM, firme, rollback, Pages sotto 1 GB e installazione pubblica. Nessun nuovo tag, stabile o intervento sul CT.

## ST-229 to ST-232 · 0.1.0 RC19 · 30 December 2026

[RC18 field data](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc18-96.json) · [Evaluation](https://github.com/desalvo/stratotensor/blob/main/docs/accelerators.md) · [Rocky 10](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC19 extends paired native HIP projection to four prompt positions, measures first-token latency with decode held constant, stops invalid compact labels and limits repeated late FLM probes. A separate exact two-digit trial keeps the JSON controls. The RC18 decode result does not establish a prompt speedup. Keep GGML HIP as the default. ST-176 still needs sustained trials and client-level accelerator counters.

La RC19 confronta il tempo al primo token con due controlli e misura separatamente le risposte NPU a due cifre. Le prove locali verificano il calcolo e la gestione delle risposte. Per misurare i tempi reali servono i due rapporti del kit RC19. L’autorizzazione riguarda il solo canale Early firmato, con configurazione 1-13 e tre build complete. Nessun nuovo tag, rilascio stabile o intervento sul CT.

**Verification pending** · Require the exact 34-job receipt, installed kit, Qwen comparison, Studio RPMs, signed metadata, Rocky migration from RC18, public install and retention checks on this candidate before reporting publication.

## ST-221 to ST-226 · RC18 · 30 December 2026

[RC17 Early.95 field measurements](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc17-95.json) show 1.60× and 1.36× throughput for three independent jobs. No usable speculative proposals reached either GPU model in the diagnostic. Client attribution remains unresolved. The reports contain aggregate measurements only.

RC18 adds an opt-in exact paired FFN kernel on gfx1151, one ordered queue per resident backend, two structured FLM cases, local CPU message ranking and separate Lemonade host CPU measurements. Keep ggml HIP as the default. Recheck parity, service attribution and sustained latency on hardware under ST-176. Require a fresh virtual receipt and signed public Rocky verification for this revision.

I dati RC17 riguardano richieste indipendenti. La RC18 verifica il kernel a parità di modello e misura il costo della coda sulla GPU. Studio permette di classificare la domanda e selezionare i messaggi sulla CPU. La prova FLM controlla anche la correttezza degli array. I tempi CPU del servizio non dimostrano l’uso della NPU. Il ciclo autorizza solo DNF Early firmato. Nessun nuovo tag, rilascio stabile o intervento sul CT.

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

## ST-209 to ST-214 · RC16 · 29 December 2026

[RC15 field evidence](https://github.com/desalvo/stratotensor/blob/main/benchmarks/field/strix-halo-rc15-91.json) · [EL10 guide](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/README.md) · [Istruzioni](https://github.com/desalvo/stratotensor/blob/main/packaging/fieldkit/LEGGIMI.md)

RC15 produced matching outputs on both models. All four incremental probes missed twelve anchors each. Four context replies failed JSON validation. The device completed 4,666 commands across the assisted probes and zero in controls. Client counters were missing. Continue to prefer ggml HIP.

RC16 charges the full head start and tests a distinct continuation from the running target. It reports client intervals, optional provider prefill, compact context selection and an independent two-job workload. Require exact GPU parity. Check classification and overlap before comparing job rates. Only the diagnostic exercises the new schedules. Retain the single-turn acceptance and latency gate. ST-214 needs fresh CI on this commit, signed Early and verified public installation. ST-176 remains open.

La RC16 misura i tempi FLM, prova l’anticipo e il prefisso GPU corrente e limita la selezione del contesto a due indici. La prova indipendente confronta elaborazione seriale e concorrente di una risposta e della preparazione della domanda successiva. Le misure sul CT restano da raccogliere. È autorizzata la sola pubblicazione firmata su Early dopo i controlli, senza tag, versione stabile o interventi sul CT.

```bash
sudo stratotensor-rc16-bench --diagnose > stratotensor-rc16.json
```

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

RC4 releases redundant HIP/CUDA host buffers after upload, groups partial offload, expands K-quant AVX2 prefill and bounds the XDNA2 helper by the GPU answer. RC5 adds Stop during cold load and helper I/O, checks full GPU placement, compares bilingual follow-ups with real 8B–32B profiles, and verifies batches of up to 16 literal numeric fields. Review [native](../docs/native-dense.md), [GPU](../docs/gpu-stability.md), [XDNA2](../docs/xdna-stability.md), [GGUF](../docs/large-models.md) and [retrieval](../docs/rag.md) for reproduction. Physical calibration, 70B and 120B inference, independent hosts and production checks remain open.

La RC4 ottimizza le proiezioni e l’uso della memoria, la RC5 verifica annullamento, collocazione dei pesi e risposte su più turni. La prova virtuale va ripetuta sul nuovo commit. La qualifica stabile richiede ancora dispositivi fisici, host indipendenti, revisione e firme di produzione.

## 26 December 2026 · ST-152 and ST-153 · RC3 Linux mapped weights and CPU comparison

The optional Linux CPU path maps a private GGUF read-only. Rust sends checked matrix offsets and inline norms through a private pipe. A 64-position prefill window reuses each matrix before proceeding. The 34-job matrix now requires real Qwen3 32B chat, cancellation and reuse, plus an 8B comparison with resident weights. The additional CPU comparison installs only the verified Studio server RPM on a disposable Rocky 10 guest.

On e85e937, native 4B passed 5/5, grounded answers scored 2/3 plain and 3/3 with policy. The 8B and 14B CPU trials on real weights returned 4 and EOS after cancellation and matched serial generation. All three Portable trials, Bootstrap push, four-guest recovery and five GPU build targets passed. The separate CPU comparison failed during install because it included optional HIP packages. Repeat on this candidate. Only a fresh ordered 34/34 receipt qualifies its virtual RC checks. No publication or CT changes.

[Native Qwen3](https://github.com/desalvo/stratotensor/actions/runs/51944092214) · [Accelerator builds](https://github.com/desalvo/stratotensor/actions/runs/51944092150) · [Portable Studio](https://github.com/desalvo/stratotensor/actions/runs/51944092126) · [Bootstrap](https://github.com/desalvo/stratotensor/actions/runs/51944092134) · [Cluster](https://github.com/desalvo/stratotensor/actions/runs/51944092132) · [CPU comparison failure](https://github.com/desalvo/stratotensor/actions/runs/51944977999)

RC3 permette di mappare i pesi in sola lettura su Linux. La verifica richiede ora una risposta reale del 32B dopo interruzione e il confronto tra memoria residente e file mappato su 8B. Su e85e937 sono riuscite le prove 8B e 14B, le compilazioni GPU e i tre trial. Il confronto CPU aggiuntivo ha tentato di installare anche i plugin HIP. La correzione seleziona il solo server verificato. Per la stabile restano le verifiche di produzione, le firme di distribuzione e le prove fisiche.
