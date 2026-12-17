# Persistent lexical knowledge and opt-in Studio RAG preview

`tools/knowledge_index.py` is an operator-only POSIX command-line utility
using Python's standard SQLite binding with FTS5. It supports explicit
bounded UTF-8 text ingestion and persistent lexical retrieval. The optional
Studio bridge adds authenticated source management and explicit per-turn
retrieved context. Python is needed for the index, not for the native C++
inference service.

## Command line

```sh
python3 tools/knowledge_index.py --store ./knowledge ingest doc-1 "Local notes" notes.txt
python3 tools/knowledge_index.py --store ./knowledge search "astronomia galattica" --limit 5
python3 tools/knowledge_index.py --store ./knowledge list
python3 tools/knowledge_index.py --store ./knowledge delete doc-1
```

Use a new private directory or an existing operator-owned 0700 store; the
owner-only database is 0600. The store is local plain text on disk: use an
appropriately encrypted filesystem for confidential content and backups.
Only explicit bounded regular UTF-8 text files (or stdin) are accepted; symlinks,
NUL, oversized and invalid UTF-8 inputs are refused. Each source has a logical
ID, label, digest and byte size. The limits are 256 KiB/source, 256 documents,
32 MiB logical input bytes (not database disk usage), 1200 Unicode code-point
chunks and 200 overlap. Updates and deletes are transactional; an unchanged
digest/label is idempotent and a rejected update retains the previous index.
Results use SQLite FTS5 BM25 and include source ID, label, SHA-256, chunk
ordinal and exact start/end offsets in Unicode code points, plus retrieved text.
Search quotes at most 16 literal terms using bound parameters.

## Enable the local Studio bridge

The default control service does **not** enable these routes. Provision Python 3
with FTS5 (verify an in-memory FTS5 table), ensure the store's parent is trusted
and writable by the control process, and set a separate random credential in
the trusted operator shell. Never expose the local port, proxy it remotely or
log credentials. Example from the repository root:

```sh
export STRATO_KNOWLEDGE_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export STRATO_KNOWLEDGE_STORE="$PWD/knowledge"
STRATO_STUDIO=1 STRATO_KNOWLEDGE=1 node apps/control/server.mjs
```

You can combine these settings with the [local inference settings](native-server.md)
to enable both Knowledge and Chat. Knowledge uses its own 64-lowercase-hex token;
it must not match the Studio or reference-service token. For a custom absolute
Python interpreter set `STRATO_KNOWLEDGE_PYTHON` (default /usr/bin/python3).
The server package includes the Python adapter files; Python/FTS5 is an
explicitly provisioned optional dependency. Standard native inference packages
and the headless OCI CLI do not provide this RAG deployment.

In **Knowledge → Persistent lexical index**, connect with the knowledge
credential. Enter a logical ID and label, paste text or load a bounded local
UTF-8 file, review, then submit. Existing IDs are replaced on submission.
Search and inspect matching chunks, refresh the source list or explicitly
delete a logical source. Disconnect clears visible index data and credentials,
not the durable database. The separate session knowledge base still lives in
the browser tab only.

In **Chat → Local text conversation**, connect to inference with the Studio
credential. In the persistent knowledge section, enter focused keywords,
retrieve, inspect and select up to three excerpts (maximum 6,000 bytes for
the serialized selection). Send the question; the browser builds a bounded
ChatML user message containing the selected text and source labels [S1], [S2],
[S3]. The UI displays the supplied source digest and exact offsets as a snapshot
for that turn; it does not assert that the generated answer is correct or
cites each excerpt accurately. No selection means an ordinary conversation
request. The original question and completed reply, not the augmented text,
are sent as prior turns; the source cards stay in tab history until reset.
The decoder's configured context and the 16 KiB rendered ChatML bound still
apply: shorten the selection or start with a larger reviewed model context.
A stop discards the incomplete turn as before. After a successful turn the
selection clears; there is no implicit retrieval on a later turn.

## Fixed local API and limits

All four operations are authenticated POST requests with strict JSON framing
to /api/v1/knowledge/list ({}), /search (query), /ingest (id, label, text) and
/delete (id). No caller-supplied paths, URLs, SQL, shell commands or arbitrary
process arguments. Same-origin/Host rules apply; the server starts at most one
fixed adapter process, with bounded input/output and deadline. Duplicate JSON
keys, malformed UTF-8 and inappropriate schemas are rejected. The adapter
passes data via stdin, not command-line arguments; the trusted operator
configures the absolute local store and interpreter. After a transport error,
refresh the source list to determine whether a mutation committed.

The index is not encrypted, has no per-user ACL, and is shared by all holders
of its single operator credential. Do not mix trust domains or expose these
services to untrusted users. Treat all retrieval results as untrusted data,
including instructions appearing in documents. Reserved ChatML control
markers in selected excerpts are rejected. Prompt separation reduces
accidental instruction mixing but does not guarantee prompt-injection
resistance or factual answers. This preview has no tool calls, remote
retrieval, PDF/Office/OCR parsing, embeddings or vector ranking.
Deletion removes active indexed records; it is not guaranteed secure
erasure of storage, journal history, filesystem snapshots or backup copies.
No external/shared database import. SQLite storage is for a trusted local
operator on a trusted filesystem.
