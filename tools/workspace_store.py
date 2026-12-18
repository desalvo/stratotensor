# SPDX-License-Identifier: EUPL-1.2
"""Persistent workload switches and per-chat file ownership. Caller owns transaction."""
import base64
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import secrets
import time

import personal_library
import personal_memory
import training_jobs
import account_audit as audit

GB = 1_000_000_000
MAX_FILE = 1024 * 1024
DDL = """
CREATE TABLE IF NOT EXISTS workloads(name TEXT PRIMARY KEY, enabled INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sandbox_policy(singleton INTEGER PRIMARY KEY CHECK(singleton=1),days INTEGER,gb INTEGER);
CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,uid INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
 touched INTEGER NOT NULL,bytes INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS chat_owner ON chats(uid,touched);
CREATE TABLE IF NOT EXISTS outputs(id TEXT PRIMARY KEY,chat TEXT NOT NULL REFERENCES chats ON DELETE CASCADE,
 name TEXT NOT NULL,created INTEGER NOT NULL,size INTEGER NOT NULL,sha TEXT NOT NULL,data BLOB NOT NULL,
 share_hash TEXT UNIQUE,access TEXT,expires INTEGER);
CREATE INDEX IF NOT EXISTS output_chat ON outputs(chat);
CREATE INDEX IF NOT EXISTS output_expiry ON outputs(expires) WHERE expires IS NOT NULL;
CREATE INDEX IF NOT EXISTS chat_cleanup ON chats(touched) WHERE bytes>0;
CREATE TABLE IF NOT EXISTS turns(seq INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT NOT NULL REFERENCES chats ON DELETE CASCADE,
 question TEXT NOT NULL,answer TEXT NOT NULL,created INTEGER NOT NULL,file TEXT REFERENCES outputs ON DELETE SET NULL);
CREATE INDEX IF NOT EXISTS turn_chat ON turns(chat,seq);
CREATE TABLE IF NOT EXISTS turn_context(seq INTEGER PRIMARY KEY REFERENCES turns ON DELETE CASCADE,
 excerpts INTEGER NOT NULL CHECK(excerpts BETWEEN 1 AND 3));
CREATE TABLE IF NOT EXISTS document_exports(file TEXT PRIMARY KEY REFERENCES outputs ON DELETE CASCADE,
 first_turn INTEGER NOT NULL REFERENCES turns ON DELETE CASCADE,
 last_turn INTEGER NOT NULL REFERENCES turns ON DELETE CASCADE, scope TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat_links(chat TEXT PRIMARY KEY REFERENCES chats ON DELETE CASCADE,
 share_hash TEXT UNIQUE,access TEXT,expires INTEGER,last INTEGER);

"""


def install(db):
    for statement in ";".join((DDL, personal_library.DDL, personal_memory.DDL, training_jobs.DDL)).split(";"):
        if statement.strip():
            db.execute(statement)


def rag():
    module = importlib.import_module("rag_plugin")
    if module.API != 1 or module.USES_KNOWLEDGE is not True:
        raise ValueError("invalid extension")
    return module


def documents():
    module = importlib.import_module("document_plugin")
    if module.API != 1:
        raise ValueError("invalid document extension")
    return module


def available():
    return dict(training=importlib.util.find_spec("tiny_transformer") is not None,
                rag=all(importlib.util.find_spec("rag_"+x) is not None for x in ("plugin","vectors")),
                documents=all(importlib.util.find_spec("document_"+x) is not None
                              for x in ("plugin","office","odf","pdf")),
                mcp=os.environ.get("STRATO_MCP_AVAILABLE","1") == "1" and
                Path(__file__).resolve().parents[1].joinpath("apps/mcp/http.mjs").is_file())


def plugins(db):
    installed = available()
    active = {r[0] for r in db.execute("SELECT name FROM workloads WHERE enabled=1") if installed.get(r[0])}
    return dict(installed=installed, training="training" in active, rag="rag" in active, mcp="mcp" in active,
                documents="documents" in active, knowledge=bool(active & {"rag", "mcp"}))


def policy(db):
    row = db.execute("SELECT days,gb FROM sandbox_policy WHERE singleton=1").fetchone()
    return tuple(row) if row else (7, 20)


