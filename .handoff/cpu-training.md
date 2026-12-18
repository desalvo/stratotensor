# CPU training evidence · 18 December 2026

[Software babf769](https://github.com/desalvo/stratotensor/commit/babf769bbe68df6f5a1355d924b3111adf2a1ea1) · [Studio CI](https://github.com/desalvo/stratotensor/actions/runs/50348224970) · [Usage and storage](../docs/cpu-training.md)

## Training and adaptation

This Linux x86-64 workspace reported AMD EPYC 9V74, CPython 3.12.16 and glibc 2.41. No dedicated CPU reservation or accelerator. Each of three passes started from scratch on 96 repetitions of `abac `. Each adaptation used the same parent on 96 repetitions of `acab `. Seed 42, character vocabulary, 16 input tokens per step, 80/20 split. The held-out tail repeats training patterns. Loss is mean negative log likelihood in nats per target character. Timings cover just the optimization loop, including selection and forward/backward passes, without validation or persistence.

| Mode | Trainable | Steps | Initial loss | Final loss | Tokens/s median | Range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| scratch | 1464 | 120 | 2.21274 | 0.00860 | 2327 | 1963–2452 |
| continue | 1464 | 60 | 3.10516 | 0.06704 | 2210 | 1845–2247 |
| lora | 130 | 60 | 3.10516 | 0.31081 | 2177 | 1726–2222 |
| qlora | 130 | 60 | 3.15612 | 0.47855 | 2169 | 1989–2364 |

Full adaptation gave the lowest final loss. The low-rank runs updated 91.1% fewer parameters. Throughput ranges overlap. The 4-bit base is unpacked for arithmetic. No comparative speed or memory claim for external hardware follows from this experiment. All three passes produced matching digests for each mode.

## Recovery and user paths

The CLI and HTTP test interrupted a live 320-step job after at least one saved interval, resumed it and compared it with a fresh uninterrupted training run. Both the local Linux trial and the hosted Ubuntu Studio job reported matching training and evaluation histories and checkpoint SHA-256 `eaeb4246b31fa19af9a7bd7798a4cccfd700a4d7d84c1f82f403bfcb75f120f3`. Cross-platform byte identity is outside this check.

The browser test submitted a 120-step job from a standard account, generated from the saved model, downloaded a verified JSON checkpoint at 390 × 844 and submitted a second job with a frozen 4-bit base. It also read a literal value from a group-shared active source. The chat upstream in that browser test is synthetic. Training and document indexing run on the actual local services.

## Reproduce the local timing from the repository root

```python
import json,sys,time,statistics,platform
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"tools"))
import tiny_transformer as m
rows={}
for run in range(3):
    for method in ["scratch","continue","lora","qlora"]:
        first=method=="scratch"
        data=("abac " if first else "acab ")*96
        steps=120 if first else 60
        s=m.initialize(method,"char",data,42,None if first else base)
        a,b=m.corpus(s,data)
        before=m.evaluate(s,b)
        start=time.perf_counter()
        for i in range(steps):
            m.step(s,a)
        elapsed=time.perf_counter()-start
        row=dict(initial=before,final=m.evaluate(s,b),trainable=sum(len(r) for w in s['weights'].values() for r in w),sha256=m.digest(m.encode_json(s)),steps=steps,completion=m.generate(s,"ab" if first else "ac",8))
        if first:
            base=s
        if not run:
            rows[method]=dict(metrics=row,rate=[])
        assert rows[method]["metrics"]==row
        rows[method]["rate"].append(round(steps*m.CONTEXT/elapsed,2))
for v in rows.values(): v["median"]=statistics.median(v['rate'])
print(json.dumps(dict(system=platform.platform(),python=platform.python_version(),rows=rows),indent=2))
```
