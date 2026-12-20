#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Render both architecture volumes from the shared editorial source and measured evidence."""
import argparse, hashlib, importlib.util, json, re, subprocess, tempfile
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, PageBreak, Table, TableStyle, KeepTogether
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"docs/manuals/architecture"
spec=importlib.util.spec_from_file_location("manuals",ROOT/"tools/render-manuals.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
COVER=ROOT/"docs/manuals/assets/cover-lab.jpg"
COLORS=["#007c91","#42648a","#d99048"]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,"axes.spines.right":False})
DIAGRAMS={
 "transformer":("Token IDs|Embedding|RMSNorm + causal attention|Residual + SwiGLU|Vocabulary logits|Next token","ID token|Embedding|RMSNorm + attenzione causale|Residuo + SwiGLU|Logit vocabolario|Token successivo"),
 "architecture":("Studio / CLI|Node control API|Authorization / storage|Rust tokenizer + GGUF|C++ resident decoder","Studio / CLI|API di controllo Node|Autorizzazione / archivio|Tokenizer Rust + GGUF|Decoder residente C++"),
 "hardware":("Device inventory|Capability probe|CPU reference / HIP candidate|NPU monitoring","Inventario device|Probe capacità|Riferimento CPU / candidato HIP|Monitor NPU"),
 "decode":("Prompt IDs|Prefill / KV prefix|Candidate continuation|Verify logits / rollback|Commit tokens / EOS","ID prompt|Prefill / prefisso KV|Continuazione candidata|Verifica logit / rollback|Conferma token / EOS"),
 "quant":("Original packed weights|Compiled panels|Activation digits h, l|Integer dot products|Recombine / output","Pesi packed originali|Pannelli compilati|Cifre attivazioni h, l|Prodotti scalari interi|Ricombinazione / uscita"),
 "rag":("Authorized active sources|Integrity / chunks|Lexical + vector ranking|Reviewed excerpts|Local model / citations","Fonti attive autorizzate|Integrità / chunk|Ranking lessicale + vettoriale|Estratti esaminati|Modello locale / citazioni"),
 "mcp":("Authenticated host / client|Initialize / discover|Validate tool request|Bounded server operation|Observation / error","Host / client autenticato|Initialize / discovery|Valida richiesta|Operazione server limitata|Osservazione / errore"),
 "media":("Input signal|Modality encoder|Latent conditioning|Media model / decoder|Validated output","Segnale ingresso|Encoder modalità|Condizionamento latente|Modello media / decoder|Uscita validata"),
 "cluster":("Gateway / desired state|Admission and locality|Compatible worker|Compute + checkpoint|Result / committed state","Gateway / stato desiderato|Ammissione e località|Worker compatibile|Calcolo + checkpoint|Risultato / stato confermato"),
 "security":("Session identity|Authorization + limits|Private store / model|Audit + encrypted backup|Restore under new sessions","Identità sessione|Autorizzazione + limiti|Archivio privato / modello|Audit + backup cifrato|Restore con nuove sessioni"),
 "deployment":("Verified packages + model|Device / memory checks|Loopback service|SSH / trusted gateway|Studio or CLI","Pacchetti e modello verificati|Controlli device / memoria|Servizio loopback|SSH / gateway fidato|Studio o CLI"),
 "updates":("Reviewed source|Tests / measurements|Bilingual chapter data|Render + validate|Versioned PDF / HTML","Sorgente revisionato|Test / misure|Capitoli bilingui|Genera e valida|PDF / HTML versionati")
}
def rows(path):
    out=[]
    for line in (ROOT/path).read_text().splitlines():
        if line.startswith("|"):
            cells=[c.strip() for c in line.strip("|").split("|")]
            if not all(re.fullmatch(r"[:\- ]+",c) for c in cells):out.append(cells)
    return out
def num(s):return float(s.replace("%","").replace(",",""))
def save(fig,path):
    fig.savefig(path,dpi=160,bbox_inches="tight",pad_inches=.14);plt.close(fig);return path
