# StratoTensor manuals and brochures
Version 0.1.0 development draft — not an RC manual. The English and Italian editions are maintained together. Read the current [handoff](../HANDOFF.md) and [distribution instructions](../distribution.md) for precise implementation and CI status.

| Publication | English | Italiano |
|---|---|---|
| User manual | [User guide](en/user-guide.md) | [Manuale utente](it/user-guide.md) |
| Administrator manual | [Administration](en/admin-guide.md) | [Amministrazione](it/admin-guide.md) |
| Product brochure | [Brochure](en/brochure.md) | [Brochure](it/brochure.md) |

Editorial policy: approved Concept B logo, A4 portrait photographic cover, original or appropriately licensed imagery, reproducible screenshots from the actual application, clear labels for preview/planned functionality. No simulated metrics or mockups presented as screenshots. Generate PDF/HTML manuals and brochures plus editable Word brochures after the source and actual GUI are verified; these drafts are not final designed manuals. Update both languages and the relevant screenshots at each change, record the source commit and capture environment. No private data, secrets, or unqualified speedup claims in documentation.

## Screenshot automation
The Documentation preview workflow runs `bash tools/capture-studio.sh documentation-preview/screenshots` using Chromium/Chrome. It checks initialized navigation and captures Overview at desktop and narrow responsive viewport sizes; the CI artifact includes actual screenshots, browser version, source commit, context and bilingual drafts. This is the static preview, not a native mobile screenshot or real server telemetry. Additional interactive screens remain pending; illustrated PDF/HTML and Word brochures are rendered automatically. The capture workflow has run successfully.

The first real screenshot capture workflow [49871318807](https://github.com/desalvo/stratotensor/actions/runs/49871318807) completed successfully. The artifact records the commit and browser; screenshots have not yet been reviewed visually or incorporated into formatted manuals. Do not treat successful capture as full UI qualification.

The refreshed desktop and narrow captures in [49873365528](https://github.com/desalvo/stratotensor/actions/runs/49873365528) were visually reviewed: Overview is visible below the sticky header. Capture source: d6d5b5a89a7657f87186e8b8a65da96548d0510e. Use this evidence, not the earlier screenshots with the clipped title.

## Illustrated editions
Build A4 PDF and portable self-contained HTML from the source with `python3 tools/render-manuals.py documentation-preview/screenshots documentation-preview/publications` (ReportLab 4.4.10, DejaVu Sans fonts). The cover photograph-style illustration is adapted from the approved original StratoTensor concept artwork; it is not evidence of a real hardware installation. Each screenshot caption identifies the recorded source commit. The illustrated editions intentionally label preview/planned functionality; Editable two-page Word brochures are generated with `python3 tools/render-brochures-docx.py . documentation-preview/screenshots documentation-preview/publications` (python-docx 1.2.0) by the same documentation workflow. Word editions of the manuals are not required (user direction 2026-12-17); PowerPoint remains a future format.

## Read individual PDFs on GitHub

| Publication | English PDF | Italiano PDF |
|---|---|---|
| User manual | [User guide](pdf/StratoTensor-0.1.0-user-guide.en.pdf) | [Manuale utente](pdf/StratoTensor-0.1.0-user-guide.it.pdf) |
| Administrator manual | [Administration](pdf/StratoTensor-0.1.0-admin-guide.en.pdf) | [Amministrazione](pdf/StratoTensor-0.1.0-admin-guide.it.pdf) |
| Product brochure | [Brochure](pdf/StratoTensor-0.1.0-brochure.en.pdf) | [Brochure](pdf/StratoTensor-0.1.0-brochure.it.pdf) |

The documentation workflow generates and verifies the six PDFs from the exact
main source commit, stages them on a temporary docs-pdf branch, merges into
main without force, then deletes the temporary branch. The [PDF directory](pdf/README.md)
records the source commit and SHA-256 checksums. No ZIP or release download
is required. A newer main commit supersedes an older publication. The
workflow token's PDF-only merge does not trigger a new workflow cycle.

## Architecture and AI engineering

[Editorial source and regeneration procedure](architecture/README.md) · [English PDF](pdf/StratoTensor-0.1.0-architecture.en.pdf) · [Italian PDF](pdf/StratoTensor-0.1.0-architecture.it.pdf) · [HTML editions on GitHub Pages](https://desalvo.github.io/stratotensor/)
