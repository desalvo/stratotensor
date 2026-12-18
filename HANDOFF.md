# stratotensor — portable handoff

**UAHP v1.0 • 2026-12-18**

Repository: [desalvo/stratotensor](https://github.com/desalvo/stratotensor)  
Authorized development branch: `main`  
Baseline source commit: [`d6710c318a1e9a557cf12edbc3c9877fcc39c0d6`](https://github.com/desalvo/stratotensor/commit/d6710c318a1e9a557cf12edbc3c9877fcc39c0d6).

[Studio and Linux server trial](packaging/trial/README.md) · [Istruzioni in italiano](packaging/trial/LEGGIMI.md). Local synthetic integration passed. Hosted kit checks pending. The [early.40 measurements](.handoff/early.40.md) predate this package. Physical GPU, LXC lifecycle and RC acceptance remain open.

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
