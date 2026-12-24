# StratoTensor — Manuale amministratore
**0.1.0 · Edizione di sviluppo**

## 1. Limiti del deployment
L'anteprima include runtime CPU nativo, CLI di controllo transitoria in Node.js, server locale opzionale in sola lettura, Studio e MCP. Non è un server multi-tenant di produzione. Non esporre in rete pubblica gli endpoint non autenticati. Per i rispettivi componenti sono richiesti Node.js 22+, CMake 3.20+, C++20 e Rust 1.85+.

## 2. Compilazione e pacchetti
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
bash packaging/build-preview.sh DEB
# Oppure: bash packaging/build-preview.sh RPM
```
I pacchetti separano core, server, Studio, MCP e inferenza nativa (test preliminari RPM e DEB superati su x86-64 e ARM64). Gli RPM attuali compilati su Ubuntu non sono qualificati su Rocky Linux 10. I test di firma usano chiavi temporanee; repository APT/DNF di produzione, pubblicazione GHCR e template Proxmox non sono attivi. Consultare [distribuzione](../../distribution.md).

## 3. Server locale e GUI opzionale
Dopo l'installazione dei pacchetti di anteprima compatibili e Node >=22, abilitare esplicitamente il servizio:
```sh
sudo systemctl daemon-reload
sudo systemctl enable --now stratotensor
strato server status
curl http://127.0.0.1:8765/api/v1/devices
```
Per Studio, installare il pacchetto corrispondente, creare /etc/stratotensor/server.env di proprietà root con STRATO_STUDIO=1 e riavviare il servizio. Usare loopback o port forwarding SSH. Non pubblicare endpoint non autenticati. Un acceleratore rilevato non è necessariamente un backend eseguibile.

## 4. Modelli e riferimento numerico
In Settings → Server · GPU memory impostare il limite in MiB per nuovo worker. Zero usa la VRAM libera o la memoria unificata disponibile entro i limiti di host e container. Restano applicabili la riserva e un eventuale STRATO_GPU_MAX_MIB positivo. Riavviare il servizio per ridimensionare il worker iniziale. Il capitolo 19 del manuale di architettura descrive Qwen4, addestramento MoE e recupero delle fonti.

Studio mantiene SmolLM2 e un secondo worker su richiesta. L’RPM include llama.cpp per Qwen su CPU. In /etc/sysconfig/stratotensor-studio usa STRATO_BACKEND=auto per HIP e CUDA sui modelli nativi. Per provider separati configura STRATO_LEMONADE_BASE, STRATO_OLLAMA_BASE, STRATO_LLAMACPP_BASE o STRATO_VLLM_BASE con indirizzi come http://127.0.0.1:8000/v1 e riavvia stratotensor-studio. I thread locali rispettano affinità e quota cgroup v2. La chat compatibile Ollama usa il modello predefinito. Per HIP in LXC esegui --detect come stratostudio. Verifica il GID di /dev/kfd e del render node AMD. Qwen3 4B Q4_K_M offre anche CPU nativa e GPU ibrida sperimentali. L’RPM verifica il gruppo render. STRATO_GPU_RESERVE_MIB lascia margine ad altri carichi. STRATO_GPU_MAX_MIB limita ogni nuovo worker GPU. In Auto la chat sul modello iniziale può passare da HIP alla CPU sotto carico. In Settings → Server · Chat replies salva il limite predefinito da 1 a 1.024 token. Resta attivo dopo il riavvio e vale dal prossimo invio in modalità Server.

Ispezionare un GGUF locale immutabile:
```sh
cargo run --release --manifest-path rust/strato-model/Cargo.toml --locked --offline -- model.gguf --validate-weights
```
Verificare prima provenienza, digest, licenza e limiti di risorse. La scansione scalare controlla i pesi supportati, non la compatibilità architetturale o la qualità. Il collegamento ristretto tra esportatore Llama e decoder è in qualifica CI: accetta ID dei token, con un client testuale limitato (sezione 9); i formati FP32 e packed sono sperimentali. Consultare [decoder](../../decoder.md).

## 5. Plugin e aggiornamenti
Stable sarà il canale predefinito; early-release sarà opzionale. La CLI sperimentale verifica, installa ed esegue piccoli worker fidati con firma Ed25519 e chiave fissata dall'amministratore. Consultare [ciclo di vita plugin](../../plugins-and-updates.md). La separazione dei processi non equivale a sandboxing. Non eseguire worker come root né installare codice non verificato. Chiavi ufficiali e aggiornamento automatico del core non sono ancora disponibili.

## 6. MCP remoto
Il server MCP in sola lettura supporta stdio e un trasporto HTTP locale autenticato di tipo legacy. Per l'accesso remoto sperimentale ristretto, terminare TLS su un proxy fidato, preservare gli header di autorizzazione e sessione e iniettare una credenziale ad alta entropia tramite un ambiente protetto. Non esporre pubblicamente; OAuth, permessi individuali ed esecuzione dei modelli non sono ancora implementati. Consultare [MCP](../../multimodal-studio.md).

## 7. Cluster, backup e ripristino
Il pianificatore cluster è un riferimento di placement, non un control plane distribuito operativo. Esportare metadati da uno stato JSON esplicito e verificato:
```sh
node apps/cluster/export-cli.mjs export state.json key.bin snapshot.json
node apps/cluster/export-cli.mjs inspect snapshot.json key.bin
```
Usare una chiave casuale di 32 byte protetta e conservata separatamente. La procedura autentica solo i metadati: non raccoglie lo stato live, non garantisce coerenza, non salva i blob dei modelli, non schedula esportazioni e non ripristina lo stato. Verificare la gestione dei segreti. Consultare [cluster](../../cluster.md).

## 8. Sicurezza, esercizio e qualifica
Applicare il minimo privilegio, limitare l'accesso ai dispositivi acceleratori, verificare licenze e dipendenze, non includere chiavi nei log o nei sorgenti e conservare l'Handoff riferito a un commit. I requisiti di produzione comprendono OIDC/RBAC, audit, ciclo di vita sicuro, canali firmati, quorum cluster e prove hardware reali. Consultare [sicurezza](../../SECURITY.md) e [criteri RC](../../rc-criteria.md). Registrare CPU/GPU/NPU, driver, hash dei modelli e configurazione del benchmark; non dedurre accelerazioni da test sintetici.

## 9. Generazione testuale sperimentale
Il tokenizer BPE a byte per le varianti GPT-2/SmolLM e il comando testuale offline sono in qualifica. Seguire la [procedura del decoder](../../decoder.md) per compilare i binari e passare un prompt UTF-8 tramite stdin (limite 16 KiB, 1024 byte per segmento). La CI hosted 49922090251 ha confermato 14/14 casi UTF-8 identici a llama.cpp; un vocabolario sparso può comunque rifiutare alcuni caratteri. Non è collegato alla GUI. Il formato FP32 temporaneo è limitato a piccoli modelli verificati; nessuna affermazione prestazionale.

## 10. Modalità di riferimento compatta
Aggiungere `--packed` al comando testuale sperimentale per conservare i payload matriciali GGML supportati. Vettori di normalizzazione, attivazioni e cache KV rimangono FP32. I byte dei pesi e della cache riportati non includono overhead dell'allocatore, file temporanei e attivazioni. La modalità scalare è in qualifica; non è un backend GPU e non garantisce maggiore velocità. Consultare [procedura del decoder](../../decoder.md).

La CI hosted del 16 dicembre 2026 ha esportato il modello 135M vincolato a revisione in 538.060.032 byte di payload dei pesi FP32 e 103.668.480 byte di payload packed (circa 80,7% in meno). Non sono misure di RAM del processo o prestazioni. La CI hosted corretta 49900826641 è riuscita: SmolLM2 ha generato testo reale offline e tutti i sei casi ASCII del tokenizer coincidono con llama.cpp.

Il rapporto interno di parità token-ID contiene gli stessi ID di output in entrambe le modalità. I tempi singoli di caricamento e generazione sono 1,008 s (FP32) e 3,506 s (packed), non throughput isolato di decodifica. In questa osservazione il riferimento packed è più lento.

## 11. Eseguire l'esperimento CPU ottimizzato

Il kernel packed AVX2 è un candidato a selezione esplicita, non un backend di produzione automatico. Compilare il decoder e verificare la disponibilità sulla CPU e con il compilatore in uso:

```sh
cmake --build build --target strato-decode strato-packed-bench
./build/strato-decode --packed-kernels
./build/strato-packed-bench
```

Se il rapporto restituisce avx2: true, eseguire un esperimento testuale offline con un modello GGUF verificato e conservato localmente:

```sh
printf %s 'The capital of Italy is' | python3 tools/reference_text.py \
  model.gguf --rust-bin rust/strato-model/target/release \
  --decoder build/strato-decode --context 64 --new-tokens 8 \
  --packed --packed-kernel avx2
