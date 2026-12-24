#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Local accounts and source authorization. Bootstrap and migration run offline."""
import argparse
import account_audit as audit
import workspace_store as workspace
import personal_memory
import personal_library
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

from knowledge_index import KnowledgeIndex, SourceChanged, checked_id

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


def install_v5(db):
    for col in ("first_name", "last_name"):
        db.execute("ALTER TABLE accounts ADD COLUMN " + col + " TEXT NOT NULL DEFAULT ''")
    db.execute("ALTER TABLE accounts ADD COLUMN gravatar INTEGER NOT NULL DEFAULT 1 CHECK(gravatar IN (0,1))")
    db.execute("""CREATE TRIGGER keep_admin BEFORE DELETE ON accounts WHEN OLD.name='admin'
                  BEGIN SELECT RAISE(ABORT,'protected administrator'); END""")
    db.execute("""CREATE TRIGGER keep_admin_identity BEFORE UPDATE ON accounts WHEN OLD.name='admin' AND
        (NEW.name!='admin' OR NEW.role!='admin' OR NEW.provider!='local' OR NEW.status!='active'
         OR NEW.uid!=OLD.uid OR NEW.subject!='admin')
        BEGIN SELECT RAISE(ABORT,'protected administrator'); END""")
    audit.install(db)
    db.execute("PRAGMA user_version=5")


def migrate(store, administrator, displaced=None):
    """No privilege is granted by matching a pre-existing username."""
    with KnowledgeIndex(store, upgrade=True) as index:
        db = index.conn
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        account = one(db, """SELECT * FROM accounts WHERE name=? AND role='admin'
                          AND status='active' AND provider='local'""", (name(administrator),))
        occupied = db.execute("SELECT * FROM accounts WHERE name='admin' AND uid<>?", (account["uid"],)).fetchone()
        if occupied:
            if not displaced:
                raise ValueError("admin already exists")
            db.execute("""UPDATE accounts SET name=?,subject=CASE WHEN provider='local' THEN ? ELSE subject END
                       WHERE uid=?""", (name(displaced), displaced, occupied["uid"]))
        elif displaced is not None:
            raise ValueError("no displaced user")
        db.execute("UPDATE accounts SET name='admin',subject='admin' WHERE uid=?", (account["uid"],))
        db.execute("DELETE FROM sessions")
        install_v5(db)
        audit.append(db, None, "migration", administrator, detail="admin" + (" displaced=" + displaced if displaced else ""))
        db.commit()


def profile(db, uid, data):
    changes = {}
    for key in ("first_name", "last_name", "email"):
        if key in data:
            value = string(data[key], 254 if key=="email" else 100, True).strip()
            if key=="email" and value and not re.fullmatch(r"[^@\s]+@[^@\s]+", value):
                raise ValueError("invalid email")
            changes[key] = value
    if "gravatar" in data:
        if type(data["gravatar"]) is not bool:
            raise ValueError("invalid avatar preference")
        changes["gravatar"] = int(data["gravatar"])
    for key, value in changes.items():
        db.execute("UPDATE accounts SET " + key + "=? WHERE uid=?", (value, uid))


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
    fields(data, ("name","role"), ("email","password","provider","subject","groups","first_name","last_name","gravatar"))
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
    if not bootstrap:
        profile(db, uid, data)
    if "groups" in data:
        membership(db, uid, data["groups"])
    else:
        # Stable default IDs survive a rename. Deleting a group removes its default.
        db.execute("INSERT INTO members SELECT ?,gid FROM teams WHERE gid=?", (uid,1 if role=="admin" else 2))
    return uid


def bootstrap(store, login, password):
    if login != "admin":
        raise ValueError("bootstrap requires admin")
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
        install_v5(db)
        audit.append(db, None, "bootstrap", "admin")
        db.commit()


def public_user(db, account):
    user = {k:account[k] for k in ("name","email","role","status","provider","subject","first_name","last_name")}
    user["gravatar"] = bool(account["gravatar"])
    user["mfa"] = bool(account["totp"])
    user["groups"] = [r[0] for r in db.execute("SELECT name FROM teams JOIN members USING(gid) WHERE uid=? ORDER BY name",(account["uid"],))]
    user["library"]=personal_library.usage(db,account["uid"])
    return user


def revoke(db, uid, keep=""):
    db.execute("DELETE FROM sessions WHERE uid=? AND digest<>?", (uid,keep))


def throttle(db, uid, now):
    db.execute("DELETE FROM attempts WHERE at<=?",(now-300,))
    if db.execute("SELECT count(*) FROM attempts WHERE uid=?",(uid,)).fetchone()[0]>=8:
        raise Denied("limited")


def failed(db, uid, now):
    if uid:
        error = Denied("unauthorized")
        error.failed_uid = uid
        raise error
    raise Denied("unauthorized")


