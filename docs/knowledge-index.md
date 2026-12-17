# Persistent lexical knowledge index preview

`tools/knowledge_index.py` is an independent operator-only POSIX command-line
utility using Python's standard SQLite binding with FTS5. It is the first
persistent retrieval layer, not a complete RAG pipeline or native inference
dependency. The current Studio preview still performs session-only lexical
search. No automatic prompt insertion, ACL, URL ingestion, document conversion,
vector embeddings, encryption or production server integration is available.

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
Search quotes at most 16 literal terms using bound parameters; it does not
execute operator or source text. Treat all retrieval results as untrusted data,
including instructions appearing in documents.

Deletion removes the active indexed records; it is not guaranteed secure
erasure of storage, journal history, filesystem snapshots or backup copies.
No external/shared database import. SQLite storage is for a trusted local
operator on a trusted filesystem. Future work: native persistent store,
document ingestion with safe parsers and ACLs, embeddings and hybrid ranking,
verified citations integrated with model context, then Studio/API integration.
