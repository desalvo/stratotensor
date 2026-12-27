# Large local GGUF sets · 0.1.0

## English

Studio with the bundled llama.cpp worker can use a private, operator-provisioned model set in chat and benchmarks. This path supports CPU, full GPU or CPU + GPU auto-fit when a matching plugin is installed. It can plan a 70B dense or 120B sparse workload using actual quantized files. Check each checkpoint's license, chat template, tensor format and compatibility with the installed backend. A successful plan alone says nothing about answer quality or generation speed.

### Inspect a set offline

Run this read-only command from the source checkout. Pass all shards in order. A single-file model takes one path.

```sh
python3 -IB tools/qwen_catalog.py /trusted/model-00001-of-00002.gguf /trusted/model-00002-of-00002.gguf
```

The command reads GGUF v3 little-endian metadata and file extents. It skips tokenizer arrays in place, checks split numbers and totals, and reports the F16 KV estimate for a 4096-token context. It does not hash the files, allocate tensors, contact a network service or start a model. The supported metadata layouts are `llama`, `qwen2`, `qwen3`, `qwen3moe` and `gpt-oss` with fixed key and value widths. The actual loader must also accept the model. The existing pinned Qwen4 recurrent profile retains its own admission policy.

### Enable in a trusted installation

1. Obtain trusted GGUF files and their independently verified SHA-256 digests. Place them in a dedicated directory `weights-Local-dense-70B` inside the private Studio state directory. On the packaged Linux service the state directory is `/var/lib/stratotensor-studio/.stratotensor-trial`. Keep the files read-only, with no symlinks or untrusted writers. Leave them unchanged while the worker is in use.
2. Prepare a UTF-8 JSON object at an absolute path. Its keys are model identifiers prefixed with `Local-`. Each value is an ordered array of objects with exactly three fields. Use `file` for the GGUF basename, `bytes` for the exact positive integer file length and `sha256` for the verified lowercase hexadecimal digest. For multiple parts use the same basename prefix and five-digit indices as above. The manifest is limited to 256 KiB, 16 models, 64 parts per model and 256 GiB per set. Root or the service account must own the manifest. Group and other users must have no write permission.
3. Set `STRATO_LOCAL_GGUF_CATALOG` to the absolute manifest path in the service environment before starting the process. This opt-in defaults to off. A malformed manifest prevents startup. After a controlled restart, refresh **Server models**. An installed entry reports the presence of the files. Studio verifies every digest again before starting a new model worker.
4. Choose CPU, HIP, CUDA or auto-fit. The server verifies GPU placement for an accelerator request. Operators manage files outside the UI. Model download and removal APIs reject these IDs. Portable installations without bundled llama.cpp omit the local entries. The existing vendor download catalog and the native, direct ggml and XDNA draft permissions are independent.

### Memory and testing

Charge the sizes of all files, including inactive experts and mixed quantizations. The KV estimate in bytes is `4096 × sum of KV heads across layers × (key width + value width) × 2`. This is a conservative full-window bound for sliding attention. Add the configured reserve and allow 1024 MiB of workspace for dense models or 4096 MiB for MoE. These are admission estimates. Real backend allocations can differ. The same attention planning is used for bundled dense Qwen sets from 8 GiB. CPU and auto-fit require host headroom for the full files and reserve. On shared memory the GPU budget uses the lowest reported headroom across the driver, host and visible cgroup v2 limits, including `memory.high`. A separate configured GPU ceiling still applies. Offloading to CPU cannot expand a shared memory pool.

`python3 -IB tests/test_large_models.py` exercises projected payloads of 42,000 and 70,000 MiB, small split GGUF fixtures, actual pin checks, a simulated server and GPU placement records. The projection deliberately crosses the 64,000 MiB host boundary. It does not qualify a real 70B or 120B model or a physical accelerator.

## Italiano

Con il worker llama.cpp incluso, Studio può usare in chat e nei benchmark modelli GGUF predisposti dall’operatore. Sono disponibili CPU, GPU completa e ripartizione automatica CPU + GPU con il plugin corrispondente. Il piano usa le dimensioni effettive dei file quantizzati, anche per modelli densi da 70B o sparsi da 120B. Verificare licenza, modello di conversazione, formato dei tensori e compatibilità del backend per ogni checkpoint.

