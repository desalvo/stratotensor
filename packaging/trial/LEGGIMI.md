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
