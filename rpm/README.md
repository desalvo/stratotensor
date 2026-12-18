# Studio Server · Rocky Linux 10 x86_64

[GitHub · server-packages-early](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early)

[Kubernetes HAProxy Ingress · processi, porte e IP fidati / processes, ports and trusted peers](../docs/kubernetes-haproxy.md) · [Endpoints](../docs/examples/haproxy-endpoints.yaml) · [EndpointSlice](../docs/examples/haproxy-endpointslice.yaml)

In Studio, open [localhost:8765](http://localhost:8765/) or the configured external origin. From early.6, GET and HEAD on `/` or `/web` redirect to `/web/` with HTTP 307. Use `/web/` directly on older builds. The status endpoint remains `/api/v1/status`.

In Studio apri [localhost:8765](http://localhost:8765/) o l'indirizzo esterno configurato. Da early.6, GET e HEAD su `/` o `/web` reindirizzano a `/web/` con HTTP 307. Nelle versioni precedenti apri direttamente `/web/`. Per lo stato usa `/api/v1/status`.

## DNF firmato / Signed DNF · Rocky Linux 10 x86_64

Alla prima installazione verifica il digest del pacchetto di configurazione e il fingerprint della chiave pubblica con una fonte fidata. Il pacchetto abilita la verifica GPG sia degli RPM sia dei metadati. DNF può chiedere conferma per entrambi. Accetta solo il fingerprint riportato sotto.

On first install, check the configuration package digest and the public key fingerprint against a trusted source. Both package and metadata verification are enabled. DNF may prompt separately for both. Accept only the fingerprint below.

Fingerprint: `E75546DC4FA8BFBFFFF915FBF29DD42FB7AF229E`

```bash
set -e
base=https://desalvo.github.io/stratotensor/early-release/
curl -fsSLo stratotensor-release-early.rpm "${base}stratotensor-release-early.rpm"
echo "59de2756078d110ac16a0f74593f57662bb7bb37bbcd2821bc546fcde2bce123  stratotensor-release-early.rpm" | sha256sum -c -
curl -fsSLo RPM-GPG-KEY-stratotensor-early "${base}RPM-GPG-KEY-stratotensor-early"
echo "f25e32fd50213b2b5f10f8d96534982d1f7c5209212fde2345f116fbcaf9fd46  RPM-GPG-KEY-stratotensor-early" | sha256sum -c -
rpm --import RPM-GPG-KEY-stratotensor-early
dnf --setopt=localpkg_gpgcheck=1 install ./stratotensor-release-early.rpm
dnf install stratotensor-studio-server
```

Se hai già installato la stessa versione da un RPM non firmato, dopo il backup esegui `dnf reinstall stratotensor-studio-server` per sostituirla con la copia firmata. Verifica prima che DNF proponga il repository stratotensor-early.

If you installed the same version from an unsigned RPM, back up first and use `dnf reinstall stratotensor-studio-server` to replace it with the signed build. Check that DNF selects stratotensor-early.

Aggiornamento dopo backup / Upgrade after backup

```bash
dnf upgrade stratotensor-studio-server
systemctl try-restart stratotensor-studio
```

Per una nuova installazione leggi come root /etc/stratotensor-studio/initial-admin-password e segui le istruzioni di accesso sotto. Per un server già configurato conserva le credenziali correnti. Il downgrade del pacchetto non ripristina automaticamente dati o schemi precedenti.

For a new installation read /etc/stratotensor-studio/initial-admin-password as root and follow the login instructions below. Existing installations retain their credentials. Downgrading the package does not restore previous data or database schemas.

## Alternativa manuale / Manual alternative

## Italiano

Pacchetto early sperimentale, senza firma, separato dal vecchio servizio di sola lettura. Usa il file RPM e il file .rpm.sha256 della stessa build. La verifica del digest controlla l’integrità. Installa solo da una provenienza fidata. Se la policy locale richiede una firma, usa il processo di firma della tua organizzazione. Controlla prima che la porta 8765 sia libera. Esegui i comandi amministrativi nel container. L’account dedicato viene creato da RPM.

## English

Unsigned early package for evaluation. This is separate from the older read-only service. Use the RPM and .rpm.sha256 from the same trusted build. The digest checks integrity. Follow your site’s signing process if signatures are mandatory. Confirm port 8765 is free before starting. Run the administrative commands inside the container. RPM creates a dedicated service account.

## Installazione / Installation

```bash
sha256sum -c stratotensor-studio-server-*.rpm.sha256
dnf install ./stratotensor-studio-server-*.x86_64.rpm
cat /etc/stratotensor-studio/initial-admin-password
systemctl status stratotensor-studio --no-pager
journalctl -u stratotensor-studio -n 40 --no-pager
```

Su una nuova installazione con systemd attivo, DNF abilita il servizio al boot e ne richiede subito l’avvio in background. Al primo avvio viene scaricato e verificato SmolLM2-135M-Instruct Q4_K_M. Il pacchetto crea il database e una password casuale di admin alla prima installazione. Leggila da un terminale privato come root. Dopo il primo accesso cambiala in Account, verifica il nuovo accesso e rimuovi il file iniziale con il comando sotto. Per aggiornare usa dnf install con il nuovo RPM e salta il comando cat. Un database esistente viene conservato, anche se il file della password iniziale è già stato eliminato. Dal Mac apri il tunnel seguente e poi visita http://127.0.0.1:8765/web/. Il modello, le chat e gli account sono in /var/lib/stratotensor-studio/.stratotensor-trial. I dati locali sono in chiaro e restano dopo la disinstallazione. Proteggi questa directory. Prima degli aggiornamenti esegui un backup. Riavvia il servizio dopo un aggiornamento. [Client esterni](../docs/ollama.md).

A fresh install with a running systemd enables the service at boot and requests immediate background startup. First start downloads and verifies SmolLM2-135M-Instruct Q4_K_M. The RPM initializes a new database with a random admin password on first installation. Read it as root in a private terminal. Change it in Account, verify the new login and remove the initial file with the command below. Upgrade with dnf install on the newer RPM, skipping cat. Existing accounts are preserved even after deletion of the initial password file. From the client open this tunnel and visit http://127.0.0.1:8765/web/. Local plaintext data under /var/lib/stratotensor-studio/.stratotensor-trial survives removal. Protect this directory, back it up before upgrades and restart the service after upgrading. [External clients](../docs/ollama.md).

```bash
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@server
```

Dopo aver verificato la nuova password / After verifying the new password

```bash
rm -- /etc/stratotensor-studio/initial-admin-password
```

Se l’inizializzazione fallisce, controlla il database e il file iniziale prima di riprovare. Non eliminare dati esistenti. Se necessario ripristina il backup. Il servizio scarica il modello in modo asincrono. DNF può terminare prima che il server sia pronto. Per installazioni offline o servizi disabilitati usa systemctl enable --now stratotensor-studio sul sistema avviato.

If initialization fails, inspect the database and credential file before retrying. Preserve existing data and restore from backup if required. The service downloads the model asynchronously. DNF may finish before the server is ready. For offline installations or disabled services use systemctl enable --now stratotensor-studio on the running host.

## HIP · Radeon 8060S

```bash
command -v hipcc
ls -l /opt/rocm*/bin/hipcc
dnf provides '*/bin/hipcc'
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
```

Verifica gfx1151, hipcc, gxx, kfd_rw e render_rw con l’utente del servizio. Usa ROCM_PATH per la directory dell’SDK che contiene bin/hipcc. Se manca il compilatore, seleziona i pacchetti di sviluppo HIP della stessa versione del runtime. Su Proxmox assegna i dispositivi necessari a un gruppo dedicato con il GID del container, preservando l’accesso degli altri servizi. [Indicazioni LXC](../packaging/trial/LEGGIMI.md). Evita di aggiungere il servizio a gruppi di sistema estranei. Prova HIP sulla porta 8877 libera prima di impostare STRATO_BACKEND=auto o hip in /etc/sysconfig/stratotensor-studio. Riavvia con systemctl restart stratotensor-studio. Se necessario ripristina cpu.

Verify gfx1151, hipcc, gxx, kfd_rw and render_rw as the service user. Point ROCM_PATH to the SDK containing bin/hipcc. Use matching HIP development packages if the compiler is missing. Grant a dedicated device group access in the container, preserving other services’ access. Avoid unrelated system groups. Test HIP on unused port 8877 before changing STRATO_BACKEND to auto or hip in /etc/sysconfig/stratotensor-studio. Restart with systemctl restart stratotensor-studio. Revert to cpu if necessary.

```bash
runuser -u stratostudio -- env ROCM_PATH=/opt/rocm /usr/bin/stratotensor-studio \
  --self-test --backend hip --port 8877 --download > strato-hip-test.json
```

Controlla runtime.backend e gpu_projections. Il backend ibrido esegue le proiezioni sulla GPU. La modalità auto può preferire la CPU. La prova hardware è separata dalla generazione dei manuali.

Check runtime.backend and gpu_projections. The hybrid backend offloads projections to the GPU. Auto can prefer CPU. Hardware testing is separate from document generation.

## External name · TLS termination / Terminazione TLS

**Italiano** · Al primo accesso usa il tunnel SSH sopra. Come admin apri Settings → Server · External name e salva l'origine HTTPS pubblica, ad esempio `https://ai.example.org` oppure `https://ai.example.org:8443`. Ometti /web/. Il cambio è immediato per nuove richieste e link di condivisione. Un campo vuoto disabilita l'accesso esterno. Per modificare listener, proxy o certificati usa `/etc/sysconfig/stratotensor-studio` e riavvia il servizio. Durante un aggiornamento verifica anche l'eventuale .rpmnew.

**English** · Start through the SSH tunnel above. As admin open Settings → Server · External name. Save the public HTTPS origin, including any nondefault port, without /web/. New requests and share links use it immediately. Blank disables external access. Edit `/etc/sysconfig/stratotensor-studio` for listener, proxy or certificate changes and restart the service. Check for .rpmnew after upgrades.

### Reverse proxy · IPv4

Example for a separate proxy at 10.20.30.5 / Esempio con proxy separato all'indirizzo 10.20.30.5

```ini
STRATO_BIND=0.0.0.0
STRATO_PORT=8765
STRATO_TRUSTED_PROXIES=10.20.30.5
```

Per proxy locale imposta **sia** bind **sia** proxy a 127.0.0.1. Limita la porta al proxy anche nel firewall. Usa una rete privata protetta per il collegamento HTTP interno. Pubblica l'intera origine su un host dedicato. Il proxy deve preservare Host (porta inclusa) e Origin, sovrascrivere X-Forwarded-Proto e rimuovere le intestazioni alternative. Specifica solo IP sorgenti realmente fidati, mai una rete condivisa con client.

For a local proxy use 127.0.0.1 for both settings. Restrict the backend port to the proxy at the firewall. Use a protected private network for the HTTP hop. Publish the entire origin on a dedicated host. Preserve Host including any public port and Origin, overwrite X-Forwarded-Proto and strip competing headers. Trust only actual proxy source addresses, never shared client networks.

NGINX · HTTPS virtual host / virtual host HTTPS

```nginx
location / {
    proxy_pass http://10.20.30.10:8765;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header Forwarded "";
    proxy_set_header X-Forwarded-Host "";
    proxy_set_header X-Forwarded-Port "";
    proxy_buffering off;
    proxy_read_timeout 600s;
}
```

HAProxy · HTTPS frontend only / solo frontend HTTPS

```haproxy
backend studio
    mode http
    http-request del-header Forwarded
    http-request del-header X-Forwarded-Host
    http-request del-header X-Forwarded-Port
    http-request set-header X-Forwarded-Proto https
    timeout server 600s
    server studio1 10.20.30.10:8765 check
```

### Direct HTTPS / HTTPS diretto

Use instead of the proxy settings. Allow read access to the private key only for root and the service account. Use a matching certificate and specify the public port in the external name. / Usare in alternativa al proxy. Limita la lettura della chiave privata a root e all'utente del servizio. Usa un certificato corrispondente e indica la porta pubblica nel nome esterno.

```ini
STRATO_BIND=0.0.0.0
STRATO_ALLOWED_CLIENTS=192.168.10.0/24
STRATO_TLS_CERT=/etc/stratotensor-tls/fullchain.pem
STRATO_TLS_KEY=/etc/stratotensor-tls/key.pem
```

```bash
systemctl restart stratotensor-studio
systemctl status stratotensor-studio --no-pager
```

Recovery / Ripristino · Set `STRATO_EXTERNAL_URL=https://ai.example.org` to override and lock the GUI, or set it empty to deny remote access. Remove the variable to resume the saved setting. For local SSH recovery remove both TLS variables and set STRATO_BIND=127.0.0.1 before restart. / Imposta STRATO_EXTERNAL_URL per forzare l'indirizzo e bloccare il campo oppure lasciala vuota per negare l'accesso remoto. Rimuovi la variabile per riutilizzare il valore salvato. Per ripristinare il tunnel SSH locale rimuovi entrambe le variabili TLS e imposta STRATO_BIND=127.0.0.1 prima del riavvio.

## Modelli sul server / Server models

Dopo l’accesso si apre Overview. In Models → Server models verifica la licenza con Model card. Come amministratore usa Download to server, oppure Discover models → Files & downloads → Install on server per un GGUF pubblico compatibile fino a 1 GiB. Studio verifica SHA-256 e prova il file importato. Download to device salva il file nel browser. Per i modelli già caricati in Lemonade usa Refresh.

In Chat scegli Model, Device e, su CPU, da uno a tutti i thread disponibili al servizio. Per iniziare usa New chat. Un provider locale riceve anche cronologia, memoria, allegati ed estratti inclusi nel messaggio. Controlla la destinazione prima di confermare. Il provider restituisce il testo in un’unica risposta.

Benchmark this model copia le scelte in Benchmarks. Run benchmark genera fino a 32 token su una richiesta fissa. La velocità nativa include prefill e generazione. Per i provider include la chiamata API. Lemonade dichiara il dispositivo. Ripeti la misura a parità di modello e metodo. La pagina conserva dieci risultati fino al ricaricamento.

Studio Server mantiene SmolLM2-135M-Instruct Q4_K_M e un secondo worker su richiesta. Riserva memoria per entrambi. Solo gli amministratori importano GGUF via HTTPS. In /etc/sysconfig/stratotensor-studio imposta STRATO_BACKEND=auto per provare HIP e CUDA. Per modelli già caricati su NPU configura STRATO_LEMONADE_BASE=http://127.0.0.1:13305/v1 e riavvia stratotensor-studio. Usa solo provider fidati. Il benchmark verifica il dispositivo dichiarato prima e dopo la prova. I thread CPU rispettano affinità e quota cgroup v2. La chat compatibile Ollama usa il modello predefinito.

Overview opens after sign-in. Under Models → Server models, check the license on the Model card. As an administrator use Download to server, or Discover models → Files & downloads → Install on server for compatible public GGUF files up to 1 GiB. Studio checks SHA-256 and tests the imported file. Download to device saves a browser copy. Use Refresh for models already loaded in Lemonade.

In Chat choose Model, Device and, on CPU, one to all threads available to the service. Start with New chat. Local providers receive conversation history, memory, attachments and excerpts included in the prompt. Check the destination before confirming. The provider returns the text in one response.

Benchmark this model copies your choices to Benchmarks. Run benchmark generates up to 32 tokens on a fixed prompt. Native speed includes prefill and generation. Provider timing includes the API round trip. Lemonade reports the device. Repeat with the same model and method. The page retains ten results until reload.

Studio Server keeps SmolLM2-135M-Instruct Q4_K_M resident and one extra worker on demand. Allow memory for both. Only administrators can import GGUF files over HTTPS. In /etc/sysconfig/stratotensor-studio set STRATO_BACKEND=auto to test HIP and CUDA. For models already loaded on NPU set STRATO_LEMONADE_BASE=http://127.0.0.1:13305/v1 and restart stratotensor-studio. Use trusted providers only. Benchmarks check the reported device before and after generation. CPU threads respect affinity and cgroup v2 quotas. Ollama-compatible chat uses the default model.

## Dispositivi e provider locali / Devices and local providers · early.9

In /etc/sysconfig/stratotensor-studio abilita solo i servizi fidati che hai già installato nello stesso spazio di rete. I provider ricevono testo, cronologia ed eventuali dati personali inclusi nel prompt. Verifica anche le loro regole di inoltro e conservazione. Il pacchetto non installa i provider o i driver. Le porte seguenti sono esempi. Mantieni i provider su loopback anche se Studio usa un Ingress.

In /etc/sysconfig/stratotensor-studio enable only trusted providers already running in the same network namespace. They receive text, history and personal data included in the prompt. Check forwarding and retention policies. Install providers and drivers separately. Adjust these example ports and keep providers on loopback even behind an Ingress.

```ini
STRATO_BACKEND=auto
STRATO_LEMONADE_BASE=http://127.0.0.1:13305/v1
STRATO_OPENAI_BASE=http://127.0.0.1:11434/v1
```

```bash
systemctl restart stratotensor-studio
journalctl -u stratotensor-studio -n 50 --no-pager
```

- **CPU** — In Chat e Benchmarks seleziona Device → CPU. Il massimo è il numero di CPU logiche disponibili, limitato dall’affinità e dalla quota cgroup v2 arrotondata per eccesso. Ripeti la prova con meno thread per valutare la contesa.
- **HIP / CUDA** — Auto prova le GPU compatibili all’avvio. Se la CPU vince, le GPU che superano le verifiche restano selezionabili. La GPU esegue le proiezioni. Controlla il contatore GPU nel risultato. Il nome di un dispositivo rilevato da solo non indica esecuzione.
- **Lemonade** — Carica prima il modello sul dispositivo desiderato nel provider. Usa Models → Server models → Refresh e scegli lemonade/… → Benchmark. Il valore npu o gpu|npu proviene da /v1/health. Per cambiare dispositivo ricarica il modello in Lemonade e aggiorna Studio. Il controllo si basa sulla dichiarazione del provider.
- **OpenAI-compatible** — Studio usa /models e /chat/completions sulla base locale configurata. Richiede lo stesso ID modello nella risposta e i conteggi usage. Il dispositivo resta indeterminato. L’interruzione della chat può lasciare il provider occupato fino alla risposta.
- **Hugging Face** — Importa solo modelli fidati con licenza adatta. Sono ammessi fino a 16 file GGUF pubblici singoli da 1 GiB ciascuno, compatibili con il decoder e ChatML. Il digest LFS verifica l’integrità. I formati diversi richiedono un provider compatibile.

The CPU selector follows logical CPUs, affinity and rounded-up cgroup v2 quotas. With auto, all native GPUs passing startup checks remain selectable even when CPU wins. Native GPU runs report projection counts. Load a model on the desired device in Lemonade first, then refresh Server models. Lemonade device labels including hybrid modes come from /v1/health. Generic local OpenAI-compatible providers must return the requested model ID and usage counters. They have no verified device identity. A stopped provider request can remain busy until completion. Only import trusted, appropriately licensed weights. The limit is 16 public single-file ChatML GGUF imports up to 1 GiB each, subject to decoder compatibility and an LFS digest check. Other formats require a compatible provider.

### Prove ripetute / Repeated runs

Dalla radice dei sorgenti sul server, con Studio HTTP su loopback e un account locale, esegui lo [script](../docs/examples/benchmark-studio.py). Aggiungi --mfa se necessario. Sostituisci l’ID per provare un modello del provider. La prima misura di ogni configurazione viene scartata. Il JSON contiene i risultati successivi e la mediana. Confronta misure con la stessa definizione di tempo e lo stesso modello.

From a checkout on the server with loopback HTTP and a local account, run the following commands. Add --mfa when needed. Use a provider model ID from --list to test it. The script discards one warmup per profile and records individual runs and their median. Compare like timings and identical models.

```bash
python3 docs/examples/benchmark-studio.py --user admin --list
python3 docs/examples/benchmark-studio.py --user admin --model SmolLM2-135M-Instruct-Q4_K_M --repeat 3 > results.json
```
