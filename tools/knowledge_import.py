#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Operator-only import of reviewed local documents into the lexical index."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import resource
import sqlite3
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib

from knowledge_index import KnowledgeIndex, MAX_SOURCE, decode

MAX_INPUT = 16 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_MEMBERS = 1024
MAX_RATIO = 200
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
ODF = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODF_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"


def read_original(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or not 1 <= st.st_size <= MAX_INPUT:
            raise ValueError("input must be a bounded regular file")
        raw = f.read(MAX_INPUT + 1)
    if not 1 <= len(raw) <= MAX_INPUT:
        raise ValueError("input size")
    return raw


class TextOutput:
    def __init__(self):
        self.data = bytearray()

    def add(self, text):
        if not text or not text.strip():
            return
        piece = (text + "\n").encode("utf-8")
        if len(self.data) + len(piece) > MAX_SOURCE:
            raise ValueError("extracted text size")
        self.data.extend(piece)

    def finish(self):
        raw = bytes(self.data)
        decode(raw)
        return raw


def check_members(archive):
    members = archive.infolist()
    if not 1 <= len(members) <= MAX_MEMBERS:
        raise ValueError("archive member limit")
    names = set()
    expanded = 0
    for m in members:
        name = m.filename
        if (not name or name.startswith("/") or "\\" in name or ":" in name or
                ".." in PurePosixPath(name).parts or name in names or
                "\x00" in m.orig_filename or stat.S_ISLNK(m.external_attr >> 16) or
                m.flag_bits & 1 or m.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError("unsupported archive member")
        names.add(name)
        expanded += m.file_size
        if (m.file_size > MAX_XML or expanded > MAX_EXPANDED or
                m.file_size > MAX_RATIO * max(m.compress_size, 1)):
            raise ValueError("archive expansion limit")
    return names


def xml_part(archive, name):
    with archive.open(name) as f:
        raw = f.read(MAX_XML + 1)
    if len(raw) > MAX_XML:
        raise ValueError("XML size")
    text = raw.decode("utf-8", errors="strict")
    if "\x00" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("unsupported XML declaration")
    # Only UTF-8 bytes are accepted; no DTDs or entity declarations.
    decl = re.match(r"^\ufeff?<\?xml\s+([^?]*)\?>", text)
    if decl:
        enc = re.search(r"encoding\s*=\s*['\"]([^'\"]+)['\"]", decl[1], re.I)
        if enc and enc[1].lower() not in ("utf-8", "utf8"):
            raise ValueError("non-UTF-8 declaration")
    root = ET.fromstring(text)
    count = 0
    stack = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > 100000 or depth > 64:
            raise ValueError("XML complexity")
        stack.extend((child, depth + 1) for child in node)
    return root


def extract_zip(raw, kind, sheet=None):
    out = TextOutput()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = check_members(archive)
        if kind in ("xlsx", "ods"):
            from knowledge_sheets import extract
            return extract(archive, names, kind, xml_part, sheet)
        if kind == "docx":
            root = xml_part(archive, "word/document.xml")
            if root.tag != W + "document":
                raise ValueError("not a Word document")
            for p in root.iter(W + "p"):
                out.add("".join(t.text or "" for t in p.iter(W + "t")))
        elif kind == "pptx":
            slides = [(int(m[1]), n) for n in names
                      if (m := re.fullmatch(r"ppt/slides/slide([1-9][0-9]{0,5})\.xml", n))]
            if not slides:
                raise ValueError("no slide parts")
            for number, name in sorted(slides):
                root = xml_part(archive, name)
                first = True
                for p in root.iter(A + "p"):
                    line = "".join(t.text or "" for t in p.iter(A + "t"))
                    if line.strip():
                        if first:
                            out.add(f"[Slide part {number}]")
                            first = False
                        out.add(line)
        else:
            expected = b"application/vnd.oasis.opendocument." + (b"text" if kind == "odt" else b"presentation")
            if "mimetype" not in names or archive.getinfo("mimetype").file_size > 128 or archive.read("mimetype") != expected:
                raise ValueError("unexpected OpenDocument type")
            root = xml_part(archive, "content.xml")
            if root.tag != ODF_OFFICE + "document-content":
                raise ValueError("not OpenDocument content")
            # Skip nested paragraph extraction to avoid duplicate content.
            stack = [root]
            while stack:
                node = stack.pop()
                if node.tag in (ODF + "p", ODF + "h"):
                    for inline in node.iter():
                        if inline.tag in (ODF+"s", ODF+"tab", ODF+"line-break"):
                            inline.text = " " + (inline.text or "")
                    out.add("".join(node.itertext()))
                else:
                    stack.extend(reversed(list(node)))
    return out.finish()


def pdf_limits():
    # The Library worker and systemd can already impose stricter ceilings.
    for key, maximum in ((resource.RLIMIT_CPU, 10), (resource.RLIMIT_AS, 512 * 1024**2),
                         (resource.RLIMIT_FSIZE, MAX_SOURCE + 1), (resource.RLIMIT_CORE, 0)):
        soft, hard = resource.getrlimit(key)
        limit = min(v for v in (soft, hard, maximum) if v != resource.RLIM_INFINITY)
        resource.setrlimit(key, (limit, limit))


def extract_pdf(raw, binary="/usr/bin/pdftotext"):
    if not raw.startswith(b"%PDF-") or not Path(binary).is_absolute():
        raise ValueError("invalid PDF or parser path")
    with tempfile.TemporaryDirectory(prefix="strato-import-") as directory:
        path = Path(directory)
        (path / "input.pdf").write_bytes(raw)
        with (path / "text").open("wb") as output:
            result = subprocess.run([binary, "-q", "-enc", "UTF-8", "-nopgbrk", "input.pdf", "-"],
                cwd=path, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LANG": "C", "HOME": str(path)},
                timeout=15, check=False, preexec_fn=pdf_limits)
        if result.returncode:
            raise ValueError("PDF extraction failed or exceeded limits")
        with (path / "text").open("rb") as f:
            extracted = f.read(MAX_SOURCE + 1)
    decode(extracted)
    return extracted


def extract_document(path, binary="/usr/bin/pdftotext", *, sheet=None, include_original=False):
    kind = Path(path).suffix.lower().lstrip(".")
    if sheet is not None and kind not in ("xlsx", "ods"):
        raise ValueError("sheet filter requires a workbook")
    raw = read_original(path)
    if kind == "pdf":
        text = extract_pdf(raw, binary)
    elif kind in ("docx", "pptx", "odt", "odp", "xlsx", "ods"):
        text = extract_zip(raw, kind, sheet)
    else:
        raise ValueError("unsupported document format")
    result = text, kind, hashlib.sha256(raw).hexdigest()
    return (*result,raw) if include_original else result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path)
    parser.add_argument("--sheet", help="only this exact sheet name in XLSX or ODS")
    parser.add_argument("--preview", action="store_true", help="show extracted JSON without opening the index")
    parser.add_argument("--pdftotext", default="/usr/bin/pdftotext")
    parser.add_argument("id", nargs="?")
    parser.add_argument("label", nargs="?")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.preview and (args.id or args.label or args.store):
        parser.error("use --preview [--sheet NAME] FILE")
    if not args.preview and not (args.store and args.id and args.label):
        parser.error("use --store DIRECTORY [--sheet NAME] ID LABEL FILE")
    try:
        if not args.preview and not os.environ.get("STRATO_SESSION"):
            from knowledge_index import require_operator_plugin
            require_operator_plugin()
        text, kind, digest, original = extract_document(args.file, args.pdftotext, sheet=args.sheet, include_original=True)
        if args.preview:
            print(json.dumps(dict(source_format=kind, original_sha256=digest,
                                  sha256=hashlib.sha256(text).hexdigest(), text=text.decode())))
            return 0
        if os.environ.get("STRATO_SESSION"):
            from accounts import handle, Denied
            try:
                result = handle(args.store, "operator-import", dict(token=os.environ["STRATO_SESSION"],
                    body=dict(id=args.id, label=args.label, text=text, kind=kind, digest=digest, original=original)))
            except Denied as exc:
                raise ValueError("Access denied") from exc
        else:
            with KnowledgeIndex(args.store) as idx:
                result = idx.ingest(args.id, args.label, text, source_format=kind, original_sha256=digest, original=original)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0
    except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, ET.ParseError,
            LookupError, RuntimeError, subprocess.SubprocessError, zlib.error, OverflowError):
        print("Document import rejected or unavailable.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
