# Native GPU stability · RC2 and RC3

## Packed projections for larger models

The native HIP and CUDA decoder can now benchmark wave32 against the existing 128-thread projection for a group of Q4_K, Q5_K and Q6_K matrices. Previously a single Q5_K matrix excluded the whole group from that choice. A Q5_K block stores 256 weights in 176 bytes. A lane can load the fifth bits of its eight values in a single byte. The grouped gfx1151 implementation reuses that byte, four packed low bytes and the block multipliers. The optional HIP pipeline and fused SwiGLU paths use the same decoder. A group containing Q5_K retains FP64 accumulation even when a lower precision policy is requested. Existing controls for wave32, grouped lanes, the pipeline and fusion still apply.

The single-position decoder borrows the input through synchronous readback. On gfx1151, once a mapped result is synchronized, each output column is copied directly to storage owned by the caller. A 16-position pair of 9,728-row projections avoids an intermediate allocation and copy of 1,245,184 bytes per call. Calibration still keeps its separate reference. An unavailable mapping uses the existing device transfer path. These are host buffer sizes. They do not measure throughput or change the device admission budget.

## Reproduction and limits

Run `ctest --test-dir build -R hip_quant_host_parity --output-on-failure` after the normal build. The host test checks all eleven scalar layouts, Q5_K lane values against independent block expansion, pipelined and tiled partial sums, short tails, mixed precision exclusions, output ownership and incorrect lengths. Follow [hardware qualification](rc-hardware.md) with the matching device, tested revision and trusted weights. The native projection benchmark additionally compares mixed Q5_K groups at 1, 3, 7, 9, 15 and 16 positions on the selected hardware. Compare full token sequences, time to first token and steady decode with the same model revision, context, thermal conditions and workload. The old [gfx1151 results](benchmarks-gfx1151.md) describe their original builds. No new device rate follows from host checks or cross-compilation. Separate ggml, llama.cpp and NPU workers use their own paths.

## Proiezioni native e stabilità

Il decoder nativo HIP e CUDA può confrontare wave32 con il calcolo a 128 thread anche per gruppi misti Q4_K, Q5_K e Q6_K. Prima bastava una matrice Q5_K per escludere l’intero gruppo. Il blocco Q5_K contiene 256 pesi in 176 byte. Per gli otto pesi assegnati a una linea di calcolo servono quattro byte con i bit bassi e un byte con i bit alti. Su gfx1151 il percorso raggruppato riusa questi dati e i moltiplicatori del blocco. La pipeline opzionale e SwiGLU fusa condividono la decodifica. Se il gruppo contiene Q5_K, gli accumulatori restano FP64 anche quando è richiesta una precisione ridotta. Restano validi i controlli esistenti per wave32, raggruppamento, pipeline e fusione.

Durante la generazione il decoder legge l’ingresso senza duplicarlo e attende il risultato prima di restituire il controllo. Su gfx1151, dopo la sincronizzazione, i risultati mappati raggiungono direttamente le colonne di proprietà del chiamante. Per due proiezioni da 9.728 righe e 16 posizioni si evitano un’allocazione e una copia intermedia di 1.245.184 byte per chiamata. La calibrazione conserva il riferimento separato. Se la mappatura non è disponibile resta il trasferimento tradizionale. Il limite di memoria del dispositivo rimane invariato.

Il comando CTest indicato sopra controlla gli undici formati, i pesi Q5_K rispetto all’espansione indipendente, le somme parziali, le code incomplete, le esclusioni di precisione, l’indipendenza dei risultati e i limiti di lunghezza. La [prova fisica](rc-hardware.md) aggiunge i gruppi misti Q5_K con 1, 3, 7, 9, 15 e 16 posizioni. Confrontare i token, il tempo al primo token e la velocità di generazione a parità di pesi, contesto, carico e condizioni termiche. Le misure gfx1151 precedenti restano legate alle versioni originarie. La compilazione e le prove CPU non misurano il guadagno su GPU. I processi ggml, llama.cpp e NPU seguono percorsi separati.

## Last-layer prefill / Prefill dell’ultimo strato

