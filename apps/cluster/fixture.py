# SPDX-License-Identifier: EUPL-1.2
"""Fixed local workloads. No external weights, commands or input data."""
from pathlib import Path
import sys
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"tools"))
import tiny_transformer as model
import benchmark_cases as cases

if sys.argv[1]=="rag":
    hits=cases.retrieve("rag",cases.QUERY)["hits"]
    cases.task("rag",hits)
    assert hits[0]["id"]=="north"
    print(json.dumps(hits))
elif sys.argv[1] in ("training","pause","resume"):
    data="abac "*96
    state=model.initialize("scratch","char",data,42)
    train,valid=model.corpus(state,data)
    before=model.evaluate(state,valid)
    if sys.argv[1]=="resume":
        state=json.load(sys.stdin)
        model.validate_layout(state)
        assert state["step"]==60
        train,valid=model.corpus(state,data)
    for _ in range(120 if sys.argv[1]=="training" else 60):
        model.step(state,train)
    if sys.argv[1]!="pause":
        assert model.evaluate(state,valid)<before/10
    print(json.dumps(state,allow_nan=False))
elif sys.argv[1]=="inference":
    state=json.load(sys.stdin)
    text=model.generate(state,"ab",8)
    assert text=="ac abac "
    print(text)
else:
    raise ValueError("Unknown fixture")
