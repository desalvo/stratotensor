# StratoTensor 0.1.0 RC20 · Collaudo su Rocky Linux 10 x86_64

## RC20 firmata sul canale Early

Su Rocky 10 x86_64 fare prima un backup di Studio. Per la prima installazione verificare [RPM di configurazione e chiave](../../rpm/README.md#dnf-firmato--signed-dnf--rocky-linux-10-x86_64). Con stratotensor-early già attivo, aggiornare la configurazione in una transazione separata. La versione 1-14 aggiunge il kit all’elenco dei pacchetti ammessi. Se il file .repo è stato personalizzato, esaminare il file .rpmnew e integrare la nuova voce mantenendo tutti i controlli di firma.

Per Strix Halo con il repository ROCm 7.2 configurato usare i comandi seguenti nell’ambiente di prova. DNF aggiorna i componenti presenti e aggiunge quelli mancanti. Per la sola CPU bastano stratotensor-studio-server e stratotensor-rc20. Su NVIDIA sono disponibili i tre plugin Studio equivalenti con suffisso -cuda e dipendenze CUDA 13.1. La campagna RC20 misura CPU, HIP e XDNA locale. CUDA resta fuori dal benchmark.

```bash
sudo dnf --refresh --best upgrade stratotensor-release-early
sudo dnf --refresh --best install stratotensor-studio-server stratotensor-rc20 \
  stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip \
  stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade
rpm -q stratotensor-release-early stratotensor-studio-server stratotensor-rc20
cmp /usr/libexec/stratotensor-{studio,rc20}/COMMIT
```

Verificare 0.early.N.rc20 per Studio e i plugin e 0.rc20.N per il kit. I due file COMMIT devono coincidere con la revisione pubblicata. Pianificare il riavvio dei servizi dopo l’aggiornamento e controllare il modello FLM attivo prima della misura.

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

## RC20 · Lettura del prompt e lavoro della NPU

Su gfx1151, `pairedPrefill` confronta tre processi avviati da zero con decodifica accoppiata e fusione durante la lettura del prompt. Solo quello centrale usa `STRATO_HIP_PAIRED_PREFILL=1`. Ogni gruppo di 32 thread condivide le attivazioni delle proiezioni gate e up compatibili su un massimo di quattro posizioni. La proiezione finale mantiene blocchi da otto posizioni. Verificare i contatori del kernel, gli identificativi dei token rispetto alla prova senza fusione, il posizionamento costante e lo scarto massimo del 10% fra i controlli. Su entrambe le domande il primo token deve arrivare almeno il 5% prima di ciascun controllo, il tempo totale deve diminuire e la velocità di decodifica può calare al massimo del 5%. GGML HIP resta il profilo predefinito.

Con `--diagnose`, leggere `digitExtraction` separatamente dalle otto prove JSON. Per ciascuno dei due esempi si confrontano JSON compatto e due cifre ASCII nell’ordine scaffale e scatola, in sequenza ABBA e con lo stesso limite di 16 token. Per il confronto dei tempi servono otto risposte esatte su connessioni SSE riutilizzate. Anche se tutte e quattro le coppie di cifre sono corrette, un controllo errato impedisce di dichiarare un vantaggio. La classificazione compatta può fermare una risposta già invalida. Una cifra valida richiede comunque la conferma finale. Dopo due turni GPU conclusi prima di ricevere contenuto da FLM, il profilo adattivo può evitare fino ad altre quattro chiamate entro la lunghezza minore osservata. La stima scade dopo 120 secondi. Le prove diagnostiche restano indipendenti.

## RC20 · Controlli di riferimento

In Studio scegliere **GPU answer + CPU message selection (local)** con Qwen3 4B o Qwen4 35B, otto thread e il plugin GGML HIP compatibile. La CPU classifica la domanda e ordina per parole comuni fino a cinque messaggi precedenti dell’utente. Legge al massimo 320 caratteri per messaggio e restituisce solo le posizioni. La GPU genera una risposta sulla conversazione completa. Questa modalità non invia richieste a Lemonade. I profili NPU restano selezionabili separatamente.

Nel test completo, cercare `pairedFFN` nella prova Native HIP. Il riferimento iniziale conserva il percorso RC17 senza fusione. Il candidato è compreso fra due controlli con fusione. Su gfx1151 le proiezioni gate e up compatibili condividono la lettura delle attivazioni con accumulatori separati in doppia precisione. Servono esecuzione osservata, stessi identificativi dei token, posizionamento e controlli stabili, decodifica più veloce di almeno il 5% su entrambe le domande, tempo totale inferiore e aumento massimo del 5% sul primo token. I profili predefiniti restano invariati.

Per i lavori indipendenti, `queue` confronta due richieste per dispositivo in serie e con una coda FIFO per ciascun motore residente. Le tre coppie alternano l’ordine. Per raccomandare lo scheduler occorrono risultati identici, attività dei client, sovrapposizione di tutte le richieste, guadagno minimo del 5% anche togliendo le pause seriali e costo aggiuntivo massimo del 10% sulle richieste GPU in ogni coppia. Il risultato riguarda il completamento del gruppo.

Con `--diagnose`, `extraction` confronta istruzioni brevi e standard per estrarre scaffale e scatola da due esempi fissi in ordine ABBA. Controllare le otto risposte JSON e il tempo al primo contenuto su connessioni SSE riutilizzate. Una risposta errata, malformata o a freddo impedisce di concludere che la latenza sia migliorata. `serviceCpuUs` misura microsecondi di CPU del cgroup Lemonade. I valori assenti rimangono nulli. Il tempo CPU del servizio, i comandi globali e la sovrapposizione delle richieste non identificano il singolo client GPU o NPU.

## RC20 · Una generazione e una conversazione di quattro turni

Lasciare solo qwen3-0.6b-FLM caricato localmente su XDNA2. Con Qwen3 4B e Qwen4 35B Q4_K_M installati e otto thread CPU disponibili, eseguire le tre prove brevi. Il kit RC20 sostituisce i kit di prova RC11–RC18 precedenti.

```bash
sudo stratotensor-rc20-bench --diagnose > stratotensor-rc20.json
```

La prima prova confronta il tempo al primo contenuto SSE con limiti di 32, 16, 16 e 32 token. Ogni modello GPU genera tre risposte reali e riceve la stessa quarta domanda in due controlli GPU, due prove incrementali e due prove di contesto. Altri due turni provano la politica adattiva usando solo tempi e accettazioni. La GPU genera una volta per prova. I controlli non forniscono testo alla bozza. Verificare identità dei token, risposta e arresto. Confrontare totalMs con controlMs. Per raccomandare la modalità incrementale entrambe le prove fisse devono accettare token e impiegare oltre il 2% in meno del controllo più veloce, inclusi verifica e ripristino MoE. Leggere a parte adaptive.rows, bypasses e ratio. Un turno di sola GPU non dimostra un contributo della NPU.

In stages si leggono preparazione, invio, attesa degli header, attesa del primo contenuto dopo gli header e completamento. Sono intervalli del client. prefillMs può sovrapporsi a questi intervalli. Resta nullo se il servizio non fornisce la durata numerica della singola richiesta. Controllare anche il trasporto e il riuso della connessione.

Nella RC16 il modello MoE ha accettato un token per prova con anticipo, ma ha impiegato il 24,7% in più rispetto alla sola GPU. La RC20 avvia subito la GPU. Batch raggruppa quattro aggiornamenti FLM per il modello MoE e due per quello denso. Sono frammenti di testo. La GPU ripete la tokenizzazione e verifica ciascun token proposto. Prefix usa un breve prefisso della risposta in corso. Le due prove seguono l’ordine ABBA.

Il test del backend usa un messaggio sintetico fisso. Verifica modello NPU, identità del servizio locale e socket su loopback. Se i controlli riescono, esegue una richiesta tramite proxy, due richieste dirette a FLM e una finale tramite proxy. Altrimenti segnala il percorso indisponibile o misura il solo proxy. Controllare parità, riuso effettivo della connessione e token già in cache. Il prefill deriva da usage.prefill_duration_ttft in secondi convertiti in millisecondi o da timings.prompt_ms. Rimane nullo in assenza di misure. Non sommarlo alla durata complessiva.

Independent ripete il classificatore della RC16. Hybrid tratta sulla CPU due richieste esplicite e ne affida due indirette a FLM con controllo CPU, in entrambe le modalità di esecuzione. Ogni coppia comprende una risposta GPU e la preparazione del messaggio successivo. Confrontare anche il costo della sola preparazione CPU. Una correzione locale viene contata separatamente e impedisce di attribuire il guadagno alla NPU. Il riferimento rimane la sola GPU. ClientVisibility distingue limiti di accesso, dispositivo privo di campi DRM e assenza di contatori del motore. Un dispositivo aperto, un processo attivo o un contatore globale non provano il lavoro del singolo client.

Controllare alignedAt, sourceAfter, anchorWidth, missedAnchors e halted. Il motore cerca prima il prefisso intero e poi una corrispondenza univoca degli ultimi 3–12 token GPU. La GPU verifica ogni proposta. La NPU può generare al massimo 48 token per la bozza. Se ha già inviato dati al verificatore deve confermare l’arresto anticipato. Un valore nullo di acceptanceRate indica assenza di proposte.

Studio classifica la domanda e la inserisce in locale. La NPU restituisce una o due cifre distinte per i messaggi precedenti oppure 0 per nessuno, entro 12 token. Il formato JSON precedente resta valido. selectionFormat identifica la forma della risposta senza mostrarne il contenuto. Nel caso dell’osservatorio sono attesi 3 e 4. Il messaggio 2 riguarda la mensa. Leggere separatamente relevance e selectionIssue. Una selezione scartata non permette di valutare la pertinenza. Il rapporto esclude domande, risposte, identificativi di processo e testo della NPU.

Leggere activityEvidence e clientCounters insieme a deviceWindow. Il kit campiona l’attività complessiva della GPU e i comandi XDNA agli estremi della prova e ogni 100 ms circa. Con intervalli mancanti la correlazione rimane indeterminata. Anche con controlli privi di attività XDNA, coincidentIntervals non dimostra l’attribuzione o la simultaneità a livello di ciclo. Valutare a parte performance. Conservare il JSON anche con codice 2.

## Ripetere le sette prove sugli acceleratori

Dopo l’aggiornamento DNF controllare i due file COMMIT, pianificare il riavvio dei servizi e verificare che qwen3-0.6b-FLM sia l’unico modello residente su XDNA2. Servono almeno otto thread disponibili. Usare il comando della RC20.

```bash
sudo stratotensor-rc20-bench --accelerators-only > stratotensor-rc20-accelerators.json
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
sudo dnf install ./stratotensor-rc20-*.x86_64.rpm
```

Per misurare gli acceleratori su Strix Halo utilizzare un ambiente libero da altre richieste, con ROCm 7.2.4, accesso a KFD e al nodo render AMD, XDNA2 e Lemonade locale su 127.0.0.1 porta 13305. Lasciare un solo modello FLM già caricato sulla NPU. La prova della singola risposta assistita richiede qwen3-0.6b-FLM e otto thread disponibili. Il comando usa solo l’inferenza locale e i pesi presenti, senza scaricarli, caricare modelli in Lemonade o riavviare servizi.

## Un solo comando

```bash
sudo stratotensor-rc20-bench > stratotensor-rc20-full.json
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

I due JSON nell’archivio sono controlli di CI su CPU. Per rimuovere solo il kit usare `sudo dnf --noautoremove remove stratotensor-rc20`.
