#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Compare supported printable ASCII prompts with the pinned local llama.cpp server."""
import json
import subprocess
import sys
import urllib.request

def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: tokenizer_parity.py TOKENIZER MODEL")
    prompts = ["Hello world", "The capital of Italy is", "It's a test.",
               "Numbers 123 and 42", "  spaced  text ", "Hello, AI!"]
    rows = []
    for prompt in prompts:
        ours = [int(x) for x in subprocess.check_output(
            [sys.argv[1], sys.argv[2], "encode"], input=prompt.encode("ascii"), timeout=30).split()]
        req = urllib.request.Request("http://127.0.0.1:8080/tokenize",
            data=json.dumps({"content": prompt, "add_special": True, "parse_special": False}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as response:
            theirs = json.loads(response.read(1024 * 1024))["tokens"]
        rows.append({"prompt": prompt, "strato": ours, "llama_cpp": theirs, "equal": ours == theirs})
    passed = all(row["equal"] for row in rows)
    print(json.dumps({"scope": "restricted ASCII tokenizer parity", "passed": passed, "cases": rows}, indent=2))
    if not passed:
        raise SystemExit("Tokenizer parity failed")
if __name__ == "__main__":
    main()
