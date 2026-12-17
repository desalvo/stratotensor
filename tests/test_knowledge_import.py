#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import base64
import hashlib
import json
import subprocess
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
from knowledge_rpc import dispatch
from workbook_fixture import packed, xlsx_parts, ods_parts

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

    def test_spreadsheet_coordinates_and_stored_results(self):
        for kind, parts in (("xlsx", xlsx_parts()), ("ods", ods_parts())):
            raw = packed(parts)
            path = self.directory / ("workbook." + kind)
            path.write_bytes(raw)
            text, fmt, original = extract_document(path, sheet="Survey")
            self.assertEqual(original, hashlib.sha256(raw).hexdigest())
            self.assertEqual(fmt, kind)
            self.assertIn('"Survey"!AA4 [cached] = "70"', text.decode())
            self.assertNotIn(b"Restricted", text)
            self.assertNotIn(b"C4*2", text)
            self.assertNotIn(b"Unsupported", text)
            self.assertNotIn(b"ignore", text)
            self.assertIn(b"Restricted", extract_zip(raw, kind))
            with self.assertRaises(ValueError):
                extract_zip(raw, kind, "missing")
            if kind == "xlsx":
                self.assertIn(b'AC4 = "true"', text)
            else:
                self.assertIn(b'AC5 = "2026-12-17"', text)
                self.assertNotIn(b'AA3', text)
            with KnowledgeIndex(self.directory/"store") as index:
                index.ingest("sheet", "Survey", text, source_format=kind, original_sha256=original)
                hits = index.search("Torino", source_id="sheet")
                self.assertEqual(len(hits), 1 if kind == "xlsx" else 2)
                for h in hits:
                    self.assertEqual(h["text"], text.decode()[h["start"]:h["end"]])
                    self.assertIn("🌌", h["text"])
                    self.assertNotIn("Città", h["text"])
                    self.assertEqual(h["original_sha256"], original)

    def test_long_cell_preserves_address_and_offsets(self):
        parts = xlsx_parts()
        key = "xl/worksheets/sheet2.xml"
        parts[key] = parts[key].replace("Città", "🌐"*2500+" FinalMarker")
        text = extract_zip(packed(parts), "xlsx", "Survey")
        with KnowledgeIndex(self.directory/"store") as index:
            index.ingest("s", "S", text, source_format="xlsx", original_sha256="a"*64)
            hit, = index.search("FinalMarker")
            self.assertTrue(hit["text"].startswith('"Survey"!A1 += '))
            self.assertEqual(hit["text"], text.decode()[hit["start"]:hit["end"]])
            self.assertLessEqual(len(hit["text"]), 1200)

    def test_bad_sheet_coordinates_relationships_and_expansion(self):
        for factory, key, old, new in [
                (xlsx_parts, "xl/worksheets/sheet2.xml", "C4", "C9"),
                (xlsx_parts, "xl/worksheets/sheet2.xml", "AC4", "XFE4"),
                (xlsx_parts, "xl/worksheets/sheet2.xml", "<v>0", "<v>90"),
                (xlsx_parts, "xl/workbook.xml", "Internal", "SURVEY"),
                (xlsx_parts, "xl/_rels/workbook.xml.rels", "/xl/worksheets/", "https://other.example/"),
                (xlsx_parts, "xl/_rels/workbook.xml.rels", 'Id="rB"', 'Id="rB" TargetMode="External"'),
                (ods_parts, "content.xml", 'columns-repeated="23"', 'columns-repeated="16385"'),
                (ods_parts, "content.xml", 'rows-repeated="2"', 'rows-repeated="0"'),
                (ods_parts, "content.xml", 'rows-repeated="2"', 'rows-repeated="500000"'),
                (ods_parts, "mimetype", "spreadsheet", "text")]:
            with self.subTest(key=key, new=new):
                parts = factory()
                parts[key] = parts[key].replace(old, new)
                with self.assertRaises(ValueError):
                    extract_zip(packed(parts), "ods" if factory == ods_parts else "xlsx")

    def test_sheet_preview_no_mutation_and_ingest_binding(self):
        store = self.directory / "store"
        payload = dict(format="ods", sheet="Survey", data=base64.b64encode(packed(ods_parts())).decode())
        with patch.dict(os.environ, {"STRATO_KNOWLEDGE_SHEETS":"0"}), self.assertRaises(ValueError):
            dispatch(store, "preview-sheet", payload)
        with patch.dict(os.environ, {"STRATO_KNOWLEDGE_SHEETS":"1"}):
            receipt = dispatch(store, "preview-sheet", payload)
            self.assertFalse(store.exists())
            body = dict(payload, id="s", label="Survey", sha256=receipt["sha256"],
                        original_sha256=receipt["original_sha256"])
            self.assertTrue(dispatch(store, "ingest-sheet", body)["changed"])
            self.assertFalse(dispatch(store, "ingest-sheet", body)["changed"])
            for override in (dict(sheet=""), dict(sha256="f"*64), dict(original_sha256="e"*64),
                             dict(path="/tmp/secret"), dict(data="%%%"), dict(format="pdf")):
                with self.assertRaises(ValueError):
                    dispatch(store, "ingest-sheet", dict(body, **override))
            with KnowledgeIndex(store) as index:
                self.assertFalse(index.search("Restricted"))
                self.assertTrue(index.search("Torino"))

    def test_workbook_cli(self):
        path = self.directory / "data.xlsx"
        store = self.directory / "store"
        path.write_bytes(packed(xlsx_parts()))
        cmd = [sys.executable, "-B", str(Path(__file__).resolve().parents[1]/"tools/knowledge_import.py"),
               "--sheet", "Survey"]
        preview = json.loads(subprocess.check_output(cmd+["--preview", str(path)]))
        self.assertNotIn("Restricted", preview["text"])
        result = json.loads(subprocess.check_output(cmd+["--store", str(store), "survey", "S", str(path)],
                            env=dict(os.environ, STRATO_RAG="1")))
        self.assertEqual(result["sha256"], preview["sha256"])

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

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_pdf_inside_restricted_library_worker(self):
        # Apply the same restrictions as knowledge_rpc without changing the test runner.
        script = """
import resource, sys
sys.path.insert(0,sys.argv[1])
from knowledge_import import extract_pdf
resource.setrlimit(resource.RLIMIT_AS,(384*1024**2,)*2)
resource.setrlimit(resource.RLIMIT_CPU,(8,8))
sys.stdout.buffer.write(extract_pdf(sys.stdin.buffer.read(),sys.argv[2]))
"""
        result=subprocess.run([sys.executable,"-B","-c",script,str(Path(__file__).resolve().parents[1]/"tools"),
                               shutil.which("pdftotext")],input=pdf(),capture_output=True,check=True)
        self.assertIn(b"Galactic source",result.stdout)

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
