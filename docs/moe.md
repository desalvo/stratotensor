# Mixture of Experts · operating notes / Note operative

## Studio

Enable Training and choose **From scratch → Architecture → MoE**. Jobs reports assignments for top-2 routing across four or eight experts. The managed submit API accepts an optional integer `experts` (0, 4, 8) only on scratch jobs. Derived jobs inherit topology. Continue trains all tensors. LoRA and the frozen 4-bit variant adapt query, value and vocabulary projection only. Dense v1 checkpoints remain readable.

In Models choose a verified Qwen4-35B-A3B GGUF and StratoTensor ggml MoE, llama.cpp CPU or a matching llama.cpp GPU device. In Chat options, select active documents. Compare the same question without extracts, with RAG and with **MCP · Search knowledge**. Confirm source identifiers against the original text. Remove access and repeat. No external MCP endpoint or model-chosen tool is accepted by this control. Check actual files, consent and licenses before any model download. The operator confirmed llama.cpp generation on gfx1151. Full-size direct inference still needs hardware evidence.

Abilitare Training e scegliere **From scratch → Architecture → MoE**. Jobs mostra le assegnazioni top-2 su quattro o otto esperti. Il parametro intero facoltativo `experts` (0, 4, 8) si usa solo alla creazione. I lavori derivati ereditano l’architettura. Continue aggiorna tutti i pesi. LoRA e la variante a base congelata a 4 bit adattano solo query, valore e proiezione sul vocabolario. Restano leggibili i checkpoint densi v1.

In Models scegliere un GGUF verificato Qwen4-35B-A3B con StratoTensor ggml MoE oppure llama.cpp su CPU o GPU compatibile. In Chat options scegliere i documenti attivi. Ripetere la stessa domanda senza estratti, con RAG e con **MCP · Search knowledge**. Confrontare i riferimenti con gli originali, revocare l’accesso e ripetere. Il controllo esegue solo la ricerca MCP locale in lettura. Verificare pesi e licenze prima del download. La generazione con llama.cpp è confermata su gfx1151. Resta da misurare il percorso diretto con il modello completo.

## Offline pretraining / Pretraining offline

Run with Python 3.11+ and NumPy 2.3.5 in an operator-managed environment. Use a private directory, trusted checkpoints and an authorized corpus. Only the local CLI reads NPZ files. It never loads Python pickles. The CLI has no network calls or automatic installation. On Unix, a single BLAS thread is convenient for small experiments.

Usare Python 3.11+ e NumPy 2.3.5 in un ambiente gestito, con directory privata, checkpoint affidabili e corpus autorizzato. La CLI legge NPZ senza pickle e opera offline. Questi comandi creano una base da zero, riprendono il training, generano un campione e avviano un adattamento completo con ottimizzatore nuovo.

```sh
umask 077
export OPENBLAS_NUM_THREADS=1
python3 -c 'print("alpha beta gamma "*1024)' > example.txt
python3 tools/moe_pretrain.py base.npz --train example.txt --steps 100 \
    --width 64 --layers 2 --context 128 --experts 8 --top-k 2 --seed 42
python3 tools/moe_pretrain.py base.npz --train example.txt --resume --steps 300
python3 tools/moe_pretrain.py base.npz --prompt 'alpha ' --tokens 20
python3 -c 'print("gamma beta alpha "*1024)' > adapt.txt
python3 tools/moe_pretrain.py child.npz --train adapt.txt --base base.npz --lr 0.001 --steps 40
```

One training step samples one causal window from the first 80% of a memory-mapped byte stream. Validation uses the first window of the last 20%. Split whole documents independently for an actual evaluation. Checkpoints include FP32 weights, two Adam moments, architecture, digest, step and route counts. Saving occurs every 100 steps and at completion. Parameter count is 256d + Cd + 256d + L(4d² + dE + 4Ed²) for width d, context C, depth L and E experts. Allow at least 12 bytes per parameter for weights and moments plus gradients, attention matrices, activations and temporary arrays. Choose sizes that fit the host before starting. CPU only, one causal attention head per layer, no import of Qwen weights. For explicit data parallelism see the separate worker CLI below.

