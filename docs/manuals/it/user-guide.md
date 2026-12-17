# StratoTensor Studio — Manuale utente
**0.1.0 · Edizione di sviluppo**

## 1. Introduzione
StratoTensor è una piattaforma di ricerca EUPL-1.2 per inferenza AI, RAG, ottimizzazione e training consapevoli dell'hardware. L'architettura modulare è progettata per desktop, server e dispositivi mobili. Studio è attualmente un'anteprima responsive; le app native mobili e l'esecuzione completa dei modelli dalla GUI non sono ancora disponibili.

## 2. Avviare Studio
Dal repository, con Python 3 installato:
```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Aprire http://127.0.0.1:8765/web/. L'anteprima statica non dispone di autenticazione e non va esposta pubblicamente. Il servizio di controllo locale opzionale può fornire l'inventario hardware reale; consultare il manuale amministratore.

## 3. Area di lavoro
Overview riepiloga i riferimenti ai modelli, le bozze dei job di training e MCP e lo stato delle connessioni. La navigazione comprimibile permette di accedere a Chat, Models, Knowledge, Training, Jobs, Hardware, Cluster, Agents & MCP, Artifacts, Optimization, Plugins, Updates e Settings. Scegliere tema chiaro o scuro. Un trattino o uno stato offline significa che la telemetria non è disponibile, non che il valore misurato sia zero.

## 4. Modelli
Aprire Models, scegliere una sorgente ed effettuare la ricerca. Sono disponibili la ricerca pubblica Hugging Face e i link di download riferiti a revisioni precise. ModelScope e Ollama aprono cataloghi esterni. L'ispezione dei file locali crea un riferimento ai metadati, non un modello installato. Verificare scheda, licenza, architettura, memoria e revisione del modello. Registri privati e installazione verificata con ripresa sono previsti.

## 5. Chat e conoscenza
Selezionare attività, formato, modello e allegati, poi validare la bozza multimodale (non inviata). La conversazione testuale separata usa un modello CPU configurato dall'operatore. Knowledge offre ricerca testuale di sessione e indice lessicale persistente opzionale: collegarsi con la credenziale separata, inserire ID ed etichetta, rivedere e inviare testo UTF-8 (massimo 256 KiB). Cercare, aggiornare la lista o eliminare fonti. I semplici file di testo sono fonti effettive. Se l’amministratore abilita i siti consentiti, inserire URL HTTP(S) pubblico, ID ed etichetta nell’indice persistente e scegliere Fetch and index page. Cercare e verificare gli estratti: sono visibili URL finale e due digest. I soli riferimenti web e PDF/Office della sessione browser non vengono elaborati. Un amministratore può importare PDF, DOCX, PPTX, ODT e ODP locali verificati nell’indice persistente: gli estratti mostrano il digest del file originale oltre a quello del testo estratto e agli offset Unicode. Nessun OCR o upload binario via browser. Non inviare dati sensibili a servizi non fidati.

## 6. Training e ottimizzazione
Training crea bozze locali per LoRA, QLoRA, fine-tuning completo e pretraining fondazionale. Il training da zero specifica architettura, numero di parametri e budget di token, senza richiedere un modello base. Optimization stima la dimensione dei pesi a diverse precisioni. Le stime non includono cache KV e memoria di lavoro; meno bit non garantiscono maggiore velocità. Training e conversione completa dei checkpoint non vengono ancora eseguiti dalla GUI.

## 7. Artefatti e agenti
Artifacts esporta testi inseriti manualmente in TXT, Markdown, HTML e JSON. PDF, Office e media sintetici richiedono plugin futuri. Agents & MCP salva bozze di endpoint disabilitate; il server MCP locale separato offre strumenti limitati di ricerca testuale ed esportazione.

## 8. Cluster e plugin
Cluster, Plugins e Updates salvano al momento preferenze locali, senza unire nodi, installare componenti o applicare aggiornamenti. Il manuale amministratore descrive i comandi sperimentali per worker firmati. Hardware distingue i dispositivi rilevati da quelli eseguibili se il servizio locale è connesso.

## 9. Privacy e risoluzione dei problemi
Preferenze e metadati delle bozze sono salvati localmente nel browser senza cifratura; rimuoverli da Settings. Le ricerche Hugging Face comportano richieste di rete avviate dall'utente. Se l'inventario manca, verificare servizio e porta locale. Se la ricerca modelli fallisce, verificare rete e limitazioni del browser. Segnalare commit, sistema operativo ed errore senza includere chiavi o dati privati.


## 10. Leggere le schermate della dashboard
L’edizione illustrata mostra Studio statico in esecuzione a 1440 × 1000 e 540 × 1100 pixel. Nella vista stretta il pulsante del menu mostra la navigazione. Gli indicatori offline e i contatori delle bozze a zero rappresentano lo stato reale della sessione vuota, non misure di benchmark.

Il decoder locale sperimentale usa un GGUF verificato. Con il bridge di controllo abilitato, aprire Chat, inserire la credenziale separata di Studio, impostare il budget di token e inviare testo. Il contesto è limitato; la cronologia resta nella scheda ed è inviata al modello ad ogni richiesta. New conversation la cancella; Disconnect rimuove anche la credenziale. Stop generation interrompe al confine del token: attendere conferma. Le risposte incomplete sono scartate. La comparativa CPU sul modello reale ha verificato otto token in streaming, testo, stop e riuso. La variante sorgente HIP richiede qualifica fisica; Studio indica il backend se confermato dal servizio. Per il RAG locale, cercare parole chiave in Chat, verificare SHA-256 e offset, selezionare fino a tre estratti (6.000 byte) e inviare esplicitamente. Le fonti fornite non sono citazioni verificate nella risposta. La selezione si azzera dopo il successo. L'indice non è cifrato: consultare il manuale amministratore.
