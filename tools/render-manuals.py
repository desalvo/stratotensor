#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Build portrait A4 development publications from bilingual Markdown and actual CI captures."""
import argparse
import base64
import html
import re
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Table, SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Preformatted, KeepTogether,
)

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path('/usr/share/fonts/truetype/dejavu')
for name, filename in [('Body','DejaVuSans.ttf'),('Bold','DejaVuSans-Bold.ttf'),
                       ('Mono','DejaVuSansMono.ttf')]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold',italic='Body',boldItalic='Bold')
NAVY = colors.HexColor('#0b1930')
INK = colors.HexColor('#152742')
TEAL = colors.HexColor('#007c91')
MUTED = colors.HexColor('#52637b')
W,H=A4
TITLE = {
 'en': {'user-guide':'Studio user guide','admin-guide':'Administrator guide','brochure':'Product brochure'},
 'it': {'user-guide':'Manuale utente Studio','admin-guide':'Manuale amministratore','brochure':'Brochure di prodotto'}
}
def style(name,**kw):
    return ParagraphStyle(name,**kw)
BODY=style('body',fontName='Body',fontSize=10.4,leading=15,textColor=INK,spaceAfter=9)
HEADING=style('heading',fontName='Bold',fontSize=14,leading=19,textColor=TEAL,
              spaceBefore=11,spaceAfter=6,keepWithNext=True)
CODE=style('code',fontName='Mono',fontSize=8.1,leading=12,textColor=NAVY,
           backColor=colors.HexColor('#edf4f8'),borderPadding=6,spaceAfter=10)
CAP=style('caption',fontName='Body',fontSize=9,leading=13,textColor=MUTED,spaceBefore=7)
LARGE=style('large',fontName='Bold',keepWithNext=True,fontSize=22,leading=27,textColor=NAVY,spaceAfter=12)
def esc(s):
    return html.escape(s)
def inline(s, for_pdf=False):
    s=esc(s)
    def link(m):
        label,url=m.group(1),html.unescape(m.group(2))
        if url.startswith('../../'):
            url='https://github.com/desalvo/stratotensor/blob/main/docs/'+url[6:]
        return f'<link href="{esc(url)}" color="#007c91">{label}</link>' if for_pdf else f'<a href="{esc(url)}">{label}</a>'
    s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,s)
    s=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',s)
    s=re.sub(r'`([^`]+)`',r'<font name="Mono" size="9">\1</font>' if for_pdf else r'<code>\1</code>',s)
    return s
def blocks(s):
    out=[]; buf=[]; code=False
    def flush():
        if buf:
            out.append(('code' if code else 'p','\n'.join(buf) if code else ' '.join(buf)))
            buf.clear()
    for line in s.splitlines():
        if line.startswith('```'):
            flush();code=not code
        elif code:
            buf.append(line)
        elif line.startswith('## '):
            flush();out.append(('h',line[3:]))
        elif line.startswith('# ') or line.startswith('**0.1.0') or line.startswith('**Unified') or line.startswith('**Intelligenza'):
            flush()
        elif not line.strip():
            flush()
        else:
            buf.append(line)
    flush()
    if code: raise ValueError('unclosed code fence')
    return out
def picture(path,width,max_height):
    i=Image(str(path))
    factor=min(width/i.imageWidth,max_height/i.imageHeight)
    i.drawWidth=i.imageWidth*factor;i.drawHeight=i.imageHeight*factor
    i.hAlign='CENTER'
    return i
def image_uri(path):
    mime='image/jpeg' if path.suffix=='.jpg' else 'image/png'
    return f'data:{mime};base64,'+base64.b64encode(path.read_bytes()).decode('ascii')
class Publication(SimpleDocTemplate):
    """Check vertical use of the printable frame, including tables and images."""
    def afterPage(self):
        if self.page>1:
            frame=self.pageTemplate.frames[0]
            used=(frame._y2-frame._topPadding-frame._y)/frame._aH
            if used<0.55:
                raise ValueError(f"{self.title}, page {self.page}: only {used:.0%} of frame used")
        super().afterPage()

