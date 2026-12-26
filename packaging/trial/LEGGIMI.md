# StratoTensor Studio · prova locale e server LXC

Scegli l’archivio per la tua macchina e verifica SHA256SUMS con `shasum -a 256 -c SHA256SUMS` su macOS o `sha256sum -c SHA256SUMS` su Linux. Estrai in una cartella nuova. Apri il terminale nella cartella StratoTensor estratta. Usa un utente normale. Il pacchetto sperimentale è privo di firma e notarizzazione. Mantieni attive le protezioni di sistema. Se l’esecuzione è bloccata puoi compilare dal commit indicato in COMMIT seguendo il workflow trial.yml.

Servono Python 3.11 o successivo, curl per il download e, solo per Studio e il test, Node.js 20+ e Python con scrypt. Su Rocky Linux 10 puoi installare i prerequisiti con `sudo dnf install python3 nodejs curl`. Su Mac usa una versione recente di Python e Node per Apple Silicon. Con Homebrew già installato puoi usare `brew install python node`.

```sh
./Start.command --download --ask "What is the capital of Italy?"
./Start.command --self-test
./Start.command
```

La prima riga scarica da Hugging Face solo il GGUF SmolLM2-135M-Instruct Q4_K_M fissato nel codice e ne verifica SHA-256. Per uso offline passa `--model /percorso/file.gguf` a ogni comando con lo stesso file verificato. Il modello è piccolo e soprattutto anglofono. Usa domande brevi e controlla le risposte. Il limite totale è di 2.048 token inclusa la risposta. Il confronto separato dei decoder ARM64 usa 512 token.

Il test usa un archivio temporaneo per account e dati, controlla il blocco anonimo, login, citazione esatta, assenza della fonte e generazione. All’avvio normale scegli una password locale di almeno 12 caratteri per **admin**. Apri http://127.0.0.1:8765/web/ e prova una nuova chat. Per il recupero di testi abilita il plugin RAG, aggiungi e attiva una fonte di testo nella base di conoscenza. Per arrestare premi Ctrl+C nel terminale. Le prove successive riusano il modello e i dati in ~/.stratotensor-trial. Questa cartella contiene dati privati in chiaro e va protetta. La rimozione dell’archivio estratto lascia intatti questi dati.

Su un server usa `./Start.command --no-browser` e sul Mac `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 utente@server`. Usa lo stesso URL sul Mac. Non esporre la porta in rete. Per cambiare porta usa `--port 8877` e adatta entrambi gli estremi del tunnel. Il piano CPU digit16 parte con un massimo di due thread. Usa `--help` per verificare i valori di `--threads` ammessi dai limiti del processo e del container. In Plugins un amministratore può abilitare Training su CPU. In Training scegli Use example e Start CPU training. Apri Jobs per controllare i risultati e scaricare il checkpoint. Il modello di chat resta invariato. La prova esclude l’addestramento di modelli grandi e il cluster. Nessun aggiornamento automatico.

## Server Linux universale · selezione automatica

StratoTensor-Linux-Auto.tar.gz contiene i binari x86_64 e aarch64. Il launcher sceglie quelli adatti al sistema operativo. Entra nel CT come utente normale con home persistente. Installa i prerequisiti sopra. Su Ubuntu 24.04 verifica anche che Node.js sia almeno 20. Questi comandi usano la modalità automatica.

```bash
./server.sh detect
./server.sh test
./server.sh run
```

Il primo comando elenca le risorse visibili senza scaricare il modello. Il secondo verifica il download, esegue le prove e restituisce una ricevuta. Il terzo avvia il server in primo piano e al primo avvio chiede la password di admin. Premi Ctrl+C per arrestarlo. Dal computer client usa il tunnel SSH indicato sopra.

Per l’avvio persistente usa invece `./server.sh install`. Il comando verifica il server prima di installarlo. Richiede una sessione systemd utente, /usr/bin/python3 e Node nel PATH di systemd. Il modello e la password sono riutilizzati. Per l’avvio senza login, se opportuno, l’amministratore del CT può abilitare `sudo loginctl enable-linger "$USER"`.

Controlla con `systemctl --user status stratotensor-trial` e `journalctl --user -u stratotensor-trial`. Per fermare e disabilitare usa `systemctl --user disable --now stratotensor-trial`. I file si trovano in ~/.local/opt/stratotensor-trial e ~/.config/systemd/user/stratotensor-trial.service. Nessuna sovrascrittura automatica. Ferma il servizio prima di riprovare con un’altra modalità. I comandi usano la stessa porta e lo stesso archivio.

### Dispositivi candidati

