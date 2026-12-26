# Cluster mode and disaster recovery
Status: experimental job coordination library and isolated integration lab. No production cluster or Studio routing yet.

## Single system image
Standalone and clustered modes. Explicit enrollment via one-time join credentials and mutual TLS identities, cluster ID, authenticated node inventory. Every admitted API/Studio entrypoint presents the same global users, models, jobs, plugins, knowledge bases and agent workflows. A node forwards control requests to the elected coordinator or returns an explicit unavailable/read-only state during partition. Use a reviewed Raft-compatible replicated control store, odd voting members (3/5 recommended), quorum, fencing epochs, idempotency keys and durable job leases. No split-brain writes; worker-only nodes need not vote. Configure external ingress/load balancer optionally; one arbitrary healthy cluster member can act as gateway when control-plane quorum is reachable. Per-node hardware and settings remain inspectable.

## Link-aware scheduling
Measure RTT, throughput, loss, reliability, quotas, topology and cache locality; distinguish control-plane traffic from tensors and data. Placement accounts for measured compute/queue cost, model residency, authorization, memory and transfer cost. Replicate content-addressed weights and RAG shards asynchronously with chunk hashes and resumable transfers; move compact requests/results instead of full models on slow links. Prefer whole-model placement, independent requests, batch/embedding tasks, retrieval on data-local nodes, tool calls near MCP services and coarse DAG stages on WAN links. Pipeline/tensor/expert parallelism only with measured benefit; frequent all-reduce needs high-bandwidth low-latency links. For training, synchronous data parallel within fast islands, gradient accumulation, optional local-SGD/federated or periodic checkpoint/adapter aggregation across slow sites only under explicit algorithm and convergence validation; do not silently substitute approximate training for exact synchronous training. Mixed vendor execution requires numerical validation. RDMA/IB optional; TCP/TLS always available. Quotas, job cancellation, retries, deduplication and per-node accounting. Network loss must not silently duplicate consequential MCP writes.
The initial apps/cluster/planner.mjs is a pure placement calculator and collective communication-cost estimator, not a reservation or networking implementation.

## State export and restore
On-demand CLI/API/Studio and scheduled jobs. Export versioned consistent metadata snapshot at committed cluster log index, including desired configuration, topology/roles, plugin versions, model/dataset/KB manifests, job/checkpoint references, scheduler settings, user/role mappings, audit settings and pending updates. Include optional content-addressed model/data/checkpoint blobs explicitly; distinguish metadata-only from full disaster recovery. Encrypt authenticated archives using reviewed primitives, separate key material, redact secrets by default and offer explicitly authorized encrypted secret recovery. Sign/hash manifests, verify schema and compatibility, retention, remote destinations, incremental deduplication, restore dry-run and isolated recovery exercises. Do not export live bearer tokens, raw private keys or secrets in plaintext. Cluster restore creates a new fenced epoch and re-enrolls nodes; never clone live identities or restart side effects blindly. Snapshots must represent coherent state or clearly identify missing nodes/data.
## Acceptance
Three-node real test, arbitrary healthy gateway gives same global view, leader loss, partitions, node join/drain, job migration/restart, low-bandwidth and high-latency network emulation, real RAG/MCP/inference and training workloads, no unauthorized cross-tenant transfer, tested encrypted export/restore and scheduled execution. Benchmark against single-node and record communication overhead and quality.

## Encrypted export preview
`node apps/cluster/export-cli.mjs export STATE.json KEY.bin OUTPUT.json` encrypts explicitly supplied metadata using AES-256-GCM and a random 96-bit nonce. KEY.bin must contain 32 random bytes, kept separately in a protected location. `node apps/cluster/export-cli.mjs inspect OUTPUT.json KEY.bin` authenticates and reports metadata identity without restoring it. The input must contain scopeId, mode (standalone or cluster), revision and selected metadata sections. Common secret-named fields are removed as best-effort defense; this is not comprehensive DLP, so supply only reviewed metadata. No actual cluster snapshot or restore is performed. Schedule the command through the OS only after provisioning a trusted state producer, protected key and rotating destination. Never assume caller-provided metadata is coherent. Tests cover tampering, wrong keys and redaction.

## Experimental job ledger

A trusted scheduler constructs coordinator(gateway(endpoint, {ca, cert, key}), scope) from apps/cluster/coordinator.mjs. Use dedicated etcd v3 endpoints with mandatory client certificate verification, restricted network access and scope-specific access controls. The scope prefix alone is not authorization. Keep configuration out of user requests. A single endpoint receives one attempt per RPC. On timeout, check the same job ID after quorum returns. A missing reply does not rule out a committed write. No automatic retries of external effects are safe.