```

Il riferimento scalare resta predefinito. Q4_0, Q8_0, Q4_K, Q5_K e Q6_K utilizzano proiezioni AVX2 dirette; gli altri formati supportati ricadono sul percorso scalare. Non è ancora qualificata l'accelerazione GPU o NPU in questo percorso.

**Misure sintetiche.** Nella CI hosted 49919322925 sono state misurate matrici 768 × 1536 con cinque prove appaiate di otto prodotti matrice-vettore. Rapporto fra tempi mediani scalare e AVX2: Q4_0 7,3×, Q8_0 8,4×, Q4_K 9,0×, Q5_K 8,2× e Q6_K 14,2×, con errore assoluto massimo osservato nullo. Si tratta di proiezioni isolate, non del throughput del modello né di un confronto con altri motori AI.

**Modello reale.** Il confronto hosted 49919322925 è riuscito: 8 token identici a llama.cpp e prefill + generazione da 4,33 s (packed scalare) a 2,81 s (AVX2), contro 2,66 s FP32. Un solo prompt, non un benchmark di produzione.

**Interpretare il rapporto JSON.** load_seconds misura lettura e validazione dei pesi; prefill_and_generate_seconds l'elaborazione del prompt e la generazione. Non corrispondono al throughput isolato o alla latenza del primo token. Annotare hash del modello, CPU, compilatore, kernel, contesto, prompt e numero di token. Mantenere il percorso scalare come riferimento numerico.


## 12. Conversazioni ChatML offline

La modalità esplicita `--chatml` accetta da stdin una lista JSON di messaggi con campi role e content. Inserire un messaggio system iniziale, alternare user e assistant e terminare con user. Usare un modello SmolLM Instruct GGUF verificato, con marcatori speciali e EOS compatibili.

```sh
printf '%s' '[{"role":"system","content":"Rispondi in italiano."},{"role":"user","content":"Salve!"}]' |
  python3 tools/reference_text.py model.gguf \
  --rust-bin rust/strato-model/target/release \
  --decoder build/strato-decode --context 128 \
  --new-tokens 16 --packed --chatml
