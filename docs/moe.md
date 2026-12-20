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

## References / Riferimenti

- [Shazeer et al., Outrageously Large Neural Networks](https://arxiv.org/abs/1701.06538)
- [Fedus et al., Switch Transformers](https://arxiv.org/abs/2101.03961)
- [Qwen4-35B-A3B model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- [GGUF conversions](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF)
- [GPU memory policy](accelerators.md)
