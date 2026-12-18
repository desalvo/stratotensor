# Studio Server · Rocky Linux 10 x86_64

[GitHub · server-packages-early](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early)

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
