# SPDX-License-Identifier: EUPL-1.2
"""OOXML with fixed internal relationships and editable paragraphs, shapes and cells."""
from html import escape as esc
import re

from document_plugin import INK, ACCENT, MUTED, grid, paragraphs, slides, wrap

BASE = "http://schemas.openxmlformats.org/"
REL = BASE+"officeDocument/2006/relationships"
W = BASE+"wordprocessingml/2006/main"
S = BASE+"spreadsheetml/2006/main"
P = BASE+"presentationml/2006/main"
A = BASE+"drawingml/2006/main"
PNS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{REL}"'
MIME = "application/vnd.openxmlformats-officedocument."


def rels(*links):
    entries = "".join(f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{path}"/>'
                      for i, (kind, path) in enumerate(links, 1))
    return f'<Relationships xmlns="{BASE}package/2006/relationships">{entries}</Relationships>'


def word(title, sections):
    styles = {"title": (42, INK, 0), "heading": (32, INK, 1), "label": (20, ACCENT, 1),
              "body": (23, INK, None)}
    body = []
    for kind, text in [("title", title), *paragraphs(sections)]:
        size, color, outline = styles[kind]
        start, end = ("", "") if outline is None else ("<w:keepNext/>", f'<w:outlineLvl w:val="{outline}"/>')
        bold = "" if outline is None else "<w:b/>"
        body.append(f'<w:p><w:pPr>{start}<w:spacing w:before="{150 if bold else 0}" w:after="120"/>{end}'
                    f'</w:pPr><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>{bold}'
                    f'<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>'
                    f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>')
    return (f'<w:document xmlns:w="{W}"><w:body>'+"".join(body)+
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" '
            'w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/>'
            '</w:sectPr></w:body></w:document>')


def workbook(parts, types, sections):
    rows, widths = grid(sections)
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
                   for i, w in enumerate(widths, 1))
    content = []
    for n, row in enumerate(rows, 1):
        content.append(f'<row r="{n}">')
        for col, value in enumerate(row):
            # Force literal string even for formula prefixes and OOXML escape sequences.
            safe = re.sub(r"_(?=x[0-9a-fA-F]{4}_)", "_x005F_", value)
            content.append(f'<c r="{chr(65+col)}{n}" t="inlineStr" s="{1 if n==1 else 0}">'
                           f'<is><t xml:space="preserve">{esc(safe)}</t></is></c>')
        content.append("</row>")
    parts["xl/worksheets/sheet1.xml"] = (
        f'<worksheet xmlns="{S}"><sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        f'</sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(content)}</sheetData>'
        f'<autoFilter ref="A1:{chr(64+len(widths))}{len(rows)}"/></worksheet>')
    parts["xl/styles.xml"] = (
        f'<styleSheet xmlns="{S}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        f'<fill><patternFill patternType="solid"><fgColor rgb="FF{INK}"/></patternFill></fill></fills>'
        '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
        '<alignment vertical="top" wrapText="1"/></xf><xf numFmtId="49" fontId="1" fillId="2" borderId="0" xfId="0" '
        'applyFont="1" applyFill="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    parts["xl/_rels/workbook.xml.rels"] = rels(("worksheet", "worksheets/sheet1.xml"), ("styles", "styles.xml"))
    types.update({"xl/worksheets/sheet1.xml": "spreadsheetml.worksheet", "xl/styles.xml": "spreadsheetml.styles"})
    return (f'<workbook xmlns="{S}" xmlns:r="{REL}"><sheets><sheet name="Studio" sheetId="1" '
            'r:id="rId1"/></sheets></workbook>')


def theme():
    scheme = dict(dk1=INK, lt1="FFFFFF", dk2=MUTED, lt2="F3F6FB", accent1=ACCENT, accent2="364FA3",
                  accent3="5F51B2", accent4="AC470F", accent5="336BB8", accent6="126363",
                  hlink="134AD8", folHlink="775187")
    colors = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in scheme.items())
    fonts = "".join(f'<a:{k}Font><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:{k}Font>'
                    for k in ("major", "minor"))
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    rules = "".join(f'<a:ln w="{w}">{fill}</a:ln>' for w in (6350, 12700, 19050))
    effects = "<a:effectStyle><a:effectLst/></a:effectStyle>"*3
    return (f'<a:theme xmlns:a="{A}" name="Studio"><a:themeElements><a:clrScheme name="Studio">{colors}</a:clrScheme>'
            f'<a:fontScheme name="Studio">{fonts}</a:fontScheme><a:fmtScheme name="Studio"><a:fillStyleLst>{fill*3}'
            f'</a:fillStyleLst><a:lnStyleLst>{rules}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def shape(i, label, top, height, size, color, lines):
    text = "".join(f'<a:p><a:r><a:rPr lang="en-US" sz="{size*100}" b="{int(i!=4)}">'
                   f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="Calibri"/>'
                   f'</a:rPr><a:t>{esc(line)}</a:t></a:r></a:p>' for line in lines)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{label}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="762000" y="{top*12700}"/><a:ext cx="10668000" cy="{height*12700}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody>'
            '<a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0"><a:normAutofit/></a:bodyPr>'
            f'<a:lstStyle/>{text}</p:txBody></p:sp>')


