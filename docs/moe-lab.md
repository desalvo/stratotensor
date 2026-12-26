# CPU MoE worker-loss lab

[Italiano](#italiano) · [Trainer and transfer limits](moe.md#synchronous-cpu-training-over-mutual-tls)

From the repository root on a disposable Linux runner, run one of these commands. Each mode uses a single host. Both modes require Python 3.11+ and OpenSSL.

```sh
python3 -IB apps/cluster/moe-lab.py --local
python3 -IB apps/cluster/moe-lab.py --docker
```

- **Local** uses the installed NumPy 2.3.5 and processes connected over loopback. It requires no container engine.
- **Docker** requires a non-root runner with access to the local Docker daemon at `/var/run/docker.sock`. Restrict this privileged access to a trusted disposable runner. The build downloads Python 3.12 slim Bookworm and NumPy 2.3.5. The training containers use one internal bridge with no published ports. The lab checks four distinct network namespaces, IP addresses and container IDs before training. Each container runs as the invoking non-root user with a read-only root filesystem, no Linux capabilities, a 512 MiB memory limit and a 64-process limit. A worker sees the trainer source and its own read-only directory. Only the coordinator has the corpus and a writable checkpoint directory. No Docker socket enters a container. Failure to provision isolation stops the test.

The lab generates a temporary CA and four separate certificates, pins the peers and runs the actual trainer CLI. It trains 334,848 parameters with three windows per step on the concatenated account and recovery guides. The third worker pauses on entry to the fifth forward pass. The harness kills that process or its entire container and requires the coordinator to report a failed connection. It checks that the saved step-four checkpoint is unchanged. The two surviving nodes start new worker sessions and finish eight more steps. Loss, balancing and routing at steps 4, 8 and 12 must match independent serial training. The final comparison checks training metadata and every FP32 tensor, then scores the Italian guide and architecture document separately.

The JSON output includes failure observation time, both checkpoint digests, tensor count and weighted bits per byte. Payload counts cover completed checkpoints and exclude the interrupted step and transport framing. Reported rates cover the serial twelve steps and resumed eight steps respectively. CPU seconds and peak RSS in KiB cover each coordinator process alone. Those timings are diagnostics for different intervals. Do not infer a speedup or physical fault tolerance from this test. Temporary credentials, containers, network and the image tag are removed on normal exit and handled failures. Use a disposable runner in case of abrupt host termination.

## Italiano

Eseguire uno dei comandi indicati sopra dalla radice del repository su Linux con Python da 3.11 e OpenSSL. Entrambe le modalità usano un solo host.

- **Local** richiede NumPy 2.3.5 installato e usa processi su loopback.
- **Docker** richiede un utente non root con accesso al demone Docker locale. Usare un runner affidabile ed effimero perché l'accesso al demone è privilegiato. La build scarica Python 3.12 slim Bookworm e NumPy 2.3.5. Il laboratorio verifica quattro identificativi, indirizzi IP e spazi di rete distinti su un bridge interno senza porte pubblicate. I container girano senza privilegi, con filesystem radice in sola lettura, 512 MiB di memoria e limite di 64 processi ciascuno. I worker vedono solo il codice e la propria directory in sola lettura. Il coordinatore ha il corpus e scrive i checkpoint. Nessun container riceve il socket Docker. Se manca l'isolamento la prova si arresta.

Il test genera una CA temporanea e quattro certificati distinti, controlla le impronte e avvia la CLI reale. Usa 334.848 parametri e tre finestre per passo sui manuali di gestione account e ripristino. Il terzo worker si ferma all'ingresso del quinto calcolo. Il laboratorio termina il processo o il relativo container e verifica che il coordinatore segnali la perdita della connessione e conservi il checkpoint del passo quattro. Due nuove sessioni sui nodi superstiti completano gli otto passi restanti. Perdita, bilanciamento e instradamento ai passi 4, 8 e 12 devono coincidere con il training seriale. Il confronto verifica metadati e tensori FP32 prima della valutazione sui documenti separati in italiano e inglese.

Il JSON riporta il tempo di rilevamento del guasto, le impronte, il numero di tensori e i bit per byte. I byte applicativi escludono il passo interrotto e il traffico di trasporto. Le velocità coprono dodici passi seriali e otto passi dopo la ripresa. Tempo CPU e picco RSS in KiB misurano il solo coordinatore. Questi dati non dimostrano un'accelerazione né la sopravvivenza al guasto di un host fisico. Credenziali, container, rete e tag temporaneo vengono rimossi al termine della prova e in caso di errori gestiti.

## Replay on separately provisioned Linux machines

The optional [operator harness](../apps/cluster/moe_hosts.py) runs the same 12-step workload with one coordinator and three workers. Use four authorized, isolated Linux systems, a fast private network and identical trusted source revisions, NumPy 2.3.5 and BLAS. The [mutual TLS instructions](moe.md#prepare-a-run) apply. Provision keys independently on their owner machines. Restrict ingress to the coordinator. Configure three distinct worker addresses, fixed unprivileged ports and peer certificate pins in rank order. Set the coordinator's `max_step_bytes` to 33554432. Use a fresh private working directory per node and a single fresh trial ID, generated once with `python3 -c 'import secrets; print(secrets.token_hex(16))'`. Set `trial` to the same value on all four nodes and `lab` to the absolute path of the script on each node.

Run the worker line once on each worker with its own `rank` set to 1, 2 or 3. Start the coordinator within 120 seconds of the workers becoming ready. Only the operator starts these commands. The harness has no remote control or provisioning service.

```sh
python3 -IB "$lab" "$trial" worker "$rank" worker.json "worker-$rank.json"
```

```sh
python3 -IB "$lab" "$trial" coordinator pool.json snapshots coordinator.json
```

Transfer just the three completed worker reports over a trusted private channel to the coordinator. Keep the four reports private. The program creates them with owner-only access and refuses to replace them. Use a new directory and trial ID if a session fails. From the coordinator's working directory run the following command and retain the aggregate JSON with the exact source commit.

```sh
python3 -IB "$lab" "$trial" verify snapshots coordinator.json worker-1.json worker-2.json worker-3.json
```

Each authenticated connection binds the trainer and harness digests, trial, phase and rank before training. Worker three closes its connection immediately before computing its step-five gradient. The two survivors accept fresh sessions on their original listeners. The verifier matches five one-use receipts, checks the interrupted step-four checkpoint, compares metadata and all tensors in the two final files, and scores both held-out documents again. It requires three private worker addresses and four distinct, trial-specific Linux boot observations. The `--single-host` verifier option instead requires only loopback endpoints and one boot observation. Run `python3 -IB tests/test_moe_hosts.py` from the repository root for that isolated regression.

Round trips include the application handshake over established TLS, in rank order for the initial pool and then for the resumed pool. The failed wave timer begins before sending the fifth step. Application bytes include the five handshake exchanges and exclude uncommitted training traffic. CPU seconds and process peak RSS are listed for the coordinator and then per worker in rank and session order. The coordinator covers serial training, both distributed attempts and scoring. Worker CPU time covers each accepted connection. RSS is the process lifetime high-water mark. Serial and resumed training rates cover 12 and 8 steps respectively.

The receipts assume trusted participants and secure collection. The summary omits boot pseudonyms and session identifiers. Distinct kernels can belong to virtual machines on one server. This trial exercises a worker disconnect. Physical host failure, independent provisioning, degraded links, checkpoint migration across machines and control-plane recovery require separate evidence.

## Prova su macchine Linux predisposte separatamente

Per usare lo [strumento](../apps/cluster/moe_hosts.py) servono un coordinatore e tre worker Linux autorizzati e isolati, una rete privata veloce e versioni identiche di sorgenti, NumPy 2.3.5 e BLAS. Seguire le [istruzioni TLS](moe.md#addestramento-cpu-sincrono-con-tls-reciproco). Creare le chiavi sui rispettivi nodi e limitare l’accesso al coordinatore. Configurare tre IP privati distinti, porte fisse non privilegiate, impronte in ordine di rango e `max_step_bytes` pari a 33554432. Usare nuove directory private. Generare una sola volta l’identificativo casuale indicato sopra e assegnarlo a `trial` su tutti i nodi. Impostare `lab` al percorso assoluto locale dello script.

Eseguire il primo comando su ciascun worker, con `rank` pari a 1, 2 o 3. Avviare il secondo sul coordinatore entro 120 secondi. Il terzo worker chiude la connessione prima di calcolare il gradiente al quinto passo. Gli altri due accettano nuove sessioni e ripartono dal quarto. Trasferire solo i tre resoconti completati al coordinatore su un canale fidato. Proteggere i quattro file privati. Se la prova fallisce, ripartire con una directory e un identificativo nuovi.

Il terzo comando confronta le cinque ricevute, ricontrolla il checkpoint del quarto passo, confronta metadati e tensori finali e ricalcola i punteggi sui due documenti di verifica. Conservare il riepilogo insieme alla revisione esatta. La verifica ordinaria richiede tre IP privati distinti e quattro identificativi di avvio Linux diversi, pseudonimizzati per la singola prova. Con `--single-host` richiede invece loopback e un solo avvio del kernel. Il comando `python3 -IB tests/test_moe_hosts.py` esegue questa regressione in locale.

Le latenze includono lo scambio applicativo su TLS già stabilito. Il tempo del quinto passo parte prima dell’invio. I byte applicativi includono i cinque scambi iniziali ed escludono il passo interrotto. I dati CPU e RSS riportano prima il coordinatore, poi i worker per rango e sessione. Il picco RSS è cumulativo per processo. Le velocità coprono dodici passi seriali e otto dopo il ripristino. Le ricevute presuppongono nodi e canali fidati. Kernel distinti possono appartenere a macchine virtuali sullo stesso server. Restano da verificare separatamente il guasto di un host fisico, la gestione indipendente delle credenziali, i collegamenti degradati, la migrazione dei checkpoint tra macchine e il ripristino del coordinamento.