For failover, set `endpoint` to an array of two to five distinct HTTPS origins from the same etcd cluster. Set `clusterId` to its verified decimal ID as a JSON string. Use the same keys in the ledger CLI configuration, or pass the ID in the gateway options. Each status probe or linearizable read can visit each member once on transient connection errors or HTTP 502, 503 or 504. The last successful member is preferred. Authentication failures, unexpected replies and mismatched cluster IDs stop the operation. Before a transaction or lease request the client checks the selected member's cluster ID. It sends the mutation once. Check any uncertain result against the ledger before resubmission.

Italiano · Per il failover indicare in `endpoint` da due a cinque origini HTTPS dello stesso cluster etcd e in `clusterId` il suo ID decimale verificato come stringa. Il passaggio automatico riguarda le letture coerenti e le verifiche di stato. Una scrittura con esito incerto richiede un controllo del registro prima di ogni nuovo tentativo.

submit records immutable resource constraints and opaque IDs. claim selects an eligible worker with the planner, then atomically acquires a short exclusive lease. The job remains pending while leased. finish records only a SHA-256 digest if the job revision, scope, lease revision and owner still match. Cancellation invalidates prior receipts. Workers can duplicate computation after expiry, so keep external effects disabled. Device reservation and execution of user-supplied payloads remain outside the ledger. See the renewal and checkpoint procedure below.

backup(key) encrypts one linearizable read of 1–48 jobs with the existing envelope. Under a new scope call restore(envelope, key, expectedSource) for a dry run. Passing {apply:true} as the fourth argument also requires an empty destination in the write transaction. Live leases never transfer. Pending jobs become paused. Use a protected 32-byte key outside the store. Version 1 stores jobs only. Version 2 includes referenced training checkpoints. Neither version restores accounts, knowledge bases, model collections or service configuration.

Run node apps/cluster/quorum.mjs /path/to/etcd only on an isolated disposable Linux test host with unused loopback ports 19379/80, 19389/90 and 19399/19400. The lab starts three independent voters on one host. It kills its own processes to exercise leader loss, minority and restart. It runs fixed local CPU training, inference, retrieval and authenticated MCP reads and commits their digests through different gateways. The checkpoint passes locally between subprocesses. The planner uses estimated link costs. One separate lab path carries actual encrypted client traffic through a loopback relay with 40 ms delay each way and 1 Mbit/s per direction. It does not shape the Raft peer links. Client connections in this lab require ephemeral client certificates. The peer links use disposable loopback HTTP. Never expose them externally.

Italiano · Il laboratorio CI usa tre processi sullo stesso host. Verifica concorrenza, perdita del leader, rifiuto della minoranza, annullamento e ripristino cifrato dei metadati dei job. Il ripristino lascia sospesi i job aperti. Il laboratorio limita un collegamento client a 1 Mbit/s e aggiunge 40 ms per direzione. I dati dei modelli, gli account e le basi di conoscenza restano fuori dall’archivio. I carichi di lavoro sono locali. La distribuzione su tre macchine fisiche resta da provare.

## Scheduled POSIX job archives

Use apps/cluster/ledger-cli.mjs with a dedicated private directory owned by the operator. Supply a mode 0600 JSON configuration with endpoint (HTTPS origin or group with clusterId), scope, ca, cert, clientKey and archiveKey. The last four fields are absolute paths to the CA certificate, client certificate, private client key and separate 32-byte random archive key. Private keys and archives must be owner-only. Keep keys outside the backup directory in protected storage. Use a fresh target scope and an explicitly authorized certificate for recovery.

```sh
node apps/cluster/ledger-cli.mjs backup "$HOME/.config/stratotensor/ledger.json" "$HOME/.local/state/stratotensor/ledger"
node apps/cluster/ledger-cli.mjs restore "$TARGET_CONFIG" "$ARCHIVE" "$SOURCE_SCOPE"
node apps/cluster/ledger-cli.mjs restore "$TARGET_CONFIG" "$ARCHIVE" "$SOURCE_SCOPE" --apply
```

Backup authenticates the saved bytes before linking the file without replacement. Use a local filesystem supporting hard links and directory sync. Restore defaults to an offline dry run that checks only the archive. Apply checks the empty destination in the same transaction that writes all jobs. The demo timer and service in docs/examples are opt-in. Review the Node and application paths, provision the mode 0700 destination and configure independent retention and off-host copies. The CI lab shortens the timer interval inside an isolated user session. On ambiguous writes reconcile the destination before retrying.

