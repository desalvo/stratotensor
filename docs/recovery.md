# Recover accounts and Knowledge

Use the Linux server package with Node 22+, Python 3.11+ and SQLite with FTS5. Run as the trusted OS identity that owns the store. A Studio administrator session does not grant filesystem access. No key or backup endpoint is available over HTTP. This standalone tool works without the GUI. The cluster metadata export remains separate.

## Scope

| Included in a consistent SQLite snapshot | Keep separately |
| --- | --- |
| Indexed text, provenance, source URLs and retained originals, including web response bodies | Legacy originals never retained by prior imports |
| Completed Library uploads, quotas, conversations and current sandbox files including exported documents and their source turn numbers | Partial uploads and sharing links are excluded |
| Accounts, password hashes, enrolled TOTP secrets, external identities | Provider configuration and client secrets |
| Groups, ownership, permissions and personal RAG selections | Model weights, jobs, chat drafts, OS configuration |
| Retained application audit on schema 5 | Older audit exports and HTTP logs |

Schema 3 is single-operator. Schema 4 supports the original accounts preview. Schema 5 adds protected admin and audit. Restore preserves the schema. Use the [account upgrade instructions](accounts.md) on the recovered copy when required. Transient sessions, pending MFA enrollment secrets and login failure counters are removed from the copy. Existing live sessions continue until the original service stops. A backup can contain data later deleted from the live store.

## First backup

Use trusted absolute paths. Each immediate directory must be owned by the operator and private (0700). Keep the key and backups in separate storage. Files are created with mode 0600. Existing targets are refused. Adapt the paths below to mounted protected storage. From source replace `strato` with `node apps/control/cli.mjs`.

```sh
umask 077
export STRATO_KNOWLEDGE_STORE=/srv/strato/knowledge
export STRATO_BACKUP_DIR=/mnt/strato-backups/daily
export STRATO_RECOVERY_KEY=/srv/strato-keys/recovery.stkey
install -d -m 700 /srv/strato-keys "$STRATO_BACKUP_DIR"
strato recovery keygen "$STRATO_RECOVERY_KEY"
archive="$STRATO_BACKUP_DIR/initial.stdb"
strato recovery backup "$STRATO_RECOVERY_KEY" "$archive"
strato recovery verify "$STRATO_RECOVERY_KEY" "$archive"
strato recovery compare "$STRATO_RECOVERY_KEY" "$archive"
```

Generate each key once. Escrow a protected copy away from the server. Losing the key loses access to all its archives. Use a fresh key path to rotate and retain the previous key while its backups are needed. Match STRATO_AUDIT_DAYS to the service. Run a fresh backup before account migration with the service stopped. Routine capture can run while serving requests. Under heavy write load a timeout can require a retry during a quieter interval.

The CLI reports creation time in UTC, SHA-256, schema, document count and, when available, user count and audit head. Keep the receipt and encrypted file outside the server's control. Verify authenticates the archive before reading SQLite and checks database integrity, FTS, references, account constraints and audit. Compare additionally requires schema 5 and checks that the archive's audit head belongs to the selected store's verified history. It returns an error on rollback, divergence or an expired comparison window. A successful comparison covers retained history up to that point. It cannot prove freshness without a trusted external reference or detect every change by a privileged operator.

## Restore drill

Choose a **new directory** under a private parent. Restore does not replace the live database or switch the running server.

```sh
install -d -m 700 /srv/strato-drills
dest=/srv/strato-drills/check-01
strato recovery restore "$STRATO_RECOVERY_KEY" "$archive" "$dest"
STRATO_KNOWLEDGE_STORE="$dest" strato recovery compare "$STRATO_RECOVERY_KEY" "$archive"
```

For a schema 5 drill, start the recovered instance on a separate loopback port with outbound providers disabled. Check admin login, user permissions, personal RAG results and audit. Before switching, stop all old processes, preserve the current store, reconcile account removals, password resets, TOTP changes, revoked access, deleted documents and external identity mappings since the backup. A prior snapshot can reintroduce superseded credentials and grants. Reapply revocations before admitting users. Point STRATO_KNOWLEDGE_STORE at the new directory, start the service and sign in again. Roll back by stopping the service and pointing it at the untouched store. Records written to different copies do not merge. Protect and retire test copies because they contain live credentials.

## Optional daily schedule

The Linux server package includes disabled systemd user units. Use a persistent OS account which owns the database and has a running user manager. The default DynamicUser preview service does not provide that account. For that setup arrange a consistent service identity first. With an existing fixed account, save the following as `~/.config/stratotensor/recovery.env` (0600), using real absolute paths.

```ini
STRATO_KNOWLEDGE_STORE=/srv/strato/knowledge
STRATO_BACKUP_DIR=/mnt/strato-backups/daily
STRATO_RECOVERY_KEY=/srv/strato-keys/recovery.stkey
STRATO_AUDIT_DAYS=365
```

```sh
systemctl --user daemon-reload
systemctl --user start stratotensor-backup.service
journalctl --user -u stratotensor-backup.service -n 20
systemctl --user enable --now stratotensor-backup.timer
systemctl --user list-timers stratotensor-backup.timer
```

The job creates a UTC-stamped file and verifies it from disk. It runs at 02:15 local time with up to 15 minutes of jitter and catches up after downtime. Ensure the user manager runs after logout. Check failures, disk space and the presence of the intended mount. Configure external retention and protected off-host copies. The timer never deletes backups. Disable with `systemctl --user disable --now stratotensor-backup.timer`.

## Format and limits

New v2 archives contain a STRATODB marker, version byte 2, UTC milliseconds and image length as two unsigned 64-bit big-endian integers, and 32 random salt bytes. The CLI derives a per-archive key with HKDF-SHA-256 and the context StratoTensor snapshot v2. Each 4 MiB block has an AES-256-GCM tag, a 96-bit big-endian block counter and the full header as associated data. The reader verifies length, order and tags before asking SQLite to open the image. Existing v1 archives up to 256 MiB remain readable. The new image ceiling is 16 TiB. Provision the aggregate store below that limit.

The operator must provide **private encrypted temporary storage**. Set STRATO_RECOVERY_TMP for capture, verification and comparison. Otherwise the system temp directory is used. Recovery stages plaintext SQLite data in a new private directory there or beside the restore target. Allow space for a full image and compaction, plus the encrypted output. Under normal termination the tool removes staging data. After a crash inspect orphaned staging directories under operator control. Use trusted local filesystems with working hard links and fsync. The live store is still plaintext. Protect memory, swap, dumps, operating credentials and the separate raw 32-byte key.

Verify reports originals, missing_originals, chats, turns, sandbox_files, sandbox_bytes and library_files where available. Prior text originals are reconstructed only on exact digest match. Reimport missing legacy originals before relying on the backup. Restore purges expired sandbox files and preserves the personal Library. Review enabled workloads, quota settings, credentials and access grants before switching. Access links must be issued again. No cluster coordination or automatic deletion of archives.

Implementation references include the [SQLite backup API](https://www.sqlite.org/backup.html), [Python SQLite interface](https://docs.python.org/3/library/sqlite3.html) and [Node crypto](https://nodejs.org/api/crypto.html).
