#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Local operator-only persistent lexical index preview. No network, model,
automatic prompt injection, shell execution or retrieval of arbitrary paths."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

MAX_SOURCE = 256 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_DOCUMENTS = 256
CHUNK = 1200
STEP = 1000
APPLICATION_ID = 0x53544B31  # STK1
SCHEMA = 3
SOURCE_FORMATS = frozenset({"text", "pdf", "docx", "pptx", "odt", "odp", "xlsx", "ods", "web"})


def private_store(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=False, exist_ok=True)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("store must be a private operator-owned directory (0700)")
    db = path / "knowledge.sqlite3"
    try:
        fd = os.open(db, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    except FileExistsError:
        pass
    s = db.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077 or s.st_nlink != 1:
        raise ValueError("index must be an operator-owned private regular file (0600)")
    return db


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", value):
        raise ValueError("invalid logical source ID")
    return value


def checked_name(value):
    if not isinstance(value, str) or not 1 <= len(value.encode("utf-8")) <= 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("invalid source label")
    return value


def decode(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_SOURCE:
        raise ValueError("source size out of bounds")
    text = raw.decode("utf-8", errors="strict")
    if "\x00" in text or not text.strip():
        raise ValueError("text must be nonempty UTF-8 without NUL")
    return text


def chunks(text):
    for i, start in enumerate(range(0, len(text), STEP)):
        piece = text[start:start + CHUNK]
        if piece.strip():
            yield i, start, start + len(piece), piece
        if start + CHUNK >= len(text):
            break


def spreadsheet_chunks(text):
    start = 0
    for ordinal, record in enumerate(text.split("\n")):
        if record:
            if len(record) >= CHUNK:
                raise ValueError("oversized spreadsheet record")
            yield ordinal, start, start + len(record), record
        start += len(record) + 1


def query_expression(query):
    if not isinstance(query, str) or not 1 <= len(query.encode("utf-8")) <= 1000:
        raise ValueError("query size out of bounds")
    # Quote literal terms rather than letting an untrusted query become FTS
    # grammar. Dedup and bound before BM25; no SQL interpolation.
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.lower(), flags=re.UNICODE)))
    if len(terms) > 16 or any(len(x) > 64 for x in terms):
        raise ValueError("query term limit")
    return " OR ".join('"' + term + '"' for term in terms)


class SourceChanged(ValueError):
    """The reviewed source is no longer the one stored under this ID."""


def web_revision(source_id, label, sha, original, url):
    fields = [source_id, label, sha, original, url]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=True).encode("ascii")).hexdigest()


