# SPDX-License-Identifier: EUPL-1.2
"""Warm single-request comparisons. Each participant uses the same IDs and EOS policy."""
from statistics import median
import time

PROMPTS = {
    "explain": "Explain in detail how water circulates through the atmosphere, oceans, soil, plants and rivers. Give examples.",
    "italian": "Scrivi un racconto in italiano di almeno 300 parole su due ricercatori che osservano una stella variabile.",
    "python": "Write a complete Python module with docstrings and tests for a queue with a configurable capacity and two priority levels.",
    "records": 'Continue the pattern for 30 more lines, without explanation.\n{"station":"A","ok":true}\n{"station":"B","ok":true}\n{"station":"C","ok":true}\n{"station":"D","ok":true}',
    "repeat": "Output the sequence red green blue yellow repeatedly for 40 cycles, separated by spaces. Start now: red green blue yellow red green blue yellow",
}
LIMIT = 128
CURRENT = "digit16-2"
PREVIOUS = "previous-digit16-2"
DRAFT = "digit16-draft-2"


def compare(workers, inputs, llama, eos):
    keys = [CURRENT, PREVIOUS, DRAFT] + (["llama.cpp"] if llama else [])
    result = {}
    for name,ids in inputs.items():
        rows = {k: [] for k in keys}
        reference = None
        for rep in range(len(keys)):
            for key in keys[rep:]+keys[:rep]:
                if key=="llama.cpp":
                    sample = llama(ids,LIMIT)
                    timing = sample["timings"]
                    if timing["cache_n"] or timing["prompt_n"]!=len(ids):
                        raise RuntimeError("prompt reuse or ID count mismatch")
                else:
                    start = time.perf_counter()
                    sample = workers[key].generate(ids,LIMIT)
                    sample["wall_seconds"] = time.perf_counter()-start
                    if reference is None:
                        reference = sample["tokens"]
                    if sample["tokens"]!=reference:
                        raise RuntimeError(f"generated ID regression on {name} with {key}")
                    if sample["accepted"]>sample["proposed"]:
                        raise RuntimeError("invalid accepted count")
                if not 1<=len(sample["tokens"])<=LIMIT:
                    raise RuntimeError("generation length")
                rows[key].append(sample)
        # Native credit-based streaming is a different experiment. Timestamp the
        # first ID at the client and verify that no draft crosses a credit boundary.
        streamed = {}
        for key in (PREVIOUS,DRAFT):
            stamps = []
            def stamp(_):
                stamps.append(time.perf_counter())
                return True
            start = time.perf_counter()
            event = workers[key].stream(ids,LIMIT,stamp,eos)
            elapsed = time.perf_counter()-start
            if event["tokens"]!=reference or event["proposed"] or len(stamps)!=len(reference):
                raise RuntimeError("stream parity or credit failure")
            streamed[key] = dict(events_seconds=[t-start for t in stamps],wall_seconds=elapsed)
        summary = {}
        for key,samples in rows.items():
            summary[key] = dict(same_ids=all(s["tokens"]==reference for s in samples),
                generated=[len(s["tokens"]) for s in samples],
                wall_ms=1000*median(s["wall_seconds"] for s in samples),
                wall_tps=median(len(s["tokens"])/s["wall_seconds"] for s in samples))
            if all(len(s["tokens"])>1 for s in samples):
                summary[key]["decode_tps"] = median((len(s["tokens"])-1)/(
                    s["timings"]["predicted_ms"]/1000 if key=="llama.cpp" else s["decode_seconds"])
                    for s in samples)
        result[name] = dict(prompt_ids=ids,runs=rows,summary=summary,streamed=streamed)
    return dict(prompts=PROMPTS,limit=LIMIT,repeats=len(keys),cases=result)
