# Distribution and update channels

## Integrated Rocky Linux 10 Studio Server

[Early RPM assets](https://github.com/desalvo/stratotensor/releases/tag/server-packages-early) are published with SHA-256 after install and application checks. See [Studio Server installation](../rpm/README.md). Standalone Studio release assets remain unsigned build inputs. The [signed DNF channel](../rpm/README.md) serves individually signed copies, a signed configuration RPM and signed metadata. The Early DNF workflow consumes verified main Studio builds and keeps the three most recent published builds. GitHub Pages deploys the latest successful snapshot alongside both language editions. The legacy component preview below uses a different service and package layout.

## DNF release retention

Early keeps the latest three published builds. Stable staging keeps ten. Each build counts once across architectures, Studio, plugins, Lemonade and the matching kit. Gaps in CI numbers use no slots. Keep every configuration RPM and the pinned bootstrap. The reader can still restore older snapshots with up to ten builds. A DNF push marked `[feed-only]` restores the verified JSON archive without collecting any new Studio artifacts.

Rotate the staging copy before indexing. Verify the signed upgrade and rollback between the oldest and newest builds on Rocky 10. The full Pages archive including manuals must fit in 1,000,000,000 bytes. After public installation, recheck both signatures, the exact index, all three complete builds and the configuration packages before retiring superseded archives, obsolete RPM inputs and temporary signing transfers. Preserve the seed inputs for 2, 3 and 34, test evidence and the active objects.

Early conserva le ultime tre build pubblicate. La preparazione di Stable mantiene il limite di dieci. Ogni build comprende Studio, plugin, Lemonade e kit corrispondente. I numeri mancanti non occupano posti. Restano disponibili il bootstrap e tutti gli RPM di configurazione. Con `[feed-only]` la procedura rilegge l’archivio verificato senza recuperare nuove build.

La rotazione precede la firma dei metadati. Rocky 10 verifica aggiornamento e ripristino tra gli estremi disponibili. Il controllo di 1 GB include i manuali. Prima di rimuovere i file superati si verificano l’installazione pubblica, le firme, le tre build complete e i pacchetti di configurazione. Restano protetti i file iniziali per le build 2, 3 e 34 e le prove dei test. APT e le installazioni esistenti restano invariati.

The optional third directory argument to `packaging/repositories/stage.sh` supplies reviewed stable RPMs for staging only. Use a common `.stable.N` sequence when components have independent upstream versions, or matching numeric version and release across all components. Without stable inputs the channel remains empty. No stable deployment is enabled.

## Recovering an interrupted Early publication

On a DNF push, compare the newest staged server with the latest successful Studio RPM push on main. If newer, recover that build through the same artifact and release comparisons. A failed asset listing stops preparation. Store the restored archive separately. Transfer only the new archive and keep its signing attempt number on retry. An existing asset must match byte for byte. Verify the version printed by the public Rocky installation after Pages deploys.

Al push delle modifiche DNF, se il workflow Studio RPM su main ha già verificato una build più recente, la preparazione la recupera e confronta gli RPM con gli artefatti originali. Se la lettura delle release fallisce, la procedura si ferma. Si trasferisce solo il nuovo archivio. Un nuovo tentativo riutilizza il nome assegnato alla firma e verifica il contenuto senza sovrascriverlo. Controllare infine la versione installata da Pages su Rocky.

## Component preview
GitHub Pages is configured by the administrator to use GitHub Actions. Native package preview CI builds separate core/server/studio/mcp/rag/documents/inference RPM and DEB artifacts on Linux amd64/arm64; OCI smoke builds a non-root CLI container. These are development artifacts; the new inference component bundles the native service and Rust model tools, with exact core version dependency and package extraction smoke. New artifacts are pending CI qualification. RPMs built on Ubuntu are not qualified for Rocky Linux 10; native EL10 builds and install tests are required. Proxmox rootfs template design is documented under packaging/proxmox, not yet generated.

## Channels
main is the integration branch. Early-release uses monotonically numbered preview builds; stable is reserved for qualified version tags. No separate branches needed. Preview DEB versions sort below the stable version (0.1.0~early.N), RPM releases use 0.early.N. The final workflow must gate both channels on the unified production gate, preserve existing channel contents, publish immutable assets and maintain signed repository indices. No stable release is authorized yet.

GitHub Pages layout (only early-release/dnf is active):
- https://desalvo.github.io/stratotensor/early-release/apt/
- https://desalvo.github.io/stratotensor/early-release/dnf/
- https://desalvo.github.io/stratotensor/stable/apt/
- https://desalvo.github.io/stratotensor/stable/dnf/

The staging script packaging/repositories/stage.sh requires reviewed packages and an administrator-supplied GPG key in an isolated signing environment. It signs RPMs and APT/DNF metadata, exports the public key and creates an early-only site. Never deploy this staging tree over an existing stable repository: production publication must merge and verify both channels before an atomic Pages deployment. Add expiry, key rotation, repository retention and tested signed install/upgrade/rollback before publication. Package provenance and hardware-specific compatibility gates remain required.

## GitHub configuration
Pages source: GitHub Actions (already set by administrator). Use a protected repository environment named release-signing with required approval and main-only deployment policy where available. Early signing secrets: STRATO_REPO_GPG_PRIVATE_KEY (armored dedicated key), STRATO_REPO_GPG_PASSPHRASE (if applicable); variable STRATO_REPO_GPG_FINGERPRINT (full fingerprint). Do not upload a personal key or put any private key in source/Handoff. The owner has configured the early DNF signing environment. Only use the setup helper for reviewed changes. Signing key must be isolated from untrusted PR builds. Production workflow will need contents: read, pages: write, id-token: write on deployment job; packages: write on GHCR publishing job only. Keep default GITHUB_TOKEN read-only. GHCR target ghcr.io/desalvo/stratotensor, early-release/stable tags and immutable commit digest, not yet published. Docker Hub optional.

## Local development
bash packaging/build-preview.sh DEB
bash packaging/build-preview.sh RPM
docker build -f packaging/oci/Dockerfile -t strato-preview .
docker run --rm --network none strato-preview info

The optional control server preview package needs Node >=22, not provided by all distributions' default repos. Document a verified dependency source or package the native control plane before production. GUI optional; no public network binding by default. LXC must use a real system rootfs with systemd, not a converted Docker image. See packaging/proxmox/README.md.

## Headless server preview
The server package installs a disabled systemd unit. After installing a matching Node >=22 runtime and preview packages, an administrator can opt in:
```sh
sudo systemctl daemon-reload
sudo systemctl enable --now stratotensor
strato server status
curl http://127.0.0.1:8765/api/v1/devices
```
To enable Studio, install the matching stratotensor-studio package and set STRATO_STUDIO=1 in /etc/stratotensor/server.env (create a root-owned directory and file), then restart the service. Open http://127.0.0.1:8765/web/. Use SSH port forwarding for administration from another machine. The preview binds localhost only, is read-only and has no authentication; never expose it through a public reverse proxy. It reports actual sysfs inventory but does not execute GPU/NPU jobs. Server admin writes, global cluster state, inference and training APIs are pending.

The previous Native package preview run 49858934919 passed four package builds and OCI smoke. A separate Repository signing preview CI now tests the signing stage with a disposable key and verifies signatures, never publishing them. Early DNF now uses a separate protected signing workflow. APT and stable are still pending. APT metadata expires after seven days. The production pipeline must preserve both channels, qualify signed packages and refresh metadata before expiry.

## Linux preview verification

The OCI build includes CPU inference, the Rust model tools, optional plugins and control CLI. Its default command still reports CLI status without starting a server. From the repository root, after building the preview, run `bash packaging/oci/verify.sh "$(docker image inspect -f '{{.Id}}' strato-preview)"`. The two native CI architectures use the exact local image ID. Tests run without external networking, added capabilities or writable root filesystem. Temporary files use a bounded, non-executable tmpfs. The GGUF fixture exercises tokenization, native generation, streaming, cancellation and authorization. The managed service checks seven document exports. No weights, cluster fault harness, signing key or device SDK is required. This preview uses floating base tags. Pin and review image digests, dependencies, licenses, and the final image signature before a release.

Each DEB and RPM preview artifact carries SHA256SUMS, preview.spdx.json and provenance.intoto.json. The build re-reads package metadata and contents before upload. Verify the manifest inside a trusted artifact with sha256sum --check SHA256SUMS. The eight first-party components must agree on version and architecture and use exact internal dependencies. External requirements are recorded as declared, without resolution. The SPDX 2.3 package inventory excludes OS files and transitive libraries. The in-toto statement links the Git commit, CI run and package hashes. These are unsigned build records. They cannot establish publisher identity, a SLSA level or binary reproducibility. The signed Rocky Studio feed is separate.

Italiano · La CI collauda il container su x86-64 e ARM64 con filesystem di base in sola lettura, utente non privilegiato e rete esterna disattivata. Per ogni formato controlla gli otto componenti, i vincoli di versione e le impronte dei pacchetti. Inventario SPDX e provenienza sono allegati alle anteprime senza firma. La verifica delle dipendenze transitive e la firma dell’immagine restano aperte.
