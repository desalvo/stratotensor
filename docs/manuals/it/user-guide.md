# StratoTensor Studio — Manuale utente
**0.1.0 · Edizione di sviluppo**

## 1. Introduzione
StratoTensor è una piattaforma di ricerca EUPL-1.2 per inferenza, RAG, ottimizzazione e training. Studio è un’anteprima web per desktop e dispositivi mobili. Le app mobili native sono previste.

## 2. Avviare Studio
Con il pacchetto stratotensor-studio-server early.8 o successivo apri http://127.0.0.1:8765/ sul server o l’indirizzo HTTPS pubblicato dall’amministratore. Per Chat, Server models e Benchmarks serve il servizio autenticato. I modelli disponibili all’avvio sono SmolLM2-135M-Instruct Q4_K_M già installato, Q8_0 e SmolLM2-360M-Instruct Q4_K_M scaricabili.

Anteprima grafica senza motore di inferenza
Dal repository, con Python 3 installato:
```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Aprire http://127.0.0.1:8765/web/. L'anteprima statica non dispone di autenticazione e non va esposta pubblicamente. Il servizio di controllo locale opzionale può fornire l'inventario hardware reale; consultare il manuale amministratore.

## 3. Area di lavoro
Overview riepiloga modelli, bozze di training e MCP e stato delle connessioni. Aprire il menu laterale per cambiare area e Settings per scegliere il tema. Un trattino o la dicitura offline indicano telemetria assente.

## 4. Modelli
Dopo l’accesso si apre Overview anche per gli amministratori. In Models → Server models, controlla la licenza con Model card. L’amministratore può usare Download to server per installare un GGUF condiviso. Attendi la verifica SHA-256, poi scegli New chat accanto al modello. Se il server era occupato usa Refresh. In Discover models → Files & downloads, Download to device salva invece il file sul dispositivo del browser. Un riferimento salvato nel catalogo locale non abilita l’inferenza.

In Chat scegli Model e CPU threads (da 1 a 8 sul backend CPU). Il numero vale per la generazione successiva e non riserva core fisici. Cambiare modello apre una conversazione nuova dopo conferma se sono già presenti messaggi. Scrivi in Local text conversation. Le scelte di questa pagina non modificano le altre sessioni.

Benchmark this model copia le scelte in Benchmarks. Con Run benchmark Studio usa una richiesta fissa di conteggio e genera al massimo 32 token. Il risultato divide i token generati per i secondi di prefill e generazione, escludendo caricamento e rete. Confronta più prove a parità di modello e backend. La pagina conserva gli ultimi dieci risultati fino al ricaricamento.

## 5. Chat e conoscenza
La bozza multimodale rimane nel browser. In Knowledge la credenziale dedicata serve solo in modalità singolo operatore. Inserire ID ed etichetta, caricare un file .txt UTF-8 o incollare il testo, controllarlo e premere Add or replace source (massimo 256 KiB).

Per una pagina pubblica autorizzata, inserire ID, etichetta e URL HTTP(S) e premere Fetch and index page. Refresh page rilegge l’URL finale dopo conferma. Reload source list aggiorna solo l’elenco locale. In Knowledge e Chat, Search in permette di cercare in una singola fonte. Cambiare fonte in Chat azzera la selezione degli estratti.

Per XLSX e ODS, in Spreadsheet source scegliere il file e indicare il nome esatto del foglio oppure lasciare il campo vuoto per tutti i fogli. Preview cells invia il file intero al servizio locale, inclusi i dati nascosti. Controllare i valori prima di scegliere Index reviewed cells. In Chat ogni estratto riporta foglio e celle. I risultati [cached] possono essere obsoleti.

Verificare URL, digest e intervalli Unicode. L’operatore può importare anche PDF, DOCX, PPTX, ODT e ODP locali. Nella sessione statica del browser i link e i documenti binari restano riferimenti. Evitare dati sensibili su sistemi non fidati.

In Chat, con il servizio locale attivo, impostare il limite di token e, solo in modalità singolo operatore, inserire la credenziale di Studio. Per usare il RAG, cercare parole chiave e selezionare fino a tre estratti (6.000 byte). Controllare le citazioni nella risposta. Solo il turno corrente riceve gli estratti. Il modello riceve anche la cronologia della scheda. Stop generation scarta la risposta incompleta, New conversation cancella la cronologia e Disconnect rimuove anche la credenziale. L’indice persistente non è cifrato.

## Account e documenti personali
Nella pagina di accesso scegli IT o EN. Inserisci nome utente e password. Se necessario, premi Aggiungi codice MFA. Per i provider esterni apri Accedi con SSO. Informativa privacy e Uso accettabile sono disponibili prima dell’accesso. Premi il nome accanto alla foto per aprire Account e disattivare Gravatar. Se abilitato, il server invia l’hash dell’email a Gravatar. Per utenti locali e LDAP, apri Security, inserisci la password e premi Start setup. Aggiungi la chiave privata nell’app di autenticazione e conferma con il codice a sei cifre. Usa Sign out a fine sessione.

In Knowledge puoi eliminare con Delete i documenti che hai caricato. Se sei amministratore, scegli Share su un tuo documento. Private lo riserva a te, All lo rende visibile a tutti e Selected permette di indicare persone e gruppi. Conferma con Save visibility.

In Chat apri My RAG documents, spunta le fonti e premi Save selection. Ogni nuovo documento è disattivato anche per chi lo carica. Reload documents aggiorna l’elenco. Cerca e seleziona gli estratti per ogni messaggio. La revoca toglie il documento dalla selezione, ma i messaggi precedenti possono contenerne parti. Usa New conversation per azzerare la cronologia.

## 6. Training e ottimizzazione
Dopo che l’amministratore ha abilitato Training in Plugins, apri Training, scegli Use example e premi Start CPU training. Jobs mostra l’errore di addestramento e la curva di validazione sull’ultimo quinto del testo, tenuto da parte. Al termine scrivi “alpha ” con lo spazio finale in Sample prefix e premi Generate sample. Per usare i tuoi dati carica un testo UTF-8 di almeno 96 caratteri e al massimo 32 KiB.

Stop job conserva l’ultimo passo salvato. Resume riparte da quel punto. Per confrontare i metodi crea un nuovo lavoro a partire da un tuo checkpoint completato. Continue aggiorna tutti i pesi. LoRA addestra piccoli adattatori sulla base originale o quantizzata. Download checkpoint salva un file JSON privato. Delete job elimina la copia sul server e i dati di addestramento. I modelli derivati e i vecchi backup possono conservare informazioni.

Questo piccolo modello CPU apprende sequenze brevi indipendentemente da Chat. Le configurazioni dei modelli grandi restano bozze locali. Optimization stima la dimensione dei pesi compressi escludendo cache KV e memoria di lavoro.

Per leggere un numero senza generazione attiva le fonti RAG in Chat e salva la selezione. Apri Read a number directly from active documents e trascrivi le parole circostanti, ad esempio La stazione 11 ha {value} sensori. Controlla la frase e la posizione. Se ci sono più corrispondenze, precisa il testo.

## 7. Artefatti e agenti
Se il plugin Documents è attivo, premere Export reply sotto una risposta oppure aprire Artifacts e scegliere Export chat. Indicare il titolo e il formato, quindi premere Create document. Scegliere PDF per la stampa, DOCX o ODT per modificare il testo, PPTX o ODP per le diapositive, XLSX o ODS per il foglio di calcolo. Le tabelle delimitate da barre verticali o tabulazioni diventano celle di testo. Le formule restano testo.

Download scarica il file. Save to Library ne conserva una copia. Share file crea un link separato. Chi ha il link alla chat non riceve automaticamente i documenti esportati. Ogni esportazione riavvia il periodo di conservazione dei file della chat. Per testi oltre 48 KiB esportare le singole risposte.

Lo strumento locale esporta TXT, Markdown, HTML e JSON. Agents & MCP conserva bozze di configurazione.

## 8. Cluster e plugin
Le sezioni di pianificazione di Cluster, Plugins e Updates salvano preferenze locali, senza unire nodi, installare componenti o applicare aggiornamenti. Il manuale amministratore descrive i comandi sperimentali per worker firmati. Hardware distingue i dispositivi rilevati da quelli eseguibili se il servizio locale è connesso.

## 9. Privacy e risoluzione dei problemi
Preferenze e metadati delle bozze sono salvati localmente nel browser senza cifratura; rimuoverli da Settings. Le ricerche Hugging Face comportano richieste di rete avviate dall'utente. Se l'inventario manca, verificare servizio e porta locale. Se la ricerca modelli fallisce, verificare rete e limitazioni del browser. Segnalare commit, sistema operativo ed errore senza includere chiavi o dati privati.


## 10. Leggere le schermate della dashboard
L’edizione illustrata mostra Studio statico in esecuzione a 1440 × 1000 e 540 × 1100 pixel. Nella vista stretta il pulsante del menu mostra la navigazione. Gli indicatori offline e i contatori delle bozze a zero rappresentano lo stato reale della sessione vuota, non misure di benchmark.

## 11. File personali e condivisione

Library offre 5 GB per utente come quota iniziale. Upload files carica i file privati. Con Use in chat esaminare il testo estratto, selezionare la parte utile e premere Attach. La selezione verrà inviata al modello al prossimo turno. Il modello attuale usa solo testo. Knowledge è disponibile quando un amministratore attiva RAG o MCP.

In Artifacts si trovano le chat e i file temporanei delle risposte. Save to Library conserva una copia personale anche dopo la pulizia automatica. Per impostazione iniziale i download temporanei scadono dopo 7 giorni di inattività o al raggiungimento del limite globale di 20 GB. L’eliminazione del file conserva il testo della chat.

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

Con un account e il plugin RAG attivo, apri Chat e salva le fonti in My RAG documents. Sotto Retrieval method trovi Keywords per termini esatti e codici, Semantic per concetti e Hybrid per combinare le due ricerche.

Prova con un file di testo che contiene “The Aster archive keeps backups for 17 days.” Attiva il documento e cerca “salvataggi giorni” in Hybrid. Il glossario italiano-inglese riconosce le due espressioni. Il server può anche usare un vocabolario locale specializzato.

Verifica il testo e la provenienza. Il valore cosine misura la somiglianza tra vettori. Una somiglianza elevata non garantisce la correttezza della risposta. Seleziona Include this excerpt e chiedi per quanti giorni si conservano le copie. Controlla se la risposta indica 17 giorni e se il riferimento [S1] rimanda all’estratto giusto.

Studio segnala l'assenza di riferimenti o numeri che non corrispondono agli estratti inviati. Con un solo estratto, per esempio, [S2] è un riferimento inesistente. Il testo originale resta invariato. Il controllo riguarda i numeri, quindi verifica anche il contenuto. Gli avvisi compaiono anche nelle nuove conversazioni salvate e condivise. I file scaricati mantengono il testo originale senza gli avvisi.

Se il sistema non riconosce i termini, prova Keywords. Per ridurre la selezione usa Search in. Se cambi metodo o modifichi la ricerca, seleziona di nuovo gli estratti.

## 14. Memoria personale

In Chat apri Personal memory e scegli Manage memory. La memoria parte disattivata. Use saved notes only applica le note già salvate. Adaptive può anche ricordare brevi dichiarazioni come «Preferisco risposte brevi» dopo una risposta completa. Avvia una nuova conversazione per provare. Sotto la risposta trovi il numero di note ricevute dal modello.

Scegli Matching topic per i dettagli di un progetto e General preference per una preferenza ricorrente. Dall’elenco puoi correggere o eliminare una nota. Pause for this chat sospende lettura e apprendimento dai messaggi successivi fino alla nuova conversazione. Forget all and turn off elimina tutte le note e disattiva la memoria. La cronologia e i backup precedenti restano separati. Evita dati riservati e rileggi le risposte prima di condividerle.

## Chat da un client esterno

Invia POST /api/chat al server Studio con Authorization: Bearer seguito dal token di sessione, e Content-Type: application/json. Per una risposta unica usa il corpo seguente.

```json
{"model":"stratotensor","stream":false,
 "messages":[{"role":"user","content":"Hello"}]}
```

Ometti stream per ricevere una riga JSON per incremento. Concatena message.content fino a done=true. Reinvia la cronologia alternando utente e assistente. Un errore o una disconnessione prima della conferma finale indicano una risposta incompleta.
