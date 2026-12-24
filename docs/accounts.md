# Accounts and personal knowledge in Studio

This opt-in Linux preview protects the persistent index, administrator operations and the Studio inference bridge on loopback. The static UI and status remain readable. Device inventory requires an active session. Keep backend processes, disk and the OS account trusted. The standalone reference model and MCP have separate credentials. Do not publish these ports.

## First start

Stop all processes using the store. Back up the directory on encrypted storage. [Encrypted recovery](recovery.md) supports existing schema 3, 4 and 5 stores. Protect the live volume independently. Run the following under the same OS identity as the service. Use the packaged `strato` command or replace it with `node apps/control/cli.mjs` in a checkout.

```sh
umask 077
export STRATO_KNOWLEDGE_STORE="$HOME/strato-private"
strato account bootstrap
unset STRATO_KNOWLEDGE_TOKEN STRATO_STUDIO_TOKEN
export STRATO_ACCOUNTS=1 STRATO_STUDIO=1
node apps/control/server.mjs
```

The installed server entry point is `/usr/share/stratotensor/apps/control/server.mjs`. Bootstrap asks for a password (12 or more characters, up to 1024 UTF-8 bytes). Choose a unique passphrase. The directory is private (0700), the database 0600. One-time migration from schema 3 to 5 assigns all existing sources to the first local administrator, private and inactive. Older single-operator clients reject this database. Restore the offline backup to undo migration. Keep a second approved local administrator for recovery. The last active local admin is protected. The server starts on 127.0.0.1 port 8765 by default. Inference still needs STRATO_INFERENCE=1 and the private upstream STRATO_REFERENCE_TOKEN.

## Upgrade from the first account preview

The initial username is always `admin`. It cannot be removed, disabled, renamed or demoted. Administrators can edit profile, email and groups, and reset another local user's password. Studio never returns a password, stored password hash or existing MFA key in the directory.

For an existing **schema 4** store, stop the service, take a private backup and run `strato account migrate manager` as the store owner. Replace manager with the approved local administrator to preserve. Use `strato account migrate admin` if already named admin. The operation retains the account ID, password, MFA, documents, grants and groups. It ends all sessions. If a different account already occupies admin, migration stops. After confirming an unused login, use `strato account migrate manager former-admin` to move the conflicting account to former-admin, preserving its original role and external binding. The command neither promotes an ordinary user nor silently merges identities. Restart with the same account settings. Rollback requires the offline backup.

## Users and groups

