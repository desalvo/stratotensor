#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual strato-ggml protocol using synthetic Q4_0 weights."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decoder_bridge import fixture


def run(binary, device, model, mode, frames, ahead=False, budget=8, kv="default", warm=False, audit=False, tile=512, vector=False, append=False, field=False, canonical=False, cap=128*1024**2):
    data = b"".join(f"{budget} {len(prompt)}{(' ' + scope) if scope else ''}\n".encode() + prompt
                    for prompt, scope in frames)
    proc = subprocess.run([binary, device, model, "2"], input=data, capture_output=True,
                          env=dict(os.environ, STRATO_GGML_CANONICAL=str(int(canonical)),
                                   STRATO_GGML_CHECKPOINT_BYTES=str(cap), STRATO_GGML_FIELD_TIMING=str(int(field)), STRATO_GGML_CHECK_CONTINUE=str(int(append)),
                                   STRATO_GGML_AUDIT=str(int(audit)), STRATO_GGML_TILE=str(tile),
                                   STRATO_GGML_VECTOR=str(int(vector)), STRATO_GGML_WARMUP=str(int(warm)), STRATO_GGML_KV=kv, STRATO_GGML_GREEDY=mode, STRATO_GGML_LOOKAHEAD=str(int(ahead))), timeout=120, check=True)
    ready, *results = map(json.loads, proc.stdout.splitlines())
    if field:
        assert results[::2] == [{"firstToken":True}]*len(frames)
        results = results[1::2]
    assert ready["prefix"] is (not append) and len(results) == len(frames)
    assert ready["continuation"] is append
    assert ready["kv"] == kv and (ready["warmup"]>0)==warm
    for r in results:
        if "error" in r:
            continue
        assert ready["audit"] is audit and ready["tile"] == tile
        assert ("inputIds" in r) == ("outputIds" in r) == (audit or field)
        assert 0 <= r["specPasses"] <= r["passes"]
        assert 0 <= r["prefillCall"] <= r["first"] <= r["seconds"]
        assert 0 <= r["draftTime"] <= r["plainTime"]+r["specTime"]+1.e-8
        assert r["plainTime"]+r["specTime"] <= r["seconds"]-r["first"]+1.e-8
    return results


def text_draft(binary, model):
    # A two-stage exchange lets the helper run during the target prefill.
    prompt = b"ABBA"
    drafts = [b"", b"A"*32, b"A"*4+b"B"+b"A"*22, b"B"*16, b"A", b"A"*32, b""]
    env = dict(os.environ, STRATO_GGML_TEXT_DRAFT="1", STRATO_GGML_AUDIT="1",
               STRATO_GGML_GREEDY="verify", STRATO_GGML_LOOKAHEAD="0")
    frame = b"32 4 D\n"+prompt
    command = [binary, "--cpu-check", model, "2"]
    data = b"".join(frame + str(len(d)).encode()+b"\n"+d if d else b"32 4\n"+prompt for d in drafts)
    proc = subprocess.run(command, input=data, capture_output=True, env=env, timeout=60, check=True)
    records = iter(map(json.loads,proc.stdout.splitlines()))
    ready = next(records)
    assert ready["textDraft"] and ready["audit"]
    rows = []
    for draft in drafts:
        if draft:
            assert next(records) == {"draft":True}
        row = next(records)
        assert row["passes"] + row["accepted"] == 31 and not row["reused"]
        assert row["hex"] == "41"*32 and row["decisions"] == 32
        if draft:
            assert row["draftTokens"] == len(draft) and 0 <= row["draftWait"] <= row["first"]
        rows.append(row)
    assert next(records,None) is None
    assert all(r["outputIds"]==rows[0]["outputIds"] and r["inputIds"]==rows[0]["inputIds"] for r in rows)
    assert [r["accepted"] for r in rows] == [0,27,3,0,0,27,0]
    assert [r["proposed"] for r in rows] == [0,27,7,0,0,27,0]
    for malformed in (b"0\n", b"4097\n", b"2\nX"):
        assert subprocess.run(command, input=frame+malformed, capture_output=True, env=env,
                              timeout=60).returncode == 21
    print("Verified same-prompt text drafts, target IDs, rejection, rollback, framing and reuse")