### Verifica e configurazione

1. Dal repository eseguire il comando riportato sopra passando tutti i file in ordine. Per un file singolo indicare un solo percorso. Il comando legge metadati GGUF v3 little-endian e dimensioni, controlla gli indici e i totali delle parti e stima la cache KV F16 per 4096 token. Non calcola le impronte e non carica il modello. Riconosce geometrie con larghezze di chiavi e valori costanti per `llama`, `qwen2`, `qwen3`, `qwen3moe` e `gpt-oss`. Rimane necessario il supporto effettivo del backend. Il profilo ricorrente Qwen4 già presente mantiene le sue regole.
2. Usare file affidabili con impronte SHA-256 verificate da una fonte indipendente. Per l’identificativo `Local-dense-70B` predisporre `weights-Local-dense-70B` nella directory privata di Studio, che nel servizio Linux è `/var/lib/stratotensor-studio/.stratotensor-trial`. Usare file in sola lettura, senza collegamenti simbolici o accessi in scrittura non autorizzati. Lasciarli invariati finché il worker è attivo.
3. Preparare un oggetto JSON UTF-8 con identificativi che iniziano per `Local-`. Associare a ogni identificativo un elenco ordinato di oggetti con i soli campi `file` (nome senza directory), `bytes` (numero intero esatto) e `sha256` (impronta esadecimale minuscola verificata). Le parti devono avere un prefisso comune e indici a cinque cifre. Il limite è 256 KiB per il manifest, 16 modelli, 64 parti e 256 GiB per modello. Il manifest deve appartenere a root o all’account del servizio, senza permessi di scrittura per gruppo e altri utenti.
4. Impostare `STRATO_LOCAL_GGUF_CATALOG` al percorso assoluto del manifest nell’ambiente del servizio. La funzione è disattivata per impostazione iniziale. Un manifest errato impedisce l’avvio. Dopo un riavvio controllato aggiornare **Server models**. Lo stato installato indica la presenza dei file. Prima di ogni nuovo avvio del worker Studio verifica tutte le impronte. Gestire i file fuori dall’interfaccia. Le API rifiutano download ed eliminazione, le installazioni prive di llama.cpp incluso omettono le voci. I profili nativi, ggml diretto e XDNA restano separati.

### Memoria e prove

Si sommano tutti i file, compresi gli esperti inattivi. La stima della cache in byte è `4096 × somma delle teste KV su tutti gli strati × (dimensione chiave + dimensione valore) × 2`. Si aggiungono la riserva configurata e 1024 MiB di lavoro per i modelli densi oppure 4096 MiB per i MoE. I consumi effettivi del backend possono variare. Lo stesso piano di attenzione vale per i Qwen densi da 8 GiB con il worker incluso. CPU e ripartizione automatica richiedono spazio sul sistema per tutto il modello e la riserva. Con memoria condivisa si usa il margine minimo tra driver, sistema e limiti cgroup v2 visibili, compreso `memory.high`. Resta valido il limite GPU configurato. La ripartizione CPU + GPU non aumenta la memoria condivisa.

Le prove automatiche verificano dimensioni simulate di 42.000 e 70.000 MiB rispetto a un sistema da 64.000 MiB, piccoli GGUF divisi in parti, impronte effettive e un server simulato con rapporto di collocamento. Restano da qualificare i pesi reali da 70B e 120B e gli acceleratori fisici.

## RC4 · Context length and quantized KV

For conventional attention models in the bundled server, set `STRATO_GGUF_CONTEXT` to 1024, 2048, 4096 (default), 8192, 16384 or 32768. The model must declare at least that many positions. Set `STRATO_GGUF_KV=q8_0` to request quantized keys and values with flash attention. Keep `f16` for the default. These settings apply at worker creation to the pinned Qwen dense catalogue and local GGUF sets. Recurrent Qwen4, audited comparisons, direct ggml, native workers and external providers retain their own policies. Service input and output limits still apply. The selected engine and device must implement the profile. A rejected launch does not switch precision.

Inspect the same geometry offline before changing a service.

```sh
python3 -IB tools/qwen_catalog.py --context 8192 --cache q8_0 /trusted/model.gguf
```