Open [Studio](http://127.0.0.1:8765/web/) and sign in using the dedicated page. Choose IT or EN, expand the MFA field if needed or select a configured SSO provider. Open Account using the name beside the avatar. As an administrator, choose Add user, select the provider, enter a local password or the subject registered by that provider and create the user. Check the identity independently before selecting Approve. No public registration, automatic email matching or self-approval. The email field is contact metadata. To suspend access, choose Disable. Approve also re-enables a disabled account. A role change revokes sessions and makes the account’s documents private. Removal defaults to deleting owned documents. Before confirming, optionally select an active recipient. A transfer makes every document private and clears all prior grants and RAG selections. Invalid destinations abort the operation without deleting anything.

The role admin controls administration. The role user has no administrative authority. Initial groups admin and user are assigned at creation according to role unless an explicit list is supplied. Rename groups, change their members or remove them. Membership and role are independent. Renaming preserves grants, deleting a default group stops its automatic assignment. A person can belong to several groups.

Under Security, local and LDAP users can enroll an authenticator with the displayed private key and confirm within five minutes. Use TOTP with SHA-1, six digits and a 30-second period. Wait for a fresh code after confirmation. Password recovery and MFA reset require a different administrator and revoke sessions. Federated users configure MFA at their identity provider. CLI sessions last eight hours. Each account can have up to eight sessions. A new login replaces the oldest when the limit is reached.

Web sessions last 24 hours from sign-in. Refresh or return to the same tab at the same origin. On a personal device you can instead select **Stay signed in for 7 days** when signing in. This also allows recovery in another tab or after closing the browser. The browser stores a handle in session storage and, only with this option, in local storage. The bearer remains in memory. A separate HttpOnly cookie is required for recovery. Clearing site data or changing the origin can require a new login.

Studio checks the original session against the same account database after a service restart. Returning to the tab checks validity without extending the deadline. Temporary failures during recovery offer a retry. Expiry, revocation and sign-out prevent recovery. After updating from Early.78 or earlier, sign in once to establish the new session. Sign out before leaving. Use separate browser profiles for separate people because offline drafts and preferences are browser-local.

## Workload access

RAG and MCP start disabled. Install the desired components, then use Plugins or strato plugin enable rag as admin. See [server plugins, chat sharing and personal storage](workspaces.md). Account deletion removes personal files, conversations and links even if Knowledge documents are transferred.

## Document workflow

In Knowledge upload text, a permitted page or a reviewed workbook. An admin can choose Share on a document they own. Private limits access to its owner. All includes every approved account, including future users. Selected takes the union of named people and group members. To withdraw access choose Private or revise the recipients. Other admins cannot read private documents through their role. Only the uploader can replace, refresh or delete an individual document. A changed replacement is private again and disabled for everyone. Identical re-import preserves settings. Deletion removes indexed text, permissions and selections. It does not erase original files, backups or previously delivered text.

In Chat select documents under My RAG documents and choose Save selection. A new upload starts disabled even for the uploader. The personal list persists across sessions. Knowledge searches all visible documents. Chat searches the intersection of visible and enabled sources. Inspect and select excerpts for each turn. Use Reload documents after another person's changes. Losing access clears the activation. Old messages or answers already seen may contain information from previous turns. Start a new conversation when changing context.

## Headless use

Set STRATO_PORT if needed. The CLI accepts one JSON object from stdin and returns JSON. Avoid secrets on command lines, in logs, or in shell history. This example uses Python to prompt and extract the token. Run it from an interactive terminal with no shell tracing.

```sh
set -o pipefail
STRATO_SESSION=$(python3 -c 'import getpass,json
print(json.dumps(dict(name="admin", password=getpass.getpass(), otp=getpass.getpass("MFA if enabled: "))))' |
  strato account login | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
export STRATO_SESSION
strato account directory
echo '{"name":"lab","members":["admin"]}' | strato account group-add
echo '{"name":"alice","provider":"campus","subject":"alice","role":"user"}' | strato account add
echo '{"name":"alice"}' | strato account approve
echo '{"name":"alice","groups":["user","lab"]}' | strato account edit
strato plugin enable rag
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
| add | name, role, password for local or provider and subject for external, optional first_name, last_name, email, gravatar and groups |
| edit | name and any of role, first_name, last_name, email, groups, gravatar |
| approve, disable, reset-mfa | name |
| remove | name deletes owned documents by default. Supply transfer_to with a different active login to transfer instead |
| reset-password | name, password |
| change-password | password, new_password, otp if enrolled |
| mfa-start, mfa-confirm, mfa-disable | password to start, otp to confirm, password and otp to disable |
| group-add, group-edit | name, optional members list and optional new_name for edits |
| group-remove | name |
| sso-redeem | grant |
| avatar-preference | gravatar boolean for the current account |
| audit | optional actor, action, target, outcome, since, until, limit and before |
| audit-verify | empty object |

For strato knowledge, list takes an empty object. sharing, delete take id. share requires id, audience (private, selected or all), users and groups. Send empty arrays for all and private. activate replaces the personal list with ids, including an empty list to disable all. search and rag-search accept query and optional source_id. Managed rag-search also supports [mode](rag.md) values keyword, hybrid and semantic. Other ingestion payloads are described in [Knowledge](knowledge-index.md). The offline document extractor also honors STRATO_SESSION for the store operator using a local account.

## Identity plugins

Leave STRATO_IDENTITY_PROVIDERS unset for local accounts only. Otherwise point it to an absolute path to a service-owned JSON file (0600). Restart after configuration changes. The following example shows distinct identifiers. Remove unused entries. Fill in the registered client ID and secret for each OAuth or OIDC provider only in the private file. Empty, whitespace-only and legacy REPLACE fields prevent startup. Never reuse a provider ID for a different issuer, directory or client. Remove old bindings before changing identity realms.

```json
{
  "campus": {"type":"ldap","url":"ldaps://directory.example.org","dn":"uid={uid},ou=people,dc=example,dc=org","ca":"/etc/ssl/certs/campus.pem"},
  "research": {"type":"oidc","issuer":"https://login.example.org","authorization":"https://login.example.org/authorize","token":"https://login.example.org/token","jwks":"https://login.example.org/keys","clientId":"","clientSecret":""},
  "code": {"type":"github","clientId":"","clientSecret":""},
  "social": {"type":"facebook","clientId":"","clientSecret":""}
}
```

LDAP requires the system OpenLDAP client /usr/bin/ldapwhoami and a trusted certificate chain. The optional ca path selects the CA file. Use a simple lower-case directory uid as subject. No directory synchronisation. Each SSO provider has a distinct registered callback such as http://127.0.0.1:8765/api/v1/account/callback/research. Use the same host and port in the browser. Providers requiring public HTTPS callbacks are outside this local preview. Multiple OIDC configurations can coexist, including Google with its registered endpoints. Use a stable sub from the matching client, or the numeric GitHub or app-scoped Facebook ID. Only pre-approved bindings can redeem a grant. CLI users can open /api/v1/account/start/PROVIDER in an independent browser tab and send the resulting one-use grant to sso-redeem within 60 seconds.

## Privacy and acceptable use

The login links open bilingual notices at /web/policies.html, including #privacy-it and #usage-en. Set STRATO_OPERATOR_NAME and STRATO_OPERATOR_CONTACT before collecting personal data. The bundled text is a development template. Review and adapt it to the actual purposes, legal basis, controller, contact, access, transfers, retention and user rights before deployment.

Studio asks the server for the current user's photo on profile refresh. With an email and Gravatar enabled, the server sends the [normalized email hash](https://docs.gravatar.com/rest/hash/) to [Gravatar](https://docs.gravatar.com/sdk/images/). Disable all external avatar requests before first login with STRATO_GRAVATAR=0 or opt out per user. The server requests a G-rated image and falls back to initials for missing images, network errors or unsupported responses. No third-party browser requests or avatar cache are needed.

## Audit

Open Account → Server audit as an administrator. Filter by actor, target, action, outcome and time, check the chain and export each page to JSON. Local form dates are converted to UTC. For the CLI, use an active admin session.

```sh
echo '{"actor":"admin","action":"account-remove","limit":50}' | strato account audit
echo '{"outcome":"denied","limit":100}' | strato account audit
strato account audit-verify
```

Use the returned before cursor for the next page with the same filters. Times are Unix seconds, since inclusive and until exclusive. Limit is 1–200. Events include server-side account and group changes, authentication attempts processed by the adapter, document operations, retrieval, audit access and inference authorization. Authorized records describe access decisions. For HTTP results enable STRATO_HTTP_AUDIT=1 to send route category, status, UTC time and duration to the service's stderr. Configure retention separately for these external logs. This covers rejected HTTP requests and SSO callback errors outside the adapter.

Database retention defaults to 365 days (STRATO_AUDIT_DAYS, range 1–3650) or 50,000 events, whichever comes first. Expired prefixes are pruned on subsequent activity. Event metadata excludes request bodies, prompts, document text, URLs, profile values, raw passwords, OTPs and tokens. Treat usernames, group names and source IDs as sensitive. A SHA-256 chain and retained boundary detect inconsistent rows. An operator with database write access could rewrite the chain. Preserve independent protected exports for stronger assurance. This log starts at migration or bootstrap. Single-operator legacy installations have only the optional HTTP log.

## Limits

The managed service accepts up to four concurrent account and document requests. SQLite serializes changes. See [Library capacity](workspaces.md#personal-library) before approving accounts. Retry busy requests after refreshing state. Quotas are shared across users (512 accounts, 128 groups, 16 providers, 256 sources, 32 MiB extracted text). Document IDs are unique across the store. Search ranking uses collection-wide FTS statistics. This is application access control for a trusted host. The database contains unencrypted documents and MFA seeds. Local passwords use salted scrypt and session tokens are stored as hashes. Eight failed attempts throttle an existing account for five minutes. Disabling a user blocks new requests but does not recall an in-flight response. Verify each real provider and its redirects, local policy, backup and recovery before use. No production or public network qualification.
