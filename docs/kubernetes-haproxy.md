# Studio behind HAProxy Ingress · Studio dietro HAProxy Ingress

[Italiano](#italiano) · [English](#english) · [RPM](../rpm/README.md)

| Resource / Risorsa | Value / Valore |
|---|---|
| Public GUI / GUI pubblica | https://stratotensor.example.com/web/ |
| Public status / Stato | https://stratotensor.example.com/api/v1/status |
| Chat with authentication / Chat autenticata | POST /api/chat |
| External backend / Server esterno | stratotensor.local · 192.168.1.1 TCP 8765 |
| Service | stratotensor/stratotensor-external · http |
| Ingress | stratotensor/stratotensor-web · haproxy |
| TLS Secret | stratotensor/stratotensor-tls |

## Italiano

Da early.6 la radice / e /web restituiscono HTTP 307 verso /web/. Per le versioni precedenti apri /web/ direttamente. Se ricevi 404 anche su /web/, controlla che Ingress conservi il percorso. Per i controlli HTTP che richiedono 200 usa GET /api/v1/status.

### Processi e porte

L'unità systemd è `stratotensor-studio`. Il launcher Python gestisce il modello e avvia il processo Node.js denominato `stratotensor` da early.5. Con early.4 si vede `node`. GUI e API condividono lo stesso listener TCP, configurato con STRATO_PORT. Il processo principale di systemd può quindi essere Python. Il motore interno si collega tramite loopback su una porta assegnata dal sistema all'avvio. Non esporla. La porta 8766 non è un secondo servizio da pubblicare. Inoltra tutto il percorso / senza riscritture.

### Quali IP inserire

1. Prima di aprire il firewall, esegui la cattura dei soli SYN sul server e genera una richiesta HTTPS tramite Ingress. Anche se Studio è ancora su loopback, un SYN arrivato al server può essere osservato. Se la rete lo filtra prima, verifica il percorso sul nodo di uscita. Evita richieste concorrenti e identifica le sonde di salute separatamente.
2. Confronta gli IP sorgente con quelli dei pod del **controller**, che possono trovarsi in un altro namespace, con i nodi e con la configurazione SNAT. Verifica tutte le repliche, incluse quelle dopo un failover. Un solo campione potrebbe essere incompleto.
3. Con routing diretto usa gli IP dei pod HAProxy effettivamente osservati. Con hostNetwork o SNAT usa gli IP di uscita osservati dei nodi. Con un egress gateway usa i suoi IP dedicati. Gli IP dei pod possono cambiare. Se altre applicazioni condividono lo stesso IP di uscita, limita anche il traffico a livello di cluster o assegna un'uscita dedicata. L'IP da solo non distingue processi dietro lo stesso NAT.
4. Non dedurre la fiducia da X-Forwarded-For, IP pubblico, ClusterIP, IP del backend o CIDR generico del cluster. Configura IP IPv4 separati da virgole e limita TCP 8765 alle stesse sorgenti nel firewall. Proteggi la tratta HTTP privata.

### Configurazione

Scegli **un solo** [manifesto EndpointSlice](examples/haproxy-endpointslice.yaml) o [manifesto Endpoints legacy](examples/haproxy-endpoints.yaml) secondo la versione del controller. Il Service non ha selettore. Adatta IP, host, classe e Secret TLS. Il namespace e il Secret con certificato valido devono esistere prima del test. Se usi il certificato predefinito del controller, ometti secretName solo dopo aver verificato la copertura del nome DNS. Per controller datati aggiungi l'annotazione kubernetes.io/ingress.class con lo stesso valore della classe, se necessaria.

Gli esempi si riferiscono al controller comunitario HAProxy Ingress con terminazione TLS sul controller stesso. Controlla immagine, versione e prefisso delle annotazioni. Se il controller vieta config-backend, fai configurare le regole equivalenti dal gestore del cluster, senza abilitare snippet arbitrari per tutti. Conserva Host e Origin. Rimuovi Forwarded, X-Forwarded-Host e X-Forwarded-Port. Sovrascrivi X-Forwarded-Proto con un solo https solo per connessioni TLS. Non usare queste regole inalterate se TLS termina a monte.

In Settings → Server → External name, tramite tunnel SSH, salva https://stratotensor.example.com senza /web/. In alternativa STRATO_EXTERNAL_URL imposta e blocca il valore. Le modifiche a sysconfig richiedono riavvio. Dopo aver verificato il login, controlla il comportamento con tutte le repliche. Un 403 di Studio indica di controllare peer, Host, protocollo, intestazioni duplicate e Origin. Per 502/503 controlla anche listener, firewall, routing ed endpoint. Se la chat si interrompe, verifica i timeout lato client, controller e bilanciatore.

## English

From early.6, / and /web return HTTP 307 to /web/. On earlier builds visit /web/ directly. If /web/ also returns 404, check that Ingress preserves the path. Use GET /api/v1/status for probes requiring HTTP 200.

The systemd unit is `stratotensor-studio`. A Python launcher manages inference and starts a Node.js process named `stratotensor` from early.5 onwards (`node` on early.4). The web UI and API share STRATO_PORT. The systemd main PID may be Python. The internal model endpoint uses an OS-assigned loopback port. Do not publish it or assume a second API on 8766. Forward the entire / path without rewriting.

Capture incoming SYNs on the server while making controlled HTTPS requests. Compare the source addresses with the ingress controller pods, nodes and egress configuration. Controllers may run in another namespace. Check every replica and failover path, differentiating health checks. Use observed pod IPs for direct routing, actual node addresses for host networking or node SNAT, or dedicated egress gateway addresses. Pod addresses may change. Restrict shared NAT egress at the cluster or dedicate an address to the controller. An IP cannot distinguish workloads behind the same NAT. Never infer trust from X-Forwarded-For, the frontend VIP, ClusterIP, backend address or a blanket cluster CIDR. Match firewall rules to trusted IPv4 peers and protect the private HTTP hop.

Choose **one** [EndpointSlice](examples/haproxy-endpointslice.yaml) or [legacy Endpoints](examples/haproxy-endpoints.yaml) example supported by your controller. The Service has no selector. Adapt address, host, class and TLS Secret. Provision the namespace and certificate before testing. Omit secretName only for a valid default certificate. Older controllers may require the matching kubernetes.io/ingress.class annotation.

These examples target community HAProxy Ingress terminating TLS itself. Verify image, version and annotation prefix. Where config-backend is restricted, use equivalent operator-managed header rules instead of enabling arbitrary snippets globally. Preserve Host and Origin, strip Forwarded, X-Forwarded-Host and X-Forwarded-Port and overwrite X-Forwarded-Proto with a single https only for TLS connections. Adapt these rules if TLS terminates upstream.

Through the SSH tunnel set Settings → Server → External name to https://stratotensor.example.com without /web/. Alternatively STRATO_EXTERNAL_URL overrides and locks the field. Restart after sysconfig changes. Test login through every replica. On Studio 403 check the peer address, Host, protocol, duplicate headers and Origin. On 502/503 check routing, listener, firewall and endpoints. For interrupted chat streams check client, controller and load balancer timeouts.

## Commands / Comandi

Server · 192.168.1.1

```bash
systemctl status stratotensor-studio --no-pager
ss -lntp 'sport = :8765'
sudo tcpdump -nni any 'ip and dst host 192.168.1.1 and tcp dst port 8765 and tcp[tcpflags] & (tcp-syn|tcp-ack) = tcp-syn'
```

Kubernetes · inspect the controller and trigger traffic / identifica il controller e genera traffico

```bash
kubectl get ingressclass haproxy -o yaml
kubectl get pods -A -o wide | grep -i haproxy
kubectl get nodes -o wide
kubectl -n stratotensor get svc,ingress,endpoints,endpointslices -o wide
curl -fsS https://stratotensor.example.com/api/v1/status
```

/etc/sysconfig/stratotensor-studio · replace both example peers / sostituisci entrambi gli IP di esempio

```ini
STRATO_BIND=0.0.0.0
STRATO_PORT=8765
STRATO_TRUSTED_PROXIES=192.168.1.21,192.168.1.22
# STRATO_EXTERNAL_URL=https://stratotensor.example.com
```

```bash
sudo systemctl restart stratotensor-studio
curl -fsS http://127.0.0.1:8765/api/v1/status
```

After provisioning the namespace and TLS Secret / dopo aver predisposto namespace e Secret TLS

```bash
manifest=docs/examples/haproxy-endpoints.yaml
kubectl apply --dry-run=server -f "$manifest"
kubectl apply -f "$manifest"
curl -fsS https://stratotensor.example.com/web/ -o /dev/null
curl -fsS https://stratotensor.example.com/api/v1/status
```

[Kubernetes Service](https://kubernetes.io/docs/concepts/services-networking/service/#services-without-selectors) · [HAProxy Ingress configuration](https://haproxy-ingress.github.io/docs/configuration/keys/) · [Cilium masquerading example](https://docs.cilium.io/en/latest/network/concepts/masquerading/)
