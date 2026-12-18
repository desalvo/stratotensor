#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Experimental offline text reference, not a production inference service."""
import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
from chat_messages import MAX_JSON, load_frame
from packed_options import packed_args, verify_hip_result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=pathlib.Path)
    parser.add_argument("--rust-bin", type=pathlib.Path, required=True)
    parser.add_argument("--decoder", type=pathlib.Path, required=True)
    parser.add_argument("--context", type=int, default=128)
    parser.add_argument("--new-tokens", type=int, default=16)
    parser.add_argument("--packed", action="store_true", help="retain GGML packed weight storage")
    parser.add_argument("--packed-kernel", choices=["scalar", "avx2", "hip"], help="explicit packed kernel; default scalar")
    parser.add_argument("--plan",choices=["serial","block","draft","layered","digit8","digit16","digit16-draft","digit16-activation"])
    parser.add_argument("--threads",type=int)
    parser.add_argument("--hip-device", type=int)
    parser.add_argument("--hip-budget-mib", type=int)
    parser.add_argument("--chatml", action="store_true", help="explicit SmolLM ChatML; read JSON messages via stdin")
    a = parser.parse_args()
    try:
        if a.packed_kernel is not None and not a.packed:
            raise ValueError("--packed-kernel requires --packed")
        backend_args = packed_args(a.packed, a.packed_kernel or "scalar", a.hip_device, a.hip_budget_mib)
        if a.plan is not None or a.threads is not None:
            if not a.packed or a.packed_kernel=="hip":
                raise ValueError("execution plans require a packed CPU model")
            threads=1 if a.threads is None else a.threads
            if not 1<=threads<=8 or ((a.plan or "serial")=="serial" and threads!=1):
                raise ValueError("use 1..8 threads for CPU plans and 1 for serial")
            backend_args.extend(["--plan="+(a.plan or "serial"),"--threads="+str(threads)])
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= a.context <= 4096 or not 1 <= a.new_tokens < a.context:
        parser.error("invalid reference context or generation budget")
    model = str(a.model.resolve(strict=True))
    tokenizer = str((a.rust_bin / "strato-tokenize").resolve(strict=True))
    exporter = str((a.rust_bin / "strato-export-decoder").resolve(strict=True))
    decoder = str(a.decoder.resolve(strict=True))
    if a.chatml:
        try:
            prompt = load_frame(sys.stdin.buffer.read(MAX_JSON + 1))
        except (ValueError, RecursionError) as error:
            parser.error(str(error))
        operation = "chatml"
    else:
        prompt = sys.stdin.buffer.read(16385)
        if not prompt or len(prompt) > 16384:
            parser.error("prompt must contain 1..16384 bytes")
        operation = "encode"
    ids = subprocess.check_output([tokenizer, model, operation], input=prompt, timeout=30).split()
    if not ids or len(ids) + a.new_tokens > a.context:
        parser.error("prompt and generation exceed context")
    meta = json.loads(subprocess.check_output([tokenizer, model, "info"], timeout=30))
    args = [] if meta["eos"] is None else ["--eos=" + str(meta["eos"])]
    args.extend(backend_args)
    with tempfile.TemporaryDirectory(prefix="strato-reference-") as tmp:
        ref = pathlib.Path(tmp) / "reference.bin"
        with ref.open("xb") as out:
            subprocess.run([exporter, model, str(a.context), *(["--packed"] if a.packed else [])], stdout=out, check=True, timeout=180)
        result = json.loads(subprocess.check_output(
            [decoder, str(ref), str(a.new_tokens), *args, *(x.decode("ascii") for x in ids)], timeout=600))
    hip_info = verify_hip_result(result, a.hip_device, a.hip_budget_mib) if a.packed_kernel == "hip" else {}
    tokens = result["tokens"]
    if not isinstance(tokens, list) or not 1 <= len(tokens) <= a.new_tokens or any(type(t) is not int or t < 0 for t in tokens):
        raise RuntimeError("invalid native decoder response")
    decoded = subprocess.check_output([tokenizer, model, "decode"],
        input=" ".join(map(str, tokens)).encode("ascii"), timeout=30)
    # A finite token limit may end inside a UTF-8 byte sequence. Keep IDs and
    # replacement characters explicit in the report rather than losing bytes.
    print(json.dumps({"backend": result["backend"], "prompt_format": "smollm-chatml" if a.chatml else "raw-text", "prompt_tokens": len(ids), "prompt_token_ids": [int(x) for x in ids],
        "packed_kernel": result["packed_kernel"],
        "tokens": tokens, "text": decoded.decode("utf-8", errors="replace"),
        "weight_payload_bytes": result["weight_payload_bytes"],
        "kv_payload_bytes": result["kv_payload_bytes"],
        "load_and_generate_seconds": result["load_and_generate_seconds"],
        "load_seconds": result["load_seconds"],
        "prefill_and_generate_seconds": result["prefill_and_generate_seconds"],
        **{k:result[k] for k in ("plan","threads","first_token_seconds","decode_seconds","prefill_blocks","decode_blocks",
                                 "proposed","accepted","probe_rejections","pruned_heads","bridges","bridge_accepts",
                                 "index_bytes","screened_rows","refined_rows") if k in result},
        "classification": "unqualified-reference", **hip_info}, ensure_ascii=True))

if __name__ == "__main__":
    main()
