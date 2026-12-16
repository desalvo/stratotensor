#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Compare bounded UTF-8 prompts with the pinned local llama.cpp server."""
import json
import subprocess
import sys
import urllib.request

def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: tokenizer_parity.py TOKENIZER MODEL")
    prompts = ["Hello world", "The capital of Italy is", "It's a test.",
               "Numbers 123 and 42", "  spaced  text ", "Hello, AI!",
               "Il caffè è già pronto.", "L'été à Paris, déjà!",
               "¿Dónde está el café?", "Grüße aus München.",
               "first line\nsecond line", "a\t b\r\n c", "café 123!",
               "a\u00a0b"]
    rows = []
    for prompt in prompts:
        local = subprocess.run([sys.argv[1], sys.argv[2], "encode"],
                               input=prompt.encode("utf-8"), capture_output=True, timeout=30)
        ours = [int(x) for x in local.stdout.split()] if local.returncode == 0 else None
        req = urllib.request.Request("http://127.0.0.1:8080/tokenize",
            data=json.dumps({"content": prompt, "add_special": True, "parse_special": False}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as response:
            theirs = json.loads(response.read(1024 * 1024))["tokens"]
        row = {"prompt": prompt, "strato": ours, "llama_cpp": theirs, "equal": ours == theirs}
        if local.returncode != 0:
            row["local_error"] = local.stderr.decode("utf-8", errors="replace")[:2000]
        rows.append(row)
    passed = all(row["equal"] for row in rows)
    print(json.dumps({"scope": "bounded UTF-8 tokenizer parity (UCD 15.0.0)", "passed": passed, "cases": rows}, indent=2))
    if not passed:
        raise SystemExit("Tokenizer parity failed")
if __name__ == "__main__":
    main()
