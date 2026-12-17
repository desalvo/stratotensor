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

## 5. Chat e knowledge base
Scegliere operazione, formato di output, riferimento al modello e allegati, quindi validare la bozza. Immagini, video e audio richiedono capacità adeguate del modello. Le bozze multimodali non sono inviate. Una conversazione testuale locale separata usa, se abilitata, il modello CPU scelto dall’operatore. Knowledge accetta testi incollati e piccoli file testuali per ricerca lessicale nella sessione; PDF, Office e URL sono riferimenti non elaborati. Selezionare la knowledge base di sessione per consultare i passaggi corrispondenti. Il ricaricamento cancella le fonti della sessione. Non usare dati sensibili in installazioni non fidate.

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

Il repository include anche un decoder testuale sperimentale offline a riga di comando per un modello GGUF verificato e con compatibilità limitata. È separato da Studio; 14 casi UTF-8 hanno superato la comparativa; la modalità esplicita ChatML ha superato tre comparazioni e una generazione breve. Il servizio residente ha superato la comparativa reale raw/ChatML/raw. Con il bridge di controllo abilitato, aprire Chat, usare la credenziale separata di Studio, impostare il budget di token e inviare testo semplice. La cronologia resta nella scheda ed è inviata per intero al modello locale ad ogni richiesta. New conversation la cancella; Disconnect cancella anche la credenziale. Il contesto è limitato. Il testo appare progressivamente. Stop generation richiede l’interruzione al confine del token successivo; attendere conferma. Le risposte incomplete sono scartate e il messaggio può essere modificato e reinviato. Lo streaming è in qualifica; consultare il manuale amministratore.

La comparativa CPU sul modello reale fissato ha verificato otto token in streaming e il testo, lo stop confermato e la generazione successiva identica. La variante sorgente HIP richiede qualifica da parte dell'amministratore; Studio indica il backend se confermato dal servizio.
