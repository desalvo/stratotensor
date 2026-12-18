# SPDX-License-Identifier: EUPL-1.2
"""Reproducible small retrieval regression suite. No network or third-party vectors."""
from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

tools = Path(__file__).resolve().parents[1]/"tools"
if __name__ == "__main__" and len(sys.argv)==2 and Path(sys.argv[1]).is_dir():
    tools = Path(sys.argv.pop())
sys.path.insert(0,str(tools))
from knowledge_index import KnowledgeIndex
import rag_plugin
import rag_vectors

CORPUS = b"""flute melody orchestra
flute music note
oboe melody orchestra
oboe music note
copper metal wire
copper cable conductor
silver metal wire
silver cable conductor
bicycle wheels ride
bicycle road tires
scooter wheels ride
scooter road tires
"""
DOCS = {
    "vault": "Daily encrypted backups are copied off site with the evening job.",
    "identity": "Users must sign in with MFA and a password.",
    "net": "A dedicated network reduces latency on the cluster.",
    "disk": "A failed disk is replaced by the hardware team.",
    "stars": "Il telescopio segue le stelle della galassia.",
    "school": "La scuola offre borse di studio agli studenti.",
    "quota": "La libreria riserva una quota di spazio personale.",
    "office": "The office is closed on Sundays.",
    "weather": "Rainfall was recorded in the valley.",
    "thermal": "Temperatura della GPU durante il calcolo.",
    "file": "Upload a spreadsheet with dates and prices.",
    "custom": "Project code XS748 is assigned to the green room.",
}
CASES = [
    ("salvataggi cifrati", "vault"), ("utenti credenziali", "identity"),
    ("ritardo rete", "net"), ("dischi", "disk"), ("telescope stars", "stars"),
    ("students", "school"), ("library capacity", "quota"), ("ufficio chiuso", "office"),
    ("pioggia", "weather"), ("temperature GPU", "thermal"),
    ("caricare foglio", "file"), ("XS748", "custom"), ("network latency", "net"),
    ("cifratura backups", "vault"), ("telescopio", "stars"), ("hardware team", "disk"),
    ("Sundays", "office"), ("password", "identity"),
]