def render_pdf(out,lang,kind,content,cover,screens,commit):
    it=lang=='it'
    label=TITLE[lang][kind]
    edition='Edizione di sviluppo · Non RC' if it else 'Development edition · Not an RC'
    doc=Publication(str(out),pagesize=A4,leftMargin=19*mm,rightMargin=19*mm,
        topMargin=22*mm,bottomMargin=20*mm,title='StratoTensor '+label,author='StratoTensor project')
    def cover_page(c,d):
        c.saveState();c.setFillColor(NAVY);c.rect(0,0,W,H,fill=1,stroke=0)
        c.setFillColor(colors.HexColor('#39e5ef'));c.setFont('Bold',12)
        c.drawString(19*mm,H-26*mm,'AI COMPUTE STUDIO')
        c.setFillColor(colors.white);c.setFont('Bold',33);c.drawString(19*mm,H-44*mm,'StratoTensor')
        c.setFont('Body',19);c.drawString(19*mm,H-58*mm,label)
        c.drawImage(str(cover),19*mm,104*mm,width=W-38*mm,height=117*mm,preserveAspectRatio=True,anchor='c',mask='auto')
        c.setFillColor(colors.HexColor('#39e5ef'));c.rect(19*mm,85*mm,32*mm,1.4*mm,fill=1,stroke=0)
        c.setFillColor(colors.white);c.setFont('Bold',15);c.drawString(19*mm,72*mm,edition)
        c.setFont('Body',11);c.drawString(19*mm,60*mm,'0.1.0 · EUPL-1.2')
        c.setFillColor(colors.HexColor('#a9bdd8'));c.setFont('Body',9)
        c.drawString(19*mm,47*mm,'Illustrazione di copertina, non fotografia di un impianto reale' if it else 'Cover illustration, not a photograph of an actual deployment')
        c.drawString(19*mm,33*mm,'github.com/desalvo/stratotensor');c.restoreState()
    def inner(c,d):
        c.saveState();c.setStrokeColor(colors.HexColor('#dce5ef'));c.line(19*mm,H-15*mm,W-19*mm,H-15*mm)
        c.setFillColor(NAVY);c.setFont('Bold',9);c.drawString(19*mm,H-12*mm,'StratoTensor  /  '+label)
        c.setFillColor(MUTED);c.setFont('Body',8);c.drawString(19*mm,12*mm,edition)
        c.drawRightString(W-19*mm,12*mm,str(d.page));c.restoreState()
    story=[Spacer(1,1*mm),PageBreak(),Paragraph(label,LARGE)]
    body,heading,code=BODY,HEADING,CODE
    if kind=='user-guide':
        body=style('user-body',parent=BODY,leading=14.2,spaceAfter=7)
    if kind in ('admin-guide','brochure'):
        body=style('compact-body',parent=BODY,fontSize=10.1,leading=13.8,spaceAfter=7)
        heading=style('compact-heading',parent=HEADING,fontSize=13,leading=17,spaceBefore=8,spaceAfter=4)
        code=style('compact-code',parent=CODE,leading=10.5,spaceAfter=8)
    if kind=='brochure':
        body=style('brochure-body',parent=body,fontSize=9.9,leading=13,spaceAfter=6)
        heading=style('brochure-heading',parent=heading,fontSize=12.5,leading=15,spaceBefore=6)
    def login_images():
        if not (screens/"login-desktop.png").is_file():
            return
        cap=("Accesso a Studio su desktop e smartphone con SSO configurato." if it else
             "Studio sign-in on desktop and mobile with SSO configured.")
        max_h=(65 if kind=="admin-guide" else 82)*mm
        table=Table([[picture(screens/"login-desktop.png",124*mm,max_h),
                      picture(screens/"login-mobile.png",38*mm,max_h)]],
                    colWidths=[129*mm,43*mm],style=[("VALIGN",(0,0),(-1,-1),"MIDDLE")])
        story.append(KeepTogether([Spacer(1,3*mm),table,Paragraph(cap,CAP)]))
    def overview(name,max_h):
        caption=(("Vista desktop" if it else "Desktop view")+" 1440 × 1000" if name=="desktop" else
                 ("Vista stretta 540 × 1100, non app nativa" if it else "Narrow view 540 × 1100, not a native app"))
        story.append(KeepTogether([Paragraph(esc(caption),heading),
                  picture(screens/f'overview-{name}.png',172*mm,max_h*mm),
                  Paragraph(('Schermata reale di Studio statico, senza backend di inferenza. Commit ' if it else 'Actual static Studio screenshot, without an inference backend. Commit ')+esc(commit[:12])+'.',CAP)]))
    for tag,value in blocks(content):
        if tag=='h':
            if kind=='user-guide' and value.startswith('6. '):login_images()
            story.append(Paragraph(esc(value),heading))
        elif tag=='p':story.append(Paragraph(inline(value,True),body))
        else:story.append(Preformatted(value,code,maxLineLength=96))
    if kind=="admin-guide":login_images()
    # The figures are actual captures, independently of the cover artwork.
    if kind=='brochure':
        story.append(KeepTogether([Spacer(1,3*mm),picture(screens/'overview-desktop.png',172*mm,60*mm),
                  Paragraph(('Studio reale, sessione offline.' if it else 'Actual Studio, offline session.')+' '+esc(commit[:12]),CAP)]))
    elif kind=='admin-guide':
        # Keep both views on the same page at their original aspect ratios.
        story.append(PageBreak())
        overview("desktop",99)
        overview("narrow",113)
    else:
        overview("desktop",118)
        overview("narrow",94)
    doc.build(story,onFirstPage=cover_page,onLaterPages=inner)
