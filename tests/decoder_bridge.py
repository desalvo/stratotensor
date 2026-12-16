#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual Rust GGUF -> C++ decoder bridge without external weights."""
import json
import pathlib
import struct
import subprocess
import sys
import tempfile

def fixture(path):
    def u32(x): return struct.pack("<I", x)
    def u64(x): return struct.pack("<Q", x)
    def string(x):
        b = x.encode()
        return u64(len(b)) + b
    metadata = [("general.architecture", 8, string("llama"))]
    for key, value in {
        "embedding_length": 4, "attention.head_count": 1,
        "attention.head_count_kv": 1, "block_count": 1,
        "feed_forward_length": 4, "context_length": 8,
        "rope.dimension_count": 4,
    }.items():
        metadata.append(("llama." + key, 4, u32(value)))
    metadata.append(("llama.attention.layer_norm_rms_epsilon", 6, struct.pack("<f", 1e-5)))
    alphabet = []
    next_code = 256
    for b in range(256):
        if 33 <= b <= 126 or 161 <= b <= 172 or 174 <= b <= 255:
            alphabet.append(chr(b))
        else:
            alphabet.append(chr(next_code))
            next_code += 1
    metadata += [
        ("tokenizer.ggml.model", 8, string("gpt2")),
        ("tokenizer.ggml.pre", 8, string("gpt-2")),
        ("tokenizer.ggml.tokens", 9, u32(8) + u64(256) + b"".join(map(string, alphabet))),
        ("tokenizer.ggml.token_type", 9, u32(5) + u64(256) + u32(1) * 256),
        ("tokenizer.ggml.merges", 9, u32(8) + u64(0)),
    ]
    tensors = [
        ("token_embd.weight", [4, 256], [float((i == 1 and j == 0) or (i == 65 and j == 1)) for i in range(256) for j in range(4)]),
        ("output_norm.weight", [4], [1.] * 4),
    ]
    for suffix in ("attn_norm", "attn_q", "attn_k", "attn_v", "attn_output",
                   "ffn_norm", "ffn_gate", "ffn_up", "ffn_down"):
        norm = suffix.endswith("norm")
        tensors.append(("blk.0." + suffix + ".weight", [4] if norm else [4, 4],
                        [1.] * 4 if norm else [0.] * 16))
    directory = bytearray(b"GGUF" + u32(3) + u64(len(tensors)) + u64(len(metadata)))
    for key, typ, val in metadata:
        directory += string(key) + u32(typ) + val
    payload = bytearray()
    for name, dims, vals in tensors:
        directory += string(name) + u32(len(dims)) + b"".join(u64(d) for d in dims) + u32(0) + u64(len(payload))
        payload += struct.pack("<" + "f" * len(vals), *vals)
        payload += bytes((-len(payload)) % 32)
    directory += bytes((-len(directory)) % 32)
    path.write_bytes(directory + payload)

def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: decoder_bridge.py EXPORTER DECODER")
    exporter, decoder = map(lambda p: str(pathlib.Path(p).resolve()), sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        model = pathlib.Path(tmp) / "tiny.gguf"
        ref = pathlib.Path(tmp) / "tiny.bin"
        fixture(model)
        with ref.open("wb") as out:
            subprocess.run([exporter, str(model), "8"], stdout=out, check=True, timeout=30)
        result = json.loads(subprocess.check_output([decoder, str(ref), "3", "1"], timeout=30))
        assert result["tokens"] == [1, 1, 1], result
        for args in ([decoder, str(ref), "9", "1"], [decoder, str(ref), "1", "999"],
                     [exporter, str(model), "9"]):
            assert subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30).returncode != 0
        runner = pathlib.Path(__file__).resolve().parents[1] / "tools/reference_text.py"
        text_result = json.loads(subprocess.check_output(
            [sys.executable, str(runner), str(model), "--rust-bin", str(pathlib.Path(exporter).parent),
             "--decoder", decoder, "--context", "8", "--new-tokens", "3"], input=b"A", timeout=60))
        assert text_result["tokens"] == [65, 65, 65] and text_result["text"] == "AAA", text_result
        ref.write_bytes(ref.read_bytes()[:-1])
        assert subprocess.run([decoder, str(ref), "1", "1"], capture_output=True, timeout=30).returncode != 0
        print("GGUF to native decoder bridge: synthetic reference passed")
if __name__ == "__main__":
    main()
