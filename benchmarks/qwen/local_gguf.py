# SPDX-License-Identifier: EUPL-1.2
"""Exercise a pinned operator GGUF serially on an isolated Studio installation."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time


CONTEXTS = (1024, 2048, 4096, 8192, 16384, 32768)


def panel(long=False):
    for lang, value, order in (("en", 28, range(1,21)), ("it", 43, [*range(10,21), *range(1,10)])):
        facts = " ".join(f"Station {i} has {value if i==11 else i+50} sensors." for i in order)
        question = ("How many sensors does station 11 have?" if lang=="en"
                    else "Quanti sensori ha la stazione 11?")
        if long:
            # Move the target among distractors without revealing it in the question.
            ids = list(range(1,451))
            if lang=="it":
                ids = ids[235:]+ids[:235]
            # Include enough words even for tokenizers merging a three-digit number.
            # Only measured usage counts as evidence for crossing 4096 tokens.
            facts = "\n".join(f"Station {i} has {value if i==11 else 500+i} sensors. Status OK." for i in ids)
        yield lang, str(value), [dict(role="system", content="Use only the report. Reply with just the number."),
                                 dict(role="user", content=facts+" How many sensors does station 3 have?"),
                                 dict(role="assistant", content="503" if long else "53"), dict(role="user", content=question)]


def measure(runtime, name, device, threads, repeats, timeout=600, *, long=False):
    before = time.monotonic()
    try:
        worker = runtime.select(dict(model=name, device=device, threads=threads), benchmark=True)
        load = time.monotonic()-before
        server = worker.provider
        if not hasattr(server,"generation_timeout"):
            raise RuntimeError("requires a matching bundled provider")
        server.generation_timeout = timeout
        if not server.layout or not server.alive:
            raise RuntimeError("no loaded attention worker")
        if device != "cpu" and (server.layers < 1 or server.buffer_mib <= 0):
            raise RuntimeError("missing device placement")
        context = server.layout.get("context")
        if type(context) is not int or context not in CONTEXTS:
            raise RuntimeError("missing or unsupported worker context")
        if long and context<8192:
            raise RuntimeError("long trial requires at least 8192 selected positions")
        rows = []
        for iteration in range(repeats+1):
            for lang, answer, messages in panel(long):
                result = worker.complete(messages, 8)
                raw = result["text"]
                prompt, generated, seconds = (result[k] for k in ("prompt_tokens","native_generated_tokens","seconds"))
                if (type(prompt) is not int or prompt <= (4096 if long else 0)
                        or prompt+8 > context
                        or type(generated) is not int or not 1<=generated<=8
                        or type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<=0
                        or not isinstance(raw,str) or not raw.strip()):
                    raise RuntimeError("incomplete or inconsistent generation evidence")
                rows.append(dict(language=lang, warmup=iteration==0,
                                 promptTokens=result["prompt_tokens"], generated=result["native_generated_tokens"],
                                 seconds=result["seconds"], outputDigest=hashlib.sha256(raw.encode()).hexdigest(),
                                 exact=result["finish_reason"]=="eos" and raw.strip()==answer))
        measured = [row for row in rows if not row["warmup"]]
        return dict(device=device, backend=worker.backend, layout=server.layout, timeoutSeconds=timeout,
                    loadSeconds=load, verificationMs=server.verify_ms, gpuLayers=server.layers,
                    gpuModelMiB=server.buffer_mib, samples=rows,
                    medianSeconds=statistics.median(r["seconds"] for r in measured),
                    medianByLanguage={lang:statistics.median(r["seconds"] for r in measured if r["language"]==lang)
                                      for lang in ("en","it")},
                    exact=sum(r["exact"] for r in measured), count=len(measured))
    finally:
        # Never leave the CPU baseline resident alongside the next profile.
        runtime.close()


def compare(runs, *, allow_context_fit=False):
    def signature(run):
        return [(r["language"],r["promptTokens"],r["generated"],r["outputDigest"]) for r in run["samples"]]
    # MiB estimates round up. Intersect the possible F16 sizes at 32768
    # positions, scaled by 17 to keep the Q8_0 ratio (17/32) exact.
    bounds = []
    def geometry(run):
        layout=run["layout"]
        if not allow_context_fit:
            return layout
        low, selected, high = (layout.get(k) for k in ("contextMin","context","contextMax"))
        if any(type(n) is not int or n not in CONTEXTS for n in (low,selected,high)) or not low<=selected<=high:
            raise ValueError("missing bounded context profile")
        cache = layout.get("cache", "f16")
        if cache not in ("f16", "q8_0") or ("f16MiB" in layout) != (cache == "q8_0"):
            raise ValueError("inconsistent cache profile")
        scales = {"kvMiB": 32, "f16MiB": 17} if cache == "q8_0" else {"kvMiB": 17}
        for field, scale in scales.items():
            size = layout.get(field)
            if type(size) is not int or size < 1:
                raise ValueError("missing KV estimate")
            factor = scale * (CONTEXTS[-1] // selected)
            bounds.append(((size - 1) * factor, size * factor))
        return {k:v for k,v in layout.items() if k not in ("context","kvMiB","f16MiB")}
    profiles = [geometry(r) for r in runs]
    if not profiles or any(p != profiles[0] for p in profiles):
        raise ValueError("inconsistent model geometry")
    if bounds and max(lo for lo, _ in bounds) >= min(hi for _, hi in bounds):
        raise ValueError("inconsistent KV estimate across contexts")
    baseline = signature(runs[0])
    if (len(baseline) < 4 or len(baseline)%2 or any(
            len(run["samples"])!=len(baseline) or any(row["language"]!=("en","it")[i%2]
                or row["warmup"] is not (i<2) for i,row in enumerate(run["samples"])) for run in runs)):
        raise ValueError("incomplete sample series")
    same = all(signature(r)==baseline for r in runs)
    repeated = all(baseline[i:i+2]==baseline[:2] for i in range(2,len(baseline),2))
    same_context = all(run["layout"]==runs[0]["layout"] for run in runs)
    return dict(runs=runs, sameContext=same_context, sameReplies=same and repeated,
                allExact=all(row["exact"] for r in runs for row in r["samples"]),
                scope="Fixed numeric replies including warmup. Timing excludes warmup. No device speed claim.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--device", action="append", required=True, help="cpu or an installed llama device")
    parser.add_argument("--timeout", type=int, choices=(180,300,600,900,1200,1800), default=600,
                        help="offline generation socket timeout in seconds")
    parser.add_argument("--repeats", type=int, choices=range(1,11), default=3)
    parser.add_argument("--long",action="store_true",help="require over 4096 measured prompt tokens on each turn")
    parser.add_argument("--allow-context-fit",action="store_true",help="compare replies at independently fitted contexts")
    args = parser.parse_args()
    if not sys.flags.isolated or not args.state.is_absolute() or not args.state.is_dir():
        parser.error("use python3 -IB and an absolute Studio state directory")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tools"))
    from autodetect import detect
    from qwen_catalog import LOCAL
    from studio_models import StudioModels, cpu_limit
    if args.model not in LOCAL or not 1 <= args.threads <= cpu_limit():
        parser.error("choose a pinned Local- entry and an available thread count")
    if len(args.device)>3 or len(set(args.device)) != len(args.device):
        parser.error("choose one to three distinct devices")
    if args.allow_context_fit and "STRATO_GGUF_MIN_CONTEXT" not in os.environ:
        parser.error("--allow-context-fit requires STRATO_GGUF_MIN_CONTEXT")
    if args.long and os.environ.get("STRATO_GGUF_CONTEXT") not in {"8192", "16384", "32768"}:
        parser.error("--long requires STRATO_GGUF_CONTEXT of at least 8192")
    hardware = {} if args.device==["cpu"] else detect()
    runtime = StudioModels(args.state, None, None, args.threads, hardware=hardware)
    installed = {key for key in runtime.llama_devices() if key.startswith("llama:")}
    allowed = installed | {key.replace("llama:", "llama:fit:", 1) for key in installed} | {"cpu"}
    if not set(args.device) <= allowed:
        parser.error("unavailable device")
    rows = [measure(runtime, args.model, device, args.threads, args.repeats, args.timeout, long=args.long) for device in args.device]
    report = compare(rows, allow_context_fit=args.allow_context_fit)
    report["longTrial"] = args.long
    pins = [digest for _,digest,_ in LOCAL[args.model][1]]
    report.update(threads=args.threads, partsDigest=hashlib.sha256("".join(pins).encode()).hexdigest())
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["allExact"] and report["sameReplies"] else 2


if __name__ == "__main__":
    sys.exit(main())
