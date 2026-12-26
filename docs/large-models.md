# Large local GGUF sets · 0.1.0

## English

Studio with the bundled llama.cpp worker can use a private, operator-provisioned model set in chat and benchmarks. This path supports CPU, full GPU or CPU + GPU auto-fit when a matching plugin is installed. It can plan a 70B dense or 120B sparse workload using actual quantized files. Check each checkpoint's license, chat template, tensor format and compatibility with the installed backend. A successful plan alone says nothing about answer quality or generation speed.

### Inspect a set offline

Run this read-only command from the source checkout. Pass all shards in order. A single-file model takes one path.

```sh
python3 -IB tools/qwen_catalog.py /trusted/model-00001-of-00002.gguf /trusted/model-00002-of-00002.gguf
```

The command reads GGUF v3 little-endian metadata and file extents. It skips tokenizer arrays in place, checks split numbers and totals, and reports the F16 KV estimate for a 4096-token context. It does not hash the files, allocate tensors, contact a network service or start a model. The supported metadata layouts are `llama`, `qwen2`, `qwen3`, `qwen3moe` and `gpt-oss` with uniform attention geometry. The actual loader must also accept the model. The existing pinned Qwen4 recurrent profile retains its own admission policy.

### Enable in a trusted installation

1. Obtain trusted GGUF files and their independently verified SHA-256 digests. Place them in a dedicated directory `weights-Local-dense-70B` inside the private Studio state directory. On the packaged Linux service the state directory is `/var/lib/stratotensor-studio/.stratotensor-trial`. Keep the files read-only, with no symlinks or untrusted writers. Leave them unchanged while the worker is in use.
2. Prepare a UTF-8 JSON object at an absolute path. Its keys are model identifiers prefixed with `Local-`. Each value is an ordered array of objects with exactly three fields. Use `file` for the GGUF basename, `bytes` for the exact positive integer file length and `sha256` for the verified lowercase hexadecimal digest. For multiple parts use the same basename prefix and five-digit indices as above. The manifest is limited to 256 KiB, 16 models, 64 parts per model and 256 GiB per set. Root or the service account must own the manifest. Group and other users must have no write permission.
3. Set `STRATO_LOCAL_GGUF_CATALOG` to the absolute manifest path in the service environment before starting the process. This opt-in defaults to off. A malformed manifest prevents startup. After a controlled restart, refresh **Server models**. An installed entry reports the presence of the files. Studio verifies every digest again before starting a new model worker.
4. Choose CPU, HIP, CUDA or auto-fit. The server verifies GPU placement for an accelerator request. Operators manage files outside the UI. Model download and removal APIs reject these IDs. Portable installations without bundled llama.cpp omit the local entries. The existing vendor download catalog and the native, direct ggml and XDNA draft permissions are independent.

### Memory and testing

Charge the sizes of all files, including inactive experts and mixed quantizations. The KV estimate in bytes is `4096 × blocks × KV heads × (key width + value width) × 2`. This is a conservative full-window bound for sliding attention. Add the configured reserve and allow 1024 MiB of workspace for dense models or 4096 MiB for MoE. These are admission estimates. Real backend allocations can differ. The same attention planning is used for bundled dense Qwen sets from 8 GiB. CPU and auto-fit require host headroom for the full files and reserve. On shared memory the GPU budget uses the lowest reported headroom across the driver, host and visible cgroup v2 limits, including `memory.high`. A separate configured GPU ceiling still applies. Offloading to CPU cannot expand a shared memory pool.

`python3 -IB tests/test_large_models.py` exercises projected payloads of 42,000 and 70,000 MiB, small split GGUF fixtures, actual pin checks, a simulated server and GPU placement records. The projection deliberately crosses the 64,000 MiB host boundary. It does not qualify a real 70B or 120B model or a physical accelerator.

## Italiano

Con il worker llama.cpp incluso, Studio può usare in chat e nei benchmark modelli GGUF predisposti dall’operatore. Sono disponibili CPU, GPU completa e ripartizione automatica CPU + GPU con il plugin corrispondente. Il piano usa le dimensioni effettive dei file quantizzati, anche per modelli densi da 70B o sparsi da 120B. Verificare licenza, modello di conversazione, formato dei tensori e compatibilità del backend per ogni checkpoint.

### Verifica e configurazione

1. Dal repository eseguire il comando riportato sopra passando tutti i file in ordine. Per un file singolo indicare un solo percorso. Il comando legge metadati GGUF v3 little-endian e dimensioni, controlla gli indici e i totali delle parti e stima la cache KV F16 per 4096 token. Non calcola le impronte e non carica il modello. Riconosce geometrie di attenzione uniformi `llama`, `qwen2`, `qwen3`, `qwen3moe` e `gpt-oss`. Rimane necessario il supporto effettivo del backend. Il profilo ricorrente Qwen4 già presente mantiene le sue regole.
2. Usare file affidabili con impronte SHA-256 verificate da una fonte indipendente. Per l’identificativo `Local-dense-70B` predisporre `weights-Local-dense-70B` nella directory privata di Studio, che nel servizio Linux è `/var/lib/stratotensor-studio/.stratotensor-trial`. Usare file in sola lettura, senza collegamenti simbolici o accessi in scrittura non autorizzati. Lasciarli invariati finché il worker è attivo.
3. Preparare un oggetto JSON UTF-8 con identificativi che iniziano per `Local-`. Associare a ogni identificativo un elenco ordinato di oggetti con i soli campi `file` (nome senza directory), `bytes` (numero intero esatto) e `sha256` (impronta esadecimale minuscola verificata). Le parti devono avere un prefisso comune e indici a cinque cifre. Il limite è 256 KiB per il manifest, 16 modelli, 64 parti e 256 GiB per modello. Il manifest deve appartenere a root o all’account del servizio, senza permessi di scrittura per gruppo e altri utenti.
4. Impostare `STRATO_LOCAL_GGUF_CATALOG` al percorso assoluto del manifest nell’ambiente del servizio. La funzione è disattivata per impostazione iniziale. Un manifest errato impedisce l’avvio. Dopo un riavvio controllato aggiornare **Server models**. Lo stato installato indica la presenza dei file. Prima di ogni nuovo avvio del worker Studio verifica tutte le impronte. Gestire i file fuori dall’interfaccia. Le API rifiutano download ed eliminazione, le installazioni prive di llama.cpp incluso omettono le voci. I profili nativi, ggml diretto e XDNA restano separati.

### Memoria e prove

Si sommano tutti i file, compresi gli esperti inattivi. La stima della cache in byte è `4096 × blocchi × teste KV × (dimensione chiave + dimensione valore) × 2`. Si aggiungono la riserva configurata e 1024 MiB di lavoro per i modelli densi oppure 4096 MiB per i MoE. I consumi effettivi del backend possono variare. Lo stesso piano di attenzione vale per i Qwen densi da 8 GiB con il worker incluso. CPU e ripartizione automatica richiedono spazio sul sistema per tutto il modello e la riserva. Con memoria condivisa si usa il margine minimo tra driver, sistema e limiti cgroup v2 visibili, compreso `memory.high`. Resta valido il limite GPU configurato. La ripartizione CPU + GPU non aumenta la memoria condivisa.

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