def login(db, data, providers, now, federated=False, browser=None):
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
    # Browser metadata is generated by the local bridge outside the request
    # body. Never take a token or a user-selected expiration from login JSON.
    if browser is None:
        token,ttl=secrets.token_hex(32),8*3600
    else:
        fields(browser,("key","remember"))
        if type(browser["remember"]) is not bool or not re.fullmatch("[a-f0-9]{64}",string(browser["key"])):
            raise ValueError("invalid browser session")
        token,ttl=browser["key"],604800 if browser["remember"] else 86400
    uid = account["uid"]
    db.execute("DELETE FROM sessions WHERE digest IN (SELECT digest FROM sessions WHERE uid=? ORDER BY rowid DESC LIMIT -1 OFFSET 7)",(uid,))
    db.execute("INSERT INTO sessions(digest,uid,expires) VALUES(?,?,?)",(digest(token),uid,now+ttl))
    return dict(token=token,expires=now+ttl,user=public_user(db,account))


def self_service(db, actor, key, action, data, providers, now):
    uid = actor["uid"]
    if action in ("me","logout"):
        fields(data)
        if action == "logout":
            db.execute("DELETE FROM sessions WHERE digest=?",(key,))
            return {}
        expires=one(db,"SELECT expires FROM sessions WHERE digest=?",(key,))[0]
        return dict(user=public_user(db,actor),expires=expires)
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
    if action=="audit":
        return audit.read(db, data)
    if action=="audit-verify":
        fields(data)
        return audit.verify(db)
    if action=="directory":
        fields(data)
        return dict(capacity=personal_library.capacity(db),
                    users=[public_user(db,a) for a in db.execute("SELECT * FROM accounts ORDER BY name")],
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
    fields(data,("name",), ("role","email","groups","first_name","last_name","gravatar") if action=="edit" else ("password",) if action=="reset-password" else ("transfer_to",) if action=="remove" else ())
    target=one(db,"SELECT * FROM accounts WHERE name=?",(name(data["name"]),))
    uid=target["uid"]
    role=data.get("role",target["role"])
    if role not in ("user","admin"):
        raise ValueError("invalid role")
    if target["name"]=="admin" and (action in ("remove","disable") or role!="admin"):
        raise Denied("protected-admin")
    if actor["uid"]==uid and (role!="admin" or action not in ("edit","approve")):
        raise Denied()
    if action=="remove":
        count = db.execute("SELECT count(*) FROM owners WHERE uid=?", (uid,)).fetchone()[0]
        if "transfer_to" in data:
            # A failed explicit transfer must never fall back to a purge.
            dest = one(db,"SELECT uid FROM accounts WHERE name=? AND status='active'",
                       (name(data["transfer_to"]),))[0]
            if dest == uid:
                raise ValueError("cannot transfer to self")
            for table in ("recipients", "team_access", "enabled"):
                db.execute("DELETE FROM " + table + " WHERE doc IN (SELECT doc FROM owners WHERE uid=?)",(uid,))
            db.execute("UPDATE owners SET uid=?,audience='private' WHERE uid=?", (dest,uid))
        else:
            db.execute("DELETE FROM chunks WHERE source_id IN (SELECT doc FROM owners WHERE uid=?)",(uid,))
            db.execute("DELETE FROM sources WHERE id IN (SELECT doc FROM owners WHERE uid=?)",(uid,))
        db.execute("DELETE FROM accounts WHERE uid=?",(uid,))
        prune(db)
        return dict(documents=count, transferred_to=data.get("transfer_to"))
    elif action=="edit":
        profile(db, uid, data)
        db.execute("UPDATE accounts SET role=? WHERE uid=?",(role,uid))
        if role!=target["role"]:
            revoke(db,uid)
            for doc, in db.execute("SELECT doc FROM owners WHERE uid=?",(uid,)).fetchall():
                share(db,doc,"private",[],[])
        if "groups" in data:
            membership(db,uid,data["groups"])
    elif action=="approve":
        db.execute("UPDATE accounts SET status='active' WHERE uid=?",(uid,))
        if target["status"]=="pending":
            personal_library.ensure_capacity(db)
    else:
        if action=="disable":
            db.execute("DELETE FROM chat_links WHERE chat IN (SELECT id FROM chats WHERE uid=?)",(uid,))
            db.execute("UPDATE outputs SET access=NULL,share_hash=NULL,expires=NULL WHERE chat IN (SELECT id FROM chats WHERE uid=?)",(uid,))
            workspace.training_jobs.pause(db, uid)
            db.execute("UPDATE accounts SET status='disabled'  WHERE uid=?",(uid,))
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
    active = workspace.plugins(db)
    if (not active["knowledge"] or (action == "rag-search" and not active["rag"])
            or (action == "mcp-search" and not active["mcp"])):
        raise Denied("disabled")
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
                source["original_available"]=bool(db.execute("SELECT 1 FROM originals WHERE doc=?",(doc,)).fetchone())
                source["audience"]=info["audience"]
            sources.append(source)
        return dict(sources=sources)
    if action in ("rag-quotes","mcp-quotes"):
        if not active["rag"] or (action=="mcp-quotes" and not active["mcp"]):
            raise Denied("disabled")
        batch = action=="rag-quotes" and "templates" in data
        exact = action=="rag-quotes" and "template" in data
        fields(data,("templates",) if batch else ("template",) if exact else ("queries",),("source_id",))
        if "source_id" in data:
            checked_id(data["source_id"])
        plugin = workspace.rag()
        if not hasattr(plugin, "quotes"):
            raise Denied("disabled")
        try:
            if batch:
                if not hasattr(plugin, "integers"):
                    raise Denied("disabled")
                return plugin.integers(index,data["templates"],enabled,data.get("source_id"))
            if exact:
                if not hasattr(plugin, "integer"):
                    raise Denied("disabled")
                return plugin.integer(index,data["template"],enabled,data.get("source_id"))
            return plugin.quotes(index,data["queries"],enabled,data.get("source_id"))
        except plugin.rag_vectors.Limit as exc:
            raise Denied("rag-limit") from exc
    if action in ("search","rag-search","mcp-search"):
        fields(data,("query",),("source_id","mode") if action=="rag-search" else ("source_id",))
        if "source_id" in data:
            checked_id(data["source_id"])
        if action == "rag-search":
            plugin = workspace.rag()
            try:
                return plugin.retrieve(index, data["query"], data.get("source_id"), enabled,
                                       data.get("mode","keyword"))
            except plugin.rag_vectors.Limit as exc:
                raise Denied("rag-limit") from exc
            except plugin.rag_vectors.Unavailable as exc:
                raise Denied("rag-model") from exc
        return dict(hits=index.search(data["query"],5,source_id=data.get("source_id"),
                                      permitted=sorted(enabled if action=="mcp-search" else visible)))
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
    if action=="original":
        fields(data,("id","offset"))
        import base64
        pos=data["offset"]
        if not owner or type(pos) is not int or not 0<=pos<16*1024**2:
            raise Denied("missing")
        row=one(db,"SELECT substr(data,?,524288),length(data),original_sha FROM originals JOIN sources ON doc=id WHERE doc=?",
                (pos+1,doc))
        if not row[0]:
            raise Denied("missing")
        return dict(data=base64.b64encode(row[0]).decode(),size=row[1],sha=row[2],offset=pos+len(row[0]))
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
        result=index.ingest(doc,data["label"],data["text"],source_format=data["kind"],original_sha256=data["digest"],original=data.get("original"))
    else:
        result=dispatch(None,action,data,index)
    if action!="delete" and result["changed"]:
        db.execute("INSERT OR IGNORE INTO owners(doc,uid) VALUES(?,?)",(doc,uid))
        db.execute("DELETE FROM enabled WHERE doc=?",(doc,))
        share(db,doc,"private",[],[])
    return result


def metadata(action, data, result):
    """Return allowlisted, bounded metadata. No user text, codes, email or tokens."""
    if action in ("rag-quotes","mcp-quotes"):
        rows=result["results"]
        return "requests=%d unique=%d" % (len(rows),sum(r["status"]=="unique" for r in rows))
    if action=="rag-search":
        return "mode=%s encoder=%s hits=%d" % (result["mode"],result.get("encoder","fts5"),len(result["hits"]))
    if action=="sandbox-export":
        return f'{result["scope"]} {data["format"]} bytes={result["size"]} file={result["id"]}'
    if action=="sandbox-lib-quota":
        return "quota_gb="+str(data["gb"])
    if action=="sandbox-plugin-set":
        return data["name"] + (" enabled" if data["enabled"] else " disabled")
    if action=="sandbox-configure":
        return "days=%d gb=%d" % (data["days"], data["gb"])
    if action in ("sandbox-share","sandbox-share-chat"):
        return data["access"] + " expires=" + str(result["expires"])
    if action=="account-remove":
        dest = result["transferred_to"]
        return ("transfer=" + dest if dest else "delete") + " documents=" + str(result["documents"])
    if action in ("account-add", "account-edit"):
        fields_changed = sorted(set(data) & {"first_name","last_name","gravatar","groups","email"})
        return " ".join(fields_changed + (["role="+data["role"]] if "role" in data else []))
    if action=="share":
        return data["audience"] + " users=%d groups=%d" % (len(data["users"]), len(data["groups"]))
    if action=="activate":
        return "documents=" + str(len(result["ids"]))
    if action in ("account-group-edit","account-group-add"):
        return ("rename="+data["new_name"] if "new_name" in data and action=="account-group-edit" else "") + (
            " members="+str(len(data["members"])) if "members" in data else "")
    if action=="account-audit-verify":
        return "verified" if result["valid"] else "mismatch"
    return ""


def handle(store, action, envelope):
    fields(envelope,("token","body"),("browser",) if action in ("login","federated") else ())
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
        db.execute("DELETE FROM attempts WHERE at<=?",(now-300,))
        workspace.install(db)
        if action.startswith("sandbox-"):
            workspace.purge(db, now)
        actor = target = None
        outcome = "ok"
        db.execute("SAVEPOINT operation")
        try:
            if action=="sandbox-redeem" and envelope["token"]=="":
                result=workspace.handle(db,None,"redeem",data,now)
            elif action in ("login","federated"):
                result=login(db,data,providers,now,action=="federated",envelope.get("browser"))
                actor=one(db,"SELECT uid,name FROM accounts WHERE name=?", (result["user"]["name"],))
            else:
                key=digest(string(envelope["token"],64,True))
                actor=db.execute("SELECT a.* FROM accounts a JOIN sessions s USING(uid) WHERE s.digest=? AND a.status='active'",(key,)).fetchone()
                if actor is None:
                    raise Denied("unauthorized")
                if actor["provider"]!="local" and actor["provider"] not in providers:
                    raise Denied("unauthorized")
                if action.startswith("sandbox-"):
                    result=workspace.handle(db,actor,action[8:],data,now)
                    target=data.get("name") if action=="sandbox-lib-quota" else data.get("id") or result.get("id")
                elif action.startswith("training-"):
                    result=workspace.training_jobs.handle(db,actor["uid"],action[9:],data,now)
                    target=result.get("id")
                elif action.startswith("memory-"):
                    result=personal_memory.handle(db,actor["uid"],action[7:],data,now)
                elif action=="mcp-auth":
                    fields(data)
                    if not workspace.plugins(db)["mcp"]:
                        raise Denied("disabled")
                    result={}
                elif action in ("inference-health","inference-generate","inference-stream","inference-cancel"):
                    fields(data)
                    outcome="authorized"
                    result={}
                elif action.startswith("account-"):
                    op=action[8:]
                    if op in ("me","logout","mfa-start","mfa-confirm","mfa-disable","change-password"):
                        result=self_service(db,actor,key,op,data,providers,now)
                    elif op=="avatar-preference":
                        fields(data,("gravatar",))
                        profile(db,actor["uid"],data)
                        result={}
                    else:
                        result=administer(db,actor,op,data,providers)
                        target=data.get("name")
                else:
                    result=knowledge(index,actor,action,data)
                    target=data.get("id") or data.get("source_id")
            detail=metadata(action,data,result)
        except (Denied, ValueError, sqlite3.IntegrityError, OSError, SourceChanged) as exc:
            db.execute("ROLLBACK TO operation")
            db.execute("RELEASE operation")
            if isinstance(exc, Denied):
                outcome="limited" if exc.code=="limited" else "denied"
                uid=getattr(exc,"failed_uid",None)
                if uid is not None:
                    db.execute("INSERT INTO attempts VALUES(?,?)",(uid,now))
                    target=one(db,"SELECT name FROM accounts WHERE uid=?",(uid,))[0]
            elif isinstance(exc, (sqlite3.IntegrityError, SourceChanged)):
                outcome="conflict"
            else:
                outcome="invalid" if isinstance(exc, ValueError) else "failure"
            audit.append(db,actor,action,target,outcome)
            db.commit()
            raise
        db.execute("RELEASE operation")
        audit.append(db,actor,action,target,outcome,detail)
        db.commit()
        return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Initialize admin or upgrade a stopped account store. Back up first.")
    parser.add_argument("--store", required=True)
    parser.add_argument("--migrate", metavar="LOCAL_ADMIN")
    parser.add_argument("--displace", metavar="UNUSED_LOGIN")
    parser.add_argument("name",nargs="?",choices=["admin"])
    args=parser.parse_args()
    try:
        if args.migrate:
            migrate(args.store,args.migrate,args.displace)
            print("Migration complete. Sign in as admin with the existing password and MFA.")
        else:
            if args.displace:
                parser.error("--displace requires --migrate")
            password=getpass.getpass("New admin password: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
            bootstrap(args.store,"admin",password)
            print("Admin created. Existing sources are private and inactive.")
    except (OSError, ValueError, sqlite3.Error, Denied):
        sys.exit("Account setup rejected. Check schema, private store, active local administrator, name conflicts and password length.")