Q8_0 stores 32 values and one half-precision scale in 34 bytes per block. Each head width must be divisible by 32. For 80 layers, eight KV heads and widths of 128, an 8192-token cache uses an estimated 1360 MiB compared with 2560 MiB in F16. Only the cache changes. The worker reserves scratch and verified file sizes separately, supplies identical context limits to the fitter and server, and sums all reported model buffers on the selected GPU before accepting placement. Actual allocations, throughput and accuracy require a model-specific check. Reduce context or restore F16 if necessary.

## RC4 · Contesto e cache KV quantizzata

Nel server incluso, `STRATO_GGUF_CONTEXT` accetta 1024, 2048, 4096 (predefinito), 8192, 16384 o 32768 posizioni entro il limite dichiarato dal modello. Per chiavi e valori Q8_0 con flash attention impostare `STRATO_GGUF_KV=q8_0`. La scelta predefinita è `f16`. I due parametri riguardano il catalogo Qwen denso e i GGUF locali all’avvio del processo. Restano separati Qwen4 ricorrente, profili di riferimento, ggml diretto, processi nativi e provider esterni. Rimangono i limiti di ingresso e uscita del servizio. Il backend deve supportare il profilo richiesto.

Il comando precedente verifica i metadati senza avviare il modello. Q8_0 impiega 34 byte per 32 valori inclusa la scala. La larghezza di ogni testa deve essere multipla di 32. Con 80 strati, otto teste KV, larghezze di 128 e 8192 posizioni, la stima scende da 2560 a 1360 MiB per la sola cache. Pesi e memoria di lavoro restano separati. Il calcolo della ripartizione usa lo stesso contesto del server. Il controllo finale somma tutti i buffer del modello sulla GPU scelta. Verificare su ciascun modello memoria effettiva, qualità e prestazioni.

## RC5 · Replaying local 70B and 120B profiles

On an isolated installation, use a checkout with the matching bundled binaries and plugins in their usual locations relative to `tools/`. Use an idle account with access to the private state directory and the read-only local catalog. Run only on an authorized host. For a CPU baseline and automatic HIP placement on a detected gfx1151, run the following command separately for each configured model.

```sh
python3 -IB benchmarks/qwen/local_gguf.py --state /absolute/path/to/state \
  --model Local-dense-70B --threads 4 --device cpu --device llama:fit:hip:gfx1151:0
```

The test opens one verified worker at a time, closes it before the next profile and sends only fixed public records. Each profile warms up in both languages and repeats the pair three times by default. The report includes the ordered digest of the pinned set, model layout, measured GPU layer count and buffers, response digests and medians excluding warmup. Exit 2 flags incorrect, incomplete or divergent answers. The test neither downloads weights nor adjusts device limits. A simulated provider check validates the harness only.

Su un’installazione isolata usare i binari e i plugin della stessa versione, nella posizione prevista rispetto a `tools/`. Il comando precedente confronta CPU e ripartizione automatica HIP sulla gfx1151 rilevata. Eseguire la prova separatamente per ciascun modello già configurato, su un host autorizzato e libero. Ogni processo verifica i file e viene chiuso prima del successivo. Dopo il riscaldamento, le due richieste fisse vengono ripetute tre volte. Il rapporto riporta impronte, geometria, strati e buffer GPU e mediane senza riscaldamento. Il codice 2 segnala risposte errate, incomplete o divergenti. Non si scaricano pesi e non si cambiano i limiti del dispositivo. Per 70B e 120B resta necessaria l’inferenza con i pesi reali.

The offline harness accepts a generation socket timeout of 180, 300, 600, 900, 1200 or 1800 seconds with `--timeout`. The default is 600 seconds for this test and 180 seconds in Studio. In the separate 4B CPU comparison, both F16 and Q8_0 use 8192 slots. A 450-record question must use more than 4096 measured prompt tokens on each profile. The report scores the answer and end of sequence separately from the input length.

Per il solo confronto offline si può configurare il tempo massimo di attesa sul socket di generazione con `--timeout` (180, 300, 600, 900, 1200 o 1800 secondi). Il valore predefinito è 600 secondi nella prova e 180 in Studio. Nel confronto CPU separato sul 4B, F16 e Q8_0 usano 8192 posizioni. Il testo di 450 righe deve superare 4096 token misurati in entrambi i profili. Correttezza e fine sequenza vengono valutate separatamente dalla lunghezza.

