# SPDX-License-Identifier: EUPL-1.2
"""Bounded text-to-document layouts. All data comes from stored conversation turns."""
import csv
import html
import io
import json
import re
import textwrap
import unicodedata
import zipfile
import zlib

API = 1
TEXT_FORMATS = ("txt", "md", "html", "json", "csv")
FORMATS = TEXT_FORMATS + ("pdf", "docx", "odt", "xlsx", "ods", "pptx", "odp")
MAX_INPUT = 48 * 1024
MAX_TURNS = 100
MAX_OUTPUT = 1024 * 1024
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
INK, ACCENT, MUTED = "132E48", "007B77", "496579"


def clean(value):
    if not isinstance(value, str) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]", value):
        raise ValueError("invalid document text")
    return value.replace("\r\n", "\n").replace("\r", "\n")


def document(title, turns, single):
    title = clean(title).strip()
    if not title or len(title) > 80 or "\n" in title or "\t" in title or not 1 <= len(turns) <= MAX_TURNS:
        raise ValueError("invalid title or turn count")
    sections = []
    total = 0
    for i, turn in enumerate(turns, 1):
        for key in (("answer",) if single else ("question", "answer")):
            text = clean(turn[key])
            total += len(text.encode())
            if total > MAX_INPUT:
                raise ValueError("document limit")
            label = "" if single else f"{i:02}   /   {key.upper()}"
            sections.append((label, text))
    return title, sections


def paragraphs(sections):
    for label, text in sections:
        if label:
            yield "label", label
        for line in text.split("\n"):
            heading = re.fullmatch(r"#{1,4}\s+(.+)", line)
            if heading:
                yield "heading", heading[1]
            else:
                yield "body", line.expandtabs(4)


def cells(sections):
    """Split only explicit tables. Never evaluate expressions or infer dates."""
    if len(sections) > 1:
        return [["Turn", "Role", "Text"]] + [
            [str(i // 2 + 1), "Assistant" if i % 2 else "User", value]
            for i, (_, value) in enumerate(sections)]
    lines = sections[0][1].split("\n")
    meaningful = [x.strip() for x in lines if x.strip()]
    if meaningful and all(x.startswith("|") and x.endswith("|") and x.count("|") >= 3 for x in meaningful):
        rows = [[c.strip() for c in x[1:-1].split("|")] for x in meaningful]
        if len(rows) > 1 and all(re.fullmatch(r":?-{3,}:?", c) for c in rows[1]):
            del rows[1]
    elif any("\t" in line for line in lines):
        rows = [line.split("\t") for line in lines]
    else:
        rows = [["Line", "Text"]] + [[str(i), x] for i, x in enumerate(lines, 1)]
    return rows


def grid(sections):
    rows = cells(sections)
    columns = max(map(len, rows))
    if (len(rows) > 1000 or columns > 26 or sum(map(len, rows)) > 4096
            or any(len(c.encode("utf-16le")) > 65534 for row in rows for c in row)):
        raise ValueError("sheet limits")
    widths = [min(85, max(14, max((len(r[i]) for r in rows if i < len(r)), default=0)+3))
              for i in range(columns)]
    return rows, widths


def slides(title, sections):
    # Use short lines and multiple slides instead of shrinking the type.
    pages = []
    for label, text in sections:
        current = []
        heading = label or title
        custom = False
        for line in text.splitlines() or [""]:
            match = re.fullmatch(r"#{1,4}\s+(.{1,70})", line)
            if match:
                if current or custom:
                    pages.append((heading, current))
                heading, current, custom = match[1], [], True
            else:
                for part in wrap(line, 54):
                    if len(current) == 9:
                        pages.append((heading, current))
                        current = []
                    current.append(part)
        if current or heading:
            pages.append((heading, current))
        if len(pages) > 40:
            raise ValueError("slide count")
    return pages


def wrap(text, width):
    # Conservative display width for wide glyphs and unbroken identifiers.
    lines = []
    for part in textwrap.wrap(text.expandtabs(4), width=width, break_on_hyphens=False) or [""]:
        start = units = 0
        for i, ch in enumerate(part):
            cost = 2 if unicodedata.east_asian_width(ch) in ("W", "F") or ch in "MW@" else 1
            if units + cost > width:
                lines.append(part[start:i])
                start, units = i, 0
            units += cost
        lines.append(part[start:])
    return lines


def package(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for path, content in parts.items():
            raw = content if isinstance(content, bytes) else (XML + content).encode()
            info = zipfile.ZipInfo(path)
            # Stored mimetype must come first in ODF. Bound compression ratios
            # even for repeated model output so our own importer accepts the file.
            mode = zipfile.ZIP_STORED if path == "mimetype" else zipfile.ZIP_DEFLATED
            if len(raw) > 128 * len(zlib.compress(raw)):
                mode = zipfile.ZIP_STORED
            archive.writestr(info, raw, compress_type=mode)
    return buf.getvalue()


def csv_literal(value):
    # Check compatibility equivalents and invisible prefixes without altering benign content.
    for char in unicodedata.normalize("NFKC", value):
        if char.isspace() or unicodedata.category(char) == "Cf":
            continue
        if char in "=+-@":
            return "'" + value
        break
    return value


def text_export(kind, title, sections):
    if kind == "json":
        messages = [{"turn": i // 2 + 1, "role": "user" if label and i % 2 == 0 else "assistant",
                     "text": text} for i, (label, text) in enumerate(sections)]
        return json.dumps({"title": title, "messages": messages}, ensure_ascii=False, indent=2) + "\n"
    if kind == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output, quoting=csv.QUOTE_ALL)
        for row in grid(sections)[0]:
            writer.writerow(map(csv_literal, row))
        return output.getvalue()
    if kind == "html":
        safe = html.escape(title)
        lines = ['<!doctype html><meta charset="utf-8">',
                 """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">""",
                 f"<title>{safe}</title><h1>{safe}</h1>"]
        for label, text in sections:
            if label:
                lines.append(f"<h2>{label}</h2>")
            lines.append(f"<pre><span>{html.escape(text)}</span></pre>")
        return "\n".join(lines) + "\n"
    # Indentation keeps embedded HTML, fences and image links inert in Markdown.
    if kind == "md":
        heading = "".join(c if c.isalnum() or c.isspace() else f"&#{ord(c)};" for c in title)
        lines = ["# " + heading]
        for label, text in sections:
            if label:
                lines.append("## " + label)
            lines.append("    " + text.replace("\n", "\n    "))
    else:
        lines = [title]
        for label, text in sections:
            if label:
                lines.append(label)
            lines.append(text)
    return "\n\n".join(lines) + "\n"


def render(kind, title, turns, single):
    if kind not in FORMATS:
        raise ValueError("invalid format")
    title, sections = document(title, turns, single)
    if sum(t.count("\n")+1 for _, t in sections) > 1500:
        raise ValueError("line limit")
    if kind in TEXT_FORMATS:
        data = text_export(kind, title, sections).encode()
    elif kind == "pdf":
        from document_pdf import pdf
        data = pdf(title, list(paragraphs(sections)))
    else:
        if kind.startswith("od"):
            from document_odf import build
        else:
            from document_office import build
        data = package(build(kind, title, sections))
    if not 0 < len(data) <= MAX_OUTPUT:
        raise ValueError("output size")
    return data