| Host | GPU da verificare | Requisiti locali opzionali |
|---|---|---|
| AMD Strix Halo, inclusa Radeon 8060S | HIP gfx1151 | ROCm SDK con hipcc, rocminfo, g++ C++20 |
| Ryzen 9 7940HS con Radeon 780M | HIP gfx1103 | ROCm SDK capace di compilare ed eseguire sul dispositivo, rocminfo, g++ C++20 |
| NVIDIA DGX Spark, GB10, ARM64 | CUDA sm_121 | Driver NVIDIA, nvidia-smi, CUDA Toolkit 13 con nvcc, g++ C++20 |

Il rilevamento considera i dispositivi esposti al sistema, non deduce che la GPU o la NPU sia disponibile dal nome del processore. Il percorso HIP richiede /dev/kfd e il render node corretto. Per DGX Spark avvia direttamente su DGX OS con il driver installato. Una GPU non visibile a nvidia-smi o con capacità diversa da 12.1 non viene scelta per GB10. Per AMD la presenza di gfx1103 non certifica la compatibilità dello stack ROCm installato. Driver, SDK e pesi non sono inclusi. I percorsi di default sono /opt/rocm e /usr/local/cuda. Per installazioni diverse imposta ROCM_PATH o CUDA_HOME anche nell’ambiente del servizio.

Se rileva una GPU candidata, il launcher compila i moduli locali al primo uso e li riusa per la stessa revisione e architettura. I test confrontano undici formati delle proiezioni con la CPU, poi verificano tutti gli ID dei token in ingresso e in uscita su tre richieste fisse. Si usano un testo breve in inglese, un testo multilingue con accenti e una domanda ChatML su un elenco di 14 stazioni. In Settings → Server · GPU memory zero usa la VRAM libera o la memoria unificata disponibile entro i limiti del sistema e del container. STRATO_GPU_RESERVE_MIB lascia 256 MiB di margine e STRATO_GPU_MAX_MIB positivo fissa il tetto per worker. La selezione automatica richiede una riduzione di oltre il 5% rispetto alla CPU sulla somma delle tre mediane. Per ciascuna richiesta si esegue un riscaldamento seguito da tre misure. La prova breve include la tokenizzazione e non predice la velocità su prompt lunghi. Se il controllo non riesce il launcher lo segnala e in modalità automatica mantiene la CPU. Le GPU sono sperimentali. Le proiezioni sono accelerate, altre operazioni restano su CPU. Dopo l’avvio un errore del worker interrompe il servizio.

Prima di avviare il servizio puoi salvare il rapporto con `./server.sh test > trial.json`. In `backend_probe` confronta `cpu.median_ms` con i tempi delle GPU. Una GPU che supera le verifiche può comunque essere più lenta. Se viene esclusa per un errore, `stage` indica la fase di compilazione, proiezione o generazione. Leggi il dettaglio nel terminale. Le proiezioni nel rapporto di prova includono il riscaldamento. Il campo principale `gpu_projections` riguarda solo la risposta finale di Studio. Il test esegue le tre richieste anche su CPU sola. L’avvio ordinario su CPU le omette. I testi di prova sono indipendenti dai dati degli account. Controlla i dettagli hardware prima di condividere il file.

La sezione `native` riporta l’architettura della CPU e le impronte SHA-256 dei quattro eseguibili inclusi. Se dopo la selezione iniziale il caricamento sulla GPU fallisce, Auto registra la GPU in `backend_probe.failed_load` e imposta `selected` su `cpu`. La scelta esplicita della GPU continua a restituire un errore.

La sezione `direct_lookup` verifica il numero di sensori della stazione 11 in quattro documenti distinti di 20 stazioni ciascuno. In ogni coppia la stazione 11 compare prima all’undicesimo posto e poi al secondo. Attivando ogni documento separatamente si devono ottenere 28 e 43 in `results`, poi 43 e 28 in `crossover`, con l’impronta della fonte e le posizioni Unicode corrette. Con entrambe le fonti della stessa coppia attive il risultato deve essere ambiguo. Disattivandole non deve comparire alcun valore. Queste letture generano zero token. Il confronto separato su ARM64 valuta le risposte libere per entrambi i numeri e i due ordinamenti. Sono ammesse solo le cifre, con eventuale punto finale, e il token di fine sequenza entro 48 token.

Il campo `access` di `./server.sh detect` mostra se sono disponibili i compilatori e se l’utente può leggere e scrivere su KFD e su almeno un nodo di rendering. Verifica anche che il nodo corrisponda alla GPU corretta. Il rilevamento non scarica modelli o SDK.

Per la diagnosi sono disponibili `./server.sh test cpu`, `./server.sh test hip` e `./server.sh test cuda`. La scelta esplicita di una GPU richiede le stesse verifiche di correttezza e consente di provarla anche se è più lenta. Il campo gpu_projections conta le moltiplicazioni matrice-vettore completate sul dispositivo per l’ultima risposta. Il valore aumenta solo dopo sincronizzazione, trasferimento del risultato e controllo numerico. Il campo runtime riporta il backend, l’architettura e le allocazioni.