```

Limiti: 32 messaggi, 16 KiB dopo la formattazione e budget di contesto. I marcatori riservati nei contenuti sono rifiutati; non si eseguono template Jinja del modello. L'output JSON riporta ID, testo e tempi. La CI hosted 49924705555 ha confermato 3/3 conversazioni e quattro token generati identici a llama.cpp. Il bridge testuale locale opzionale è in qualifica. Consultare [procedura del decoder](../../decoder.md).

## 13. Servizio locale residente e Studio

L'anteprima separata del servizio di inferenza conserva un solo modello CPU in memoria, con cache KV logica azzerata tra richieste. Selezionare un GGUF verificato e il suo SHA256 atteso. Inizializzare la credenziale locale prima dell'avvio; non esporre la porta in rete.

```sh
export STRATO_REFERENCE_TOKEN="$(python3 -c   'import secrets; print(secrets.token_hex(32))')"
python3 tools/reference_service.py model.gguf   --sha256 "$MODEL_SHA256"   --rust-bin rust/strato-model/target/release   --decoder build/strato-decode --context 128 --port 8766
```

GET /health verifica il worker; POST /v1/generate accetta JSON con prompt oppure messages e max_new_tokens, con autorizzazione Bearer. Il token non va registrato nei log. Leggere la [procedura completa e i limiti](../../reference-service.md). Il riferimento serializza le generazioni, senza accesso browser. POST /v1/stream aggiunge un request_id univoco; POST /v1/cancel accetta lo stop. Attendere il record terminale cancelled. Lo stop avviene al confine del token, senza interrompere il prefill. La CI 49926973259 ha confermato la parità raw/ChatML/raw e caricamento nullo per richiesta su un modello, non una velocità generale. Il bridge separato verso Studio è sperimentale.

Generare un diverso STRATO_STUDIO_TOKEN nella shell fidata, mantenendo la credenziale originale del servizio, quindi lanciare:

```sh
STRATO_STUDIO=1 STRATO_INFERENCE=1 STRATO_REFERENCE_PORT=8766 \
  node apps/control/server.mjs
