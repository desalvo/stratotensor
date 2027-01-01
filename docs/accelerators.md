# Heterogeneous accelerator roadmap (candidate evaluation)

## RC21 · Aligned history and scheduling

The [RC20 aggregate](../benchmarks/field/strix-halo-rc20-98.json) retains both token mismatch failures. Five of six unchanged history cases diverged. The existing GGML HIP route is the chat reference. On gfx1151 device 0 with the paired 4B and 35B models, prefix reuse now requires explicit STRATO_GGML_PREFIX=1. The 35B path also requires STRATO_GGML_MOE_CONTINUE=1 and its measured eight-thread profile. Keep both switches off outside controlled tests until parity is confirmed. The resident draft gate records up to 20 numeric arrival times. After four probes it compares p95 against at most 48 GPU token intervals, with two predicted skips and a bounded retry. Accepted drafts reset the arrival sample.

GGML HIP compares cold prefill and scoped reuse at 256, 1,024 and 3,072 history tokens, including edits. The aligned path retains complete interior batches of 512. A 256-token history is a deliberate full recomputation control. The 35B worker requires an exact append and a complete recurrent snapshot within the available host budget, capped at 128 MiB. A failed restore clears state. Separate verification runs compare two cold replies, reuse and a scope change. The first differing decision is zero-based. Logit margins come only from the diagnostic replay.

The 35B comparison alternates GGML and llama.cpp in ABBA order. It loads one model at a time with all 41 layers on HIP, identical input IDs, a 192-token budget and 512-token batches. Compare end-to-end time, exact decisions and p95. The harness times the first GGML token notification and the first llama.cpp SSE event carrying a token ID. It records internal prefill and decode times separately. These events can precede text display. A missing decision disqualifies the comparison.

Native HIP tests widths 2, 4 and 8 against paired decode. Both profile and prompt order reverse on pass two. Inspect graph captures, capacity misses, direct launches and tail misses in orderEvidence. Width 4 also tests 160 entries versus 128 and a fixed loop for complete tiles. A guarded tail never reads padding. Incomplete graph coverage disqualifies that profile.

FLM crosses separate and combined roles with and without /no_think. If the backend advertises grammar support, another arm requests a single digit. Check digit counts, class accuracy, invalid formats and request timings. Missing internal timestamps remain null. A tiny local word classifier supplies an independent control on this public fixture only.

The scheduler compares chat alone, serial work, parallel work and a start after the first GPU token using ten unseen documents with both label mappings. Local intent stays authoritative. A classification conflict falls back to the CPU and disqualifies promotion. Compare correctPerSecond with servedPerSecond. A qualification needs the same known template, valid labels, client counters, overlap, a 5% median gain in both halves and at most 5% p95 regression. No settings are changed. Exit 2 means partial results. Treat exit 1 as a failure.

## RC21 · Cronologia allineata e pianificazione

L’[aggregato RC20](../benchmarks/field/strix-halo-rc20-98.json) conserva i due fallimenti di parità. Cinque casi su sei con cronologia invariata hanno prodotto risposte diverse. GGML HIP resta il riferimento per la chat. Sui modelli 4B e 35B misurati sul dispositivo gfx1151 numero 0, il riuso richiede STRATO_GGML_PREFIX=1. Il 35B richiede anche STRATO_GGML_MOE_CONTINUE=1 e il profilo a otto thread. Lasciare entrambi gli interruttori disattivati fuori dai test finché la parità resta da verificare. Il controllo delle bozze mantiene fino a 20 tempi numerici per processo. Dopo quattro rilevamenti confronta il p95 con una finestra di al massimo 48 token GPU, con due esclusioni previste prima di riprovare. Una bozza accettata azzera il campione.

GGML HIP confronta ricalcolo e riuso nella stessa chat a 256, 1.024 e 3.072 token di cronologia, anche dopo una modifica. Si conservano solo i blocchi interni completi da 512. A 256 token il ricalcolo è intenzionale. Il 35B richiede una continuazione esatta e una copia completa dello stato ricorrente entro la memoria disponibile, con un massimo di 128 MiB. Se il ripristino fallisce, lo stato viene azzerato. Una prova separata confronta due ricalcoli, il riuso e il cambio di sessione. La prima decisione divergente è numerata da zero. I margini fra i due punteggi maggiori provengono solo dalla ripetizione diagnostica.

Il confronto 35B alterna GGML e llama.cpp in ordine ABBA. Si carica un solo modello per volta con tutti i 41 strati su HIP, gli stessi ID di ingresso, un limite di 192 token e blocchi da 512. Confrontare durata totale, decisioni esatte e p95. Il processo di prova misura l’arrivo della prima notifica di token GGML e del primo evento SSE di llama.cpp con un ID di token. Registra separatamente i tempi interni di prefill e decodifica. Gli eventi possono precedere la visualizzazione del testo. Basta una decisione mancante per escludere il confronto.

Native HIP confronta larghezze 2, 4 e 8 con la decodifica accoppiata. La seconda serie inverte sia i profili sia i prompt. In orderEvidence leggere catture, cache piena, lanci diretti e blocchi finali esclusi. La larghezza 4 confronta anche 160 voci con 128 e un ciclo fisso sui blocchi completi. Il blocco finale controlla i limiti di lettura. Una copertura incompleta dei grafi esclude il profilo.

FLM incrocia ruoli separati o riuniti con la presenza o assenza di /no_think. Se il motore dichiara il supporto alle grammatiche, una variante aggiuntiva richiede una singola cifra. Verificare frequenze delle cifre, accuratezza per classe, formati errati e tempi di ogni richiesta. I tempi interni assenti restano nulli. Un piccolo classificatore lessicale locale fa da controllo indipendente solo su questi esempi pubblici.

Lo scheduler confronta sola chat, serie, parallelo e avvio dopo il primo token GPU su dieci documenti nuovi con entrambe le assegnazioni di etichetta. La CPU decide l’intento. Una discordanza nella classificazione attiva il recupero su CPU ed esclude la promozione. Confrontare correctPerSecond e servedPerSecond. La qualifica richiede lo stesso template identificato, risposte corrette, contatori per client, sovrapposizione, guadagno mediano del 5% in entrambe le metà e peggioramento del p95 entro il 5%. Le impostazioni restano invariate. Codice 2 per risultati parziali e 1 per un errore.

## RC20 · Sustained tests on Strix Halo

Run each campaign separately with Studio idle and the same weights, power limits and cooling. The new mode uses eight CPU threads, 20 measured samples per arm and a 7,200 second deadline per trial. Leave only qwen3-0.6b-FLM loaded on the NPU. No model is downloaded or loaded into Lemonade by this command.

~~~bash
sudo stratotensor-rc20-bench --sustained > stratotensor-rc20-sustained.json
~~~

- GGML HIP compares full computation with scoped reuse at about 256, 1,024 and 3,072 history tokens, using a 192-token reply budget. Inspect actual counts, input and decision hashes, available host memory and model allocation. An edit forces recomputation. Qwen4 requires the same scope and the entire evaluated sequence, including the previous reply.
- Native HIP compares paired decode from RC18 with prompt widths 2, 4 and 8, with graphs off and on. Two passes reverse the order. The kit reports kernel metadata, maximum blocks per CU, local bytes per thread, logical reads and partial tiles. Physical memory traffic, register spills and achieved occupancy require a hardware profiler.
- FLM compares split messages with a compact /no_think request. Document classes and label assignments change independently. A constant digit can only score half. A response must pass both syntax and meaning. The server may omit its template and internal timestamps. Missing observations stay null. Reported prefill duration is separate from the first SSE event, content and nonblank content. Only a drained connection counts as a reuse candidate.
- CPU keeps intent selection. The GPU answers the public chat while FLM classifies a separate document. Compare chat alone, serial execution, parallel launch and release on the first actual GPU token. A device window, service CPU and DRM counters cover different scopes. A service-wide counter cannot identify a single request under other traffic.
- Look for an improvement of at least 5% in both halves, equal outputs and at most 5% higher p95 chat latency. A missing client signal or incorrect labels prevent recommending overlap. The results never change Studio settings. Exit 2 means partial results, including unavailable counters. Exit 1 requires investigation.

## RC20 · Prove prolungate su Strix Halo

Eseguire le campagne una alla volta, con Studio a riposo e a parità di pesi, potenza e raffreddamento. La nuova modalità usa otto thread CPU, 20 misure per variante e un limite di 7.200 secondi per prova. Lasciare sulla NPU solo qwen3-0.6b-FLM. Il comando usa i pesi locali e lascia invariata la configurazione di Lemonade.

~~~bash
sudo stratotensor-rc20-bench --sustained > stratotensor-rc20-sustained.json
~~~