## Proxmox VE · dispositivi e verifica

Esempio per un CT non privilegiato con systemd. Prima verifica che la tua versione di `pct help set --verbose` supporti devN e controlla che gli slot scelti siano liberi con `pct config 123`. Sostituisci 123, il nome utente e i percorsi con i valori locali. Non riutilizzare uno slot occupato. Non è necessario mappare i dispositivi per la CPU.

1. Sul nodo Proxmox verifica `lspci -nnk`, `ls -l /dev/kfd /dev/dri/renderD* /dev/accel/accel*` e `readlink -f /sys/class/drm/renderD128/device/driver`. Per AMD cerca amdgpu e per XDNA verifica `readlink -f /sys/class/accel/accel0/device/driver` e amdxdna. Se il nodo non esiste, risolvi prima driver e firmware sull’host. Non installare il driver kernel nel CT.
2. Nel CT condiviso usa il gruppo render. Crealo con `sudo groupadd --system render` se assente, poi `sudo usermod -aG render nomeutente`. Sul nodo acquisisci il GID del gruppo **interno** prima di spegnere il CT. Pianifica l’interruzione del servizio.
3. Sul nodo, a CT spento, assegna solo i dispositivi richiesti. In alternativa usa Resources → Add → Device Passthrough con gli stessi percorsi, GID e modalità 0660. Se hai già dispositivi assegnati, registra le impostazioni e adatta gli indici prima di procedere.

```bash
CT=123
GID_CT=$(pct exec "$CT" -- getent group render | cut -d: -f3)
[[ "$GID_CT" =~ ^[1-9][0-9]*$ ]] || exit 1
pct config "$CT"
# Dopo aver verificato gli slot e concordato il fermo
pct shutdown "$CT"
pct set "$CT" --dev0 "path=/dev/kfd,gid=$GID_CT,mode=0660"
pct set "$CT" --dev1 "path=/dev/dri/renderD128,gid=$GID_CT,mode=0660"
# Opzionale, solo per NPU presente e autorizzata
pct set "$CT" --dev2 "path=/dev/accel/accel0,gid=$GID_CT,mode=0660"
pct start "$CT"
```

Dopo l’avvio verifica nel CT con `id`, `ls -l /dev/kfd /dev/dri/renderD128 /dev/accel/accel0` e `rocminfo` con l’utente del servizio. Se i permessi non tornano verifica il GID, le regole del CT e la sessione utente. Non disabilitare AppArmor e non concedere accesso generico ai dispositivi. Per annullare, a CT fermo rimuovi con `pct set 123 --delete dev2` solo gli slot creati da te, ripetendo per gli altri indici interessati.

## Capire dove gira una richiesta

Apri Hardware in Studio dopo il login. Il piano proviene dal decoder residente. Invia una domanda e controlla l’ultima generazione, il tempo inclusivo del prefill e i totali GPU/NPU. I totali sommano i tempi dei motori DRM leggibili tra campioni, possono sovrapporsi e perdere lavori molto brevi. Il campionamento avviene ogni secondo con aggiornamento della vista ogni 2,5 s. Il carico CPU può superare il 100% quando usa più core. Il trattino indica contatore non disponibile. Lo zero indica nessun incremento misurato. Il tempo della GPU non è una percentuale globale di utilizzo.

Per osservare un altro processo dello stesso utente, come un’applicazione NPU già in esecuzione nel CT, usa `python3 -IB tools/activity.py PID`. Per affiancarlo in Studio avvia invece `./Start.command --no-browser --observe-pid PID`. I totali esterni vengono mostrati separatamente a chi ha accesso a Studio. Non viene eseguito alcun modello NPU da questo decoder. La visibilità del nodo accelN non garantisce il supporto di un runtime. Per XDNA servono driver e firmware compatibili e un’applicazione compilata per quella NPU. Il contatore drm-engine-npu è disponibile solo se il driver lo esporta. AMD documenta Ubuntu 24.04 per il percorso Ryzen AI Linux. Questa prova non convalida tale stack su Rocky o in un LXC.

Riferimenti · [Proxmox pct](https://pve.proxmox.com/pve-docs/pct.1.html) · [AMD XDNA, contatori DRM](https://docs.kernel.org/accel/amdxdna/amdnpu.html) · [Ryzen AI Linux](https://ryzenai.docs.amd.com/en/latest/linux.html)

La CI crea due archivi dagli stessi file, confronta le impronte e verifica il pacchetto prima dell’estrazione. La riproducibilità fra compilazioni indipendenti richiede verifiche ulteriori.
