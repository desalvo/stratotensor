# StratoTensor manuals and brochures
Version 0.1.0 development draft — not an RC manual. The English and Italian editions are maintained together. Read the current [handoff](../HANDOFF.md) and [distribution instructions](../distribution.md) for precise implementation and CI status.

| Publication | English | Italiano |
|---|---|---|
| User manual | [User guide](en/user-guide.md) | [Manuale utente](it/user-guide.md) |
| Administrator manual | [Administration](en/admin-guide.md) | [Amministrazione](it/admin-guide.md) |
| Product brochure | [Brochure](en/brochure.md) | [Brochure](it/brochure.md) |

Editorial policy: approved Concept B logo, A4 portrait photographic cover, original or appropriately licensed imagery, reproducible screenshots from the actual application, clear labels for preview/planned functionality. No simulated metrics or mockups presented as screenshots. Generate PDF/HTML and editable office editions after the source and actual GUI are verified; these drafts are not final designed manuals. Update both languages and the relevant screenshots at each change, record the source commit and capture environment. No private data, secrets, or unqualified speedup claims in documentation.

## Screenshot automation
The Documentation preview workflow runs `bash tools/capture-studio.sh documentation-preview/screenshots` using Chromium/Chrome. It checks initialized navigation and captures Overview at desktop and narrow responsive viewport sizes; the CI artifact includes actual screenshots, browser version, source commit, context and bilingual drafts. This is the static preview, not a native mobile screenshot or real server telemetry. Additional interactive screens, cover integration and PDF/Office/HTML rendering remain pending. The initial workflow is not yet qualified.

The first real screenshot capture workflow [49871318807](https://github.com/desalvo/stratotensor/actions/runs/49871318807) completed successfully. The artifact records the commit and browser; screenshots have not yet been reviewed visually or incorporated into formatted manuals. Do not treat successful capture as full UI qualification.
