# Persistent lexical knowledge and opt-in Studio RAG preview

`tools/knowledge_index.py` is an operator-only POSIX command-line utility
using Python's standard SQLite binding with FTS5. It supports explicit
bounded UTF-8 text ingestion and persistent lexical retrieval. The optional
Studio bridge adds authenticated source management and explicit per-turn
retrieved context. Python is needed for the index, not for the native C++
inference service.

## Activation

Install the RAG package and opt in with STRATO_RAG=1 for all standalone commands below. On a managed store, an administrator enables RAG or MCP in Plugins. See [workspaces](workspaces.md). Only RAG can supply excerpts to chat. Current imports retain original bytes in the private SQLite database. Include the whole store in backup plans.

## Command line

```sh
export STRATO_RAG=1
python3 tools/knowledge_index.py --store ./knowledge ingest doc-1 "Local notes" notes.txt
python3 tools/knowledge_index.py --store ./knowledge search "astronomia galattica" --limit 5
python3 tools/knowledge_index.py --store ./knowledge search "astronomia" --source doc-1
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

### Search within one source

**Search in** defaults to **All sources**. The selectors in Knowledge and
Chat are independent. Changing the Chat selection discards pending excerpts.
A single-source search restricts the matching rows before applying the
five-result Studio limit. In account mode, BM25 statistics use only the permitted scope.
The single-operator index uses global statistics. Managed chat also offers
[hybrid and semantic retrieval](rag.md), with optional local word vectors.
The filter is a retrieval choice and grants no permissions. A missing ID
returns zero hits. The server never retries against all sources.

## Fixed local API and limits

All four base operations are authenticated POST requests with strict JSON framing
to /api/v1/knowledge/list ({}), /search (query and optional source_id), /ingest (id, label, text) and
/delete (id). No caller-supplied paths, SQL, shell commands or arbitrary process arguments.
Optional authenticated web routes are described below. Same-origin/Host rules apply; the server starts at most one
fixed adapter process, with bounded input/output and deadline. Duplicate JSON
keys, malformed UTF-8 and inappropriate schemas are rejected. The adapter
passes data via stdin, not command-line arguments; the trusted operator
configures the absolute local store and interpreter. After a transport error,
refresh the source list to determine whether a mutation committed.

The index is unencrypted. In single-operator mode it is shared by all
holders of the credential. [Account mode](accounts.md) uses a separate
schema and personal sessions. An admin can share owned sources. Search
checks access before limiting hits. Chat also checks personal activation. Do not mix trust domains or expose these
services to untrusted users. Treat all retrieval results as untrusted data,
including instructions appearing in documents. Reserved ChatML control
markers in selected excerpts are rejected. Prompt separation reduces
accidental instruction mixing but does not guarantee prompt-injection
resistance or factual answers. This preview has no tool calls, implicit remote
retrieval, arbitrary file uploads, OCR, embeddings or vector ranking. Local operator document import is described below.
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

Extraction is intentionally partial: no OCR, original
layout, slide relationship ordering, image/embedded object extraction,
or guaranteed fidelity. PPTX numeric slide-part order may differ from
presentation order. Verify extracted content before using it as evidence.
The index stores extracted text only, not the original file. Schema 2 added
source_format and original_sha256; existing text sources migrate in place,
with their existing digest as original_sha256. The SHA-256 field is the
digest of extracted UTF-8 bytes; Unicode offsets refer to that extracted
text, not file bytes or page coordinates. New Studio source and excerpt
cards show both digests for document sources. PDF, word processing and slide imports remain local operator operations.
Workbooks have an additional opt-in Studio path described below.
Back up trusted stores before upgrading; schema-1/2 tools refuse schema-3 databases. Older schema-1 and schema-2 databases migrate in place.

## Workbooks

Use a reviewed XLSX or ODS file. Keep the original in your own archive.
A preview prints JSON containing the extracted cells and both hashes without
opening or modifying the index. Use an exact, case-sensitive sheet name.
Omitting it includes all worksheets. Hidden sheets, filtered rows and hidden
columns may contain confidential values. Check the preview carefully.

```sh
python3 tools/knowledge_import.py --preview --sheet "Survey" survey.xlsx
python3 tools/knowledge_import.py --store ./knowledge --sheet "Survey" survey "Survey results" survey.xlsx
python3 tools/knowledge_import.py --store ./knowledge costs "Costs" costs.ods
python3 tools/knowledge_index.py --store ./knowledge search "Torino" --source survey
```

A hit such as `"Survey"!A4 = "Torino" | "Survey"!AA4 [cached] = "70"`
identifies cells in the same row. Each excerpt is one row or part of a wide
row. A long cell continues with its address and `+=`. Unicode offsets and
the text digest refer to this normalized representation. A search in one
source uses lexical scoring by default. Managed chat can also rank extracted rows by vector similarity. The index does no aggregation or
spreadsheet arithmetic.

Supported inputs include ordinary XLSX worksheet relations, shared and inline
strings, and ODS table rows with repeated cells and rows. The importer limits
each workbook to 128 sheets with at most 1,048,576 rows and 16,384 columns
each. Whitespace is normalized. XLSX uses stored values, so dates may be
numbers and formats may differ. ODS prefers paragraph text over raw values.
Formula expressions are never evaluated. A saved result carries the marker
`[cached]` and may be stale or a placeholder. Missing results may leave no
searchable value. Check critical values in the original workbook. Charts,
legacy XLS, external targets, macros and formatting are outside this preview.

### Studio workbook preview

Enable the local Knowledge service above and set
`STRATO_KNOWLEDGE_SHEETS=1` before starting it. This switch is independent of
web import. Only use reviewed files from a trusted operator. Under **Knowledge →
Spreadsheet source**, select a file up to 1 MiB, optionally enter the exact
sheet name and choose **Preview cells**. The whole workbook goes to the local
service even with a sheet filter. To avoid sending other sheets, export the
desired sheet to a separate workbook first. Inspect the text, enter the
logical ID and label and choose **Index reviewed cells**. Changing the file
or sheet clears the preview. Clear the form or disconnect to discard it.
The operator CLI allows a 16 MiB file. Both paths cap output at 256 KiB.

Authenticated POST operations under `/api/v1/knowledge/` are disabled by
default. `preview-sheet` accepts exactly `format` (xlsx or ods), `sheet`
(empty for all) and `data` (canonical Base64 of the workbook). It returns
text, source_format, original_sha256 and sha256. `ingest-sheet` accepts
the same input plus id, label and both digests. It re-extracts and verifies
both digests before replacing the source. The hashes check consistency and
do not prove human review. The per-request subprocess limits address
space to 384 MiB on Linux. On macOS, existing virtual mappings count
toward the limit, so the process can grow by at most 384 MiB beyond
its initial mappings. A stricter inherited ceiling wins. Failure to
apply the limits aborts the operation. The CPU budget is eight seconds
and the wall deadline is 15 seconds. There is no
parser sandbox. No file paths, external resource fetch, macro execution or
retention of workbook bytes. The existing schema 3 is unchanged. Update
server and Studio together before importing the new source formats.

## Public HTTP(S) pages as persistent knowledge (explicit opt-in)

A plain UTF-8 text file remains a first-class knowledge source: load it in
Studio and submit the text, or use knowledge_index.py ingest. For a public
web page the trusted operator may activate a separate exact hostname allowlist
in the control service environment:

```sh
export STRATO_KNOWLEDGE_WEB_HOSTS=example.org,docs.example.org
# Start/restart the enabled local knowledge control service with this variable.
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org page "Reviewed page" https://example.org/article
```

The packaged script is /usr/share/stratotensor/tools/knowledge_web.py.
In Studio, connect to Knowledge with its distinct credential; when enabled,
the Public HTTP(S) page form accepts source ID, label and URL. Submit
**Fetch and index page**, then inspect retrieved excerpts before selecting
context for a conversation. Choose **Refresh page** on a saved page and confirm the displayed final URL.
**Reload source list** only rereads the local database. A rejected fetch leaves the
old source intact. The optional fixed POST /api/v1/knowledge/ingest-url route
accepts exactly id, label and url, with the same credential, Origin and
single-operation limits; disabled unless the operator sets the allowlist.

The fetcher makes a single GET (up to three validated redirects), accepts
text/html or text/plain in UTF-8/ASCII and explicitly typed PDF, DOCX,
PPTX, ODT and ODP documents. The local operator CLI also accepts XLSX
and ODS. Account and HTTP users must use the separate workbook preview
and digest confirmation. PDF requires /usr/bin/pdftotext. Missing parsers,
unknown media types and invalid documents fail before indexing. Automatic
chat search keeps its text and HTML restriction. All imports use identity
encoding with 2 MiB
response and 256 KiB extracted text limits plus a 12-second fetch deadline.
HTML is parsed as text; scripts, styles, embedded resources and navigation
links are not executed or fetched. It does not render JavaScript sites,
authenticate, crawl, use proxies, send cookies or retrieve private/intranet
addresses. Exact lowercase ASCII DNS hosts only; standard ports, public
IPv4 unicast resolution checked and pinned to the socket on every hop,
TLS certificate validation for HTTPS, no HTTPS downgrade. Any private
answer blocks the fetch. Prefer HTTPS; HTTP is unauthenticated and may
be altered in transit. IPv6-only and non-UTF-8 pages are not yet supported.
The allowlist is not a network sandbox; use an egress firewall and trusted
DNS/parser environment. Do not enter credentials, tokens or secret query
parameters in URLs.

Schema 3 adds the canonical final URL to the source record. The original
SHA-256 hashes the HTTP response body after transfer framing, while the
existing SHA-256 and Unicode offsets refer to indexed text. The URL and
digests appear as inert text in source and excerpt cards; no automatic
external links are followed. New imports retain original bytes with the indexed source. Refresh is manual.
Review authorized content before indexing and check excerpts afterwards.
Page layout and extraction completeness are not guaranteed.

### Refresh a saved page

```sh
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org --refresh page
```

Studio sends authenticated POST `/api/v1/knowledge/refresh-url` with
`{"id":"page","revision":"…"}`. Use the 64-character revision returned
by `list`. This digest covers the ID, label, extracted and original hashes
and final URL. The server reads the stored final URL and checks the current
allowlist and redirect policy again. It checks the reviewed version before
fetching and again inside the write transaction. A missing or changed source
returns HTTP 409. Reload the list and review it before retrying.
The CLI reads the current version at invocation. Unchanged pages keep
their existing chunks. A successful update replaces the indexed snapshot.
No previous versions are archived. To revisit an original redirect or change
the address, explicitly import the desired URL under the same ID.