def presentation(parts, types, title, sections):
    start = ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/>'
             '<p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>')
    end = '</p:spTree></p:cSld>'
    layout, master = "slideLayouts/slideLayout1.xml", "slideMasters/slideMaster1.xml"
    types.update({"ppt/"+layout: "presentationml.slideLayout", "ppt/"+master: "presentationml.slideMaster",
                  "ppt/theme/theme1.xml": "theme"})
    parts["ppt/theme/theme1.xml"] = theme()
    parts["ppt/"+layout] = f'<p:sldLayout {PNS} type="blank" preserve="1">{start}{end}</p:sldLayout>'
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = rels(("slideMaster", "../"+master))
    parts["ppt/"+master] = (
        f'<p:sldMaster {PNS}>{start}{end}<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" '
        'accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
        'accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst>'
        '<p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = rels(("slideLayout", "../"+layout), ("theme", "../theme/theme1.xml"))
    links = [("slideMaster", master)]
    ids = []
    for i, (heading, lines) in enumerate(slides(title, sections), 1):
        path = f"slides/slide{i}.xml"
        links.append(("slide", path))
        ids.append(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>')
        types["ppt/"+path] = "presentationml.slide"
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = rels(("slideLayout", "../"+layout))
        heads = wrap(heading, 39)
        shapes = (shape(2, "Section", 34, 30, 12, ACCENT, [f"STRATOTENSOR     /     {i:02}"]) +
                  shape(3, "Title", 78, 105, min(30, 79//len(heads)), INK, heads) +
                  shape(4, "Content", 192, 284, 21, MUTED, lines or [""]) +
                  shape(5, "Document", 490, 38, 11, ACCENT, wrap(title, 95)))
        parts["ppt/"+path] = f'<p:sld {PNS}>{start}{shapes}{end}</p:sld>'
    parts["ppt/_rels/presentation.xml.rels"] = rels(*links)
    return (f'<p:presentation {PNS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
            f'</p:sldMasterIdLst><p:sldIdLst>{"".join(ids)}</p:sldIdLst>'
            '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')


def build(kind, title, sections):
    main, suffix = {"docx": ("word/document.xml", "wordprocessingml.document"),
                    "xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
                    "pptx": ("ppt/presentation.xml", "presentationml.presentation")}[kind]
    parts = {"_rels/.rels": rels(("officeDocument", main))}
    types = {main: suffix+".main"}
    if kind == "docx":
        parts[main] = word(title, sections)
    elif kind == "xlsx":
        parts[main] = workbook(parts, types, sections)
    else:
        parts[main] = presentation(parts, types, title, sections)
    overrides = "".join(f'<Override PartName="/{part}" ContentType="{MIME}{t}+xml"/>' for part, t in types.items())
    parts["[Content_Types].xml"] = (
        f'<Types xmlns="{BASE}package/2006/content-types"><Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/>{overrides}</Types>')
    return parts
