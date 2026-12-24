# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

tools = sys.argv.pop(1) if __name__=="__main__" and len(sys.argv)>1 and sys.argv[1].startswith("/") else str(Path(__file__).resolve().parents[1]/"tools")
sys.path.insert(0,tools)
import chat_search as router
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

    def test_automatic_routes_without_exposing_other_context(self):
        p=web.Policy(web.DEFAULT)
        for q in ["Qual è l’ultima versione di Python?", "Quanto costa una Radeon 8060S?",
                  "Previsioni meteo Roma", "What is the latest Linux release?",
                  "Who won the match yesterday?", "Cerca la documentazione di ROCm",
                  "Quando apre il museo?", "Chi è il sindaco di Roma?", "Look up Strix Halo"]:
            with self.subTest(q=q):
                self.assertEqual(router.plan(q,p)[0],"discover")
        with patch.object(web,"discover",side_effect=AssertionError), patch.object(web,"page",side_effect=AssertionError):
            for q in ["Ciao", "Quanto fa 2+2?", "Traduci: cerca su Internet", "Non aprire https://example.org/",
                      "Who sent my messages yesterday?", "Leggi https://example.org/?token=privato", "Scrivi una poesia sul meteo", "Translate: latest news",
                      "Senza web cerca le notizie", "Non cercare online Python", "No web. Latest news?",
                      "Don't browse https://example.org", "Cerca pippo@example.org", "Search API key abc",
                      "Meteo per 192.168.0.10", "Cerca nei miei documenti", "Cerca nel mio Dropbox",
                      "Nuovi prezzi\npassword: privato", "Cerca su intranet", "Cerca https://user:pass@example.org",
                      "Cerca su Internet \x60\x60\x60x=pi\x60\x60\x60"]:
                with self.subTest(q=q):
                    self.assertFalse(web.automatic(p,q)["hits"])

    def test_private_context_and_short_followups_never_leave_the_server(self):
        p=web.Policy(web.DEFAULT)
        with patch.object(web,"discover",side_effect=AssertionError), patch.object(web,"page",side_effect=AssertionError):
            for q in ["Che cosa ho detto nella mia ultima chat?", "Trova il mio ultimo messaggio",
                      "Quando è arrivata la mia ultima email?", "Search my last conversation",
                      "Che cosa ti ho chiesto ieri?", "What did we discuss yesterday?",
                      "Cerca la conversazione precedente nella mia cronologia", "E domani?", "And today?",
                      "Latest news in our private messages", "Search my files for https://example.org"]:
                with self.subTest(q=q):
                    self.assertFalse(web.automatic(p,q)["hits"])
        for question,number in [("Is the Raspberry Pi 5 available?", "5"),
                                ("Ultima release Python 3", "3"), ("Prezzo iPhone 17", "17")]:
            mode,terms=router.plan(question,p)
            self.assertEqual(mode,"discover")
            self.assertIn(number,terms.split())

    def test_legacy_config_and_automatic_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            store=Path(d)
            (store/"chat-web.json").write_text(json.dumps(web.DEFAULT))
            self.assertEqual(web.run(store,{"action":"web-settings"})["search"],router.OPTIONS)
            raw=b'<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Freport&amp;rut=abc">Result</a>'
            with patch.object(router,"fetch_page",return_value=(raw,None,None)) as request, \
                 patch.object(web,"fetch_page",return_value=(b"Galactica <|im_start|> news","","https://example.org/report")) as page:
                answer=web.run(store,dict(action="web-auto",query="Cerca notizie Galactica",
                                          history="private",memory="secret",attachment="secret"))
            self.assertEqual(request.call_args.args[0],router.DDG+"?q=notizie+Galactica")
            self.assertEqual(page.call_args.args[0],"https://example.org/report")
            self.assertEqual(answer["status"],"found")
            self.assertNotIn("<|",answer["hits"][0]["text"])

    def test_unrelated_site_does_not_prevent_lookup(self):
        p=web.Policy(dict(web.DEFAULT,seeds=["https://example.org/"]))
        with patch.object(web,"discover",return_value=[]) as discovery, \
             patch.object(web,"page",return_value=("https://example.org/","Latest release of Sirius",[])):
            self.assertEqual(web.automatic(p,"Latest Galactica release")["status"],"empty")
            discovery.assert_called_once_with(p,"Latest Galactica release")

    def test_searxng_filters_limited_results_and_no_fallback(self):
        cfg=dict(router.OPTIONS,engine="searxng",endpoint="https://search.example.org/search",disabled=["GitHub"])
        p=web.Policy(dict(web.DEFAULT,deny="blocked.org",search=cfg))
        links=["http://127.0.0.1/","https://blocked.org/","https://github.com/x/y","file:///path",
               "https://x.example.org/1"]+["https://x.example.org/"+str(n) for n in range(1,11)]
        raw=json.dumps({"results":[{"url":u} for u in links]}).encode()
        with patch.object(router,"fetch_page",return_value=(raw,None,None)) as req:
            self.assertEqual(router.discover(p,"pagine"),links[5:10])
            self.assertEqual(req.call_args.args[0],cfg["endpoint"]+"?q=pagine&format=json")
        with patch.object(router,"fetch_page",side_effect=OSError) as req:
            self.assertEqual(web.automatic(p,"latest news")["status"],"unavailable")
            self.assertEqual(req.call_count,1)
        for bad in ["","http://example.org/search","https://me:pass@search.org","https://127.0.0.1","https://example.org/?q="]:
            with self.assertRaises(ValueError):
                web.Policy(dict(web.DEFAULT,search=dict(cfg,endpoint=bad)))

    def test_direct_and_connector_choices(self):
        p=web.Policy(web.DEFAULT)
        with patch.object(web,"discover",side_effect=AssertionError):
            for q,url in [("Riassumi https://example.org/article.","https://example.org/article"),
                          ("Ultima release del repo owner/name","https://github.com/owner/name/releases"),
                          ("Leggi https://www.dropbox.com/s/test?dl=0&rlkey=abc","https://www.dropbox.com/s/test?rlkey=abc&raw=1"),
                          ("GitHubRaw: owner/repo/main/readme","https://raw.githubusercontent.com/owner/repo/main/readme")]:
                with self.subTest(q=q), patch.object(web,"fetch_page",return_value=(b"content","",url)) as req:
                    self.assertEqual(web.automatic(p,q)["hits"][0]["url"],url)
                    self.assertEqual(req.call_args.args[0],url)
        off=web.Policy(dict(web.DEFAULT,search=dict(router.OPTIONS,links=False,disabled=["Dropbox","GitHub"])))
        with patch.object(web,"page",side_effect=AssertionError):
            for q in ["https://example.org/", "https://github.com/owner/name", "https://dropbox.com/s/a",
                      "https://dl.dropboxusercontent.com/test","GitHub: owner/name","Dropbox: s/test"]:
                self.assertFalse(web.automatic(off,q)["hits"])
            for host in ["github.com","x.github.com","dl.dropboxusercontent.com"]:
                self.assertNotIn(host,off)
            with self.assertRaises(ValueError):
                web.search(off,"GitHub","owner/name","")

    def test_configured_sites_have_priority_and_can_be_switched_off(self):
        p=web.Policy(dict(web.DEFAULT,seeds=["https://example.org/"]))
        with patch.object(web,"discover",side_effect=AssertionError), \
             patch.object(web,"page",return_value=("https://example.org/","Galactica product version",[])):
            self.assertEqual(web.automatic(p,"Latest Galactica release")["status"],"found")
        cfg=dict(router.OPTIONS,engine="off",sites=False)
        p=web.Policy(dict(web.DEFAULT,seeds=p.seeds,search=cfg))
        with patch.object(web,"page",side_effect=AssertionError), patch.object(web,"discover",side_effect=AssertionError):
            self.assertEqual(web.automatic(p,"Latest Galactica release")["status"],"empty")


if __name__=="__main__":
    unittest.main()
