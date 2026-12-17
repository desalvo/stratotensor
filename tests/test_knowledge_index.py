#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from knowledge_index import KnowledgeIndex, read_source, MAX_SOURCE, query_expression

class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"store"

    def test_persistence_citations_and_idempotence(self):
        raw=("Caffè e tè. " + "x "*700 + "astronomia galattica").encode()
        with KnowledgeIndex(self.path) as k:
            a=k.ingest("doc-1","Appunti",raw)
            self.assertTrue(a["changed"])
            self.assertFalse(k.ingest("doc-1","Appunti",raw)["changed"])
        with KnowledgeIndex(self.path) as k:
            r=k.search("caffe")[0]
            self.assertEqual(r["sha256"],hashlib.sha256(raw).hexdigest())
            self.assertEqual(r["text"],raw.decode()[r["start"]:r["end"]])
            self.assertEqual(k.search("galattica")[0]["source_id"],"doc-1")
            self.assertEqual(len(k.list()),1)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o700)
        self.assertEqual((self.path/"knowledge.sqlite3").stat().st_mode & 0o777,0o600)

    def test_atomic_replace_delete_and_rejected_update(self):
        with KnowledgeIndex(self.path) as k:
            k.ingest("d","A",b"oldunique term")
            with self.assertRaises(ValueError):
                k.ingest("d","B",b"\x00")
            self.assertEqual(len(k.search("oldunique")),1)
            with patch("knowledge_index.MAX_TOTAL",4):
                with self.assertRaises(ValueError):
                    k.ingest("d","B",b"newunique term")
            self.assertEqual(len(k.search("oldunique")),1)
            k.ingest("d","B",b"newunique term")
            self.assertFalse(k.search("oldunique"))
            self.assertEqual(k.search("newunique")[0]["label"],"B")
            self.assertTrue(k.delete("d"))
            self.assertFalse(k.delete("d"))
            self.assertFalse(k.search("newunique"))

    def test_bound_literal_queries_and_sources(self):
        with KnowledgeIndex(self.path) as k:
            k.ingest("d","A",b"alpha beta")
            self.assertTrue(k.search('alpha") OR *'))
            self.assertEqual(k.search("%%%"),[])
            for q in ["x"*65, " ".join(str(i) for i in range(17))]:
                with self.assertRaises(ValueError):k.search(q)
            for raw in [b"",b"\xff",b"x"*(MAX_SOURCE+1)]:
                with self.assertRaises(ValueError):k.ingest("d","B",raw)
            with self.assertRaises(ValueError):k.ingest("../bad","A",b"abc")
            with self.assertRaises(ValueError):k.search("alpha",0)
        self.assertEqual(query_expression("alpha OR beta"),'"alpha" OR "or" OR "beta"')

    def test_source_filter_precedes_limit(self):
        with KnowledgeIndex(self.path) as k:
            for i in range(8):
                k.ingest(str(i), "Same label", b"Galactica")
            k.ingest("notes", "Same label", "Galactica 🌌 in un documento più lungo".encode())
            self.assertNotIn("notes", [h["source_id"] for h in k.search("Galactica")])
            hit, = k.search("Galactica", limit=1, source_id="notes")
            self.assertEqual(hit["source_id"], "notes")
            self.assertEqual(k.search("Galactica", source_id="missing"), [])
            for invalid in ("", "a' OR 1", [], 1):
                with self.assertRaises(ValueError):
                    k.search("Galactica", source_id=invalid)

    def test_refuse_untrusted_store_and_input(self):
        self.path.mkdir(mode=0o755)
        with self.assertRaises(ValueError):KnowledgeIndex(self.path)
        self.path.chmod(0o700)
        target=self.path/"knowledge.sqlite3"
        sqlite3.connect(target).close();target.chmod(0o600)
        with sqlite3.connect(target) as db:db.execute("CREATE TABLE unrelated(a)")
        with self.assertRaises(ValueError):KnowledgeIndex(self.path)
        src=Path(self.tmp.name)/"text.txt";src.write_text("test")
        symlink=Path(self.tmp.name)/"alias";symlink.symlink_to(src)
        with self.assertRaises(OSError):read_source(symlink)
        self.assertEqual(read_source(src),b"test")

if __name__=="__main__":unittest.main()