- GGML HIP confronta ricalcolo completo e riuso nella stessa chat con circa 256, 1.024 e 3.072 token di cronologia e un massimo di 192 token di risposta. Controllare i conteggi effettivi, le impronte degli ID in ingresso e in uscita, la memoria disponibile e quella assegnata al modello. Una modifica forza il ricalcolo. Qwen4 richiede una corrispondenza esatta dell’intera sequenza elaborata, inclusa la risposta precedente.
- Native HIP confronta la decodifica accoppiata della RC18 con blocchi da 2, 4 e 8 posizioni, con e senza grafi. La seconda serie inverte l’ordine. Il kit riporta registri, massimo numero di blocchi per unità di calcolo, memoria locale per thread, letture logiche e blocchi parziali. Per il traffico fisico, gli spill dei registri e l’occupazione effettiva occorre un profilatore hardware.
- FLM confronta messaggi separati e richiesta compatta con /no_think. Variamo documenti e associazioni fra classi e cifre. Una risposta costante vale al massimo il 50%. Verifichiamo formato e significato. Se il servizio omette il template o i tempi interni i campi restano nulli. La durata del prefill dichiarata dal servizio è separata dai tempi del primo evento SSE, del contenuto e del primo carattere diverso da uno spazio. Solo una connessione letta fino alla fine può essere riutilizzata.
- La CPU seleziona l’intento. La GPU risponde alla chat di prova e FLM classifica un documento indipendente. Confrontare chat da sola, esecuzione seriale, partenza simultanea e partenza al primo token effettivo della GPU. Attività del dispositivo, CPU del servizio e contatori DRM hanno significati diversi. In presenza di altro traffico il contatore del servizio non identifica una singola richiesta.
- Cercare un vantaggio di almeno il 5% in entrambe le metà, a parità di risultato, con aumento del p95 della chat entro il 5%. Se mancano i contatori del client o le etichette sono sbagliate, il kit esclude la raccomandazione di sovrapporre i lavori. Le impostazioni di Studio restano invariate. Codice 2 per risultati parziali, anche con contatori assenti. Il codice 1 richiede verifica.

## RC19 · Prompt processing and NPU work

On gfx1151, `pairedPrefill` compares three fresh workers with paired decode and fused prompt processing. Only the middle worker sets `STRATO_HIP_PAIRED_PREFILL=1`. Its wave shares each input across matching gate and up weights over at most four positions. The down projection keeps eight positions per tile. Check the kernel counters, token IDs against the unfused baseline, unchanged placement and control drift within 10%. Both prompts must reach the first token at least 5% sooner than both controls, reduce wall time and keep decode throughput within 5% of each control or better. The default stays GGML HIP.

With `--diagnose`, read `digitExtraction` separately from the eight JSON trials. Each of two cases compares compact JSON with two ASCII digits in shelf and box order, using ABBA order and the same 16-token limit. The speed comparison needs eight correct replies on reused SSE connections. An invalid control prevents a speed claim even if all four two-digit replies pass. Compact intent classification can stop invalid output early. A valid digit still needs a complete receipt. After two GPU turns finish before any FLM content arrives, the adaptive profile may skip up to four additional helper requests within the shorter observed length. The history expires after 120 seconds. Diagnostic probes remain independent.

## RC19 · Lettura del prompt e lavoro della NPU

Su gfx1151, `pairedPrefill` confronta tre processi avviati da zero con decodifica accoppiata e fusione durante la lettura del prompt. Solo quello centrale usa `STRATO_HIP_PAIRED_PREFILL=1`. Ogni gruppo di 32 thread condivide le attivazioni delle proiezioni gate e up compatibili su un massimo di quattro posizioni. La proiezione finale mantiene blocchi da otto posizioni. Verificare i contatori del kernel, gli identificativi dei token rispetto alla prova senza fusione, il posizionamento costante e lo scarto massimo del 10% fra i controlli. Su entrambe le domande il primo token deve arrivare almeno il 5% prima di ciascun controllo, il tempo totale deve diminuire e la velocità di decodifica può calare al massimo del 5%. GGML HIP resta il profilo predefinito.

Con `--diagnose`, leggere `digitExtraction` separatamente dalle otto prove JSON. Per ciascuno dei due esempi si confrontano JSON compatto e due cifre ASCII nell’ordine scaffale e scatola, in sequenza ABBA e con lo stesso limite di 16 token. Per il confronto dei tempi servono otto risposte esatte su connessioni SSE riutilizzate. Anche se tutte e quattro le coppie di cifre sono corrette, un controllo errato impedisce di dichiarare un vantaggio. La classificazione compatta può fermare una risposta già invalida. Una cifra valida richiede comunque la conferma finale. Dopo due turni GPU conclusi prima di ricevere contenuto da FLM, il profilo adattivo può evitare fino ad altre quattro chiamate entro la lunghezza minore osservata. La stima scade dopo 120 secondi. Le prove diagnostiche restano indipendenti.

## RC18 · Interpreting the new checks

In Studio select **GPU answer + CPU message selection (local)** for Qwen3 4B or Qwen4 35B with eight threads and the compatible GGML HIP plugin. This option works without a Lemonade request. The CPU classifies the question and ranks at most five earlier user turns by shared words, reading up to 320 characters each. It returns positions only. The GPU answers the full conversation once. The existing NPU options remain separate.

In the complete run, inspect `pairedFFN` under native HIP. The baseline preserves the unfused RC17 path. Two fused controls surround the candidate. The new gfx1151 decoder loads each activation once for matching gate and up blocks, retaining separate double accumulators. The trial requires observed kernel calls, identical token IDs, stable placement and controls, at least 5% faster decode on both prompts, shorter total wall time and at most 5% first-token cost. Production defaults stay unchanged.

For independent jobs, `queue` compares the same two requests per device in serial order and through one FIFO per resident backend. It records three alternating pairs. A recommendation needs identical outputs, client activity, full overlap, at least 5% gain both including and excluding serial gaps and at most 10% extra GPU request time in every pair. A queue win describes batch completion only.

With `--diagnose`, `extraction` compares short and standard requests for two fixed shelf and box records in ABBA order. Check eight strict JSON results and actual first-content time on warm SSE connections. A malformed, incorrect or cold response prevents a latency claim. `serviceCpuUs` counts host CPU microseconds for the Lemonade cgroup. Missing counters stay null. Shared service CPU, device commands and overlapping requests cannot prove the identity of the GPU or NPU client.

## RC18 · Come leggere le nuove prove

In Studio scegliere **GPU answer + CPU message selection (local)** con Qwen3 4B o Qwen4 35B, otto thread e il plugin GGML HIP compatibile. La CPU classifica la domanda e ordina per parole comuni fino a cinque messaggi precedenti dell’utente. Legge al massimo 320 caratteri per messaggio e restituisce solo le posizioni. La GPU genera una risposta sulla conversazione completa. Questa modalità non invia richieste a Lemonade. I profili NPU restano selezionabili separatamente.

Nel test completo, cercare `pairedFFN` nella prova Native HIP. Il riferimento iniziale conserva il percorso RC17 senza fusione. Il candidato è compreso fra due controlli con fusione. Su gfx1151 le proiezioni gate e up compatibili condividono la lettura delle attivazioni con accumulatori separati in doppia precisione. Servono esecuzione osservata, stessi identificativi dei token, posizionamento e controlli stabili, decodifica più veloce di almeno il 5% su entrambe le domande, tempo totale inferiore e aumento massimo del 5% sul primo token. I profili predefiniti restano invariati.

Per i lavori indipendenti, `queue` confronta due richieste per dispositivo in serie e con una coda FIFO per ciascun motore residente. Le tre coppie alternano l’ordine. Per raccomandare lo scheduler occorrono risultati identici, attività dei client, sovrapposizione di tutte le richieste, guadagno minimo del 5% anche togliendo le pause seriali e costo aggiuntivo massimo del 10% sulle richieste GPU in ogni coppia. Il risultato riguarda il completamento del gruppo.

Con `--diagnose`, `extraction` confronta istruzioni brevi e standard per estrarre scaffale e scatola da due esempi fissi in ordine ABBA. Controllare le otto risposte JSON e il tempo al primo contenuto su connessioni SSE riutilizzate. Una risposta errata, malformata o a freddo impedisce di concludere che la latenza sia migliorata. `serviceCpuUs` misura microsecondi di CPU del cgroup Lemonade. I valori assenti rimangono nulli. Il tempo CPU del servizio, i comandi globali e la sovrapposizione delle richieste non identificano il singolo client GPU o NPU.

## Diagnosi HIP in Proxmox LXC su Strix Halo

La presenza di /dev/kfd indica che il nodo è visibile. Per HIP servono anche accesso in lettura e scrittura e un render node della GPU AMD. Con permessi 0660 il gruppo visualizzato nel CT può avere un nome diverso da quello dello stesso GID sull’host. Verifica prima di cambiare la configurazione.

Nel CT Rocky, come root, esegui

```bash
id stratostudio
ls -ln /dev/kfd /dev/dri/renderD*
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
pid=$(systemctl show -p MainPID --value stratotensor-studio)
grep -E '^(Uid|Gid|Groups):' "/proc/$pid/status"
```

La diagnostica prova ad aprire i nodi in lettura e scrittura. ENOENT indica un percorso mancante. Per EACCES verifica GID numerici, gruppi e ACL. Per EPERM controlla anche le regole dei dispositivi del CT e le restrizioni del servizio. Se entrambi i nodi sono accessibili, verifica rocminfo come stratostudio, hipcc e ROCM_PATH, poi il log del test delle proiezioni. Auto può scegliere la CPU anche quando HIP supera le verifiche.

In un CT condiviso usa il gruppo render per i servizi autorizzati. L’RPM verifica l’appartenenza di stratostudio e segnala eventuali GID diversi al momento dell’installazione o aggiornamento. Non modifica gruppi o permessi. Se un GID appare come systemd-coredump, correggi la mappatura invece di concedere accesso al gruppo di sistema. Nel CT puoi usare questi comandi dopo aver controllato gli account.

