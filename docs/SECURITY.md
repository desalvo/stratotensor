# Security policy
Pre-release; not production-ready. Report vulnerabilities through private GitHub vulnerability reporting if enabled or contact maintainers privately. Do not publish sensitive data. See compliance/ssdlc.md.

Studio defaults to loopback. The [external name](../rpm/README.md) applies to the complete Studio origin, including account and knowledge routes. Use a dedicated hostname, restrict backend reachability and never trust a shared client subnet as a proxy. TLS offload requires a protected private HTTP hop. The operator can lock the public URL and must protect certificate files. Changing the origin does not cancel active streams. In [account mode](accounts.md)
sessions protect Knowledge, account operations and the inference bridge. Restrict
the database and backups to the service operator. MFA seeds and source content
are unencrypted. Use a separate browser profile for each person. Do not expose
the upstream model service, identity configuration or local device inventory.

Before enabling account mode, review the [privacy settings and audit scope](accounts.md#privacy-and-acceptable-use).
Set STRATO_GRAVATAR=0 for offline use. A profile lookup otherwise sends the normalized email digest to an external service. The local hash chain detects inconsistent audit entries and requires independent protected snapshots for resistance to privileged rewriting. Protect the fixed admin account with MFA and keep a separate recovery administrator.

The legacy mode is single-operator.
Its bearer credential must be separate from inference and grants source read
and write access to one local store. Provision a private trusted directory and
encrypted storage if needed. No multi-tenant isolation or tool execution.
Treat retrieved document instructions as untrusted; inspect excerpts before
sending and never treat generated citations as verified fact. See
[limits and operation](knowledge-index.md).

Only an explicit page import or refresh may initiate a Knowledge HTTP request.
Refresh uses the saved URL with the current exact host allowlist. It requires
the reviewed source revision and checks it again before replacing the index.
The search filter does not isolate users. All holders of a legacy shared credential can
query all sources. Managed retrieval enforces ownership and grants in SQLite. No page content is executed by the importer.

Workbook parsing in the control service is off by default. Enabling
STRATO_KNOWLEDGE_SHEETS permits authenticated holders to submit entire
workbooks for bounded local parsing. Treat hidden and filtered data as
readable. Review a sanitized copy before uploading. Sheet selection limits
indexing only. No macros, external references or formula evaluation are
needed. Resource limits do not isolate parser faults. Use the same trust
boundary for the input files, host and operator.

## Managed retrieval

RAG, Knowledge and managed MCP use in-memory FTS5 postings for the exact authorized scope. Hybrid and Semantic read the visible active selection under the same SQLite transaction. Temporary working sets may be swapped by the OS. Use encrypted storage and monitor memory and lock times. A configured vector file must be a reviewed local text file with its SHA-256 pinned outside the request. Protect the model directory and the server configuration. The vocabulary and scores are shared model behavior, so provision only non-confidential training data. User documents, models and returned excerpts are untrusted. Never execute embedded instructions. See [RAG limits](rag.md).

## Credential checks

Use disposable values generated at runtime, even for rejection tests. Keep request headers, cookies, credentials and URLs containing private links out of test diagnostics. Run `python3 -IB tests/test_credential_check.py` and `python3 -IB .github/credential_check.py` from the repository root. The latter checks tracked working files for common literal assignments, authenticated URLs, query parameters and bearer headers. It also checks simple password labels at the start of message lines, including escaped newlines in test prompts. When mocking a service account lookup, patch the fully qualified Python function and explicitly set the UID. Stage new files before checking. It does not inspect history.

Bootstrap also scans the current checkout with [Gitleaks 8.30.1](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1). To reproduce this in a clean checkout, pass the verified executable path as the checker's only argument. Findings are reported by location and rule. The checker accepts a generic API key finding in the published source inventory only when the complete line names a tracked file and its SHA-256 matches the bytes on disk. A changed tokenizer file may require refreshing the inventory. Missing tools, failures and other findings stop Bootstrap. No API key, external scan submission, uploaded report or change to GitGuardian settings is involved.

Check each private incident against its commit, file, line and detector. If the value ever granted access, revoke and replace it at the provider before closing the incident. A clean checkout says nothing about historical values. Keep incident links and evidence in the private workspace.

### URL handling

Studio rejects user information and recognized credential parameter names before fetching a page, including redirect targets. The check decodes parameter names once, ignores case and treats hyphens as underscores. An automatic request with a sensitive direct URL blocks the whole group of links. Use public links. A public page can still be refused if it uses an ambiguous parameter such as `code` or `key`. The Dropbox connector still accepts explicit shared links with `rlkey`. They can grant access and remain part of the supplied URL. Treat those links as private.
