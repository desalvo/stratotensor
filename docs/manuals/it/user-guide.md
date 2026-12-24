# StratoTensor Studio — Manuale utente
**0.1.0 · Edizione di sviluppo**

## 1. Introduzione
StratoTensor è una piattaforma di ricerca EUPL-1.2 per inferenza, RAG, ottimizzazione e training. Studio è un’anteprima web per desktop e dispositivi mobili. Le app mobili native sono previste.

## 2. Avviare Studio
Con stratotensor-studio-server early.12 o successivo apri http://127.0.0.1:8765/ o il sito HTTPS indicato dall’amministratore. Dopo il login si apre Overview. SmolLM2-135M Q4_K_M è pronto al primo avvio. Il pacchetto Rocky 10 x86_64 include anche il motore CPU per Qwen.

Anteprima grafica senza motore di inferenza
Dal repository, con Python 3 installato:
```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Aprire http://127.0.0.1:8765/web/. L'anteprima statica non dispone di autenticazione e non va esposta pubblicamente. Il servizio di controllo locale opzionale può fornire l'inventario hardware reale; consultare il manuale amministratore.

## 3. Area di lavoro
Overview riepiloga modelli, bozze di training e MCP e stato delle connessioni. Aprire il menu laterale per cambiare area e Settings per scegliere il tema. Un trattino o la dicitura offline indicano telemetria assente.

## 4. Modelli
In Models → Server models l’amministratore sceglie Qwen model & size e Quantization. Controlla la licenza, lo spazio e la RAM. Con Download to server i modelli grandi si scaricano in background. Per riprendere scegli di nuovo la stessa variante. Qwen4 35B-A3B richiede tre file. Dopo le verifiche scegli New chat o Benchmark. Download to device salva una copia nel browser. Delete from server elimina i pesi condivisi. Per Qwen3 4B Q4_K_M Device offre CPU nativa e GPU ibride verificate all’avvio. Digit16 usa 3,02 GiB extra.

In Chat scegli il modello. Con + allega al turno una foto PNG, JPEG o WebP oppure audio WAV o MP3 fino a 3 MiB sui modelli abilitati. Conferma l’invio al provider locale solo dopo aver verificato destinazione, cronologia, memoria ed estratti. In Chat options scegli dispositivo e thread CPU.

In Chat attiva tok/s per vedere le velocità di ingresso e risposta. ≈ include la prima decisione e n/a indica una misura assente. In Benchmarks scegli modello, dispositivo e thread. Run mixed suite misura tre chiamate dopo il riscaldamento, fino a 192 token per risposta. Solo il conteggio usa 32 token. RAG e MCP richiedono i rispettivi plugin e usano fonti di prova. Per MoE scegli Qwen4-35B-A3B e llama.cpp.

## 5. Chat e conoscenza
La bozza multimodale rimane nel browser. In Knowledge la credenziale dedicata serve solo in modalità singolo operatore. Inserire ID ed etichetta, caricare un file .txt UTF-8 o incollare il testo, controllarlo e premere Add or replace source (massimo 256 KiB).

Per una pagina pubblica autorizzata, inserire ID, etichetta e URL HTTP(S) e premere Fetch and index page. Refresh page rilegge l’URL finale dopo conferma. Reload source list aggiorna solo l’elenco locale. In Knowledge e Chat, Search in permette di cercare in una singola fonte. Cambiare fonte in Chat azzera la selezione degli estratti.

Per XLSX e ODS, in Spreadsheet source scegliere il file e indicare il nome esatto del foglio oppure lasciare il campo vuoto per tutti i fogli. Preview cells invia il file intero al servizio locale, inclusi i dati nascosti. Controllare i valori prima di scegliere Index reviewed cells. In Chat ogni estratto riporta foglio e celle. I risultati [cached] possono essere obsoleti.

Verificare URL, digest e intervalli Unicode. L’operatore può importare anche PDF, DOCX, PPTX, ODT e ODP locali. Nella sessione statica del browser i link e i documenti binari restano riferimenti. Evitare dati sensibili su sistemi non fidati.

Server applica il limite di risposta a ogni invio (inizialmente 512 token). Puoi scegliere 128, 512 o 1.024 token. Il contesto disponibile può ridurre la risposta. Solo la modalità singolo operatore richiede una credenziale separata. In Chat options scegli fino a tre estratti RAG per turno (6.000 byte). Verifica le citazioni. Stop scarta la risposta parziale. New chat azzera la cronologia corrente. Disconnect rimuove la credenziale. L’indice persistente non è cifrato.

## Account e documenti personali
Nella pagina di accesso scegli IT o EN. Inserisci nome utente e password. Se necessario, premi Aggiungi codice MFA. Per i provider esterni apri Accedi con SSO. Informativa privacy e Uso accettabile sono disponibili prima dell’accesso. Premi il nome accanto alla foto per aprire Account e disattivare Gravatar. Se abilitato, il server invia l’hash dell’email a Gravatar. Per utenti locali e LDAP, apri Security, inserisci la password e premi Start setup. Aggiungi la chiave privata nell’app di autenticazione e conferma con il codice a sei cifre. Usa Sign out a fine sessione.

Nella stessa scheda puoi aggiornare la pagina o tornare a Studio per 24 ore dall’accesso. Usa sempre lo stesso indirizzo. Per riaprire Studio anche dopo aver chiuso il browser, seleziona «Resta connesso per 7 giorni» all’accesso solo su un dispositivo personale. Il ripristino richiede i cookie e i dati del sito. Sign out termina la sessione.

In Knowledge puoi eliminare con Delete i documenti che hai caricato. Se sei amministratore, scegli Share su un tuo documento. Private lo riserva a te, All lo rende visibile a tutti e Selected permette di indicare persone e gruppi. Conferma con Save visibility.

In Chat options apri My RAG documents, spunta le fonti e premi Save selection. Ogni nuovo documento è disattivato anche per chi lo carica. Reload documents aggiorna l’elenco. Cerca e seleziona gli estratti per ogni messaggio. La revoca toglie il documento dalla selezione, ma i messaggi precedenti possono contenerne parti. Usa New chat per azzerare la cronologia.

## 6. Training e ottimizzazione
Dopo che l’amministratore ha abilitato Training in Plugins, apri Training, scegli Use example e premi Start CPU training. Jobs mostra l’errore di addestramento e la curva di validazione sull’ultimo quinto del testo, tenuto da parte. Al termine scrivi “alpha ” con lo spazio finale in Sample prefix e premi Generate sample. Per usare i tuoi dati carica un testo UTF-8 di almeno 96 caratteri e al massimo 32 KiB.

Stop job conserva l’ultimo passo salvato. Resume riparte da quel punto. Per confrontare i metodi crea un nuovo lavoro a partire da un tuo checkpoint completato. Continue aggiorna tutti i pesi. LoRA addestra piccoli adattatori sulla base originale o quantizzata. Download checkpoint salva un file JSON privato. Delete job elimina la copia sul server e i dati di addestramento. I modelli derivati e i vecchi backup possono conservare informazioni.

Questo piccolo modello CPU apprende sequenze brevi indipendentemente da Chat. Le configurazioni dei modelli grandi restano bozze locali. Optimization stima la dimensione dei pesi compressi escludendo cache KV e memoria di lavoro.

Per leggere un numero senza generazione attiva le fonti RAG in Chat options e salva la selezione. Apri Read a number directly from active documents e trascrivi le parole circostanti, ad esempio La stazione 11 ha {value} sensori. Controlla la frase e la posizione. Se ci sono più corrispondenze, precisa il testo.

## 7. Artefatti e agenti
Se il plugin Documents è attivo, premere Export reply sotto una risposta oppure aprire Artifacts e scegliere Export chat. Indicare il titolo e il formato, quindi premere Create document. Scegliere PDF per la stampa, DOCX o ODT per modificare il testo, PPTX o ODP per le diapositive, XLSX o ODS per il foglio di calcolo. Le tabelle delimitate da barre verticali o tabulazioni diventano celle di testo. Le formule restano testo. Scegliere TXT o Markdown per la trascrizione, HTML per la lettura offline, JSON per i messaggi ordinati e CSV per le tabelle. Il CSV antepone un apostrofo alle celle che potrebbero essere interpretate come formule.

Download scarica il file. Save to Library ne conserva una copia. Share file crea un link separato. Chi ha il link alla chat non riceve automaticamente i documenti esportati. Ogni esportazione riavvia il periodo di conservazione dei file della chat. Per testi oltre 48 KiB esportare le singole risposte.

Lo strumento locale esporta TXT, Markdown, HTML e JSON. Agents & MCP conserva bozze di configurazione.

## 8. Cluster e plugin
Le sezioni di pianificazione di Cluster, Plugins e Updates salvano preferenze locali, senza unire nodi, installare componenti o applicare aggiornamenti. Il manuale amministratore descrive i comandi sperimentali per worker firmati. Hardware distingue i dispositivi rilevati da quelli eseguibili se il servizio locale è connesso.

## 9. Privacy e risoluzione dei problemi
Preferenze e metadati delle bozze sono salvati localmente nel browser senza cifratura; rimuoverli da Settings. Le ricerche Hugging Face comportano richieste di rete avviate dall'utente. Se l'inventario manca, verificare servizio e porta locale. Se la ricerca modelli fallisce, verificare rete e limitazioni del browser. Segnalare commit, sistema operativo ed errore senza includere chiavi o dati privati.


## 10. Leggere le schermate della dashboard
Le schermate statiche mostrano Studio a 1440 × 1000 e 540 × 1100 pixel. Su schermi stretti apri il menu per navigare. I contatori a zero descrivono una sessione vuota.

## 11. File personali e condivisione

Library offre 5 GB iniziali per utente. Carica i file con Upload files. In Use in chat seleziona il testo e premi Attach per inviarlo al turno successivo. Knowledge richiede RAG o MCP attivo.

In Artifacts trovi chat e file temporanei. Save to Library conserva una copia oltre la scadenza, prevista dopo 7 giorni di inattività o a 20 GB globali. Eliminare il file conserva il testo della chat.

Share crea un link a un file o a tutti i turni già presenti nella chat. I turni successivi restano privati. Scegliere accesso con autenticazione o pubblico e impostare la durata. Chiunque raggiunga il servizio e conosca il link pubblico può aprirlo. Revoke invalida il link. Controllare le risposte prima di condividerle perché possono includere dati riservati.

## 12. Esempio pratico con una tabella

Chiedere al modello di preparare una tabella con le colonne Sede e Spazio. Per ottenere celle separate, chiedere barre verticali all’inizio e alla fine di ogni riga e tra le colonne. Un esempio di risposta è il seguente.

```text
| Sede   | Spazio |
| ------ | ------ |
| Roma   | 5 GB   |
| Torino | 8 GB   |
```

Sotto la risposta scegliere Export reply, indicare il titolo Quote per sede e scegliere XLSX oppure ODS. Premere Create document e Save to Library. Aprire Library, selezionare Use in chat accanto al file, controllare le celle e premere Attach. La cella B3 deve riportare 8 GB. Chiedere quindi quale sede abbia più spazio.

Per conservare anche la domanda e la seconda risposta, aprire Artifacts e scegliere Export chat accanto alla conversazione. Selezionare PDF e scaricare il file. Se il server non dispone di Poppler, la creazione e il download del PDF funzionano comunque. Per riutilizzare subito il testo nella chat scegliere DOCX o ODT.

## 13. Cercare anche in un’altra lingua

Con un account e il plugin RAG attivo, apri Chat options e salva le fonti in My RAG documents. Sotto Retrieval method trovi Keywords per termini esatti e codici, Semantic per concetti e Hybrid per combinare le due ricerche.

Prova con un file di testo che contiene “The Aster archive keeps backups for 17 days.” Attiva il documento e cerca “salvataggi giorni” in Hybrid. Il glossario italiano-inglese riconosce le due espressioni. Il server può anche usare un vocabolario locale specializzato.

Verifica il testo e la provenienza. Il valore cosine misura la somiglianza tra vettori. Una somiglianza elevata non garantisce la correttezza della risposta. Seleziona Include this excerpt e chiedi per quanti giorni si conservano le copie. Controlla se la risposta indica 17 giorni e se il riferimento [S1] rimanda all’estratto giusto.

Studio segnala l'assenza di riferimenti o numeri che non corrispondono agli estratti inviati. Con un solo estratto, per esempio, [S2] è un riferimento inesistente. Il testo originale resta invariato. Il controllo riguarda i numeri, quindi verifica anche il contenuto. Gli avvisi compaiono anche nelle nuove conversazioni salvate e condivise. I file scaricati mantengono il testo originale senza gli avvisi.

Se il sistema non riconosce i termini, prova Keywords. Per ridurre la selezione usa Search in. Se cambi metodo o modifichi la ricerca, seleziona di nuovo gli estratti.

## 14. Memoria personale

In Chat options → Personal memory → Manage memory scegli Use saved notes only per richiamare note esistenti o Adaptive per apprendere preferenze dopo una risposta completa. La memoria parte disattivata. Prova con «Preferisco risposte brevi» e apri una nuova chat. Sotto la risposta vedi quante note sono state usate.

Matching topic limita una nota a un progetto. General preference vale per tutti i temi. Puoi modificare o eliminare singole note. Pause for this chat sospende lettura e apprendimento nella chat corrente. Forget all and turn off elimina le note e disattiva la memoria. Cronologia e backup restano separati. Evita dati riservati e controlla le risposte prima di condividerle.

## Chat da un client esterno

Per una risposta unica usa POST /api/chat con Authorization: Bearer e il token di sessione, più Content-Type: application/json.

```json
{"model":"stratotensor","stream":false,
 "messages":[{"role":"user","content":"Hello"}]}
```

Per lo streaming ometti stream e concatena message.content fino a done=true. Senza conferma finale la risposta è incompleta. Reinvia la cronologia alternando utente e assistente.
