#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Render editable A4 brochures from StratoTensor's bilingual Markdown drafts."""
import argparse
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HEADINGS = {
    "it": ["Ambiente AI dal dispositivo edge al cluster HPC", "Compatibilità hardware",
           "Funzioni di Studio", "Architettura modulare e privata", "Stato del progetto"],
    "en": ["AI workspace from edge to HPC", "Hardware compatibility",
           "Studio capabilities", "Modular and private architecture", "Project status"]
}


def configure(d):
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(1.9)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.6)
    sec.header_distance, sec.footer_distance = Cm(.8), Cm(.8)
    for name in ["Normal", "Title", "Subtitle", "Heading 1", "Caption"]:
        style = d.styles[name]
        style.font.name = "Calibri"
        style.font.color.rgb = RGBColor.from_string("000000")
        rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ["asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"]:
            rfonts.attrib.pop(qn("w:"+attr),None)
        rfonts.set(qn("w:ascii"), "Calibri"); rfonts.set(qn("w:hAnsi"), "Calibri")
        ppr = style.element.get_or_add_pPr()
        b = ppr.find(qn("w:pBdr"))
        if b is not None: ppr.remove(b)
    normal = d.styles["Normal"]
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.08
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.widow_control = True
    for name, size, before, after in [("Title",26,0,5),("Subtitle",12,0,12),("Heading 1",14,12,4),("Caption",9,2,7)]:
        st=d.styles[name];st.font.size=Pt(size)
        st.paragraph_format.space_before=Pt(before);st.paragraph_format.space_after=Pt(after)
        st.paragraph_format.keep_with_next = name in ("Title","Subtitle","Heading 1")
    d.styles["Heading 1"].font.bold=True
    d.styles["Caption"].font.italic=True
    d.styles["Caption"].font.color.rgb=RGBColor.from_string("475569")
    return sec


def figure(d,path,width,alt,caption):
    p=d.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after=Pt(0)
    p.paragraph_format.keep_with_next=True
    shape=p.add_run().add_picture(str(path),width=Cm(width))
    shape._inline.docPr.set("descr",alt)
    p=d.add_paragraph(caption,"Caption")
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER


def build(lang,root,screens,out):
    d=Document();sec=configure(d)
    source=(root/"docs/manuals"/lang/"brochure.md").read_text()
    sections=source.split("\n## ")[1:]
    assert len(sections)==5
    title="StratoTensor brochure di prodotto" if lang=="it" else "StratoTensor product brochure"
    d.add_paragraph(title,"Title")
    d.add_paragraph("Versione 0.1.0   |   Anteprima di sviluppo   |   EUPL-1.2" if lang=="it"
                    else "Version 0.1.0   |   Development preview   |   EUPL-1.2","Subtitle")
    figure(d,root/"docs/manuals/assets/cover-lab.jpg",16.5,
           "Illustrazione di laboratorio AI" if lang=="it" else "Illustration of an AI laboratory",
           "Illustrazione concettuale del laboratorio AI StratoTensor" if lang=="it"
           else "Conceptual illustration of the StratoTensor AI laboratory")
    for pos,block in enumerate(sections):
        if pos==2:
            d.add_page_break()
        d.add_heading(HEADINGS[lang][pos],level=1)
        body=block.split("\n",1)[1].strip()
        for paragraph in body.split("\n"):
            if paragraph.strip(): d.add_paragraph(paragraph.strip())
        if pos==2:
            commit=(screens/"COMMIT").read_text().strip()[:12]
            figure(d,screens/"overview-desktop.png",13.5,
                   "Dashboard Studio in modalità scura" if lang=="it" else "Studio dashboard in dark mode",
                   f"Schermata reale di Studio offline  |  Commit {commit}" if lang=="it"
                   else f"Actual offline Studio capture  |  Commit {commit}")
    footer=sec.footer.paragraphs[0]
    footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    run=footer.add_run("StratoTensor   |   0.1.0   |   ");run.font.size=Pt(9);run.font.color.rgb=RGBColor.from_string("475569")
    fld=OxmlElement("w:fldSimple");fld.set(qn("w:instr"),"PAGE")
    footer._p.append(fld)
    d.core_properties.title=title
    d.core_properties.subject="StratoTensor 0.1.0 development preview"
    d.core_properties.author="StratoTensor"
    d.core_properties.keywords="StratoTensor, EUPL-1.2, AI, Studio"
    d.save(out/f"StratoTensor-0.1.0-brochure.{lang}.docx")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo",type=Path);parser.add_argument("screenshots",type=Path);parser.add_argument("output",type=Path)
    a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    for lang in ["it","en"]: build(lang,a.repo,a.screenshots,a.output)

if __name__=="__main__":main()