def render_html(out,lang,kind,content,cover,screens,commit):
    label=TITLE[lang][kind];it=lang=='it'
    edition='Edizione di sviluppo · Non RC' if it else 'Development edition · Not an RC'
    parts=[]
    for tag,value in blocks(content):
        if tag=='h':parts.append(f'<h2>{esc(value)}</h2>')
        elif tag=='p':parts.append(f'<p>{inline(value)}</p>')
        else:parts.append(f'<pre><code>{esc(value)}</code></pre>')
    if kind!="brochure" and (screens/"login-desktop.png").is_file():
        for n in ("desktop","mobile"):
            src=image_uri(screens/("login-"+n+".png"))
            cap=("Accesso a Studio" if it else "Studio sign-in")+" · "+n
            cls="narrow" if n=="mobile" else "desktop"
            parts.append(f'<figure><img class="{cls}" src="{src}" alt="{cap}"><figcaption>{cap}</figcaption></figure>')
    for n in (['desktop'] if kind=='brochure' else ['desktop','narrow']):
        cap=('Schermata reale di Studio statico; nessun backend di inferenza.' if it else 'Actual static Studio screenshot; no inference backend.')
        parts.append(f'<figure><img class="shot {n}" src="{image_uri(screens/f"overview-{n}.png")}" alt="Studio Overview {n}"><figcaption>{cap} Commit {esc(commit[:12])}.</figcaption></figure>')
    css='''body{margin:0;color:#152742;font:16px/1.65 system-ui,sans-serif;background:#f3f6fa}main{max-width:920px;margin:auto;background:white;padding:clamp(20px,5vw,60px)}header{color:white;background:#0b1930;padding:40px 30px 28px;border-bottom:5px solid #39e5ef}header h1{font-size:clamp(30px,5vw,48px);margin:0}header img{width:100%;display:block;margin:18px 0}header p{margin:4px 0}h2{color:#007c91;margin-top:1.55em}pre{overflow:auto;background:#edf4f8;padding:14px}a{color:#007c91}figure{margin:35px 0}figure img{width:100%;height:auto;display:block}figure img.narrow{max-width:400px;margin:auto}figcaption{font-size:0.88em;color:#52637b;margin-top:8px}footer{border-top:1px solid #dce5ef;margin-top:2em;padding-top:1em;font-size:.85em}'''
    out.write_text(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>StratoTensor {esc(label)}</title><style>{css}</style></head><body><main><header><p>AI COMPUTE STUDIO</p><h1>StratoTensor</h1><p>{esc(label)}</p><img src="{image_uri(cover)}" alt="Concept illustration of an AI laboratory"><p>{edition} | 0.1.0 | EUPL-1.2</p></header>{"".join(parts)}<footer><a href="https://github.com/desalvo/stratotensor">GitHub project</a></footer></main></body></html>',encoding='utf-8')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('screenshots',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    commit=(args.screenshots/'COMMIT').read_text().strip()
    if not re.fullmatch('[0-9a-f]{40}',commit):raise ValueError('invalid screenshot commit')
    cover=ROOT/'docs/manuals/assets/cover-lab.jpg'
    for lang in ('it','en'):
        for kind in ('user-guide','admin-guide','brochure'):
            content=(ROOT/f'docs/manuals/{lang}/{kind}.md').read_text()
            stem=args.output/f'StratoTensor-0.1.0-{kind}.{lang}'
            render_pdf(Path(str(stem)+'.pdf'),lang,kind,content,cover,args.screenshots,commit)
            render_html(Path(str(stem)+'.html'),lang,kind,content,cover,args.screenshots,commit)
    (args.output/'SCREENSHOT-COMMIT').write_text(commit+'\n')
if __name__=='__main__':main()
