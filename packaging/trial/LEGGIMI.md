# StratoTensor Studio · prova locale e server LXC

Scegli l’archivio per la tua macchina e verifica SHA256SUMS con `shasum -a 256 -c SHA256SUMS` su macOS o `sha256sum -c SHA256SUMS` su Linux. Estrai in una cartella nuova. Apri il terminale nella cartella StratoTensor estratta. Usa un utente normale. Il pacchetto sperimentale è privo di firma e notarizzazione. Mantieni attive le protezioni di sistema. Se l’esecuzione è bloccata puoi compilare dal commit indicato in COMMIT seguendo il workflow trial.yml.

Servono Python 3.11 o successivo, curl per il download e, solo per Studio e il test, Node.js 20+ e Python con scrypt. Su Rocky Linux 10 puoi installare i prerequisiti con `sudo dnf install python3 nodejs curl`. Su Mac usa una versione recente di Python e Node per Apple Silicon. Con Homebrew già installato puoi usare `brew install python node`.

```sh
./Start.command --download --ask "What is the capital of Italy?"
./Start.command --self-test
./Start.command
```

La prima riga scarica da Hugging Face solo il GGUF SmolLM2-135M-Instruct Q4_K_M fissato nel codice e ne verifica SHA-256. Per uso offline passa `--model /percorso/file.gguf` a ogni comando con lo stesso file verificato. Il modello è piccolo e soprattutto anglofono. Usa domande brevi e controlla le risposte. Il limite totale è di 512 token inclusa la risposta.

Il test usa un archivio temporaneo per account e dati, controlla il blocco anonimo, login, citazione esatta, assenza della fonte e generazione. All’avvio normale scegli una password locale di almeno 12 caratteri per **admin**. Apri http://127.0.0.1:8765/web/ e prova una nuova chat. Per il recupero di testi abilita il plugin RAG, aggiungi e attiva una fonte di testo nella base di conoscenza. Per arrestare premi Ctrl+C nel terminale. Le prove successive riusano il modello e i dati in ~/.stratotensor-trial. Questa cartella contiene dati privati in chiaro e va protetta. La rimozione dell’archivio estratto lascia intatti questi dati.

Su un server usa `./Start.command --no-browser` e sul Mac `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 utente@server`. Usa lo stesso URL sul Mac. Non esporre la porta in rete. Per cambiare porta usa `--port 8877` e adatta entrambi gli estremi del tunnel. Il piano CPU digit16 usa due thread, regolabili con `--threads 1` fino a `--threads 8`. Training e cluster sono esclusi da questa prova. Nessun aggiornamento automatico.

## Server Linux x86_64 in LXC

Entra nel container come utente normale con home persistente. Installa i prerequisiti sopra. Usa `./server.sh test cpu` per scaricare e verificare il modello ed eseguire il test isolato. Con `./server.sh run cpu` avvii Studio in primo piano. Con `./server.sh install cpu` installi invece il servizio utente persistente dopo il test. Il comando richiede una sessione systemd utente, /usr/bin/python3 e Node nel PATH di systemd. Il modello e la password sono riutilizzati. Per l’avvio senza login, se opportuno, l’amministratore del container può abilitare `sudo loginctl enable-linger "$USER"`.

Controlla con `systemctl --user status stratotensor-trial` e `journalctl --user -u stratotensor-trial`. Per fermare e disabilitare usa `systemctl --user disable --now stratotensor-trial`. I file si trovano in ~/.local/opt/stratotensor-trial e ~/.config/systemd/user/stratotensor-trial.service. Nessuna sovrascrittura automatica. Ferma il servizio prima di riprovare con un altro backend. Le due modalità usano la stessa porta e lo stesso archivio.

### Radeon 8060S su Strix Halo

Per la modalità sperimentale ibrida serve il driver sull’host, accesso in lettura e scrittura del tuo utente a /dev/kfd e al solo render node della GPU nel container, ROCm SDK per gfx1151 in /opt/rocm o ROCM_PATH, CMake 3.21+ e compilatori C e C++20. Verifica prima `rocminfo | grep gfx1151` e che la GPU sia il dispositivo HIP 0. Evita container privilegiati e permessi globali. Il kit non modifica il passthrough.

Esegui `./server.sh install hip` oppure `./server.sh run hip`. Lo script compila localmente il decoder HIP e misura le proiezioni fisiche prima dell’avvio. L’installazione verifica anche il modello e Studio. Per il solo collaudo usa `./server.sh test hip`. Cerca hip-ggml-hybrid-reference, hip_architecture gfx1151, byte dei pesi e memoria di lavoro nei log. Le proiezioni vengono delegate alla GPU, altre operazioni restano su CPU. Budget dei payload GPU 512 MiB. In caso di errore il percorso HIP si ferma. Per riprovare esplicitamente su CPU usa `./server.sh run cpu`. Le prestazioni su questa GPU restano da qualificare.

## Proxmox VE · dispositivi e verifica

Esempio per un CT non privilegiato con systemd. Prima verifica che la tua versione di `pct help set --verbose` supporti devN e controlla che gli slot scelti siano liberi con `pct config 123`. Sostituisci 123, il nome utente e i percorsi con i valori locali. Non riutilizzare uno slot occupato. Non è necessario mappare i dispositivi per la CPU.

1. Sul nodo Proxmox verifica `lspci -nnk`, `ls -l /dev/kfd /dev/dri/renderD* /dev/accel/accel*` e `readlink -f /sys/class/drm/renderD128/device/driver`. Per AMD cerca amdgpu e per XDNA verifica `readlink -f /sys/class/accel/accel0/device/driver` e amdxdna. Se il nodo non esiste, risolvi prima driver e firmware sull’host. Non installare il driver kernel nel CT.
2. Nel CT crea un gruppo dedicato con `sudo groupadd --system stratoaccel` se assente, poi `sudo usermod -aG stratoaccel nomeutente`. Sul nodo acquisisci il GID del gruppo **interno** prima di spegnere il CT. Pianifica l’interruzione del servizio.
3. Sul nodo, a CT spento, assegna solo i dispositivi richiesti. In alternativa usa Resources → Add → Device Passthrough con gli stessi percorsi, GID e modalità 0660. Se hai già dispositivi assegnati, registra le impostazioni e adatta gli indici prima di procedere.

```bash
CT=123
GID_CT=$(pct exec "$CT" -- getent group stratoaccel | cut -d: -f3)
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

Per osservare un altro processo dello stesso utente, come un’applicazione NPU già in esecuzione nel CT, usa `python3 -IB tools/activity.py PID`. Per affiancarlo in Studio avvia invece `./Start.command --no-browser --observe-pid PID` aggiungendo `--backend hip` solo dopo aver compilato HIP. I totali esterni vengono mostrati separatamente a chi ha accesso a Studio. Non viene eseguito alcun modello NPU da questo decoder. La visibilità del nodo accelN non garantisce il supporto di un runtime. Per XDNA servono driver e firmware compatibili e un’applicazione compilata per quella NPU. Il contatore drm-engine-npu è disponibile solo se il driver lo esporta. AMD documenta Ubuntu 24.04 per il percorso Ryzen AI Linux. Questa prova non convalida tale stack su Rocky o in un LXC.

Riferimenti · [Proxmox pct](https://pve.proxmox.com/pve-docs/pct.1.html) · [AMD XDNA, contatori DRM](https://docs.kernel.org/accel/amdxdna/amdnpu.html) · [Ryzen AI Linux](https://ryzenai.docs.amd.com/en/latest/linux.html)