In the exact tiled decoder the last layer must retain every key and value. The model consumes just the last residual to predict the first generated token. Earlier tiles therefore project K and V only in that layer. The last tile retains its grouped QKV projection and the exact rotary position of its final query. Only this query runs through attention, the output projection and the feed-forward block. For a 1,016-token prompt the final layer retains 1,016 K/V pairs and projects eight queries in the last tile. It evaluates one attention row and one feed-forward position. Other layers remain unchanged. Mixed-precision trials and fused prefill keep the full computation to preserve their calibration and activation paths. Set `STRATO_GPU_PRUNE_PREFILL=0` before starting a fresh native worker for the unpruned comparison. The `decoder_reference` CTest compares full logits, generated IDs, the next cache-dependent step, position counts and reset across thirteen prompt lengths in both scalar and hybrid attention.

Nel decoder a blocchi con precisione esatta, l’ultimo strato deve conservare ogni chiave e valore. Per prevedere il primo token generato serve solo l’ultimo residuo. I blocchi precedenti calcolano quindi solo K e V in questo strato. L’ultimo blocco mantiene la proiezione QKV raggruppata e la posizione rotativa dell’ultima query. Con 1.016 token, l’ultimo strato conserva 1.016 coppie K/V e proietta otto query nell’ultimo blocco. Esegue attenzione e rete feed-forward sulla sola posizione finale. Gli altri strati restano invariati. Si mantiene il calcolo completo con precisione mista o prefill fuso, per conservare i percorsi di calibrazione e attivazione. Per il confronto avviare un nuovo processo nativo con `STRATO_GPU_PRUNE_PREFILL=0`. La prova `decoder_reference` confronta tutti i logit, i token, il passo successivo con la cache, i conteggi e l’azzeramento su tredici lunghezze con attenzione scalare e ibrida.

## RC4 · Projection ownership and partial offload

HIP and CUDA release a projection's packed CPU copy only after successful synchronous upload. Embeddings and CPU spillover remain accessible. The new `device_only_weight_payload_bytes` counter is bounded by the device weight total. Studio reports this as `deviceOnlyWeightBytes`. This is a logical weight count. Host RSS, driver allocation and UMA peak still require independent measurement. Existing admission limits remain in place.

Compatible adjacent matrices share a tiled dispatch in partially offloaded QKV groups. Mixed precision calibration retains the original order. The 128-thread Q4_K and Q5_K kernel shares scale decoding across paired elements. Adaptive lane8 selection also covers gfx1103 and sm_86, sm_89 and sm_120. Disable the grouped candidate with `STRATO_HIP_LANE8=0`. Host arithmetic and cross-compilation alone provide no device timing.

## RC4 · Pesi e trasferimento parziale

Dopo un trasferimento sincrono riuscito, HIP e CUDA rilasciano la copia CPU della matrice di proiezione. Restano disponibili embedding e matrici sulla CPU. Studio riporta in `deviceOnlyWeightBytes` i byte logici dei pesi presenti soltanto sul dispositivo. RSS, allocazioni del driver e picco UMA vanno misurati separatamente. Restano invariati i limiti di ammissione.

Con QKV ripartite fra CPU e GPU, le matrici adiacenti compatibili condividono l’invio a blocchi. La calibrazione a precisione mista mantiene l’ordine precedente. Il kernel Q4_K e Q5_K a 128 thread condivide la decodifica delle scale. Il confronto adattivo lane8 comprende anche gfx1103 e sm_86, sm_89 e sm_120. Per escludere questa variante usare `STRATO_HIP_LANE8=0`. I tempi su dispositivo richiedono prove fisiche.

## RC5 · HIP field controls / Confronti HIP

The fixed-count trials in `tools/hip_field.py` turn off last-layer prefill pruning for the duration of each trial. The accurate and fused paths must count the same projections. The command restores the previous setting after the trial. Studio defaults are unchanged.

Nelle prove di `tools/hip_field.py` con conteggio fisso si disattiva temporaneamente il salto di alcune proiezioni dell’ultimo strato. Il percorso accurato e quello con operazioni fuse devono contare le stesse proiezioni. A fine prova si ripristina il valore precedente. Le impostazioni di Studio restano invariate.

