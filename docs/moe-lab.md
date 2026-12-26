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
