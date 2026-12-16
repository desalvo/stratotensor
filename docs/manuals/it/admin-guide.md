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
I pacchetti separano core, server, Studio e MCP. Gli RPM attuali compilati su Ubuntu non sono qualificati su Rocky Linux 10. I test di firma usano chiavi temporanee; repository APT/DNF di produzione, pubblicazione GHCR e template Proxmox non sono attivi. Consultare [distribuzione](../../distribution.md).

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
Il tokenizer BPE a byte per le varianti GPT-2/SmolLM e il comando testuale offline sono in qualifica. Seguire la [procedura del decoder](../../decoder.md) per compilare i binari e passare un prompt ASCII stampabile tramite stdin. La GUI, i prompt Unicode e i template chat non sono ancora collegati. Il formato FP32 temporaneo è limitato a piccoli modelli verificati; nessuna affermazione prestazionale.

## 10. Modalità di riferimento compatta
Aggiungere `--packed` al comando testuale sperimentale per conservare i payload matriciali GGML supportati. Vettori di normalizzazione, attivazioni e cache KV rimangono FP32. I byte dei pesi e della cache riportati non includono overhead dell'allocatore, file temporanei e attivazioni. La modalità scalare è in qualifica; non è un backend GPU e non garantisce maggiore velocità. Consultare [procedura del decoder](../../decoder.md).

La CI hosted del 16 dicembre 2026 ha esportato il modello 135M vincolato a revisione in 538.060.032 byte di payload dei pesi FP32 e 103.668.480 byte di payload packed (circa 80,7% in meno). Non sono misure di RAM del processo o prestazioni. La CI hosted corretta 49900826641 è riuscita: SmolLM2 ha generato testo reale offline e tutti i sei casi ASCII del tokenizer coincidono con llama.cpp.

Il rapporto interno di parità token-ID contiene gli stessi ID di output in entrambe le modalità. I tempi singoli di caricamento e generazione sono 1,008 s (FP32) e 3,506 s (packed), non throughput isolato di decodifica. In questa osservazione il riferimento packed è più lento.

Il nuovo candidato AVX2 è selezionabile con `--packed --packed-kernel avx2` nel client testuale su CPU x86 compatibili. Il riferimento scalare resta predefinito; gli altri formati usano il percorso scalare. Il report distingue caricamento, prefill e generazione. La qualifica hosted del percorso ottimizzato è in attesa.
