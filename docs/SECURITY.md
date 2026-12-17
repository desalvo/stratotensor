# Security policy
Pre-release; not production-ready. Report vulnerabilities through private GitHub vulnerability reporting if enabled or contact maintainers privately. Do not publish sensitive data. See compliance/ssdlc.md.

The optional persistent Knowledge bridge is single-operator and loopback only.
Its bearer credential must be separate from inference and grants source read
and write access to one local store. Provision a private trusted directory and
encrypted storage if needed. No multi-tenant isolation or tool execution.
Treat retrieved document instructions as untrusted; inspect excerpts before
sending and never treat generated citations as verified fact. See
[limits and operation](knowledge-index.md).

Only an explicit page import or refresh may initiate a Knowledge HTTP request.
Refresh uses the saved URL with the current exact host allowlist. It requires
the reviewed source revision and checks it again before replacing the index.
The search filter does not isolate users. All credential holders can still
query all sources. No page content is executed by the importer.
