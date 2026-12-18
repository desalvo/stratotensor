# SPDX-License-Identifier: EUPL-1.2
"""Measure explicit integer requests separately from free text decoding."""
import hashlib
import re
from time import perf_counter
from statistics import median
from field_plan import FieldPlan

FORMAT = (
    "Daily report for the laboratory archive. The east station processed {east} files. "
    "The west station processed {west} files. The archive stores images for {images} days. "
    "It stores spectra for {spectra} days. There are {pending} pending checks and "
    "{failed} failed checks. Incoming data are checked in Geneva. "
    "Only the night supervisor can close an incident. The report is final."
)
ASK = ["How many files did the east station process?", "How many files did the west station process?",
       "How many days are images kept?", "How many days are spectra kept?",
       "How many checks are pending?", "How many checks failed?",
       "Where are incoming data checked?", "Who can close an incident?"]
FIELDS = ["east","west","images","spectra","pending","failed"]


def trial(worker,encode,decode):
    plan=FieldPlan(FORMAT)
    result=[]
    for values in ([61,27,84,53,19,4],[27,61,53,84,4,19]):
        source=FORMAT.format(**dict(zip(FIELDS,values,strict=True)))
        approved=hashlib.sha256(source.encode()).hexdigest()
        prompts=[encode(source+"\nAnswer briefly. "+q) for q in ASK]
        requests=FIELDS+prompts[-2:]
        def full():
            return [r["tokens"] for r in worker.branches(prompts,8)["branches"]]
        def mixed():
            return plan.execute(source,approved,requests,worker,8)
        ref=full()
        samples={"full":[],"mixed":[]}
        for rep in range(4):
            for fn in ([full,mixed] if rep%2==0 else [mixed,full]):
                start=perf_counter()
                rows=fn()
                samples[fn.__name__].append(1000*(perf_counter()-start))
                if fn is full:
                    if rows!=ref:raise RuntimeError("changed full output")
                else:
                    if ([r["tokens"] for r in rows[-2:]]!=ref[-2:] or
                        [r["value"] for r in rows[:-2]]!=values):
                        raise RuntimeError("changed mixed output")
                    mixed_rows=rows
        texts=[decode(ids) for ids in ref]
        matches=[re.findall(r"[0-9]+",s)==[str(v)] for s,v in zip(texts[:-2],values,strict=True)]
        # Keyword checks are only diagnostics. They can accept a negation.
        mentions=[term in text.casefold() for term,text in
                  zip(("geneva","night supervisor"),texts[-2:],strict=True)]
        result.append(dict(free_mentions=mentions,source=source,prompts=prompts,expected=values,full_ids=ref,
                           full_text=texts,full_single_number_match=matches,mixed=mixed_rows,
                           samples_ms=samples,median_ms={k:median(v) for k,v in samples.items()}))
    return result
