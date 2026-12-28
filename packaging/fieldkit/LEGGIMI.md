# StratoTensor 0.1.0 RC14 · Collaudo su Rocky Linux 10 x86_64

## RC14 firmata sul canale Early

Su Rocky 10 x86_64 fare prima un backup di Studio. Per la prima installazione verificare [RPM di configurazione e chiave](../../rpm/README.md#dnf-firmato--signed-dnf--rocky-linux-10-x86_64). Con stratotensor-early già attivo, aggiornare la configurazione in una transazione separata. La versione 1-8 aggiunge il kit all’elenco dei pacchetti ammessi. Se il file .repo è stato personalizzato, esaminare il file .rpmnew e integrare la nuova voce mantenendo tutti i controlli di firma.

Per Strix Halo con il repository ROCm 7.2 configurato usare i comandi seguenti nell’ambiente di prova. DNF aggiorna i componenti presenti e aggiunge quelli mancanti. Per la sola CPU bastano stratotensor-studio-server e stratotensor-rc14. Su NVIDIA sono disponibili i tre plugin Studio equivalenti con suffisso -cuda e dipendenze CUDA 13.1. La campagna RC14 misura CPU, HIP e XDNA locale. CUDA resta fuori dal benchmark.

```bash
sudo dnf --refresh --best upgrade stratotensor-release-early
sudo dnf --refresh --best install stratotensor-studio-server stratotensor-rc14 \
  stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip \
  stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade
rpm -q stratotensor-release-early stratotensor-studio-server stratotensor-rc14
cmp /usr/libexec/stratotensor-{studio,rc14}/COMMIT
```

Verificare 0.early.N.rc14 per Studio e i plugin e 0.rc14.N per il kit. I due file COMMIT devono coincidere con la revisione pubblicata. Pianificare il riavvio dei servizi dopo l’aggiornamento e controllare il modello FLM attivo prima della misura.

## RC14 · Una generazione e una conversazione di quattro turni

Lasciare solo qwen3-0.6b-FLM caricato localmente su XDNA2. Con Qwen3 4B e Qwen4 35B Q4_K_M installati e otto thread CPU disponibili, eseguire le tre prove brevi. I kit RC11, RC12 e RC13 possono restare installati.

```bash
sudo stratotensor-rc14-bench --diagnose > stratotensor-rc14.json
```

La prima prova confronta il tempo al primo contenuto SSE con limiti di 32, 16, 16 e 32 token. Ogni modello GPU risponde a tre domande prefissate e riceve la stessa quarta domanda in due controlli e quattro prove. Confrontare le due prove incrementali con entrambi i controlli GPU. Leggere tokenParity, targetRuns, totalMs, accepted e incrementalRatio. Il totale include la verifica e l’eventuale ripristino dello stato MoE. Il controllo separato non fornisce testo alla bozza. Per raccomandare la modalità incrementale entrambe le prove devono accettare token e impiegare oltre il 2% in meno del controllo più veloce. Se FLM resta indietro è possibile che non venga accettato alcun token. Confrontare i tempi della stessa esecuzione perché la domanda della RC13 era diversa.

Le due prove di contesto devono riconoscere una richiesta di sintesi e i due messaggi sull’osservatorio, scartando quello sulla mensa. Leggere correctIntents, relevantSelections, precision e recall. Questa prova non dimostra la pertinenza in altre chat. Il rapporto esclude domande, risposte, identificativi dei processi e testo generato dalla NPU.

In deviceWindow leggere i campioni globali di attività GPU e i comandi XDNA inviati e completati durante la prova, con intervalli di circa 100 ms. coincidentIntervals conta i campioni di GPU occupata con progressi XDNA dall’ultima lettura. Non dimostra l’attribuzione al processo o l’esecuzione hardware simultanea. Contatori mancanti, assenza di proposte accettate o selezione incompleta mantengono lo stato parziale. Conservare il JSON anche con codice 2.

## Ripetere le sette prove sugli acceleratori

Dopo l’aggiornamento DNF controllare i due file COMMIT, pianificare il riavvio dei servizi e verificare che qwen3-0.6b-FLM sia l’unico modello residente su XDNA2. Servono almeno otto thread disponibili. Il kit RC11 può restare installato. Usare il comando della RC14.

```bash
sudo stratotensor-rc14-bench --accelerators-only > stratotensor-rc14.json
```

Con Qwen3 4B e Qwen4 35B Q4_K_M installati si eseguono sette prove. Si evitano le lunghe misure separate su CPU, HIP e CPU+GPU. La prova a tre include ancora una richiesta breve sulla CPU. Per limitare il confronto a un modello aggiungere `--model Qwen4-35B-A3B-Q4_K_M`. Per l’intera campagna omettere `--accelerators-only`.

Nella prova della singola risposta, `metrics.adaptive` contiene il confronto ordinario e i motivi delle esclusioni. Il confronto aggiuntivo `bounded-probe` chiede a FLM di disattivare il ragionamento e limita ogni flusso ausiliario a 32 token anche se il primo confronto ha escluso la NPU. Il provider può ignorare l’opzione. Entrambi i confronti verificano la risposta e gli identificativi dei token della GPU. Se mancano le proposte, il contributo della NPU resta da dimostrare. Conservare il JSON anche con codice 2.

Con sudo e i due utenti di servizio presenti, un lettore separato eseguito come lemonade invia il tempo aggregato di lemond.service tramite un socket privato. L’inferenza resta affidata a stratostudio. Senza sudo si vedono solo i contatori accessibili all’utente. Gli stati sono active, cycles, idle, missing e changed. I cicli del client GPU indicano attività senza fornire una durata in nanosecondi. I picchi di sistema e i comandi globali del dispositivo restano distinti dai contatori di processo.

## Archivio autonomo della CI

Questo RPM di prova affianca Studio. Installa il comando e i suoi eseguibili privati. Non installa servizi, driver, runtime ROCm o modelli. Non configura repository. Il pacchetto è privo di firma di produzione. Verificare anche la provenienza dell’archivio e la revisione del workflow prima di usarlo.

## Preparazione

Estrarre l’archivio in una directory vuota. Da quella directory, in un ambiente di collaudo autorizzato, verificare gli hash e installare il solo RPM locale.

```bash
sha256sum --strict -c SHA256SUMS
sudo dnf install ./stratotensor-rc14-*.x86_64.rpm
```

Per misurare gli acceleratori su Strix Halo utilizzare un ambiente libero da altre richieste, con ROCm 7.2.4, accesso a KFD e al nodo render AMD, XDNA2 e Lemonade locale su 127.0.0.1 porta 13305. Lasciare un solo modello FLM già caricato sulla NPU. La prova della singola risposta assistita richiede qwen3-0.6b-FLM e otto thread disponibili. Il comando usa solo l’inferenza locale e i pesi presenti, senza scaricarli, caricare modelli in Lemonade o riavviare servizi.

## Un solo comando

```bash
sudo stratotensor-rc14-bench > stratotensor-rc14.json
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

I due JSON nell’archivio sono controlli di CI su CPU. Per rimuovere solo il kit usare `sudo dnf --noautoremove remove stratotensor-rc14`.
