#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Static bilingual index for the checked documentation artifact."""
import json, sys, html
from pathlib import Path
p=Path(sys.argv[1]);sha=json.loads((p/"ARCHITECTURE-SOURCES.json").read_text())["commit"]
names={"architecture":("Architettura e ingegneria AI","Architecture & AI Engineering"),"user-guide":("Manuale utente","User guide"),"admin-guide":("Manuale amministratore","Administrator guide"),"brochure":("Brochure","Product brochure")}
cards=[]
for kind,(it,en) in names.items():
    links=[]
    for lang in ("it","en"):
        for ext in ("pdf","html"):
            f=f"StratoTensor-0.1.0-{kind}.{lang}.{ext}"
            if not (p/f).is_file():raise ValueError(f)
            links.append(f'<a href="{f}">{lang.upper()} {ext.upper()}</a>')
    cards.append(f"<article><h2>{it}</h2><p>{en}</p><div>{' '.join(links)}</div></article>")
(p/"index.html").write_text(f'''<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>StratoTensor documentation</title><style>body{{margin:0;background:#f3f6fa;color:#152742;font:16px/1.6 system-ui}}main{{max-width:900px;margin:auto;padding:32px}}header{{background:#0b1930;color:white;padding:28px;border-bottom:5px solid #39e5ef}}article{{background:white;padding:20px;margin-top:12px;border:1px solid #dce5ef}}a{{color:#007c91;margin-right:18px}}code{{overflow-wrap:anywhere}}</style></head><body><main><header><p>AI COMPUTE STUDIO</p><h1>StratoTensor</h1><p>Documentazione · Documentation · Development preview</p></header>{''.join(cards)}<p>Commit <code>{html.escape(sha)}</code> · <a href="ARCHITECTURE-SOURCES.json">Source inventory</a> · <a href="https://github.com/desalvo/stratotensor">GitHub</a></p></main></body></html>''')
