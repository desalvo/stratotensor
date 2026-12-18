# stratotensor — portable handoff

**UAHP v1.0 • 2026-12-18**

Repository: [desalvo/stratotensor](https://github.com/desalvo/stratotensor)  
Authorized development branch: `main`  
Baseline source commit: [`e25e82225b888b03454df07e69c46b28182ccc09`](https://github.com/desalvo/stratotensor/commit/e25e82225b888b03454df07e69c46b28182ccc09).

[Studio and Linux server trial](packaging/trial/README.md) · [Istruzioni in italiano](packaging/trial/LEGGIMI.md). Initial Linux x86_64, ARM64 and Rocky tests passed. macOS citation failure under investigation. Revised CI pending. Hardware shows the selected decoder and DRM counters. External process monitoring is separate from NPU dispatch. The [early.40 measurements](.handoff/early.40.md) predate this package. Physical GPU, LXC lifecycle and RC acceptance remain open.

Progress remains an estimated 83% of the expanded implementation scope. It does not measure gates passed.

## Authoritative detailed project records
- [docs/HANDOFF.md](docs/HANDOFF.md)
- [docs/ROADMAP.md](docs/ROADMAP.md)
- [docs/rc-criteria.md](docs/rc-criteria.md)

## Next steps / Prossimi passi
- **ST-04:** Verify extracted Studio kits and Rocky Linux. Test gfx1151 inside LXC separately.
- **ST-01:** Completed early.40 paired, panel and grouped CPU measurements.
- **ST-03:** Test longer prompts and output validity, then reduce remaining VNNI prefill cost.
- **ST-02:** Qualify larger models, gfx1151 physical GPU, energy and remaining RC gates.

## Continuing work / Riprendere
Follow [AGENTS.md](AGENTS.md), [protocol](.handoff/PROTOCOL.md), [structured state](.handoff/state.json), [tasks](.handoff/tasks.json), [history](.handoff/history.jsonl) and [resume prompts](AI_RESUME_PROMPTS.md). Always inspect current GitHub branch, commit differences and exact-commit CI before edits. In ChatGPT, refresh `StratoTensor-HANDOFF-GitHub.md` from GitHub after verification; never treat it as the source of truth. If another model cannot access ChatGPT Library, defer this refresh and report it.