## RC6–RC8 · Fitting context to available memory

To keep a fixed window, leave `STRATO_GGUF_MIN_CONTEXT` unset. To allow Studio to choose a shorter context before loading a bundled GGUF, set a floor and a ceiling. Both values use the six sizes listed above. For example, these settings allow 4096, 8192, 16384 or 32768 positions with Q8_0 keys and values.

```sh
STRATO_GGUF_MIN_CONTEXT=4096
STRATO_GGUF_CONTEXT=32768
STRATO_GGUF_KV=q8_0
```

Set these variables in the worker's service environment. A running model keeps its original window. The next launch reads the metadata once per shard, excludes windows beyond the declared model context and calculates each KV size independently. A read-only preview lists these candidates without probing a device, verifying file digests or loading weights.

```sh
python3 -IB tools/qwen_catalog.py --min-context 4096 --context 32768 \
  --cache q8_0 /trusted/model-00001-of-00002.gguf /trusted/model-00002-of-00002.gguf
```

CPU and full GPU profiles choose the longest admissible window for the requested placement. CPU + GPU auto-fit first looks for a window where all weights can fit on the GPU. If none qualifies, it keeps the longest eligible hybrid window. Auto-fit also requires room on the host for the complete weight set and reserve. On Strix Halo, host and device memory overlap. Studio never adds their available bytes. A smaller window cannot override the GPU ceiling, skip inactive experts, change cache precision or compensate for missing weights. If the floor cannot fit, admission fails before hashing. The final placement check still uses the model buffers reported by the selected backend.

For example, consider 42,000 MiB of dense weights, 45,000 MiB available to the process and GPU, a 256 MiB operator reserve, 1024 MiB scratch, 80 layers, eight KV heads and head widths of 128. At 8192 positions the estimated total is 45,840 MiB with F16 and 44,640 MiB with Q8_0. The F16 profile would choose 4096 positions within the range above, while a separately requested Q8_0 profile could keep 8192. These are planning estimates. A 70,000 MiB set still exceeds a 64,000 MiB host budget at every window size.

Studio reports the selected context and cache estimate in benchmark results. It excludes mismatched windows or cache formats from local rankings. Use identical fixed windows for controlled comparisons. Verification checks the file identities across each digest pass and, for operator sets, from planning through verification. Replacing a shard, even with one of identical size, invalidates the load. Keep the directory trusted and unchanged throughout use. This check cannot prevent writes after the final observation.

## RC6–RC8 · Adattamento del contesto alla memoria disponibile

Per mantenere il contesto fisso lasciare `STRATO_GGUF_MIN_CONTEXT` non impostata. Per consentire a Studio di scegliere una finestra più corta prima del caricamento, impostare nell’ambiente del servizio il minimo e il massimo fra le sei dimensioni indicate sopra. L’esempio ammette 4096, 8192, 16384 e 32768 posizioni con cache Q8_0. Il modello già in uso mantiene la configurazione originale. Il comando di anteprima legge i metadati una sola volta per parte e calcola le finestre ammesse dal modello. Non interroga la GPU e non verifica le impronte dei pesi.

I profili CPU e GPU completa scelgono la finestra più lunga compatibile con la collocazione richiesta. La ripartizione automatica cerca anzitutto di contenere tutti i pesi sulla GPU. Se nessuna finestra lo consente, usa la più lunga ammissibile per il profilo ibrido. Occorre comunque spazio sul sistema per tutti i pesi e la riserva. Su Strix Halo la memoria disponibile per CPU e GPU è condivisa e le due capacità non si sommano. La scelta mantiene la precisione della cache, il tetto GPU e il conteggio di tutti gli esperti. Se il minimo non entra, il controllo si ferma prima del calcolo delle impronte. I buffer dichiarati dal backend restano soggetti alla verifica finale.

Per esempio, con 42.000 MiB di pesi densi, 45.000 MiB disponibili al processo e alla GPU, 256 MiB di riserva, 1024 MiB di lavoro, 80 strati, otto teste KV e larghezze di 128, il totale stimato a 8192 posizioni è 45.840 MiB in F16 e 44.640 MiB in Q8_0. Il profilo F16 sceglierebbe 4096 posizioni. Con Q8_0 richiesto esplicitamente si potrebbero mantenere 8192 posizioni. Un insieme da 70.000 MiB continua a superare il limite di un sistema da 64.000 MiB con ogni finestra.