Italiano · Il comando backup crea un archivio cifrato senza sovrascrivere quelli esistenti. Il ripristino senza --apply convalida solo l’archivio. Il servizio e il timer di esempio richiedono percorsi verificati e una directory privata già creata. Configurare conservazione e copie esterne separatamente.

## Training recovery and lease renewal

Use one private checkpoint directory per scope, owned by the operator with mode 0700 and trusted parent directories. Configure its absolute path as `checkpointDir` for both source and target, with distinct directories. Use separate storage for archives and keys. Checkpoints may contain sensitive training data. Only archive reviewed workloads. Keep the store available to each authorized worker through an independently protected mount or transfer.

1. Before expiry, call `renew(receipt, ttl)` with a duration of 3 to 3600 seconds. Use only the returned receipt. Rotation compares job revision, current lock revision and node atomically. Stop work on uncertain renewal.
2. At a consistent training boundary, hash the checkpoint with SHA-256. Use `checkpointStore(folder).saveCheckpoint(hash, bytes)` then `pause(receipt, hash, store.loadCheckpoint)`. The ledger accepts only a verified digest. Cancellation during I/O invalidates the transition.
3. Run the existing backup and dry-run commands. The v2 archive carries one copy per referenced digest, at most 8 MiB total across 48 jobs. Missing or changed bytes stop the backup. A dry run verifies all bytes without writing. Apply publishes immutable files before the empty-scope transaction. A rejected transaction can leave unreferenced files. Reconcile before cleanup.
4. Review the restored job and provide its current revision explicitly. The commands below do not start a worker. Resume moves a paused job to pending. A new claim returns the checkpoint digest. Check model, corpus and runtime compatibility before loading any state.

```sh
node apps/cluster/ledger-cli.mjs status "$TARGET_CONFIG" "$JOB_ID"
node apps/cluster/ledger-cli.mjs resume "$TARGET_CONFIG" "$JOB_ID" "$REVISION" --apply
```

### Ripresa dopo un guasto

Assegnare a ogni spazio una directory privata distinta, con permessi 0700, indicata in `checkpointDir`. Conservare separatamente chiavi e archivi. I checkpoint possono contenere dati sensibili. Autorizzare solo i nodi necessari. Il rinnovo sostituisce la ricevuta e blocca il precedente titolare. Se l’esito è incerto, interrompere il lavoro e controllare il registro. Salvare uno stato coerente e verificarne l’impronta prima della pausa. Il formato v2 include al massimo 8 MiB di dati distinti per archivio. La simulazione verifica tutti i file senza scrivere. Un conflitto può lasciare file privi di riferimenti. Il ripristino mantiene sospesi i job incompleti. Esaminare lo stato con `status` e usare `resume` con la revisione appena letta. Il nuovo esecutore deve verificare modello, dati e ambiente. Il laboratorio confronta lo stato finale dopo 60 passi, ripristino e altri 60 passi con quello ottenuto in 120 passi consecutivi. Restano da qualificare host fisici separati e modelli più grandi.

## Synchronous MoE workers

The [operator CPU trainer](moe.md#synchronous-cpu-training-over-mutual-tls) moves weight snapshots and selected causal windows over dedicated mutual TLS connections. The job ledger does not initiate these transfers. Use the same approved trust boundary for all peers. A failed wave cannot commit a partial Adam step. Resume from the last published NPZ checkpoint after starting a fresh pool. Keep this traffic off slow links. The operator sets a byte ceiling before any connection. The CLI reports per-worker payload counts.

Il [training CPU distribuito](moe.md#synchronous-cpu-training-over-mutual-tls) usa connessioni TLS dedicate, indipendenti dal registro dei lavori. Usare nodi fidati e una rete veloce. Una risposta mancante impedisce di applicare un aggiornamento parziale. Ripartire dall’ultimo checkpoint NPZ con un nuovo gruppo. L’operatore limita il traffico prima della connessione e riceve i contatori per processo.

## Worker loss during training / Perdita di un nodo di calcolo

The [recovery lab](moe-lab.md) tests synchronous CPU training and a partial step interrupted before its optimizer update. Control-plane quorum and training replay are separate experiments.

Nel [laboratorio](moe-lab.md#italiano) il coordinatore conserva lo stato precedente a un aggiornamento incompleto. La prova su un singolo host non misura la latenza fra macchine fisiche.
