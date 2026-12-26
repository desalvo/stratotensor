# Offline verification of native previews

The native package workflow runs `packaging/audit_preview.py` independently of the generators on x86-64 and ARM64. It checks consistency against an expected Git commit, Actions run number in the run URL, architecture and SHA-256 digest of `SHA256SUMS`. For OCI it also requires the local image configuration ID. No installation, image execution, network access or generator import is needed on the verification host.

Use a separate clean folder per artifact. Obtain `SHA` (40 lowercase hex digits), `RUN` (numeric run ID), the matching `manifestSha256` and, for OCI, `OCI config ID` from the trusted build record. Inspect the repository, workflow revision and the full run URL before relying on its log. Protect the reference values separately from the transfer. Recomputing a reference from the downloaded copy only establishes internal consistency.

Use Python 3.11+ and the local package reader (`dpkg-deb` or `rpm`) as an unprivileged user on a read-only copy. Each line below verifies a separate example. The reference digest is different for each format and architecture.

```sh
python3 -IB packaging/audit_preview.py deb-dist deb "$SHA" "$RUN" amd64 "$DEB_SHA256"
python3 -IB packaging/audit_preview.py rpm-dist rpm "$SHA" "$RUN" aarch64 "$RPM_SHA256"
python3 -IB packaging/audit_preview.py oci-evidence oci "$SHA" "$RUN" arm64 "$OCI_SHA256" --image-id "$IMAGE_ID"
```

A successful command exits zero and prints a JSON receipt. Any error blocks acceptance. Only use the declared artifact files. Extra files, duplicate manifest entries, traversal paths, symlinks, duplicate JSON keys, mismatched checksums, invalid subjects and inconsistent SPDX relationships are rejected.

- DEB and RPM verification reads the eight package headers and checks package identity, version, architecture, exact first-party dependencies, SPDX package records and the in-toto subject hashes. Architecture names are `amd64` or `arm64` for DEB, `x86_64` or `aarch64` for RPM.
- OCI generation inspects the exact local build, records installed Debian package versions and the Node binary digest under the existing container restrictions, then reads the raw configuration from a local Docker save archive. The report directory contains `image-config.json`, `runtime.json`, `preview.spdx.json`, `provenance.intoto.json` and `SHA256SUMS`. Retain the report together with the trusted reference values. The temporary archive is removed. Use this procedure only on the credential-free preview image because the configuration can contain environment variables and build history.
- OCI verification checks the platform, non-root UID, command, entrypoint, working directory, ordered root filesystem layer IDs, configuration digest, runtime inventory and provenance. The config ID identifies the configuration for one platform. A registry manifest or multi-platform index has a different identity. The offline check cannot inspect absent layer contents or independently reconstruct the runtime inventory.

All receipts have `signed: false`. These checks cover unsigned build evidence. Release signing, signer authentication, independent rebuilds, base-image pinning, complete transitive dependency analysis, vulnerability review and license review still require separate evidence. Never install a package solely because this command passes.

## Verifica offline delle anteprime native

La procedura verifica in modo indipendente i risultati delle build x86-64 e ARM64. Usare una copia in sola lettura in una cartella separata per ogni artefatto. Ricavare da una fonte fidata il commit completo, l’identificativo numerico della run nell’URL, il valore `manifestSha256` del relativo log e, per OCI, anche `OCI config ID`. Conservare i riferimenti separatamente. Ricalcolarli dalla copia scaricata permette solo di verificarne la coerenza interna.

Eseguire i comandi precedenti senza privilegi con Python 3.11 o successivo e, per i pacchetti, `dpkg-deb` o `rpm`. L’esito positivo produce una ricevuta JSON con codice di uscita zero. Un errore blocca l’accettazione. La verifica offline non installa i pacchetti, non esegue le immagini e non contatta la rete.

- Per DEB e RPM vengono confrontati gli otto componenti, i metadati dei pacchetti, le dipendenze interne, le impronte e i legami tra SPDX e provenienza. Per DEB e OCI indicare `amd64` o `arm64`. Per RPM usare `x86_64` o `aarch64`.
- Per OCI la CI registra configurazione originale, identificativi ordinati degli strati, pacchetti Debian presenti e impronta di Node. La verifica confronta inventario, piattaforma, utente non privilegiato, parametri di avvio e provenienza con l’identificativo della configurazione locale. Il digest di un indice multipiattaforma o del manifest del registro è differente. Il controllo offline non ricostruisce i contenuti degli strati assenti. Usare la raccolta solo sull’immagine di anteprima priva di credenziali perché la configurazione può includere variabili d’ambiente e cronologia della build.

Le ricevute indicano `signed: false`. Restano da verificare separatamente le firme, l’identità del firmatario, la riproducibilità, le immagini di base, le dipendenze transitive, le vulnerabilità e le licenze. L’esito positivo da solo non autorizza l’installazione.
