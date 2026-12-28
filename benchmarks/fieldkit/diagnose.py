# SPDX-License-Identifier: EUPL-1.2
"""Short, local A/B probes for service latency and same-chat FLM scheduling."""
from concurrent.futures import ThreadPoolExecutor
from statistics import median

import benchmark_cases
import lemonade_worker as flm
import xdna_draft
import xdna_parallel


def latency(agent):
    # Same prompt, placement, endpoint, template and transport request.
    # ABBA allows for provider warm-up drift. Report actual transports.
    messages, _ = benchmark_cases.task("analysis", None)
    rows = []
    for limit in (32, 16, 16, 32):
        try:
            receipt = flm.stream_draft(agent, messages, limit, lambda _: True, fast=True)
        except flm._StreamFailure as error:
            if error.args != ("flm-empty",):
                raise
            rows.append(dict(limit=limit, state="empty"))
        else:
            rows.append(dict(limit=limit, state="complete", firstMs=receipt["firstContentMs"],
                             requestMs=receipt["requestMs"], placementMs=receipt["placementMs"],
                             transport=receipt["transport"]))
    result = dict(rows=rows, comparable=False)
    if all(r["state"] == "complete" and r["transport"] == "sse" for r in rows):
        result.update(comparable=True, first32Ms=median(r["firstMs"] for r in (rows[0], rows[3])),
                      first16Ms=median(r["firstMs"] for r in rows[1:3]))
    return result


def compare(gpu, provider):
    # Keep one loaded worker. Compare both modes against the identical control,
    # including the terminal decision, input IDs and full answer. No raw text
    # or untrusted provider fields are serialized.
    messages, budget = benchmark_cases.task("analysis", None)
    rows = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def control():
            row, text, ids = xdna_draft.turn(gpu, provider, pool, messages, budget, "gpu")
            return row, text, ids
        baseline, expected, reference = control()
        for context_only in (False, True, True, False):
            record, answer, stats = xdna_parallel.run(
                gpu, provider, pool, messages, budget, context_only=context_only, diagnostic=True,
                reference=(baseline, expected, reference))
            if record["status"] != "matched" or answer != expected:
                return None
            rows.append(dict(mode="context" if context_only else "prefetch",
                             proposed=record["proposed"], accepted=record["accepted"],
                             gpuMs=record["gpuMs"], verifyMs=record["draftMs"],
                             **stats))
        last, text, ids = control()
    if reference != ids or text != expected or not xdna_draft.same(baseline, last):
        return None
    prepared = [r for r in rows if r["mode"] == "prefetch"]
    summaries = [r for r in rows if r["mode"] == "context"]
    return dict(controlMs=[baseline["callMs"], last["callMs"]], rows=rows,
                outputSha256=baseline["output"], generated=baseline["decisions"]-int(baseline["stop"]=="eos"),
                tokenParity=True, proposed=sum(r["proposed"] for r in prepared),
                accepted=sum(r["accepted"] for r in prepared),
                contextSelections=sum(r["state"] == "selected" for r in summaries),
                prefetchMedianMs=median(r["totalMs"] for r in prepared),
                contextMedianMs=median(r["totalMs"] for r in summaries))