def figure(kind,it,path):
    if kind in DIAGRAMS:
        labels=DIAGRAMS[kind][it].split("|")
        f,ax=plt.subplots(figsize=(7,3.8));ax.set(xlim=(0,10),ylim=(0,len(labels)));ax.axis("off")
        for i,label in enumerate(labels):
            y=len(labels)-i-.48
            ax.add_patch(FancyBboxPatch((1.2,y-.30),7.6,.6,boxstyle="round,pad=0.04",facecolor="#edf4f8",edgecolor="#007c91"))
            ax.text(5,y,label,ha="center",va="center",color="#152742",fontsize=11)
            if i<len(labels)-1:ax.annotate("",xy=(5,y-.64),xytext=(5,y-.34),arrowprops={"arrowstyle":"->","color":"#52637b"})
    elif kind=="moe":
        f,ax=plt.subplots(figsize=(7,3.3))
        labels=["E1","E2","E3","E4"]
        y=[3,2,1,0]
        ax.barh([i+.17 for i in y],[.5,.3,.15,.05],.31,color=COLORS[1],label="Router")
        ax.barh([i-.17 for i in y],[.625,.375,0,0],.31,color=COLORS[0],label="Top 2")
        for group in ax.containers:
            ax.bar_label(group,labels=[f"{v*100:g}%" if v else "–" for v in group.datavalues],padding=4)
        ax.set_yticks(y,labels)
        ax.set_xlim(0,.84)
        ax.set_xlabel("Peso per il token corrente" if it else "Weight for this token")
        ax.legend(loc="lower right",frameon=False)
    elif kind=="training":
        r=rows(".handoff/cpu-training.md")[1:5];f,ax=plt.subplots(figsize=(7,3.2))
        x=list(range(len(r)));ax.bar([v-.16 for v in x],[num(v[3]) for v in r],.32,label="Iniziale" if it else "Initial",color=COLORS[1])
        ax.bar([v+.16 for v in x],[num(v[4]) for v in r],.32,label="Finale" if it else "Final",color=COLORS[0])
        ax.set_xticks(x,[v[0] for v in r]);ax.set_ylabel("Perdita/token" if it else "Loss/token");ax.legend(frameon=False)
    elif kind=="memory":
        r=rows(".handoff/personalization.md")[1:5];f,ax=plt.subplots(figsize=(7,3.2))
        for v in r:ax.plot([0,1],[num(v[2]),num(v[3])],marker="o",label=v[0])
        ax.set_xticks([0,1],["Spenta" if it else "Off","Attiva" if it else "On"]);ax.set_ylabel("HTTP (ms)");ax.legend(frameon=False,ncol=2)
    elif kind=="benchmarks":
        r=rows(".handoff/early.40.md")[1:6];f,axs=plt.subplots(1,2,figsize=(8,3.2),gridspec_kw={"width_ratios":[1,1.8]})
        versions=["early.39","early.40","llama.cpp"];axs[0].bar(versions,[num(s) for s in r[0][1:4]],color=COLORS);axs[0].set_ylabel("tok/s");axs[0].tick_params(axis="x",rotation=25)
        for j in range(3):axs[1].bar([i+(j-1)*.25 for i in range(4)],[num(v[j+1]) for v in r[1:]],.24,color=COLORS[j],label=versions[j])
        axs[1].set_xticks(range(4),["TTFT","Doc","Nested","Disjoint"],rotation=15);axs[1].set_ylabel("ms");axs[1].legend(frameon=False,fontsize=8);f.tight_layout()
    elif kind=="portable":
        r=rows(".handoff/portable.md")[1:4];f,ax=plt.subplots(figsize=(7,3.2));x=list(range(len(r)))
        ax.bar([v-.17 for v in x],[num(v[2]) for v in r],.34,color=COLORS[1],label="5b03ef6");ax.bar([v+.17 for v in x],[num(v[3]) for v in r],.34,color=COLORS[0],label="dd325b1")
        ax.set_xticks(x,[v[0] for v in r]);ax.set_ylabel("ms");ax.legend(frameon=False)
    else:raise ValueError(kind)
    return save(f,path)
