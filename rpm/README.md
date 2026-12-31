# Studio Server · Rocky Linux 10 x86_64

[RC20 · Signed DNF update and benchmark command](../packaging/fieldkit/README.md) · [RC20 · Aggiornamento DNF firmato e comando di collaudo](../packaging/fieldkit/LEGGIMI.md)

[GitHub · server-packages-early](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early)

[Kubernetes HAProxy Ingress · processi, porte e IP fidati / processes, ports and trusted peers](../docs/kubernetes-haproxy.md) · [Endpoints](../docs/examples/haproxy-endpoints.yaml) · [EndpointSlice](../docs/examples/haproxy-endpointslice.yaml)

In Studio, open [localhost:8765](http://localhost:8765/) or the configured external origin. From early.6, GET and HEAD on `/` or `/web` redirect to `/web/` with HTTP 307. Use `/web/` directly on older builds. The status endpoint remains `/api/v1/status`.

In Studio apri [localhost:8765](http://localhost:8765/) o l'indirizzo esterno configurato. Da early.6, GET e HEAD su `/` o `/web` reindirizzano a `/web/` con HTTP 307. Nelle versioni precedenti apri direttamente `/web/`. Per lo stato usa `/api/v1/status`.

## Strix Halo LXC · Gestione modelli / Model management

[Diagnostica HIP, GID, render node, CPU + GPU + NPU](../docs/accelerators.md)

In Models → Server models un amministratore può eliminare una copia condivisa con Delete from server oppure scartare un trasferimento interrotto con Delete partial download. Le chat salvate restano disponibili. Il modello di avvio e i provider esterni sono protetti. Per Qwen3 4B Q4_K_M scegli il motore nel menu Device di Chat o Benchmarks.

In Models → Server models administrators can delete a local model for all users or discard an interrupted download. Saved chats remain available. Startup weights and remote providers are protected. For Qwen3 4B Q4_K_M select the CPU engine under Device in Chat or Benchmarks.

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
dnf upgrade --refresh stratotensor-release-early
dnf install stratotensor-studio-server
```

Se hai già installato la stessa versione da un RPM non firmato, dopo il backup esegui `dnf reinstall stratotensor-studio-server` per sostituirla con la copia firmata. Verifica prima che DNF proponga il repository stratotensor-early.

If you installed the same version from an unsigned RPM, back up first and use `dnf reinstall stratotensor-studio-server` to replace it with the signed build. Check that DNF selects stratotensor-early.

Aggiornamento dopo backup / Upgrade after backup

```bash
dnf upgrade --refresh stratotensor-release-early
dnf upgrade --refresh stratotensor-studio-server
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

## Memoria condivisa / Shared memory

In /etc/sysconfig/stratotensor-studio imposta STRATO_GPU_RESERVE_MIB per lasciare margine a MTA e Ollama (256 MiB predefiniti) e STRATO_GPU_MAX_MIB per il limite di ciascun nuovo worker GPU (zero o assente per il calcolo automatico su VRAM o memoria unificata, configurabile in Settings → Server · GPU memory nelle build con supporto MoE). Riavvia stratotensor-studio. In Models → Server models aggiorna l’elenco per vedere memoria e carico AMD. La riserva è un controllo prima del caricamento. Non sottrae memoria agli altri processi. Con Auto e HIP vincente, la chat sul modello iniziale può passare alla CPU fra due richieste in presenza di carico elevato. I benchmark rimangono sul dispositivo scelto.

The RPM checks render group membership and GPU device group IDs without granting new privileges. Set STRATO_GPU_RESERVE_MIB and STRATO_GPU_MAX_MIB in /etc/sysconfig/stratotensor-studio to control headroom and the per-worker ceiling, then restart the service. See [LXC configuration and memory accounting](../docs/accelerators.md) for shared render access, limits and automatic HIP routing.

## HIP · Radeon 8060S

Da early.21, con Auto e una GPU candidata, Studio prova più numeri di thread CPU sul modello iniziale. In **Benchmarks** seleziona CPU e il numero di thread, poi **Compare native CPU and GPU** per confrontare le mediane sullo stesso modello. **New chat with fastest profile** applica il profilo più rapido verificato. Il percorso ibrido sperimentale di Qwen3-4B-Q4_K_M rispetta il limite GPU e tiene le matrici eccedenti sulla CPU. In **Hardware** il carico della scheda riguarda tutti i processi. Un contatore assente non indica utilizzo nullo.

See [native comparisons, telemetry and Qwen placement](../docs/accelerators.md#studio-early21--strix-halo) for the English instructions and limits.

Su EL10 con GCC 14, un errore `target specific option mismatch` in `ggml_load8` durante la compilazione di hip_bench.cpp indica il conflitto tra FMA e le funzioni AVX2 senza FMA. Aggiorna Studio ad early.20 o successivo e riavvia il servizio. Il nuovo commit usa una cache separata. Il test RPM compila anche decode_model.cpp con l’utente del servizio. Verifica poi le proiezioni sulla GPU fisica.

On EL10 with GCC 14, `target specific option mismatch` in `ggml_load8` during hip_bench.cpp compilation indicates a mismatch between the FMA baseline and AVX2 functions built without FMA. Upgrade to early.20 or newer and restart Studio. Builds use a revision-specific cache. The RPM test also compiles decode_model.cpp as the service user. Check projection execution separately on the physical GPU.

```bash
grep '^ROCM_PATH=' /etc/sysconfig/stratotensor-studio
runuser -u stratostudio -- sh -c 'command -v g++; ls -l /opt/rocm*/bin/hipcc /usr/bin/hipcc'
dnf list --available rocm-hip-runtime-devel
dnf provides '*/bin/hipcc'
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
```

Con il valore predefinito Studio cerca prima /opt/rocm/bin/hipcc. Se manca cerca nelle installazioni versionate /opt/rocm-* e in /usr. Nel campo access.hip_sdk di --detect controlla checked, root ed error. Se trova più compilatori distinti imposta ROCM_PATH nella configurazione del servizio per scegliere la radice precisa. Ripeti --detect passando lo stesso valore con env. Per vedere i pacchetti disponibili esegui i comandi dentro il container. Se il repository AMD corrispondente è configurato, verifica la transazione proposta da dnf install rocm-hip-runtime-devel gcc-c++ prima di confermare. Evita modifiche al driver del nodo Proxmox o ai link globali condivisi con MTA e Ollama.

With the default setting Studio prefers /opt/rocm/bin/hipcc, then probes versioned /opt/rocm-* roots and /usr. Inspect checked, root and error under access.hip_sdk in --detect. If multiple distinct compilers exist, set ROCM_PATH in the service configuration to select one SDK root. Repeat --detect with the same value via env. Run package checks inside the container. With the matching AMD repository enabled, review the transaction proposed by dnf install rocm-hip-runtime-devel gcc-c++ before confirming. Leave Proxmox host drivers and global links used by MTA and Ollama alone.

Verifica gfx1151, kfd_rw e render_rw con l’utente del servizio. Solo per build locali, usa ROCM_PATH per la directory dell’SDK che contiene bin/hipcc. Se manca il compilatore, seleziona i pacchetti di sviluppo HIP della stessa versione del runtime. Su Proxmox assegna i dispositivi necessari a un gruppo dedicato con il GID del container, preservando l’accesso degli altri servizi. [Indicazioni LXC](../packaging/trial/LEGGIMI.md). Evita di aggiungere il servizio a gruppi di sistema estranei. Prova HIP sulla porta 8877 libera prima di impostare STRATO_BACKEND=auto o hip in /etc/sysconfig/stratotensor-studio. Riavvia con systemctl restart stratotensor-studio. Se necessario ripristina cpu.

Verify gfx1151, kfd_rw and render_rw as the service user. For local builds only, point ROCM_PATH to the SDK containing bin/hipcc. Use matching HIP development packages if the compiler is missing. Grant a dedicated device group access in the container, preserving other services’ access. Avoid unrelated system groups. Test HIP on unused port 8877 before changing STRATO_BACKEND to auto or hip in /etc/sysconfig/stratotensor-studio. Restart with systemctl restart stratotensor-studio. Revert to cpu if necessary.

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

## Qwen · Rocky 10 x86_64 · early.12

Come amministratore, apri **Models → Server models → Qwen model & size**, scegli **Quantization** e controlla i GB indicati. Verifica la licenza del modello nel repository collegato qui sotto. **Download to server** installa la variante per tutti gli utenti. Con i modelli grandi puoi chiudere il browser. Per riprendere dopo un’interruzione seleziona di nuovo la stessa variante. Usa **Refresh** per aggiornare lo stato. Tutti i file devono superare la verifica SHA-256 prima che appaiano **New chat** e **Benchmark**.

As administrator, open **Models → Server models → Qwen model & size**, choose **Quantization** and check the displayed GB estimate. Review the license in the linked repository. **Download to server** installs the variant for all users. Large downloads run in the background. Close the browser if needed. After an interruption reselect the same variant to resume. Use **Refresh** to check progress. Every file must pass SHA-256 verification before **New chat** and **Benchmark** become available.

| Model | Quantization | Approx. GB | Files |
| --- | --- | ---: | ---: |
| [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) | Q8_0 | 1.83 | 1 |
| [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) | Q4_K_M / Q8_0 | 2.50 / 4.28 | 1 |
| [Qwen3 8B](https://huggingface.co/Qwen/Qwen3-8B-GGUF) | Q4_K_M / Q8_0 | 5.03 / 8.71 | 1 |
| [Qwen3 14B](https://huggingface.co/Qwen/Qwen3-14B-GGUF) | Q4_K_M / Q8_0 | 9.0 / 15.7 | 1 |
| [Qwen3 32B](https://huggingface.co/Qwen/Qwen3-32B-GGUF) | Q4_K_M / Q8_0 | 19.8 / 34.8 | 1 |
| [Qwen4 35B-A3B](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF) | Q2_K / Q4_K_M / Q8_0 | 27.9 / 32.9 / 49.0 | 3 |

Le dimensioni sono stime del download. Riserva RAM per pesi, cache e sistema operativo. Per i modelli grandi il servizio controlla lo spazio prima del trasferimento, conserva le parti nella directory privata di stato e verifica i file prima del caricamento. La prima richiesta può essere lenta. Il limite di 1 GiB resta per l’importazione generica del decoder nativo. Il catalogo Qwen usa llama.cpp su CPU e supporta testo. Qwen4 è sperimentale. Restano da provare le tre varianti su un host con memoria sufficiente.

Sizes are approximate downloads. Allow RAM for weights, caches and the OS. For these models Studio checks free space, keeps resumable partial files in private service storage and checks all digests again before loading. Initial requests can be slow. The generic native decoder import retains its 1 GiB limit. Catalog Qwen uses llama.cpp on CPU for text. The three Qwen4 variants are experimental pending execution on a sufficiently large host. See [filenames and hashes](../tools/qwen_catalog.py).

### Confronto tra motori / Engine comparison

Per confrontare un provider già installato nello stesso spazio di rete, abilita solo le righe necessarie in /etc/sysconfig/stratotensor-studio e riavvia stratotensor-studio. Sono indirizzi di esempio per servizi fidati. Non esporre le porte sull’Ingress. La selezione di un modello esterno per la chat invia al provider anche il contesto della conversazione.

To compare a separately installed local provider in the same network namespace, enable the relevant lines in /etc/sysconfig/stratotensor-studio and restart stratotensor-studio. These are sample ports for trusted services. Keep the ports private. Using a provider for chat also sends conversation context to that service.

```ini
STRATO_OLLAMA_BASE=http://127.0.0.1:11434/v1
STRATO_LLAMACPP_BASE=http://127.0.0.1:8080/v1
STRATO_VLLM_BASE=http://127.0.0.1:8000/v1
```

1. Usa **Models → Server models → Refresh**. In **Benchmarks** scegli il modello di Studio, il dispositivo e i thread. In **Compare with another engine** indica il modello dello stesso tipo sul secondo servizio.
2. Verifica pesi, quantizzazione, template, contesto, numero di thread e dispositivo su entrambi i servizi. Scegli **Compare engines**. Ogni motore esegue un riscaldamento e tre prove alternate. La GUI mostra la mediana dei token/s. La velocità relativa è la prima mediana divisa per la seconda. Con durate non confrontabili o conteggi diversi il rapporto viene omesso.
3. Il motore incluso è già llama.cpp. Il confronto con un processo llama.cpp esterno misura due configurazioni dello stesso motore. I risultati non isolano la velocità dei kernel.

Run **Models → Server models → Refresh**. Under **Benchmarks** select the Studio model, device and thread count. Under **Compare with another engine** choose the corresponding model on the second service. Match weights, quantization, chat template, context, threads and device independently. Click **Compare engines** for one warmup and three alternating trials per engine. The GUI shows median output tokens/s and the first median divided by the second when both use API timing, all runs reach 32 tokens and prompt counts agree. Equal counts cannot establish identical weights or prompts. The bundled engine is itself llama.cpp. Comparing it to a standalone llama.cpp server measures serving configurations and includes API time.

Ollama uses /v1/models for discovery and /api/chat for generation. Standalone llama.cpp and vLLM use /v1/models and /v1/chat/completions. Configure the provider to return the same model ID and usage counters. The test asks Qwen providers to turn off thinking. Verify that your model and template accept that option. No third-party provider port is opened by Studio.

### Confronto riproducibile / Reproducible comparison

[Workflow](../.github/workflows/qwen-comparison.yml) · [Benchmark](../benchmarks/qwen/compare.py) · [Artifacts](https://github.com/desalvo/stratotensor/actions/workflows/qwen-comparison.yml)

La prova su Rocky 10 usa il GGUF di Qwen3 4B Q4_K_M per tutte e tre le configurazioni, su un solo host. Il file qwen.json contiene i conteggi e le durate di ogni prova. Nel JSON ratioToStudio indica la velocità del motore divisa per quella di Studio. Per confrontare i modelli più grandi usa la GUI sull’host con memoria adeguata.

The Rocky 10 trial uses the same Qwen3 4B Q4_K_M GGUF across three serving paths on one host. The qwen.json artifact records per-run counts and elapsed times. Its ratioToStudio field divides each engine's rate by the Studio rate. Use the GUI on an appropriately sized host for larger models.

### Qwen3 4B Q4_K_M · Rocky 10 x86_64 · early.12

[Run 50408499061](https://github.com/desalvo/stratotensor/actions/runs/50408499061) · [Raw results](https://github.com/desalvo/stratotensor/actions/runs/50408499061/artifacts/17275584142)

All runs used the same GGUF (SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`), a four-thread CPU setting, context 4096, one warmup, three rotating trials, 31 reported input tokens and 32 generated tokens per request. Elapsed time covers the local API after loading. The same text and token counts do not guarantee identical templates, generated sequences or cache behavior.

| Serving path | Trial 1 tok/s | Trial 2 tok/s | Trial 3 tok/s | Median tok/s | Relative to Studio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Studio with bundled llama.cpp b13414 | 7.165 | 7.081 | 7.042 | 7.081 | 1.000× |
| Standalone llama.cpp b13414 | 6.791 | 7.215 | 7.029 | 7.029 | 0.993× |
| Ollama v0.40.24 | 7.884 | 7.873 | 7.668 | 7.873 | 1.112× |

Le prove usano lo stesso GGUF e lo stesso host CPU con quattro thread. Per ogni motore è stato escluso un riscaldamento. Ogni richiesta ha riportato 31 token in ingresso e 32 generati. Le misure di Studio e llama.cpp si sovrappongono. La mediana di Ollama supera quella di Studio dell’11,2% in questa prova. Template e cache possono differire. Il confronto non consente di prevedere le prestazioni di Qwen4 o di un altro host.

vLLM was tested with an API fixture only. Its [GGUF support](https://docs.vllm.ai/en/stable/features/quantization/gguf/) requires a separate compatible plugin. Do not mix results obtained with different weights or quantizations in a same-file comparison.

## Qwen · Base models from early.11

L’RPM firmato stratotensor-studio-server installa automaticamente il motore CPU llama.cpp. Per i due modelli qui sotto lascia disattivate le variabili STRATO_OPENAI_BASE e STRATO_LEMONADE_BASE se non usi già provider esterni. Non servono chiavi API. Le richieste restano sul server. L’installazione dei pesi richiede HTTPS verso Hugging Face e i relativi server di distribuzione.

The signed stratotensor-studio-server RPM installs the llama.cpp CPU engine automatically. Leave STRATO_OPENAI_BASE and STRATO_LEMONADE_BASE unset unless using separate providers. These two models need no API keys. Prompts stay on the server. Downloading weights requires HTTPS access to Hugging Face and its distribution hosts.

| Models → Server models | Repository | File | SHA-256 |
| --- | --- | --- | --- |
| Qwen2.5-0.5B-Instruct-Q4_K_M | [Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) | qwen2.5-0.5b-instruct-q4_k_m.gguf | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Qwen3-0.6B-Q8_0 | [Qwen](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) | Qwen3-0.6B-Q8_0.gguf | `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` |

1. Accedi come amministratore. In **Models → Server models** controlla **Model card** e scegli **Download to server** nella riga Qwen. Usa il catalogo del server per selezionare il motore corretto. I pesi sono condivisi con gli utenti del servizio.
2. Scegli **New chat**, imposta **CPU threads** e invia il messaggio. Studio carica una copia verificata dei pesi al primo utilizzo. Qwen3 usa la modalità senza ragionamento esplicito. La risposta arriva in un solo blocco.
3. Scegli **Benchmark this model → Run benchmark**. Il risultato include la chiamata locale dopo l’avvio del motore. Confronta più prove sullo stesso modello. Cambiare modello o thread può richiedere un nuovo caricamento.

1. Sign in as administrator. Under **Models → Server models** check **Model card** and select **Download to server** on the Qwen row. Use this catalog to select the correct engine. The installed weights are shared across Studio users.
2. Choose **New chat**, set **CPU threads** and send a message. Studio loads a verified snapshot at first use. Qwen3 runs with reasoning disabled. The reply arrives in one block.
3. Choose **Benchmark this model → Run benchmark**. Timing includes the local API round trip after startup. Repeat with the same model. Changing model or thread count may reload the worker.

Per il download di entrambi considera circa 1,13 GB su disco, oltre alla copia temporanea del modello attivo, alla memoria per il motore e a SmolLM2. La copia temporanea usa la directory temporanea privata del servizio. Per controllare la versione installata e ripetere una misura dalla radice del progetto usa i comandi seguenti.

Allow about 1.13 GB on disk for both downloads, plus a temporary snapshot of the active model, runtime memory and SmolLM2. The snapshot uses the service's private temporary directory. Verify the installed version and repeat a run from a source checkout with the following commands.

```bash
rpm -q stratotensor-studio-server
rpm -q --provides stratotensor-studio-server | grep llama
rpm -V stratotensor-studio-server
python3 docs/examples/benchmark-studio.py --user admin --model Qwen3-0.6B-Q8_0 --repeat 3
```

### Engine provenance and scope

The [Rocky build](build-provider.sh) compiles [llama.cpp b13414](https://github.com/ggml-org/llama.cpp/tree/ce8635e3eeda898d63529232e5c8da116b92b875) from the exact Git revision in the [RPM workflow](../.github/workflows/studio-rpm.yml). Upstream MIT text and a vendor source archive preserving third-party notices ship under the RPM license directory. See `rpm -ql stratotensor-studio-server`. The two official Qwen cards identify Apache-2.0 weights. We download them only after an administrator chooses to install them. Any digest change requires a new review. The RPM contains no model weights.

The child process uses a private Unix socket, a single slot, 4096 tokens of context and CPU execution. Studio still limits input and output at the application layer. The private chat completions API is OpenAI-compatible. It neither contacts OpenAI nor publishes a new API port. The existing external /api/chat route keeps its default model. Optional standalone Lemonade, other providers, device drivers and NPU runtimes remain separate. The bundled engine is enabled for the curated entries above. The generic Hugging Face import continues to test the native decoder.

### Test EL10 / EL10 check

[Rocky Linux 10 · early.11](https://github.com/desalvo/stratotensor/actions/runs/50405222584) · 4 thread CPU, 32 token per modello, una misura per configurazione, tempi della chiamata locale con modello caricato. Questi risultati verificano il funzionamento sul runner CI. Ripeti il test sul tuo host per dimensionare il servizio.

The Rocky check used four CPU threads and generated 32 tokens per model, one local round trip after model startup. These are functional test results for the CI host. Repeat the test on the target server for capacity planning.

| Model | CPU threads | Output tokens | Tokens/s |
| --- | ---: | ---: | ---: |
| Qwen2.5-0.5B-Instruct-Q4_K_M | 4 | 32 | 35.32 |
| Qwen3-0.6B-Q8_0 | 4 | 32 | 29.51 |

## Modelli sul server / Server models

Per i modelli nativi scegli Model e Device. Il modello predefinito resta residente. Studio mantiene al massimo un altro worker per combinazione attiva di modello, dispositivo e thread. I download, i benchmark e le generazioni vengono eseguiti uno alla volta. Solo gli amministratori possono installare modelli sul server. L’importazione da Hugging Face richiede curl, accesso HTTPS e spazio temporaneo.

Select Model and Device for native models. Studio keeps the default model resident and caches at most one other worker for the active model, device and thread combination. Downloads, benchmarks and generations run serially. Only administrators can install models on the server. Hugging Face imports require curl, HTTPS access and temporary storage.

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

- **CPU** — In Chat options e Benchmarks seleziona Device → CPU. Il massimo è il numero di CPU logiche disponibili, limitato dall’affinità e dalla quota cgroup v2 arrotondata per eccesso. Ripeti la prova con meno thread per valutare la contesa.
- **HIP / CUDA** — Auto prova le GPU compatibili all’avvio. Se la CPU vince, le GPU che superano le verifiche restano selezionabili. La GPU esegue le proiezioni. Controlla il contatore GPU nel risultato. Il nome di un dispositivo rilevato da solo non indica esecuzione.
- **Lemonade** — Carica prima il modello sul dispositivo desiderato nel provider. Usa Models → Server models → Refresh e scegli lemonade/… → Benchmark. Il valore npu o gpu|npu proviene da /v1/health. Per cambiare dispositivo ricarica il modello in Lemonade e aggiorna Studio. Il controllo si basa sulla dichiarazione del provider.
- **OpenAI-compatible** — Studio usa /models e /chat/completions sulla base locale configurata. Richiede lo stesso ID modello nella risposta e i conteggi usage. Il dispositivo resta indeterminato. L’interruzione della chat può lasciare il provider occupato fino alla risposta.
- **Hugging Face** — Importa solo modelli fidati con licenza adatta. Sono ammessi fino a 16 file GGUF pubblici singoli da 1 GiB ciascuno, compatibili con il decoder e ChatML. Il digest LFS verifica l’integrità. I formati diversi richiedono un provider compatibile.

The CPU selector follows logical CPUs, affinity and rounded-up cgroup v2 quotas. With auto, all native GPUs passing startup checks remain selectable even when CPU wins. Native GPU runs report projection counts. Load a model on the desired device in Lemonade first, then refresh Server models. Lemonade device labels including hybrid modes come from /v1/health. Generic local OpenAI-compatible providers must return the requested model ID and usage counters. They have no verified device identity. A stopped provider request can remain busy until completion. Only import trusted, appropriately licensed weights. The limit is 16 public single-file ChatML GGUF imports up to 1 GiB each, subject to decoder compatibility and an LFS digest check. Other formats require a compatible provider.

### Chat · Risposte e allegati / Replies and attachments

In **Settings → Server · Chat replies** l’amministratore salva il massimo predefinito da 1 a 1.024 token (512 iniziali). Il valore rimane nello stato privato del server anche dopo il riavvio. Le chat aperte su **Server** lo rileggono al prossimo invio. La risposta in corso mantiene il limite precedente. Short, Standard, Long e Custom sostituiscono il valore per la scheda. Si tratta della lunghezza, non dello sforzo di ragionamento. Il modello può finire prima. Per la chat nativa di Studio i 2.048 token di contesto sono condivisi fra istruzioni, cronologia, estratti, domanda e risposta. Se il contesto è pieno usa New chat.

**Chat options** raccoglie dispositivo, thread, benchmark, memoria, RAG e bozze. In Chat premi Invio per inviare da tastiera o Maiusc+Invio per andare a capo. Usa Library per i file permanenti e Chat history & sandbox files per gli output temporanei.

In **Settings → Server · Chat replies** an administrator saves a default of 1 to 1,024 output tokens (initially 512). Studio keeps the value in private server state across restarts. Open chats using **Server** refresh it before the next send. Active generations keep their original budget. Short, Standard, Long and Custom override it in the tab. The limit controls length. Reasoning effort is model specific. Native Studio chat shares 2,048 context tokens across instructions, history, excerpts, question and reply. Choose New chat when full.

**Chat options** contains device, threads, benchmarks, memory, RAG and drafts. In Chat use Enter to send on desktop and Shift+Enter for a line break. Library opens saved files and Chat history & sandbox files opens temporary outputs.

In /etc/sysconfig/stratotensor-studio indica solo ID completi di modelli verificati sul provider locale configurato. Per le sole modifiche a questo file riavvia stratotensor-studio. Esempio / List exact verified model IDs on a configured local provider in /etc/sysconfig/stratotensor-studio. Restart stratotensor-studio after editing that file. Example

```ini
STRATO_VISION_MODELS=ollama/llava:latest,openai/vision-local
STRATO_AUDIO_MODELS=openai/audio-local
```

Con **+** invia un file PNG, JPEG, WebP, WAV o MP3 fino a 3 MiB per turno. Ollama accetta solo immagini in questa integrazione. Gli altri provider devono supportare image_url o input_audio su /chat/completions. I decoder nativi sono testuali. I dati binari non sono salvati nella cronologia di Studio. Il provider riceve il file dopo conferma. Se usi un proxy ammetti richieste JSON fino a 6 MiB per lo stream.

Use **+** for one PNG, JPEG, WebP, WAV or MP3 up to 3 MiB per turn. The Ollama adapter handles images only. Other providers must support image_url or input_audio on /chat/completions. Native decoders accept text only. Studio excludes binary data from history. The provider receives the file after confirmation. Allow up to 6 MiB of JSON on the stream route at your reverse proxy.

### Prove ripetute / Repeated runs

Dalla radice dei sorgenti sul server, con Studio HTTP su loopback e un account locale, esegui lo [script](../docs/examples/benchmark-studio.py). Aggiungi --mfa se necessario. Sostituisci l’ID per provare un modello del provider. La prima misura di ogni configurazione viene scartata. Il JSON contiene i risultati successivi e la mediana. Confronta misure con la stessa definizione di tempo e lo stesso modello.

From a checkout on the server with loopback HTTP and a local account, run the following commands. Add --mfa when needed. Use a provider model ID from --list to test it. The script discards one warmup per profile and records individual runs and their median. Compare like timings and identical models.

```bash
python3 docs/examples/benchmark-studio.py --user admin --list
python3 docs/examples/benchmark-studio.py --user admin --model SmolLM2-135M-Instruct-Q4_K_M --repeat 3 > results.json
```

## Chat web

In managed Studio, ask a question in Chat. Local Italian and English rules recognize requests for current information, searches, public URLs and repository references. Try “What is the latest stable Python version?” or “Ultima release del repo owner/name”. Expand **Web sources** to inspect the fetched pages behind [Web 1] and the other labels. The excerpts can be wrong or stale. A warning indicates when no web evidence was supplied. Say “without web” to keep a turn local.

### Embedded SearXNG

On an existing Early installation, back up Studio and wait for active jobs to finish. Upgrade the repository configuration in its own transaction so the next DNF invocation sees the plugin. Check for `.rpmnew` if you edited the configuration. The upgrade glob updates only installed plugins.

IT · Su un sistema Early già configurato, salvare i dati di Studio e attendere la fine dei lavori. Aggiornare prima la configurazione del repository in una transazione separata. In caso di modifiche locali verificare il file `.rpmnew` e integrare `includepkgs`. Il comando di aggiornamento agisce solo sui plugin già installati.

```sh
dnf upgrade --refresh stratotensor-release-early
dnf upgrade --refresh stratotensor-studio-server 'stratotensor-plugin-*'
dnf install --refresh stratotensor-plugin-searxng
systemctl restart stratotensor-studio
```

Install the optional `stratotensor-plugin-searxng` RPM with a Studio build that includes Internal SearXNG. Early.82 lacks this control. The RPM carries the engine, Python dependencies, source archive and dependency report. It starts a worker for one request on a private socket pair. No daemon, container, endpoint URL or API key is needed. A supported system Python and CA certificates are required.

In Plugin Manager → Web search choose **Check local plugin**. This checks startup without sending a query. Select **Internal SearXNG**, check Google and/or Bing, choose priority and save. Entering internal mode clears other provider checkboxes. Review them before saving. Google and Bing still receive the terms and the server IP. Studio fetches matching public pages directly under the existing domain rules. Explicit URLs and configured sites remain separate. Use the existing “without web” option for sensitive questions. No verification challenge is bypassed. A rate limit, access denial or provider outage can leave a turn without web evidence.

From the Studio application directory with an administrator session in `STRATO_SESSION`, run `node apps/control/cli.mjs searxng status`. Replace `status` with `google`, `bing`, `google-bing` or `bing-google` to enable automatic search with exactly that provider order. This replaces the previous search engine order and turns off weather. `off` disables automatic search and clears the internal selection. Disable the plugin before removing its RPM. The previous external endpoint is cleared when internal mode is saved.

IT · Installare il solo RPM aggiuntivo `stratotensor-plugin-searxng` con una versione compatibile di Studio. Il pacchetto incorpora motore, dipendenze Python e sorgenti. In Plugin Manager → Web search premere **Check local plugin**, selezionare **Internal SearXNG**, attivare Google o Bing o entrambi, ordinare e salvare. Il controllo verifica l’avvio senza query. Ogni richiesta avvia un processo temporaneo su un socket privato. Non servono container, servizi da configurare o chiavi API. I motori selezionati ricevono termini e IP del server. Le pagine vengono lette direttamente. Per evitare altri fornitori lasciare disattivate le rispettive caselle. Il salvataggio cancella l’endpoint esterno. Usare «senza web» per escludere la ricerca nel turno corrente. Con `searxng off` si disattiva la ricerca automatica prima della rimozione dell’RPM.

**Troubleshooting a denial.** “Ready” confirms local startup only. Save the internal engines you want to use. As administrator, press **Test Google** or **Test Bing**. Each click sends the fixed terms “Rocky Linux” only to the named, saved engine and checks the links allowed by your policy. It never loads a result page. With only Google and Open-Meteo selected there is no second engine for general searches. Enable Bing after Google and save to allow that fallback. Both providers can deny requests.

**Accesso negato.** “Ready” verifica soltanto l’avvio locale. Salvare i motori interni scelti. Come amministratore premere **Test Google** o **Test Bing**. Ogni pulsante invia “Rocky Linux” soltanto al motore indicato e già salvato, poi controlla i collegamenti ammessi senza aprirli. Open-Meteo gestisce il meteo. Per le ricerche generiche abilitare anche Bing dopo Google e salvare. Entrambi possono rifiutare le richieste.

### Search order and ambiguous results

In **Plugin Manager → Web search**, check the sources you want, drag their handles or use the arrows and save. Disabled rows retain their positions. Studio opens supplied public links separately and can check starting pages first. For general questions it tries eligible sources in order, within the lookup deadline. It stops on readable matches or a request for clarification. An HTTP failure, no links or unreadable results let the next enabled provider try. The automatic rule set can miss queries or filter too much. Say “without web” to keep a turn local.

- DuckDuckGo HTML is best effort. A 202 response supplies no usable evidence.
- With the internal plugin off, Google and Bing each require a trusted public HTTPS SearXNG endpoint with JSON and that engine enabled. Studio requests the selected engine with the `engines` parameter. The separate SearXNG row uses the instance defaults, which can include additional engines. Disable that row for a strict upstream selection.
- Brave Search uses the direct API. Supply a key separately on the server in `/etc/stratotensor-brave.key`, owned by root, group stratostudio, mode 0640. The worker sends it in a header only to the fixed API destination. A subscription may incur charges.
- Wikipedia searches the Italian or English edition. Open-Meteo runs only for recognized daily forecasts with an explicit place. It uses GeoNames and the [non-commercial public service](https://open-meteo.com/en/terms) with attribution. Disable it for other uses. The default configuration enables Open-Meteo and DuckDuckGo. Earlier SearXNG-only and Off configurations keep their previous destinations.

To restrict egress use the domain filters. Include the relevant search hosts and result domains. Blocks take precedence. An enabled engine can receive up to 16 terms or 160 characters from this question. Weather lookup uses the place name and public forecast coordinates. Avoid sensitive data. History, memory, attachments and RAG passages stay out of web queries. Supported reads use public IPv4 and standard ports. The domain rules still apply to search destinations, links and redirects. A search endpoint cannot redirect a query.

Studio checks up to five links per engine. It shows readable matches, including alternatives beyond the three excerpts sent to the model. Separate interpretations should be listed or clarified. If multiple forecast points match, choose one in Chat or edit the question. Studio rechecks the choice with the current source policy before fetching the forecast. This feature is independent of RAG ingestion and the Ollama-compatible API.

### Ordine delle fonti e risultati ambigui

In **Plugin Manager → Web search** attivare le fonti, trascinare le maniglie o usare le frecce e salvare. Le fonti disattivate mantengono la posizione. Studio apre separatamente i link espliciti e può dare precedenza alle pagine iniziali configurate. Per le ricerche generali prova in ordine le fonti pertinenti entro il tempo disponibile. Se una fonte fallisce o non offre pagine leggibili, passa alla successiva. Si ferma quando trova riscontri o deve chiarire una scelta. Scrivere «senza web» per tenere una domanda sul server.

DuckDuckGo HTML può restituire HTTP 202. Con il plugin interno disattivato Google e Bing richiedono un endpoint SearXNG HTTPS pubblico fidato con JSON e i rispettivi motori attivi. La voce SearXNG usa i motori predefiniti dell’istanza, anche ulteriori rispetto a quelli scelti. Disattivarla per selezionare solo i singoli motori. Brave usa la chiave del server in `/etc/stratotensor-brave.key`, di proprietà root, gruppo stratostudio, modalità 0640. Il servizio può comportare costi. Wikipedia usa l’edizione italiana o inglese. Open-Meteo usa GeoNames e le [API pubbliche per uso non commerciale](https://open-meteo.com/en/terms) per le previsioni giornaliere con località esplicita. Per altri usi disattivarlo. La configurazione predefinita abilita Open-Meteo e DuckDuckGo. Le precedenti configurazioni SearXNG e Off conservano le destinazioni scelte.

Ogni motore consultato può ricevere fino a 16 termini o 160 caratteri della domanda corrente. Per il meteo si usano il luogo e le coordinate pubbliche del punto di previsione. I filtri dei domini si applicano ai servizi e ai risultati. I divieti prevalgono. Cronologia, memoria, allegati ed estratti RAG sono esclusi. Evitare dati sensibili. Studio controlla fino a cinque collegamenti per motore e mostra le alternative leggibili, distinguendo gli estratti forniti al modello, al massimo tre. In presenza di più interpretazioni il modello riceve istruzioni per elencarle o chiedere un chiarimento. Per località omonime si sceglie in chat oppure si modifica la domanda. Studio verifica di nuovo la scelta prima di richiedere la previsione.

## GPU plugins · EL10 x86_64

**Before installing plugins** run `dnf upgrade --refresh stratotensor-release-early` in a separate transaction. The original signed bootstrap has a pinned digest. Version 1-2 allows all seven plugins. Version 1-3 or newer also allows the required Lemonade daemon. Version 1-4 adds the optional SearXNG plugin. If you customized the repo file, review the .rpmnew file and merge the includepkgs entry.

**Prima di installare i plugin** eseguire `dnf upgrade --refresh stratotensor-release-early` in una transazione separata. Il pacchetto di configurazione iniziale conserva il digest originale. La versione 1-2 abilita i sette plugin. Dalla 1-3 è visibile anche il demone Lemonade richiesto. La 1-4 aggiunge il plugin SearXNG opzionale. In caso di configurazione personalizzata confrontare il file .rpmnew e integrare la riga includepkgs.

EL10 x86_64 utilizza plugin GPU distinti per il motore nativo e llama.cpp. Scegliere hip per AMD gfx1151 o gfx1103 e cuda per NVIDIA con capacità di calcolo 8.6, 8.9 o 12.0. DNF risolve le dipendenze runtime dai repository del produttore abilitati. Driver e accesso ai dispositivi rimangono a carico del sistema ospitante. Aggiornare Server models per rileggere i manifest installati. In modalità Auto i nuovi processi nativi devono superare i controlli su proiezioni e token. Riavviare il servizio dopo un aggiornamento o per sostituire il processo residente iniziale. La versione portabile GB10 resta separata.

EL10 x86_64 uses separate native and llama.cpp GPU plugins. Choose hip for AMD gfx1151 or gfx1103 and cuda for NVIDIA compute capabilities 8.6, 8.9 or 12.0. DNF resolves runtime dependencies from enabled vendor repositories. The host supplies the driver and device access. Refresh Server models to rescan installed manifests. In Auto mode new native workers must pass projection and token checks. Restart the service after an upgrade or to replace a resident startup worker. The portable GB10 build remains separate.

Each plugin declares the matching Studio server release. Install each engine independently. The examples below install all three GPU paths for one vendor. Choose the commands for the hardware in use. CPU-only installations can use the server package alone. Upgrades from early.31 or earlier require explicit plugin installation to retain GPU support. Use the explicit commands to ensure the plugins are installed.

### AMD · ROCm 7.2

```bash
dnf install --refresh stratotensor-studio-server stratotensor-plugin-ggml-hip stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip
systemctl restart stratotensor-studio
```

### NVIDIA · CUDA 13.1

```bash
dnf install --refresh stratotensor-studio-server stratotensor-plugin-ggml-cuda stratotensor-plugin-native-cuda stratotensor-plugin-llamacpp-cuda
systemctl restart stratotensor-studio
```

The service reads protocol 1 manifests under /usr/libexec/stratotensor-studio/plugins and starts isolated executable workers. llama.cpp uses a private socket for benchmarks and chat. CUDA llama.cpp includes compute 8.6 PTX for newer supported targets. The native CUDA worker has separate binaries per listed architecture. Hardware qualification and timing remain device-specific.

## llama.cpp HIP diagnostics

Prima di caricare un GGUF, Studio chiede al binario llama.cpp HIP installato di elencare i dispositivi con la stessa visibilità del benchmark. Sono richiesti una sola GPU visibile, tutti i layer trasferiti e un buffer del modello su quella GPU. Il risultato distingue problemi di runtime e BLAS, accesso al dispositivo, limiti di memoria, verifica del modello, caricamento e avvio. Il browser riceve solo messaggi predefiniti. Il plugin llama.cpp richiede BLAS.

Before loading a GGUF, Studio asks the installed llama.cpp HIP executable to enumerate devices under the same visibility mask as the benchmark. A single visible GPU, full layer offload and a positive model buffer on that GPU are required. The result area distinguishes runtime and BLAS failures, device access, memory limits, model verification, placement and startup. The browser receives fixed diagnostics only. The matching llama.cpp plugin requires BLAS.

Runtime libraries for the EL10 build include libamdhip64.so.7, libhipblas.so.3, librocblas.so.5 and libhipblaslt.so.1. Use a matching ROCm installation. The installed binary smoke test explicitly disables offload on the CPU-only runner. GPU placement remains mandatory in the HIP benchmark.

## GPU chat and NPU adapters

For supported SmolLM2 and Qwen weights, Chat and Benchmarks can reuse the same private llama.cpp b13414 GPU worker. Select llama.cpp HIP or CUDA for full layer offload. Select the experimental native worker for StratoTensor projections. Auto measures native workers only. On gfx1151, the native path can write inputs directly into a coherent mapped workspace up to 16 MiB. STRATO_HIP_MAPPED_INPUT=0 restores explicit transfers independently of output mapping. Fused FP64 accumulation retains the exact product of finite FP32 operands. Device timing and parity still require physical tests.

Per i modelli SmolLM2 e Qwen supportati, Chat e Benchmarks possono riutilizzare lo stesso processo GPU privato di llama.cpp b13414. Selezionare llama.cpp HIP o CUDA per trasferire tutti i layer oppure il motore nativo sperimentale per le proiezioni di StratoTensor. Auto misura solo i processi nativi. Su gfx1151 il motore nativo può scrivere direttamente gli ingressi nella memoria mappata coerente fino a 16 MiB. STRATO_HIP_MAPPED_INPUT=0 ripristina le copie esplicite indipendentemente dalle uscite. L’accumulo FP64 con operazione fusa conserva il prodotto esatto degli operandi FP32 finiti. Tempi ed equivalenza sul dispositivo richiedono ancora prove fisiche.

The EL10 integrated package is designed to install stratotensor-lemonade-server (Lemonade 2026.51.5, daemon and CLI) automatically with stratotensor-plugin-npu-lemonade. After the signed Early DNF build is published, upgrade stratotensor-release-early before installing the plugin. On initial installation lemond starts under its dedicated account on IPv4 loopback port 13305 without broadcasting. Restart Studio to read its packaged default endpoint; an explicit STRATO_LEMONADE_BASE in /etc/sysconfig/stratotensor-studio overrides it (empty disables the adapter). Load a supported model in Lemonade and refresh Server models. The adapter checks reported placement before and after each request; detecting an NPU alone does not prove execution. Backend engines, host drivers, firmware and model weights still require separate provisioning. Physical XDNA qualification is pending.

Il pacchetto integrato EL10 prevede l’installazione automatica di stratotensor-lemonade-server (Lemonade 2026.51.5, demone e CLI) con stratotensor-plugin-npu-lemonade. Dopo la pubblicazione firmata Early DNF, aggiornare stratotensor-release-early prima di installare il plugin. Alla prima installazione lemond viene avviato con un account dedicato, sulla sola loopback IPv4 alla porta 13305, senza broadcast. Riavviare Studio per leggere l’indirizzo predefinito; STRATO_LEMONADE_BASE in /etc/sysconfig/stratotensor-studio può sovrascriverlo (valore vuoto per disabilitare). Caricare un modello supportato in Lemonade e aggiornare Server models. L’adattatore controlla il dispositivo dichiarato prima e dopo ogni richiesta; il rilevamento della NPU non dimostra l’esecuzione. Motori backend, driver, firmware e pesi restano da predisporre separatamente. La qualifica fisica XDNA è ancora aperta.

```bash
dnf upgrade --refresh stratotensor-release-early
dnf install --refresh --best stratotensor-plugin-npu-lemonade
systemctl status lemond
systemctl restart stratotensor-studio
rpm -q stratotensor-lemonade-server stratotensor-plugin-npu-lemonade
```

### Models → Lemonade · Manage AMD NPU

In the MoE early build an administrator can inspect the local daemon, install or update FastFlowLM if the daemon reports it as supported and installable, then download, load or unload eligible catalog chat models. Review rights and the configured source before confirming. Backend and weight downloads run as the Lemonade service user. The server rechecks model identity and placement, refuses to count CPU-only placement as an NPU load, and permits one maintenance task at a time. Return to this panel to check an ongoing operation. Check `journalctl -u lemond` if it fails. Model loading can evict other workloads. Check the driver and firmware on the host and verify that the lemonade user can read and write /dev/accel/accel0 inside the container. Driver installation is outside the RPM. Linux FLM targets XDNA2. See [Lemonade on Linux](https://lemonade-server.ai/flm_npu_linux.html). A Qwen4 GGUF uses the llama.cpp CPU or GPU profile. NPU eligibility depends on the local backend and model format.

Nella build early con MoE, l’amministratore può interrogare il demone locale, installare o aggiornare FastFlowLM se Lemonade lo consente e gestire i modelli di chat idonei. Verificare sorgente e licenza prima di confermare. Un caricamento può sostituire altri modelli. Il server ricontrolla identità e dispositivo. Accetta la NPU o la modalità ibrida e permette una sola operazione di gestione alla volta. Tornare al pannello per verificarne lo stato. In caso di errore controllare `journalctl -u lemond`, driver e firmware sull’host e i permessi di lettura e scrittura dell’utente lemonade su /dev/accel/accel0 nel container. Su Linux FLM richiede XDNA2. Il profilo GGUF di Qwen4 usa llama.cpp su CPU o GPU. Per la NPU serve un modello compatibile con il backend locale.

### NPU restart / Riavvio NPU

The NPU plugin installs `lemond.service.d/50-stratotensor-resume.conf`. A clean daemon stop remembers one ready local NPU model. The next start consumes that record once. Unload before stopping to keep the NPU free. See [restart checks and opt-out](../docs/accelerators.md#resume-a-loaded-npu-model--ripristino-del-modello-npu).

Con il plugin installato, un arresto ordinato di lemond salva il modello NPU attivo e il successivo avvio prova a ricaricarlo dal disco. Usare **Unload** prima di spegnere per lasciare la NPU libera. Nessuna modifica aggiuntiva alla configurazione Proxmox.

### Controllo NPU su Rocky / Rocky NPU check

Dopo il caricamento usare **Test inference**. Vengono inviati solo messaggi di prova. Il risultato riporta il dispositivo dichiarato dal demone. Per un controllo indipendente fermare le altre richieste, sostituire MODEL_ID con l'identificativo esatto del modello caricato, senza il prefisso `lemonade/`, ed eseguire sul server con il demone locale predefinito.

After loading a model, use **Test inference** to check generation and the reported device. Only the fixed probe prompt is sent. For an independent check, isolate the workload and replace MODEL_ID with the loaded identifier without the `lemonade/` prefix. Run on the server with the default local daemon.

```bash
systemctl is-active lemond stratotensor-studio
sudo -u lemonade python3 -IB /usr/libexec/stratotensor-studio/plugins/npu-lemonade/worker.py --check-npu MODEL_ID
```

Dopo un riscaldamento la CLI misura tre generazioni. Il codice 0 indica che il tempo DRM della NPU aumenta in ogni prova, 1 indica un errore di inferenza o un cambio di dispositivo, 2 indica dati inconcludenti. Controllare cgroup v2, percorso system.slice/lemond.service e accesso a fdinfo. I contatori sono cumulativi per servizio. Da soli non dimostrano che ogni operazione sia eseguita sulla NPU.

After warmup, exit 0 requires positive NPU engine time in all three trials. Exit 1 indicates failed generation or changed placement. Exit 2 means inconclusive evidence. Check cgroup v2, system.slice/lemond.service and fdinfo visibility. Counters cover the service. Parallel requests can distort them and CPU or GPU participation is possible.

## StratoTensor ggml

The direct strato-ggml worker uses one GPU, 512-token prompt tiles and a 4096-token context. Its HIP and CUDA kernels reduce scores in two stages and return one token ID with first-index tie breaking. STRATO_GGML_GREEDY=verify checks each choice against the CPU. Set it to 0 for host sampling. A longer prompt can reuse matching KV entries from the same authenticated session and chat for five minutes. Benchmarks always start without a prefix. Compare installed engines ranks the median of three warm calls only when text, finish reason and token counts match. The llama.cpp reference server remains unchanged.

Il processo strato-ggml usa una GPU, blocchi di 512 token e un contesto di 4096 token. I kernel HIP e CUDA selezionano il massimo in due fasi e restituiscono un solo ID. A parità prevale il primo indice. STRATO_GGML_GREEDY=verify confronta ogni scelta con la CPU. Con 0 seleziona la CPU. Un prompt più lungo può riutilizzare la cache KV per cinque minuti nella stessa sessione autenticata e nella stessa chat. I benchmark escludono il riuso. Compare installed engines confronta la mediana di tre chiamate a caldo solo se testo, motivo di arresto e conteggi coincidono. Il server llama.cpp di riferimento resta invariato.

[Direct ggml tests and settings · Misure e configurazione](../docs/benchmarks-gfx1151.md)

### Strix Halo · native HIP

With matching server and native HIP packages and Qwen3-4B-Q4_K_M installed locally, run the [offline comparison](../docs/benchmarks-gfx1151.md#offline-qwen3-comparison-on-el10) on an idle host. The diagnostics run as the service account and never require a Studio password.

Con server e plugin HIP nativo della stessa versione e Qwen3-4B-Q4_K_M già installato, avviare il confronto a macchina libera. Non servono password di Studio o una VM. Conservare il JSON anche in caso di esito parziale.

```bash
sudo -u stratostudio /usr/bin/stratotensor-studio --hip-check long > hip-field.json
```

### Qwen4 chat on Strix Halo

With `STRATO_BACKEND=auto`, new Studio chats can preselect ggml HIP on gfx1151:0 for Qwen4-35B-A3B-Q4_K_M with eight CPU threads and 512-token scalar greedy selection. The full model must fit within the available memory and configured limits. Manual choices and the packaged CPU startup default are preserved. See the [paired measurements and offline commands](../docs/benchmarks-gfx1151.md#early62-physical-checkpoint-control).

Con `STRATO_BACKEND=auto`, nelle nuove chat Studio può preselezionare ggml HIP su gfx1151:0 per Qwen4-35B-A3B-Q4_K_M con otto thread e blocchi da 512 token. Il modello deve rientrare nella memoria disponibile e nei limiti configurati. La scelta manuale e l’avvio iniziale su CPU restano invariati.

### XDNA2 on EL10

The NPU plugin now requires the matching or newer Lemonade RPM so that a Studio update also picks up the 4 GiB lemond memory lock setting. Review [the LXC setup and service limits](../docs/accelerators.md#fastflowlm-1015-in-proxmox-lxc) before upgrading on a shared host. After the signed build reaches Early, upgrade the server and installed plugins together during an idle window. Check the daemon's effective limit before loading a small model.

Il plugin NPU richiede il pacchetto Lemonade della stessa build o più recente. Questo consente di aggiornare anche il limite di memoria bloccabile di lemond. Verificare [i limiti di servizio e del CT](../docs/accelerators.md#fastflowlm-1015-in-proxmox-lxc) e attendere la pubblicazione firmata sul canale Early. Eseguire l’aggiornamento a servizio libero.

[Persistent Proxmox setup](../docs/manuals/en/admin-guide.md#persistent-xdna2-in-a-proxmox-container) · [Configurazione persistente Proxmox](../docs/manuals/it/admin-guide.md#xdna2-in-un-ct-proxmox-persistente)

After Unload, administrators can use Delete from disk on local FLM chat models. The daemon removes its own files. Studio checks the catalog again and reports an unconfirmed outcome if the downloaded flag does not change.

Dopo Unload l’amministratore può usare Delete from disk sui modelli chat FLM locali. Il demone gestisce i propri file. Studio ricontrolla il catalogo e segnala se la cancellazione non è confermata.

### Independent GPU and NPU chats / Chat indipendenti su GPU e NPU

For throughput on Strix Halo, set `STRATO_PAIRED_CHAT=1` in `/etc/sysconfig/stratotensor-studio` and restart `stratotensor-studio` when idle. Leave it unset or use `0` and restart to restore single-request admission. This setting does not install plugins or change model selection. See [policy and measured trade-offs](../docs/accelerators.md#parallel-chat).

Per privilegiare il numero di richieste completate su Strix Halo, aggiungere `STRATO_PAIRED_CHAT=1` in `/etc/sysconfig/stratotensor-studio`. Riavviare `stratotensor-studio` a servizio libero. Per tornare alla modalità seriale, togliere la variabile o impostarla a `0` e riavviare. L’opzione conserva i modelli selezionati. Vedere [criteri e misure](../docs/accelerators.md#parallel-chat).

1. In Models → Manage AMD NPU, load `qwen3-0.6b-FLM` with the Lemonade plugin. Verify `lemonade:npu`. / Caricare il modello FLM dal plugin Lemonade e controllare il dispositivo indicato.
2. Send a text turn with `Qwen3-4B-Q4_K_M` or `Qwen4-35B-A3B-Q4_K_M`, `ggml:hip:gfx1151:0` and eight threads. Refresh Models and check **Parallel GPU + NPU chat**. / Inviare un messaggio di testo con uno dei due modelli, il dispositivo indicato e otto thread. Aggiornare Models e verificare lo stato.
3. In two separate Studio chats, start a long GPU response and send an FLM prompt before it finishes. Check that both start, stop one and verify that the other finishes. Use test prompts because normal chat storage applies. / In due chat Studio distinte avviare una risposta lunga sulla GPU e inviare un messaggio a FLM prima che finisca. Verificare che entrambe partano e che interrompendone una l’altra termini regolarmente. Usare messaggi di prova perché le chat vengono salvate.

### Verified same-answer experiment / Verifica della stessa risposta

Use the [single-answer instructions](../docs/accelerators.md#verified-flm-draft) for the opt-in Chat profile and the [field trial](../docs/benchmarks-gfx1151.md#same-answer-draft-trial) for GPU-only versus FLM-assisted times. Upgrade the server and ggml HIP plugin together. An older worker cannot read the proposal frame.

Per la [chat con una risposta verificata](../docs/accelerators.md#bozza-flm-verificata) aggiornare insieme server e plugin ggml HIP. Il motore precedente non legge le proposte. La [prova sul CT](../docs/benchmarks-gfx1151.md#same-answer-draft-trial) usa solo richieste pubbliche con --bench.
