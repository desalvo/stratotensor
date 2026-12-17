# SPDX-License-Identifier: EUPL-1.2
"""Account-scoped storage with reservation before each upload."""
import base64
import hashlib
import re
import secrets
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
import zlib

GB = 1_000_000_000
BLOCK = 512 * 1024
DDL = """
CREATE TABLE IF NOT EXISTS quotas(uid INTEGER PRIMARY KEY REFERENCES accounts ON DELETE CASCADE,gb INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY,uid INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
 name TEXT NOT NULL,size INTEGER NOT NULL,received INTEGER NOT NULL,created INTEGER NOT NULL,sha TEXT);
CREATE INDEX IF NOT EXISTS library_user ON library(uid);
CREATE TABLE IF NOT EXISTS parts(file TEXT NOT NULL REFERENCES library ON DELETE CASCADE,
 offset INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(file,offset))
"""


def usage(db, uid):
    row = db.execute("SELECT gb FROM quotas WHERE uid=?", (uid,)).fetchone()
    used, reserved = db.execute("""SELECT coalesce(sum(CASE WHEN sha IS NOT NULL THEN size ELSE 0 END),0),
        coalesce(sum(CASE WHEN sha IS NULL THEN size ELSE 0 END),0) FROM library WHERE uid=?""",(uid,)).fetchone()
    return dict(gb=row[0] if row else 5,used=used,reserved=reserved)


def headroom(db):
    # Reusable pages are already allocated on this volume. Leave 5% for
    # SQLite bookkeeping and small writes, even on a dedicated volume.
    path = db.execute("PRAGMA database_list").fetchone()[2]
    free = shutil.disk_usage(path).free
    pages = db.execute("PRAGMA freelist_count").fetchone()[0]
    page_size = db.execute("PRAGMA page_size").fetchone()[0]
    return (free + pages * page_size) * 95 // 100


def capacity(db):
    # Caller holds BEGIN IMMEDIATE. Count disabled owners until deletion.
    # An upload is committed for its full declared size, but only bytes
    # already written no longer need space on the volume.
    committed, received = db.execute("""
        SELECT coalesce(sum(max(coalesce(q.gb,5)*?,coalesce(f.allocated,0))),0),
               coalesce(sum(f.written),0)
          FROM accounts a LEFT JOIN quotas q USING(uid)
          LEFT JOIN (SELECT uid,sum(size) allocated,sum(received) written
                       FROM library GROUP BY uid) f USING(uid)
         WHERE a.status!='pending'""", (GB,)).fetchone()
    available = headroom(db)
    return dict(committed=committed, written=received, available=available,
                remaining=available+received-committed)


def ensure_capacity(db):
    from accounts import Denied
    if capacity(db)["remaining"] < 0:
        raise Denied("capacity")


def digest(db, identifier, expected):
    sha = hashlib.sha256()
    pos = 0
    for offset, raw in db.execute("SELECT offset,data FROM parts WHERE file=? ORDER BY offset",(identifier,)):
        if pos != offset:
            raise ValueError("invalid sequence")
        sha.update(raw)
        pos += len(raw)
    if pos != expected:
        raise ValueError("invalid upload")
    return sha.hexdigest()


def filename(name):
    if (not isinstance(name,str) or not name.strip() or len(name.encode())>200 or name.startswith(".")
            or re.search(r'[/\\:\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]',name)):
        raise ValueError("invalid filename")
    return name


