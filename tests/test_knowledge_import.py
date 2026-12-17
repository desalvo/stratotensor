#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import hashlib
import io
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from knowledge_import import extract_document, extract_zip, extract_pdf, W, A, ODF, ODF_OFFICE
from knowledge_index import KnowledgeIndex, APPLICATION_ID

def archive(parts):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in parts:
            z.writestr(name, value)
    return b.getvalue()

def docx(text):
    return archive([("word/document.xml", f'<w:document xmlns:w="{W[1:-1]}"><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')])

def pdf():
    body = b"BT /F1 14 Tf 50 100 Td (Galactic source) Tj ET"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out)); out.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = len(out)
    out.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for off in offsets: out.extend(b"%010d 00000 n \n" % off)
    out.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref)
    return bytes(out)

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def test_formats(self):
        self.assertEqual(extract_zip(docx("Caffè e stelle"), "docx").decode(), "Caffè e stelle\n")
        def slide(text):
            return f'<p:sld xmlns:p="urn:slide" xmlns:a="{A[1:-1]}"><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>'
        slides = archive([("ppt/slides/slide10.xml", slide("Last")), ("ppt/slides/slide2.xml", slide("First"))])
        self.assertEqual(extract_zip(slides,"pptx"), b"[Slide part 2]\nFirst\n[Slide part 10]\nLast\n")
        for kind, mime in [("odt","text"),("odp","presentation")]:
            raw = archive([("mimetype","application/vnd.oasis.opendocument."+mime),("content.xml",
                f'<office:document-content xmlns:office="{ODF_OFFICE[1:-1]}" xmlns:text="{ODF[1:-1]}"><office:body><text:p>Stars <text:span>shine</text:span></text:p></office:body></office:document-content>')])
            self.assertEqual(extract_zip(raw,kind), b"Stars shine\n")

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_pdf(self):
        self.assertIn(b"Galactic source", extract_pdf(pdf(), shutil.which("pdftotext")))
        with self.assertRaises(ValueError): extract_pdf(b"%PDF-invalid", shutil.which("pdftotext"))

    def test_provenance_persistence_and_idempotence(self):
        path = self.directory / "document.docx"
        path.write_bytes(docx("Galactic source"))
        text, kind, digest = extract_document(path)
        self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
        store = self.directory / "store"
        with KnowledgeIndex(store) as idx:
            self.assertTrue(idx.ingest("doc","Document",text,source_format=kind,original_sha256=digest)["changed"])
            self.assertFalse(idx.ingest("doc","Document",text,source_format=kind,original_sha256=digest)["changed"])
            new = "a"*64
            self.assertTrue(idx.ingest("doc","Document",text,source_format=kind,original_sha256=new)["changed"])
            with self.assertRaises(ValueError): idx.ingest("doc","Document",text,source_format=kind)
        with KnowledgeIndex(store) as idx:
            hit = idx.search("galactic")[0]
            self.assertEqual(hit["original_sha256"],new)
            self.assertEqual(hit["source_format"],"docx")
            self.assertEqual(hit["sha256"],hashlib.sha256(text).hexdigest())
            self.assertEqual(idx.list()[0]["original_sha256"],new)
            self.assertEqual(hit["text"],text.decode()[hit["start"]:hit["end"]])

    def test_migration(self):
        store = self.directory / "store"
        store.mkdir(mode=0o700)
        db = store / "knowledge.sqlite3"
        db.touch(mode=0o600)
        digest = hashlib.sha256(b"legacy").hexdigest()
        with sqlite3.connect(db) as c:
            c.execute(f"PRAGMA application_id={APPLICATION_ID}")
            c.execute("PRAGMA user_version=1")
            c.execute("CREATE TABLE sources (id TEXT PRIMARY KEY,label TEXT NOT NULL,sha TEXT NOT NULL,size INTEGER NOT NULL CHECK(size>0)) WITHOUT ROWID")
            c.execute("CREATE VIRTUAL TABLE chunks USING fts5(source_id UNINDEXED,ordinal UNINDEXED,lo UNINDEXED,hi UNINDEXED,text,tokenize='unicode61 remove_diacritics 2')")
            c.execute("INSERT INTO sources VALUES (?,?,?,?)",("old","Legacy",digest,6))
            c.execute("INSERT INTO chunks VALUES (?,?,?,?,?)",("old",0,0,6,"legacy"))
        with KnowledgeIndex(store) as idx:
            self.assertEqual(idx.list()[0]["source_format"],"text")
            self.assertEqual(idx.search("legacy")[0]["original_sha256"],digest)
            self.assertFalse(idx.ingest("old","Legacy",b"legacy")["changed"])

    def test_reject_bombs_and_unsafe_input(self):
        for bad in [
            archive([("../outside","bad")]),
            archive([("word/document.xml",'<!DOCTYPE x [<!ENTITY z "X">]><x>&z;</x>')]),
            archive([("word/document.xml",b"\xff")]),
            archive([("word/document.xml","x"*200000)]),
            archive([("word/document.xml","<x>"*65+"</x>"*65)])]:
            with self.assertRaises((ValueError, KeyError)):
                extract_zip(bad,"docx")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            duplicate = archive([("x","a"),("x","b")])
        with self.assertRaises(ValueError): extract_zip(duplicate,"docx")
        with patch("knowledge_import.MAX_SOURCE", 5):
            with self.assertRaises(ValueError): extract_zip(docx("too long"),"docx")
        target = self.directory / "a.docx"; target.write_bytes(docx("valid"))
        link = self.directory / "b.docx"; link.symlink_to(target)
        with self.assertRaises(OSError): extract_document(link)

if __name__ == "__main__": unittest.main()
