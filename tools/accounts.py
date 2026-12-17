#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Local accounts and source authorization. Only bootstrap is available offline."""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time

from knowledge_index import KnowledgeIndex, checked_id

SCHEMA = """
CREATE TABLE accounts(
 uid INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, email TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','user')), status TEXT NOT NULL CHECK(status IN ('pending','active','disabled')),
 provider TEXT NOT NULL, subject TEXT NOT NULL, password TEXT, totp TEXT, last_step INTEGER DEFAULT -1,
 UNIQUE(provider,subject));
CREATE TABLE sessions(digest TEXT PRIMARY KEY, uid INTEGER REFERENCES accounts ON DELETE CASCADE,
 expires INTEGER NOT NULL, enrollment TEXT, deadline INTEGER);
CREATE TABLE teams(gid INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
CREATE TABLE members(uid INTEGER REFERENCES accounts ON DELETE CASCADE,
 gid INTEGER REFERENCES teams ON DELETE CASCADE, PRIMARY KEY(uid,gid));
CREATE TABLE owners(doc TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
 uid INTEGER NOT NULL REFERENCES accounts, audience TEXT NOT NULL DEFAULT 'private');
CREATE TABLE recipients(doc TEXT REFERENCES owners ON DELETE CASCADE,
 uid INTEGER REFERENCES accounts ON DELETE CASCADE, PRIMARY KEY(doc,uid));
CREATE TABLE team_access(doc TEXT REFERENCES owners ON DELETE CASCADE,
 gid INTEGER REFERENCES teams ON DELETE CASCADE, PRIMARY KEY(doc,gid));
CREATE TABLE enabled(doc TEXT REFERENCES owners ON DELETE CASCADE,
 uid INTEGER REFERENCES accounts ON DELETE CASCADE, PRIMARY KEY(doc,uid));
CREATE TABLE attempts(uid INTEGER REFERENCES accounts ON DELETE CASCADE, at INTEGER);
INSERT INTO teams(name) VALUES ('admin'), ('user');
"""
VISIBLE = """SELECT o.doc FROM owners o WHERE o.uid=:uid OR o.audience='all'
 OR (o.audience='selected' AND (
 EXISTS(SELECT 1 FROM recipients r WHERE r.doc=o.doc AND r.uid=:uid)
 OR EXISTS(SELECT 1 FROM team_access t JOIN members m USING(gid) WHERE m.uid=:uid AND t.doc=o.doc)))"""


class Denied(Exception):
    def __init__(self, code="forbidden"):
        self.code = code


def fields(data, required=(), optional=()):
    if type(data) is not dict or not set(required) <= data.keys() <= set(required) | set(optional):
        raise ValueError("unexpected fields")


def string(value, size=256, empty=False):
    if not isinstance(value, str) or not empty and not value.strip() or len(value.encode()) > size or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("invalid field")
    return value


def name(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", string(value)):
        raise ValueError("invalid account or group name")
    return value


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=131072, r=8, p=1, maxmem=192*1024**2, dklen=32)


def password_hash(password):
    if len(string(password, 1024)) < 12:
        raise ValueError("password too short")
    salt = secrets.token_bytes(16)
    return salt.hex() + "." + derive(password, salt).hex()


def password_ok(account, password, providers):
    password = string(password, 1024)
    if account and account["provider"] != "local":
        config = providers.get(account["provider"], {})
        if config.get("type") != "ldap":
            return False
        from identity_ldap import authenticate
        return authenticate(config, account["subject"], password)
    encoded = account["password"] if account else "00"*16+"."+"00"*32
    salt, expected = encoded.split(".")
    return hmac.compare_digest(derive(password, bytes.fromhex(salt)), bytes.fromhex(expected))


def totp(secret, step):
    key = base64.b32decode(secret)
    raw = hmac.digest(key, step.to_bytes(8, "big"), "sha1")
    i = raw[-1] & 15
    return f"{(int.from_bytes(raw[i:i+4], 'big') & 0x7fffffff) % 1000000:06d}"


