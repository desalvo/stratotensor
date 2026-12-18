# stratotensor — portable handoff

**UAHP v1.0 • 2026-12-18**

Repository: [desalvo/stratotensor](https://github.com/desalvo/stratotensor)  
Authorized development branch: `main`  
Baseline source commit: [`55bbc4fd163c64f3be9083dcb2bff07e6067dd16`](https://github.com/desalvo/stratotensor/commit/55bbc4fd163c64f3be9083dcb2bff07e6067dd16).

Early.40 CPU comparison complete on the baseline above. See [measurements and limitations](.handoff/early.40.md). The 192-ID first-token time improved by 18.46% on the paired Xeon host. llama.cpp remained faster on that input. No RC, release or deployment.

Misure CPU completate. Restano aperte la qualità delle risposte, la prova con modelli addestrati più grandi e la qualifica su GPU fisica.

Progress remains an estimated 83% of the expanded implementation scope. It does not measure gates passed.

## Authoritative detailed project records
- [docs/HANDOFF.md](docs/HANDOFF.md)
- [docs/ROADMAP.md](docs/ROADMAP.md)
- [docs/rc-criteria.md](docs/rc-criteria.md)

## Next steps / Prossimi passi
- **ST-01:** Completed early.40 paired, panel and grouped CPU measurements.
- **ST-03:** Test longer prompts and output validity, then reduce remaining VNNI prefill cost.
- **ST-02:** Qualify larger models, gfx1151 physical GPU, energy and remaining RC gates.

## Continuing work / Riprendere
Follow [AGENTS.md](AGENTS.md), [protocol](.handoff/PROTOCOL.md), [structured state](.handoff/state.json), [tasks](.handoff/tasks.json), [history](.handoff/history.jsonl) and [resume prompts](AI_RESUME_PROMPTS.md). Always inspect current GitHub branch, commit differences and exact-commit CI before edits. In ChatGPT, refresh `StratoTensor-HANDOFF-GitHub.md` from GitHub after verification; never treat it as the source of truth. If another model cannot access ChatGPT Library, defer this refresh and report it.
