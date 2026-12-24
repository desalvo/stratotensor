#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Loopback-only streaming benchmark. No third-party Python dependencies."""
import argparse
import hashlib
import http.client
import json
import math
import platform
import statistics
import time
from pathlib import Path

MAX_LINE = 1024 * 1024
ENGINES = {"ollama", "llama.cpp", "vllm", "stratotensor"}

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"invalid {name}")
    return value

def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1]

def generate(engine, prompt, max_tokens, timeout=120):
    name = engine["name"]
    if name not in ENGINES:
        raise ValueError("unknown engine")
    port = positive_int(engine["port"], "port")
    if port > 65535:
        raise ValueError("invalid port")
    if name == "ollama":
        path = "/api/generate"
        payload = {"model": engine["model"], "prompt": prompt, "raw": True,
                   "stream": True, "options": {"temperature": 0, "seed": 42,
                   "num_predict": max_tokens, "repeat_penalty": 1.0,
                   "num_ctx": engine["context"]}}
    elif name == "llama.cpp":
        path = "/completion"
        payload = {"prompt": prompt, "stream": True, "temperature": 0, "seed": 42,
                   "n_predict": max_tokens, "repeat_penalty": 1.0, "cache_prompt": True}
    else:
        path = "/v1/completions"
        payload = {"model": engine["model"], "prompt": prompt, "stream": True,
                   "temperature": 0, "seed": 42, "max_tokens": max_tokens,
                   "stream_options": {"include_usage": True}}
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    start = time.perf_counter()
    first = last = None
    usage = None
    finish = None
    engine_timings = {}
    chunks = []
    total_bytes = 0
    done = False
    try:
        connection.request("POST", path, json.dumps(payload).encode(),
                           {"Content-Type": "application/json", "Accept-Encoding": "identity"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        while True:
            if time.perf_counter() - start > timeout:
                raise TimeoutError("stream deadline exceeded")
            line = response.readline(MAX_LINE + 1)
            if not line:
                break
            total_bytes += len(line)
            if len(line) > MAX_LINE or total_bytes > 16 * MAX_LINE:
                raise ValueError("stream exceeds limit")
            if name != "ollama":
                if not line.startswith(b"data:"):
                    continue
                line = line[5:].strip()
                if line == b"[DONE]":
                    done = True
                    break
            elif not line.strip():
                continue
            item = json.loads(line)
            if "error" in item:
                raise RuntimeError("engine returned error")
            if name == "ollama":
                text = item.get("response", "")
                if item.get("done") is True:
                    # Ollama may omit a zero prompt_eval_count on a cache hit.
                    # Missing counts are unknown, not zero; retain null in report.
                    usage = (item.get("prompt_eval_count"), item.get("eval_count"))
                    finish = item.get("done_reason") or "unspecified"
                    engine_timings = {k: item[k] for k in ("load_duration", "prompt_eval_duration",
                                      "eval_duration", "total_duration") if k in item}
                    done = True
            elif name == "llama.cpp":
                text = item.get("content", "")
                if item.get("stop") is True:
                    usage = (item.get("tokens_evaluated"), item.get("tokens_predicted"))
                    finish = item.get("stop_type")
                    engine_timings = item.get("timings", {})
                    if item.get("truncated"):
                        raise RuntimeError("llama.cpp truncated context")
                    done = True
            else:
                choices = item.get("choices") or []
                text = choices[0].get("text", "") if choices else ""
                if choices and choices[0].get("finish_reason"):
                    finish = choices[0]["finish_reason"]
                if item.get("usage"):
                    usage = (item["usage"].get("prompt_tokens"), item["usage"].get("completion_tokens"))
                if item.get("timings"):
                    engine_timings = item["timings"]
            if not isinstance(text, str):
                raise ValueError("invalid streamed content")
            if text:
                last = time.perf_counter()
                if first is None:
                    first = last
                chunks.append(text)
            if done:
                break
        end = time.perf_counter()
        if not done or usage is None or finish is None:
            raise RuntimeError(f"{name}: incomplete stream (done={done}, visible_content={first is not None}, "
                               f"usage_present={usage is not None}, finish_present={finish is not None})")
        # A fully cached prompt may have zero newly evaluated tokens (Ollama).
        prompt_tokens = usage[0]
        if prompt_tokens is not None and (type(prompt_tokens) is not int or prompt_tokens < 0):
            raise ValueError(f"{name}: invalid reported prompt token count")
        output_tokens = usage[1]
        if output_tokens is not None and (type(output_tokens) is not int or output_tokens < 0):
            raise ValueError(f"{name}: invalid reported output token count")
        if output_tokens is not None and output_tokens > max_tokens:
            raise ValueError("engine exceeded requested token budget")
        return {"ttft_ms": (first-start)*1000 if first is not None else None,
                "visible_output": first is not None, "e2e_ms": (end-start)*1000,
                "prompt_tokens_reported": prompt_tokens,
                "prompt_count_semantics": "newly_evaluated" if name == "ollama" else "server_reported_total",
                "output_tokens": output_tokens,
                "e2e_output_tokens_s": output_tokens/max(end-start, 1e-12) if output_tokens is not None else None,
                "stream_decode_tokens_s_estimate": (output_tokens-1)/(last-first)
                    if output_tokens is not None and output_tokens > 1 and first is not None and last > first else None,
                "finish_reason": finish, "output_sha256": digest("".join(chunks)),
                "engine_timings_raw": engine_timings}
    finally:
        connection.close()

def validate_config(config):
    if not isinstance(config["engines"], list) or not config["engines"]:
        raise ValueError("empty engine list")
    if len(config["engines"]) > 4:
        raise ValueError("too many engines")
    seen = set()
    for e in config["engines"]:
        if e["name"] not in ENGINES or e["name"] in seen:
            raise ValueError("unknown or duplicate engine")
        seen.add(e["name"])
        for field in ("version", "model", "model_revision", "weights_sha256", "tokenizer_sha256",
                      "quantization", "backend", "device", "launch_config", "license"):
            if not isinstance(e.get(field), str) or not e[field].strip():
                raise ValueError(f"missing engine metadata: {field}")
        for field in ("weights_sha256", "tokenizer_sha256"):
            if len(e[field]) != 64 or any(c not in "0123456789abcdef" for c in e[field]):
                raise ValueError(f"invalid {field}")
        if positive_int(e["context"], "context") > 262144:
            raise ValueError("context exceeds benchmark limit")
    if not isinstance(config["hardware"], str) or not config["hardware"].strip():
        raise ValueError("hardware description required")
    if not isinstance(config["cache_policy"], str) or not config["cache_policy"].strip():
        raise ValueError("cache policy required")
    return seen

def metric(samples, key, aggregate):
    values = [s[key] for s in samples if s[key] is not None]
    return aggregate(values) if values else None

def matching(engines, results):
    fields = ("model_revision", "weights_sha256", "tokenizer_sha256", "quantization", "context", "device")
    mismatches = [field for field in fields if len({engine[field] for engine in engines}) > 1]
    checks = []
    for index in sorted({row["prompt_index"] for row in results}):
        rows = [row for row in results if row["prompt_index"] == index]
        samples = [s for row in rows for s in row["samples"]]
        visible = all(s["visible_output"] for s in samples)
        counts = {s["output_tokens"] for s in samples}
        checks.append({"prompt_index": index, "visible": visible,
                       "matching_outputs": visible and len({s["output_sha256"] for s in samples}) == 1,
                       "matching_token_counts": len(counts) == 1 and None not in counts and 0 not in counts,
                       "matching_stops": len({s["finish_reason"] for s in samples}) == 1
                                         and all(s["finish_reason"] != "unspecified" for s in samples)})
    return {"multiple_engines": len(engines) > 1, "metadata_differences": mismatches,
            "warm_prompt_checks": checks}


def compare(config, prompts, repetitions, max_tokens, timeout):
    seen = validate_config(config)
    if type(repetitions) is not int or not 1 <= repetitions <= 100 or not 1 <= max_tokens <= 2048 or not 1 <= timeout <= 600:
        raise ValueError("benchmark bounds")
    if not 1 <= len(prompts) <= 16 or any(not isinstance(p, str) or not p or len(p) > 262144 for p in prompts):
        raise ValueError("invalid prompts")
    results = []
    for engine in config["engines"]:
        for index, prompt in enumerate(prompts):
            # Warm-up separate from timed samples. Not a cold-cache benchmark.
            try:
                first_request = generate(engine, prompt, max_tokens, timeout)
                samples = [generate(engine, prompt, max_tokens, timeout) for _ in range(repetitions)]
            except Exception as exc:
                raise RuntimeError(f"{engine['name']} prompt {index}: {exc}") from exc
            results.append({"engine": engine["name"], "prompt_index": index,
                "prompt_sha256": digest(prompt), "samples": samples,
                "first_request": first_request,
                "ttft_samples": sum(s["ttft_ms"] is not None for s in samples),
                "decode_samples": sum(s["stream_decode_tokens_s_estimate"] is not None for s in samples),
                "decode_tokens_s_estimate_p50": metric(samples, "stream_decode_tokens_s_estimate", statistics.median),
                "ttft_p99_ms": metric(samples, "ttft_ms", lambda x: percentile(x, .99)),
                "e2e_p99_ms": percentile([s["e2e_ms"] for s in samples], .99),
                "visible_output_samples": sum(s["visible_output"] for s in samples),
                "known_output_token_samples": sum(s["output_tokens"] is not None for s in samples),
                "ttft_p50_ms": metric(samples, "ttft_ms", statistics.median),
                "ttft_p95_ms": metric(samples, "ttft_ms", lambda x: percentile(x, .95)),
                "e2e_p50_ms": statistics.median(s["e2e_ms"] for s in samples),
                "e2e_p95_ms": percentile([s["e2e_ms"] for s in samples], .95),
                "e2e_output_tokens_s_p50": metric(samples, "e2e_output_tokens_s", statistics.median)})
    missing = sorted(ENGINES - seen)
    # Metadata is operator supplied, not attested by server. No automatic
    # speedup claim: tokenization, quality, actual device and cache state
    # require independent verification even for identical declared hashes.
    return {"schema": 1, "classification": "exploratory_unqualified",
            "matching": matching(config["engines"], results),
            "first_request_cache_verified": False, "tail_method": "nearest_rank",
            "ranking_eligible": False, "missing_engines": missing,
            "cache_mode": "warm", "hardware": config["hardware"],
            "cache_policy": config["cache_policy"], "host": platform.platform(),
            "architecture": platform.machine(), "repetitions": repetitions,
            "max_tokens": max_tokens, "engines": config["engines"], "results": results}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--prompts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    prompts = json.loads(args.prompts.read_text(encoding="utf-8"))
    report = compare(config, prompts, args.repetitions, args.max_tokens, args.timeout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
