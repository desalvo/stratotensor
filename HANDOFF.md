# stratotensor — portable handoff

**UAHP v1.0 • 2026-12-18**

Repository: [desalvo/stratotensor](https://github.com/desalvo/stratotensor)  
Authorized development branch: `main`  
Baseline source commit: [`f69c6c3005ba26225392318f3cc0c9eff7ca5fa3`](https://github.com/desalvo/stratotensor/commit/f69c6c3005ba26225392318f3cc0c9eff7ca5fa3).

[Studio and Linux server trial](packaging/trial/README.md) · [Istruzioni in italiano](packaging/trial/LEGGIMI.md). [Linux and Rocky evidence](.handoff/lxc-trial.md) verified on b3182a8. [Linux Auto verification](.handoff/auto.md) passed for x86_64, ARM64 and Rocky 10.3 at 7289d3b. The [f69c6c3 trial](https://github.com/desalvo/stratotensor/actions/runs/50304181124) failed while applying macOS VM limits. This checkpoint revises the limiter and adds a three-input parity panel and a Linux user service restart check. Verify the new portable run. Linux GPU candidates require physical validation. NPU monitoring only. No RC designation.

Progress remains an estimated 83% of the expanded implementation scope. It does not measure gates passed.

## Authoritative detailed project records
- [docs/HANDOFF.md](docs/HANDOFF.md)
- [docs/ROADMAP.md](docs/ROADMAP.md)
- [docs/rc-criteria.md](docs/rc-criteria.md)

## Next steps / Prossimi passi
- **ST-05:** Verify systemd user restart in CI and repeat on the unprivileged Proxmox target.
- **ST-06:** Exercise automatic selection on Ryzen 9 7940HS, Strix Halo, DGX Spark and confirm NPU counters.
- **ST-04:** Verify extracted Studio kits and Rocky Linux. Test gfx1151 inside LXC separately.
- **ST-01:** Completed early.40 paired, panel and grouped CPU measurements.
- **ST-03:** Test longer prompts and output validity, then reduce remaining VNNI prefill cost.
- **ST-02:** Qualify larger models, gfx1151 physical GPU, energy and remaining RC gates.

## Continuing work / Riprendere
Follow [AGENTS.md](AGENTS.md), [protocol](.handoff/PROTOCOL.md), [structured state](.handoff/state.json), [tasks](.handoff/tasks.json), [history](.handoff/history.jsonl) and [resume prompts](AI_RESUME_PROMPTS.md). Always inspect current GitHub branch, commit differences and exact-commit CI before edits. In ChatGPT, refresh `StratoTensor-HANDOFF-GitHub.md` from GitHub after verification; never treat it as the source of truth. If another model cannot access ChatGPT Library, defer this refresh and report it.
