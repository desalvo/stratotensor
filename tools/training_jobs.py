# SPDX-License-Identifier: EUPL-1.2
"""Private, bounded CPU training queue. Only a worker holding the store lock computes steps."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time

import account_audit as audit

DDL = """
CREATE TABLE IF NOT EXISTS training_jobs(
 id TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
 name TEXT NOT NULL, mode TEXT NOT NULL, tokenizer TEXT NOT NULL, seed INTEGER NOT NULL,
 steps INTEGER NOT NULL CHECK(steps BETWEEN 1 AND 2000),
 step INTEGER NOT NULL CHECK(step BETWEEN 0 AND steps), created INTEGER NOT NULL,
 queued INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('queued','running','cancelled','paused','completed','failed')),
 dataset TEXT NOT NULL, corpus_sha256 TEXT NOT NULL, checkpoint TEXT NOT NULL, sha TEXT NOT NULL,
 initial REAL, loss REAL, validation REAL, seconds REAL NOT NULL DEFAULT 0, parent_sha TEXT,
 params INTEGER NOT NULL, trainable INTEGER NOT NULL, history TEXT NOT NULL DEFAULT '[]');
CREATE INDEX IF NOT EXISTS training_owner ON training_jobs(uid,created);
CREATE INDEX IF NOT EXISTS training_queue ON training_jobs(status,queued);
"""
PUBLIC = ("id, name, mode, tokenizer, seed, steps, step, created, status, corpus_sha256, sha, "
          "initial, loss, validation, seconds, parent_sha, params, trainable, history")
INTERVAL = 20


def info(row):
    result = {field: row[field] for field in PUBLIC.split(", ")}
    result["history"] = json.loads(row["history"])
    state = json.loads(row["checkpoint"])
    if "experts" in state:
        result.update(experts=state["experts"], top_k=state["top_k"], routes=state["routes"])
    result["tokens"] = row["step"] * 16
    result["tokens_per_second"] = result["tokens"]/row["seconds"] if row["seconds"] else None
    return result


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def checked(row):
    if sha(row["checkpoint"]) != row["sha"] or sha(row["dataset"]) != row["corpus_sha256"]:
        raise ValueError("training digest mismatch")
    state = json.loads(row["checkpoint"])
    import tiny_transformer as model
    model.validate_layout(state)
    if any(state[key] != row[key] for key in ("step", "corpus_sha256", "mode", "tokenizer", "seed")):
        raise ValueError("inconsistent training state")
    return state


def pause(db, uid=None):
    query = "UPDATE training_jobs SET status='paused' WHERE status IN ('queued','running')"
    if uid is None:
        db.execute(query)
    else:
        db.execute(query+" AND uid=?", (uid,))


def handle(db, uid, op, data, now):
    from accounts import Denied, fields, one, string
    from workspace_store import plugins, identifier

    def owned(ident):
        return one(db, "SELECT * FROM training_jobs WHERE id=? AND uid=?", (identifier(ident), uid))

    enabled = plugins(db)["training"]
    if op == "list":
        fields(data)
        rows = db.execute("SELECT "+PUBLIC+",checkpoint FROM training_jobs WHERE uid=? ORDER BY created DESC,rowid DESC", (uid,))
        return dict(enabled=enabled, jobs=[info(r) for r in rows])
    if op in ("submit", "resume", "generate", "evaluate"):
        if not enabled:
            raise Denied("disabled")
        import tiny_transformer as model
    if op in ("submit", "resume"):
        if db.execute("SELECT count(*) FROM training_jobs WHERE uid=? AND status IN ('queued','running')",
                      (uid,)).fetchone()[0] >= 2:
            raise Denied("limited")
    if op == "submit":
        fields(data, ("name", "mode", "tokenizer", "seed", "steps", "dataset"), ("base", "experts"))
        if (db.execute("SELECT count(*) FROM training_jobs WHERE uid=?", (uid,)).fetchone()[0] >= 8 or
                db.execute("SELECT count(*) FROM training_jobs").fetchone()[0] >= 128):
            raise Denied("quota")
        name, seed, steps = string(data["name"], 80), data["seed"], data["steps"]
        text, mode, tokenizer = data["dataset"], data["mode"], data["tokenizer"]
        if (type(seed) is not int or not 0 <= seed < 2**31 or type(steps) is not int or not 1 <= steps <= 2000
                or not isinstance(text, str) or "\0" in text or (mode == "scratch") == ("base" in data)):
            raise ValueError("invalid training request")
        if "experts" in data and (mode != "scratch" or type(data["experts"]) is not int):
            raise ValueError("invalid topology")
        parent = None
        if "base" in data:
            parent = owned(data["base"])
            if parent["status"] != "completed":
                raise Denied("conflict")
        state = model.initialize(mode, tokenizer, text, seed, checked(parent) if parent else None,
                                 experts=data.get("experts"))
        raw = model.encode_json(state)
        trainable = sum(len(r) for mat in state["weights"].values() for r in mat)
        frozen = sum(len(r) for mat in model.effective(state).values() for r in mat) if state["base"] else 0
        ident = secrets.token_hex(16)
        db.execute("""INSERT INTO training_jobs
                   (id,uid,name,mode,tokenizer,seed,steps,step,created,queued,status,dataset,corpus_sha256,
                    checkpoint,sha,parent_sha,params,trainable)
                   VALUES (?,?,?,?,?,?,?,0,?,?,'queued',?,?,?,?,?,?,?)""",
                   (ident, uid, name, mode, tokenizer, seed, steps, now, time.time_ns(), text,
                    sha(text), raw, sha(raw), parent["sha"] if parent else None, trainable+frozen, trainable))
        return info(owned(ident))
    fields(data, ("id","prompt","tokens") if op == "generate" else ("id","text") if op=="evaluate" else ("id",))
    job = owned(data["id"])
    ident = job["id"]
    if op == "delete":
        if job["status"] in ("running", "queued"):
            raise Denied("conflict")
        db.execute("DELETE FROM training_jobs WHERE id=? AND uid=?", (ident, uid))
        return {"id": ident}
    if op == "cancel":
        if job["status"] not in ("queued", "running"):
            raise Denied("conflict")
        db.execute("UPDATE training_jobs SET status='cancelled' WHERE id=? AND uid=?", (ident, uid))
    elif op == "resume":
        if job["status"] not in ("paused", "cancelled", "failed"):
            raise Denied("conflict")
        checked(job)
        db.execute("UPDATE training_jobs SET status='queued',queued=? WHERE id=? AND uid=?",
                   (time.time_ns(), ident, uid))
    elif op == "checkpoint":
        checked(job)
        return dict(id=ident, sha=job["sha"], step=job["step"],
                    data=base64.b64encode(job["checkpoint"].encode()).decode("ascii"))
    elif op == "evaluate":
        if job["status"]!="completed":
            raise Denied("conflict")
        text = data["text"]
        if not isinstance(text,str) or not text.strip() or len(text.encode())>2048:
            raise ValueError("invalid evaluation input")
        current = checked(job)
        parent = None
        if job["parent_sha"]:
            parent = db.execute("SELECT * FROM training_jobs WHERE uid=? AND sha=? AND status='completed' LIMIT 1",
                                (uid,job["parent_sha"])).fetchone()
        if text in job["dataset"] or (parent and text in parent["dataset"]):
            raise ValueError("document found in training data")
        report = model.score_document(current,text)
        if parent:
            original = checked(parent)
            if (original["tokenizer"],original["alphabet"]) != (current["tokenizer"],current["alphabet"]):
                raise ValueError("different vocabularies")
            report["parent"] = model.score_document(original,text)
            report["delta"] = report["loss"] - report["parent"]["loss"]
        return dict(id=ident,sha=job["sha"],tokenizer=job["tokenizer"],**report)
    elif op == "generate":
        if not job["step"]:
            raise Denied("conflict")
        text = model.generate(checked(job), data["prompt"], data["tokens"])
        return dict(id=ident, step=job["step"], sha=job["sha"], text=text, generated_tokens=data["tokens"])
    else:
        raise Denied()
    return info(owned(ident))


def claim(db):
    from workspace_store import plugins
    db.execute("BEGIN IMMEDIATE")
    if not plugins(db)["training"]:
        pause(db)
        db.commit()
        return None
    db.execute("""UPDATE training_jobs SET status='paused' WHERE status='queued'
                  AND uid NOT IN (SELECT uid FROM accounts WHERE status='active')""")
    job = db.execute("SELECT * FROM training_jobs WHERE status='queued' ORDER BY queued,id LIMIT 1").fetchone()
    if job:
        db.execute("UPDATE training_jobs SET status='running' WHERE id=?", (job["id"],))
        audit.append(db, None, "training-start", job["id"])
    db.commit()
    return job


def execute(db, job):
    import tiny_transformer as model
    state = checked(job)
    train, valid = model.corpus(state, job["dataset"])
    initial, seconds = job["initial"], job["seconds"]
    history = json.loads(job["history"])
    if initial is None:
        initial = model.evaluate(state, valid)
    while state["step"] < job["steps"]:
        start = time.monotonic()
        count = min(INTERVAL, job["steps"]-state["step"])
        loss = sum(model.step(state, train) for _ in range(count))/count
        seconds += time.monotonic()-start
        validation = model.evaluate(state, valid)
        raw = model.encode_json(state)
        history.append([state["step"], loss, validation])
        done = state["step"] == job["steps"]
        # No write transaction is held during computation. A late save cannot undo a
        # cancellation, plugin shutdown, account removal or requeue.
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""UPDATE training_jobs SET step=?,checkpoint=?,sha=?,initial=?,loss=?,
             validation=?,seconds=?,status=?,history=? WHERE id=? AND queued=? AND status='running'
             AND uid IN (SELECT uid FROM accounts WHERE status='active')
             AND EXISTS (SELECT 1 FROM workloads WHERE name='training' AND enabled=1)""",
             (state["step"], raw, sha(raw), initial, loss, validation, seconds, "completed" if done else "running",
              model.encode_json(history), job["id"], job["queued"])).rowcount
        if changed and done:
            audit.append(db, None, "training-complete", job["id"])
        db.commit()
        if not changed:
            return


def drain(store):
    import fcntl
    from knowledge_index import KnowledgeIndex
    import workspace_store
    if not (store/"knowledge.sqlite3").is_file():
        return
    lock = os.open(store, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with KnowledgeIndex(store, managed=True) as index:
            db = index.conn
            db.row_factory = sqlite3.Row
            workspace_store.install(db)
            # Exclusive worker ownership proves an earlier worker has exited.
            db.execute("UPDATE training_jobs SET status='paused' WHERE status='running'")
            while (job := claim(db)) is not None:
                try:
                    execute(db, job)
                except (ArithmeticError, KeyError, TypeError, IndexError, ValueError):
                    db.rollback()
                    db.execute("BEGIN IMMEDIATE")
                    if db.execute("""UPDATE training_jobs SET status='failed' WHERE id=? AND queued=?
                                  AND status='running'""", (job["id"], job["queued"])).rowcount:
                        audit.append(db, None, "training-failed", job["id"])
                    db.commit()
    finally:
        os.close(lock)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_absolute():
        sys.exit(2)
    drain(Path(sys.argv[1]))