Studio mostra il contesto scelto e la stima della cache nei benchmark ed esclude dai confronti locali i profili con finestre o precisioni diverse. Usare finestre fisse uguali per prove controllate. Il servizio ricontrolla l’identità dei file durante la verifica delle impronte e, per i modelli locali, dalla pianificazione fino al termine della verifica. Anche una sostituzione a parità di dimensioni invalida il caricamento. Mantenere la directory protetta e invariata per tutta la durata del processo, poiché le scritture successive al controllo restano possibili.

### Long prompts on independently fitted devices

Run the offline comparison as the authorized account on an idle installation with its trusted `STRATO_LOCAL_GGUF_CATALOG` already set. Use one configured model per run. This example keeps the KV format fixed and permits different windows on CPU and auto-fit HIP.

```sh
STRATO_GGUF_MIN_CONTEXT=8192 STRATO_GGUF_CONTEXT=32768 STRATO_GGUF_KV=q8_0 \
  python3 -IB benchmarks/qwen/local_gguf.py --state /absolute/path/to/state \
  --model Local-dense-70B --threads 4 --device cpu --device llama:fit:hip:gfx1151:0 \
  --long --allow-context-fit
```

`--long` uses 450 station records and asks a numeric question in English and Italian. Each worker must select at least 8192 positions. Every prompt must exceed 4096 measured tokens and leave room for eight generated tokens. `--allow-context-fit` permits different selected sizes within the same explicit bounds while checking the model geometry, cache format and rounded KV estimates. Without that flag the entire layout must match. Check `longTrial`, `sameReplies`, `allExact` and each run's `layout.context`. If `sameContext` is false, use the result to check answers across windows. The per-language medians exclude warmup and do not establish a device speed ratio.

### Prove lunghe con finestre diverse per dispositivo

Eseguire il comando precedente con l’account autorizzato su un’installazione isolata e libera, dopo aver impostato `STRATO_LOCAL_GGUF_CATALOG`. Usare un modello configurato per volta. Con `--long` le domande in inglese e in italiano richiedono un numero ricavato da un rapporto di 450 stazioni. Ogni processo deve selezionare almeno 8192 posizioni. Il testo in ingresso deve superare 4096 token misurati e lasciare spazio per otto token di risposta.

`--allow-context-fit` ammette finestre diverse entro gli stessi limiti espliciti. La prova verifica la geometria del modello, il formato della cache e la coerenza delle stime KV arrotondate. Senza questa opzione il piano deve coincidere interamente. Controllare `longTrial`, `sameReplies`, `allExact` e `layout.context` per ogni esecuzione. Se `sameContext` è falso, il confronto verifica le risposte fra finestre diverse. Le mediane per lingua escludono il riscaldamento e non dimostrano un rapporto di velocità fra dispositivi.

## RC9–RC11 · Per-layer attention and CPU thread trials

The planner accepts scalar head counts or one integer per layer for `attention.head_count` and `attention.head_count_kv`. Each KV count must be positive and divide that layer’s query count. Varying query counts require explicit key and value widths. Later shards may omit the geometry. If present, each sizing field must agree with the first file. Tests verify all 64 parts of a small synthetic MoE and detect corruption in the last one. Alternating eight and four KV heads across 80 layers with widths of 128 gives a 4096-position estimate of 960 MiB in F16 or 510 MiB in Q8_0.

Use an idle installation with the pinned weights already present. The following example needs eight available logical CPUs and an installed HIP plugin. Enter one to four distinct thread pairs in decode and prompt order. Each count must fit the current affinity and visible CPU quota. The same command accepts `cpu`, a full llama GPU device or auto-fit. The pinned Qwen4 MoE also accepts the existing expert cache device, for example `llama:experts:hip:gfx1151:0`, at its fixed 4096 positions.

```sh
python3 -IB benchmarks/qwen/local_gguf.py --state /absolute/path/to/state \
  --model Local-dense-70B --device llama:fit:hip:gfx1151:0 \
  --threads 4 --cpu-profile 4:8 --cpu-profile 8:8 --repeats 5
```

