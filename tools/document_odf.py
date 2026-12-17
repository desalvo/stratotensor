# SPDX-License-Identifier: EUPL-1.2
"""OpenDocument 1.3. Literal text and native, editable shapes and cells."""
from html import escape as esc
import re

from document_plugin import INK, ACCENT, MUTED, grid, paragraphs, slides, wrap

URN = "urn:oasis:names:tc:opendocument:xmlns:"
NS = " ".join(f'xmlns:{key}="{URN}{value}:1.0"' for key, value in {
    "office":"office", "style":"style", "text":"text", "table":"table",
    "fo":"xsl-fo-compatible", "draw":"drawing", "svg":"svg-compatible"}.items())


def literal(text):
    return re.sub(r" {2,}|^ | $", lambda m: "<text:s/>"*len(m[0]), esc(text))


def paragraph_style(name, size, color, space):
    weight = "normal" if name == "body" else "bold"
    return (f'<style:style style:name="{name}" style:family="paragraph">'
            f'<style:paragraph-properties fo:margin-bottom="{space}cm"/>'
            f'<style:text-properties fo:font-family="Liberation Sans" fo:font-size="{size}pt" '
            f'fo:color="#{color}" fo:font-weight="{weight}"/></style:style>')


def writer(title, sections):
    styles = "".join(paragraph_style(*v) for v in [
        ("title", 22, INK, .6), ("label", 11, ACCENT, .22),
        ("heading", 16, INK, .3), ("body", 11, INK, .27)])
    lines = []
    for kind, text in [("title", title), *paragraphs(sections)]:
        if kind in ("title", "heading"):
            lines.append(f'<text:h text:style-name="{kind}" text:outline-level="{1 if kind=="title" else 2}">'
                         f'{literal(text)}</text:h>')
        else:
            lines.append(f'<text:p text:style-name="{kind}">{literal(text)}</text:p>')
    return styles, "".join(lines)


def calc(sections):
    rows, widths = grid(sections)
    styles = ['<style:style style:name="head" style:family="table-cell">'
              f'<style:table-cell-properties fo:background-color="#{INK}"/>'
              '<style:text-properties fo:color="#ffffff" fo:font-weight="bold"/></style:style>',
              '<style:style style:name="cell" style:family="table-cell">'
              '<style:table-cell-properties fo:wrap-option="wrap" style:vertical-align="top"/></style:style>']
    content = ['<table:table table:name="Studio">']
    for i, width in enumerate(widths):
        styles.append(f'<style:style style:name="col{i}" style:family="table-column">'
                      f'<style:table-column-properties style:column-width="{width*.24:.2f}cm"/></style:style>')
        content.append(f'<table:table-column table:style-name="col{i}"/>')
    for i, row in enumerate(rows):
        content.append("<table:table-row>")
        for value in row:
            content.append(f'<table:table-cell table:style-name="{"cell" if i else "head"}" office:value-type="string">')
            for line in value.split("\n"):
                content.append(f'<text:p>{literal(line.expandtabs(4))}</text:p>')
            content.append("</table:table-cell>")
        content.append("</table:table-row>")
    return "".join(styles), "".join(content)+"</table:table>"


def frame(kind, top, height, lines):
    content = "".join(f'<text:p text:style-name="{kind}">{literal(line)}</text:p>' for line in lines)
    return (f'<draw:frame draw:style-name="box" svg:x="60pt" svg:y="{top}pt" svg:width="840pt" '
            f'svg:height="{height}pt"><draw:text-box>{content}</draw:text-box></draw:frame>')


def impress(title, sections):
    styles = [paragraph_style("caption", 11, ACCENT, 0), paragraph_style("body", 21, MUTED, .08),
              '<style:style style:name="box" style:family="graphic"><style:graphic-properties '
              'draw:stroke="none" draw:fill="none" draw:textarea-vertical-align="top" '
              'draw:fit-to-size="shrink-to-fit" fo:padding="0cm"/></style:style>']
    pages = []
    for i, (heading, lines) in enumerate(slides(title, sections), 1):
        heads = wrap(heading, 39)
        styles.append(paragraph_style(f"title{i}", min(30, 79//len(heads)), INK, 0))
        pages.append(f'<draw:page draw:name="Slide {i}" draw:master-page-name="Studio">' +
                     frame("caption", 34, 30, [f"STRATOTENSOR     /     {i:02}"]) +
                     frame(f"title{i}", 78, 105, heads) + frame("body", 192, 284, lines or [""]) +
                     frame("caption", 490, 38, wrap(title, 95)) + "</draw:page>")
    return "".join(styles), "".join(pages)


def build(kind, title, sections):
    body = {"odt":"text", "ods":"spreadsheet", "odp":"presentation"}[kind]
    mime = "application/vnd.oasis.opendocument."+body
    if kind == "odt":
        styles, data = writer(title, sections)
    elif kind == "ods":
        styles, data = calc(sections)
    else:
        styles, data = impress(title, sections)
    page = ('fo:page-width="960pt" fo:page-height="540pt" style:print-orientation="landscape" fo:margin="0cm"'
            if kind == "odp" else 'fo:page-width="21cm" fo:page-height="29.7cm" style:print-orientation="portrait" fo:margin="2cm"')
    return {
        "mimetype": mime.encode(),
        "META-INF/manifest.xml": (
            f'<manifest:manifest xmlns:manifest="{URN}manifest:1.0" manifest:version="1.3">'
            f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}" manifest:version="1.3"/>'
            '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
            '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/></manifest:manifest>'),
        "styles.xml": (
            f'<office:document-styles {NS} office:version="1.3"><office:styles/>'
            '<office:automatic-styles><style:page-layout style:name="page">'
            f'<style:page-layout-properties {page}/></style:page-layout></office:automatic-styles>'
            '<office:master-styles><style:master-page style:name="Studio" style:page-layout-name="page"/>'
            '</office:master-styles></office:document-styles>'),
        "content.xml": (
            f'<office:document-content {NS} office:version="1.3"><office:automatic-styles>{styles}'
            f'</office:automatic-styles><office:body><office:{body}>{data}</office:{body}>'
            '</office:body></office:document-content>')}