Ogni passo usa una finestra causale sul primo 80% del file di byte mappato in memoria. La validazione usa la prima finestra del restante 20%. Per la valutazione reale separare documenti interi. Il checkpoint contiene pesi FP32, due momenti Adam, architettura, digest, passo e conteggi di routing. Salvataggio ogni 100 passi e alla fine. Prevedere almeno 12 byte per parametro per pesi e momenti, oltre a gradienti, matrici di attenzione, attivazioni e copie temporanee. Scegliere dimensioni compatibili con l’host. Solo CPU, una testa causale per strato, senza importazione dei pesi di Qwen. Per la distribuzione esplicita vedere la CLI separata più avanti.

## Evidence / Evidenze

On the synthetic example above the local 336,896-parameter run recorded validation cross-entropy 0.476696 at step 100 and 0.155781 at step 400. Each layer recorded 102,400 assignments. The generated continuation started with “beta gamma” and then diverged. This checks execution and learning on a repeated pattern only. The managed four-expert reference on `"abac "*96`, character vocabulary, seed 42, 80 steps, went from 1.987970 to 0.009815 with counts [1117, 282, 518, 643]. Results may vary with BLAS and machine.

Sul testo sintetico la perdita di validazione del modello da 336.896 parametri è scesa da 0,476696 al passo 100 a 0,155781 al passo 400. Ogni strato ha registrato 102.400 assegnazioni. Il completamento ha iniziato correttamente con «beta gamma» e poi ha commesso errori. La prova verifica l’apprendimento del motivo ripetuto. La qualità generale richiede dati e prove indipendenti.

## Transfer and decoding / Trasferimento e generazione

The optional `--accumulate N` averages gradients from 1–256 equal windows before global clipping and one Adam update. Activation memory covers one window, with room needed for accumulated gradients. A resumed run inherits N. New NPZ v2 checkpoints retain training corpus fingerprints along the ancestry known to the CLI. Legacy v1 loads with one window. For `--evaluate`, each document starts a fresh context. Every byte after the first is scored exactly once, including the final short window. The aggregate is weighted by scored bytes. Duplicate documents and byte-identical known training corpora are rejected. This cannot identify shared excerpts or paraphrases. Keep your own data split manifest.

Con `--accumulate N` la CLI media i gradienti di 1–256 finestre prima del clipping globale e di un singolo aggiornamento Adam. Si conservano le attivazioni di una finestra e i gradienti accumulati. La ripresa mantiene N. I checkpoint NPZ v2 conservano i digest dei corpora di addestramento noti. I v1 restano leggibili con una finestra. Con `--evaluate` il contesto riparte da zero per ogni documento. Si valuta una volta ciascun byte dopo il primo, inclusa la coda breve. La media è ponderata per i byte valutati. Vengono respinti file duplicati o identici ai corpora di training noti. Controllare separatamente estratti comuni e parafrasi.

```bash
export OPENBLAS_NUM_THREADS=1
python3 -IB tests/moe_transfer.py
# For an existing checkpoint and separate documents
python3 -IB tools/moe_pretrain.py base.npz --evaluate docs/it/README.md docs/architecture.md
```

The reproducible test trains 334,848 parameters on seven project documents for 350 steps, then starts two descendants with fresh Adam, 125 steps each at 0.0008, four windows of 96 bytes per update. One continues on the same corpus. The other adapts to docs/accelerators.md. Lower bits per byte indicate better prediction on these files. All numbers below use the documents at 15e69d1, one CPU BLAS thread and NumPy 2.3.5. Both files share project vocabulary with training. The test measures next-byte prediction, not reasoning or general language quality.

