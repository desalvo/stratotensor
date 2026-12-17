# Accounts and personal knowledge in Studio

This opt-in Linux preview protects the persistent index, administrator operations and the Studio inference bridge on loopback. The static UI, status and device inventory remain readable. Keep backend processes, disk and the OS account trusted. The standalone reference model and MCP have separate credentials. Do not publish these ports.

## First start

Stop all processes using the store. Back up the directory on encrypted storage. Run the following under the same OS identity as the service. Use the packaged `strato` command or replace it with `node apps/control/cli.mjs` in a checkout.

```sh
umask 077
export STRATO_KNOWLEDGE_STORE="$HOME/strato-private"
strato account bootstrap manager
unset STRATO_KNOWLEDGE_TOKEN STRATO_STUDIO_TOKEN
export STRATO_ACCOUNTS=1 STRATO_STUDIO=1
node apps/control/server.mjs
```

The installed server entry point is `/usr/share/stratotensor/apps/control/server.mjs`. Bootstrap asks for a password (12 or more characters, up to 1024 UTF-8 bytes). Choose a unique passphrase. The directory is private (0700), the database 0600. One-time migration from schema 3 to 4 assigns all existing sources to the first local administrator, private and inactive. Older single-operator clients reject this database. Restore the offline backup to undo migration. Keep a second approved local administrator for recovery. The last active local admin is protected. The server starts on 127.0.0.1 port 8765 by default. Inference still needs STRATO_INFERENCE=1 and the private upstream STRATO_REFERENCE_TOKEN.

## Users and groups