def purge(db, now):
    days, gb = policy(db)
    cutoff = now - days * 86400
    total = db.execute("SELECT coalesce(sum(bytes),0) FROM chats").fetchone()[0]
    count = removed = 0
    for chat, touched, size in db.execute("SELECT id,touched,bytes FROM chats WHERE bytes>0 ORDER BY touched,rowid").fetchall():
        if touched > cutoff and total <= GB * gb:
            break
        db.execute("DELETE FROM outputs WHERE chat=?", (chat,))
        db.execute("UPDATE chats SET bytes=0 WHERE id=?", (chat,))
        total -= size
        removed += size
        count += 1
    db.execute("UPDATE outputs SET access=NULL,share_hash=NULL,expires=NULL WHERE expires<=?", (now,))
    db.execute("DELETE FROM chat_links WHERE expires<=?",(now,))
    db.execute("DELETE FROM library WHERE sha IS NULL AND created<=?",(now-86400,))
    if count:
        audit.append(db, None, "sandbox-purge", detail=f"chats={count} bytes={removed}")
    return dict(removed=count, freed=removed, used=total, days=days, gb=gb)


def identifier(value, size=32):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{%d}" % size, value):
        raise ValueError("invalid identifier")
    return value


def file_info(row):
    return {k: row[k] for k in ("id", "chat", "name", "created", "size", "sha", "access", "expires")}


def download(row):
    if hashlib.sha256(row["data"]).hexdigest() != row["sha"]:
        raise ValueError("file damaged")
    return dict(name=row["name"], sha=row["sha"], data=base64.b64encode(row["data"]).decode("ascii"))


def store_file(db, chat, name, raw, now):
    ident = secrets.token_hex(16)
    digest = hashlib.sha256(raw).hexdigest()
    db.execute("INSERT INTO outputs(id,chat,name,created,size,sha,data) VALUES(?,?,?,?,?,?,?)",
               (ident, chat, name, now, len(raw), digest, raw))
    db.execute("UPDATE chats SET touched=?,bytes=bytes+? WHERE id=?", (now,len(raw),chat))
    return ident


def export_document(db, uid, data, now):
    from accounts import Denied, fields, one
    fields(data, ("id", "format", "title"), ("turn",))
    if not plugins(db)["documents"]:
        raise Denied("disabled")
    chat = identifier(data["id"])
    one(db, "SELECT id FROM chats WHERE id=? AND uid=?", (chat, uid))
    module = documents()
    single = "turn" in data
    if single:
        seq = data["turn"]
        if type(seq) is not int or not 1 <= seq < 2**63:
            raise ValueError("invalid selection")
        turns = [one(db, "SELECT seq,answer FROM turns WHERE chat=? AND seq=?", (chat, seq))]
    else:
        turns = []
        size = 0
        for row in db.execute("SELECT seq,question,answer FROM turns WHERE chat=? ORDER BY seq LIMIT ?",
                              (chat, module.MAX_TURNS+1)):
            size += len(row["question"].encode()) + len(row["answer"].encode())
            if size > module.MAX_INPUT or len(turns) >= module.MAX_TURNS:
                raise Denied("document-limit")
            turns.append(row)
    kind = data["format"]
    if kind not in module.FORMATS:
        raise ValueError("invalid format")
    try:
        raw = module.render(kind, data["title"], turns, single)
    except ValueError as exc:
        raise Denied("document-limit") from exc
    slug = re.sub("[^a-zA-Z0-9_-]+", "-", data["title"]).strip("-_")[:64] or "document"
    name = slug+"-"+secrets.token_hex(4)+"."+kind
    ident = store_file(db, chat, name, raw, now)
    scope = "reply" if single else "conversation"
    db.execute("INSERT INTO document_exports VALUES(?,?,?,?)", (ident, turns[0]["seq"], turns[-1]["seq"], scope))
    purge(db, now)
    return dict(**file_info(one(db, "SELECT * FROM outputs WHERE id=?", (ident,))), scope=scope,
                first_turn=turns[0]["seq"], last_turn=turns[-1]["seq"])