L’esperimento usa 334.848 parametri e sette documenti del progetto per 350 passi. Dal modello di base partono due discendenti con Adam nuovo, 125 passi ciascuno, tasso 0,0008 e quattro finestre da 96 byte. Uno prosegue sullo stesso corpus, l’altro usa docs/accelerators.md. Valori inferiori in bit per byte indicano predizioni migliori su questi testi. I dati sono quelli di 15e69d1, con un thread BLAS CPU e NumPy 2.3.5. I testi di prova condividono il lessico del progetto. Il risultato riguarda la previsione del byte successivo.

| Checkpoint | docs/it/README.md | docs/architecture.md | 11,944 bytes |
|---|---:|---:|---:|
| Base | 4.513 | 4.344 | 4.490 |
| Continued | 4.432 | 4.294 | 4.414 |
| Adapted | 4.145 | 4.195 | 4.151 |

The cache is private to one generation and stores keys and values per layer. After the first context shift, absolute position embeddings require rebuilding the prefix. Use `--no-cache` to compare. For two prompts per checkpoint, 80 generated bytes within context and seven timed pairs after warmup, the six ratios of median speeds were 2.83–3.05× with equal decoded text. This is a local CPU result for the NumPy CLI only. Numerical differences can affect near-tied logits.

La cache conserva chiavi e valori per strato solo durante la singola generazione. Allo scorrimento della finestra le posizioni assolute impongono il ricalcolo del prefisso. Il confronto con `--no-cache` ha usato due prefissi per checkpoint, 80 byte generati entro il contesto e sette coppie dopo il riscaldamento. I sei rapporti delle velocità mediane sono fra 2,83 e 3,05 volte a parità di testo decodificato. La misura riguarda solo la CLI NumPy su questa CPU. Logit quasi identici possono risentire degli arrotondamenti.

## References / Riferimenti

