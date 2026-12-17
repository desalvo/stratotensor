# SPDX-License-Identifier: EUPL-1.2
"""Read stored workbook values only. Archive and XML policy belong to knowledge_import."""
import json
import re

from knowledge_index import CHUNK, MAX_SOURCE, decode

X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
MAX_ROWS, MAX_COLS, MAX_SHEETS = 1048576, 16384, 128


def bounded(value, limit):
    if not re.fullmatch(r"[1-9][0-9]{0,6}", value) or int(value) > limit:
        raise ValueError("invalid spreadsheet index or repetition")
    return int(value)


def column_name(number):
    name = ""
    while number:
        number, digit = divmod(number - 1, 26)
        name = chr(65 + digit) + name
    return name


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def fragments(value, limit):
    """Fit a quoted cell fragment and prefer word boundaries when possible."""
    start = 0
    while start < len(value):
        end = min(start + limit - 2, len(value))
        while len(quote(value[start:end])) > limit:
            end = start + (end - start) // 2
        if end < len(value):
            split = value.rfind(" ", start + (end - start) // 2, end)
            if split != -1:
                end = split + 1
        yield value[start:end]
        start = end


class Workbook:
    def __init__(self, selected):
        self.selected = selected
        self.names = set()
        self.output = bytearray()

    def include(self, name):
        if (not name.strip() or len(name.encode()) > 256 or name.casefold() in self.names
                or len(self.names) >= MAX_SHEETS or any(ord(c) < 32 for c in name)):
            raise ValueError("invalid or ambiguous sheet name")
        self.names.add(name.casefold())
        self.prefix = quote(name) + "!"
        return self.selected is None or self.selected == name

    def row(self, number, cells):
        # A record never spans two rows. Repeat the address on every fragment
        # of a long cell so even a standalone retrieval hit remains attributable.
        line = ""
        for column, (value, cached) in cells:
            address = self.prefix + column_name(column) + str(number)
            if cached:
                address += " [cached]"
            if len(value) > MAX_SOURCE:
                raise ValueError("cell size limit")
            value = " ".join(value.split())
            if not value:
                continue
            for i, part in enumerate(fragments(value, CHUNK - len(address) - 5)):
                entry = address + (" += " if i else " = ") + quote(part)
                if line and len(line) + 3 + len(entry) >= CHUNK:
                    self.emit(line)
                    line = ""
                line += (" | " if line else "") + entry
        if line:
            self.emit(line)

    def emit(self, line):
        if len(line) >= CHUNK:
            raise ValueError("spreadsheet record limit")
        self.output.extend((line + "\n").encode())
        if len(self.output) > MAX_SOURCE:
            raise ValueError("extracted spreadsheet size")

    def finish(self):
        raw = bytes(self.output)
        decode(raw)
        return raw


def rich_string(node):
    if node is None:
        return ""
    # Only ordinary text and rich-text runs, never phonetic guides.
    return "".join((part.text or "") if part.tag == X+"t" else part.findtext(X+"t", "")
                   for part in node if part.tag in (X+"t", X+"r"))


def xlsx_value(cell, shared):
    kind = cell.get("t", "n")
    value = cell.findtext(X+"v", "")
    cached = cell.find(X+"f") is not None
    if kind == "inlineStr":
        value = rich_string(cell.find(X+"is"))
    elif not value or kind == "e":
        return None
    elif kind == "s":
        if not re.fullmatch(r"[0-9]{1,6}", value) or int(value) >= len(shared):
            raise ValueError("invalid shared string index")
        value = shared[int(value)]
    elif kind == "b":
        value = {"0":"false", "1":"true", "true":"true", "false":"false"}[value]
    elif kind not in ("n", "str", "d"):
        raise ValueError("unsupported cell type")
    return (value, cached) if value else None


def xlsx_rows(root, shared, book):
    data = root.find(X+"sheetData")
    if root.tag != X+"worksheet" or data is None:
        raise ValueError("missing worksheet data")
    number = 0
    for row in data.findall(X+"row"):
        prev = number
        number = bounded(row.get("r", str(prev + 1)), MAX_ROWS)
        if number <= prev:
            raise ValueError("invalid worksheet row order")
        cells = []
        column = 0
        for c in row.findall(X+"c"):
            ref = c.get("r", column_name(column+1) + str(number))
            m = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", ref)
            if not m or int(m[2]) != number:
                raise ValueError("invalid cell coordinate")
            index = 0
            for letter in m[1]:
                index = index * 26 + ord(letter) - 64
            if not column < index <= MAX_COLS:
                raise ValueError("invalid column order")
            column = index
            data_value = xlsx_value(c, shared)
            if data_value:
                cells.append((column, data_value))
        book.row(number, cells)


def xlsx(xml, names, book):
    root = xml("xl/workbook.xml")
    rels = xml("xl/_rels/workbook.xml.rels")
    if root.tag != X+"workbook" or rels.tag != PKG+"Relationships":
        raise ValueError("invalid workbook")
    links = {}
    for rel in rels.findall(PKG+"Relationship"):
        rid = rel.get("Id")
        if not rid or rid in links:
            raise ValueError("invalid relationship ID")
        links[rid] = rel
    shared = []
    if "xl/sharedStrings.xml" in names:
        strings = xml("xl/sharedStrings.xml")
        if strings.tag != X+"sst":
            raise ValueError("bad shared strings")
        shared = [rich_string(si).strip() for si in strings.findall(X+"si")]
    seen = set()
    for sheet in root.findall(X+"sheets/"+X+"sheet"):
        if not book.include(sheet.get("name", "")):
            continue
        rel = links[sheet.attrib["{"+REL+"}id"]]
        target = rel.get("Target", "")
        if (rel.get("Type") != REL+"/worksheet" or rel.get("TargetMode", "Internal") != "Internal"
                or not re.fullmatch(r"(?:/xl/)?worksheets/[A-Za-z0-9_.-]+\.xml", target)):
            raise ValueError("unsupported sheet relationship")
        path = target[1:] if target.startswith("/") else "xl/"+target
        if path in seen:
            raise ValueError("duplicate sheet target")
        seen.add(path)
        xlsx_rows(xml(path), shared, book)


def ods_rows(node):
    for child in node:
        if child.tag == TABLE+"table-row":
            yield child
        elif child.tag in (TABLE+"table-header-rows", TABLE+"table-rows", TABLE+"table-row-group"):
            yield from ods_rows(child)


def paragraph_text(p):
    parts = [p.text or ""]
    for child in p:
        if child.tag in (TEXT+"s", TEXT+"tab", TEXT+"line-break"):
            parts.append(" ")
        elif child.tag in (TEXT+"span", TEXT+"a"):
            parts.append(paragraph_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def ods_value(cell):
    kind = cell.get(OFFICE+"value-type")
    if kind == "void":
        return None
    text = " ".join(paragraph_text(p) for p in cell.findall(TEXT+"p"))
    if not text.strip():
        field = {"date":"date-value", "time":"time-value", "boolean":"boolean-value",
                 "string":"string-value"}.get(kind, "value")
        text = cell.get(OFFICE+field, "")
    return (text, TABLE+"formula" in cell.attrib) if text.strip() else None


def ods(xml, book):
    root = xml("content.xml")
    data = root.find(OFFICE+"body/"+OFFICE+"spreadsheet")
    if root.tag != OFFICE+"document-content" or data is None:
        raise ValueError("bad spreadsheet content")
    for table in data.findall(TABLE+"table"):
        if not book.include(table.get(TABLE+"name", "")):
            continue
        number = 0
        for row in ods_rows(table):
            count = bounded(row.get(TABLE+"number-rows-repeated", "1"), MAX_ROWS-number)
            column, cells = 0, []
            for cell in row:
                if cell.tag not in (TABLE+"table-cell", TABLE+"covered-table-cell"):
                    continue
                copies = bounded(cell.get(TABLE+"number-columns-repeated", "1"), MAX_COLS-column)
                value = ods_value(cell) if cell.tag == TABLE+"table-cell" else None
                if value:
                    cells.extend((column+i+1, value) for i in range(copies))
                column += copies
            # Skip empty padding in constant time. Nonempty expansion is
            # stopped by the incremental UTF-8 output limit.
            if cells:
                for i in range(count):
                    book.row(number+i+1, cells)
            number += count


def extract(archive, names, kind, xml_part, sheet=None):
    book = Workbook(sheet)
    def xml(path):
        return xml_part(archive, path)
    if kind == "xlsx":
        xlsx(xml, names, book)
    elif kind == "ods":
        if (archive.getinfo("mimetype").file_size > 128 or
                archive.read("mimetype") != b"application/vnd.oasis.opendocument.spreadsheet"):
            raise ValueError("bad ODS type")
        ods(xml, book)
    else:
        raise ValueError("unsupported spreadsheet format")
    return book.finish()