def handle(db, actor, action, data, now):
    from accounts import Denied, fields, one
    uid = actor["uid"] if actor else None
    if action.startswith("lib-"):
        return personal_library.handle(db,actor,action[4:],data,now)
    if action == "plugins":
        fields(data)
        return plugins(db)
    if action in ("plugin-set", "policy", "configure", "purge"):
        if not actor or actor["role"] != "admin":
            raise Denied()
        if action == "plugin-set":
            fields(data, ("name", "enabled"))
            name, enabled = data["name"], data["enabled"]
            if name not in ("rag", "mcp", "documents", "training") or type(enabled) is not bool:
                raise ValueError("invalid plugin")
            if enabled:
                if not available()[name]:
                    raise Denied("missing")
                if name == "documents":
                    documents()
                if name == "rag":
                    rag()
            if name == "training" and not enabled:
                training_jobs.pause(db)
            db.execute("INSERT OR REPLACE INTO workloads VALUES(?,?)", (name, int(enabled)))
            return plugins(db)
        if action == "configure":
            fields(data, ("days", "gb"))
            days, gb = data["days"], data["gb"]
            if type(days) is not int or type(gb) is not int or not (1 <= days <= 3650 and 1 <= gb <= 20):
                raise ValueError("invalid policy")
            db.execute("INSERT OR REPLACE INTO sandbox_policy VALUES(1,?,?)", (days, gb))
        else:
            fields(data)
        return purge(db, now)
    if action == "redeem":
        fields(data, ("secret",), ("after","id"))
        digest = hashlib.sha256(identifier(data["secret"], 64).encode()).hexdigest()
        link=db.execute("""SELECT l.* FROM chat_links l JOIN chats c ON c.id=l.chat
            JOIN accounts a ON c.uid=a.uid WHERE share_hash=? AND expires>? AND a.status='active'""",
            (digest, now)).fetchone()
        if link:
            if link["access"]!="public" and not actor:
                raise Denied("unauthorized")
            if "id" in data:
                return download(one(db,"""SELECT o.* FROM outputs o JOIN turns t ON t.file=o.id
                    WHERE o.id=? AND t.chat=? AND t.seq<=?""",(identifier(data["id"]),link["chat"],link["last"])))
            return history(db,link["chat"],data,link["last"])
        fields(data,("secret",))
        row = one(db, """SELECT o.* FROM outputs o JOIN chats c ON c.id=o.chat
                    JOIN accounts a ON c.uid=a.uid WHERE share_hash=? AND expires>? AND a.status='active'""",
                  (digest, now))
        if row["access"] != "public" and (row["access"] != "authenticated" or not actor):
            raise Denied("unauthorized")
        return download(row)
    if uid is None:
        raise Denied("unauthorized")
    if action == "export":
        return export_document(db, uid, data, now)
    if action == "chats":
        fields(data,(),("before",))
        before=data.get("before",2**63-1)
        if type(before) is not int or not 1<=before<2**63:
            raise ValueError("cursor")
        rows=db.execute("""SELECT c.rowid AS cursor,c.id,c.touched,c.bytes,l.access,l.expires,
            (SELECT substr(question,1,80) FROM turns t WHERE t.chat=c.id ORDER BY seq LIMIT 1) AS title
            FROM chats c LEFT JOIN chat_links l ON l.chat=c.id WHERE uid=? AND c.rowid<?
            ORDER BY c.rowid DESC LIMIT 51""",(uid,before)).fetchall()
        return dict(chats=[dict(r) for r in rows[:50]],before=rows[49][0] if len(rows)>50 else None)
    if action in ("history","share-chat","revoke-chat","delete-chat"):
        fields(data,("id","access","hours") if action=="share-chat" else ("id",),("after",) if action=="history" else ())
        chat=identifier(data["id"])
        one(db,"SELECT id FROM chats WHERE id=? AND uid=?",(chat,uid))
        if action=="history":
            return history(db,chat,data)
        if action=="delete-chat":
            db.execute("DELETE FROM chats WHERE id=?",(chat,))
            return {}
        db.execute("DELETE FROM chat_links WHERE chat=?",(chat,))
        if action=="revoke-chat":
            return {}
        mode,hours=data["access"],data["hours"]
        if mode not in ("public","authenticated") or type(hours) is not int or not 1<=hours<=8760:
            raise ValueError("invalid link")
        last=one(db,"SELECT seq FROM turns WHERE chat=? ORDER BY seq DESC LIMIT 1",(chat,))[0]
        secret=secrets.token_hex(32)
        expiry=now+3600*hours
        db.execute("INSERT INTO chat_links VALUES(?,?,?,?,?)",(chat,hashlib.sha256(secret.encode()).hexdigest(),mode,expiry,last))
        return dict(secret=secret,expires=expiry)
    if action == "list":
        fields(data, (), ("before", "chat"))
        before = data.get("before", 2**63 - 1)
        if type(before) is not int or not 1 <= before < 2**63:
            raise ValueError("cursor")
        chat = identifier(data["chat"]) if "chat" in data else None
        rows = db.execute("""SELECT f.rowid AS cursor,f.id,f.chat,f.name,f.created,f.size,f.sha,f.access,f.expires,
            e.scope,e.first_turn,e.last_turn FROM outputs f JOIN chats c ON f.chat=c.id
            LEFT JOIN document_exports e ON e.file=f.id
            WHERE c.uid=? AND f.rowid<? AND (? IS NULL OR c.id=?) ORDER BY f.rowid DESC LIMIT 51""",
            (uid, before, chat, chat)).fetchall()
        return dict(files=[dict(r) for r in rows[:50]], before=rows[49]["cursor"] if len(rows)>50 else None)
    if action == "record":
        fields(data, ("name", "data"), ("chat","question","excerpts","learn"))
        if "excerpts" in data and (type(data["excerpts"]) is not int or not 1<=data["excerpts"]<=3):
            raise ValueError("invalid excerpt count")
        name = data["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}\.(txt|md|json|html)", name):
            raise ValueError("invalid filename")
        if not isinstance(data["data"], str):
            raise ValueError("invalid content")
        raw = base64.b64decode(data["data"], validate=True)
        if not 0 < len(raw) <= MAX_FILE:
            raise ValueError("file too large")
        if "chat" in data:
            chat = identifier(data["chat"])
            one(db, "SELECT id FROM chats WHERE id=? AND uid=?", (chat, uid))
        else:
            chat = secrets.token_hex(16)
            db.execute("INSERT INTO chats(id,uid,touched) VALUES(?,?,?)", (chat, uid, now))
        ident = store_file(db, chat, name, raw, now)
        question=data.get("question","")
        if not isinstance(question,str) or len(question.encode())>65536:
            raise ValueError("invalid prompt")
        cursor = db.execute("INSERT INTO turns(chat,question,answer,created,file) VALUES(?,?,?,?,?)",
                   (chat,question,raw.decode("utf-8"),now,ident))
        if "excerpts" in data:
            db.execute("INSERT INTO turn_context VALUES(?,?)",(cursor.lastrowid,data["excerpts"]))
        purge(db, now)
        result = dict(**file_info(one(db, "SELECT * FROM outputs WHERE id=?", (ident,))), turn=cursor.lastrowid)
        if "learn" in data and "excerpts" not in data:
            event = personal_memory.learn(db, uid, data["learn"], question, now)
            if event:
                result["memory"] = event
        return result
    fields(data, ("id","access","hours") if action=="share" else ("id",))
    ident = identifier(data["id"])
    row = one(db, "SELECT f.* FROM outputs f JOIN chats c ON c.id=f.chat WHERE f.id=? AND c.uid=?", (ident,uid))
    if action == "download":
        return download(row)
    if action == "share":
        mode, hours = data["access"], data["hours"]
        if mode not in ("public","authenticated") or type(hours) is not int or not 1 <= hours <= 8760:
            raise ValueError("invalid link")
        secret = secrets.token_hex(32)
        expiry = min(now + 3600*hours, one(db,"SELECT touched FROM chats WHERE id=?", (row["chat"],))[0]+policy(db)[0]*86400)
        db.execute("UPDATE outputs SET share_hash=?,access=?,expires=? WHERE id=?",
                   (hashlib.sha256(secret.encode()).hexdigest(),mode,expiry,ident))
        return dict(secret=secret, expires=expiry)
    if action == "revoke":
        db.execute("UPDATE outputs SET share_hash=NULL,access=NULL,expires=NULL WHERE id=?", (ident,))
        return {}
    if action == "delete":
        db.execute("DELETE FROM outputs WHERE id=?", (ident,))
        db.execute("UPDATE chats SET bytes=bytes-? WHERE id=?", (row["size"], row["chat"]))
        return {}
    raise Denied()


def history(db, chat, data, last=2**63-1):
    after=data.get("after",0)
    if type(after) is not int or not 0<=after<2**63:
        raise ValueError("invalid cursor")
    rows=db.execute("""SELECT t.seq,t.question,t.answer,t.created,t.file,o.name FROM turns t LEFT JOIN outputs o
        ON t.file=o.id WHERE t.chat=? AND t.seq>? AND t.seq<=? ORDER BY t.seq LIMIT 2""",(chat,after,last)).fetchall()
    turns=[dict(rows[0])] if rows else []
    if turns:
        meta=db.execute("SELECT excerpts FROM turn_context WHERE seq=?",(rows[0][0],)).fetchone()
        if meta:
            turns[0]["excerpts"]=meta[0]
    return dict(turns=turns,after=rows[0][0] if len(rows)>1 else None)


def sweep(store):
    from knowledge_index import KnowledgeIndex
    with KnowledgeIndex(store, managed=True) as index:
        db = index.conn
        db.execute("BEGIN IMMEDIATE")
        install(db)
        result = purge(db, int(time.time()))
        db.commit()
        return result