- [Shazeer et al., Outrageously Large Neural Networks](https://arxiv.org/abs/1701.06538)
- [Fedus et al., Switch Transformers](https://arxiv.org/abs/2101.03961)
- [Qwen4-35B-A3B model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- [GGUF conversions](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF)
- [GPU memory policy](accelerators.md)

## Read only routed experts

For a local reference checkpoint run `python3 -IB tools/moe_pretrain.py model.npz --prompt AI --tokens 32 --io-stats`. Training and evaluation retain full checkpoint checks. Generation skips the two optimizer states and loads shared weights once. The top-k route requests each up/down pair on demand. A per-layer cache ages counts and evicts the least frequent pair, breaking ties by recency. The default divides a 256 MiB soft budget among layers, with a minimum of one pair per layer. Override with `--expert-cache N` pairs per layer. A corrupt unused tensor can go undetected until first use. These are logical array bytes, independent of OS caching, ZIP traffic and GPU memory transactions.

Example with the adapted 334,848-parameter CPU checkpoint, two layers, eight experts per layer, top-2 and prompt AI. All decoded outputs matched eager inference at the same length. The denominator is 1,339,392 weight bytes, excluding optimizer states.

| Generated bytes | Slots/layer | Hits / loads | Shared + expert bytes read |
| --- | --- | --- | --- |
| 1 | 8 | 0 / 4 | 552,960 |
| 8 | 8 | 18 / 14 | 1,208,320 |
| 32 | 8 | 113 / 15 | 1,273,856 |
| 32 | 4 | 78 / 50 | 3,567,616 |

Studio offers a separate experimental **MoE expert cache** profile for catalogued Qwen4-35B-A3B through the bundled llama.cpp server. It requests host experts and a GPU cache up to one eighth of payload or 4096 MiB, checks the host and accelerator budgets and requires positive cache evidence for the selected device. The complete shards must still be verified. Retain the auto-fit profile for tighter budgets. Physical placement, reuse, latency and large-context behavior still need measurement.

Italiano · Il router sceglie solo gli esperti necessari. Con otto posti per strato il primo passo legge il 41,3% dei pesi e 32 passi arrivano al 95,1%. Con quattro posti le espulsioni fanno rileggere gli stessi pesi. Queste misure riguardano il checkpoint di riferimento. Il profilo Qwen4 usa la cache del server incluso e richiede una prova separata su GPU.

## Computing expert projections with two smaller maps

Run the offline experiment with NumPy and the adapted reference checkpoint from the transfer protocol. Use a distinct calibration document and separate evaluation texts.

```sh
OPENBLAS_NUM_THREADS=1 python3 -IB tools/moe_factor_probe.py adapt.npz docs/cluster.md docs/it/README.md --benchmark
OPENBLAS_NUM_THREADS=1 python3 -IB tools/moe_factor_probe.py adapt.npz docs/cluster.md docs/architecture.md
```

For each expert matrix W of shape m by n, compute (x A) B where A = W V and B = V transpose. The rank r basis V consists of the leading right singular vectors of W or the leading eigenvectors of the observed output second moment sum of (x W) transpose times (x W). The latter uses actual routed activations. With too few calibration rows or zero energy the activation variant retains that dense projection. The probe leaves attention, routing weights, embeddings and vocabulary head intact. It keeps a dense reference for comparison. Reported payload excludes training state, calibration and temporary storage. The full network recomputes routes at each trial.

| Rank | Expert bytes saved | Total bytes saved | Weight-only agreement IT | Calibrated agreement IT / EN | Calibrated bits per byte IT | CPU µs per step dense / calibrated |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | 81.25% | 63.61% | 84.77% | 91.10% / 89.34% | 4.1627 | 225.4 / 246.1 |
| 16 | 62.50% | 48.93% | 87.89% | 95.80% / 95.02% | 4.1508 | 217.4 / 232.9 |
| 24 | 43.75% | 34.25% | 90.28% | 97.39% / 97.38% | 4.1490 | 232.4 / 243.9 |
| 32 | 25.00% | 19.57% | 92.02% | 98.22% / 98.15% | 4.1465 | 250.8 / 262.6 |

The dense baseline scored 4.1449 bits per byte on 10,377 Italian targets and 4.1950 on 1,567 English targets. Agreement compares next-byte greedy choices with identical input prefixes. Free-running generations can diverge. Timing used 96 fixed byte inputs in private KV sessions, one warm-up and seven alternating pairs on one CPU thread. Small NumPy calls added time at all four ranks. These FP32 numbers do not predict the benefit over Q4_K. A candidate for the direct GPU worker must beat the existing packed representation including scales, intermediate traffic and both projections. Keep this experiment outside normal inference.

Italiano · Due trasformazioni consecutive sostituiscono il prodotto per la matrice originale. Le direzioni scelte sugli ingressi reali conservano meglio le decisioni greedy a parità di spazio. Il rango 16 dimezza quasi il volume dei pesi ma rallenta il passo su questa CPU e cambia alcune decisioni. Per modelli nuovi si possono addestrare direttamente i fattori. Per checkpoint esistenti serve una verifica indipendente della qualità.

### Per-projection rank

Add `--energy 0.999` to the factor probe for a separate adaptive trial. For each routed projection, select the smallest number of eigenvectors reaching the requested fraction of output energy on calibration data. Keep the dense matrix when calibration rows are fewer than the smaller dimension, when energy is zero, or when storage would not decrease. The result lists actual ranks and dense fallbacks. No evaluation targets participate in selection.

| Retained calibration energy | Compact matrices | Rank range | Total weight bytes saved | Greedy agreement IT / EN |
| --- | --- | --- | --- | --- |
| 99% | 32/32 | 3–21 | 58.56% | 89.24% / 88.90% |
| 99.9% | 32/32 | 7–42 | 28.12% | 97.15% / 96.68% |
| 99.99% | 6/32 | 21–41 | 3.61% | 99.57% / 99.43% |

Same adapted reference checkpoint and split as above. At 99.9%, the paired CPU medians were 232.1 vs 230.2 microseconds per Italian input step and 220.1 vs 240.9 for English. No consistent speed advantage was observed. Offline only.

Italiano · Ogni proiezione sceglie il proprio rango in base alle attivazioni di calibrazione. La percentuale di energia trattenuta è diversa dalla concordanza delle decisioni. Per conservare il 99,99% dell’energia, 26 matrici su 32 restano dense. Il modello usato nelle chat rimane invariato.

## Direct Qwen4 and memory sizing

With a matching ggml plugin select **StratoTensor · ggml MoE** in Chat or Benchmarks for Q2_K, Q4_K_M or Q8_0. The worker loads the three verified parts through the pinned llama/ggml library, without starting llama-server. The graph implements token routing. StratoTensor manages the device, text framing, scheduling and greedy selection. The configured top-k and expert count come from GGUF metadata. They do not measure actual expert reuse. The worker requires complete layer offload and a positive model buffer on the selected device. The hybrid model uses default KV precision and clears state for each prompt. Prefix reuse and speculative rollback are disabled.

A zero limit means automatic sizing. The MoE reserve adds 4096 MiB to the server reserve. For the separate experimental llama.cpp cache, a shared pool must hold the full file set rounded up to MiB and the additional cache. The target is the smallest of one eighth of payload rounded down, 4096 MiB and the remaining budget. Below 256 MiB of cache the request fails explicitly. On dedicated GPUs the host is checked separately. Both paths verify actual placement. A device buffer alone omits host tensors and lazy tables.

## Qwen4 diretto e memoria

Con il plugin ggml aggiornato, scegliere **StratoTensor · ggml MoE** in Chat o Benchmarks per Q2_K, Q4_K_M o Q8_0. Il worker carica i tre file verificati con le librerie llama/ggml integrate. Il grafo esegue il routing per token. StratoTensor gestisce il dispositivo, la separazione fra testo e comandi, le chiamate al grafo e la scelta greedy. I metadati indicano il top-k e il numero di esperti configurati. Per misurare il riuso effettivo servono ulteriori prove. Il worker verifica il caricamento di tutti gli strati e la presenza dei pesi sul dispositivo. Usa la precisione KV predefinita e azzera lo stato ibrido a ogni richiesta, senza riuso del prefisso o rollback speculativo.

Con limite zero il server calcola automaticamente il budget. Ai 256 MiB predefiniti aggiunge 4096 MiB per i MoE. Il profilo separato di cache sperimentale di llama.cpp conta una sola volta i file nella memoria unificata e adatta la cache aggiuntiva allo spazio residuo. Restano i massimi di 4096 MiB e di un ottavo dei pesi, con minimo di 256 MiB. La VRAM dedicata viene verificata separatamente dalla RAM. Il buffer GPU da solo esclude tensori sull’host e tabelle lette su richiesta.

### Reading a memory refusal / Interpretare un rifiuto per memoria

The benchmark reports the failed pre-load check when it has a valid measurement. The usable budget already excludes the reserve. For a shared pool with 31,642 MiB usable, 31,387 MiB of files and a 256 MiB minimum extra cache, the cache is short by 1 MiB. The ordinary full profile has no extra expert cache. A host check includes cgroup limits. A zero GPU setting requests automatic sizing subject to any operator ceiling. A missing measurement or a later allocation failure does not establish a numeric shortfall.

Il benchmark riporta il controllo fallito prima del caricamento quando dispone di una misura valida. Il budget utile esclude già la riserva. Con 31.642 MiB utili in memoria condivisa e 31.387 MiB di file, restano 255 MiB. Per la cache sperimentale manca 1 MiB. Il profilo completo ordinario non richiede questa cache. Il controllo sull’host comprende i limiti del cgroup. Il valore zero richiede il calcolo automatico entro l’eventuale limite dell’operatore. Se la misura manca o l’allocazione fallisce in seguito, il deficit resta ignoto.

## Synchronous CPU training over mutual TLS

The optional training component includes `moe_workers.py`. Only an operator running this separate CLI can start a listener or contact other hosts. The default trainer and managed Studio jobs remain local. Use a private, fast network and approved single-tenant machines. Every worker receives the complete model and selected training windows. Treat them as sensitive. The optimizer, corpus file, evaluation partition and checkpoint stay on the coordinator. Workers are trusted to compute honest gradients.

### Prepare a run

Install identical copies of both Python files, Python 3.11+ with TLS 1.3, NumPy 2.3.5 and a matching BLAS on every node. Use one BLAS thread per process. Isolate the workload, authorize the data and restrict ingress to the coordinator. Use separate certificates from a dedicated operator CA. The coordinator needs client authentication and each worker needs server authentication with its literal IP in the subject alternative names. Protect key files with mode 0600. Distribute the certificate fingerprints independently. Obtain the lowercase hexadecimal digest on each owner machine with `openssl x509 -in node.crt -outform DER | sha256sum`. Never send a private key to another node.

Worker configuration example, with placeholders for operator-provided values. Use one listener per instance. Replace the peer digest with the **coordinator** certificate digest.

```json
{
  "ca": "/run/training/ca.crt",
  "cert": "/run/training/worker.crt",
  "key": "/run/training/worker.key",
  "listen": {"ip": "10.1.0.21", "port": 9541, "peer_sha256": "<coordinator certificate digest>"}
}
```

Coordinator example for two workers. Replace the peer digests with the **individual worker** certificate digests. Only loopback, RFC 1918 and IPv6 unique local addresses are supported. Use 2–8 distinct endpoints with distinct certificates. Port zero is reserved for ephemeral listeners in tests.

```json
{
  "ca": "/run/training/ca.crt",
  "cert": "/run/training/coordinator.crt",
  "key": "/run/training/coordinator.key",
  "max_step_bytes": 16777216,
  "workers": [
    {"ip": "10.1.0.21", "port": 9541, "peer_sha256": "<worker 1 certificate digest>"},
    {"ip": "10.1.0.22", "port": 9541, "peer_sha256": "<worker 2 certificate digest>"}
  ]
}
```

Run the first command on each worker. Start the coordinator within 120 seconds. Use a private work directory and a separate corpus for evaluation.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -IB tools/moe_workers.py serve worker.json
```

```sh
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -IB tools/moe_workers.py train pool.json job.npz --train train.txt --context 96 --accumulate 4 --steps 24 --save-every 6
python3 -IB tools/moe_pretrain.py serial.npz --train train.txt --context 96 --accumulate 4 --steps 24
python3 -IB tools/moe_workers.py compare serial.npz job.npz --evaluate heldout-en.txt heldout-it.txt
```

The coordinator checks the transfer bound before connecting. For P FP32 parameters, W workers, B windows, L layers, E experts and context C, the application payload ceiling is `4P(W+B) + B(9+C+1+24+4LE)` bytes per step. Allow memory for the model, moments, accumulated gradients, one in-flight gradient per worker and intermediate arrays. The counters include the application handshake and exclude TLS, TCP and IP framing. Gradients omit idle experts. Limits are 4,194,304 parameters, 512 context bytes, eight layers, 32 experts, top four, at least one window per worker and at most 100,000 windows per worker. Each exchange has a 60-second timeout.

Each worker receives one weight snapshot per step. Waves run concurrently and the coordinator reduces gradients in the original sample order before a single global clip and Adam update. No worker writes checkpoints. A lost connection, failed identity check, mismatched source or NumPy revision, invalid receipt or nonfinite gradient aborts the run. After an interruption check the last saved step, restart the workers and use `train pool.json job.npz --train train.txt --resume --steps N` with the **remaining** steps. A new pool size is allowed within the original accumulation factor. If there is no checkpoint, restart from scratch. Comparison requires two distinct trusted checkpoints with identical training metadata, routing and every FP32 tensor byte, followed by separate document scoring. It does not establish hardware or model equivalence on other systems.

### Addestramento CPU sincrono con TLS reciproco

La CLI separata lascia locali i lavori Studio. Usare nodi fidati e isolati, una rete privata veloce e dati autorizzati. Ogni processo riceve tutti i pesi e le finestre assegnate. Il coordinatore conserva corpus, partizione di verifica, ottimizzatore e checkpoint. Installare su tutti i nodi gli stessi sorgenti, NumPy 2.3.5, Python da 3.11 con TLS 1.3 e BLAS compatibile con un thread per processo.

Preparare una CA dedicata, un certificato client per il coordinatore e un certificato server distinto per ogni nodo con indirizzo IP nel SAN. Le chiavi private restano sul proprio nodo con permessi 0600. Verificare le impronte SHA-256 dei certificati DER tramite un canale indipendente. Nel primo esempio indicare l’impronta del coordinatore e nel secondo quelle dei singoli nodi. Sono ammessi da due a otto processi con indirizzi locali o privati. Avviare `serve` su ciascuno e poi `train` sul coordinatore entro 120 secondi.

Il limite `max_step_bytes` copre i dati applicativi di un passo, esclusi i protocolli di trasporto. Il controllo avviene prima della connessione. Ogni scambio ha 60 secondi. I limiti sono 4.194.304 parametri, contesto di 512 byte, otto strati, 32 esperti, fino a quattro attivi e 100.000 finestre per processo. L’accumulo deve prevedere almeno una finestra per nodo. La riduzione segue l’ordine seriale e applica un solo aggiornamento Adam. In caso di guasto riavviare i processi e usare `--resume` con i soli passi mancanti dall’ultimo salvataggio. Si può cambiare il numero di nodi. In assenza di checkpoint ricominciare da zero. Il comando `compare` controlla metadati, instradamento, pesi e momenti dei due file, poi valuta documenti indipendenti. La prova su un singolo host non qualifica una rete fisica.

## Six-layer replay · 26 December 2026

[Source revision](https://github.com/desalvo/stratotensor/commit/2ea948d4180261b3ca830c4ca552294841dd0333). One Linux host, NumPy 2.3.5, one OpenBLAS thread per process and independent loopback TLS identities. The corpus was the exact concatenation of the two documents below. Its SHA-256 was `c24ffdfaa6a97c0adbdcd00e43b002caa802d19de36cba32bd5423db39d5b5c5`. The two JSON configurations used a 104,857,600-byte ceiling per step. Start a fresh set of workers before each distributed command following the identity procedure above.

```sh
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cat docs/accounts.md docs/recovery.md > train.txt
set -- --layers 6 --width 128 --context 256 --experts 8 --top-k 2 --seed 42 --accumulate 3
python3 -IB tools/moe_pretrain.py serial.npz --train train.txt --steps 16 --save-every 8 "$@"
python3 -IB tools/moe_workers.py train three.json job.npz --train train.txt --steps 8 "$@"
python3 -IB tools/moe_workers.py train two.json job.npz --train train.txt --steps 8 --resume
python3 -IB tools/moe_workers.py compare serial.npz job.npz --evaluate docs/it/README.md docs/architecture.md
```

| Path / Percorso | Steps / Passi | Final validation loss / Perdita finale | Application bytes / Byte applicativi |
|---|---:|---:|---:|
| Serial / Seriale | 1–16 | 2.876517 | 0 |
| Three workers / Tre processi | 1–8 | 3.104984 | 617,229,880 |
| Two workers after restart / Due processi dopo la ripresa | 9–16 | 2.876517 | 521,612,768 |

The 3,643,392-parameter checkpoints had identical metadata, 387 identical tensors and the same NPZ SHA-256, `f42ea5eb3379dd48bdc16b7dee84b7ccec6b7646e389b1980bbc14ac5da1dc96`. The two held-out documents yielded 5.100795 and 5.087292 bits per byte respectively, 5.099023 weighted over 11,944 scored bytes. The two distributed segments exchanged 1,138,842,648 application bytes. This establishes local replay under the recorded conditions. It does not measure cross-host scaling or general model quality.

Su una sola macchina Linux, il modello da 3.643.392 parametri ha completato otto passi con tre processi e otto con due. I 387 tensori, i metadati e l’impronta del checkpoint coincidono con il percorso seriale. La valutazione su documenti separati in italiano e inglese ha restituito 5,099023 bit per byte su 11.944 byte. Il traffico applicativo complessivo è stato di 1.138.842.648 byte. La scalabilità su host indipendenti e la qualità generale restano da misurare.