```bash
getent group render || groupadd -r render
usermod -aG render stratostudio
# Solo se Ollama usa questo account e deve accedere alla GPU
usermod -aG render ollama
getent group render
```

Usa il GID numerico di render nel CT. Un processo MTA eseguito come root richiede comunque che il dispositivo sia autorizzato nel container e visibile nel suo servizio. Controlla separatamente l’utente degli eventuali worker audio. Per un CT dedicato puoi mantenere il gruppo primario stratostudio sui device. Riavvia i servizi interessati per applicare le nuove appartenenze.

Sull’host verifica il PCI ID AMD e la configurazione del CT. In questo esempio 123, 995 e renderD128 sono segnaposto. Usa gli slot dei due dispositivi se esistono già oppure slot liberi. Conserva le altre opzioni e non duplicare eventuali bind mount manuali. Pianifica un fermo del CT per applicare le modifiche.

```bash
CT=123
GID_CT=995
pct config "$CT"
ls -l /dev/dri/by-path/*-render
for node in /sys/class/drm/renderD*; do echo "$node $(cat "$node/device/vendor")"; done
# AMD vendor 0x1002. Only after checking the paths, slots and GID
pct set "$CT" --dev0 "path=/dev/kfd,gid=$GID_CT,mode=0660" \
              --dev1 "path=/dev/dri/renderD128,gid=$GID_CT,mode=0660"
```