```

Nel browser locale inserire soltanto la credenziale di Studio. Non esporre le porte. Il bridge rifiuta origini estranee e generazioni concorrenti. Streaming e stop cooperativo sono sperimentali; mancano TLS e autorizzazione multiutente. Dopo un errore di trasporto con stato incerto riavviare entrambi i servizi. Consultare la procedura completa.

## Anteprima sorgente AMD gfx1151

Una build HIP Linux separata seleziona le proiezioni packed su gfx1151 con dispositivo e budget di memoria espliciti. Attenzione e cache KV rimangono sulla CPU; gli errori arrestano il worker senza fallback silenzioso. I pacchetti standard rimangono CPU-only. Seguire la [procedura di compilazione e qualifica fisica](../../hip-preview.md). Le prestazioni GPU non sono ancora qualificate.

## Servizio nativo e indice persistente

Il candidato Linux C++ usa gli strumenti Rust e il decoder residente senza Python: [build e procedura](../../native-server.md). Il riferimento HIP resta separato. L'indice FTS5 locale conserva fonti testuali con SHA-256 e offset: [procedura](../../knowledge-index.md). RAG Studio opzionale: impostare STRATO_KNOWLEDGE=1, STRATO_KNOWLEDGE_STORE assoluto e STRATO_KNOWLEDGE_TOKEN distinto. Predisporre Python 3/FTS5 (vedere procedura). Solo testo, senza cifratura e per un operatore; le fonti non attestano la correttezza della risposta.

## 14. Importazione locale di documenti e pacchetto di inferenza

L’operatore può importare PDF verificati (richiede Poppler), DOCX, PPTX, ODT e ODP con tools/knowledge_import.py --store ./knowledge ID ETICHETTA FILE. Limiti: 16 MiB per file, 256 KiB di testo; niente OCR o sandbox del parser. Lo schema 2 migra l’indice esistente; eseguire prima un backup. Digest originale ed estratto sono distinti; gli offset si riferiscono al testo estratto. Il nuovo pacchetto di inferenza include server nativo e strumenti Rust, senza dipendenze Python o Node per l’inferenza. Procedure e limiti: [indice](../../knowledge-index.md) e [servizio nativo](../../native-server.md).

## 15. Fonti di conoscenza HTTP(S) pubbliche

I file di testo entrano direttamente nell’indice. Impostare STRATO_KNOWLEDGE_WEB_HOSTS con nomi DNS pubblici espliciti separati da virgola e riavviare il servizio Knowledge. Studio mostra il modulo di importazione autenticato; CLI: tools/knowledge_web.py --store ./knowledge --allow-hosts example.org ID ETICHETTA URL. Su HTTP(S) pubblico IPv4 con porte standard si possono importare testo o HTML UTF-8/ASCII, PDF con Poppler, DOCX, PPTX, ODT e ODP. Solo la CLI dell’operatore importa XLSX e ODS da URL. Il servizio conserva l’originale. I limiti sono 2 MiB risposta, 256 KiB testo, tre redirect e 12 secondi. Niente credenziali, script, indirizzi privati o crawling autonomo. Schema 3 conserva URL finale e due digest. Preferire HTTPS e fonti verificate, esaminare gli estratti. [Configurazione e limiti](../../knowledge-index.md).

Per rileggere una pagina usare --refresh ID al posto di ID ETICHETTA URL. La verifica della revisione impedisce di sovrascrivere modifiche concorrenti. In caso di HTTP 409, ricaricare l’elenco e controllare la fonte. Il filtro --source ID limita la ricerca e non concede permessi.

## 16. Esempio di indicizzazione da terminale

Dalla radice del progetto, preparare appunti.txt in UTF-8. Usare una directory privata e sostituire example.org con il sito autorizzato anche nell’elenco dei domini. Il comando di ricerca restituisce gli intervalli del testo estratto. La chat richiede anche il servizio di inferenza.

```sh
export STRATO_RAG=1
python3 tools/knowledge_index.py --store ./knowledge ingest note Appunti appunti.txt
python3 tools/knowledge_index.py --store ./knowledge search "Roma" --source note
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org \
  pagina Esempio https://example.org/
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org \
  --refresh pagina
```

Conservare separatamente gli originali. Se un aggiornamento fallisce, controllare che la fonte precedente sia presente prima di riprovare. L’indice conserva solo la versione corrente. Per rileggere un URL iniziale che aveva restituito un reindirizzamento, ripetere l’importazione con lo stesso ID.

## 17. Fogli di calcolo XLSX e ODS

Per abilitare Spreadsheet source impostare STRATO_KNOWLEDGE_SHEETS=1 sul servizio Knowledge e riavviarlo. Studio invia al server locale l’intero file fino a 1 MiB anche se si seleziona un solo foglio. Da terminale il limite è 16 MiB. Il testo estratto non può superare 256 KiB. Verificare anche eventuali dati nascosti. Le formule non vengono eseguite. I risultati memorizzati possono essere obsoleti. L’anteprima non modifica l’indice.

```sh
python3 tools/knowledge_import.py --preview --sheet Dati esempio.xlsx
python3 tools/knowledge_import.py --store ./knowledge --sheet Dati \
  dati "Dati 2026" esempio.xlsx
