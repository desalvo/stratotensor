# StratoTensor 0.1.0 RC11 · Collaudo su Rocky Linux 10 x86_64

Questo RPM di prova affianca Studio. Installa il comando e i suoi eseguibili privati. Non installa servizi, driver, runtime ROCm o modelli. Non configura repository. Il pacchetto è privo di firma di produzione. Verificare anche la provenienza dell’archivio e la revisione del workflow prima di usarlo.

## Preparazione

Estrarre l’archivio in una directory vuota. Da quella directory, in un ambiente di collaudo autorizzato, verificare gli hash e installare il solo RPM locale.

```bash
sha256sum --strict -c SHA256SUMS
sudo dnf install ./stratotensor-rc11-*.x86_64.rpm
```

Per misurare gli acceleratori su Strix Halo utilizzare un ambiente libero da altre richieste, con ROCm 7.2.4, accesso a KFD e al nodo render AMD, XDNA2 e Lemonade locale su 127.0.0.1 porta 13305. Lasciare un solo modello FLM già caricato sulla NPU. La prova della singola risposta assistita richiede qwen3-0.6b-FLM e otto thread disponibili. Il comando usa solo l’inferenza locale e i pesi presenti, senza scaricarli, caricare modelli in Lemonade o riavviare servizi.

## Un solo comando

```bash
sudo stratotensor-rc11-bench > stratotensor-rc11.json
```

La shell apre il file nella directory corrente. Usare un nome libero per conservare i risultati precedenti. L’avanzamento va al terminale. Da root il comando passa all’utente stratostudio, oppure a nobody se Studio è assente. I processi di prova lavorano senza privilegi e usano directory temporanee private. L’account deve poter leggere i pesi e accedere ai dispositivi.

La ricerca automatica usa /var/lib/stratotensor-studio/.stratotensor-trial. Con `--state` si può indicare un percorso assoluto diverso. Per limitare la prova aggiungere `--model Qwen4-35B-A3B-Q4_K_M`, ripetibile. Il catalogo facoltativo `--catalog /percorso/assoluto/catalogo.json` supporta anche i set GGUF Local-* con hash e dimensioni, compresi 70B e 120B se compatibili e con memoria sufficiente. Ogni set usa la directory weights-ID sotto lo stato. I nomi locali sono oscurati nel report.

I limiti iniziali sono otto thread, 40960 MiB per la GPU e 7200 secondi per singola prova. Si possono regolare con `--threads`, `--budget-mib` e `--timeout`. Contano anche i limiti CPU e memoria del cgroup, la riserva e i limiti di Studio. Per il 4B nativo prevedere almeno 5,3 GiB liberi nella directory temporanea, per i modelli maggiori almeno lo spazio per la copia dei pesi e il margine di lavoro. Evitare di forzare un modello oltre la memoria disponibile. Con `--self-test` si esegue soltanto la prova CPU sintetica.

## Interpretazione

| Prova | Risultato da leggere |
|---|---|
| cpu-kernel, gpu-kernel | Parità numerica e tempi delle proiezioni sintetiche, separati dai token/s |
| cpu, gpu, cpu-gpu | Velocità mediana di generazione, attesa iniziale dove disponibile, distribuzione effettiva dei pesi e confronti a parità di risposta |
| npu | Velocità del modello FLM residente e attività osservabile |
| gpu-npu, cpu-gpu-npu | Richieste indipendenti in serie e in parallelo. stagedOverParallel maggiore di 1 indica un tempo inferiore eseguendo anche la CPU in contemporanea |
| gpu-npu-draft | Una sola risposta. Confrontare draftWallTps e gpuWallTps e controllare quanti token sono stati proposti e accettati |

Le prove native dense coprono Qwen3 4B, 8B, 14B e 32B Q4_K_M. Gli altri GGUF usano llama.cpp. Per le prove abbinate alla NPU occorre Qwen3-4B-Q4_K_M o Qwen4-35B-A3B-Q4_K_M. Dopo il riscaldamento si eseguono tre ripetizioni, quattro per modalità nella prova draft. Confrontare solo misure omogenee. I picchi dei sensori disponibili riguardano l’intero sistema. Se mancano i contatori del servizio, i tempi possono essere utili ma l’attività della NPU resta da confermare.

Il JSON stratotensor.fieldkit.v1 contiene il commit, i limiti e la lista results. Ogni prova riporta kind, model, status, reason, metrics, seconds e hostPeaks. I codici di uscita sono 0 per prove riuscite, 2 per risultati parziali con skipped o inconclusive, 1 per errori e 130 per interruzione durante una prova. Conservare il JSON anche con codice 2. Il kit non applica automaticamente eventuali ottimizzazioni.

I due JSON nell’archivio sono controlli di CI su CPU. Per rimuovere solo il kit usare `sudo dnf --noautoremove remove stratotensor-rc11`.