def equation(eq,path):
    f=plt.figure(figsize=(7.6,.62));f.text(.5,.5,"$"+eq+"$",ha="center",va="center",fontsize=14,color="#152742")
    return save(f,path)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def render(out,work,chapters,lang,sha,screens):
    it=lang=="it";title="Architettura e ingegneria AI" if it else "Architecture & AI Engineering";edition="Edizione di sviluppo · Non RC" if it else "Development edition · Not an RC"
    width=172*mm;W,H=A4;stem=f"StratoTensor-0.1.0-architecture.{lang}"
    story=[Spacer(1,1),PageBreak(),Paragraph("Indice" if it else "Contents",m.LARGE)];nav=[];body=[]
    for c in chapters:
        name=c[lang][0]+" — "+c[lang][1];story.append(Paragraph(m.esc(name),m.BODY));nav.append(f'<li><a href="#{c["id"]}">{m.esc(name)}</a></li>')
    body.append(f"<nav><ol>{''.join(nav)}</ol></nav>")
    def para(s,sty=m.BODY):story.append(Paragraph(m.esc(s),sty))
    def add_fig(pic,caption,maxh=91):
        story.append(KeepTogether([m.picture(pic,width,maxh*mm),Paragraph(m.esc(caption),m.CAP),Spacer(1,2*mm)]))
        body.append(f'<figure><img src="{m.image_uri(pic)}" alt="{m.esc(caption)}"><figcaption>{m.esc(caption)}</figcaption></figure>')
    part=m.style("part",parent=m.CAP,spaceBefore=15,spaceAfter=4,keepWithNext=True)
    for c in chapters:
        section,heading,*rest=c[lang];para(section,part);para(heading,m.LARGE)
        body.append(f'<section id="{c["id"]}"><p class="part">{m.esc(section)}</p><h2>{m.esc(heading)}</h2>')
        para(rest[0]);body.append(f"<p>{m.esc(rest[0])}</p>")
        for h,p in zip(rest[1::2],rest[2::2]):
            para(h,m.HEADING);para(p);body.append(f"<h3>{m.esc(h)}</h3><p>{m.esc(p)}</p>")
        for i,eq in enumerate(c.get("eq",[])):
            pic=equation(eq,work/f'{c["id"]}-{i}.png')
            story.append(KeepTogether([m.picture(pic,width,15*mm),Spacer(1,2*mm)]))
            body.append(f'<figure><img src="{m.image_uri(pic)}" alt="{m.esc(eq)}"></figure>')
        kind=c.get("fig")
        if kind:
            cap=("Schema concettuale del percorso descritto." if it else "Conceptual diagram of the described path.") if kind in DIAGRAMS else {"moe":("Esempio numerico. Solo E1 ed E2 vengono eseguiti." if it else "Worked example. Only E1 and E2 run."),"training":"Held-out loss / perdita di validazione · .handoff/cpu-training.md","memory":"Paired HTTP latency / latenza HTTP · .handoff/personalization.md","benchmarks":"Xeon, 2 threads · .handoff/early.40.md"}[kind]
            add_fig(figure(kind,it,work/f'{c["id"]}-{lang}.png'),cap)
        if c["id"]=="benchmark":
            add_fig(figure("portable",it,work/f"portable-{lang}.png"),"ARM64 · .handoff/portable.md")
            for path in (".handoff/early.40.md",".handoff/portable.md",".handoff/cpu-training.md",".handoff/personalization.md"):
                data=rows(path);para(path,m.HEADING)
                cs=m.style("cell",parent=m.BODY,fontSize=8,leading=10,spaceAfter=0)
                table=Table([[Paragraph(m.esc(v),cs) for v in r] for r in data],colWidths=[width/len(data[0])]*len(data[0]),repeatRows=1)
                table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dceaf1")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f5f8fa")]),("VALIGN",(0,0),(-1,-1),"TOP")]))
                story.extend([table,Spacer(1,3*mm)])
                body.append(f"<h3>{path}</h3><table>"+"".join("<tr>"+"".join(f"<td>{m.esc(v)}</td>" for v in r)+"</tr>" for r in data)+"</table>")
        if c["id"]=="architecture":
            add_fig(COVER,"Illustrazione fotografica ufficiale del laboratorio AI." if it else "Official photographic-style AI lab illustration.")
            if screens:add_fig(screens/"overview-desktop.png","Studio reale, cattura statica senza backend." if it else "Actual static Studio capture without inference backend.")
        if c["id"]=="security" and screens:add_fig(screens/"login-desktop.png","Studio, accesso / sign-in · SSO synthetic configuration")
        label="Riferimenti al sorgente" if it else "Source references";para(label,m.HEADING);body.append(f"<h3>{label}</h3><ul>")
        for ref in c["refs"]:
            h=digest(ROOT/ref)[:12];url=f"https://github.com/desalvo/stratotensor/blob/{sha}/{ref}"
            story.append(Paragraph(f'<link href="{m.esc(url)}" color="#007c91">{m.esc(ref)}</link> · {h}',m.CAP));body.append(f'<li><a href="{url}">{m.esc(ref)}</a> · {h}</li>')
        body.append("</ul></section>")
    gl="Glossario tecnico" if it else "Technical glossary"
    para(gl,m.LARGE);body.append(f"<h2>{gl}</h2><dl>")
    glossary=[
        ("AI","Artificial Intelligence","Intelligenza artificiale"),
        ("MoE","Mixture of Experts","Miscela di esperti"),
        ("FFN","Feed-forward network","Rete a propagazione in avanti"),
        ("LLM","Large Language Model","Modello linguistico di grandi dimensioni"),
        ("RAG","Retrieval-Augmented Generation","Generazione aumentata dal recupero di fonti"),
        ("MCP","Model Context Protocol","Protocollo per strumenti e contesto"),
        ("LoRA","Low-Rank Adaptation","Adattamento a rango ridotto"),
        ("QLoRA","Quantized Low-Rank Adaptation","Adattamento a rango ridotto con base quantizzata"),
        ("BPE","Byte Pair Encoding","Codifica a fusioni di coppie di byte/simboli"),
        ("KV","Key and Value cache","Cache di chiavi e valori di attenzione"),
        ("GQA","Grouped Query Attention","Attenzione con gruppi di query"),
        ("RoPE","Rotary Positional Embedding","Embedding posizionale rotatorio"),
        ("RMSNorm","Root Mean Square Normalization","Normalizzazione tramite media quadratica"),
        ("MLP","Multilayer Perceptron","Percettrone multistrato"),
        ("EOS","End of Sequence","Fine della sequenza"),
        ("TTFT","Time to First Token","Tempo al primo token"),
        ("TPOT","Time per Output Token","Tempo per token in uscita"),
        ("CPU","Central Processing Unit","Unità di elaborazione centrale"),
        ("GPU","Graphics Processing Unit","Unità di elaborazione grafica"),
        ("NPU","Neural Processing Unit","Unità di elaborazione neurale"),
        ("SIMD","Single Instruction Multiple Data","Istruzione singola su più dati"),
        ("UMA","Unified Memory Architecture","Architettura di memoria unificata"),
        ("GGUF","GGML Universal File","Formato file GGML"),
        ("FTS5","SQLite Full-Text Search 5","Ricerca full-text SQLite v5"),
        ("RRF","Reciprocal Rank Fusion","Fusione dei ranghi reciproci"),
        ("MFA","Multi-Factor Authentication","Autenticazione multifattore"),
        ("SSO","Single Sign-On","Accesso unico"),
        ("ABI","Application Binary Interface","Interfaccia binaria applicativa"),
        ("API","Application Programming Interface","Interfaccia di programmazione"),
        ("OCI","Open Container Initiative","Specifiche container aperte"),
        ("LXC","Linux Containers","Container Linux"),
        ("RTT","Round Trip Time","Tempo di andata e ritorno"),
        ("SBOM","Software Bill of Materials","Inventario componenti software"),
        ("RC","Release Candidate","Candidata al rilascio"),
    ]
    for abbr,en,italian in glossary:
        meaning=italian if it else en
        story.append(Paragraph(f"<b>{abbr}</b> · {m.esc(meaning)}"+(f" ({m.esc(en)})" if it else ""),m.BODY))
        body.append(f"<dt><b>{abbr}</b></dt><dd>{m.esc(meaning)}</dd>")
    body.append("</dl>")
    reference=m.style("reference",parent=m.BODY,spaceAfter=5)
    label="Bibliografia e risorse" if it else "Bibliography and resources";para(label,m.LARGE);body.append(f"<h2>{label}</h2><ol>")
    entries=[]
    for name,url in json.loads((BASE/"bibliography.json").read_text()):
        entries.append(Paragraph(f'<link href="{m.esc(url)}" color="#007c91">{m.esc(name)}</link><br/>{m.esc(url)}',reference));body.append(f'<li><a href="{m.esc(url)}">{m.esc(name)}</a></li>')
    # Keep a readable final block together when the bibliography spans two pages.
    story.extend(entries[:-12])
    story.append(KeepTogether(entries[-12:]))
    body.append("</ol>")
    def cover(c,d):
        c.setFillColor(m.NAVY);c.rect(0,0,W,H,fill=1,stroke=0);c.setFillColor(colors.HexColor("#39e5ef"));c.setFont("Bold",12);c.drawString(19*mm,H-26*mm,"AI COMPUTE STUDIO")
        c.setFillColor(colors.white);c.setFont("Bold",33);c.drawString(19*mm,H-44*mm,"StratoTensor");c.setFont("Body",19);c.drawString(19*mm,H-58*mm,title)
        c.drawImage(str(COVER),19*mm,104*mm,width=W-38*mm,height=117*mm,preserveAspectRatio=True,anchor="c",mask="auto");c.setFillColor(colors.HexColor("#39e5ef"));c.rect(19*mm,85*mm,32*mm,1.4*mm,fill=1,stroke=0)
        c.setFillColor(colors.white);c.setFont("Bold",15);c.drawString(19*mm,72*mm,edition);c.setFont("Body",11);c.drawString(19*mm,60*mm,"0.1.0 · EUPL-1.2")
        c.setFillColor(colors.HexColor("#a9bdd8"));c.setFont("Body",9);c.drawString(19*mm,47*mm,sha[:12]);c.drawString(19*mm,33*mm,"github.com/desalvo/stratotensor")
    def inner(c,d):
        c.setStrokeColor(colors.HexColor("#dce5ef"));c.line(19*mm,H-15*mm,W-19*mm,H-15*mm);c.setFillColor(m.NAVY);c.setFont("Bold",9);c.drawString(19*mm,H-12*mm,"StratoTensor / "+title)
        c.setFillColor(m.MUTED);c.setFont("Body",8);c.drawString(19*mm,12*mm,sha[:12]+" · "+edition);c.drawRightString(W-19*mm,12*mm,str(d.page))
    doc=m.Publication(str(out/(stem+".pdf")),pagesize=A4,leftMargin=19*mm,rightMargin=19*mm,topMargin=22*mm,bottomMargin=20*mm,title="StratoTensor "+title,author="StratoTensor project")
    doc.build(story,onFirstPage=cover,onLaterPages=inner)
    css="body{margin:0;font:17px/1.65 system-ui;color:#152742;background:#f3f6fa}main{max-width:980px;margin:auto;background:white;padding:clamp(16px,5vw,56px)}header{background:#0b1930;color:white;padding:24px}header img{width:100%;margin:16px 0}h2,h3,a{color:#007c91}section{border-top:1px solid #dce5ef;margin:48px 0;padding-top:12px}.part,figcaption{font-size:.86em;color:#52637b}figure{margin:22px 0}figure img{max-width:100%;height:auto}table{border-collapse:collapse;font-size:.84em;width:100%;overflow-wrap:anywhere}td{border-bottom:1px solid #dce5ef;padding:7px}tr:first-child{background:#edf4f8;font-weight:bold}nav{background:#f3f6fa;padding:12px}"
    (out/(stem+".html")).write_text(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>StratoTensor {m.esc(title)}</title><style>{css}</style></head><body><main><header><p>AI COMPUTE STUDIO</p><h1>StratoTensor</h1><h2 style="color:white">{m.esc(title)}</h2><img src="{m.image_uri(COVER)}" alt="AI lab concept"><p>{edition} · 0.1.0 · EUPL-1.2 · {sha}</p></header>{"".join(body)}</main></body></html>',encoding="utf-8")
def main():
    parser=argparse.ArgumentParser();parser.add_argument("output",type=Path);parser.add_argument("--screenshots",type=Path);args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    if args.screenshots and (args.screenshots/"COMMIT").read_text().strip()!=sha:raise ValueError("screenshot revision mismatch")
    chapters=json.loads((BASE/"chapters.json").read_text());assert len({c["id"] for c in chapters})==len(chapters)
    for c in chapters:
        assert len(c["en"])==len(c["it"]) and len(c["en"])>=7 and len(c["en"])%2==1
        assert all((ROOT/p).is_file() and (ROOT/p).resolve().is_relative_to(ROOT) for p in c["refs"])
    with tempfile.TemporaryDirectory() as work:
        for lang in ("it","en"):render(args.output,Path(work),chapters,lang,sha,args.screenshots)
    paths={p for c in chapters for p in c["refs"]}
    tracked=subprocess.check_output(["git","ls-files","-z","src","include","rust","tools","apps","packaging","benchmarks","docs/manuals/architecture"],cwd=ROOT).decode().split("\0")
    paths.update(p for p in tracked if p and (ROOT/p).is_file())
    inventory={p:digest(ROOT/p) for p in sorted(paths)}
    previous=ROOT/"docs/manuals/pdf/ARCHITECTURE-SOURCES.json"
    old=json.loads(previous.read_text())["files"] if previous.exists() else {}
    changed=sorted(p for p in old.keys()|inventory.keys() if old.get(p)!=inventory.get(p))
    review={c["id"]:[p for p in c["refs"] if p in changed] for c in chapters}
    (args.output/"ARCHITECTURE-SOURCES.json").write_text(json.dumps({"commit":sha,"chapters":len(chapters),"files":inventory,"changed_since_previous_publication":changed,"chapter_review":review},indent=2)+"\n")
    print("Bilingual architecture handbook:",sha,len(chapters),"chapters",len(inventory),"source files")
if __name__=="__main__":main()