```

## 18. Utenti, gruppi e accesso al RAG
Per attivare la modalità multiutente, arrestare il servizio e salvare l’indice. Con l’identità di sistema del servizio, impostare STRATO_KNOWLEDGE_STORE su un percorso assoluto privato ed eseguire una volta strato account bootstrap. Impostare una password di almeno 12 caratteri. I documenti esistenti diventano privati del primo amministratore e restano disattivati. Per tornare indietro ripristinare la copia.

Rimuovere STRATO_STUDIO_TOKEN e STRATO_KNOWLEDGE_TOKEN. Avviare il server su loopback con STRATO_ACCOUNTS=1 e STRATO_STUDIO=1. In Account scegliere Add user, verificare l’identità e premere Approve. Disable revoca le sessioni. Remove user elimina di default i documenti. Prima di confermare si può scegliere un destinatario attivo. Le fonti trasferite diventano private e inattive. Conservare un secondo amministratore locale per il recupero.

Il ruolo admin abilita la gestione. I gruppi iniziali admin e user sono modificabili e indipendenti dai ruoli. Un utente può appartenere a più gruppi. In Knowledge l’amministratore può condividere i propri documenti con tutti o con singole persone e gruppi. Una sostituzione con contenuto diverso azzera condivisione e attivazioni.

La CLI usa strato account e strato knowledge con JSON su stdin e STRATO_SESSION. Per LDAP e più provider SSO impostare STRATO_IDENTITY_PROVIDERS sul percorso assoluto del file JSON privato (0600). LDAP richiede ldapwhoami e TLS. Per account locali e LDAP è disponibile MFA con TOTP. Proteggere disco e backup perché le chiavi MFA e i documenti sono in chiaro. Vedere [configurazione, esempi CLI e limiti](../../accounts.md). Per OAuth e OIDC rimuovere i provider inutilizzati e inserire nel file privato ID e segreto registrati per ciascun client. Campi vuoti o il vecchio segnaposto REPLACE impediscono l’avvio.

L’account iniziale admin è protetto da cancellazione, disattivazione e cambio di ruolo. Per un indice multiutente schema 4, a servizio fermo, eseguire strato account migrate NOME indicando un amministratore locale attivo. Mantiene credenziali e documenti, assume il nome admin e tutte le sessioni scadono. Gli amministratori modificano nome, cognome ed email e possono reimpostare la password degli altri utenti locali.

Configurare STRATO_OPERATOR_NAME e STRATO_OPERATOR_CONTACT e adattare informativa e regole d’uso. STRATO_GRAVATAR=0 evita l’invio dell’hash dell’email. Account → Server audit permette filtri, esportazione JSON e verifica della catena SHA-256. Da CLI usare strato account audit e strato account audit-verify. Limite di 50 000 eventi e 365 giorni di default, configurabile con STRATO_AUDIT_DAYS. Conservare copie protette esterne.

## 19. Backup cifrato e ripristino
Su Linux usare l’account di sistema proprietario dell’indice. Servono Node 22+, Python 3.11+ e SQLite con FTS5 e serializzazione. Impostare STRATO_KNOWLEDGE_STORE e assegnare a KEY, ARCHIVE e NEW percorsi assoluti per chiave, archivio e nuova directory. Le directory superiori devono essere private (0700). Creare la chiave una sola volta e custodirla separatamente.

```sh
strato recovery keygen "$KEY"
strato recovery backup "$KEY" "$ARCHIVE"
strato recovery verify "$KEY" "$ARCHIVE"
strato recovery restore "$KEY" "$ARCHIVE" "$NEW"
STRATO_KNOWLEDGE_STORE="$NEW" strato recovery compare "$KEY" "$ARCHIVE"
```

Il backup v2 comprende originali disponibili, indice, utenti, MFA, audit, chat, sandbox correnti e Library. Esclude sessioni, link e upload incompleti. Il contatore missing_originals segnala i documenti storici da reimportare. Proteggere il database e lo spazio temporaneo STRATO_RECOVERY_TMP su volumi cifrati. Conservare separatamente le configurazioni dei provider.

Il ripristino lascia intatto il server corrente. Prima del passaggio verificare accessi e documenti e riapplicare revoche e cancellazioni successive alla copia. Compare controlla la continuità dell’audit per lo schema 5. Il timer utente opzionale stratotensor-backup.timer crea e verifica una copia ogni giorno. Configurare conservazione e copia fuori sede. Vedere [procedura di recupero](../../recovery.md).

## 20. Plugin e spazio per utente

Installare stratotensor-rag e stratotensor-mcp secondo necessità. Entrambi sono disabilitati all’inizio. In Plugins → Server plugins un amministratore può attivarli o disattivarli senza riavvio. La knowledge base è gestibile se almeno un plugin attivo la utilizza. L’accesso MCP usa la sessione dell’utente sul percorso /mcp. RAG e MCP rispettano la stessa selezione personale.

In Account aprire l’utente e modificare Personal Library. La quota iniziale è 5 GB. Una riduzione non cancella i file. Controllare lo spazio impegnato in Account. Se lo spazio disponibile non basta, il server rifiuta nuove approvazioni e aumenti di quota. Le quote sono logiche. Prevedere spazio aggiuntivo per le copie temporanee. In Settings configurare la pulizia delle sandbox, inizialmente dopo 7 giorni dall’ultimo output o al superamento di 20 GB sul server. L’applicazione rimuove prima i file delle chat meno recenti.

Installare stratotensor-documents della stessa versione e attivare Documents in Plugins. Il plugin parte disattivato e lascia invariato l’accesso a Knowledge. I file esportati rientrano nella pulizia delle sandbox e nel backup. Ogni esportazione riavvia il periodo di conservazione della chat. Per testo greco e cirillico nei PDF servono Pycairo e font di sistema adatti.

```sh
strato plugin list
strato plugin enable rag
strato plugin enable mcp
strato plugin enable documents
echo '{"name":"alice","gb":10}' | strato library quota
echo '{"days":7,"gb":20}' | strato sandbox configure
```

## 21. Ricerca ibrida e vettori locali

Quando RAG è attivo, gli utenti possono combinare la ricerca per parole chiave e la somiglianza tra vettori. Il glossario italiano-inglese incluso copre un insieme limitato di concetti. La ricerca usa solo le fonti attive e autorizzate. L’audit registra metodo, identificativo del vocabolario e numero di risultati.

Per un dominio specifico, prepara un corpus UTF-8 approvato con un contesto per riga. Esegui i comandi come utente di servizio. Fit apprende associazioni tra termini dal file fornito. Evita dati privati perché il vocabolario sarà comune agli utenti del servizio.

```sh
strato rag fit contesti.txt dominio.vec
strato rag check dominio.vec
echo '{"query":"salvataggi giorni","mode":"hybrid"}' | strato knowledge rag-search
```

Per sostituire il glossario, imposta STRATO_RAG_VECTORS sul percorso assoluto del modello e STRATO_RAG_SHA256 sul digest verificato. Riavvia il servizio. Conserva una copia separata del modello e della configurazione. Se il controllo fallisce, le modalità con vettori restituiscono HTTP 424. Keywords rimane disponibile. In caso di HTTP 422 restringi le fonti. I limiti includono 2 MiB di estratti, 4.096 passaggi e un budget di calcolo. Vedi [guida RAG](../../rag.md).

**Conteggi con fonte.** Con RAG e MCP attivi, strato_read_counts accetta fino a 16 coppie prefix e suffix. La riga deve contenere il prefisso, uno spazio, un intero non negativo, uno spazio e il suffisso. Solo unique restituisce il numero con ID, hash e posizione nella fonte. Vedere la [guida RAG](../../rag.md).

## 22. Velocità e precisione progressiva

Con pacchetti core e inference allineati, il server nativo accetta --plan block, draft o layered e --threads da 1 a 8. Il valore iniziale è serial, con un thread. Verificare la disponibilità di AVX2 prima di aggiungere --kernel avx2. Per tornare alla modalità iniziale togliere queste opzioni e riavviare il server.

Block riutilizza i pesi su quattro posizioni del prompt. Draft verifica anche continuazioni ricavate dalla richiesta corrente. Layered aggiunge un indice a 4 bit del vocabolario e ricalcola con i pesi originali i candidati ancora in gara. L'indice richiede memoria aggiuntiva. Confrontare tempi e token a parità di modello e thread. Lo streaming mantiene un token per autorizzazione. I piani sperimentali sono riservati alla CPU.

Per l’inferenza approssimata su CPU si possono provare --plan digit16 e --plan digit8 sui modelli quantizzati. Entrambi preparano una copia aggiuntiva dei codici interi dei pesi all’avvio. Digit16 conserva una seconda cifra per il residuo di arrotondamento. Entrambi possono cambiare la risposta. Confrontare index_bytes, latenza del primo token, velocità e ID generati con block a parità di thread. Riavviare con serial per tornare alla modalità iniziale.

Per citare righe intere abilitare RAG e attivare le fonti desiderate. Passare {"queries":["Aster backup","Orion backup"]} a strato knowledge rag-quotes sullo standard input. Con entrambi i plugin attivi, MCP offre strato_quote_knowledge. Fino a 16 ricerche condividono una scansione. Solo le corrispondenze univoche restituiscono testo. Verificare la fonte e tenere separate le citazioni dalle istruzioni.

Per misurare la precisione con un modello STRDEC2 su CPU, inviare gli ID di un testo di prova a strato-decode model.bin --audit-digits tramite lo standard input. Usare da 2 a 4096 ID separati da spazi, entro il contesto esportato. Il confronto usa due thread e fino a 128 MiB aggiuntivi per i punteggi di riferimento. Il campo changed conta le posizioni in cui cambia il token più probabile rispetto a block. Il campo mean_kl misura lo scostamento medio delle probabilità sull’intero vocabolario. Valori bassi vanno confermati sui propri compiti.

Con i piani digit e il selettore avx2, prefill_width indica il numero massimo di posizioni del prompt elaborate insieme. Il valore 8 richiede proiezioni quantizzate compatibili. Il campo digit_vnni segnala se il processo ha preparato matrici per AVX-512 VNNI. Verificare entrambi i campi nel messaggio iniziale del worker prima di confrontare due macchine.

Nei piani digit con SIMD la cache raggruppa otto chiavi adiacenti nello stesso spazio di memoria. Le richieste lunghe possono suddividere tra i thread il lavoro sulle posizioni del prompt o, durante la generazione, sulle teste di attenzione. Non occorrono nuove opzioni. Per misurare la latenza usare lo stesso contesto e lo stesso numero di thread.

Per testi ripetitivi provare --plan digit16-draft sul server nativo. Il piano propone continuazioni ricavate dalla richiesta corrente e le verifica con digit16. Se i frammenti precedenti suggeriscono parole diverse, usa soltanto la parte comune. Controllare i contatori proposed e accepted nel worker e il tempo della risposta completa. Con testo poco ripetitivo la verifica può rallentare la risposta. Lo streaming mantiene una sola posizione per autorizzazione. Per disattivare le proposte tornare a digit16.

**Proposte dalle attivazioni.** Con --plan digit16-activation --kernel avx2 --threads 2 il server CPU cerca stati simili nelle ultime 256 posizioni se il suffisso non basta. Digit16 verifica ogni proposta. Confrontare activation_proposed e activation_accepted con la latenza rispetto a digit16-draft. I vettori occupano 132 KiB per richiesta. Lo streaming disattiva le proposte.

**Domande sullo stesso documento.** Il worker locale digit16 o digit16-draft accetta fino a 16 prompt per richiesta con worker.branches(prompts, n). Mettere il testo comune prima delle domande. Raggruppare solo dati autorizzati per lo stesso utente. Il campo reused conta gli ID del prompt riutilizzati. La cache si azzera a fine gruppo. Vedere il [protocollo](../../verified-decoding.md).

**Campi numerici verificati.** Dal sorgente, usare FieldPlan in tools/field_plan.py per leggere interi da documenti con struttura fissa. Fornire lo schema e lo SHA-256 approvati da un canale fidato. Verificare i permessi prima della lettura. Il piano restituisce le posizioni nella fonte e invia al worker solo le domande libere. Un documento difforme blocca il gruppo.

## Addestramento locale su CPU

Con un archivio gestito e account attivi, installare stratotensor-training della stessa build del server oppure usare il kit portatile aggiornato. In Plugins abilitare Training. Il servizio esegue un solo lavoro alla volta. Ogni utente può conservare otto lavori, di cui due in coda o in esecuzione. Il limite complessivo è 128. Si consiglia un filesystem locale con blocchi POSIX. Se si disabilita il modulo, i lavori attivi si fermano all’ultimo checkpoint, salvato ogni 20 passi. Dopo un ripristino controllare Jobs e usare Resume. La cancellazione di un lavoro lascia intatti i modelli derivati e le copie di sicurezza.

## Chat da un client esterno

Invia POST /api/chat al server Studio con Authorization: Bearer seguito dal token di sessione, e Content-Type: application/json. Per una risposta unica usa il corpo seguente.

```json
{"model":"stratotensor","stream":false,
 "messages":[{"role":"user","content":"Hello"}]}
