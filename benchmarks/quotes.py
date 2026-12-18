#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Compare identical literal line lookups on a disposable corpus, without an LLM."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from knowledge_index import KnowledgeIndex
from rag_plugin import quotes


def run(index, repeats=9):
    expected = []
    queries = []
    scope = set()
    for i in range(16):
        doc = f"doc{i}"
        scope.add(doc)
        records = [f"Archive A{i} segment R{j} retains backups for {7+(i+j)%37} days."
                   for j in range(128)]
        index.ingest(doc,doc,"\n".join(records).encode())
        queries.append(f"A{i} R{7*i} backups")
        expected.append(records[7*i])
    def batch():
        return quotes(index,queries,scope)["results"]
    def separate():
        return [quotes(index,[q],scope)["results"][0] for q in queries]
    gold = separate()
    if batch()!=gold or [x["text"] for x in gold]!=expected:
        raise RuntimeError("incorrect quotes")
    data = {"batch":[],"separate":[]}
    methods = [batch,separate]
    for _ in range(repeats):
        methods.reverse()
        for method in methods:
            start = time.perf_counter_ns()
            result = method()
            elapsed = time.perf_counter_ns()-start
            if result!=gold:
                raise RuntimeError("unstable quotes")
            data[method.__name__].append(elapsed/1e6)
    return dict(classification="synthetic-local-quote-retrieval",ranking_eligible=False,
                generated_tokens=0,queries=len(queries),records=2048,samples_ms=data,
                median_ms={k:median(v) for k,v in data.items()},
                ratio=median(data["separate"])/median(data["batch"]))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as root, KnowledgeIndex(Path(root)) as index:
        print(json.dumps(run(index),indent=2))
