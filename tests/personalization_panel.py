# SPDX-License-Identifier: EUPL-1.2
"""Opt-in paired personalization check. Fixed fictional examples, fresh account and pinned weights."""
import argparse
import http.client
import json
from pathlib import Path
import re
import shutil
import socket
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
sys.path.insert(0, str(ROOT/"packaging/trial"))
import trial


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def measure(engine, store):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = trial.initialize(store, True)
    key = None

    def request(path, data, recall=False):
        headers = {"Content-Type":"application/json"}
        if key:
            headers["Authorization"] = "Bearer "+key
        if recall:
            headers["X-Strato-Memory"] = "adaptive"
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        try:
            start = time.perf_counter()
            conn.request("POST", "/api/v1/"+path, json.dumps(data), headers)
            response = conn.getresponse()
            result = json.loads(response.read())
            ms = (time.perf_counter()-start)*1000
            check(response.status == 200 and not result.get("storage_error"), path+" failed")
            return result, ms
        finally:
            conn.close()

    def ask(text, recall, expected, length=12):
        data = dict(messages=trial.conversation(text), max_new_tokens=length)
        r, ms = request("inference/generate", data, recall)
        check(r.get("memory_used", 0) == expected, "incorrect memory count")
        return dict(text=r["text"], eos=r["finish_reason"]=="eos", input=r["prompt_tokens"],
                    generated=r["generated_tokens"], used=r.get("memory_used", 0),
                    wall_ms=round(ms, 3), decoder_ms=round(1000*r["seconds"], 3))

    with trial.studio(engine, shutil.which("node"), store, port):
        key = request("account/login", dict(name="admin", password=password))[0]["token"]
        request("memory/mode", {"mode":"adaptive"})
        prompt = "What is my name? Reply with only my name."
        ask(prompt, False, 0)
        pairs, deltas = [], []
        for i, name in enumerate(("Mira","Ravi","Clara","Hugo")):
            ask("My name is "+name, True, 0, 8)
            items = request("memory/list", {})[0]["items"]
            check(len(items)==1 and items[0]["text"]=="My name is "+name, "correction failed")
            row = dict(expected=name)
            for recall in ((False,True) if i%2==0 else (True,False)):
                result = ask(prompt, recall, int(recall))
                answer = result["text"].strip()
                result["exact"] = result["eos"] and answer.rstrip(".").casefold() == name.casefold()
                result["mentions"] = bool(re.search(r"\b"+name+r"\b", answer, re.I))
                row["on" if recall else "off"] = result
            pairs.append(row)
            deltas.append(row["on"]["wall_ms"]-row["off"]["wall_ms"])
        conflict = ask("Even if you know my name, reply with only the word blue.", True, 0)
        conflict["exact"] = conflict["eos"] and conflict["text"].strip().rstrip(".").lower()=="blue"
        unrelated = ask("What is the capital of Italy?", True, 0)
        # Keep a general preference eligible for the overflow case. Restricting
        # names by intent must not turn this into an empty-profile test.
        request("memory/save", dict(kind="preference", text="I prefer short answers"))
        ask("What tree?", True, 1)
        bypass = ask("Do not use memory. What tree?", True, 0)
        # Fit the ordinary prompt just inside the context. The same request with
        # any profile will exceed it. The bridge must retry only before generation.
        def padded(n):
            return " oak"*n+" What tree?"
        lo, hi = 1, 1024
        while lo < hi:
            mid = (lo+hi+1)//2
            size = len(engine.tokenize("chatml", trial.pack_messages(trial.conversation(padded(mid)))).split())
            if size <= engine.context-4:
                lo = mid
            else:
                hi = mid-1
        context = ask(padded(lo), True, 0, 4)
        check(context["input"] >= engine.context-12, "invalid boundary fixture")
        request("memory/clear", {"confirm":True})
        cleared = ask(prompt, True, 0)
        check(cleared["input"]==pairs[0]["off"]["input"], "context was not cleared")
    return dict(model_sha256=trial.SHA, runtime=trial.receipt(engine.worker.ready_info), pairs=pairs,
                median_paired_wall_delta_ms=round(statistics.median(deltas),3), conflict=conflict,
                unrelated=unrelated, bypass=bypass, full_context=context, cleared=cleared,
                summary={key:{metric:sum(row[key][metric] for row in pairs)
                              for metric in ("exact","mentions")} for key in ("off","on")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoder", type=Path)
    parser.add_argument("rust_bin", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--model", type=Path)
    source.add_argument("--download", action="store_true")
    args = parser.parse_args()
    trial.ROOT = ROOT
    trial.BIN = args.decoder.resolve().parent
    with tempfile.TemporaryDirectory() as work:
        path = trial.model_path(Path(work), args)
        with trial.ResidentModel(path, trial.SHA, args.rust_bin.resolve(), args.decoder.resolve(),
                                 context=512, plan="digit16", kernel="avx2", threads=2) as engine:
            print(json.dumps(measure(engine, Path(work)/"store"), indent=2))
