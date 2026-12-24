# SPDX-License-Identifier: EUPL-1.2
import secrets
import base64
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import accounts
import identity_ldap
from knowledge_index import KnowledgeIndex

PW = secrets.token_hex(20)
PLUGINS = {"lab": {"type": "ldap", "url": "ldaps://example.org", "dn": "uid={uid},dc=example"},
           "institution": {"type": "oidc"}, "community": {"type": "github"}}


class AccountTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name)
        self.enterContext(patch("personal_library.headroom",return_value=50_000_000_000))
        self.enterContext(patch.dict(os.environ, STRATO_AUTH_PLUGINS=json.dumps(PLUGINS)))
        # Run the production KDF separately in the HTTP test.
        self.enterContext(patch.object(accounts, "derive", lambda p, s: accounts.hashlib.sha256(s+p.encode()).digest()))
        with KnowledgeIndex(self.store) as idx:
            idx.ingest("old", "Migrated", b"secret history")
        accounts.bootstrap(self.store, "admin", PW)
        self.root = self.call("", "login", name="admin", password=PW)["token"]
        self.call(self.root,"sandbox-plugin-set",name="rag",enabled=True)

    def call(self, token, op, **data):
        return accounts.handle(self.store, op, {"token": token, "body": data})

    def admin(self, op, **data):
        return self.call(self.root, "account-"+op, **data)

    def add(self, name, role="user", **kwargs):
        self.admin("add", name=name, role=role, password=PW, **kwargs)
        self.denied("", "login", name=name, password=PW)
        self.admin("approve", name=name)
        return self.call("", "login", name=name, password=PW)["token"]

    def denied(self, token, op, **data):
        with self.assertRaises(accounts.Denied):
            self.call(token, op, **data)

    def test_migration_role_groups_and_revocation(self):
        with self.assertRaises(ValueError):
            KnowledgeIndex(self.store)
        with self.assertRaises(ValueError):
            accounts.bootstrap(self.store, "replace", PW)
        self.assertEqual(self.admin("directory")["groups"], ["admin", "user"])
        self.assertFalse(self.call(self.root, "list")["sources"][0]["active"])
        a = self.add("alice", groups=["admin", "user"])
        for op in ["directory", "add", "approve", "disable", "edit", "remove", "group-add", "reset-mfa"]:
            self.denied(a, "account-"+op)
        self.assertEqual(self.call(a, "list")["sources"], [])
        self.admin("edit", name="alice", role="admin", groups=["user"])
        self.denied(a, "account-me")
        a = self.call("", "login", name="alice", password=PW)["token"]
        self.denied(a, "account-remove", name="alice")
        self.assertFalse(self.call(a, "list")["sources"])
        self.admin("disable", name="alice")
        self.denied(a, "list")
        self.admin("remove", name="alice")
        self.assertEqual(len(self.admin("directory")["users"]), 1)

    def test_shared_documents_and_personal_activation(self):
        a,b = self.add("alice"), self.add("bob")
        source = dict(id="manual", label="Manual", text="secret book")
        self.call(self.root, "ingest", **source)
        self.assertEqual(self.call(a,"search",query="secret",source_id="manual")["hits"], [])
        self.denied(a, "activate", ids=["manual"])
        self.admin("group-add", name="lab", members=["alice"])
        self.call(self.root,"share",id="manual",audience="selected",users=[],groups=["lab"])
        self.assertEqual(len(self.call(a,"search",query="secret")["hits"]),1)
        self.assertEqual(self.call(a,"rag-search",query="secret")["hits"],[])
        self.assertEqual(self.call(b,"list")["sources"],[])
        self.call(a,"activate",ids=["manual"])
        self.assertEqual(self.call(a,"rag-search",query="secret")["hits"][0]["text"],"secret book")
        self.assertEqual(self.call(self.root,"rag-search",query="secret")["hits"],[])
        self.denied(a,"ingest",**source)
        self.denied(a,"delete",id="manual")
        self.denied(a,"sharing",id="manual")
        self.admin("group-edit",name="lab",new_name="research",members=["alice","bob"])
        self.assertTrue(self.call(a,"list")["sources"][0]["active"])
        self.admin("edit",name="alice",groups=["user"])
        self.assertEqual(self.call(a,"rag-search",query="secret")["hits"],[])
        self.admin("group-remove",name="research")
        self.call(self.root,"share",id="manual",audience="selected",users=["alice"],groups=[])
        self.assertFalse(self.call(a,"list")["sources"][0]["active"])
        self.assertFalse(self.call(b,"list")["sources"])
        self.call(self.root,"share",id="manual",audience="all",users=[],groups=[])
        self.call(b,"activate",ids=["manual"])
        self.assertFalse(self.call(self.root,"ingest",**source)["changed"])
        self.assertTrue(self.call(b,"list")["sources"][0]["active"])
        self.call(self.root,"ingest",**{**source,"text":"replacement"})
        self.assertFalse(self.call(b,"list")["sources"])
        self.call(self.root,"delete",id="manual")
        self.call(b,"ingest",**source)
        self.denied(b,"share",id="manual",audience="all",users=[],groups=[])
        self.denied(self.root,"delete",id="manual")
        self.call(b,"delete",id="manual")
        self.assertFalse(self.call(b,"list")["sources"])

    def test_web_workbook_and_operator_ownership(self):
        from workbook_fixture import packed, ods_parts
        a=self.add("editor")
        self.enterContext(patch.dict(os.environ, STRATO_KNOWLEDGE_SHEETS="1", STRATO_KNOWLEDGE_WEB_HOSTS="example.org"))
        payload=dict(format="ods", sheet="Survey", data=base64.b64encode(packed(ods_parts())).decode())
        receipt=self.call(a,"preview-sheet",**payload)
        self.call(a,"ingest-sheet",id="sheet",label="Test",sha256=receipt["sha256"],
                  original_sha256=receipt["original_sha256"],**payload)
        url="https://example.org/info"
        with patch("knowledge_web.download_page",return_value=(b"Torino", "d"*64, url)) as fetch:
            self.call(a,"ingest-url",id="page",label="Page",url=url)
            revision=next(x["revision"] for x in self.call(a,"list")["sources"] if x["id"]=="page")
            self.denied(self.root,"refresh-url",id="page",revision=revision)
            fetch.assert_called_once()
            self.call(a,"refresh-url",id="page",revision=revision)
        self.call(a,"operator-import",id="pdf",label="Report",text=b"Torino",kind="pdf",digest="e"*64)
        self.assertEqual(len(self.call(a,"list")["sources"]),3)
        self.assertFalse(self.call(self.root,"search",query="Torino")["hits"])
        self.assertFalse(self.call(a,"rag-search",query="Torino")["hits"])
        self.call(a,"activate",ids=["sheet","page","pdf"])
        self.assertEqual({h["source_id"] for h in self.call(a,"rag-search",query="Torino")["hits"]},{"sheet","page","pdf"})

    def test_hybrid_group_scope_and_audit(self):
        reader=self.add("alice")
        self.admin("group-add",name="lab",members=["alice"])
        self.call(self.root,"ingest",id="doc",label="Lab",text="A cold backup")
        self.call(self.root,"share",id="doc",audience="selected",users=[],groups=["lab"])
        def search(mode="hybrid"):
            return self.call(reader,"rag-search",query="salvataggio segretissimo",mode=mode)["hits"]
        self.assertFalse(search())
        self.call(reader,"activate",ids=["doc"])
        self.assertFalse(search("keyword"))
        self.assertEqual(search()[0]["source_id"],"doc")
        self.assertEqual(search("semantic")[0]["cosine"],1.0)
        self.call(reader,"ingest",id="own",label="Mine",text="backup")
        self.assertEqual(len(search()),1)
        self.assertFalse(self.call(reader,"rag-search",mode="semantic",query="backup",source_id="own")["hits"])
        for action in ("mcp-search","search"):
            with self.assertRaises((ValueError, accounts.Denied)):
                self.call(reader,action,query="backup",mode="hybrid")
        self.admin("group-edit",name="lab",new_name="lab",members=[])
        self.assertFalse(search())
        self.call(self.root,"share",id="doc",audience="all",users=[],groups=[])
        self.assertFalse(search())
        self.call(reader,"activate",ids=["doc"])
        self.assertTrue(search())
        self.call(self.root,"ingest",id="doc",label="Changed",text="backup changed")
        self.assertFalse(search())
        events=json.dumps(self.admin("audit",action="rag-search"))
        self.assertNotIn("segretissimo",events)
        self.assertIn("mode=hybrid encoder=it-en-v1 hits=1",events)
        self.assertTrue(self.admin("audit-verify")["valid"])
        self.call(self.root,"sandbox-plugin-set",name="rag",enabled=False)
        self.denied(reader,"rag-search",mode="semantic",query="backup")

    def test_account_deletion_defaults_to_document_purge(self):
        a=self.add("alice")
        self.call(a,"ingest",id="mine",label="Mine",text="content")
        self.denied(self.root,"account-remove",name="alice",transfer_to="missing")
        self.assertTrue(self.call(a,"list")["sources"])
        self.admin("remove",name="alice")
        self.denied(a,"list")
        with closing(sqlite3.connect(self.store/"knowledge.sqlite3")) as db, db:
            self.assertEqual(db.execute("SELECT count(*) FROM chunks WHERE source_id='mine'").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_admin_profile_and_reset_are_write_only(self):
        other=self.add("other","admin")
        for op,params in [("remove",{}),("remove",{"transfer_to":"other"}),("disable",{}),("edit",{"role":"user"})]:
            self.denied(other,"account-"+op,name="admin",**params)
        self.call(other,"account-edit",name="admin",first_name="Renée",last_name="De Rossi",
                  email="r@example.test",groups=["user"])
        profile=self.admin("me")["user"]
        self.assertEqual(profile["first_name"],"Renée")
        self.assertEqual(profile["role"],"admin")
        self.assertNotIn("password",json.dumps(self.admin("directory")))
        self.admin("avatar-preference",gravatar=False)
        self.assertFalse(self.admin("me")["user"]["gravatar"])
        self.call(other,"account-reset-password",name="admin",password=PW+"2")
        self.denied(self.root,"account-me")
        self.denied("","login",name="admin",password=PW)
        self.assertIn("token",self.call("","login",name="admin",password=PW+"2"))

    def test_transfer_clears_access_and_is_atomic(self):
        a=self.add("owner","admin")
        b=self.add("bob")
        c=self.add("guest")
        self.admin("add",name="pending",role="user",password=PW)
        for doc in ("one","two"):
            self.call(a,"ingest",id=doc,label=doc,text="Test document")
            self.call(a,"share",id=doc,audience="selected",users=["bob"],groups=["user"])
        self.call(b,"activate",ids=["one","two"])
        self.call(c,"activate",ids=["one"])
        for dest in ("pending","nobody"):
            self.denied(self.root,"account-remove",name="owner",transfer_to=dest)
        for dest in ("owner",None,""):
            with self.assertRaises(ValueError):
                self.admin("remove",name="owner",transfer_to=dest)
        self.assertEqual(len(self.call(a,"list")["sources"]),2)
        self.assertEqual(self.admin("remove",name="owner",transfer_to="bob"),
                         {"documents":2,"transferred_to":"bob"})
        self.denied(a,"list")
        self.assertEqual(self.call(c,"list")["sources"],[])
        rows=self.call(b,"list")["sources"]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(s["owner"]=="bob" and not s["active"] and s["audience"]=="private" for s in rows))
        self.assertFalse(self.call(b,"rag-search",query="Test")["hits"])
        self.call(b,"delete",id="one")
        event=self.admin("audit",action="account-remove",outcome="ok")["events"][0]
        self.assertEqual(event["detail"],"transfer=bob documents=2")

    def test_audit_filters_failure_rollback_and_tamper_detection(self):
        a=self.add("alice")
        self.denied(a,"account-audit")
        self.denied(a,"account-audit-verify")
        self.denied(a,"account-remove",name="admin")
        self.call(a,"ingest",id="private",label="NEVERLOG",text="NEVERLOG")
        self.call(a,"search",query="NEVERLOG")
        self.call(a,"account-mfa-start",password=PW)
        wrong = secrets.token_hex(20)
        self.denied("","login",name="alice",password=wrong)
        self.admin("edit",name="alice",email="NEVERLOG@example.org")
        entries=self.admin("audit")["events"]
        for value in (PW,wrong,a,self.root):
            self.assertNotIn(value,json.dumps(entries))
        self.assertTrue(self.admin("audit",actor="alice",outcome="denied")["events"])
        first=self.admin("audit",limit=2)
        second=self.admin("audit",limit=2,before=first["before"])
        self.assertLess(second["events"][0]["seq"],first["before"])
        with self.assertRaises(ValueError):
            self.admin("audit",limit=201)
        self.assertTrue(self.admin("audit-verify")["valid"])
        with closing(sqlite3.connect(self.store/"knowledge.sqlite3")) as db, db:
            db.execute("UPDATE audit_events SET actor='nobody' WHERE seq=2")
        self.assertFalse(self.admin("audit-verify")["valid"])

    def test_migrate_account_store_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            with KnowledgeIndex(tmp) as idx:
                idx.ingest("note","Note",b"Example")
                db=idx.conn
                db.executescript(accounts.SCHEMA)
                first=accounts.provision(db,dict(name="manager",role="admin",password=PW),{},True)
                accounts.provision(db,dict(name="admin",role="user",password=PW+"3"),{},True)
                db.execute("INSERT INTO owners(doc,uid) VALUES('note',?)",(first,))
                db.execute("PRAGMA user_version=4")
            with self.assertRaises(ValueError):
                accounts.migrate(tmp,"manager")
            with self.assertRaises(accounts.Denied):
                accounts.migrate(tmp,"admin")
            accounts.migrate(tmp,"manager","former")
            token=accounts.handle(tmp,"login",dict(token="",body=dict(name="admin",password=PW)))["token"]
            accounts.handle(tmp,"sandbox-plugin-set",dict(token=token,body=dict(name="rag",enabled=True)))
            self.assertTrue(accounts.handle(tmp,"list",dict(token=token,body={}))["sources"][0]["owned"])
            old=accounts.handle(tmp,"login",dict(token="",body=dict(name="former",password=PW+"3")))
            self.assertEqual(old["user"]["role"],"user")

    def test_audit_retention_keeps_chain(self):
        with patch("account_audit.MAX_EVENTS",4):
            for _ in range(8):
                self.admin("me")
            self.assertEqual(len(self.admin("audit")["events"]),4)
            self.assertTrue(self.admin("audit-verify")["valid"])
        with patch.dict(os.environ, STRATO_AUDIT_DAYS="1"), patch.object(accounts.time,"time",return_value=accounts.time.time()+86401):
            token=self.call("","login",name="admin",password=PW)["token"]
            self.assertEqual(len(self.call(token,"account-audit")["events"]),1)
            self.assertTrue(self.call(token,"account-audit-verify")["valid"])

    def test_ldap_mfa_and_provider_isolation(self):
        self.admin("add",name="researcher",role="user",provider="lab",subject="rs")
        self.admin("approve",name="researcher")
        def whoami(argv, **kwargs):
            self.assertNotIn(PW,repr(argv)+repr(kwargs))
            self.assertIn("uid=rs,dc=example",argv)
            self.assertEqual(os.read(kwargs["pass_fds"][0],256),PW.encode())
            self.assertEqual(kwargs["env"]["LDAPTLS_REQCERT"],"demand")
            return SimpleNamespace(returncode=0,stdout=b"dn:uid=rs,dc=example\n")
        with patch.object(identity_ldap.subprocess,"run",whoami):
            a=self.call("","login",name="researcher",password=PW)["token"]
            self.mfa(a,"researcher")
        self.denied("","federated",provider="lab",subject="rs")
        self.admin("add",name="faculty",provider="institution",subject="stable",role="admin")
        self.denied("","federated",provider="institution",subject="stable")
        self.admin("approve",name="faculty")
        self.denied("","federated",provider="community",subject="stable")
        ext=self.call("","federated",provider="institution",subject="stable")["token"]
        self.denied(ext,"account-disable",name="admin")
        self.assertEqual(self.admin("me")["user"]["status"],"active")

    def mfa(self, token, name):
        now=int(accounts.time.time())
        secret=self.call(token,"account-mfa-start",password=PW)["secret"]
        otp=accounts.totp(secret,now//30)
        self.call(token,"account-mfa-confirm",otp=otp)
        self.denied("","login",name=name,password=PW)
        self.denied("","login",name=name,password=PW,otp=otp)
        with patch.object(accounts.time,"time",return_value=now+30):
            return self.call("","login",name=name,password=PW,otp=accounts.totp(secret,now//30+1))["token"]

    def test_browser_deadlines_remain_absolute(self):
        now=int(accounts.time.time())
        for remember,ttl in ((False,86400),(True,604800)):
            key=accounts.secrets.token_hex(32)
            with patch.object(accounts.time,"time",return_value=now):
                result=accounts.handle(self.store,"login",dict(token="",body=dict(name="admin",password=PW),
                                       browser=dict(key=key,remember=remember)))
                self.assertEqual(result["expires"],now+ttl)
            with patch.object(accounts.time,"time",return_value=now+ttl-1):
                self.assertEqual(self.call(key,"account-me")["expires"],now+ttl)
            with patch.object(accounts.time,"time",return_value=now+ttl):
                self.denied(key,"account-me")
        with self.assertRaises(ValueError):
            self.call("","login",name="admin",password=PW,browser=dict(key=secrets.token_hex(32),remember=True))

    def test_oldest_login_evicted_independently_of_duration(self):
        old=accounts.secrets.token_hex(32)
        accounts.handle(self.store,"login",dict(token="",body=dict(name="admin",password=PW),
                        browser=dict(key=old,remember=True)))
        tokens=[self.call("","login",name="admin",password=PW)["token"] for _ in range(8)]
        self.denied(old,"account-me")
        for token in tokens:
            self.call(token,"account-me")

    def test_local_mfa_rate_limit_and_session_expiry(self):
        self.assertEqual(accounts.totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ",1),"287082")
        token=self.mfa(self.add("alice"),"alice")
        self.admin("reset-mfa",name="alice")
        self.denied(token,"list")
        self.admin("reset-password",name="alice",password=PW+"2")
        for i in range(8):
            self.denied("","login",name="alice",password=PW)
        self.denied("","login",name="alice",password=PW+"2")
        with patch.object(accounts.time,"time",return_value=accounts.time.time()+301):
            token=self.call("","login",name="alice",password=PW+"2")["token"]
            self.call(token,"account-logout")
            self.denied(token,"list")
        with patch.object(accounts.time,"time",return_value=accounts.time.time()+28801):
            self.denied(self.root,"list")


if __name__=="__main__":
    unittest.main()