class KnowledgeIndex:
    def __init__(self, directory, *, managed=False, upgrade=False):
        db = private_store(directory)
        self.conn = sqlite3.connect(db, timeout=5, isolation_level=None)
        try:
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute("PRAGMA trusted_schema=OFF")
            self.conn.execute("PRAGMA journal_mode=DELETE")
            self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("PRAGMA secure_delete=ON")
            self.conn.execute("PRAGMA temp_store=MEMORY")
            self.conn.execute("BEGIN IMMEDIATE")
            application = self.conn.execute("PRAGMA application_id").fetchone()[0]
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            if managed or upgrade:
                if application != APPLICATION_ID or version != (4 if upgrade else 5):
                    raise ValueError("bootstrap accounts before starting the managed service")
            elif application == 0 and version == 0:
                if self.conn.execute("SELECT COUNT(*) FROM sqlite_schema").fetchone()[0]:
                    raise ValueError("refusing unrelated SQLite database")
                self.conn.execute("CREATE TABLE sources (id TEXT PRIMARY KEY, label TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>0), source_format TEXT NOT NULL, original_sha TEXT NOT NULL, source_url TEXT NOT NULL) WITHOUT ROWID")
                self.conn.execute("CREATE VIRTUAL TABLE chunks USING fts5(source_id UNINDEXED, ordinal UNINDEXED, lo UNINDEXED, hi UNINDEXED, text, tokenize='unicode61 remove_diacritics 2')")
                self.conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                self.conn.execute(f"PRAGMA user_version={SCHEMA}")
            elif application == APPLICATION_ID and version in (1, 2):
                if version == 1:
                    self.conn.execute("ALTER TABLE sources ADD COLUMN source_format TEXT NOT NULL DEFAULT 'text'")
                    self.conn.execute("ALTER TABLE sources ADD COLUMN original_sha TEXT NOT NULL DEFAULT ''")
                    self.conn.execute("UPDATE sources SET original_sha=sha")
                self.conn.execute("ALTER TABLE sources ADD COLUMN source_url TEXT NOT NULL DEFAULT ''")
                self.conn.execute(f"PRAGMA user_version={SCHEMA}")
            elif application != APPLICATION_ID or version != SCHEMA:
                raise ValueError("unknown index schema")
            self.conn.execute("CREATE TABLE IF NOT EXISTS originals(doc TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,data BLOB NOT NULL)")
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.close()
            raise

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def ingest(self, source_id, label, raw, *, source_format="text", original_sha256=None, source_url="", expected_revision=None, original=None):
        source_id, label = checked_id(source_id), checked_name(label)
        text = decode(raw)
        digest = hashlib.sha256(raw).hexdigest()
        if not isinstance(source_format, str) or source_format not in SOURCE_FORMATS:
            raise ValueError("unsupported source format")
        if source_format == "text":
            if original_sha256 is not None and original_sha256 != digest:
                raise ValueError("text source digest mismatch")
            original_sha256 = digest
        if not isinstance(original_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", original_sha256):
            raise ValueError("invalid original digest")
        if source_format == "text":
            original = raw
        if original is not None and (not isinstance(original,bytes) or not 1<=len(original)<=16*1024**2
                                     or hashlib.sha256(original).hexdigest()!=original_sha256):
            raise ValueError("invalid original")
        if source_format == "web":
            if not isinstance(source_url, str) or not 1 <= len(source_url) <= 2048:
                raise ValueError("invalid web source URL")
            # The fetcher supplies canonical URLs; validate at the storage boundary too.
            from urllib.parse import urlsplit
            from knowledge_web import checked_url
            if checked_url(source_url, {urlsplit(source_url).hostname}) != source_url:
                raise ValueError("invalid web source URL")
        elif source_url != "":
            raise ValueError("non-web source URL")
        provenance = dict(source_format=source_format, original_sha256=original_sha256, source_url=source_url)
        rows = list(spreadsheet_chunks(text) if source_format in ("xlsx", "ods") else chunks(text))
        self.conn.execute("SAVEPOINT source_change")
        try:
            old = self.conn.execute("SELECT sha,size,label,source_format,original_sha,source_url FROM sources WHERE id=?", (source_id,)).fetchone()
            if expected_revision is not None:
                # Match the entire reviewed version under the write lock, even
                # on an idempotent update. Never recreate a deleted source.
                if (not old or old[3] != "web" or source_format != "web" or
                        web_revision(source_id, old[2], old[0], old[4], old[5]) != expected_revision):
                    raise SourceChanged("web source changed")
            count, size = self.conn.execute("SELECT COUNT(*),COALESCE(SUM(size),0) FROM sources").fetchone()
            if count + (old is None) > MAX_DOCUMENTS or size - (old[1] if old else 0) + len(raw) > MAX_TOTAL:
                raise ValueError("index quota exceeded")
            if old and old[0] == digest and old[2:] == (label,source_format,original_sha256,source_url):
                if original is not None:
                    self.conn.execute("INSERT OR REPLACE INTO originals VALUES(?,?)",(source_id,original))
                self.conn.execute("RELEASE source_change")
                return {"id":source_id, "sha256":digest, "changed":False,"chunks":len(rows),**provenance}
            self.conn.execute("DELETE FROM chunks WHERE source_id=?", (source_id,))
            self.conn.execute("INSERT INTO sources(id,label,sha,size,source_format,original_sha,source_url) VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET label=excluded.label,sha=excluded.sha,size=excluded.size,source_format=excluded.source_format,original_sha=excluded.original_sha,source_url=excluded.source_url",
                              (source_id,label,digest,len(raw),source_format,original_sha256,source_url))
            self.conn.execute("DELETE FROM originals WHERE doc=?",(source_id,))
            if original is not None:
                self.conn.execute("INSERT INTO originals VALUES(?,?)",(source_id,original))
            self.conn.executemany("INSERT INTO chunks(source_id,ordinal,lo,hi,text) VALUES (?,?,?,?,?)",
                                  ((source_id,*row) for row in rows))
            self.conn.execute("RELEASE source_change")
            return {"id":source_id,"sha256":digest,"changed":True,"chunks":len(rows),**provenance}
        except BaseException:
            self.conn.execute("ROLLBACK TO source_change")
            self.conn.execute("RELEASE source_change")
            raise

    def search(self, query, limit=5, *, source_id=None, permitted=None):
        if source_id is not None:
            checked_id(source_id)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("result limit")
        expr = query_expression(query)
        if not expr:
            return []
        columns = """s.id,s.label,s.sha,c.ordinal,c.lo,c.hi,c.text,{},s.source_format,s.original_sha,s.source_url"""
        if permitted is None:
            rows = self.conn.execute("SELECT " + columns.format("bm25(chunks)") + """
                FROM chunks AS c JOIN sources AS s ON s.id=c.source_id
                WHERE chunks MATCH ? AND (? IS NULL OR s.id = ?)
                ORDER BY bm25(chunks),s.id,c.ordinal LIMIT ?""", (expr, source_id, source_id, limit)).fetchall()
        else:
            # FTS5 computes BM25 statistics over its whole table, even with a
            # WHERE on source_id. Build postings for this authorization snapshot
            # only. Keep the original text in the source table and use its rowids.
            ids = sorted({x for x in permitted if source_id is None or x == source_id})
            if not ids:
                return []
            self.conn.execute("""CREATE VIRTUAL TABLE temp.scoped
                USING fts5(text, content='', tokenize='unicode61 remove_diacritics 2')""")
            try:
                marks = ",".join("?" for _ in ids)
                self.conn.execute(f"""INSERT INTO temp.scoped(rowid,text)
                    SELECT rowid,text FROM chunks WHERE source_id IN ({marks})""", ids)
                rows = self.conn.execute("SELECT " + columns.format("bm25(scoped)") + """
                    FROM temp.scoped JOIN chunks c ON c.rowid=scoped.rowid JOIN sources s ON s.id=c.source_id
                    WHERE scoped MATCH ? ORDER BY bm25(scoped),s.id,c.ordinal LIMIT ?""", (expr, limit)).fetchall()
            finally:
                self.conn.execute("DROP TABLE temp.scoped")
        return [dict(source_id=a,label=b,sha256=c,chunk=d,start=e,end=f,text=g,bm25=h,
                     offset_unit="unicode-code-points",source_format=i,original_sha256=j,source_url=k) for a,b,c,d,e,f,g,h,i,j,k in rows]

    def list(self):
        sources = []
        for a,b,c,d,e,f,g in self.conn.execute("SELECT id,label,sha,size,source_format,original_sha,source_url FROM sources ORDER BY id"):
            source = dict(id=a,label=b,sha256=c,size_bytes=d,source_format=e,original_sha256=f,source_url=g)
            if e == "web":
                source["revision"] = web_revision(a,b,c,f,g)
            sources.append(source)
        return sources

    def web_source(self, source_id, revision=None):
        row = self.conn.execute(
            "SELECT label,sha,original_sha,source_url FROM sources WHERE id=? AND source_format='web'",
            (checked_id(source_id),)).fetchone()
        if row is None:
            raise SourceChanged("web source missing")
        current = web_revision(source_id, *row)
        if revision is not None and revision != current:
            raise SourceChanged("web source changed")
        return row[0], row[3], current

    def delete(self, source_id):
        source_id=checked_id(source_id)
        self.conn.execute("SAVEPOINT source_change")
        try:
            self.conn.execute("DELETE FROM chunks WHERE source_id=?", (source_id,))
            removed=self.conn.execute("DELETE FROM sources WHERE id=?", (source_id,)).rowcount==1
            self.conn.execute("RELEASE source_change")
            return removed
        except BaseException:
            self.conn.execute("ROLLBACK TO source_change")
            self.conn.execute("RELEASE source_change")
            raise


def read_source(filename):
    if filename == "-":
        return sys.stdin.buffer.read(MAX_SOURCE + 1)
    fd = os.open(filename,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or not 1 <= s.st_size <= MAX_SOURCE:
            raise ValueError("source must be a bounded regular file")
        return f.read(MAX_SOURCE+1)


def require_operator_plugin():
    if os.environ.get("STRATO_RAG")!="1":
        raise ValueError("Enable STRATO_RAG for operator access")
    from workspace_store import rag
    rag()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",required=True,type=Path)
    p=parser.add_subparsers(dest="action",required=True)
    add=p.add_parser("ingest");add.add_argument("id");add.add_argument("label");add.add_argument("file")
    search=p.add_parser("search");search.add_argument("query");search.add_argument("--limit",type=int,default=5)
    search.add_argument("--source", help="restrict results to one logical source ID")
    p.add_parser("list")
    delete=p.add_parser("delete");delete.add_argument("id")
    args=parser.parse_args()
    try:
        require_operator_plugin()
        with KnowledgeIndex(args.store) as idx:
            if args.action=="ingest":
                result=idx.ingest(args.id,args.label,read_source(args.file))
            elif args.action=="search":
                result=idx.search(args.query,args.limit,source_id=args.source)
            elif args.action=="list":
                result=idx.list()
            else:
                result={"deleted":idx.delete(args.id)}
        print(json.dumps(result,ensure_ascii=True,allow_nan=False))
        return 0
    except (ValueError,OSError,sqlite3.Error):
        print("Knowledge index operation rejected or unavailable.",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
