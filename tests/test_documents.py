# SPDX-License-Identifier: EUPL-1.2
"""Exercise both the source tree and an extracted native package."""
from pathlib import Path
import csv
import html
import io
import json
import posixpath
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET
import zipfile

directory = Path(__file__).resolve().parents[1]/"tools"
if __name__=="__main__" and len(sys.argv)==2 and Path(sys.argv[1]).is_dir():
    directory = Path(sys.argv.pop())
sys.path.insert(0,str(directory))
from document_plugin import render, FORMATS, TEXT_FORMATS, slides
from knowledge_import import extract_pdf, extract_zip
from knowledge_sheets import X


class Documents(unittest.TestCase):
    def render(self, fmt, answer, title="Caffè & Ricerca"):
        return render(fmt,title,[{"answer":answer}],True)

    def test_structure_and_roundtrip(self):
        for fmt in FORMATS:
            with self.subTest(format=fmt):
                data=self.render(fmt,"Torino & Milano\n# Area\n<test> & (esempio) €")
                if fmt in TEXT_FORMATS:
                    text=html.unescape(data.decode()).encode()
                elif fmt=="pdf":
                    self.assertTrue(data.startswith(b"%PDF-1.4"))
                    self.assertTrue(data.endswith(b"%%EOF\n"))
                    if shutil.which("pdftotext")!="/usr/bin/pdftotext":
                        continue
                    text=extract_pdf(data)
                else:
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        self.assertIsNone(z.testzip())
                        if fmt.startswith("od"):
                            self.assertEqual(z.namelist()[0],"mimetype")
                            self.assertEqual(z.getinfo("mimetype").compress_type,0)
                        for part in z.namelist():
                            if part=="mimetype":
                                continue
                            root=ET.fromstring(z.read(part))
                            if part.endswith(".rels"):
                                base=posixpath.dirname(posixpath.dirname(part))
                                for rel in root:
                                    self.assertNotIn("TargetMode",rel.attrib)
                                    target=posixpath.normpath(posixpath.join(base,rel.attrib["Target"]))
                                    self.assertIn(target,z.namelist())
                    text=extract_zip(data,fmt)
                for phrase in ("Torino","Milano","<test>","€"):
                    self.assertIn(phrase,text.decode())

    def test_safe_transcripts(self):
        body = '</pre><img src="https://example.org">\n~~~\n![image](url)'
        page = self.render("html", body, "<script>").decode()
        self.assertNotIn("<img", page)
        self.assertNotIn("<script", page)
        self.assertIn("default-src 'none'", page)
        md = self.render("md", body, "![title](url)").decode()
        self.assertNotIn("![title]", md)
        self.assertTrue(all(line.startswith("    ") for line in md.splitlines()[2:]))
        self.assertEqual(json.loads(self.render("json", body))["messages"],
                         [dict(turn=1, role="assistant", text=body)])
        turns = [dict(question="a", answer="b"), dict(question="c", answer=body)]
        messages = json.loads(render("json", "Title", turns, False))["messages"]
        self.assertEqual([(m["turn"], m["role"], m["text"]) for m in messages],
                         [(1,"user","a"), (1,"assistant","b"), (2,"user","c"), (2,"assistant",body)])
        rows = list(csv.reader(io.StringIO(self.render("csv", 'a,b\t"x"\n =1\t\ufeff＋2\n-3\t@x').decode())))
        self.assertEqual(rows, [["a,b", '"x"'], ["' =1", "'\ufeff＋2"], ["'-3", "'@x"]])
        with self.assertRaises(ValueError):
            self.render("csv", "x\t"*26)

    def test_literal_spreadsheet(self):
        for fmt in ("xlsx","ods"):
            data=self.render(fmt,"| Name | Raw |\n| --- | --- |\n| Alice | =1+2 |\n| Bob | +42 |")
            text=extract_zip(data,fmt).decode()
            self.assertIn('B2 = "=1+2"',text)
            self.assertIn('B3 = "+42"',text)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if fmt=="xlsx":
                    root=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
                    self.assertFalse(list(root.iter(X+"f")))
                    self.assertTrue(all(c.get("t")=="inlineStr" for c in root.iter(X+"c")))
                else:
                    self.assertNotIn(b"table:formula",z.read("content.xml"))
            self.assertIn(b'B2 = "001"',extract_zip(self.render(fmt,"Code\tValue\nitem\t001"),fmt))

    def test_bounds_and_escaping(self):
        for fmt in FORMATS:
            with self.assertRaises(ValueError):
                self.render(fmt,"a"*49153)
            with self.assertRaises(ValueError):
                self.render(fmt,"a\x00b")
        with self.assertRaises(ValueError):
            self.render("exe","x")
        with self.assertRaises(ValueError):
            self.render("xlsx","\t".join(["a"]*27))
        with self.assertRaises(ValueError):
            self.render("odp","x\n"*400)
        for fmt in ("docx","odt","pptx","odp","xlsx","ods"):
            data=self.render(fmt,'<script> & "Δ" https://example.invalid/ </text:p>')
            self.assertIn("Δ",extract_zip(data,fmt).decode())
        pdf=self.render("pdf",") /OpenAction ( /URI ( )")
        self.assertNotIn(b"/OpenAction",pdf)
        self.assertNotIn(b"/URI",pdf)

    def test_pagination(self):
        self.assertEqual([p[0] for p in slides("Report",[("", "# Title\n## Subtitle\nbody")])],["Title","Subtitle"])
        self.assertEqual(len(slides("Report",[("", "example\n"*18)])),2)
        for fmt in FORMATS:
            body="first-marker\n"+"data\n"*80+"last-marker"
            data=self.render(fmt,body)
            if fmt in TEXT_FORMATS:
                text=data
            elif fmt=="pdf":
                self.assertGreater(data.count(b"/Type /Page "),1)
                if shutil.which("pdftotext")!="/usr/bin/pdftotext":
                    continue
                text=extract_pdf(data)
            else:
                text=extract_zip(data,fmt)
            for marker in (b"first-marker",b"last-marker"):
                self.assertIn(marker,text)


if __name__=="__main__":
    unittest.main()