```

Ometti stream per ricevere una riga JSON per incremento. Concatena message.content fino a done=true. Reinvia la cronologia alternando utente e assistente. Un errore o una disconnessione prima della conferma finale indicano una risposta incompleta.

Mantieni il servizio su loopback. Per un server remoto usa ssh -N -L 8765:127.0.0.1:8765 utente@server. Verifica GET /api/tags con lo stesso token. Una risposta 429 indica che il modello è occupato. Il limite è 256 token generati. Le risposte degli utenti autenticati seguono le regole di archiviazione di Studio.

## Verifica di un modello MoE

In Models scegliere Qwen4-35B-A3B e controllare lo spazio per le tre parti GGUF. Confrontare lo stesso file su CPU e sul plugin llama.cpp HIP o CUDA. Per il caricamento GPU servono spazio per tutti gli esperti, margine per il runtime e memoria per il contesto. Ridurre il limite dei token di risposta non riduce la dimensione dei pesi. In un container controllare anche la memoria disponibile nel cgroup.

Per provare il recupero creare un documento con un dato univoco. Abilitare RAG o MCP, attivare il documento e selezionare un estratto in Chat options. Verificare risposta e riferimento. Revocare l’accesso e controllare che una nuova ricerca non restituisca il documento. Usare una nuova chat per ogni confronto perché la cronologia può contenere il testo già inviato.

## XDNA2 in un CT Proxmox persistente

Sul nodo Proxmox verificare il driver amdxdna e il dispositivo /dev/accel/accel0. Nel CT verificare il gruppo autorizzato con id lemonade e getent group render. Usare il GID interno del CT. L’esempio provato usa lo slot dev3 e il GID 105. Conservare gli altri dispositivi e non duplicare una mappatura esistente.

Prima di modificare il file /etc/pve/lxc/<CTID>.conf conservare i valori precedenti e pianificare un arresto ordinato del CT. Inserire una sola definizione per ciascuna voce. La seconda mantiene 8 MiB iniziali e consente ai processi del CT di alzare il proprio limite fino a 4 GiB. Valutare la memoria disponibile sull’host.

```ini
dev3: /dev/accel/accel0,uid=0,gid=105,mode=0660
lxc.prlimit.memlock: 8388608:4294967296
```

Dopo l’avvio del CT, installare il plugin NPU e verificare che entrambi i servizi siano abilitati. Nei nuovi RPM il servizio lemond richiede LimitMEMLOCK=4G. Un override creato con systemctl edit --runtime si perde al riavvio del CT. Se il pacchetto è precedente, usare systemctl edit lemond senza --runtime e inserire LimitMEMLOCK=4G nella sezione [Service]. Conservare le altre direttive. A servizio libero applicare la modifica con systemctl daemon-reload e systemctl restart lemond.

```bash
systemctl enable --now lemond.service stratotensor-studio.service
systemctl is-enabled lemond.service stratotensor-studio.service
systemctl is-active lemond.service stratotensor-studio.service
runuser -u lemonade -- python3 -c 'import os; os.close(os.open("/dev/accel/accel0",os.O_RDWR))'
pid=$(systemctl show -p MainPID --value lemond)
grep 'Max locked memory' /proc/"$pid"/limits
```

Ripetere i controlli dopo un avvio completo. Il servizio deve riportare 4294967296 in entrambe le colonne. Per annullare la configurazione ripristinare solo le righe aggiunte o modificate, inclusi gli eventuali override locali, e riavviare il CT dopo un arresto ordinato.

In Models → Manage AMD NPU installare FastFlowLM dopo averne esaminato la licenza. Caricare un modello compatibile. Test inference verifica il dispositivo prima e dopo la risposta e accetta il checkpoint FLM esatto dichiarato da Lemonade. Unload libera la memoria e conserva i pesi. Delete from disk chiede conferma e rimuove i pesi locali per tutti gli utenti. È disponibile per i modelli chat FLM scaricati e non caricati. Evitare operazioni concorrenti direttamente sul demone. Un modello rimosso può restare nel catalogo come disponibile per il download.

Eseguire i controlli come root a macchina libera. Il primo legge il catalogo senza generare testo. Il secondo esegue un riscaldamento e tre richieste. Confrontare gli hash delle risposte e i contatori separatamente. Se mancano i contatori resta da accertare l’attribuzione del lavoro.

```bash
probe=/usr/libexec/stratotensor-studio/tools/xdna_pair.py
python3 -IB "$probe" --preflight
python3 -IB "$probe"
```

Lo stato catalog-ready conferma la selezione del modello. Il successo HTTP conferma che il demone ha risposto. Verificare che il dispositivo dichiarato resti invariato. Per qwen3-0.6b-FLM è valido il nome qwen3:0.6b se il checkpoint coincide prima e dopo la risposta.

Se mancano i tempi motore, verificare separatamente i comandi su accel0 a macchina libera. Comprendono tutti i contesti hardware. Il conteggio non si può convertire direttamente in millisecondi, utilizzo o token. Un cambio dei contesti invalida il confronto.

In Models → Manage AMD NPU aprire Open paired report. Selezionare il JSON di --pair o --pair-moe, fino a 256 KiB. Studio ricalcola le mediane nel browser senza inviare il file al server. Il primo valore misura la durata della coppia, gli altri le singole richieste. Se mancano tempi motore, i contatori di scheda restano separati.

## Verificare fonti web e assistenza alla GPU

Usare URL pubblici per i siti di ricerca e le importazioni di Knowledge. Studio verifica anche le destinazioni dei reindirizzamenti. I collegamenti con credenziali o parametri come `access_token`, `key` e `code` possono essere rifiutati anche se l’host è autorizzato. Un link sensibile blocca gli altri link diretti della stessa richiesta automatica. Trattare i link condivisi di Dropbox come privati.

Per le prove XDNA2 eseguire `--check-stream` prima di `--bench-moe`. In caso di errore leggere `failure.phase`, `mode`, `step` e l’eventuale numero della prova. Un errore in `flm-drain` significa che Studio attendeva ancora la NPU dopo la risposta della GPU. Escludere le prove incomplete dai confronti dei tempi.

A GPU libera e con pesi MoE installati, caricare solo qwen3-0.6b-FLM in Lemonade. Eseguire come root con i pacchetti Early.82 allineati. Verificare contextFacts e rankingValid anche a prova completata. In runs.snapshot leggere snapshotLimitBytes nelle righe draft. In runs.realign confrontare firstAt e rebasedAt. Usare --suite-moe per tutte e sette le prove.

```bash
draft=/usr/libexec/stratotensor-studio/tools/xdna_draft.py
runuser -u stratostudio -- python3 -IB "$draft" --check-moe-recovery
```