def draft_bridge(binary, model):
    # Exercise the installed Python bridge with the real CPU-check worker.
    # Only the synchronous FLM completion is synthetic.
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [sys.argv[2]] if len(sys.argv)>2 else [str(root/"tools"),str(root/"benchmarks")]
    import xdna_draft as trial
    import studio_ggml
    env = dict(os.environ, STRATO_GGML_TEXT_DRAFT="1", STRATO_GGML_AUDIT="1",
               STRATO_GGML_GREEDY="1", STRATO_GGML_LOOKAHEAD="0")
    model = model.with_name("cycle.gguf")
    fixture(model,True,True,b"\nA")
    target = object.__new__(studio_ggml.Direct)
    target.__dict__.update(name=trial.g.DENSE, backend="cpu-check", tile=512, text_draft=True, routing={},
                           prefix_capable=False, audit=(512,False), moe=False, kv="default", selection="graph",
                           lookahead=False, sampling="graph", warmup=0, tmp=tempfile.TemporaryDirectory())
    target.process = subprocess.Popen([binary,"--cpu-check",model,"2"],env=env,stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        ready = target.read(30)
        assert ready["textDraft"] and ready["draftProtocol"]==3
        with ThreadPoolExecutor(max_workers=1) as pool:
            messages, budget = trial.benchmark_cases.task("count",None)
            def complete(name,device,body,limit):
                assert name == trial.HELPER and device == "lemonade:npu" and body == messages
                return dict(text="A\n"*(limit//2),native_generated_tokens=limit)
            provider = SimpleNamespace(complete=complete)
            result,_ = trial.compare(target,provider,pool,messages,budget)
            assert result["status"]=="matched" and len(result["rows"])==8
            assert result["accepted"]==56 and result["proposed"]==56
            result,answer = trial.compare(target,provider,pool,messages,budget,chat=True)
            assert result["status"]=="matched" and answer=="A\n"*16
            assert "outputIds" not in json.dumps(result)
            for proposals,after in (([None]*8,0),([None,None,"A\n"*8],5)):
                pending = iter(proposals)
                row = target.complete(target.name,target.backend,messages,budget,
                                      draft=lambda:next(pending),policy="opportunistic")
                assert row["text"]==answer and target.timings["draftAfter"]==after
                assert (target.timings["ggmlAccepted"]>0)==bool(after)
            assert ready["draftAlignment"] is True
            target.draft_alignment = target.draft_v2 = target.draft_diagnostics = True
            # The source starts elsewhere. Only the unique last three target
            # IDs at poll 9 authorize a speculative block. Include a bad guess.
            for suffix, accepted in (("\nAZ",2), ("XAZ",0)):
                def shifted(pos):
                    return "B" + answer[6:9] + suffix if pos==9 else None
                row = target.complete(target.name,target.backend,messages,budget,
                                      draft=shifted,policy="aligned")
                assert row["text"]==answer and target.timings["alignedAt"]==9
                assert target.timings["sourceAfter"]==4 and target.timings["anchorWidth"]==3
                assert target.timings["ggmlAccepted"]==accepted and target.timings["ggmlProposed"]==2
            import threading
            stop = threading.Event()
            inspections = []
            def inspect_npu(*, cancelled):
                assert cancelled is stop
                inspections.append(True)
                if len(inspections) == 1:
                    cancelled.set()
                return dict(available=True,family="XDNA2",models=[
                    dict(id=trial.HELPER,recipe="flm",downloaded=True,placement="lemonade:npu")])
            provider.inspect_npu = inspect_npu
            events = []
            live = trial.CheckedChat(target,provider,messages)
            # Cancel during inspection, then submit an already cancelled request.
            # Neither path may publish an answer or retain target IDs.
            for _ in range(2):
                interrupted = live.stream("chatml",b"",budget,events.append,stop)
                assert interrupted["finish_reason"]=="cancelled" and interrupted["native_generated_tokens"]==0
                assert not events and target.audit_ids is None and len(inspections)==1
            stop.clear()
            done = live.stream("chatml",b"",budget,events.append,stop)
            assert len(inspections)==2
            assert events==[dict(type="completion",text=answer,generated_tokens=32)]
            assert done["draft"]["accepted"]==14 and target.audit_ids is None
    finally:
        target.close()
    print("Verified the two-stage text draft bridge with synthetic helper and target weights")


def main():
    a, b = "a"*64, "b"*64
    frames = [(b"A"*n, key) for n, key in [(511,a),(512,a),(513,a),(1024,b),(1025,b),(1026,""),
                                          (1027,b),(1028,b),(1028,b),(4088,a),(4089,a),(15,a)]]
    frames.extend([(b"B"+b"A"*40,a), (b"B"+b"A"*39+b"B"*10,a)])
    with tempfile.TemporaryDirectory() as work:
        model = Path(work) / "tiny.gguf"
        fixture(model, True, True)
        binary = sys.argv[1]
        text_draft(binary, model)
        draft_bridge(binary, model)
        baseline = run(binary, "--cpu-check", model, "0", [(p,"") for p,_ in frames])
        assert all(not x.get("reused") for x in baseline)
        # Seven of eight generated tokens have been evaluated. Require all
        # seven, plus at least one new token. Test scope, edits and recovery.
        seq = [(b"A"*505,a),(b"A"*513,a),(b"A"*520,a),(b"A"*526+b"B"+b"A"*8,a),
               (b"A"*545,a),(b"A"*555,b),(b"A"*565,""),(b"A"*575,b),
               (b"A"*4089,b),(b"A"*600,b)]
        replies = run(binary,"--cpu-check",model,"verify",seq,append=True)
        assert [r.get("reused") for r in replies] == [0,512,0,0,0,0,0,0,None,0]
        timed = run(binary,"--cpu-check",model,"verify",seq[:4],append=True,field=True)
        assert [r["reused"] for r in timed] == [0,512,0,0]
        assert all(r["outputIds"]==timed[0]["outputIds"] and len(r["inputIds"])==r["prompt"] for r in timed)
        for recurrent in (False, True):
            turns=[(b"A"*600,a),(b"A"*640,a),(b"A"*680,b),(b"B"+b"A"*720,b)]
            aligned=run(binary,"--cpu-check",model,"verify",turns,append=recurrent,field=True,canonical=True)
            assert [r["reused"] for r in aligned]==[0,512,0,0]
            assert all(len(r["margins"])==8 and r["alignedPrefix"] for r in aligned)
            assert bool(aligned[1]["checkpointRestored"])==recurrent
            assert all(r["outputIds"]==timed[0]["outputIds"] for r in aligned)
        cold=run(binary,"--cpu-check",model,"verify",turns[:2],append=True,field=True,canonical=True,cap=0)
        assert not cold[1]["reused"] and cold[0]["checkpointRequired"] and not cold[0]["checkpointSaved"]
        assert replies[8]["error"]=="context" and replies[1]["prefillBlocks"]==1
        assert all(r["hex"]=="41"*8 for r in replies if "error" not in r)
        checks = [run(binary, "--cpu-check", model, "verify", [(b"A"*1016,"")],
                      audit=True, tile=t, vector=t==1024)[0] for t in (512,1024)]
        assert [x["prefillBlocks"] for x in checks] == [2,1]
        assert all(len(x["inputIds"])==1016 and len(x["outputIds"])==x["decisions"]==8
                   and not x["vectorDispatched"] and x["hex"]=="41"*8 for x in checks)
        assert checks[0]["outputIds"]==checks[1]["outputIds"]
        for mode in ("verify","1"):
            result = run(binary, "--cpu-check", model, mode, frames)
            for x, y in zip(result, baseline):
                assert all(x.get(k) == y.get(k) for k in ("hex","prompt","generated","stop","error"))
                if not x.get("error"):
                    assert x["decisions"] == x["generated"] + int(x["stop"])
                    assert x["selection"] == ("verify" if mode == "verify" else "graph")
            assert [x.get("reused") for x in result] == [0,511,512,0,1024,0,0,1027,0,0,None,0,0,0]
            assert result[10]["error"] == "context" and result[11]["hex"]
        compact = run(binary,"--cpu-check",model,"verify",frames,True,kv="q8_0")
        assert all(r.get("hex")==b.get("hex") and r.get("error")==b.get("error")
                   for r,b in zip(compact,baseline))
        changing = [(b"A"*n,a) for n in (1023,1024,1026,128,130)]
        auto = run(binary,"--cpu-check",model,"verify",changing,True,kv="auto",warm=True)
        assert [x["activeKV"] for x in auto]==["default","q8_0","q8_0","default","default"]
        assert [x["kvReset"] for x in auto]==[False,True,False,True,False]
        assert [x["reused"] for x in auto]==[0,0,1025,0,129]
        assert all(x["hex"]=="41"*8 for x in auto)
        # Historical assistant text loses the temporary Qwen3 no-think suffix.
        base = b"A"*384 + b"<|im_start|>assistant\n"
        follow = base + b"A"*64
        qwen = run(binary, "--cpu-check", model, "verify",
                   [(base+b"<think>\n\n</think>\n\n",a), (follow,a), (follow,"")])
        assert qwen[1]["reused"] == qwen[0]["prompt"]-len(b"<think>\n\n</think>\n\n")
        assert qwen[1]["hex"] == qwen[2]["hex"] and qwen[2]["reused"] == 0
        # Exercise rollback when a plausible earlier suffix predicts B instead of A.
        edited = [(b"ABBAABCABA",a),(b"ABBAABCABA"+b"A"*20,a)]
        rollback = run(binary, "--cpu-check", model, "verify", edited, True, 32)
        assert rollback[0]["copied"] and rollback[0]["proposed"] > rollback[0]["accepted"]
        assert rollback[1]["reused"] and all(r["hex"] == "41"*32 for r in rollback)
        for budget in (1,2,3,7,8,9,16,32,63):
            r, = run(binary, "--cpu-check", model, "verify", [(b"A"*(4096-budget),"")], True, budget)
            assert r["passes"] + r["accepted"] == budget-1 and r["hex"] == "41"*budget
        # Interleave full calls and continuations. Same measured text and budget.
        experiments = [(b"A"*1024,a), (b"A"*1056,a), (b"A"*1056,"")] * 8
        runs = run(binary, "--cpu-check", model, "1", experiments)
        saved, full = runs[4::3], runs[5::3]
        assert all(x["reused"] == 1031 and not y["reused"] and x["hex"] == y["hex"] for x,y in zip(saved,full))
        print("Private prefix, context recovery and greedy parity passed. Synthetic CPU median seconds",
              {k:statistics.median(r["seconds"] for r in v) for k,v in (("continuation",saved),("full",full))})


def compare(binary):
    # Three deterministic tasks. No warm prefix, trained weights or network.
    with tempfile.TemporaryDirectory() as work:
        model = Path(work) / "transition.gguf"
        irregular = b"ZQTSUKGANRCOHJPXBYWFDMLIVE"
        for label,cycle,prompt in [
                ("stride",b"ABCDEFGHIJKLMNOPQRSTUVWXYZ",b"x"*30+b"A"),
                ("copy",irregular,irregular+b"xx"+irregular[:3]),
                ("unpredictable",irregular,b"x"*30+irregular[:1])]:
            fixture(model,True,True,cycle)
            expected = bytes(cycle[(cycle.index(prompt[-1])+i+1)%len(cycle)] for i in range(32))
            samples = [[],[]]
            for ahead in (False,True,True,False):
                records = run(binary,"--cpu-check",model,"1",[(prompt,"")]*10,ahead,32)
                for r in records:
                    assert r["generated"] == 32 and r["prompt"] == 31 and not r["reused"]
                    assert bytes.fromhex(r["hex"]) == expected and r["lookahead"] == ahead
                    assert r["passes"] + r["accepted"] == 31
                samples[int(ahead)].extend(records[1:])
            a,b = samples
            median = lambda rows: statistics.median(r["seconds"] for r in rows)
            decode = lambda rows: statistics.median(r["seconds"]-r["first"] for r in rows)
            print(label, "steps",b[0]["passes"],"accepted",b[0]["accepted"],"proposed",b[0]["proposed"],
                  "tokens/s",round(32/median(a)),round(32/median(b)), "overall",round(median(a)/median(b),3),
                  "decode",round(decode(a)/decode(b),3))


if __name__ == "__main__":
    main()
    compare(sys.argv[1])
