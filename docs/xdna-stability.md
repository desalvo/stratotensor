# XDNA2 assistance and MoE verification

Standard chat keeps its selected GPU route. Only the [explicit experimental profile](accelerators.md#targeted-checks-after-early84--prove-mirate-dopo-early84) or the diagnostic CLI can submit a draft. The user must approve sharing a conversation with both local models. The controls below use fixed public inputs only.

## RC2 · Avoiding late work

The GPU control supplies the first-token time, decode rate and actual decision count, including EOS. With an empty draft, the GPU worker polls from decision 5 on Qwen4 or 1 on Qwen3, every two decisions to 15 and every six thereafter. The final opportunity is decision 129 or an earlier poll with room for a proposal and correction. The script estimates that deadline from the control. It compares it with the most recent first chunk measured from submission, including adapter start and placement overhead. The estimate expires after 60 seconds. Only timings and counters persist on the resident worker.

When a helper is expected too late, live chat returns the GPU control once. Timed comparisons retain both passes. If a draft runs, every target input and output ID, the stop reason and the decoded text must agree. Cancellation stops new chunks and continuations. An active model call can take time to drain. The check never substitutes FLM text for GPU output. The scheduler uses this deadline only as an estimate.

## RC3 · Checking citations and recovery

In `--assist-moe`, a complete sentence such as “Use only [2] and [1].” or “Usa solo [2] e [1].” sends those excerpts to the GPU in that order. This fast path skips keyword planning and ranking after preflight. Use at most three distinct IDs. An unavailable ID, competing instructions or conflicting citations in this syntax stop the request. This is a convenience for selecting among already authorized excerpts. Only give the program material both local models may read.

The ranking path keeps explicit comparison and summary intent. An invalid helper selection falls back to local ranking. For rejected source indices, `rankingIssue` distinguishes a wrong container, count, type, range or duplicate without logging the response. A direct selection has `rankingValid=null`. A successful citation check by itself says nothing about NPU ranking quality.

### Optional field check

On a provisioned, idle, authorized Strix Halo host with matching packages, use the Studio service account. This test expects Qwen4-35B-A3B-Q4_K_M on 41 HIP layers and qwen3-0.6b-FLM already loaded exclusively on XDNA2. The test starts fresh workers and sends no model-management commands.

```sh
python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_draft.py --check-acceleration
```

The JSON report checks SSE stop and reuse, all four citation criteria on each context path, then compares raw realignment with adaptive realignment. Each policy runs six cases in balanced order. The 48 paired rows must agree on prompt and output digests, counts and stop reasons. Inspect `rankingValid`, the helper call and bypass counts, late retries, accepted proposals and each policy's latency relative to its own GPU control. A positive latency change means slower service. The order of the two policy suites is fixed and is unsuitable for claiming a hardware speedup or exclusive placement. Exit code 2 indicates an incomplete trial.

The [Early.84 field results](benchmarks-gfx1151.md#early84-field-results-on-strix-halo) predate this change. Local tests use synthetic timing, cancellation and fault injection. They do not establish device performance.

## Italiano

La chat ordinaria mantiene la GPU selezionata. Il profilo sperimentale richiede il consenso alla condivisione con entrambi i modelli locali. Nella RC2 la GPU fornisce latenza iniziale, velocità e numero di decisioni, inclusa la fine della risposta. Il programma stima l’ultima occasione utile per la bozza, al più alla decisione 129. La confronta con il tempo di arrivo del primo frammento, compreso l’avvio dell’adattatore. La misura resta valida sullo stesso processo per 60 secondi. Se la bozza arriverebbe tardi, la chat restituisce subito il controllo GPU. Nei benchmark si eseguono comunque entrambe le generazioni. Il confronto verifica tutti gli ID, il testo e il motivo di arresto. L’annullamento interrompe nuovi frammenti e rilanci. La chiamata in corso può richiedere tempo per chiudersi.

Nella RC3, dopo i controlli iniziali, “Usa solo [2] e [1].” seleziona direttamente gli estratti autorizzati nell’ordine richiesto, senza generare parole chiave o chiedere una classifica. Questa sintassi consente fino a tre ID distinti e rifiuta riferimenti mancanti o in conflitto. Fornire solo estratti che entrambi i modelli possono leggere. Se la NPU restituisce indici non validi, subentra la selezione locale. Il campo `rankingIssue` distingue formato, quantità, tipo, intervallo e duplicati senza conservare il testo generato. La selezione diretta ha `rankingValid=null`.

Il comando facoltativo riportato sopra richiede un host autorizzato, libero e già configurato, l’account del servizio Studio, Qwen4-35B-A3B-Q4_K_M con 41 strati HIP e qwen3-0.6b-FLM già caricato su XDNA2. Verifica arresto e riuso dello streaming, quattro criteri sulle fonti per ciascuna modalità e 48 coppie di risultati su sei casi. Per ogni modalità confrontare la latenza con il proprio controllo GPU. Un aumento indica un rallentamento. Controllare separatamente validità della classifica, chiamate saltate e proposte accettate. Il codice 2 segnala una prova incompleta. Le misure Early.84 precedono la modifica. Le prove locali usano tempi e guasti simulati. Il vantaggio effettivo e l’uso dei dispositivi da parte del singolo processo richiedono misure fisiche.

## RC4 and RC5 · Stopping a paired request

The checked live profile caps FLM output at the number of GPU reference decisions. Both GPU runs keep the original limit. A short answer, late proposal or cooldown is reported separately. Stop interrupts a stalled POSIX helper exchange by checking cancellation between polls of up to 50 ms. A partial response retires the helper. The GPU and independent conversations can continue. Model selection and in-flight device work can take longer. The poll interval is not a bound on total latency.

The service serializes aggregate answer delivery with cancellation. Stop accepted during loading returns a cancelled terminal with zero counters and no generation. A late cancellation cannot retract a published answer. These tests use private pipes and a simulated provider. The impact on physical XDNA2 utilization remains to be measured.

## RC4 e RC5 · Arresto di una richiesta abbinata

Nella chat con verifica, il limite FLM segue il numero effettivo di decisioni del riferimento GPU. Le due esecuzioni GPU conservano il limite iniziale. Studio distingue risposte brevi, proposte tardive e sospensione temporanea. Su POSIX il controllo di arresto durante lo scambio con l’assistente avviene a intervalli di attesa fino a 50 ms. Se lo scambio rimane incompleto si chiude solo l’assistente. La selezione del modello e il lavoro già avviato sul dispositivo possono durare più a lungo.

Il servizio coordina arresto e consegna della risposta. Se accetta l’arresto durante il caricamento, termina con contatori a zero senza generare testo. Una risposta già consegnata rimane acquisita. Le prove con pipe e provider simulato richiedono conferma su XDNA2.
