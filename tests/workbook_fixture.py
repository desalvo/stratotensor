# SPDX-License-Identifier: EUPL-1.2
"""Tiny offline workbook XML parts for Python, bridge and browser tests."""
import io
import sys
import zipfile

X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
ODF = "urn:oasis:names:tc:opendocument:xmlns:"


def packed(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in parts.items():
            z.writestr(name, value)
    return buf.getvalue()


def xlsx_parts():
    # Deliberately different physical order and relationship order.
    return {
        "xl/workbook.xml": f'''<workbook xmlns="{X}" xmlns:r="{REL}"><sheets>
            <sheet name="Survey" sheetId="2" r:id="rB"/>
            <sheet name="Internal" state="hidden" sheetId="1" r:id="rA"/>
            </sheets></workbook>''',
        "xl/_rels/workbook.xml.rels": f'''<Relationships xmlns="{PKG}">
            <Relationship Type="{REL}/worksheet" Id="rA" Target="worksheets/sheet1.xml"/>
            <Relationship Type="{REL}/worksheet" Id="rB" Target="/xl/worksheets/sheet2.xml"/>
            </Relationships>''',
        "xl/sharedStrings.xml": f'''<sst xmlns="{X}"><si><r><t>Tor</t></r><r><t>ino 🌌</t></r>
            <rPh><t>ignore</t></rPh></si></sst>''',
        "xl/worksheets/sheet2.xml": f'''<worksheet xmlns="{X}"><sheetData>
            <row r="1"><c r="A1" t="inlineStr"><is><t>Città</t></is></c></row>
            <row r="4"><c r="A4" t="s"><v>0</v></c><c r="C4"><v>35</v></c>
            <c r="AA4"><f>C4*2</f><v>70</v></c><c r="AB4"><f>Unsupported()</f></c>
            <c r="AC4" t="b"><v>1</v></c></row>
            </sheetData></worksheet>''',
        "xl/worksheets/sheet1.xml": f'''<worksheet xmlns="{X}"><sheetData><row>
            <c t="inlineStr"><is><t>Restricted</t></is></c></row></sheetData></worksheet>'''
    }


def ods_parts():
    return {
        "mimetype": "application/vnd.oasis.opendocument.spreadsheet",
        "content.xml": f'''<office:document-content xmlns:office="{ODF}office:1.0"
            xmlns:table="{ODF}table:1.0" xmlns:text="{ODF}text:1.0">
            <office:body><office:spreadsheet><table:table table:name="Survey">
            <table:table-header-rows><table:table-row><table:table-cell>
            <text:p>Città</text:p></table:table-cell></table:table-row></table:table-header-rows>
            <table:table-row table:number-rows-repeated="2"/>
            <table:table-row-group><table:table-row table:number-rows-repeated="2">
            <table:table-cell><text:p>Tor<text:span>ino</text:span><text:s/>🌌</text:p></table:table-cell>
            <table:covered-table-cell/><table:table-cell office:value="35" office:value-type="float"/>
            <table:table-cell table:number-columns-repeated="23"/>
            <table:table-cell table:formula="of:=[.C4]*2" office:value="70"/>
            <table:table-cell table:number-columns-repeated="2" office:date-value="2026-12-17" office:value-type="date"/>
            </table:table-row></table:table-row-group></table:table>
            <table:table table:name="Internal"><table:table-row><table:table-cell>
            <text:p>Restricted</text:p></table:table-cell></table:table-row></table:table>
            </office:spreadsheet></office:body></office:document-content>'''
    }


if __name__ == "__main__":
    sys.stdout.buffer.write(packed({"xlsx": xlsx_parts, "ods": ods_parts}[sys.argv[1]]()))