class Retrieval(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.index = self.enterContext(KnowledgeIndex(self.root))
        self.enterContext(patch.dict(os.environ, STRATO_RAG_VECTORS="", STRATO_RAG_SHA256=""))

    def search(self, text, mode="hybrid", ids=None, source=None):
        return rag_plugin.retrieve(self.index, text, source, set(DOCS) if ids is None else ids, mode)

    def test_quality_fixture(self):
        for doc, text in DOCS.items():
            self.index.ingest(doc, doc, text.encode())
        report = {}
        for mode in ("keyword","semantic","hybrid"):
            ranks = []
            for query, expected in CASES:
                hits = self.search(query,mode)["hits"]
                rank = next((i for i,h in enumerate(hits,1) if h["source_id"]==expected),0)
                ranks.append(rank)
            report[mode] = dict(top1=ranks.count(1), top5=sum(bool(i) for i in ranks),
                                mrr5=round(sum(1/i for i in ranks if i)/len(ranks),4))
            for q in ["zqx943", "paleontology", "vulcanologia"]:
                self.assertEqual(self.search(q,mode)["hits"],[])
        print("Retrieval fixture",len(CASES),json.dumps(report,sort_keys=True),flush=True)
        self.assertGreater(report["hybrid"]["top1"],report["keyword"]["top1"])
        self.assertEqual(report["hybrid"]["top5"], len(CASES))
        self.assertGreaterEqual(report["hybrid"]["mrr5"],.95)

    def test_scope_and_order(self):
        for i in range(10):
            doc = "d"+str(i)
            self.index.ingest(doc, doc, b"star telescope")
        ids = {"d9","d5"}
        baseline = [self.search("star", m, ids) for m in ("keyword","hybrid","semantic")]
        self.assertEqual([x["source_id"] for x in baseline[1]["hits"]],["d5","d9"])
        for x in baseline[1]["hits"]:
            self.assertIsNotNone(x["bm25"])
            self.assertGreater(x["cosine"],0.35)
        self.index.ingest("d2","Other",b"star " * 48000)
        for i,mode in enumerate(("keyword","hybrid","semantic")):
            self.assertEqual(self.search("star",mode,ids),baseline[i])
            self.assertFalse(self.search("star",mode,ids,"d2")["hits"])
            self.assertEqual(len(self.search("star",mode,ids,"d9")["hits"]),1)
            self.assertFalse(self.search("star",mode,set())["hits"])
        for value in [False, {}, "unknown", None]:
            with self.assertRaises(ValueError):
                self.search("star",value,ids)

    def test_source_lifetime(self):
        web="https://example.org/doc"
        for text,term in [(b"stellare " * 160+b"star","stella"),(b"network","rete")]:
            self.index.ingest("page","Web",text,source_format="web",source_url=web,
                              original_sha256=hashlib.sha256(text).hexdigest())
            result=self.search(term,"semantic",{"page"})
            hit=result["hits"][0]
            self.assertIsNone(hit["bm25"])
            self.assertEqual(hit["source_url"],web)
            self.assertEqual(hit["sha256"],hashlib.sha256(text).hexdigest())
            self.assertEqual(text.decode()[hit["start"]:hit["end"]],hit["text"])
        self.assertFalse(self.search("stella","hybrid",{"page"})["hits"])
        self.index.delete("page")
        self.assertFalse(self.search("rete","semantic",{"page"})["hits"])

    def test_literal_integer_provenance(self):
        template = "Station 11 has {value} sensors"
        def lookup(visible, doc=None):
            data = rag_plugin.integer(self.index, template, visible, doc)
            self.assertEqual(data["generated_tokens"], 0)
            return data["results"][0]
        for value, order in [(28, range(1,21)), (43, [*range(10,21),*range(1,10)])]:
            text = " ".join(f"Station {i} has {value if i==11 else 50+i} sensors." for i in order)
            self.index.ingest("report", "Report", text.encode())
            self.assertEqual(lookup(set())["status"],"missing")
            result = lookup({"report"})
            self.assertEqual(result["value"],value)
            self.assertEqual(text[result["value_start"]:result["value_end"]],str(value))
            self.assertEqual(text[result["start"]:result["end"]],result["text"])
            self.assertEqual(result["sha256"],hashlib.sha256(text.encode()).hexdigest())
        other = "🌒"+"a"*1183+" Station 11 has 99 sensors"
        self.index.ingest("other", "Other", other.encode())
        self.assertEqual(lookup({"report","other"}), {"status":"ambiguous"})
        self.assertEqual(lookup({"report","other"},"other")["value"],99)
        for number in ("-7", "99.5", "001", "4e3", "1234567890123456"):
            self.index.ingest("other", "Other", f"Station 11 has {number} sensors".encode())
            self.assertEqual(lookup({"other"}), {"status":"missing"})
        for invalid in ("{value}", "Station {value} {value}", "a{value}b", None):
            with self.assertRaises(ValueError):
                rag_plugin.integer(self.index, invalid, {"other"})

    def test_integer_batch_single_scan_and_independent_ambiguity(self):
        from unittest.mock import patch
        text = "🌒 Station 11 has 28 sensors. Station 12 has 43 sensors. Station 11 has 29 sensors."
        self.index.ingest("report", "Report", text.encode())
        templates = ["Station 11 has {value} sensors", "Station 12 has {value} sensors",
                     "Station 13 has {value} sensors"]
        with patch.object(rag_plugin, "records", wraps=rag_plugin.records) as scan:
            got = rag_plugin.integers(self.index, templates, {"report"})
            self.assertEqual(scan.call_count, 1)
        self.assertEqual(got["generated_tokens"], 0)
        self.assertEqual(got["results"][0], {"status":"ambiguous"})
        self.assertEqual(got["results"][1]["value"], 43)
        self.assertEqual(text[got["results"][1]["value_start"]:got["results"][1]["value_end"]], "43")
        self.assertEqual(got["results"][2], {"status":"missing"})
        self.assertEqual(got["results"], [rag_plugin.integer(self.index, t, {"report"})["results"][0] for t in templates])
        for bad in ([], templates*6, [templates[0], "invalid"], "invalid"):
            with self.assertRaises(ValueError):
                rag_plugin.integers(self.index, bad, {"report"})

    def test_batch_quotes(self):
        record = "🌓 Caffè Aster retains backups for 17 days."
        text = "a"*1188+"\r\n"+record+"\r\nAnother entry"
        self.index.ingest("a","A",text.encode())
        self.index.ingest("b","B",b"Aster retains backups for 43 days.")
        terms = ["caffe\u0300 ASTER", "aster backups", "another days", "caffè", "day"]
        def run(visible, doc=None):
            return rag_plugin.quotes(self.index,terms,visible,doc)["results"]
        single = run({"a"})
        self.assertEqual(single[0],single[1])
        self.assertEqual(single[0]["text"],record)
        self.assertEqual(single[0]["sha256"],hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(text[single[0]["start"]:single[0]["end"]],record)
        self.assertEqual(single[2],{"status":"missing"})
        self.assertEqual(single[4],{"status":"missing"})
        self.assertEqual(run({"a","b"})[1],{"status":"ambiguous"})
        self.assertEqual(run({"a","b"},"a"),single)
        self.assertEqual(run({"a"},"b"),[{"status":"missing"}]*5)
        self.index.ingest("a","A",(record+"\n"+record).encode())
        self.assertEqual(run({"a"})[0],{"status":"ambiguous"})
        self.index.ingest("a","A",("aster backups "+"x"*1200).encode())
        self.assertEqual(run({"a"})[1],{"status":"too_long"})
        self.index.ingest("a","A",b"never",source_format="text")
        self.assertEqual(run({"a"})[1],{"status":"missing"})

    def test_sheet_quotes_and_integrity(self):
        text = "α\n\nCell B2 98\n"
        self.index.ingest("a","A",text.encode(),source_format="ods",original_sha256="e"*64)
        def run():
            return rag_plugin.quotes(self.index,["B2"],{"a"})
        batch = run()
        hit = batch["results"][0]
        self.assertEqual(batch["generated_tokens"],0)
        self.assertEqual(hit["original_sha256"],"e"*64)
        self.assertEqual(text[hit["start"]:hit["end"]],"Cell B2 98")
        with patch.object(rag_plugin,"MAX_CHUNKS",1):
            with self.assertRaises(rag_vectors.Limit):
                run()
        self.index.conn.execute("UPDATE sources SET sha=?",("f"*64,))
        with self.assertRaises(ValueError):
            run()

    def test_quote_validation(self):
        for batch in (None, {}, [], [" "], ["."], [False], ["x"]*17, ["x"*65], "x"):
            with self.assertRaises(ValueError):
                rag_plugin.quotes(self.index,batch,set())

    def test_custom_model(self):
        raw=rag_vectors.fit(CORPUS)
        self.assertEqual(raw,rag_vectors.fit(CORPUS))
        path=self.root/"local.vec"
        path.write_bytes(raw)
        digest=hashlib.sha256(raw).hexdigest()
        os.environ.update(STRATO_RAG_VECTORS=str(path),STRATO_RAG_SHA256=digest)
        for doc in ["oboe","silver","scooter"]:
            self.index.ingest(doc,doc,doc.encode())
        ids={"oboe","silver","scooter"}
        for q,expected in [("flute","oboe"),("copper","silver"),("bicycle","scooter")]:
            self.assertFalse(self.search(q,"keyword",ids)["hits"])
            result=self.search(q,"semantic",ids)
            self.assertEqual(result["encoder"],digest)
            self.assertEqual([h["source_id"] for h in result["hits"]],[expected])
        self.assertFalse(self.search("noembedding","semantic",ids)["covered"])
        path.write_bytes(b"2 2\nflute 1 0\nsilver 1 0\n")
        with self.assertRaises(rag_vectors.Unavailable):
            self.search("flute","hybrid",ids)
        self.assertEqual(len(self.search("oboe","keyword",ids)["hits"]),1)
        os.environ["STRATO_RAG_SHA256"]=hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(self.search("flute","hybrid",ids)["hits"][0]["source_id"],"silver")
        link=self.root/"link"
        link.symlink_to(path)
        os.environ["STRATO_RAG_VECTORS"]=str(link)
        with self.assertRaises(rag_vectors.Unavailable):
            self.search("flute","semantic",ids)

    def test_malformed_and_limits(self):
        for raw in [b"1 2\nx NaN 2\n", b"2 2\nX 1 2\nx 1 0\n", b"1 2\nx 1e500 0\n",
                    b"1 2\nx 0 0\n", b"1 2\nx 1 2\nextra", b"1 2\nx 1\n", b"1 30000\n", b"1 2\n<bad> 1 2\n"]:
            with self.assertRaises(ValueError):
                rag_vectors.decode(raw)
        for raw in [b"", b"same\nsame\n",b"x y\nx y\n",b"a\0b"]:
            with self.assertRaises(ValueError):
                rag_vectors.fit(raw)
        for i in ["a","b"]:
            self.index.ingest(i,i,b"recovery")
        for cap,n in [("MAX_CHUNKS",1),("MAX_BYTES",9)]:
            with patch.object(rag_plugin,cap,n):
                with self.assertRaises(rag_vectors.Limit):
                    self.search("ripristino","hybrid",{"a","b"})
                self.assertTrue(self.search("ripristino","semantic",{"a","b"},"b")["hits"])
        with patch.object(rag_vectors,"MAX_WORK",2):
            enc=rag_vectors.Encoder({"word":(1.,0.,0.)},"test")
            with self.assertRaises(rag_vectors.Limit):
                enc.vector(["word"])


if __name__=="__main__":
    unittest.main()
