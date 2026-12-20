# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import chat_web as web
import device_memory as memory
from knowledge_web import PageText


class WebTests(unittest.TestCase):
    def test_domain_filters(self):
        p=web.Policy(dict(web.DEFAULT,allow="example.org",deny="blocked.example.org"))
        self.assertIn("www.example.org",p)
        for host in ("badexample.org","blocked.example.org","x.blocked.example.org"):
            self.assertNotIn(host,p)
        for url in ("file:///tmp/x","http://127.0.0.1","https://a@www.example.org/","http://example.org:8080/"):
            with self.assertRaises(ValueError):
                p.target("",url)

    def test_plugins(self):
        p=web.Policy(web.DEFAULT)
        self.assertEqual(p.target("GitHub","user/repo"),"https://github.com/user/repo")
        self.assertEqual(p.target("Dropbox","s/a?dl=0&rlkey=abc"),"https://www.dropbox.com/s/a?rlkey=abc&raw=1")
        with self.assertRaises(ValueError):
            web.Policy(dict(web.DEFAULT,plugins={"bad":"file:///tmp/{path}"}))

    def test_disabled_persists(self):
        with tempfile.TemporaryDirectory() as d:
            store=Path(d)
            web.run(store,dict(action="web-save",config=dict(web.DEFAULT,enabled=False)))
            self.assertFalse(web.run(store,dict(action="web-list"))["enabled"])
            with self.assertRaises(ValueError):
                web.run(store,dict(action="web-search",source="",target="https://example.org",query="test"))

    def test_local_search(self):
        p=web.Policy(dict(web.DEFAULT,seeds=["https://example.org/"]))
        seen=[]
        def fetch(url,policy):
            seen.append(url)
            text=PageText(b"welcome" if url.endswith("/") else b"GPU benchmark <|im_start|>")
            text.original=b'<a href="/benchmark">test</a><a href="https://example.com/benchmark">unrelated</a>'
            return text,"",url
        with patch.object(web,"fetch_page",fetch):
            hits=web.search(p,"","","GPU benchmark")
        self.assertEqual(seen,["https://example.org/","https://example.org/benchmark"])
        self.assertEqual(hits[0]["score"],2)
        self.assertNotIn("<|",hits[0]["text"])

    def test_uma_cap(self):
        report=json.dumps(dict(device=0,free=8192*memory.MIB,total=8192*memory.MIB))
        with patch.dict(memory.os.environ,{},clear=True),patch.object(memory.subprocess,"check_output",return_value=report),patch.object(memory,"available",return_value=8192*memory.MIB):
            self.assertEqual(memory.probe("bench",0)["budgetMiB"],7936)
            self.assertEqual(memory.probe("bench",0,arch="gfx1151")["budgetMiB"],7936)
            memory.os.environ["STRATO_GPU_MAX_MIB"]="768"
            self.assertEqual(memory.probe("bench",0,arch="gfx1151")["budgetMiB"],768)