def otp_step(secret, code, now, last=-1):
    if isinstance(code, str) and re.fullmatch("[0-9]{6}", code):
        for step in (now//30, now//30-1, now//30+1):
            if step > last and hmac.compare_digest(totp(secret, step), code):
                return step
    return None


def one(db, query, values=()):
    row = db.execute(query, values).fetchone()
    if row is None:
        raise Denied("missing")
    return row


def ids(db, table, values):
    if not isinstance(values, list) or len(values)>512:
        raise ValueError("invalid selection")
    col = "uid" if table == "accounts" else "gid"
    return {one(db, f"SELECT {col} FROM {table} WHERE name=?", (name(x),))[0] for x in values}


def membership(db, uid, groups):
    selected = ids(db, "teams", groups)
    db.execute("DELETE FROM members WHERE uid=?", (uid,))
    db.executemany("INSERT INTO members VALUES(?,?)", ((uid,g) for g in selected))


def provision(db, data, providers, bootstrap=False):
    fields(data, ("name","role"), ("email","password","provider","subject","groups"))
    login = name(data["name"])
    role = data["role"]
    if role not in ("user","admin"):
        raise ValueError("invalid role")
    provider = name(data.get("provider","local"))
    subject = string(data.get("subject",login))
    if provider == "local":
        if subject != login:
            raise ValueError("local subject")
        password = password_hash(data.get("password"))
    else:
        if provider not in providers or data.get("password") or not data.get("subject"):
            raise ValueError("unknown provider or missing external ID")
        if providers[provider]["type"] == "ldap":
            name(subject)
        password = None
    if db.execute("SELECT count(*) FROM accounts").fetchone()[0]>=512:
        raise ValueError("account quota")
    uid = db.execute("INSERT INTO accounts(name,email,role,status,provider,subject,password) VALUES(?,?,?,?,?,?,?)",
        (login,string(data.get("email",""),254,True),role,"active" if bootstrap else "pending",provider,subject,password)).lastrowid
    if "groups" in data:
        membership(db, uid, data["groups"])
    else:
        # Stable default IDs survive a rename. Deleting a group removes its default.
        db.execute("INSERT INTO members SELECT ?,gid FROM teams WHERE gid=?", (uid,1 if role=="admin" else 2))
    return uid


def bootstrap(store, login, password):
    with KnowledgeIndex(store) as index:
        db = index.conn
        db.execute("BEGIN IMMEDIATE")
        from knowledge_index import SCHEMA as version
        if db.execute("PRAGMA user_version").fetchone()[0] != version:
            raise Denied()
        for statement in SCHEMA.split(";"):
            if statement.strip():
                db.execute(statement)
        uid = provision(db, dict(name=login,role="admin",password=password), {}, True)
        db.execute("INSERT INTO owners(doc,uid) SELECT id,? FROM sources",(uid,))
        db.execute("PRAGMA user_version=4")
        db.commit()


def public_user(db, account):
    user = {k:account[k] for k in ("name","email","role","status","provider","subject")}
    user["mfa"] = bool(account["totp"])
    user["groups"] = [r[0] for r in db.execute("SELECT name FROM teams JOIN members USING(gid) WHERE uid=? ORDER BY name",(account["uid"],))]
    return user


def revoke(db, uid, keep=""):
    db.execute("DELETE FROM sessions WHERE uid=? AND digest<>?", (uid,keep))


def throttle(db, uid, now):
    db.execute("DELETE FROM attempts WHERE at<=?",(now-300,))
    if db.execute("SELECT count(*) FROM attempts WHERE uid=?",(uid,)).fetchone()[0]>=8:
        raise Denied("limited")


def failed(db, uid, now):
    if uid:
        db.execute("INSERT INTO attempts VALUES(?,?)",(uid,now))
        db.commit()
    raise Denied("unauthorized")


def login(db, data, providers, now, federated=False):
    if federated:
        fields(data, ("provider","subject"))
        cfg = providers.get(data["provider"], {})
        if cfg.get("type") not in ("oidc","github","facebook"):
            raise Denied("unauthorized")
        account = db.execute("SELECT * FROM accounts WHERE provider=? AND subject=?",
                             (data["provider"],string(data["subject"]))).fetchone()
        if not account or account["status"]!="active":
            raise Denied("unauthorized")
    else:
        fields(data, ("name","password"), ("otp",))
        account = db.execute("SELECT * FROM accounts WHERE name=?", (name(data["name"]),)).fetchone()
        uid = account["uid"] if account else None
        if uid:
            throttle(db, uid, now)
        if (account and account["status"]!="active") or not password_ok(account, data["password"], providers) or not account:
            failed(db, uid, now)
        if account["totp"]:
            step = otp_step(account["totp"], data.get("otp"), now, account["last_step"])
            if step is None:
                failed(db, uid, now)
            db.execute("UPDATE accounts SET last_step=? WHERE uid=?",(step,uid))
        db.execute("DELETE FROM attempts WHERE uid=?", (uid,))
    token = secrets.token_hex(32)
    uid = account["uid"]
    db.execute("DELETE FROM sessions WHERE digest IN (SELECT digest FROM sessions WHERE uid=? ORDER BY expires DESC,rowid DESC LIMIT -1 OFFSET 7)",(uid,))
    db.execute("INSERT INTO sessions(digest,uid,expires) VALUES(?,?,?)",(digest(token),uid,now+28800))
    return dict(token=token,expires=now+28800,user=public_user(db,account))


def self_service(db, actor, key, action, data, providers, now):
    uid = actor["uid"]
    if action in ("me","logout"):
        fields(data)
        if action == "logout":
            db.execute("DELETE FROM sessions WHERE digest=?",(key,))
            return {}
        return dict(user=public_user(db,actor))
    if action not in ("mfa-start","mfa-confirm","mfa-disable","change-password"):
        raise Denied()
    if actor["provider"] != "local" and providers.get(actor["provider"],{}).get("type")!="ldap":
        raise Denied()
    throttle(db,uid,now)
    if action=="mfa-confirm":
        fields(data, ("otp",))
        row=one(db,"SELECT enrollment,deadline FROM sessions WHERE digest=?",(key,))
        if actor["totp"] or not row[0] or row[1]<=now:
            raise Denied()
        step=otp_step(row[0],data["otp"],now)
        if step is None:
            failed(db,uid,now)
        db.execute("UPDATE accounts SET totp=?, last_step=? WHERE uid=?",(row[0],step,uid))
    else:
        fields(data, ("password",), ("otp","new_password"))
        if not password_ok(actor,data["password"],providers):
            failed(db,uid,now)
        if action=="mfa-start":
            if actor["totp"]:
                raise Denied()
            secret=base64.b32encode(secrets.token_bytes(20)).decode()
            db.execute("UPDATE sessions SET enrollment=?,deadline=? WHERE digest=?",(secret,now+300,key))
            return dict(secret=secret)
        if actor["totp"]:
            step=otp_step(actor["totp"],data.get("otp"),now,actor["last_step"])
            if step is None:
                failed(db,uid,now)
            db.execute("UPDATE accounts SET last_step=? WHERE uid=?",(step,uid))
        if action=="mfa-disable":
            db.execute("UPDATE accounts SET totp=NULL,last_step=-1 WHERE uid=?",(uid,))
        elif actor["provider"]=="local":
            db.execute("UPDATE accounts SET password=? WHERE uid=?",(password_hash(data.get("new_password")),uid))
        else:
            raise Denied()
    db.execute("UPDATE sessions SET enrollment=NULL,deadline=NULL WHERE digest=?",(key,))
    revoke(db,uid,key)
    return {}


def share(db, doc, audience, users, groups):
    if audience not in ("private","all","selected"):
        raise ValueError("invalid audience")
    uids, gids = ids(db,"accounts",users), ids(db,"teams",groups)
    if (audience=="selected") != bool(uids or gids):
        raise ValueError("recipient selection")
    db.execute("UPDATE owners SET audience=? WHERE doc=?",(audience,doc))
    db.execute("DELETE FROM recipients WHERE doc=?",(doc,))
    db.execute("DELETE FROM team_access WHERE doc=?",(doc,))
    db.executemany("INSERT INTO recipients VALUES(?,?)",((doc,x) for x in uids))
    db.executemany("INSERT INTO team_access VALUES(?,?)",((doc,x) for x in gids))


def prune(db):
    db.execute("""DELETE FROM enabled WHERE NOT EXISTS (
      SELECT 1 FROM owners o WHERE o.doc=enabled.doc AND (
        o.uid=enabled.uid OR o.audience='all' OR (o.audience='selected' AND (
        EXISTS (SELECT 1 FROM recipients r WHERE r.doc=o.doc AND r.uid=enabled.uid)
        OR EXISTS (SELECT 1 FROM team_access t JOIN members m USING(gid)
                   WHERE t.doc=o.doc AND m.uid=enabled.uid)))))""")


def administer(db, actor, action, data, providers):
    if actor["role"]!="admin":
        raise Denied()
    if action=="directory":
        fields(data)
        return dict(users=[public_user(db,a) for a in db.execute("SELECT * FROM accounts ORDER BY name")],
                    groups=[g[0] for g in db.execute("SELECT name FROM teams ORDER BY name")])
    if action=="add":
        provision(db,data,providers)
        return {}
    if action in ("group-add","group-edit","group-remove"):
        fields(data, ("name",), ("new_name","members"))
        group = name(data["name"])
        if action=="group-add":
            if db.execute("SELECT count(*) FROM teams").fetchone()[0]>=128:
                raise ValueError("group quota")
            gid=db.execute("INSERT INTO teams(name) VALUES(?)",(group,)).lastrowid
        else:
            gid=one(db,"SELECT gid FROM teams WHERE name=?",(group,))[0]
            if action=="group-remove":
                db.execute("DELETE FROM teams WHERE gid=?",(gid,))
                prune(db)
                return {}
            db.execute("UPDATE teams SET name=? WHERE gid=?",(name(data.get("new_name",group)),gid))
        if "members" in data:
            uids=ids(db,"accounts",data["members"])
            db.execute("DELETE FROM members WHERE gid=?",(gid,))
            db.executemany("INSERT INTO members VALUES(?,?)",((u,gid) for u in uids))
        prune(db)
        return {}
    if action not in ("edit","approve","disable","remove","reset-password","reset-mfa"):
        raise Denied()
    fields(data,("name",), ("role","email","groups") if action=="edit" else ("password",) if action=="reset-password" else ("delete_documents",) if action=="remove" else ())
    target=one(db,"SELECT * FROM accounts WHERE name=?",(name(data["name"]),))
    uid=target["uid"]
    role=data.get("role",target["role"])
    if role not in ("user","admin"):
        raise ValueError("invalid role")
    if actor["uid"]==uid and (role!="admin" or action not in ("edit","approve")):
        raise Denied()
    if action=="remove":
        # Never transfer private content to the administrator.
        docs = db.execute("SELECT doc FROM owners WHERE uid=?",(uid,)).fetchall()
        if docs and data.get("delete_documents") is not True:
            raise Denied("owns-documents")
        for doc, in docs:
            db.execute("DELETE FROM chunks WHERE source_id=?", (doc,))
        db.execute("DELETE FROM sources WHERE id IN (SELECT doc FROM owners WHERE uid=?)", (uid,))
        db.execute("DELETE FROM accounts WHERE uid=?",(uid,))
    elif action=="edit":
        email=string(data.get("email",target["email"]),254,True)
        db.execute("UPDATE accounts SET role=?,email=? WHERE uid=?",(role,email,uid))
        if role!=target["role"]:
            revoke(db,uid)
            for doc, in db.execute("SELECT doc FROM owners WHERE uid=?",(uid,)).fetchall():
                share(db,doc,"private",[],[])
        if "groups" in data:
            membership(db,uid,data["groups"])
    elif action=="approve":
        db.execute("UPDATE accounts SET status='active' WHERE uid=?",(uid,))
    else:
        if action=="disable":
            db.execute("UPDATE accounts SET status='disabled' WHERE uid=?",(uid,))
            db.execute("DELETE FROM enabled WHERE uid=?",(uid,))
        if action=="reset-mfa":
            db.execute("UPDATE accounts SET totp=NULL,last_step=-1 WHERE uid=?",(uid,))
        if action=="reset-password":
            if target["provider"]!="local":
                raise Denied()
            db.execute("UPDATE accounts SET password=? WHERE uid=?",(password_hash(data.get("password")),uid))
        db.execute("DELETE FROM attempts WHERE uid=?",(uid,))
        revoke(db,uid)
    if not db.execute("SELECT 1 FROM accounts WHERE role='admin' AND status='active' AND provider='local'").fetchone():
        raise Denied("last-admin")
    prune(db)
    return {}


def knowledge(index, actor, action, data):
    from knowledge_rpc import dispatch
    db, uid = index.conn, actor["uid"]
    visible = {r[0] for r in db.execute(VISIBLE,{"uid":uid})}
    enabled = {r[0] for r in db.execute("SELECT doc FROM enabled WHERE uid=?",(uid,))} & visible
    if action=="list":
        fields(data)
        sources=[]
        for source in index.list():
            doc=source["id"]
            if doc not in visible:
                continue
            info=one(db,"SELECT name,audience,uid FROM owners JOIN accounts USING(uid) WHERE doc=?",(doc,))
            owned=info["uid"]==uid
            source.update(owner=info["name"],owned=owned,active=doc in enabled)
            if owned:
                source["audience"]=info["audience"]
            sources.append(source)
        return dict(sources=sources)
    if action in ("search","rag-search"):
        fields(data,("query",),("source_id",))
        if "source_id" in data:
            checked_id(data["source_id"])
        return dict(hits=index.search(data["query"],5,source_id=data.get("source_id"),
                                      permitted=sorted(enabled if action=="rag-search" else visible)))
    if action=="activate":
        fields(data,("ids",))
        if type(data["ids"]) is not list or len(data["ids"])>256:
            raise ValueError("selection")
        chosen={checked_id(x) for x in data["ids"]}
        if not chosen<=visible:
            raise Denied("missing")
        db.execute("DELETE FROM enabled WHERE uid=?",(uid,))
        db.executemany("INSERT INTO enabled VALUES(?,?)",((doc,uid) for doc in chosen))
        return dict(ids=sorted(chosen))
    if action=="preview-sheet":
        return dispatch(None,action,data,index)
    doc=checked_id(data.get("id"))
    owner=db.execute("SELECT uid,audience FROM owners WHERE doc=?",(doc,)).fetchone()
    if owner and owner[0]!=uid:
        raise Denied("missing")
    if action in ("share","sharing"):
        if actor["role"]!="admin" or not owner:
            raise Denied()
        if action=="sharing":
            fields(data,("id",))
            return dict(audience=owner[1],users=[r[0] for r in db.execute(
                "SELECT name FROM recipients JOIN accounts USING(uid) WHERE doc=?",(doc,))],
                groups=[r[0] for r in db.execute("SELECT name FROM team_access JOIN teams USING(gid) WHERE doc=?",(doc,))])
        fields(data,("id","audience","users","groups"))
        share(db,doc,data["audience"],data["users"],data["groups"])
        prune(db)
        return {}
    if action not in ("operator-import","ingest","ingest-url","ingest-sheet","refresh-url","delete"):
        raise Denied()
    if not owner and action in ("delete","refresh-url"):
        raise Denied("missing")
    if action=="operator-import":
        result=index.ingest(doc,data["label"],data["text"],source_format=data["kind"],original_sha256=data["digest"])
    else:
        result=dispatch(None,action,data,index)
    if action!="delete" and result["changed"]:
        db.execute("INSERT OR IGNORE INTO owners(doc,uid) VALUES(?,?)",(doc,uid))
        db.execute("DELETE FROM enabled WHERE doc=?",(doc,))
        share(db,doc,"private",[],[])
    return result


def handle(store, action, envelope):
    fields(envelope,("token","body"))
    data=envelope["body"]
    if type(data) is not dict:
        raise ValueError("invalid object")
    providers=json.loads(os.environ.get("STRATO_AUTH_PLUGINS","{}"))
    with KnowledgeIndex(store,managed=True) as index:
        db=index.conn
        db.row_factory=sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        now=int(time.time())
        db.execute("DELETE FROM sessions WHERE expires<=?",(now,))
        if action in ("login","federated"):
            result=login(db,data,providers,now,action=="federated")
        else:
            key=digest(string(envelope["token"],64,True))
            actor=db.execute("SELECT a.* FROM accounts a JOIN sessions s USING(uid) WHERE s.digest=? AND a.status='active'",(key,)).fetchone()
            if actor is None:
                raise Denied("unauthorized")
            if actor["provider"]!="local" and actor["provider"] not in providers:
                raise Denied("unauthorized")
            if action.startswith("account-"):
                op=action[8:]
                if op in ("me","logout","mfa-start","mfa-confirm","mfa-disable","change-password"):
                    result=self_service(db,actor,key,op,data,providers,now)
                else:
                    result=administer(db,actor,op,data,providers)
            else:
                result=knowledge(index,actor,action,data)
        db.commit()
        return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Initialize local accounts once. Back up the store first.")
    parser.add_argument("--store", required=True)
    parser.add_argument("name")
    args=parser.parse_args()
    try:
        password=getpass.getpass("New administrator password: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
        bootstrap(args.store,args.name,password)
        print("Admin created. Existing sources are private and inactive.")
    except (OSError, ValueError, sqlite3.Error, Denied):
        sys.exit("Bootstrap rejected. Check the private store, account name and 12-character minimum password.")
