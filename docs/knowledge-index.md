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
The text ingest command accepts explicit bounded regular UTF-8 text files (or stdin); symlinks,
NUL, oversized and invalid UTF-8 inputs are refused. Each source has a logical
ID, label, digest and byte size. The limits are 256 KiB/source, 256 documents,
32 MiB logical input bytes (not database disk usage), 1200 Unicode code-point
chunks and 200 overlap. Updates and deletes are transactional; an unchanged
digest/label/provenance is idempotent and a rejected update retains the previous index.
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
explicitly provisioned optional dependency. The separate inference package does not require Python or provide this RAG deployment. The headless OCI CLI remains unchanged.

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
retrieval, HTTP binary upload, OCR, embeddings or vector ranking. Local operator document import is described below.
Deletion removes active indexed records; it is not guaranteed secure
erasure of storage, journal history, filesystem snapshots or backup copies.
No external/shared database import. SQLite storage is for a trusted local
operator on a trusted filesystem.

## Reviewed local PDF and Office document import

Run the importer as the index owner against the same private store directory.
Use only reviewed documents and a trusted, patched parser environment.

```sh
python3 tools/knowledge_import.py --store ./knowledge report "Reviewed report" report.pdf
python3 tools/knowledge_import.py --store ./knowledge slides "Reviewed slides" slides.pptx
```

The packaged script is /usr/share/stratotensor/tools/knowledge_import.py.
PDF requires a separately provisioned Poppler pdftotext executable (default
/usr/bin/pdftotext); the operator may supply an absolute trusted executable.
The subprocess has CPU, memory, output and wall-time bounds, **not** a
security sandbox. DOCX, PPTX, ODT and ODP extract text from selected UTF-8
XML parts without writing archive members, loading external relationships,
executing macros or rendering documents. Raw files are capped at 16 MiB;
archives allow up to 1024 members, 8 MiB per member, 64 MiB total expansion
and a 200:1 ratio. Duplicate/traversal names, symlinks, encryption, DTDs,
entity declarations and excessive XML complexity are rejected. The same
256 KiB extracted-text limit applies; a rejected replacement leaves the
previous source unchanged.

Extraction is intentionally partial: no OCR, spreadsheet support, original
layout, slide relationship ordering, image/embedded object extraction,
or guaranteed fidelity. PPTX numeric slide-part order may differ from
presentation order. Verify extracted content before using it as evidence.
The index stores extracted text only, not the original file. Schema 2 adds
source_format and original_sha256; existing text sources migrate in place,
with their existing digest as original_sha256. The SHA-256 field is the
digest of extracted UTF-8 bytes; Unicode offsets refer to that extracted
text, not file bytes or page coordinates. New Studio source and excerpt
cards show both digests for document sources. Binary imports are local
operator operations only, not accepted via HTTP or the file picker.
Back up trusted stores before upgrading; old schema-1 tools will refuse a
schema-2 database.