def handle(db, actor, action, data, now):
    from accounts import fields, one, Denied
    from workspace_store import identifier
    uid = actor["uid"]
    if action=="quota":
        if actor["role"]!="admin":
            raise Denied()
        fields(data,("name","gb"))
        other,status=one(db,"SELECT uid,status FROM accounts WHERE name=?",(data["name"],))
        gb=data["gb"]
        if type(gb) is not int or not 1<=gb<=10000:
            raise ValueError("invalid quota")
        previous = usage(db,other)["gb"]
        db.execute("INSERT OR REPLACE INTO quotas VALUES(?,?)",(other,gb))
        if gb > previous and status != "pending":
            ensure_capacity(db)
        return usage(db,other)
    if action=="list":
        fields(data,(),("before",))
        before=data.get("before",2**63-1)
        if type(before) is not int or not 1<=before<2**63:
            raise ValueError("invalid cursor")
        rows=db.execute("""SELECT rowid AS cursor,id,name,size,created,sha FROM library
            WHERE uid=? AND sha IS NOT NULL AND rowid<? ORDER BY rowid DESC LIMIT 51""",(uid,before)).fetchall()
        return dict(**usage(db,uid),files=[dict(r) for r in rows[:50]],before=rows[49][0] if len(rows)>50 else None)
    if action in ("begin","save"):
        source=None
        if action=="save":
            fields(data,("id",))
            source=one(db,"SELECT f.* FROM outputs f JOIN chats c ON c.id=f.chat WHERE c.uid=? AND f.id=?",
                       (uid,identifier(data["id"])))
            name,size=source["name"],source["size"]
        else:
            fields(data,("name","size"))
            name,size=filename(data["name"]),data["size"]
        capacity=usage(db,uid)
        if type(size) is not int or size<1:
            raise ValueError("invalid file size")
        if size+capacity["used"]+capacity["reserved"]>capacity["gb"]*GB:
            raise Denied("quota")
        ident=secrets.token_hex(16)
        db.execute("INSERT INTO library VALUES(?,?,?,?,?,?,?)",
                   (ident,uid,name,size,size if source else 0,now,source["sha"] if source else None))
        if source:
            for start in range(0,size,BLOCK):
                db.execute("INSERT INTO parts VALUES(?,?,?)",(ident,start,source["data"][start:start+BLOCK]))
        return dict(id=ident,block=BLOCK)
    fields(data,("id","offset","data") if action=="append" else ("id","offset") if action=="read" else ("id",))
    ident=identifier(data["id"])
    row=one(db,"SELECT * FROM library WHERE id=? AND uid=?",(ident,uid))
    if action=="context" and row["sha"]:
        if row["size"]>16*1024**2:
            raise ValueError("context file too large")
        raw=b"".join(r[0] for r in db.execute("SELECT data FROM parts WHERE file=? ORDER BY offset",(ident,)))
        extension=row["name"].rsplit(".",1)[-1].lower()
        from knowledge_import import extract_pdf,extract_zip
        try:
            if extension=="pdf":
                raw=extract_pdf(raw)
            elif extension in ("docx","pptx","xlsx","odt","odp","ods"):
                raw=extract_zip(raw,extension)
            elif extension not in ("txt","md","log","json","csv","html"):
                raise ValueError("unsupported format")
        except FileNotFoundError as exc:
            raise Denied("parser-missing") from exc
        except (zipfile.BadZipFile, ET.ParseError, subprocess.SubprocessError, zlib.error,
                LookupError, RuntimeError, OverflowError) as exc:
            raise ValueError("invalid or unsupported document") from exc
        return dict(text=raw.decode("utf-8-sig")[:50000])
    if action=="delete":
        db.execute("DELETE FROM library WHERE id=?",(ident,))
        return {}
    if action in ("append","read"):
        pos=data["offset"]
        if type(pos) is not int or pos<0 or pos>=row["size"] or pos%BLOCK:
            raise ValueError("invalid offset")
        if action=="read" and row["sha"]:
            raw=one(db,"SELECT data FROM parts WHERE file=? AND offset=?",(ident,pos))[0]
            return dict(data=base64.b64encode(raw).decode(),offset=pos+len(raw),sha=row["sha"],size=row["size"])
        if action=="append" and not row["sha"] and pos==row["received"] and isinstance(data["data"],str):
            raw=base64.b64decode(data["data"],validate=True)
            if len(raw)!=min(BLOCK,row["size"]-pos):
                raise ValueError("invalid block")
            db.execute("INSERT INTO parts VALUES(?,?,?)",(ident,pos,raw))
            db.execute("UPDATE library SET received=received+?,created=? WHERE id=?",(len(raw),now,ident))
            return dict(offset=pos+len(raw))
    if action=="finish" and not row["sha"] and row["received"]==row["size"]:
        sha=digest(db,ident,row["size"])
        db.execute("UPDATE library SET sha=? WHERE id=?",(sha,ident))
        return dict(id=ident,sha=sha)
    raise Denied("missing")