Open [Studio](http://127.0.0.1:8765/web/) and sign in on Account. As an administrator, choose Add user, select the provider, enter a local password or the subject registered by that provider and create the user. Check the identity independently before selecting Approve. No public registration, automatic email matching or self-approval. The email field is contact metadata. To suspend access, choose Disable. Approve also re-enables a disabled account. A role change revokes sessions and makes the account’s documents private. Removal asks separately before deleting any owned documents.

The role admin controls administration. The role user has no administrative authority. Initial groups admin and user are assigned at creation according to role unless an explicit list is supplied. Rename groups, change their members or remove them. Membership and role are independent. Renaming preserves grants, deleting a default group stops its automatic assignment. A person can belong to several groups.

Under Security, local and LDAP users can enroll an authenticator with the displayed private key and confirm within five minutes. Use TOTP with SHA-1, six digits and a 30-second period. Wait for a fresh code after confirmation. Password recovery and MFA reset require a different administrator and revoke sessions. Federated users configure MFA at their identity provider. Sessions last eight hours, with at most eight per account. Studio keeps the bearer in tab memory. Sign out before leaving. Use separate browser profiles for separate people because offline drafts and preferences are browser-local.

## Document workflow

In Knowledge upload text, a permitted page or a reviewed workbook. An admin can choose Share on a document they own. Private limits access to its owner. All includes every approved account, including future users. Selected takes the union of named people and group members. To withdraw access choose Private or revise the recipients. Other admins cannot read private documents through their role. Only the uploader can replace, refresh or delete an individual document. A changed replacement is private again and disabled for everyone. Identical re-import preserves settings. Deletion removes indexed text, permissions and selections. It does not erase original files, backups or previously delivered text.

In Chat select documents under My RAG documents and choose Save selection. A new upload starts disabled even for the uploader. The personal list persists across sessions. Knowledge searches all visible documents. Chat searches the intersection of visible and enabled sources. Inspect and select excerpts for each turn. Use Reload documents after another person's changes. Losing access clears the activation. Old messages or answers already seen may contain information from previous turns. Start a new conversation when changing context.

## Headless use

Set STRATO_PORT if needed. The CLI accepts one JSON object from stdin and returns JSON. Avoid secrets on command lines, in logs, or in shell history. This example uses Python to prompt and extract the token. Run it from an interactive terminal with no shell tracing.

```sh
set -o pipefail
STRATO_SESSION=$(python3 -c 'import getpass,json
print(json.dumps(dict(name="manager", password=getpass.getpass(), otp=getpass.getpass("MFA if enabled: "))))' |
  strato account login | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
export STRATO_SESSION
strato account directory
echo '{"name":"lab","members":["manager"]}' | strato account group-add
echo '{"name":"alice","provider":"campus","subject":"alice","role":"user"}' | strato account add
echo '{"name":"alice"}' | strato account approve
echo '{"name":"alice","groups":["user","lab"]}' | strato account edit
echo '{"id":"faq","label":"FAQ","text":"Archive opens at 9."}' | strato knowledge ingest
echo '{"id":"faq","audience":"selected","groups":["lab"],"users":[]}' | strato knowledge share
echo '{"ids":["faq"]}' | strato knowledge activate
echo '{"query":"Archive"}' | strato knowledge rag-search
strato account logout
unset STRATO_SESSION
```

The example assumes a configured campus provider. For local users omit provider and subject, and supply password through protected stdin. Names use 1–64 lowercase ASCII letters, numbers, dots, hyphens or underscores, starting with a letter or digit. CLI commands map to POST /api/v1/account/OP and /api/v1/knowledge/OP using application/json and Authorization Bearer STRATO_SESSION. Bootstrap runs offline. Login and sso-redeem need no bearer.

| strato account operation | JSON fields |
|---|---|
| login | name, password, optional otp |
| me, directory, logout | empty object |
| add | name, role, password for local or provider and subject for external, optional email and groups |
| edit | name and any of role, email, groups |
| approve, disable, reset-mfa | name |
| remove | name, plus delete_documents set to true only to confirm purging all owned documents |
| reset-password | name, password |
| change-password | password, new_password, otp if enrolled |
| mfa-start, mfa-confirm, mfa-disable | password to start, otp to confirm, password and otp to disable |
| group-add, group-edit | name, optional members list and optional new_name for edits |
| group-remove | name |
| sso-redeem | grant |

For strato knowledge, list takes an empty object. sharing, delete take id. share requires id, audience (private, selected or all), users and groups. Send empty arrays for all and private. activate replaces the personal list with ids, including an empty list to disable all. search and rag-search accept query and optional source_id. Other ingestion payloads are described in [Knowledge](knowledge-index.md). The offline document extractor also honors STRATO_SESSION for the store operator using a local account.

## Identity plugins

Leave STRATO_IDENTITY_PROVIDERS unset for local accounts only. Otherwise point it to an absolute path to a service-owned JSON file (0600). Restart after configuration changes. The following example shows distinct identifiers. Replace examples with registered values. Never reuse a provider ID for a different issuer, directory or client. Remove old bindings before changing identity realms.

```json
{
  "campus": {"type":"ldap","url":"ldaps://directory.example.org","dn":"uid={uid},ou=people,dc=example,dc=org","ca":"/etc/ssl/certs/campus.pem"},
  "research": {"type":"oidc","issuer":"https://login.example.org","authorization":"https://login.example.org/authorize","token":"https://login.example.org/token","jwks":"https://login.example.org/keys","clientId":"REPLACE","clientSecret":"REPLACE"},
  "code": {"type":"github","clientId":"REPLACE","clientSecret":"REPLACE"},
  "social": {"type":"facebook","clientId":"REPLACE","clientSecret":"REPLACE"}
}
```

LDAP requires the system OpenLDAP client /usr/bin/ldapwhoami and a trusted certificate chain. The optional ca path selects the CA file. Use a simple lower-case directory uid as subject. No directory synchronisation. Each SSO provider has a distinct registered callback such as http://127.0.0.1:8765/api/v1/account/callback/research. Use the same host and port in the browser. Providers requiring public HTTPS callbacks are outside this local preview. Multiple OIDC configurations can coexist, including Google with its registered endpoints. Use a stable sub from the matching client, or the numeric GitHub or app-scoped Facebook ID. Only pre-approved bindings can redeem a grant. CLI users can open /api/v1/account/start/PROVIDER in an independent browser tab and send the resulting one-use grant to sso-redeem within 60 seconds.

## Limits

The preview uses a single serialized SQLite adapter. Retry busy requests after refreshing state. Quotas are shared across users (512 accounts, 128 groups, 16 providers, 256 sources, 32 MiB extracted text). Document IDs are unique across the store. Search ranking uses collection-wide FTS statistics. This is application access control for a trusted host. The database contains unencrypted documents and MFA seeds. Local passwords use salted scrypt and session tokens are stored as hashes. Eight failed attempts throttle an existing account for five minutes. Disabling a user blocks new requests but does not recall an in-flight response. Verify each real provider and its redirects, local policy, backup and recovery before use. No production or public network qualification.