## RC6–RC8 · Native prefill with partial offload

In exact mode, HIP and CUDA can submit Q and V together when K stays on the CPU. They must share a context and fit the output workspace. The decoder restores Q, K and V to their original slots. Mixed precision calibration keeps its call order. The physical benchmark checks the launch count and all three outputs.

The CPU now unpacks each weight block once for up to four prompt positions on the submitting thread. Single-token projections keep their previous path. Unfused SwiGLU updates the gate in place and releases the other projection before the down projection. At 16 positions and 27,648 hidden units, it avoids copying 1,769,472 bytes per feed-forward call. This is a count of activation bytes, independent of the weight budget.

For an additional device trial, start a fresh native worker with `STRATO_GPU_WIDE_PREFILL=1`. On eligible Q4_K, Q5_K and Q6_K groups of 9–16 positions the tuner can also test the 16-position kernel. This candidate remains enabled by default on gfx1151. Other targets require opt-in. Use `STRATO_GPU_WIDE_PREFILL=0` for the control. Keep `STRATO_GPU_WAVE32` enabled for both trials. Compare identical prompts and weights as described in [hardware qualification](rc-hardware.md).

## RC6–RC8 · Prefill nativo con pesi ripartiti tra CPU e GPU

In modalità esatta HIP e CUDA possono calcolare Q e V con un solo lancio quando K rimane sulla CPU. Le due matrici devono condividere il contesto e rientrare nello spazio di uscita. Il decoder ripristina l’ordine Q, K, V. La calibrazione a precisione mista mantiene l’ordine delle chiamate. Il benchmark su dispositivo verifica il numero di lanci e le tre uscite.

Sul thread chiamante la CPU decodifica ogni blocco di pesi una volta per un massimo di quattro posizioni del prompt. Le proiezioni di un solo token restano invariate. La versione non fusa di SwiGLU aggiorna direttamente il vettore gate e libera l’altra proiezione prima di ridurre la dimensione. Con 16 posizioni e 27.648 unità intermedie evita la copia di 1.769.472 byte per chiamata feed-forward. Il conteggio riguarda le attivazioni ed è indipendente dal limite di memoria per i pesi.

Per estendere la prova su dispositivo, avviare un nuovo processo nativo con `STRATO_GPU_WIDE_PREFILL=1`. Per i gruppi compatibili Q4_K, Q5_K e Q6_K da 9 a 16 posizioni il confronto automatico include anche il kernel da 16 posizioni. Su gfx1151 questa variante resta attiva per impostazione predefinita. Sugli altri dispositivi occorre abilitarla. Per il controllo usare `STRATO_GPU_WIDE_PREFILL=0`. Mantenere attivo `STRATO_GPU_WAVE32` in entrambe le prove e confrontare gli stessi prompt e pesi secondo la [procedura su hardware](rc-hardware.md).

### CPU microbenchmark / Microbenchmark CPU

Run `build/strato_hip_quant_tests --spill` in a Release build. Each method gets one warmup, then nine timed calls in alternating order. Every output must equal the single-position reference. Local Linux x86-64, GCC 14.2, AVX2, one thread, synthetic 768 × 1,536 projection, 16 positions. Median milliseconds measure only the CPU portion of a partially offloaded projection. Device and full-model results require separate trials.

Eseguire `build/strato_hip_quant_tests --spill` dopo la compilazione Release. Dopo un riscaldamento per metodo si misurano nove chiamate per metodo a ordine alternato. Ogni uscita deve coincidere con il riferimento a posizione singola. Prova locale su Linux x86-64, GCC 14.2, AVX2, un thread, proiezione sintetica 768 × 1.536, 16 posizioni. Le mediane in millisecondi misurano solo il lavoro della CPU. Il dispositivo e il modello completo richiedono prove separate.

| Format / Formato | 16 × 1 (ms) | 4 × 4 (ms) |
| --- | ---: | ---: |
| Q4_0 | 8.206 | 3.118 |
| Q8_0 | 6.867 | 2.845 |
| Q4_K | 6.859 | 2.985 |
| Q5_K | 8.085 | 3.742 |
| Q6_K | 8.011 | 3.432 |