The example launches 4/4, 4/8, 8/8 and 4/4 serially, closing each worker before loading the next. Check `gpuLayers`, `totalLayers` and `hostExpertMiB` to see whether auto-fit actually left layers or experts on the host. A full GPU placement can also use CPU threads for orchestration. The run measures the effect of thread counts at one placement. It cannot establish an advantage over a different placement.

Each worker answers both numeric questions and generates a 64-token counting prefix. The report keeps digests and separate prompt and decode rates from the backend. The median of each series excludes its warmup and uses at least three repeats. `--long` extends the bilingual panel only. Context, placement, token counts, digests and answers must agree, including warmup. A control spread above 5% for median decode or 10% for median sustained request time invalidates the comparison. Exit status 2 flags drift or mismatched results. Invalid evidence or an unavailable worker aborts the trial.

A valid trial can produce a null `recommendation`. A candidate must improve median decode by at least 5% over the faster control, lower median sustained request time against both controls and keep median numeric request time within 5% of the quicker control. These are screening thresholds for this workload. Nothing is applied automatically. To reproduce a useful profile, select the reported decode threads and set `STRATO_GGUF_BATCH_THREADS` to the reported prompt count in the service environment before launching the worker. This override affects bundled catalog and local GGUF workers outside audits. Removing it restores tied thread counts.

## RC9–RC11 · Attenzione per strato e prove sui thread CPU

Il piano accetta un conteggio delle teste comune oppure un intero per strato per `attention.head_count` e `attention.head_count_kv`. Ogni conteggio KV deve essere positivo e dividere il numero di teste di interrogazione dello strato. Se quest’ultimo varia occorrono le larghezze esplicite di chiavi e valori. Le parti successive possono omettere la geometria. I campi di dimensionamento ripetuti devono coincidere con quelli della prima parte. Le prove verificano 64 parti sintetiche di un MoE e rilevano un’alterazione nell’ultima. Con 80 strati alternati fra otto e quattro teste KV, larghezze di 128 e 4096 posizioni, la stima è 960 MiB in F16 o 510 MiB in Q8_0.

Eseguire il comando sopra su un’installazione libera con i pesi già verificabili. L’esempio richiede il plugin HIP e otto CPU logiche disponibili. Specificare da una a quattro coppie di thread, prima per la generazione e poi per il prompt, rispettando affinità e quota CPU. Si può scegliere un solo dispositivo fra CPU, GPU completa e ripartizione automatica. Per Qwen4 MoE si può usare anche la cache degli esperti, per esempio `llama:experts:hip:gfx1151:0`, a 4096 posizioni.

Ogni processo si chiude prima del successivo. L’esempio prova 4/4, 4/8, 8/8 e di nuovo 4/4. Controllare `gpuLayers`, `totalLayers` e `hostExpertMiB` per distinguere una ripartizione effettiva dalla collocazione completa sulla GPU. La prova misura l’effetto dei thread a collocazione invariata. Anche la GPU completa può richiedere lavoro di coordinamento sulla CPU.

Ogni processo risponde ai due quesiti numerici e genera 64 token di un conteggio progressivo. Il rapporto separa i token/s del prompt da quelli di generazione dichiarati dal backend. Le mediane escludono il riscaldamento e richiedono almeno tre ripetizioni. `--long` estende solo le domande bilingui. Contesto, collocazione, conteggi, impronte e risposte devono coincidere, riscaldamento compreso. Il codice 2 segnala divergenze o scostamenti fra i due controlli superiori al 5% per la generazione mediana o al 10% per la durata mediana della richiesta da 64 token. Dati mancanti o un processo indisponibile interrompono la prova.

Il campo `recommendation` può restare nullo anche in una prova valida. Occorrono almeno il 5% di guadagno sulla generazione mediana rispetto al controllo più veloce, una durata mediana inferiore a entrambi i controlli per i 64 token e un rallentamento massimo del 5% sul più veloce dei controlli per le domande numeriche. Le soglie riguardano il carico provato. Nessuna modifica è automatica. Per riprodurre un risultato utile selezionare i thread di generazione indicati e impostare `STRATO_GGUF_BATCH_THREADS` al numero di thread del prompt nell’ambiente del servizio prima di avviare il modello. La variabile riguarda i GGUF locali e a catalogo nel server incluso, esclusi i profili di verifica. Rimuoverla ripristina lo stesso numero di thread nelle due fasi.
