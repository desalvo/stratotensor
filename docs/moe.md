# Mixture of Experts · operating notes / Note operative

## Studio

Enable Training and choose **From scratch → Architecture → MoE**. Jobs reports assignments for top-2 routing across four or eight experts. The managed submit API accepts an optional integer `experts` (0, 4, 8) only on scratch jobs. Derived jobs inherit topology. Continue trains all tensors. LoRA and the frozen 4-bit variant adapt query, value and vocabulary projection only. Dense v1 checkpoints remain readable.

In Models choose a verified Qwen4-35B-A3B GGUF and llama.cpp CPU or a matching llama.cpp GPU device. In Chat options, select active documents. Compare the same question without extracts, with RAG and with **MCP · Search knowledge**. Confirm source identifiers against the original text. Remove access and repeat. No external MCP endpoint or model-chosen tool is accepted by this control. Check actual files, consent and licenses before any model download. No real-weight Qwen4 qualification is claimed.

Abilitare Training e scegliere **From scratch → Architecture → MoE**. Jobs mostra le assegnazioni top-2 su quattro o otto esperti. Il parametro intero facoltativo `experts` (0, 4, 8) si usa solo alla creazione. I lavori derivati ereditano l’architettura. Continue aggiorna tutti i pesi. LoRA e la variante a base congelata a 4 bit adattano solo query, valore e proiezione sul vocabolario. Restano leggibili i checkpoint densi v1.

In Models scegliere un GGUF verificato Qwen4-35B-A3B con llama.cpp CPU o GPU compatibile. In Chat options scegliere i documenti attivi. Ripetere la stessa domanda senza estratti, con RAG e con **MCP · Search knowledge**. Confrontare i riferimenti con gli originali, revocare l’accesso e ripetere. Il controllo esegue solo la ricerca MCP locale in lettura. Verificare pesi e licenze prima del download. La prova con Qwen4 reale rimane aperta.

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

One training step samples one causal window from the first 80% of a memory-mapped byte stream. Validation uses the first window of the last 20%. Split whole documents independently for an actual evaluation. Checkpoints include FP32 weights, two Adam moments, architecture, digest, step and route counts. Saving occurs every 100 steps and at completion. Parameter count is 256d + Cd + 256d + L(4d² + dE + 4Ed²) for width d, context C, depth L and E experts. Allow at least 12 bytes per parameter for weights and moments plus gradients, attention matrices, activations and temporary arrays. Choose sizes that fit the host before starting. CPU only, one causal attention head per layer, no distributed training, no import of Qwen weights.

Ogni passo usa una finestra causale sul primo 80% del file di byte mappato in memoria. La validazione usa la prima finestra del restante 20%. Per la valutazione reale separare documenti interi. Il checkpoint contiene pesi FP32, due momenti Adam, architettura, digest, passo e conteggi di routing. Salvataggio ogni 100 passi e alla fine. Prevedere almeno 12 byte per parametro per pesi e momenti, oltre a gradienti, matrici di attenzione, attivazioni e copie temporanee. Scegliere dimensioni compatibili con l’host. Solo CPU, una testa causale per strato, senza distribuzione o importazione dei pesi di Qwen.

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
