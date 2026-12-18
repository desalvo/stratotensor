# SPDX-License-Identifier: EUPL-1.2
"""Private subprocess for strato recovery. Binary snapshot I/O via pipes only."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import sys
import time

import account_audit as audit
from knowledge_index import APPLICATION_ID, MAX_DOCUMENTS, MAX_TOTAL

MAX_BYTES = 16 * 1024**4
DB_NAME = "knowledge.sqlite3"


class RecoveryError(Exception):
    pass


def require(condition, reason="Invalid recovery database"):
    if not condition:
        raise RecoveryError(reason)


def private_directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Expected a private operator-owned directory")


def configure(db):
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=FILE")
    db.execute("PRAGMA cache_size=-8192")
    db.execute("PRAGMA secure_delete=ON")


def scalar(db, sql):
    return db.execute(sql).fetchone()[0]


def schema(db):
    version = scalar(db, "PRAGMA user_version")
    require(scalar(db, "PRAGMA application_id") == APPLICATION_ID and version in (3, 4, 5),
            "Unsupported Knowledge store")
    require(scalar(db, "PRAGMA page_size") * scalar(db, "PRAGMA page_count") <= MAX_BYTES,
            "Database exceeds recovery limit")
    return version


def live(path, write=False):
    private_directory(path)
    file = path / DB_NAME
    info = file.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
            and info.st_nlink == 1 and 0 < info.st_size <= MAX_BYTES, "Invalid source database")
    mode = "rw" if write else "ro"
    return sqlite3.connect(file.as_uri() + "?mode=" + mode, uri=True, isolation_level=None)


def capture(path, db):
    with closing(live(path, write=True)) as src:
        configure(src)
        src.execute("BEGIN IMMEDIATE")
        if schema(src) == 5:
            require(audit.verify(src)["valid"], "Source audit chain is invalid")
            audit.append(src, None, "recovery-capture", secrets.token_hex(16))
        src.commit()
        deadline = time.monotonic() + 3600

        def progress(status, remaining, total):
            require(time.monotonic() < deadline, "Capture timed out")
            require(total * page_size <= MAX_BYTES, "Database exceeds recovery limit")

        page_size = scalar(src, "PRAGMA page_size")
        src.backup(db, pages=512, progress=progress, sleep=0.05)
    if schema(db) >= 4:
        db.execute("DELETE FROM sessions")
        db.execute("DELETE FROM attempts")
    db.execute("INSERT INTO chunks(chunks) VALUES('integrity-check')")
    # Compact only the copy. Remove obsolete FTS segments and unused pages.
    db.execute("INSERT INTO chunks(chunks) VALUES('rebuild')")
    if table(db,"training_jobs"):
        from training_jobs import pause
        pause(db)
    if table(db,"outputs"):
        from workspace_store import purge
        purge(db, int(time.time()))
        db.execute("UPDATE outputs SET access=NULL,share_hash=NULL,expires=NULL")
        db.execute("DELETE FROM chat_links")
        db.execute("DELETE FROM library WHERE sha IS NULL")
    if not table(db,"originals"):
        db.execute("CREATE TABLE originals(doc TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,data BLOB NOT NULL)")
    # Prior text-only indexes may be reconstructible from overlapping chunks.
    for ident, digest in db.execute("SELECT id,original_sha FROM sources LEFT JOIN originals ON id=doc WHERE doc IS NULL AND source_format='text'").fetchall():
        value = ""
        for lo, text in db.execute("SELECT lo,text FROM chunks WHERE source_id=? ORDER BY ordinal", (ident,)):
            if lo > len(value):
                break
            value = value[:lo] + text
        raw = value.encode()
        if hashlib.sha256(raw).hexdigest()==digest:
            db.execute("INSERT INTO originals VALUES(?,?)",(ident,raw))
    db.execute("VACUUM")


def table(db, name):
    return db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",(name,)).fetchone()


def files(db, result):
    count = 0
    if table(db,"originals"):
        for digest, blob in db.execute("SELECT original_sha,data FROM sources JOIN originals ON id=doc"):
            require(hashlib.sha256(blob).hexdigest()==digest, "Original digest mismatch")
            count += 1
    result.update(originals=count, missing_originals=result["documents"]-count)
    count = size = 0
    if table(db,"outputs"):
        for digest, length, blob in db.execute("SELECT sha,size,data FROM outputs"):
            require(length==len(blob) and hashlib.sha256(blob).hexdigest()==digest, "Sandbox digest mismatch")
            count += 1
            size += length
        require(not scalar(db, "SELECT EXISTS(SELECT 1 FROM chats c WHERE bytes!=(SELECT coalesce(sum(size),0) FROM outputs WHERE chat=c.id))"))
        require(not scalar(db,"SELECT count(*) FROM outputs WHERE share_hash IS NOT NULL"))
    result.update(sandbox_files=count, sandbox_bytes=size)
    if table(db, "training_jobs"):
        from training_jobs import checked
        require(not scalar(db, "SELECT count(*) FROM training_jobs WHERE status IN ('queued','running')"))
        cursor = db.execute("SELECT * FROM training_jobs")
        cursor.row_factory = sqlite3.Row
        for row in cursor:
            checked(row)
        result["training_jobs"] = scalar(db, "SELECT count(*) FROM training_jobs")
    if table(db, "memories"):
        from personal_memory import LIMIT, clean, identifier
        require(table(db, "memory_profiles"))
        require(not db.execute("SELECT 1 FROM memories GROUP BY uid HAVING count(*)>?", (LIMIT,)).fetchone())
        for ident, text in db.execute("SELECT id,text FROM memories"):
            require(identifier(ident) == ident and clean(text) == text, "Invalid personal memory")
        result["memories"] = scalar(db, "SELECT count(*) FROM memories")
    if table(db,"turn_context"):
        require(not scalar(db, """SELECT EXISTS(SELECT 1 FROM turn_context
            WHERE typeof(excerpts)!='integer' OR excerpts NOT BETWEEN 1 AND 3)"""), "Invalid excerpt count")
    if table(db,"document_exports"):
        require(not scalar(db, """SELECT EXISTS(SELECT 1 FROM document_exports e
            JOIN outputs o ON e.file=o.id JOIN turns first ON first.seq=e.first_turn
            JOIN turns last ON last.seq=e.last_turn WHERE first.chat!=o.chat OR last.chat!=o.chat
            OR first.seq>last.seq OR e.scope NOT IN ('reply','conversation')
            OR (e.scope='reply' AND first.seq!=last.seq))"""), "Invalid document lineage")
        result["document_exports"]=scalar(db,"SELECT count(*) FROM document_exports")
    if table(db,"library"):
        from personal_library import digest
        require(not scalar(db,"SELECT count(*) FROM chat_links"))
        for ident, length, sha in db.execute("SELECT id,size,sha FROM library"):
            require(sha and digest(db,ident,length)==sha,"Library digest mismatch")
        result.update(library_files=scalar(db,"SELECT count(*) FROM library"),
                      chats=scalar(db,"SELECT count(*) FROM chats"),turns=scalar(db,"SELECT count(*) FROM turns"))


def validate(db):
    version = schema(db)
    require(scalar(db, "PRAGMA integrity_check") == "ok", "Database integrity check failed")
    require(db.execute("PRAGMA foreign_key_check").fetchone() is None, "Broken foreign keys")
    db.execute("INSERT INTO chunks(chunks) VALUES('integrity-check')")
    docs, size = db.execute("SELECT count(*), coalesce(sum(size),0) FROM sources").fetchone()
    require(docs <= MAX_DOCUMENTS and size <= MAX_TOTAL)
    require(not scalar(db, "SELECT EXISTS(SELECT 1 FROM chunks c LEFT JOIN sources s "
                           "ON c.source_id=s.id WHERE s.id IS NULL)"))
    result = dict(schema=version, documents=docs, extracted_bytes=size)
    if version >= 4:
        require(not scalar(db, "SELECT count(*) FROM sessions") and not scalar(db, "SELECT count(*) FROM attempts"))
        require(scalar(db, "SELECT count(*) FROM owners") == docs, "Missing document owners")
        require(scalar(db, "SELECT count(*) FROM accounts WHERE provider='local' "
                           "AND role='admin' AND status='active'") > 0, "Missing local administrator")
        result.update(users=scalar(db, "SELECT count(*) FROM accounts"),
                      groups=scalar(db, "SELECT count(*) FROM teams"))
    if version == 5:
        require(scalar(db, "SELECT count(*) FROM accounts WHERE name='admin' AND subject='admin' "
                           "AND role='admin' AND status='active' AND provider='local'") == 1)
        require(scalar(db, "SELECT count(*) FROM sqlite_schema WHERE type='trigger' "
                           "AND name IN ('keep_admin','keep_admin_identity')") == 2)
        require(audit.verify(db)["valid"], "Backup audit chain is invalid")
        seq, head = db.execute("SELECT last,head FROM audit_state").fetchone()
        require(seq > 0)
        result.update(audit_sequence=seq, audit_head=head)
    files(db, result)
    return result


def compare(path, report):
    require(report["schema"] == 5, "Audit comparison requires schema 5")
    with closing(live(path)) as current:
        current.execute("PRAGMA trusted_schema=OFF")
        current.execute("BEGIN")
        require(schema(current) == 5 and audit.verify(current)["valid"], "Live audit chain is invalid")
        seq = report["audit_sequence"]
        last, anchor = current.execute("SELECT last,anchor FROM audit_state").fetchone()
        require(last >= seq, "Live audit precedes backup")
        first = scalar(current, "SELECT min(seq) FROM audit_events")
        require(first is not None and seq >= first - 1, "Audit comparison outside retention window")
        digest = anchor if seq == first - 1 else current.execute(
            "SELECT checksum FROM audit_events WHERE seq=?", (seq,)).fetchone()[0]
        require(digest == report["audit_head"], "Audit histories diverge")
        report.update(continuity=True, live_sequence=last)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    os.umask(0o077)
    op, stage = sys.argv[1], Path(sys.argv[2])
    require(op in ("capture", "compare", "verify", "restore"))
    private_directory(stage.parent)
    if op != "verify":
        path = Path(sys.argv[3])
        require(path.is_absolute())
    if op == "capture":
        with stage.open("xb"):
            pass
    require(stage.lstat().st_size <= MAX_BYTES)
    with closing(sqlite3.connect(stage.as_uri()+"?mode=rw", uri=True, isolation_level=None)) as db:
        configure(db)
        if op == "capture":
            capture(path, db)
        report = validate(db)
        if op == "restore" and report["schema"]==5:
            db.execute("BEGIN IMMEDIATE")
            if table(db,"outputs"):
                from workspace_store import purge
                purge(db, int(time.time()))
            audit.append(db, None, "recovery-restore", secrets.token_hex(16))
            db.commit()
            files(db, report)
        if op == "compare":
            compare(path, report)
    if op == "restore":
        private_directory(path.parent)
        with stage.open("rb") as file:
            os.fsync(file.fileno())
        path.mkdir(mode=0o700)
        try:
            os.link(stage, path / DB_NAME)
        except BaseException:
            path.rmdir()
            raise
        stage.unlink()
        sync_dir(path)
        sync_dir(path.parent)
        report["restored"] = True
    print(json.dumps(report))


if __name__ == "__main__":
    try:
        main()
    except RecoveryError as exc:
        sys.exit(str(exc))
    except (OSError, sqlite3.Error, ValueError, IndexError, TypeError):
        sys.exit("Recovery failed. Check store, permissions, integrity and destination.")
