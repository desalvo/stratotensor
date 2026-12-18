# Living architecture handbook

Both languages share chapter IDs, equations and references in chapters.json. Update both texts when behavior changes. Generate with `python3 tools/render-architecture.py OUTPUT` (reportlab, matplotlib, Pillow, DejaVu fonts). The generator inventories referenced source files, plots measured data from the versioned handoff tables and creates standalone HTML and PDF with the official cover. Optional --screenshots must identify the same source commit. A source change regenerates the source inventory; prose requires editorial review. The documentation workflow publishes the books alongside the manuals. This is a development edition, not RC validation.

## Evidence reuse / Riuso delle misure

Documentation builds must only read archived results. Never repeat a measurement for an unchanged component. If its implementation changes, identify the affected measurement and preserve the original revision, hardware and inputs alongside any new evidence. Layout and screenshot changes are not benchmark triggers.

La generazione dei manuali legge soltanto dati archiviati. Non ripetere una misura se il componente misurato è invariato. Se cambia, identifica la misura interessata e conserva revisione, hardware e input originali accanto ai nuovi dati. Modifiche all’impaginazione e alle schermate non richiedono benchmark.
