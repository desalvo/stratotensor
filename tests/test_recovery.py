# SPDX-License-Identifier: EUPL-1.2
import hashlib
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import accounts
from knowledge_index import KnowledgeIndex


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = self.base / "db"
        self.key = self.base / "key"
        self.archive = self.base / "test.stdb"
        self.dest = self.base / "restored"
        self.password = secrets.token_hex(16)
        self.run_cli("keygen", self.key)

    def run_cli(self, *args, fail=False, store=None):
        result = subprocess.run(["node", str(ROOT / "apps/control/cli.mjs"), "recovery", *args],
            env=dict(os.environ, STRATO_KNOWLEDGE_STORE=str(store or self.store)),
            capture_output=True, timeout=30)
        self.assertNotIn(self.password.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode != 0, fail, result.stderr)
        if fail:
            self.assertFalse(result.stdout)
            return result.stderr
        return json.loads(result.stdout)

    def call(self, actor, op, **data):
        return accounts.handle(self.store, op, dict(token=actor, body=data))

    def test_roundtrip(self):
        accounts.bootstrap(self.store, "admin", self.password)
        root = self.call("", "login", name="admin", password=self.password)["token"]
        self.call(root, "sandbox-plugin-set", name="rag", enabled=True)
        self.call(root, "account-add", name="anna", role="user", password=self.password)
        for name in ("admin","anna"):
            self.call(root,"sandbox-lib-quota",name=name,gb=1)
        self.call(root, "account-approve", name="anna")
        self.call(root, "account-group-add", name="physics", members=["anna"])
        reader = self.call("", "login", name="anna", password=self.password)["token"]
        self.call(root, "sandbox-plugin-set", name="training", enabled=True)
        run = self.call(reader, "training-submit", name="Toy model", mode="scratch",
                        tokenizer="char", dataset="Training sample "*24, seed=7, steps=4)
        self.call(reader, "memory-mode", mode="manual")
        self.call(reader, "memory-save", text="Personal observatory", kind="topic")
        self.call(root, "ingest", id="note", label="Report", text="Telescope data")
        self.call(root, "ingest", id="second", label="Private", text="Invisible")
        self.call(root, "share", id="note", audience="selected", groups=["physics"], users=[])
        self.call(reader, "activate", ids=["note"])
        secret = self.call(root, "account-mfa-start", password=self.password)["secret"]
        self.call(root, "account-mfa-confirm", otp=accounts.totp(secret, int(time.time())//30))
        self.call(reader, "account-mfa-start", password=self.password)
        captured = self.run_cli("backup", self.key, self.archive)
        raw = self.archive.read_bytes()
        for value in (b"SQLite format", b"Telescope data", secret.encode(), b"physics", b"Personal observatory", b"Training sample"):
            self.assertNotIn(value, raw)
        self.assertEqual(captured["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(captured["users"], 2)
        self.assertEqual(captured["documents"], 2)
        self.assertEqual(self.run_cli("verify", self.key, self.archive)["audit_head"], captured["audit_head"])
        self.assertTrue(self.call(reader, "rag-search", query="Telescope")["hits"])
        self.call(root, "delete", id="note")
        self.assertTrue(self.run_cli("compare", self.key, self.archive)["continuity"])
        self.run_cli("restore", self.key, self.archive, self.store, fail=True)
        self.assertFalse(self.call(reader, "list")["sources"])
        self.run_cli("restore", self.key, self.archive, self.dest)
        self.store = self.dest
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.store / "knowledge.sqlite3").stat().st_mode & 0o777, 0o600)
        for token in (reader, root):
            with self.assertRaises(accounts.Denied):
                self.call(token, "list")
        with self.assertRaises(accounts.Denied):
            self.call("", "login", name="admin", password=self.password)
        root = self.call("", "login", name="admin", password=self.password,
                         otp=accounts.totp(secret, int(time.time())//30+1))["token"]
        self.assertTrue(self.call(root, "account-audit", action="recovery-restore")["events"])
        reader = self.call("", "login", name="anna", password=self.password)["token"]
        self.assertFalse(self.call(root, "memory-list")["items"])
        restored = self.call(reader, "training-list")["jobs"][0]
        self.assertEqual((restored["sha"], restored["status"]), (run["sha"], "paused"))
        self.assertFalse(self.call(root,"training-list")["jobs"])
        self.call(reader, "training-resume", id=restored["id"])
        import training_jobs
        training_jobs.drain(self.store)
        self.assertEqual(self.call(reader, "training-list")["jobs"][0]["status"], "completed")
        self.assertEqual(self.call(reader, "memory-recall", query="observatory", mode="manual")["notes"],
                         ["Personal observatory"])
        self.assertEqual([x["id"] for x in self.call(reader, "list")["sources"]], ["note"])
        self.assertEqual(self.call(reader, "rag-search", query="Telescope")["hits"][0]["text"], "Telescope data")
        self.assertTrue(self.run_cli("compare", self.key, self.archive)["continuity"])

    def test_bad_inputs_never_publish(self):
        with KnowledgeIndex(self.store) as idx:
            idx.ingest("record", "Example", b"Archive")
        self.run_cli("backup", self.key, self.archive)
        self.run_cli("backup", self.key, self.archive, fail=True)
        self.run_cli("keygen", self.key, fail=True)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.archive.stat().st_mode & 0o777, 0o600)
        other = self.base / "other"
        self.run_cli("keygen", other)
        self.run_cli("restore", other, self.archive, self.dest, fail=True)
        raw = self.archive.read_bytes()
        bad = self.base / "bad"
        for i in [0, 10, 20, 56, len(raw)-1]:
            bad.write_bytes(raw[:i]+bytes([raw[i]^1])+raw[i+1:])
            bad.chmod(0o600)
            self.run_cli("restore", self.key, bad, self.dest, fail=True)
        bad.write_bytes(raw[:-1])
        self.run_cli("restore", self.key, bad, self.dest, fail=True)
        self.assertFalse(self.dest.exists())
        alias = self.base / "link"
        alias.symlink_to(self.key)
        self.run_cli("verify", alias, self.archive, fail=True)
        self.key.chmod(0o644)
        self.run_cli("verify", self.key, self.archive, fail=True)
        self.key.chmod(0o600)
        self.run_cli("restore", self.key, self.archive, self.dest)
        with KnowledgeIndex(self.dest) as idx:
            self.assertTrue(idx.search("Archive"))

    def test_audit_fork_and_corruption(self):
        accounts.bootstrap(self.store, "admin", self.password)
        self.run_cli("backup", self.key, self.archive)
        self.run_cli("restore", self.key, self.archive, self.dest)
        newer = self.base / "second"
        self.run_cli("backup", self.key, newer)
        error = self.run_cli("compare", self.key, newer, store=self.dest, fail=True)
        self.assertIn(b"diverge", error)
        with closing(sqlite3.connect(self.store / "knowledge.sqlite3")) as db, db:
            db.execute("UPDATE audit_events SET action='different' WHERE seq=1")
        self.run_cli("compare", self.key, self.archive, fail=True)
        bad = self.base / "broken"
        self.run_cli("backup", self.key, bad, fail=True)
        self.assertFalse(bad.exists())

    def test_migration_backup(self):
        with KnowledgeIndex(self.store) as idx:
            idx.ingest("note", "Note", b"Recovery")
            db = idx.conn
            db.executescript(accounts.SCHEMA)
            uid = accounts.provision(db, dict(name="original", role="admin", password=self.password), {}, True)
            db.execute("INSERT INTO owners(doc,uid) VALUES('note',?)", (uid,))
            db.execute("PRAGMA user_version=4")
        self.assertEqual(self.run_cli("backup", self.key, self.archive)["schema"], 4)
        self.run_cli("restore", self.key, self.archive, self.dest)
        accounts.migrate(self.dest, "original")
        self.store = self.dest
        token = self.call("", "login", name="admin", password=self.password)["token"]
        self.call(token, "sandbox-plugin-set", name="rag", enabled=True)
        self.assertTrue(self.call(token, "list")["sources"][0]["owned"])


if __name__ == "__main__":
    unittest.main()