Dopo l’arresto e il nuovo avvio del CT ripeti la diagnostica e verifica `journalctl -u stratotensor-studio -b`. Il dispositivo /dev/accel/accel0 per XDNA richiede una configurazione separata e l’accesso per l’utente che esegue il provider. Vedi anche [configurazione LXC](../packaging/trial/LEGGIMI.md) e [dispositivi ROCm](https://rocm.docs.amd.com/en/latest/install/docker-containers.html).

## Shared accelerators and unified memory

Run `stratotensor-studio --detect` as the service account. In **Models → Server models**, refresh the catalog to sample AMD VRAM, GTT and utilization. The display also reports each active native GPU worker's free memory at load time and actual budget. The driver reports card-wide usage, including kernel and display allocations. Where DRM fdinfo supplies the PCI ID, client ID and memory counters, Studio deducts its native workers once per DRM client. Treat the remainder as an estimate. A question mark means the counter could not be established. No process names, unrelated file descriptors or individual users' usage are exposed. Never add VRAM and GTT to estimate free RAM on a unified-memory machine.

For the RPM, edit `/etc/sysconfig/stratotensor-studio` and restart the service. Existing customized files are preserved on upgrade. The following defaults apply even when the new keys are missing.

```ini
STRATO_GPU_RESERVE_MIB=256
STRATO_GPU_MAX_MIB=0
```

- Reserve accepts 0–1048576 MiB. In Settings → Server · GPU memory the administrator can set 0 for automatic sizing or a per-worker limit in MiB up to 1048576. A positive operator cap also applies. Studio saves the setting on the server and unloads the secondary GPU worker. Restart to resize the startup worker. Choose the reserve to cover additional demand expected from other applications. Their current usage is already reflected in free memory. For example, 3072 MiB free with a 2304 MiB reserve and a 1024 MiB cap yields 768 MiB for a new worker. A reserve above the free memory reported by HIP will prevent loading even on a large UMA system.
- Before projection tests and each native GPU load, Studio asks the selected HIP or CUDA device for free bytes. For shared memory (gfx1151, gfx1103, GB10) it takes the lowest available value among the driver, MemAvailable and visible cgroup v2 headroom. Dedicated GPUs use driver-reported free VRAM. It subtracts the reserve once and applies the cap. A Qwen4 load also leaves 4096 MiB for scratch space and checks the combined GGUF payload. The llama.cpp and direct checks are admission estimates. These do not enforce a hard limit on total backend allocations. The GPU context rechecks the reserve at allocation. The policy constrains weights and workspace. It cannot reserve physical pages for other programs, limit other services, evict existing weights or prevent competing allocations after the check. The CPU digit16 preflight also leaves this reserve above its 6 GiB minimum.
- With `STRATO_BACKEND=auto`, the startup comparison still checks token parity and requires a 5% latency advantage. With an accelerator candidate and no explicit thread override, normal Auto startup compares the initial CPU count and distinct counts from 4, 8, 12, 16 and 32 bounded by the service quota. The default model uses **Auto · startup winner**. If HIP wins, contention checks remain active. Between requests, at least 90% busy on a single measurable AMD GPU or host headroom at or below the reserve switches the next request to CPU for 15 seconds. At expiry, 70% or higher busy extends the cooldown by five seconds. Below 512 MiB available a new fallback worker is refused. No mid-generation migration occurs. Explicit devices and benchmarks stay pinned. Other models, external providers and the NPU have no automatic migration.
- Compare device selection and response times with and without a concurrent audio or inference workload. Record free bytes, budgets, GPU projection counts and differences in end-to-end latency. Validate the policy on the actual host before increasing the cap.

[Linux AMDGPU accounting](https://docs.kernel.org/gpu/amdgpu/driver-misc.html) · [ROCm container devices](https://rocm.docs.amd.com/en/latest/install/docker-containers.html)

## Studio model administration and performance

In Models → Server models, an administrator can use Delete from server after confirmation. The operation removes the shared local copy for everyone, closes its resident worker and preserves chat history. Startup weights and remote providers are protected. A stopped transfer can be resumed or discarded with Delete partial download. Active transfers are protected. Reload the catalog in other sessions.

Qwen3-4B-Q4_K_M offers llama.cpp CPU and experimental native CPU and qualified hybrid accelerators in Chat options and Benchmarks. Native uses 2048 context tokens, a private verified snapshot and a packed export. Allow around 5 GB of temporary space in addition to the download and enough memory for 2,491,323,904 weight bytes, 603,979,776 KV bytes and working buffers. Other imports keep their previous limits. The native timer covers prefill and generation while the bundled provider includes a local API call. Do not rank different timing scopes.

In Benchmarks select a loaded Lemonade model reporting exactly lemonade:npu as comparison target. An administrator sees Run CPU + GPU + NPU when a qualified GPU is available. The test reuses the default CPU and GPU workers for identical fixed requests and sends a third fixed request to Lemonade. It verifies native output IDs, GPU projection counts and the provider placement before and after the call. Overlap measures wall time shared by three requests including transport. The result gives request throughput and each stream's token rate. It does not measure chip occupancy or partition one model among three devices.


## Studio early.12 execution paths (baseline)

- The [Rocky 10 Studio RPM](../rpm/README.md) includes an on-demand CPU provider for the curated Qwen2.5, Qwen3 and Qwen4 text entries. The large models use pinned files in private service storage, verified on load. See the [catalog](../tools/qwen_catalog.py) for every digest. The execution backend is llama.cpp-cpu. It uses a private socket, one slot and the requested CPU thread count for both prompt and generation. Its reported throughput includes the local API round trip after worker startup. No NPU or GPU execution is attributed to these entries.

- CPU thread selection follows the service's logical CPUs, affinity and cgroup v2 quota. The default remains at most two.
- The native hybrid worker can offload projections to HIP on gfx1151 or gfx1103 on Linux x86_64, or CUDA on GB10 sm_121 on Linux ARM64. The Studio RPM targets x86_64. Use the ARM64 trial for GB10. Auto checks up to eight candidates on the default weights. Startup compares generated IDs against CPU across three inputs and tests projection formats. Each native GPU benchmark also requires positive GPU projection counts for the selected model. A different model may exceed the dynamically selected device budget or fail to load. The startup comparison does not certify other weights.
- The optional [Lemonade API](https://lemonade-server.ai/docs/api/lemonade/) adapter accepts already loaded LLMs. It checks the reported device before and after the call. A hybrid label remains hybrid. This path does not implement native XDNA dispatch or measure hardware counters. The generic local OpenAI-compatible adapter makes no device claim.
- Native timing covers prefill and generation. Provider timing includes the local chat completion round trip but excludes the two inventory checks. A provider can include queueing or model startup. Compare like for like and keep the raw counts. The same text can produce different tokens across tokenizers.
- Follow the [operator guide](../rpm/README.md) for deployment and [repeated runs](examples/benchmark-studio.py). Physical device results remain pending. The roadmap below describes additional work.

## Priority
- P0: AMD XDNA2 (Strix Halo, Ryzen AI): XRT/amdxdna, evaluate FastFlowLM developer kit and ONNX Runtime. Verify every component, firmware, converter and binary separately. XDNA1 is a separate capability target.
- P1: Intel AI Boost NPU (OpenVINO), Apple Neural Engine (system Core ML/Core AI), Qualcomm Hexagon (QNN/LiteRT), MediaTek and other mobile NPUs (LiteRT vendor delegates). Optional platform dependencies only after license review.
- P1: Raspberry Pi 5/CM5 VideoCore Vulkan, ARM NEON; evaluate Rockchip RK3588 Rocket kernel/Mesa Teflon open stack for edge inference. No assumed LLM support.
- Conditional: Hailo-10H and Hailo-8/8L (HailoRT MIT components); Hailo-10H firmware license explicitly restricts public benchmarks and competing development. Block integration and public benchmarking unless written permission or compatible terms are established. Coral Edge TPU: integer-quantized supported graphs only; audit compiler/runtime terms.
- P2 research: Tenstorrent TT-Metalium/TT-NN; Intel Gaudi, Google TPU via OpenXLA/PJRT, FPGA/AMD XRT, NXP Ethos-U and other accelerators only after demand, SDK and license evaluation.

## Runtime design
Provide versioned accelerator ABI; enumerate devices, supported operations/dtypes/shapes, memory domains, graph compilation and execution, asynchronous events, cancellation, memory transfer cost and telemetry. Support whole-model and graph-partition backends without silent CPU fallback. Schedule by measured latency, throughput, memory pressure, power, thermal limits and transfer cost; never compare TOPS across precisions as a performance metric. CPU fallback must be explicit, observable, and policy-controlled. NPU inference is not assumed to support training, arbitrary kernels or KV cache reuse.

Strix Halo experiments: GPU-only vs NPU-only vs concurrent GPU generation and NPU embeddings/reranking; optional draft/verification split with exact sampling validation; compare TTFT, p95, tokens/s, memory and energy. Account for shared memory/power contention. Device-specific RAG quality and training gates. Docker/LXC access least privilege, no privileged default, verify kernel driver and device node availability.

## License gate
First-party code EUPL-1.2. Audit pinned versions and transitive dependencies, firmware, drivers, compiler, conversion tools, model files, redistribution and publication/benchmark restrictions. Proprietary mandatory dependencies are not permitted in the fully open distribution. Optional platform interfaces require separate approval and no unreviewed binaries. Do not treat a permissive wrapper license as clearance of the complete stack.

## Sources
- https://ryzenai.docs.amd.com/en/latest/linux.html
- https://github.com/ROCm/FastFlowLM
- https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html
- https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html
- https://developers.google.com/edge/litert/next/npu
- https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html
- https://github.com/hailo-ai/hailort
- https://github.com/hailo-ai/hailort-drivers/blob/master/Hailo10H%20FW%20License
- https://docs.kernel.org/next/accel/rocket/index.html
- https://github.com/tenstorrent/tt-metal
- https://www.coral.withgoogle.com/docs/edgetpu/models-intro

## Engineering decision · native plugins and serving overhead

Keep the compatibility worker while qualifying a native implementation. A Studio benchmark of Qwen through the bundled worker measures llama.cpp and the local API. It does not measure a StratoTensor Qwen decoder. The protocol is separate from the kernels.

| Candidate | Potential benefit | Required measurement |
| --- | --- | --- |
| Native Qwen plugin using StratoTensor CPU and GPU kernels | Reuse resident weights and KV state, stream tokens directly, expose native cancellation and counters | Match tokenization, chat template, context, position encoding, attention and expert routing first. Compare output correctness, prefill, time to first token, decode, peak memory and cancellation latency. |
| Direct plugin using the upstream inference library | Avoid the socket and JSON boundary, retain model compatibility | Hold engine revision and quantization fixed, compare with the current isolated worker, account for loss of process isolation. |
| Device plugin alongside Lemonade | Select a supported compiled graph, track device memory and refuse unreported fallback | Compare end-to-end runs on the target device, verify actual execution with independent driver counters and track transfers and energy. Keep driver, firmware and model license checks separate. |

For a single interactive client, measure warm latency before replacing a process boundary. For concurrent clients, separately measure aggregate tokens/s, queue time and tail latency under the same arrival pattern. Single-request figures cannot establish a vLLM throughput advantage. A device plugin still needs a compatible runtime, drivers and kernels. Reimplementing service management alone provides no evidence of faster inference.

## Qwen3 4B CPU experiment

The Device selector offers **llama.cpp CPU** (default), **StratoTensor CPU · block** and **StratoTensor CPU · digit16** for Qwen3-4B-Q4_K_M. Both StratoTensor paths are experimental. Digit16 builds a second layout of the quantized weights, reuses prepared input across compatible matrices and batches up to eight prefill positions on eligible SIMD hardware. Budget an additional 3,237,806,080 bytes (3.02 GiB) for the panel on this checkpoint. The loader caps extra panels at 4 GiB. Below 6 GiB plus the configured reserve in available system memory or visible cgroup v2 headroom, the fast option rejects startup. This check cannot reserve memory or guarantee success. Include the OS, other workers, shared GPU allocations and temporary files when sizing the CT.

[Four-thread Rocky 10 comparison](https://github.com/desalvo/stratotensor/actions/runs/50439686394) on the same host and pinned GGUF. One warm-up followed by three measurements per path, 31 input and 32 generated tokens per call. Provider paths ran first, then native workers. All figures exclude model load and compilation.

| Execution path | Median tokens/s | Timing scope |
| --- | ---: | --- |
| Native block | 1.210 | Resident prefill and generation |
| Native digit16 | 7.355 | Resident prefill and generation |
| Studio early.13 bundled llama.cpp | 7.015 | Local API |
| Standalone llama.cpp | 6.925 | Local API |
| Ollama | 7.820 | Local API |

The two native paths at 3c2bbfb returned identical token IDs for this prompt. Digit16 improved native throughput by 6.08×. Native context capacity was 512 versus 4096 for the providers. Template, cache and timing differences preclude a direct engine speed claim. See the run artifact for measurements and IDs. Repeat quality, memory and latency tests on the deployment hardware.

## Studio early.21 · Strix Halo

In Hardware the live GPU busy percentage, VRAM and GTT are device-wide. DRM engine time is attributed to the sampled worker and can exceed 100% across engines. A sysfs entry can exist without a matching device node in LXC. If accel0 is missing, check /dev/accel/accel0 inside the container under the service identity. Do not interpret an unavailable counter as zero or infer NPU execution from detection. The native decoder has no XDNA dispatcher. NPU work requires a compatible provider. Device samples may miss a subsecond generation.

The native HIP and CUDA paths group Q/K/V and gate/up projections when tensors share a device and fit the output workspace. They share an activation upload, launch and blocking download. Intermediate prompt positions skip the vocabulary projection. Benchmarks report logical GPU projections and completed kernel launches separately. The experimental pinned Qwen3-4B-Q4_K_M path keeps an untied input embedding and overflow matrices on CPU. Existing reserve and per-worker limits still apply. The selected processor for each matrix remains fixed during a request. Transfers and serial CPU fallback can dominate. Other bundled Qwen entries still use CPU unless served through a separately configured provider.

In Benchmarks use Compare native CPU and GPU. Select CPU and its thread count first. Each profile gets one warmup and three measured runs. Only identical prompt and output token IDs qualify. Use New chat with fastest profile to pin the lowest median time for that chat. Startup Auto uses the default model and a separate three-prompt panel. Neither test predicts the best backend for every workload. The first-token and decode-only rates exclude model loading, tokenization and HTTP. Confirm acceleration on the target device.

## Tiled HIP and CUDA prefill / Prefill a blocchi

Prompt projections now share a launch and two transfers across up to 16 positions. Attention consumes KV entries in causal order. Decode still moves activations across the device boundary for each projection group. On a fully resident 30-layer SmolLM2 with 28 prompt and 9 generated tokens, the expected launch count is 4 × 30 × (2 + 8) + 9 = 1,209, down from 4,329. This is a count prediction. Record physical TTFT, decode and token parity independently.

In Settings → Server · GPU memory il limite per worker vale per tutti i modelli. Zero usa la memoria libera unificata o la VRAM libera dopo la riserva. Per le GPU integrate si tiene conto dei limiti del container e del sistema. Un valore positivo di STRATO_GPU_MAX_MIB nel file di servizio resta un limite superiore. Per applicare la modifica anche al worker iniziale riavviare il servizio. Per Qwen4 il controllo sul totale dei file GGUF lascia altri 4096 MiB di margine. Verificare in Models la memoria assegnata. Compare usa digit16 per Qwen salvo selezione esplicita di native:cpu. Dopo il riscaldamento confronta le mediane di tre prove con sequenze identiche.

Check STRATO_GPU_MAX_MIB when upgrading. A positive value constrains the administrator setting. The race uses digit16 for Qwen unless the block CPU is explicitly selected. It requires identical token sequences after warm-up and takes three timed samples.

## Qwen3 4B Q4_K_M · early.24 field baseline

The operator measured 31 input and 32 generated tokens on gfx1151. HIP used 2375.2 MiB of packed weights, 15656 GPU projections and 4784 launches. TTFT was 4867.0 ms and decode ran at 5.23 tokens/s, for 10.791 s total. CPU digit16 on eight threads took 363.1 ms to first token, decoded at 20.90 tokens/s and finished in 1.846 s. Sequence parity was not independently verified.

The new kernel processes a 31-token prompt in four row passes per layer projection. Launch count can remain 4784. Host timings include synchronization and exclude initial model load. Repeat on identical profiles and compare matching token sequences before claiming a speedup.

Il nuovo kernel riusa ogni peso per un massimo di otto posizioni. Per il prompt da 31 token i passaggi sulle righe per ogni proiezione del livello scendono da 31 a quattro. I lanci possono restare 4784. I tempi di caricamento delle attivazioni e di calcolo con ritorno dei risultati includono le sincronizzazioni osservate dalla CPU. Il caricamento iniziale dei pesi è escluso.

## Wave32 and mapped results

For Q4_K and Q6_K the worker alternates 128-thread and 32-lane row reductions for eight real calls per shape. It discards the first pair and retains the wave variant if its median is more than 3% faster. The wave32 counter includes trials. On gfx1151, mapped output up to 16 MiB allows the host to read results after synchronization. Launch + sync includes queueing and execution. Host copy measures staging after synchronization. If mapping fails, kernel + readback includes the blocking transfer.

Restart with STRATO_GPU_WAVE32=0 to disable trials or STRATO_HIP_MAPPED_OUTPUT=0 to force device copies. Compare warm runs with identical inputs.

## Wave32 e risultati mappati

Per Q4_K e Q6_K il processo alterna riduzioni a 128 e 32 thread per riga nelle prime otto chiamate per configurazione. Scarta la prima coppia e conserva la variante a 32 thread se il tempo mediano diminuisce di oltre il 3%. Il contatore wave32 include le prove. Su gfx1151 la memoria mappata fino a 16 MiB permette alla CPU di leggere i risultati dopo la sincronizzazione. Launch + sync comprende attesa in coda ed esecuzione. Host copy misura la copia successiva. Se la mappatura fallisce, kernel + readback include il trasferimento bloccante.

Riavviare con STRATO_GPU_WAVE32=0 per disattivare le prove o STRATO_HIP_MAPPED_OUTPUT=0 per forzare la copia dal dispositivo. Confrontare prove a caldo con gli stessi dati.

## EL10 gfx1151 · early.29–31

The EL10 Studio server RPM includes gfx1151 executables for the native decoder, projection check and llama.cpp b13414. Install compatible ROCm 7.2 runtime libraries including hipBLAS and rocBLAS and allow the service account to access KFD and the render node. No local compilation is needed for this target. With Auto or HIP enabled and gfx1151 qualified, select llama.cpp HIP under Generation speed or compare on the same GGUF. All layers and a positive ROCm model buffer must be reported. CPU-only hosts can install the same RPM without ROCm. With 9 to 16 positions a third candidate processes the full tile per row, requiring twelve calls for selection. Packed scale conversion uses native binary16.

L’RPM del server Studio EL10 include gli eseguibili gfx1151 per decoder nativo, verifica delle proiezioni e llama.cpp b13414. Servono le librerie runtime ROCm 7.2 compatibili, incluse hipBLAS e rocBLAS, e i permessi del servizio su KFD e sul nodo di rendering. Su questo dispositivo non occorre compilare localmente. Con Auto o HIP attivo e gfx1151 qualificato selezionare llama.cpp HIP in Generation speed o confrontare sullo stesso GGUF. Il server verifica tutti i layer e un buffer ROCm positivo. Lo stesso RPM si installa anche su sistemi con sola CPU senza ROCm. Da 9 a 16 posizioni si prova una terza variante che elabora tutte le posizioni per riga. Servono dodici chiamate per la selezione. Le scale sono convertite con binary16 nativo.

## GPU plugin packages

EL10 x86_64 utilizza plugin GPU distinti per il motore nativo e llama.cpp. Scegliere hip per AMD gfx1151 o gfx1103 e cuda per NVIDIA con capacità di calcolo 8.6, 8.9 o 12.0. DNF risolve le dipendenze runtime dai repository del produttore abilitati. Driver e accesso ai dispositivi rimangono a carico del sistema ospitante. Aggiornare Server models per rileggere i manifest installati. In modalità Auto i nuovi processi nativi devono superare i controlli su proiezioni e token. Riavviare il servizio dopo un aggiornamento o per sostituire il processo residente iniziale. La versione portabile GB10 resta separata.

EL10 x86_64 uses separate native and llama.cpp GPU plugins. Choose hip for AMD gfx1151 or gfx1103 and cuda for NVIDIA compute capabilities 8.6, 8.9 or 12.0. DNF resolves runtime dependencies from enabled vendor repositories. The host supplies the driver and device access. Refresh Server models to rescan installed manifests. In Auto mode new native workers must pass projection and token checks. Restart the service after an upgrade or to replace a resident startup worker. The portable GB10 build remains separate.

[Install the plugin RPMs](../rpm/README.md#gpu-plugins--el10-x86_64)

## GPU chat and NPU adapters

For supported SmolLM2 and Qwen weights, Chat and Benchmarks can reuse the same private llama.cpp b13414 GPU worker. Select llama.cpp HIP or CUDA for full layer offload. Select the experimental native worker for StratoTensor projections. Auto measures native workers only. On gfx1151, the native path can write inputs directly into a coherent mapped workspace up to 16 MiB. STRATO_HIP_MAPPED_INPUT=0 restores explicit transfers independently of output mapping. Fused FP64 accumulation retains the exact product of finite FP32 operands. Device timing and parity still require physical tests.

Per i modelli SmolLM2 e Qwen supportati, Chat e Benchmarks possono riutilizzare lo stesso processo GPU privato di llama.cpp b13414. Selezionare llama.cpp HIP o CUDA per trasferire tutti i layer oppure il motore nativo sperimentale per le proiezioni di StratoTensor. Auto misura solo i processi nativi. Su gfx1151 il motore nativo può scrivere direttamente gli ingressi nella memoria mappata coerente fino a 16 MiB. STRATO_HIP_MAPPED_INPUT=0 ripristina le copie esplicite indipendentemente dalle uscite. L’accumulo FP64 con operazione fusa conserva il prodotto esatto degli operandi FP32 finiti. Tempi ed equivalenza sul dispositivo richiedono ancora prove fisiche.

The EL10 integrated package is designed to install stratotensor-lemonade-server (Lemonade 2026.51.5, daemon and CLI) automatically with stratotensor-plugin-npu-lemonade. After the signed Early DNF build is published, upgrade stratotensor-release-early before installing the plugin. On initial installation lemond starts under its dedicated account on IPv4 loopback port 13305 without broadcasting. Restart Studio to read its packaged default endpoint; an explicit STRATO_LEMONADE_BASE in /etc/sysconfig/stratotensor-studio overrides it (empty disables the adapter). Load a supported model in Lemonade and refresh Server models. The adapter checks reported placement before and after each request; detecting an NPU alone does not prove execution. Backend engines, host drivers, firmware and model weights still require separate provisioning. Physical XDNA qualification is pending.

Il pacchetto integrato EL10 prevede l’installazione automatica di stratotensor-lemonade-server (Lemonade 2026.51.5, demone e CLI) con stratotensor-plugin-npu-lemonade. Dopo la pubblicazione firmata Early DNF, aggiornare stratotensor-release-early prima di installare il plugin. Alla prima installazione lemond viene avviato con un account dedicato, sulla sola loopback IPv4 alla porta 13305, senza broadcast. Riavviare Studio per leggere l’indirizzo predefinito; STRATO_LEMONADE_BASE in /etc/sysconfig/stratotensor-studio può sovrascriverlo (valore vuoto per disabilitare). Caricare un modello supportato in Lemonade e aggiornare Server models. L’adattatore controlla il dispositivo dichiarato prima e dopo ogni richiesta; il rilevamento della NPU non dimostra l’esecuzione. Motori backend, driver, firmware e pesi restano da predisporre separatamente. La qualifica fisica XDNA è ancora aperta.

```bash
dnf upgrade --refresh stratotensor-release-early
dnf install --refresh stratotensor-plugin-npu-lemonade
systemctl status lemond
systemctl restart stratotensor-studio
rpm -q stratotensor-lemonade-server stratotensor-plugin-npu-lemonade
```

### NPU worker protocol 1

Install root-owned, non-writable-by-group-or-others files plugin.json and worker.py in /usr/libexec/stratotensor-studio/plugins/npu-ENGINE. Use a lowercase alphanumeric engine ID starting with a letter, up to 31 characters. Reserve built-in provider names. The manifest contains {"protocol":1,"id":"npu-ENGINE"}. Set STRATO_ENGINE_BASE with the uppercased ID to a trusted local loopback URL ending in /v1 or /api/v1. The server rescans manifests on catalog refresh. Only install reviewed RPMs. Code runs with Studio service privileges.

The worker runs under isolated Python and receives one JSON object on stdin. The fields are op and base plus name, device, messages and budget for complete. Return one JSON object to stdout. For inventory map loaded model names to ENGINE:npu or the exact hybrid placement. For complete return text, native_generated_tokens, prompt_tokens, finish_reason (eos or length) and seconds. Use a failing exit status for unavailable services and uncertain placement. The server rejects changed placement. See tools/lemonade_worker.py and rpm/npu-lemonade.spec for the packaged implementation.

## StratoTensor ggml

The direct strato-ggml worker uses one GPU, 512-token prompt tiles and a 4096-token context. Its HIP and CUDA kernels reduce scores in two stages and return one token ID with first-index tie breaking. STRATO_GGML_GREEDY=verify checks each choice against the CPU. Set it to 0 for host sampling. A longer prompt can reuse matching KV entries from the same authenticated session and chat for five minutes. Benchmarks always start without a prefix. Compare installed engines ranks the median of three warm calls only when text, finish reason and token counts match. The llama.cpp reference server remains unchanged.

Il processo strato-ggml usa una GPU, blocchi di 512 token e un contesto di 4096 token. I kernel HIP e CUDA selezionano il massimo in due fasi e restituiscono un solo ID. A parità prevale il primo indice. STRATO_GGML_GREEDY=verify confronta ogni scelta con la CPU. Con 0 seleziona la CPU. Un prompt più lungo può riutilizzare la cache KV per cinque minuti nella stessa sessione autenticata e nella stessa chat. I benchmark escludono il riuso. Compare installed engines confronta la mediana di tre chiamate a caldo solo se testo, motivo di arresto e conteggi coincidono. Il server llama.cpp di riferimento resta invariato.

## Qwen CPU + GPU auto-fit

For a catalogued large Qwen GGUF, select **CPU + GPU auto-fit** in Chat or Benchmarks. This is separate from the full layer profile and native startup Auto. The server verifies all parts and asks the selected llama.cpp HIP or CUDA worker to fit layers and, for MoE, expert tensors to its device. To allow for spill, the host or cgroup must have room for the entire installed set and reserve. Available GPU memory minus the effective budget becomes the target free margin. Context stays at 4096 tokens. The worker must report positive GPU placement and model buffers within budget before accepting a request. Fitting is a loading policy, not a hard quota on driver allocations, KV cache or transient memory. Benchmark on the same weights and compare throughput and reported MiB. An assigned layer can still have experts on CPU. The default control deadline for large catalog profiles is ten minutes, including checksum verification. Explicit proxy timeouts take precedence. Check external proxy limits separately.

Per i GGUF Qwen grandi del catalogo scegliere **CPU + GPU auto-fit** in Chat o Benchmarks. Il profilo è distinto da quello con tutti gli strati su GPU e da Auto all’avvio. Il worker HIP o CUDA distribuisce strati e, per i modelli MoE, tensori degli esperti. Il sistema o il cgroup deve poter contenere tutti i file installati più la riserva. Il margine da lasciare libero sulla GPU è la differenza fra memoria disponibile e budget effettivo. Il contesto resta di 4096 token. Il caricamento richiede strati sulla GPU e buffer dei pesi entro il limite. Cache KV, allocazioni temporanee e driver possono richiedere altra memoria. Confrontare lo stesso GGUF nelle varie modalità. Alcuni esperti possono restare sulla CPU anche quando tutti gli strati risultano assegnati. Il proxy interno concede per impostazione predefinita dieci minuti ai profili grandi, inclusa la verifica dei digest. Restano validi i limiti espliciti del gestore e quelli dei proxy esterni.

[Direct ggml tests and settings · Misure e configurazione](benchmarks-gfx1151.md)

## FastFlowLM 1.0.15 in Proxmox LXC

A process opening the device and a positive XDNA2 inventory establish access and discovery. An installable backend still needs installation. [FastFlowLM 1.0.15](https://github.com/ROCm/FastFlowLM/blob/v1.0.15/src/src/main.cpp#L229-L265) checks for at least 100 MiB of locked memory or an effective increase. Generation can require much more. The new EL10 unit requests 4 GiB per process for a small first model. This sets a ceiling, with no up-front allocation. Confirm that the host can accommodate the workload. A larger model may require a different budget.

A field test with firmware 1.1.2.65 and a working accel0 still returned 8 MiB from the transient 4 GiB service below. Read effective limits inside the container as root. The shell's own limits and the configured unit value can differ from the running daemon.

Il dispositivo accessibile e XDNA2 visibile confermano il rilevamento. Lo stato installable richiede ancora l’installazione. FastFlowLM 1.0.15 verifica almeno 100 MiB di memoria bloccabile o la possibilità di alzare il limite. Per un primo modello piccolo il nuovo servizio EL10 richiede 4 GiB per processo. Controllare la memoria disponibile e il limite effettivo del demone. Un modello più grande può richiedere un limite superiore.

```bash
grep 'Max locked memory' /proc/{1,$(systemctl show -p MainPID --value lemond)}/limits
systemd-run --quiet --wait --pipe --collect -p User=lemonade -p LimitMEMLOCK=4G /usr/bin/grep 'Max locked memory' /proc/self/limits
```

If both commands still report 8388608 in both columns, schedule a clean CT shutdown and start. On the Proxmox host preserve the previous setting and use a single entry in `/etc/pve/lxc/<CTID>.conf` as shown below. This example keeps the initial 8 MiB soft limit and permits processes inside the CT to raise it to 4 GiB. Review that container-wide hard limit before use. Keep the existing device mapping and permissions. Restore the previous line or remove the new one and stop/start the CT to roll back.

Se anche l’unità temporanea restituisce 8388608 in entrambe le colonne, sull’host Proxmox conservare la configurazione precedente e impostare una sola riga nel file del CT. Il limite soft iniziale resta 8 MiB. Il limite hard consente ai processi del CT di salire fino a 4 GiB. Valutare tale effetto sull’intero CT. Conservare permessi e mappatura del dispositivo e pianificare arresto ordinato e avvio del CT. Per tornare indietro ripristinare il valore precedente e ripetere l’arresto e l’avvio.

```ini
lxc.prlimit.memlock: 8388608:4294967296
```

Repeat the transient check. Expect 4294967296 twice. Older packages can use a dedicated lemond.service drop-in with the following content. Use systemctl edit lemond and preserve other overrides. Restart lemond only when idle and recheck the running process. Remove only your added override to undo the change.

Ripetere il controllo temporaneo. Attendere 4294967296 in entrambe le colonne. Per i pacchetti precedenti usare systemctl edit lemond mantenendo le altre personalizzazioni. Riavviare lemond a servizio libero e verificare il processo effettivo. Per annullare la modifica rimuovere soltanto la propria aggiunta.

```ini
[Service]
LimitMEMLOCK=4G
```

```bash
systemctl restart lemond
grep 'Max locked memory' /proc/$(systemctl show -p MainPID --value lemond)/limits
```

In Studio open Models → Manage AMD NPU. Review the separate kernel and model terms before installing FastFlowLM or downloading weights. Load one small chat model and check for lemonade:npu. Run [the field probe](benchmarks-gfx1151.md#recurrent-follow-up-and-xdna-trials) before pairing with HIP. When /proc access is unavailable the live limit remains unknown.

In Studio aprire Models → Manage AMD NPU. Verificare le licenze separate dei kernel e dei pesi prima di installare FastFlowLM e scaricare un modello chat piccolo. Caricare un solo modello su lemonade:npu ed eseguire prima la [prova XDNA](benchmarks-gfx1151.md#recurrent-follow-up-and-xdna-trials). Se /proc non è leggibile il limite effettivo rimane sconosciuto.

### Persistent container configuration / Configurazione persistente del CT

See the [administrator guide](manuals/en/admin-guide.md#persistent-xdna2-in-a-proxmox-container) for the complete Proxmox device entry, service enablement, persistent override for older packages, cold start checks and rollback. The tested container used the following mapping. Adapt the device slot and internal group to the target.

Il [manuale amministratore](manuals/it/admin-guide.md#xdna2-in-un-ct-proxmox-persistente) riporta i passaggi per l’abilitazione dei servizi, la configurazione permanente sui pacchetti precedenti, le verifiche dopo il riavvio e il ripristino. Adattare lo slot e il GID interno al CT.

```ini
dev3: /dev/accel/accel0,uid=0,gid=105,mode=0660
lxc.prlimit.memlock: 8388608:4294967296
```

The Early.67 field check found LimitMEMLOCK=4G both in the packaged unit and in a temporary override under /run. The daemon reported 4294967296 in both columns. Leave the generic LXC service settings in place. At the next planned CT stop/start, inspect systemctl cat lemond and the live limits again before attributing the result solely to the packaged unit. [GPU admission](benchmarks-gfx1151.md#checking-moe-memory-in-a-ct) is a separate check.

Con Early.67 il limite di 4 GiB era presente sia nell’unità RPM sia nell’override temporaneo in /run. Il processo riportava 4294967296 in entrambe le colonne. Conservare le impostazioni generali LXC. Al prossimo arresto e avvio programmato del CT ricontrollare l’unità e i limiti del processo senza l’override temporaneo. Il limite non determina il budget di memoria per i pesi MoE.

### Parallel chat

Managed Studio defaults to one request at a time. With [the RPM option](../rpm/README.md#independent-gpu-and-npu-chats--chat-indipendenti-su-gpu-e-npu), two independent text chats can run together. One uses a resident Qwen3-4B or Qwen4-35B-A3B Q4_K_M worker on ggml HIP gfx1151:0 with 8 threads and 37 or 41 layers respectively. The other explicitly selects qwen3-0.6b-FLM on the local Lemonade NPU plugin. The adapter verifies placement before and after generation. The Models page shows a snapshot at refresh. A cold GPU start, CPU, other models, media, API clients outside managed Studio, benchmarks and model changes retain exclusive access.

The proxy derives an opaque conversation identifier and checks cancellation against the authenticated session. The resident service checks both profiles independently and denies a second call on the same device, conversation or request ID. Conflicts return HTTP 429 without queuing. Stop discards the cancelled reply. A provider may finish its current call before the slot is released. With one stream active the second chat can still read its default reply limit. If all four HTTP handlers are occupied the accept thread allows up to 50 ms for one to finish. Model selection, per-chat memory and provider consent are unchanged.

On [Early.67](benchmarks-gfx1151.md), the paired workload finished 36.81% sooner with the dense GPU model and 27.11% sooner with MoE. Individual NPU calls took 36.77% and 23.99% longer. These benchmark timings predate the Studio scheduler. They measure independent requests and cannot establish per-process engine overlap or speedup for a single answer.

#### RC17 · Diagnostic routing / Instradamento diagnostico

[EL10 diagnostic](../packaging/fieldkit/README.md) · [Guida EL10](../packaging/fieldkit/LEGGIMI.md) · [RC16 measurements](../benchmarks/field/strix-halo-rc16-92.json)

The RC16 field run accepted one token per early MoE probe and took 24.7% longer than the GPU controls. RC17 starts the GPU immediately. Batch groups four cumulative FLM updates for the MoE model and two for the dense model. These are stream fragments. The GPU retokenizes the text and verifies each proposed token. Prefix uses one short fragment of the current answer. Both trials use ABBA order.

Nella RC16 il modello MoE ha accettato un token per prova con anticipo, ma ha impiegato il 24,7% in più rispetto alla sola GPU. La RC17 avvia subito la GPU. Batch raggruppa quattro aggiornamenti FLM per il modello MoE e due per quello denso. Sono frammenti di testo. La GPU ripete la tokenizzazione e verifica ciascun token proposto. Prefix usa un breve prefisso della risposta in corso. Le due prove seguono l’ordine ABBA.

#### RC17 · Local parallel chat / Chat locale in parallelo

With the existing experimental flag `STRATO_XDNA_DRAFT_CHAT=1`, eight threads, matching ggml HIP and Lemonade plugins, Qwen3 4B or Qwen4 35B Q4_K_M and only qwen3-0.6b-FLM loaded locally on XDNA2, Studio offers two additional managed text profiles. Confirm each turn. The original verified stream remains available separately.

- **Adaptive incremental draft** limits FLM to 48 tokens during one GPU generation. A legacy worker retains its 16-token limit. The current worker can match a unique suffix of 3–12 tokens before any proposal. It locks that position, withholds the unstable final token and stops after rejection, loss of alignment or 12 unsuccessful polls after arrival. A stop requests a final receipt on the next delta. The native worker retokenizes successive prefixes and validates each speculative token. A rejected MoE block may still require restoring the accepted prefix. The original two-pass comparison remains a separate profile. No draft text is displayed. The resident helper checks the plugin and model on every request and can reuse a fully drained local SSE connection for up to 15 seconds. Proposals expire after five seconds or at target completion. If a proposal was supplied, a valid receipt is required before publication.
- The adaptive profile takes a GPU-only sample after an initial successful proposal. It compares elapsed time per generated token, including preflight and helper work, with that recent sample. A probe without acceptance or a saving above 2% triggers two to eight GPU-only turns. When recent first-content latency exceeds the available window, skip up to two further probes before retrying. The estimate expires after two minutes and remains local to the worker. Compare the matched controls from the kit before assuming a speedup.
- **NPU context summary** sends up to 320 characters from each of the latest six user turns to the local helper, with a 12-token limit. Studio handles intent and question 1 locally. The first turn needs no helper. Only one or two distinct earlier positions can add excerpts. Use digits, 0 for none or a validated legacy array. A fixed reason explains each rejection. No generated prose is inserted into the GPU prompt, persisted in memory or used to execute an action. Invalid or late selections leave the answer alone. On multi-turn chats a local relevance rating stays in the current view until reset. It is never transmitted.

Con l’opzione sperimentale esistente `STRATO_XDNA_DRAFT_CHAT=1`, otto thread, plugin ggml HIP e Lemonade della stessa build, Qwen3 4B o Qwen4 35B Q4_K_M e solo qwen3-0.6b-FLM attivo sulla NPU locale, Studio offre due profili aggiuntivi per la chat testuale gestita. Confermare ogni turno. Resta disponibile la modalità precedente.

- **Bozza incrementale adattiva** limita FLM a 48 token durante una sola generazione GPU. Con il motore precedente il limite resta di 16 token. Prima della prima proposta il motore può cercare una sequenza univoca degli ultimi 3–12 token. Fissa la posizione, trattiene l’ultimo token instabile e chiede conferma di arresto al primo rifiuto, alla perdita di allineamento o dopo 12 tentativi inutili dall’arrivo. Il motore ricodifica ogni prefisso e verifica i token proposti. Un rifiuto MoE può richiedere il ripristino del prefisso corretto. Il confronto a due generazioni resta un profilo separato. Il servizio residente ricontrolla plugin e modello a ogni richiesta e può riutilizzare per 15 secondi la connessione locale SSE dopo la lettura completa. Le proposte scadono dopo cinque secondi o alla fine della generazione. Se il motore ha ricevuto una proposta, occorre una ricevuta valida prima di mostrare la risposta.
- Il profilo adattivo misura un turno di sola GPU dopo una prima accettazione. Confronta il tempo per token generato, inclusi i controlli iniziali e il lavoro ausiliario, con la misura recente. Se manca un’accettazione o il risparmio non supera il 2%, usa la sola GPU per due, quattro o otto turni. Se il tempo al primo contenuto supera la finestra utile, il motore evita altre due chiamate al massimo prima di riprovare. La stima rimane nel processo residente e scade dopo due minuti. Per valutare il vantaggio usare i controlli abbinati del kit.
- **Riepilogo del contesto** usa al massimo 320 caratteri per ciascuno degli ultimi sei messaggi utente e 12 token ausiliari. Studio classifica e include la domanda corrente in locale. Il primo turno non richiede la NPU. Per i turni successivi si ammettono una o due cifre distinte, 0 per nessun messaggio oppure il precedente elenco JSON validato. Un codice fisso indica il motivo di scarto. Il browser mostra un riassunto estrattivo basato sui messaggi già visibili. Il testo generato dalla NPU non entra nella risposta, nella memoria o nelle azioni. La GPU procede anche senza una selezione valida. Nelle chat con più turni il giudizio di pertinenza resta nella pagina fino al ripristino e non viene trasmesso.

#### Chat parallele

Studio gestito ammette una richiesta alla volta per impostazione predefinita. Con [l’opzione RPM](../rpm/README.md#independent-gpu-and-npu-chats--chat-indipendenti-su-gpu-e-npu) due chat di testo indipendenti possono procedere insieme. Una usa Qwen3-4B o Qwen4-35B-A3B Q4_K_M già residente su ggml HIP gfx1151:0 con 8 thread e rispettivamente 37 o 41 layer. L’altra seleziona esplicitamente qwen3-0.6b-FLM sul plugin NPU locale. Il plugin verifica il dispositivo prima e dopo la generazione. Models mostra lo stato all’ultimo aggiornamento. Il caricamento iniziale sulla GPU, la CPU, gli altri modelli, gli allegati multimediali, le API esterne a Studio gestito, i benchmark e le modifiche ai modelli restano esclusivi.

Il proxy ricava un identificatore opaco della conversazione e verifica la sessione per ogni annullamento. Il servizio residente ricontrolla i profili. Due richieste sullo stesso dispositivo, nella stessa conversazione o con lo stesso identificativo sono incompatibili. In caso di conflitto restituisce HTTP 429 senza accodamento. Stop scarta la risposta annullata. Il provider può concludere il calcolo prima di liberare il posto. Con una chat attiva la seconda può leggere il limite di risposta. Se tutti e quattro i gestori HTTP sono occupati, il server attende al massimo 50 ms per un posto libero. Selezione del modello, memoria e consenso restano invariati.

Nelle prove su Early.67 il tempo per completare la coppia è sceso del 36,81% con il modello denso e del 27,11% con MoE. Le chiamate NPU hanno richiesto rispettivamente il 36,77% e il 23,99% in più. Sono misure di due lavori indipendenti precedenti alla modifica di Studio. Restano da verificare la sovrapposizione per processo e le prestazioni delle chat reali.

### Resume a loaded NPU model / Ripristino del modello NPU

The Early.75 NPU plugin adds a systemd drop-in for the packaged local lemond. Before a clean stop it records the ID and recipe of a single healthy NPU chat model. On the next start it waits for the daemon, checks the current local catalogue, installed backend and downloaded weights, then requests one load if the slot is free. The service account keeps the record under /var/lib/lemonade with mode 0600. It is consumed once. No prompt, output, credentials or model paths are stored. No download or backend installation is requested. Studio alone can restart while the daemon keeps its model. A deliberate unload, ambiguous inventory, missing device, unsupported model or absent state leaves the slot alone. A power cut or crash can prevent saving. The optional helper is bounded to 8 seconds at stop and 75 at startup. A failed restore does not block the daemon from running.

Il plugin RPM Early.75 salva ID e ricetta di un solo modello chat attivo esclusivamente sulla NPU prima dell’arresto ordinato di lemond, anche durante il riavvio del CT. Il file privato viene consumato al successivo avvio. Il servizio verifica il catalogo locale, i pesi già scaricati e la disponibilità della NPU. Il solo riavvio di Studio lascia attivo il modello in lemond. Dopo **Unload** lo slot resta vuoto. Il ripristino non è garantito in caso di crash o interruzione di corrente. Se il primo aggiornamento ha già riavviato il demone prima di installare il nuovo plugin, caricare il modello una volta.

Check at idle with a loaded model, then repeat after Unload. / A macchina libera provare prima con un modello caricato e poi dopo Unload.

```bash
systemctl cat lemond
systemctl restart lemond
journalctl -u lemond -b --grep='StratoTensor NPU resume' -n 6 --no-pager
python3 -IB /usr/libexec/stratotensor-studio/tools/xdna_pair.py --preflight
```

With only qwen3-0.6b-FLM loaded the expected result is catalog-ready. After Unload expect load-model. For other models check the actual placement in Models. To disable, add `Environment=STRATO_NPU_RESUME=0` under `[Service]` with `systemctl edit lemond`. / Con il solo qwen3-0.6b-FLM attendersi catalog-ready e dopo Unload load-model. Per altri modelli verificare il dispositivo in Models. Per disattivare il ripristino aggiungere `Environment=STRATO_NPU_RESUME=0` nella sezione `[Service]` con `systemctl edit lemond`.

### Verified FLM draft

This experimental profile uses **one conversation and one answer**. Enable `STRATO_XDNA_DRAFT_CHAT=1` in `/etc/sysconfig/stratotensor-studio` and restart Studio when idle. It is independent of `STRATO_PAIRED_CHAT`. Install matching Studio, ggml HIP and Lemonade NPU packages. The worker must advertise textDraft and draftProtocol 3. Restart Studio after updating all three packages. Load only qwen3-0.6b-FLM on XDNA2 through the local plugin at 127.0.0.1:13305, then refresh Models. Select Qwen3-4B-Q4_K_M or Qwen4-35B-A3B-Q4_K_M and **Chat options → Device → GPU + NPU · verify FLM draft**. Use eight threads on gfx1151:0. Qwen3 requires 37 GPU layers. Qwen4 requires 41, enough memory for full placement and a ggml HIP plugin advertising draftReplay. Rebuilding the hybrid state after a rejected token adds latency. Use a text request with 3 to 1024 output tokens. Restore normal chat by selecting ggml HIP. Remove the flag and restart to disable the profile server-wide.

The GPU keeps generating while the adapter streams FLM. A short control run can suppress the helper when its recent first content would arrive too late. Studio labels that case GPU only. It considers a matching continuation from token five on Qwen4 or token one on Qwen3. Late replies still count toward total time. The earlier blocking trial increased Qwen4 latency by 36.29% on six workloads. Keep ggml HIP for normal use pending new measurements.

Confirm each turn before sharing the conversation, including supplied sources and personal context, with both local models. Studio generates a GPU-only reference. If the helper is bypassed Studio returns that answer immediately. In automatic streaming mode an answer shorter than seven generated tokens on MoE or three on dense models skips the second pass even when the token budget is large. Timed comparisons retain both passes. Otherwise it runs the same GPU prompt with an FLM proposal. It compares all target input and output token IDs, including an end decision, the finish reason and the decoded text. It shows and saves a single verified answer. A mismatch suppresses the reply. Stop discards the result and may wait for a running model call. No prefix reuse or simultaneous second chat is allowed. The two displayed times are separate measurements. When FLM participates, total latency includes both runs. [Measure the costs](benchmarks-gfx1151.md#same-answer-draft-trial) before considering any speed claim.

#### Bozza FLM verificata

Questo profilo sperimentale usa **una conversazione e una risposta**. Impostare `STRATO_XDNA_DRAFT_CHAT=1` in `/etc/sysconfig/stratotensor-studio` e riavviare Studio a servizio libero. Funziona indipendentemente da `STRATO_PAIRED_CHAT`. Installare versioni compatibili del server e dei plugin ggml HIP e Lemonade NPU. Il motore deve dichiarare textDraft e draftProtocol 3. Riavviare Studio dopo aver aggiornato i tre pacchetti. Caricare solo qwen3-0.6b-FLM su XDNA2 tramite il plugin locale sulla porta 13305. Aggiornare Models, scegliere Qwen3-4B-Q4_K_M oppure Qwen4-35B-A3B-Q4_K_M e **Chat options → Device → GPU + NPU · verify FLM draft**. Servono otto thread su gfx1151:0 e tutti i layer sulla GPU, 37 per Qwen3 o 41 per Qwen4. Il plugin ggml HIP deve dichiarare draftReplay per Qwen4. La ricostruzione dello stato ibrido dopo un rifiuto aumenta la latenza. Usare testo con limite da 3 a 1024 token. Per tornare alla modalità normale scegliere ggml HIP. Per disattivarla sul server togliere la variabile e riavviare.

In modalità streaming automatica, una risposta GPU con meno di sette token generati su MoE o tre su un modello denso evita la seconda esecuzione anche se il limite richiesto è alto. Nei confronti cronometrati restano entrambe le esecuzioni.

La GPU continua a generare durante lo streaming FLM. Se il tempo al primo contenuto della prova precedente supera la durata del controllo, Studio può evitare FLM e indicare GPU only. Valuta il prefisso dal quinto token per Qwen4 e dal primo per Qwen3. Il tempo totale include le risposte tardive. Nella precedente prova con attesa la latenza su Qwen4 è aumentata del 36,29% su sei casi. Per l’uso ordinario mantenere ggml HIP in attesa di nuove misure.

A ogni turno occorre confermare l’invio della conversazione, delle fonti e della memoria inclusa ai due modelli locali. Studio genera un riferimento sulla GPU. Se salta FLM restituisce subito quella risposta. Altrimenti ripete la richiesta sulla GPU con la bozza FLM. Confronta gli ID di ingresso e uscita del modello principale, compresa l’eventuale decisione di fine, il motivo di arresto e il testo. Mostra e salva una sola risposta verificata. In caso di discordanza scarta il risultato. Stop può attendere il completamento del calcolo in corso. Il profilo esclude il riuso della cache tra turni e la seconda chat parallela. Quando partecipa FLM la latenza totale include le due prove.

#### Early.81 · Optional local assistance / Assistenza locale facoltativa

After two trials with no accepted token or elapsed time at least as long as the GPU control, the resident streaming profile skips four eligible calls or retries after 60 seconds, whichever comes first. The timer for a late first chunk is separate. Only counters and timings persist. Benchmarks retain both runs. The [field suite](benchmarks-gfx1151.md#early81-field-suite) includes a separate CLI experiment for RAG. With the same local setup and user confirmation to share the input with both models, supply only excerpts you are allowed to use.

Dopo due tentativi senza token accettati o con tempo almeno pari al controllo GPU, lo streaming salta fino a quattro richieste utili per un massimo di 60 secondi. Il controllo del ritardo iniziale è separato. Restano solo tempi e contatori. Nei benchmark si eseguono entrambe le prove. La modalità RAG è separata e disponibile da riga di comando. Con la stessa configurazione locale, usare soltanto estratti autorizzati e con il consenso all'invio a entrambi i modelli.

```bash
draft=/usr/libexec/stratotensor-studio/tools/xdna_draft.py
runuser -u stratostudio -- python3 -IB "$draft" --assist-moe <<'JSON'
{"question":"When does the north site open?","excerpts":["North site opens at 09:00.","South site opens at 11:00."]}
JSON
```

The question is limited to 2048 UTF-8 bytes and each of 1–8 excerpts to 1024 bytes. The JSON input limit is 16384 bytes. FLM ranks numbered excerpts and selects a fixed intent while HIP extracts search terms. Early.82 prefers supplied source IDs explicitly cited in the question. For facts without an explicit citation it keeps one top lexical match. Comparisons and summaries can use up to three sources. The final GPU prompt includes up to three original excerpts. Inference failure or an invalid ranking after successful preflight falls back to local ranking. The explicit command writes the answer to stdout and metrics to stderr. It cannot open a URL, read a collection or invoke a tool. Check citations before relying on them.

La domanda può occupare 2048 byte UTF-8, gli estratti da uno a otto fino a 1024 byte ciascuno, il JSON fino a 16384 byte. FLM classifica la domanda e ordina gli estratti numerati mentre HIP estrae termini di ricerca. Early.82 privilegia gli ID citati nella domanda. Per i fatti senza una citazione usa un solo estratto con il miglior punteggio lessicale. Confronti e sintesi possono usare fino a tre fonti. Dopo il controllo iniziale, in caso di errore NPU o selezione non valida subentra la selezione locale. Il comando scrive la risposta su stdout e le metriche su stderr. Non accede a URL, raccolte o strumenti. Verificare le citazioni.

### Targeted checks after Early.84 / Prove mirate dopo Early.84

Use the installed draft script as the Studio service account. The same model and placement checks apply. No new full recovery run is required for unchanged components.

- `--check-assist` still requests an NPU ranking and reports malformed selections. `--check-source` exercises the same public question with direct selection. In `--assist-moe`, a single unreferenced excerpt or one explicit source instruction such as “Use only [2].” on a fact question can skip both ranking and keyword planning. Check `rankingStatus=not-requested`, `rankingValid=null`, the chosen source and the four public checks separately.
- `--bench-moe --adaptive-realign` keeps both target passes, including bypass rows. It applies the stream cooldown and skips a retry if the first FLM response time exhausts the estimated remaining poll window. The estimate uses the time since poll five, subtracts drain time and respects the last useful poll and token limit. Inspect `lateRetriesSkipped`, `helperCalls`, `bypassed` and parity. `--realign` remains the unrestricted control. Neither mode changes default chat routing.

Usare lo script installato con l’account del servizio Studio e gli stessi modelli. Per la prova con fonte esplicita, confrontare `--check-source` con `--check-assist`. Con una sola fonte o un’istruzione univoca come “Usa solo [2].” per una domanda fattuale, `--assist-moe` può evitare sia la classificazione NPU sia la preparazione delle parole chiave. Una selezione non richiesta ha validità nulla. Controllare separatamente i quattro risultati. Con `--bench-moe --adaptive-realign` si misurano entrambe le generazioni GPU anche se il supporto NPU viene saltato. Il tempo previsto dipende dalle interrogazioni effettive e dalla chiusura della richiesta precedente. Confrontare i rilanci evitati, le chiamate, i casi esclusi e la parità con il controllo `--realign`. La chat standard mantiene lo stesso motore.
