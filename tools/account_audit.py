# SPDX-License-Identifier: EUPL-1.2
"""Transactional application audit. Never serialize request or response bodies."""
import hashlib
import json
import os
import re
import time

MAX_EVENTS = 50000
ZERO = "0" * 64
FIELDS = ("seq", "at", "actor_id", "actor", "action", "target", "outcome", "detail", "previous")
RESULTS = {"ok", "denied", "invalid", "conflict", "limited", "failure", "authorized"}
LABEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}")


def install(db):
    db.execute("""CREATE TABLE audit_events(
        seq INTEGER PRIMARY KEY, at INTEGER NOT NULL, actor_id INTEGER, actor TEXT,
        action TEXT NOT NULL, target TEXT, outcome TEXT NOT NULL, detail TEXT NOT NULL,
        previous TEXT NOT NULL, checksum TEXT NOT NULL)""")
    db.execute("CREATE INDEX audit_date ON audit_events(at)")
    db.execute("CREATE INDEX audit_actor ON audit_events(actor,seq)")
    db.execute("CREATE INDEX audit_action ON audit_events(action,seq)")
    db.execute("""CREATE TABLE audit_state(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), anchor TEXT, last INTEGER, head TEXT)""")
    db.execute("INSERT INTO audit_state VALUES(1,?,0,?)", (ZERO, ZERO))


def checksum(values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def days():
    value = int(os.environ.get("STRATO_AUDIT_DAYS", "365"))
    if not 1 <= value <= 3650:
        raise ValueError("Invalid retention")
    return value


def append(db, actor, action, target=None, outcome="ok", detail=""):
    if not LABEL.fullmatch(action) or outcome not in RESULTS:
        raise ValueError("invalid audit metadata")
    if target is not None and (not isinstance(target, str) or not LABEL.fullmatch(target)):
        target = None
    anchor, last, head = db.execute("SELECT anchor,last,head FROM audit_state").fetchone()
    now, seq = int(time.time()), last + 1
    values = (seq, now, actor["uid"] if actor else None, actor["name"] if actor else None,
              action, target, outcome, detail, head)
    digest = checksum(values)
    db.execute("INSERT INTO audit_events VALUES(?,?,?,?,?,?,?,?,?,?)", (*values, digest))
    # Remove only a contiguous prefix. Anchor the first retained event.
    cutoff = now - days() * 86400
    old = db.execute("SELECT seq,checksum FROM audit_events WHERE seq<=? ORDER BY seq DESC LIMIT 1",
                     (seq - MAX_EVENTS,)).fetchone()
    if old:
        db.execute("DELETE FROM audit_events WHERE seq<=?", (old[0],))
        anchor = old[1]
    first = db.execute("SELECT at FROM audit_events ORDER BY seq LIMIT 1").fetchone()
    if first[0] < cutoff:
        start = db.execute("SELECT seq,previous FROM audit_events WHERE at>=? ORDER BY seq LIMIT 1",
                           (cutoff,)).fetchone()
        db.execute("DELETE FROM audit_events WHERE seq<?", (start[0],))
        anchor = start[1]
    db.execute("UPDATE audit_state SET anchor=?,last=?,head=?", (anchor, seq, digest))


def verify(db):
    previous, last, head = db.execute("SELECT anchor,last,head FROM audit_state").fetchone()
    count, current = 0, 0
    for row in db.execute("SELECT * FROM audit_events ORDER BY seq"):
        if (count and row[0] != current + 1) or row[-2] != previous or checksum(row[:-1]) != row[-1]:
            return dict(valid=False, checked=count, error_at=row[0])
        current, previous = row[0], row[-1]
        count += 1
    return dict(valid=current == last and previous == head, checked=count, head=head)


def read(db, data):
    if set(data) - {"actor", "action", "target", "outcome", "since", "until", "before", "limit"}:
        raise ValueError("invalid audit fields")
    limit = data.get("limit", 50)
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("invalid audit limit")
    filters, args = [], []
    for field in ("actor", "action", "target", "outcome"):
        if field in data:
            value = data[field]
            if not isinstance(value, str) or not LABEL.fullmatch(value):
                raise ValueError("invalid audit filter")
            filters.append(field + "=?")
            args.append(value)
    for key, expression in (("before", "seq<?"), ("since", "at>=?"), ("until", "at<?")):
        if key in data:
            if type(data[key]) is not int or not 0 <= data[key] < 2**63:
                raise ValueError("invalid audit range")
            filters.append(expression)
            args.append(data[key])
    where = " WHERE " + " AND ".join(filters) if filters else ""
    rows = db.execute("SELECT * FROM audit_events" + where + " ORDER BY seq DESC LIMIT ?",
                      (*args, limit+1)).fetchall()
    return dict(events=[dict(row) for row in rows[:limit]], before=rows[limit-1][0] if len(rows)>limit else None,
                days=days(), max_events=MAX_EVENTS)
