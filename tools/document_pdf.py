# SPDX-License-Identifier: EUPL-1.2
"""Paginated A4 report with selectable text and no active PDF objects."""
import io
import unicodedata

from document_plugin import wrap

NAVY = (0.07, 0.17, 0.27)
TEAL = (0.00, 0.46, 0.45)
GRAY = (0.29, 0.39, 0.47)
FACE = {"title": (23, NAVY), "heading": (16, NAVY), "label": (10, TEAL),
        "body": (11, NAVY), "footer": (9, GRAY), "brand": (10, TEAL)}


class Basic:
    """Built-in Helvetica with WinAnsi encoding. All strings are hex literals."""
    def __init__(self):
        self.pages = []

    def start(self):
        self.pages.append(["0 0.46 0.45 rg 52 771 491 2 re f\n"])

    def line(self, kind, value, x, y):
        size, color = FACE[kind]
        font = "F1" if kind in ("body", "footer") else "F2"
        raw = unicodedata.normalize("NFC", value).encode("cp1252").hex()
        self.pages[-1].append("%g %g %g rg " % color +
                              f"BT /{font} {size} Tf {x} {842-y} Td <{raw}> Tj ET\n")

    def finish(self):
        ids = " ".join(f"{i*2+5} 0 R" for i in range(len(self.pages)))
        objects = ["<< /Type /Catalog /Pages 2 0 R >>",
                   f"<< /Type /Pages /Count {len(self.pages)} /Kids [{ids}] >>"]
        for font in ["Helvetica", "Helvetica-Bold"]:
            objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{font} /Encoding /WinAnsiEncoding >>")
        for page in self.pages:
            stream = "".join(page)
            objects.extend(["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                            "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                            f"/Contents {len(objects)+2} 0 R >>",
                            f"<< /Length {len(stream)} >>\nstream\n{stream}endstream"])
        buf = io.BytesIO(b"")
        buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = ["0000000000 65535 f \n"]
        for i, obj in enumerate(objects, 1):
            offsets.append(f"{buf.tell():010} 00000 n \n")
            buf.write(f"{i} 0 obj\n{obj}\nendobj\n".encode("ascii"))
        xref = buf.tell()
        buf.write((f"xref\n0 {len(offsets)}\n" + "".join(offsets) +
                   f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").encode())
        return buf.getvalue()


class Unicode:
    """Optional distribution Cairo binding for additional Latin, Greek and Cyrillic text."""
    def __init__(self):
        import cairo
        self.cairo = cairo
        self.buffer = io.BytesIO()
        self.surface = cairo.PDFSurface(self.buffer, 595, 842)
        self.ctx = cairo.Context(self.surface)
        self.first = True

    def start(self):
        if not self.first:
            self.ctx.show_page()
        self.first = False
        self.ctx.set_source_rgb(*TEAL)
        self.ctx.rectangle(52, 69, 491, 2)
        self.ctx.fill()

    def line(self, kind, value, x, y):
        size, color = FACE[kind]
        value = unicodedata.normalize("NFC", value)
        if any(ord(ch) > 0x52f and not 0x2000 <= ord(ch) <= 0x22ff for ch in value):
            raise ValueError("use editable output for other scripts")
        weight = self.cairo.FONT_WEIGHT_NORMAL if kind in ("body", "footer") else self.cairo.FONT_WEIGHT_BOLD
        self.ctx.select_font_face("DejaVu Sans", self.cairo.FONT_SLANT_NORMAL, weight)
        self.ctx.set_font_size(size)
        glyphs = self.ctx.get_scaled_font().text_to_glyphs(0, 0, value, False)
        if any(index == 0 for index, _, _ in glyphs) or self.ctx.text_extents(value).width > 550-x:
            raise ValueError("unavailable glyph or excessive width")
        self.ctx.set_source_rgb(*color)
        self.ctx.move_to(x, y)
        self.ctx.show_text(value)

    def finish(self):
        self.surface.finish()
        return self.buffer.getvalue()


def pdf(title, blocks):
    try:
        unicodedata.normalize("NFC", title+"".join(text for _, text in blocks)).encode("cp1252")
        canvas = Basic()
    except UnicodeEncodeError:
        try:
            canvas = Unicode()
        except (ImportError, ValueError) as exc:
            raise ValueError("Unicode renderer unavailable") from exc
    page = 0
    y = 1000
    for kind, text in [("title", title), *blocks]:
        points = FACE[kind][0]
        if kind != "body":
            y += 14
        for line in wrap(text, int(482/(points*0.81))):
            if y+points+(24 if kind != "body" else 0) > 763:
                page += 1
                if page > 48:
                    raise ValueError("page limit")
                canvas.start()
                canvas.line("brand", "S T R A T O T E N S O R     /     S T U D I O", 52, 52)
                canvas.line("footer", f"StratoTensor     /     {page:02}", 52, 803)
                y = 91
            canvas.line(kind, line, 52, y+points)
            y += points+7
        if kind == "title":
            y += 10
    return canvas.finish()
