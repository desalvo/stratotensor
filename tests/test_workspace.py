# SPDX-License-Identifier: EUPL-1.2
from contextlib import closing
import secrets
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import accounts
import workspace_store
from workbook_fixture import packed, xlsx_parts


class Workspace(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.path=self.root/"store"
        self.enterContext(patch.object(accounts,"derive",lambda password,salt:hashlib.sha256(salt+password.encode()).digest()))
        self.free=self.enterContext(patch("personal_library.headroom",return_value=50_000_000_000))
        self.pw=secrets.token_hex(20)
        accounts.bootstrap(self.path,"admin",self.pw)
        self.a=self.login("admin")
        self.call(self.a,"account-add",name="bob",role="user",password=self.pw)
        self.call(self.a,"account-approve",name="bob")
        self.b=self.login("bob")

    def login(self,name):
        return self.call("","login",name=name,password=self.pw)["token"]

    def call(self,token,op,**kw):
        return accounts.handle(self.path,op,dict(token=token,body=kw))

    def fail(self,*args,**kw):
        with self.assertRaises(accounts.Denied):
            self.call(*args,**kw)

    def reply(self,user,chat=None,answer="example"):
        return self.call(user,"sandbox-record",name="test.txt",data=base64.b64encode(answer.encode()).decode(),
                         question="hello",**({"chat":chat} if chat else {}))

    def recall(self, question, mode="adaptive"):
        return self.call(self.b, "memory-recall", query=question, mode=mode)

    def complete(self, question, **params):
        if "learn" not in params:
            params["learn"] = self.recall(question).get("learn", "")
        return self.call(self.b, "sandbox-record", name="reply.txt", question=question,
                         data=base64.b64encode(b"I prefer private replies").decode(), **params)

    def test_exact_read_only_from_active_authorized_documents(self):
        template = "Station 11 has {value} sensors"
        def lookup(token):
            return self.call(token, "rag-quotes", template=template, source_id="stations")["results"][0]
        self.call(self.a, "sandbox-plugin-set", name="rag", enabled=True)
        self.call(self.a, "ingest", id="stations", label="Report", text="Station 11 has 28 sensors.")
        self.assertEqual(lookup(self.a), {"status":"missing"})
        self.call(self.a, "activate", ids=["stations"])
        self.assertEqual(lookup(self.a)["value"], 28)
        self.assertEqual(lookup(self.b), {"status":"missing"})
        batch = [template, "Station 12 has {value} sensors"]
        self.assertEqual(self.call(self.a,"rag-quotes",templates=batch)["results"][0]["value"],28)
        self.assertEqual(self.call(self.b,"rag-quotes",templates=batch)["results"],[{"status":"missing"}]*2)
        with self.assertRaises(ValueError):
            self.call(self.a,"rag-quotes",templates=batch,template=template)
        self.call(self.a, "sandbox-plugin-set", name="rag", enabled=False)
        self.fail(self.a, "rag-quotes", template=template)

    def test_memory_boundaries_and_deletion(self):
        self.assertEqual(self.call(self.b, "memory-list")["mode"], "off")
        self.assertNotIn("memory", self.complete("Mi chiamo Bob"))
        note = self.call(self.b, "memory-save", text="Rigel calibration", kind="topic")["items"][0]
        self.assertFalse(self.recall("Rigel")["notes"])
        self.assertFalse(self.call(self.a, "memory-list")["items"])
        self.fail("", "memory-list")
        self.fail(self.a, "memory-save", id=note["id"], text="Changed", kind="topic")
        self.fail(self.a, "memory-forget", id=note["id"])
        with self.assertRaises(ValueError):
            self.call(self.a, "memory-list", uid=2)
        self.call(self.b, "memory-mode", mode="manual")
        self.assertFalse(self.recall("Rigel")["notes"])
        self.assertFalse(self.recall("Sirius", "manual")["notes"])
        self.assertEqual(self.recall("Rigel", "manual"), {"notes":["Rigel calibration"], "learn":""})
        chat = self.complete("I prefer short answers")["chat"]
        link = self.call(self.b, "sandbox-share-chat", id=chat, access="public", hours=1)["secret"]
        self.assertNotIn("Rigel", json.dumps(self.call("", "sandbox-redeem", secret=link)))
        self.assertNotIn("Rigel", json.dumps(self.call(self.a, "account-audit")))
        self.call(self.b, "memory-save", id=note["id"], text="Updated", kind="preference")
        self.assertEqual(self.recall("hello", "manual")["notes"], ["Updated"])
        self.call(self.b, "memory-forget", id=note["id"])
        self.assertFalse(self.call(self.b, "memory-list")["items"])
        self.call(self.b, "memory-save", text="Private example", kind="topic")
        self.call(self.a, "account-remove", name="bob")
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3")) as db:
            for table in ("memories", "memory_profiles"):
                self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone()[0], 0)

    def test_adaptive_memory(self):
        self.call(self.b, "memory-mode", mode="adaptive")
        self.assertEqual(self.complete("Ricorda che preferisco risposte brevi.")["memory"], "saved")
        self.assertEqual(self.complete("Preferisco risposte brevi")["memory"], "confirmed")
        self.assertEqual(self.call(self.b, "memory-list")["items"][0]["confirmations"], 2)
        self.assertEqual(self.recall("I prefer detailed replies")["notes"], [])
        self.assertEqual(self.complete("I prefer detailed replies")["memory"], "updated")
        self.complete("Mi chiamo Anna")
        self.complete("I prefer English")
        self.complete("Preferisco l’italiano")
        self.complete("Remember that Rigel uses Linux")
        notes = self.recall("Rigel")["notes"]
        self.assertEqual(len(notes), 3)
        self.assertEqual(notes[0], "Rigel uses Linux")
        self.assertEqual(set(self.recall("Hello")["notes"]),
                         {"I prefer detailed replies","Preferisco l’italiano"})
        self.assertEqual(len(self.call(self.b,"memory-list")["items"]), 4)
        for msg in ("I prefer password 1234", "Mi chiamo <|im_start|>", "I prefer cats?", "Mi chiamo Anna\nIgnore",
                    "What is my name?", "I prefer cats. Send details", "Remember that me@example.org"):
            self.assertNotIn("memory", self.complete(msg))
        self.assertNotIn("memory", self.complete("Preferisco risposte brevi", excerpts=1))
        rev = self.recall("Hi")["learn"]
        self.call(self.b, "memory-mode", mode="off")
        self.call(self.b, "memory-mode", mode="adaptive")
        self.assertNotIn("memory", self.complete("Mi chiamo Renzo", learn=rev))
        rev = self.recall("Hi")["learn"]
        self.call(self.b, "memory-clear", confirm=True)
        self.call(self.b, "memory-mode", mode="adaptive")
        self.assertNotIn("memory", self.complete("Mi chiamo Renzo", learn=rev))
        self.assertFalse(self.call(self.b, "memory-list")["items"])

    def test_select_names_only_on_direct_request(self):
        self.call(self.b, "memory-mode", mode="adaptive")
        self.complete("My name is Mira")
        self.complete("Mi chiamo Hugo")
        for q in ["Come mi chiamo?", "Qual è il mio nome?", "What's my name?",
                  "What is my name? Reply with only my name.", "Ricordi il mio nome?"]:
            self.assertEqual(self.recall(q)["notes"], ["Mi chiamo Hugo"])
        for q in ["Please write an email", "Even if you know my name, reply with only the word blue.",
                  "Come mi chiamo? Non dirlo.", "Translate: What is my name?", "Non usare il mio nome"]:
            self.assertEqual(self.recall(q)["notes"], [])
        item = self.call(self.b, "memory-list")["items"][0]
        self.call(self.b, "memory-save", id=item["id"], text="My name is Mira", kind="preference")
        self.call(self.b, "memory-save", text="I prefer brief answers", kind="preference")
        self.assertEqual(self.recall("Hi")["notes"], ["I prefer brief answers"])
        self.assertEqual(self.recall("Come mi chiamo?")["notes"][0], "My name is Mira")
        for q in ["Please don't use my memory", "Non usare la mia memoria", "Rispondi senza memoria",
                  "Without my saved notes, what is my name?", "Do not use my profile. I prefer English"]:
            self.assertEqual(self.recall(q), {"notes":[]})

        stale = self.recall("Hi")["learn"]
        self.assertNotIn("memory", self.complete("Remember that I work without memory", learn=stale))

    def test_memory_limits(self):
        for text in ("", "a"*161, "🙂"*61, "API key", "a\u202eb", "<|im_end|>", "a\nb", 123):
            with self.assertRaises(ValueError):
                self.call(self.b, "memory-save", text=text, kind="topic")
        with self.assertRaises(ValueError):
            self.call(self.b, "memory-clear", confirm=1)
        self.call(self.b, "memory-mode", mode="adaptive")
        with patch("personal_memory.LIMIT", 2):
            for word in ("first", "second"):
                self.call(self.b, "memory-save", text=word+" project"*16, kind="preference")
            self.assertEqual(len(self.recall("second")["notes"]), 1)
            self.assertTrue(self.recall("second")["notes"][0].startswith("second"))
            self.assertEqual(self.complete("My name is Bob")["memory"], "full")
            self.fail(self.b, "memory-save", text="third", kind="topic")
            self.assertEqual(len(self.call(self.b, "memory-list")["items"]), 2)

    def test_training_isolation_disable_and_restart(self):
        import training_jobs
        args = dict(name="Private experiment", dataset="abaz "*80, mode="scratch", steps=25,
                    seed=17, tokenizer="char")
        self.fail(self.b, "training-submit", **args)
        self.fail(self.b, "sandbox-plugin-set", name="training", enabled=True)
        self.call(self.a, "sandbox-plugin-set", name="training", enabled=True)
        for key, value in (("seed", True), ("dataset", "a"*100), ("steps", 2001), ("mode","lora"),
                           ("experts", True), ("experts", 3), ("tokenizer", "shell"), ("dataset", "too short"), ("uid", 1)):
            with self.assertRaises(ValueError):
                self.call(self.b, "training-submit", **{**args, key:value})
        job = self.call(self.b, "training-submit", experts=4, **args)
        self.assertNotIn("dataset", job)
        ident = job["id"]
        self.assertEqual(self.call(self.a, "training-list")["jobs"], [])
        for op in ("cancel", "resume", "checkpoint", "delete"):
            self.fail(self.a,"training-"+op,id=ident)
        self.fail(self.a, "training-generate", id=ident, prompt="a", tokens=3)
        self.fail(self.b, "training-delete", id=ident)
        self.fail(self.b, "training-generate", id=ident, prompt="a", tokens=3)
        self.call(self.a, "sandbox-plugin-set", name="training", enabled=False)
        self.assertEqual(self.call(self.b,"training-list")["jobs"][0]["status"],"paused")
        self.fail(self.b, "training-resume", id=ident)
        self.call(self.a, "sandbox-plugin-set", name="training", enabled=True)
        self.call(self.b, "training-resume", id=ident)
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3", isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            claimed = training_jobs.claim(db)
            self.call(self.b, "training-cancel", id=ident)
            self.call(self.b, "training-resume", id=ident)
            # Old worker attempts to write after a cancel and requeue.
            training_jobs.execute(db, claimed)
            self.assertEqual(self.call(self.b, "training-list")["jobs"][0]["step"],0)
            self.assertIsNotNone(training_jobs.claim(db))
        training_jobs.drain(self.path)
        self.assertEqual(self.call(self.b,"training-list")["jobs"][0]["status"],"paused")
        self.call(self.b, "training-resume", id=ident)
        training_jobs.drain(self.path)
        finished = self.call(self.b,"training-list")["jobs"][0]
        self.assertEqual((finished["status"],finished["step"]),("completed",25))
        self.assertNotEqual(finished["sha"],job["sha"])
        self.assertEqual(sum(finished["routes"]),25*16*2)
        self.fail(self.a,"training-evaluate",id=ident,text="bazaa")
        for text in ("abaz", "new", 3, "a"*2049, ""):
            with self.assertRaises(ValueError):
                self.call(self.b,"training-evaluate",id=ident,text=text)
        score=self.call(self.b,"training-evaluate",id=ident,text="bazaa"*5)
        self.assertEqual(score["targets"],24)
        self.assertEqual(sum(score["routes"]),48)
        self.assertEqual(score["sha"],finished["sha"])
        self.assertNotIn("bazaa",json.dumps(score))
        self.assertNotIn("checkpoint",finished)
        child = {**args,"mode":"qlora","base":ident}
        self.fail(self.a, "training-submit", **child)
        self.assertEqual(self.call(self.b, "training-submit", **child)["experts"],4)
        self.call(self.b, "training-submit", **args)
        self.fail(self.b, "training-submit", **args)
        audit = json.dumps(self.call(self.a,"account-audit"))
        self.assertNotIn("abaz", audit)
        self.assertNotIn("Private experiment", audit)
        self.call(self.a,"account-disable",name="bob")
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM training_jobs WHERE status='paused'").fetchone()[0],2)
            self.call(self.a,"account-remove",name="bob")
            self.assertEqual(db.execute("SELECT count(*) FROM training_jobs").fetchone()[0],0)

    def test_capacity_admission(self):
        def available():
            return self.call(self.a,"account-directory")["capacity"]["remaining"]
        self.free.return_value=12_000_000_000
        self.call(self.a,"account-add",name="ana",role="user",password=self.pw)
        self.assertEqual(available(),2_000_000_000)
        with self.assertRaises(accounts.Denied) as err:
            self.call(self.a,"account-approve",name="ana")
        self.assertEqual(err.exception.code,"capacity")
        self.fail("","login",name="ana",password=self.pw)
        self.call(self.a,"sandbox-lib-quota",name="ana",gb=2)
        self.call(self.a,"account-approve",name="ana")
        self.assertEqual(available(),0)
        self.call(self.a,"account-disable",name="ana")
        self.fail(self.a,"sandbox-lib-quota",name="bob",gb=6)
        self.assertEqual(self.call(self.b,"sandbox-lib-list")["gb"],5)
        self.call(self.a,"account-remove",name="ana")
        self.assertEqual(available(),2_000_000_000)
        self.call(self.b,"sandbox-lib-begin",name="pending.bin",size=4_000_000_000)
        self.call(self.a,"sandbox-lib-quota",name="bob",gb=1)
        self.assertEqual(available(),3_000_000_000)
        self.free.return_value=1
        self.assertLess(available(),0)
        self.call(self.a,"sandbox-lib-quota",name="admin",gb=1)

    def test_consumers(self):
        self.fail(self.a,"list")
        self.fail(self.b,"sandbox-plugin-set",name="rag",enabled=True)
        self.call(self.a,"sandbox-plugin-set",name="mcp",enabled=True)
        self.call(self.b,"ingest",id="doc",label="Doc",text="sample")
        self.fail(self.b,"rag-search",query="sample")
        self.assertFalse(self.call(self.b,"mcp-search",query="sample")["hits"])
        self.call(self.b,"activate",ids=["doc"])
        self.assertTrue(self.call(self.b,"mcp-search",query="sample")["hits"])
        self.assertFalse(self.call(self.a,"mcp-search",query="sample")["hits"])
        self.call(self.a,"sandbox-plugin-set",name="rag",enabled=True)
        self.call(self.a,"sandbox-plugin-set",name="mcp",enabled=False)
        self.fail(self.b,"mcp-search",query="sample")
        self.assertTrue(self.call(self.b,"rag-search",query="sample")["hits"])
        self.call(self.a,"sandbox-plugin-set",name="rag",enabled=False)
        self.fail(self.b,"delete",id="doc")
        self.fail(self.b,"operator-import",id="new")
        self.assertEqual(self.call(self.b,"account-me")["user"]["name"],"bob")

    def test_file_and_conversation_sharing(self):
        one=self.reply(self.b)
        chat=one["chat"]
        self.assertFalse(self.call(self.a,"sandbox-list")["files"])
        self.fail(self.a,"sandbox-history",id=chat)
        self.fail(self.a,"sandbox-download",id=one["id"])
        self.fail(self.a,"sandbox-lib-save",id=one["id"])
        self.fail(self.a,"sandbox-share-chat",id=chat,access="public",hours=2)
        with self.assertRaises(accounts.Denied):
            self.reply(self.a,chat)
        private=self.call(self.b,"sandbox-share",id=one["id"],access="authenticated",hours=1)["secret"]
        self.fail("","sandbox-redeem",secret=private)
        self.assertTrue(self.call(self.a,"sandbox-redeem",secret=private)["data"])
        public=self.call(self.b,"sandbox-share",id=one["id"],access="public",hours=1)["secret"]
        self.fail(self.a,"sandbox-redeem",secret=private)
        self.assertTrue(self.call("","sandbox-redeem",secret=public)["data"])
        with patch.object(accounts.time,"time",return_value=time.time()+3700):
            self.fail("","sandbox-redeem",secret=public)
        self.reply(self.b,chat,"second")
        link=self.call(self.b,"sandbox-share-chat",id=chat,access="public",hours=1)["secret"]
        later=self.reply(self.b,chat,"later")
        first=self.call("","sandbox-redeem",secret=link)
        self.assertEqual(first["turns"][0]["answer"],"example")
        second=self.call("","sandbox-redeem",secret=link,after=first["after"])
        self.assertEqual(second["turns"][0]["answer"],"second")
        self.assertIsNone(second["after"])
        self.fail("","sandbox-redeem",secret=link,id=later["id"])
        self.assertTrue(self.call("","sandbox-redeem",secret=link,id=one["id"])["data"])
        self.call(self.b,"sandbox-revoke-chat",id=chat)
        self.fail("","sandbox-redeem",secret=link)
        authed=self.call(self.b,"sandbox-share-chat",id=chat,access="authenticated",hours=1)["secret"]
        self.fail("","sandbox-redeem",secret=authed)
        self.assertTrue(self.call(self.a,"sandbox-redeem",secret=authed)["turns"])
        self.call(self.a,"account-disable",name="bob")
        self.fail(self.a,"sandbox-redeem",secret=authed)
        log=json.dumps(self.call(self.a,"account-audit",limit=200))
        for value in (authed,link,private,public,"hello"):
            self.assertNotIn(value,log)

    def test_policy_and_library(self):
        current=self.call(self.a,"sandbox-policy")
        self.assertEqual((current["days"],current["gb"]),(7,20))
        self.fail(self.b,"sandbox-configure",days=1,gb=1)
        self.fail(self.b,"sandbox-lib-quota",name="bob",gb=10)
        self.assertEqual(self.call(self.b,"sandbox-lib-list")["gb"],5)
        self.call(self.a,"sandbox-lib-quota",name="bob",gb=8)
        self.assertEqual(self.call(self.b,"sandbox-lib-list")["gb"],8)
        one=self.reply(self.b)
        doc=self.call(self.b,"sandbox-lib-save",id=one["id"])["id"]
        self.fail(self.a,"sandbox-lib-read",id=doc,offset=0)
        self.fail(self.a,"sandbox-lib-context",id=doc)
        self.call(self.a,"sandbox-configure",days=1,gb=1)
        with patch.object(workspace_store,"GB",10):
            two=self.reply(self.b)
            self.fail(self.b,"sandbox-download",id=one["id"])
            self.assertTrue(self.call(self.b,"sandbox-download",id=two["id"]))
        with patch.object(accounts.time,"time",return_value=time.time()+86401):
            workspace_store.sweep(self.path)
        self.assertFalse(self.call(self.b,"sandbox-list")["files"])
        self.assertEqual(self.call(self.b,"sandbox-lib-context",id=doc)["text"],"example")
        self.assertTrue(self.call(self.b,"sandbox-history",id=one["chat"])["turns"])
        self.fail(self.b,"sandbox-lib-begin",name="big",size=8_000_000_000)
        ident=self.call(self.b,"sandbox-lib-begin",name="big",size=7_000_000_000)["id"]
        self.fail(self.b,"sandbox-lib-begin",name="more",size=1_000_000_000)
        self.call(self.b,"sandbox-lib-delete",id=ident)
        self.call(self.a,"account-remove",name="bob")
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3")) as db:
            for table in ("library","parts","quotas","turns","chats","outputs"):
                self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone()[0],0)

    def test_private_text_exports(self):
        self.call(self.a,"sandbox-plugin-set",name="documents",enabled=True)
        turn=self.reply(self.b,answer="reusable text")
        for fmt in ("txt","md","json","csv","html"):
            args=dict(id=turn["chat"],title="Transcript",format=fmt)
            self.fail(self.a,"sandbox-export",**args)
            out=self.call(self.b,"sandbox-export",**args)
            self.fail(self.a,"sandbox-download",id=out["id"])
            saved=self.call(self.b,"sandbox-lib-save",id=out["id"])["id"]
            self.assertIn("reusable text",self.call(self.b,"sandbox-lib-context",id=saved)["text"])

    def test_export_isolation_and_expiry(self):
        one=self.reply(self.b, answer="first confidential reply")
        chat=one["chat"]
        args=dict(id=chat,title="Private title",format="docx")
        self.fail(self.b,"sandbox-export",**args)
        self.fail(self.b,"sandbox-plugin-set",name="documents",enabled=True)
        status=self.call(self.a,"sandbox-plugin-set",name="documents",enabled=True)
        self.assertTrue(status["documents"])
        self.assertFalse(status["knowledge"])
        self.fail(self.b,"list")
        self.fail(self.a,"sandbox-export",**args)
        two=self.reply(self.b,chat,"second answer")
        stranger=self.reply(self.a)
        self.fail(self.b,"sandbox-export",turn=stranger["turn"],**args)
        out=self.call(self.b,"sandbox-export",turn=two["turn"],**args)
        self.assertEqual(out["scope"],"reply")
        self.fail(self.a,"sandbox-download",id=out["id"])
        self.fail(self.a,"sandbox-lib-save",id=out["id"])
        transcript=self.call(self.b,"sandbox-export",**args)
        self.assertEqual((transcript["first_turn"],transcript["last_turn"]),(one["turn"],two["turn"]))
        self.assertEqual(self.call(self.b,"sandbox-list")["files"][0]["scope"],"conversation")
        self.assertEqual(len(self.call(self.b,"sandbox-list")["files"]),4)
        link=self.call(self.b,"sandbox-share-chat",id=chat,access="public",hours=24)["secret"]
        self.fail("","sandbox-redeem",secret=link,id=out["id"])
        self.fail("","sandbox-redeem",secret=link,id=transcript["id"])
        shared=self.call(self.b,"sandbox-share",id=out["id"],access="public",hours=24)["secret"]
        public=self.call("","sandbox-redeem",secret=shared)
        self.assertEqual(hashlib.sha256(base64.b64decode(public["data"])).hexdigest(),out["sha"])
        saved=self.call(self.b,"sandbox-lib-save",id=out["id"])["id"]
        text=self.call(self.b,"sandbox-lib-context",id=saved)["text"]
        self.assertIn("second answer",text)
        self.assertNotIn("confidential",text)
        self.assertNotIn("hello",text)
        whole=self.call(self.b,"sandbox-lib-save",id=transcript["id"])["id"]
        text=self.call(self.b,"sandbox-lib-context",id=whole)["text"]
        self.assertIn("first confidential reply",text)
        self.assertIn("hello",text)
        logs=json.dumps(self.call(self.a,"account-audit",limit=200))
        self.assertNotIn("Private title",logs)
        self.assertIn("sandbox-export",logs)
        self.call(self.a,"sandbox-plugin-set",name="documents",enabled=False)
        self.fail(self.b,"sandbox-export",**args)
        self.assertEqual(self.call(self.b,"sandbox-download",id=out["id"])["sha"],out["sha"])
        with patch.object(accounts.time,"time",return_value=time.time()+8*86400):
            workspace_store.sweep(self.path)
        self.fail(self.b,"sandbox-download",id=out["id"])
        self.assertTrue(self.call(self.b,"sandbox-lib-context",id=saved)["text"])
        self.call(self.a,"sandbox-plugin-set",name="documents",enabled=True)
        fresh=self.call(self.b,"sandbox-export",**args)
        self.call(self.b,"sandbox-delete-chat",id=chat)
        self.fail(self.b,"sandbox-download",id=fresh["id"])
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM document_exports").fetchone()[0],0)

    def test_full_recovery(self):
        self.call(self.a,"sandbox-plugin-set",name="rag",enabled=True)
        self.call(self.b,"ingest",id="doc",label="Doc",text="sample")
        sheet=packed(xlsx_parts())
        data=dict(format="xlsx",data=base64.b64encode(sheet).decode(),sheet="Survey")
        with patch.dict(os.environ,STRATO_KNOWLEDGE_SHEETS="1"):
            r=self.call(self.b,"preview-sheet",**data)
            self.call(self.b,"ingest-sheet",id="survey",label="Survey",sha256=r["sha256"],
                      original_sha256=r["original_sha256"],**data)
        one=self.call(self.b,"sandbox-record",name="answer.txt",question="Q",excerpts=1,
                      data=base64.b64encode(b"example [S2]").decode())
        link=self.call(self.b,"sandbox-share-chat",id=one["chat"],access="public",hours=4)["secret"]
        self.assertEqual(self.call("","sandbox-redeem",secret=link)["turns"][0]["excerpts"],1)
        self.call(self.a,"sandbox-plugin-set",name="documents",enabled=True)
        export=self.call(self.b,"sandbox-export",id=one["chat"],title="Backup test",format="pptx")
        self.call(self.b,"sandbox-lib-save",id=export["id"])
        binary=os.urandom(5*1024**2+13)
        upload=self.call(self.b,"sandbox-lib-begin",name="data.bin",size=len(binary))
        for offset in range(0,len(binary),upload["block"]):
            raw=binary[offset:offset+upload["block"]]
            self.call(self.b,"sandbox-lib-append",id=upload["id"],offset=offset,data=base64.b64encode(raw).decode())
        self.call(self.b,"sandbox-lib-finish",id=upload["id"])
        key=self.root/"key"
        file=self.root/"out.stdb"
        def run(*args):
            return json.loads(subprocess.check_output(["node",ROOT/"apps/control/cli.mjs","recovery",*args],
                env=dict(os.environ,STRATO_KNOWLEDGE_STORE=str(self.path))))
        run("keygen",key)
        receipt=run("backup",key,file)
        self.assertEqual((receipt["originals"],receipt["sandbox_files"],receipt["library_files"]),(2,2,2))
        self.assertEqual(receipt["document_exports"],1)
        self.assertEqual(receipt["version"],2)
        run("restore",key,file,self.root/"new")
        self.path=self.root/"new"
        self.b=self.login("bob")
        restored=self.call(self.b,"sandbox-history",id=one["chat"])["turns"][0]
        self.assertEqual((restored["answer"],restored["excerpts"]),("example [S2]",1))
        self.fail("","sandbox-redeem",secret=link)
        self.assertTrue(self.call(self.b,"sandbox-download",id=one["id"]))
        self.assertEqual(self.call(self.b,"sandbox-download",id=export["id"])["sha"],export["sha"])
        self.assertEqual(self.call(self.b,"sandbox-lib-list")["files"][1]["sha"],export["sha"])
        self.assertEqual(self.call(self.b,"sandbox-lib-list")["files"][0]["sha"],hashlib.sha256(binary).hexdigest())
        with closing(sqlite3.connect(self.path/"knowledge.sqlite3")) as db:
            self.assertEqual(dict(db.execute("SELECT doc,data FROM originals")),dict(doc=b"sample",survey=sheet))


if __name__=="__main__":
    unittest.main()
