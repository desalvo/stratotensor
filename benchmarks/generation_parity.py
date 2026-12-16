#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Strict eight-token greedy smoke against pinned llama.cpp, not logits/quality qualification."""
import json
from pathlib import Path
import sys
import urllib.request


def main():
    directory = Path(sys.argv[1])
    def read(name):
        return json.loads((directory / name).read_text())
    native = read("strato-reference-text.json")
    packed = read("strato-packed-text.json")
    caps = read("strato-packed-capabilities.json")
    candidate = read("strato-packed-avx2-text.json") if caps["avx2"] else None
    ids = native["prompt_token_ids"]
    assert ids == packed["prompt_token_ids"]
    assert len(ids) == native["prompt_tokens"] and all(type(i) is int and i >= 0 for i in ids)
    req = urllib.request.Request("http://127.0.0.1:8080/completion", data=json.dumps({
        "prompt": ids, "n_predict": 8, "temperature": 0.0, "top_k": 1,
        "top_p": 1.0, "min_p": 0.0, "repeat_penalty": 1.0,
        "presence_penalty": 0.0, "frequency_penalty": 0.0,
        "cache_prompt": False, "stream": False, "return_tokens": True,
    }).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as response:
        external = json.loads(response.read(4 * 1024 * 1024))
    tokens = external["tokens"]
    assert isinstance(tokens, list) and 1 <= len(tokens) <= 8
    assert all(type(t) is int and t >= 0 for t in tokens)
    report = {
        "classification": "single-prompt-external-greedy-smoke",
        "prompt_token_ids": ids,
        "fp32_reference": native, "packed_scalar": packed,
        "packed_avx2": candidate if candidate is not None else "unavailable on runner",
        "llama_cpp": {"tokens": tokens, "content": external["content"]},
        "internal_equal": native["tokens"] == packed["tokens"] and (
            candidate is None or (candidate["prompt_token_ids"] == ids and candidate["tokens"] == packed["tokens"])),
        "llama_cpp_equal": native["tokens"] == tokens,
    }
    print(json.dumps(report, indent=2))
    if not (report["internal_equal"] and report["llama_cpp_equal"]):
        raise SystemExit("greedy token parity failed (see generation-parity.json)")


if __name__ == "__main__":
    main()
