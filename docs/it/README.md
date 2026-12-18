<p align="center"><img src="../../apps/web/assets/mark.svg" width="104" height="104" alt="StratoTensor"></p>

# StratoTensor

[English](../../README.md) · **Italiano** · [Manuale utente](../manuals/pdf/StratoTensor-0.1.0-user-guide.it.pdf) · [Manuale amministratore](../manuals/pdf/StratoTensor-0.1.0-admin-guide.it.pdf) · [Brochure](../manuals/pdf/StratoTensor-0.1.0-brochure.it.pdf) · [Manuale di architettura](../manuals/pdf/StratoTensor-0.1.0-architecture.it.pdf)

StratoTensor esegue un modello linguistico sul tuo computer o su un server che gestisci direttamente. Dal browser puoi fare una domanda, controllare i brani usati per rispondere e conservare documenti e conversazioni nel tuo account. Lo stesso server si può gestire da terminale. Il progetto è distribuito con licenza [EUPL 1.2](../../LICENSE).

L’**anteprima 0.1.0** è destinata alle prove locali. L’edizione portatile mantiene in memoria un modello di chat e gestisce una generazione alla volta. In un [esperimento separato su CPU](../cpu-training.md#italiano) puoi insegnare a un piccolo Transformer a prevedere il carattere o il byte successivo di un tuo testo. Puoi misurare l’errore su un campione tenuto da parte, provare un completamento e confrontare l’aggiornamento di tutti i pesi con l’adattamento di una base congelata. Il modello di chat rimane invariato.

Se ti serve un numero preciso, puoi leggerlo direttamente dalla fonte. In Chat inserisci una frase letterale come `La stazione 11 ha {value} sensori`. Con RAG abilitato, Studio restituisce il numero e la sua posizione solo se trova una singola corrispondenza nei documenti attivi. Questa operazione non consuma token del modello.

Un client esterno può [conversare con il server tramite POST /api/chat](../ollama.md) usando il formato testuale di Ollama, con risposta completa o in streaming.

## Prima conversazione

Estrai il [kit portatile](../../packaging/trial/LEGGIMI.md) per il tuo sistema operativo in una nuova directory. Dalla cartella `StratoTensor`, con Python 3.11 o successivo, Node.js 20 o successivo e curl installati, esegui questi comandi come utente ordinario.

```sh
./Start.command --download --ask "Qual è la capitale d’Italia?"
./Start.command --self-test
./Start.command
```

Il primo comando scarica una versione precisa di SmolLM2-135M-Instruct Q4_K_M e ne verifica l’integrità. Il secondo esegue una prova con dati temporanei. Il terzo avvia Studio su [127.0.0.1:8765](http://127.0.0.1:8765/web/). Imposta la password iniziale di `admin`, accedi e apri **Chat**. Per un server Linux remoto mantieni il servizio in ascolto su loopback e usa il tunnel SSH descritto nella [guida al server](../../packaging/trial/LEGGIMI.md). Prima di aggiornare un’installazione esistente crea un [backup cifrato](../recovery.md).

## Come nasce una risposta

Immagina di voler verificare per quanti giorni il laboratorio conserva i backup. Abilita RAG in **Plugins**, importa il regolamento in **Knowledge** e attivalo in **Chat**. Cerca “conservazione”, controlla il paragrafo e includilo nella domanda. Il [servizio di ricerca](../rag.md) consulta i documenti accessibili al tuo account. Sei tu a scegliere quali estratti inviare al modello. Un riferimento come [S1] identifica un brano fornito. Confrontalo con la risposta, soprattutto quando contiene date o quantità.

Il server verifica la sessione e prepara la conversazione. Gli strumenti Rust leggono i tensori GGUF supportati e convertono il testo in token. Il motore C++ elabora la domanda, conserva in memoria chiavi e valori del meccanismo di attenzione e genera la risposta un token alla volta. Studio mostra il testo man mano che arriva e salva nel tuo account gli scambi completati. La [guida alle aree di lavoro](../workspaces.md) spiega come esportare una conversazione o condividerne una copia in sola lettura.

La **memoria personale** parte disattivata. In **Chat → Personal memory → Manage memory** puoi usare solo le note salvate oppure attivare la modalità adattiva. Scrivi «Preferisco risposte brevi», attendi che la risposta sia completa e apri una nuova conversazione. Studio potrà fornire questa preferenza al modello. Puoi correggere o eliminare una nota, sospendere la memoria per una chat o cancellare tutto. La [guida alla memoria](../personal-memory.md#italiano) spiega come avviene la selezione e perché è bene rileggere una risposta prima di condividerla.

## Prestazioni misurate

La velocità con cui appaiono le parole e l’attesa prima che inizi la risposta sono due misure diverse. Nel [confronto sulla stessa CPU](../../.handoff/early.40.md), un Intel Xeon 6975P-C, StratoTensor ha generato più token al secondo sulle risposte brevi. Con 192 token in ingresso, llama.cpp ha restituito prima il primo token.

| Mediana sullo stesso server | StratoTensor early.40 | llama.cpp |
|---|---:|---:|
| Generazione di risposte brevi, token/s ↑ | 205,12 | 136,87 |
| Attesa del primo token con 192 token in ingresso, ms ↓ | 296,09 | 262,80 |
| Otto domande sullo stesso documento, ms ↓ | 710,21 | 818,27 |

Entrambi usavano SmolLM2-135M-Instruct Q4_K_M con due thread CPU e un contesto di 256 token. I tempi escludono caricamento del modello, ricerca e tokenizzazione. StratoTensor comunicava tramite pipe, llama.cpp via HTTP su loopback. Quattro risposte brevi su sei erano identiche. Su queste quattro il rapporto mediano tra le velocità di generazione misurate a coppie è stato **1,47×**. Sul documento coincidevano tutte e otto le risposte. Il confronto riguarda questo modello e questa macchina. Per Ollama e vLLM mancano misure equivalenti.

Una [prova separata su ARM64](../../.handoff/portable.md) ha confrontato due versioni di StratoTensor sulla stessa macchina, con lo stesso modello, due thread, calcolo scalare digit16 e un contesto di 512 token. I tempi mediani di quattro coppie di prove alternate a caldo comprendono l’elaborazione dell’ingresso e otto token generati. Sono esclusi il caricamento del modello e la tokenizzazione.

| Ingresso | Versione precedente `5b03ef6` | Versione ottimizzata `dd325b1` |
|---|---:|---:|
| 5 token | 1.236,88 ms | 411,55 ms |
| 16 token, testo multilingue | 2.295,24 ms | 576,42 ms |
| 161 token, elenco di stazioni | 16.383,16 ms | 3.209,23 ms |

Le due versioni hanno generato sequenze di token identiche sui tre ingressi. **Entrambe hanno sbagliato i due quesiti numerici di una prova separata.** Il [protocollo di misura](../../benchmarks/README.md) distingue velocità, parità dei risultati e correttezza delle risposte. Queste misure precedono l’introduzione della memoria personale e ne escludono il costo.

### Effetto della memoria personale

In [quattro coppie di richieste](../../.handoff/personalization.md), SmolLM2 ha riportato il nome di fantasia corretto quattro volte con la memoria personale attiva e mai con la memoria sospesa. Ha sempre aggiunto altre parole, quindi nessuna risposta ha rispettato il formato esatto. L’aumento mediano è stato di 134 ms per richiesta, incluse le differenze nella lunghezza del testo, nella generazione e nel salvataggio. Il campione è troppo piccolo per prevedere la latenza generale della chat.

### Apprendere una sequenza breve

In una [prova su CPU](../../.handoff/cpu-training.md) un modello a caratteri con 1.464 parametri ha appreso la sequenza `abac `. Abbiamo poi cambiato l’ordine in `acab `. Dopo 60 passi di adattamento, aggiornando tutti i pesi l’errore di validazione è sceso da 3,105 a 0,067. LoRA ha aggiornato 130 parametri e raggiunto 0,311. Con la base congelata a 4 bit è passato da 3,156 a 0,479. Un errore più basso indica una previsione migliore del carattere successivo su questo campione. Gli adattatori hanno modificato meno pesi, mentre l’aggiornamento completo ha dato la previsione più precisa. La prova riguarda una sequenza ripetuta in un contesto di 16 token. Non consente di stimare le prestazioni di un modello conversazionale.

## Hardware e sistemi operativi

| Ambiente | Utilizzo e verifiche |
|---|---|
| Linux x86-64 e ARM64 | Inferenza su CPU e Studio portatile provati su Ubuntu 24.04. La prova su CPU è riuscita anche in un container Rocky Linux 10.3. I pacchetti DEB e RPM sono in anteprima. |
| macOS 15 su Apple Silicon | Chat e ricerca documentale provate su CPU ARM64. L’accelerazione Metal resta da qualificare. |
| Windows x64 | La CI verifica il motore nativo e il lettore di modelli Rust. Il kit portatile di Studio è destinato a Linux e macOS. |
| AMD Ryzen AI Max+ 395 con Radeon 8060S e Ryzen 9 7940HS con Radeon 780M | Linux riconosce gfx1151 e gfx1103 e può provare le proiezioni sperimentali HIP. Dove i driver forniscono i contatori, si può osservare l’attività XDNA. Il modello non esegue calcoli sulla NPU. |
| NVIDIA DGX Spark | Su Linux ARM64 il programma di avvio riconosce GB10 e può provare le proiezioni CUDA. Serve ancora una verifica su hardware fisico. |
| Raspberry Pi 5 / CM5 e Proxmox LXC | Le prove generiche su ARM64 e sui container Linux sono un punto di partenza. Restano da misurare le prestazioni sulle schede e da verificare l’accesso agli acceleratori nei container non privilegiati. |

Su Linux `./server.sh detect` mostra i dispositivi visibili. La selezione automatica controlla gli strumenti disponibili, la parità numerica e i tempi di generazione effettivi. Per scegliere la GPU richiede un risparmio superiore al 5% sulla somma dei tempi mediani delle prove. Se una verifica fallisce, resta disponibile la CPU. La [guida per Linux e Proxmox](../../packaging/trial/LEGGIMI.md) descrive i prerequisiti.

## Compilazione del motore nativo

Dalla directory dei sorgenti, con CMake 3.20 o successivo, un compilatore C e un compilatore C++20, esegui i seguenti comandi.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

La [descrizione dell’architettura](../architecture.md) spiega come funziona il motore. Per installare il server consulta le guide al [servizio nativo](../native-server.md), agli [account](../accounts.md) e alla [distribuzione](../distribution.md). Prima dell’uso verifica le [indicazioni di sicurezza](../SECURITY.md) e le [licenze dei componenti](../../compliance/licenses.md). I pesi dei modelli e gli SDK esterni mantengono le rispettive licenze.
