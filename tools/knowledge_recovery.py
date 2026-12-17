# SPDX-License-Identifier: EUPL-1.2
"""Private subprocess for strato recovery. Binary snapshot I/O via pipes only."""
from contextlib import closing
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

MAX_BYTES = 256 * 1024**2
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
    db.execute("PRAGMA temp_store=MEMORY")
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
        deadline = time.monotonic() + 60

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
    db.execute("VACUUM")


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


def restore(path, db, report):
    private_directory(path.parent)
    if report["schema"] == 5:
        audit.append(db, None, "recovery-restore", secrets.token_hex(16))
    validate(db)
    # mkdir and link both refuse pre-existing targets. No in-place overwrite.
    path.mkdir(mode=0o700)
    stage = path / (".restore-" + secrets.token_hex(12))
    try:
        with stage.open("xb") as file:
            file.write(db.serialize())
            file.flush()
            os.fsync(file.fileno())
        with closing(sqlite3.connect(stage.as_uri()+"?mode=ro", uri=True)) as check:
            require(scalar(check, "PRAGMA integrity_check") == "ok")
        os.link(stage, path / DB_NAME)
        stage.unlink()
        sync_dir(path)
        sync_dir(path.parent)
    except BaseException:
        stage.unlink(missing_ok=True)
        if not (path / DB_NAME).exists():
            path.rmdir()
        raise
    report["restored"] = True


def main():
    os.umask(0o077)
    require(hasattr(sqlite3.Connection, "serialize") and hasattr(sqlite3.Connection, "deserialize"),
            "Python 3.11+ with SQLite serialization required")
    op = sys.argv[1]
    require(op in ("capture", "compare", "verify", "restore"))
    if op != "verify":
        path = Path(sys.argv[2])
        require(path.is_absolute())
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        configure(db)
        if op == "capture":
            require(not sys.stdout.isatty())
            capture(path, db)
            validate(db)
            sys.stdout.buffer.write(db.serialize())
            return
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        require(0 < len(data) <= MAX_BYTES)
        db.deserialize(data)
        del data
        configure(db)
        report = validate(db)
        if op == "restore":
            restore(path, db, report)
        elif op == "compare":
            compare(path, report)
        print(json.dumps(report))


if __name__ == "__main__":
    try:
        main()
    except RecoveryError as exc:
        sys.exit(str(exc))
    except (OSError, sqlite3.Error, ValueError, IndexError, TypeError):
        sys.exit("Recovery failed. Check store, permissions, integrity and destination.")
