#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual Rust GGUF -> C++ decoder bridge without external weights."""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys
import tempfile

def fixture(path, quantized=False, chat=False, cycle=None, *, chat_context=64):
    def u32(x): return struct.pack("<I", x)
    def u64(x): return struct.pack("<Q", x)
    def string(x):
        b = x.encode()
        return u64(len(b)) + b
    h = 32 if quantized else 4
    metadata = [("general.architecture", 8, string("llama"))]
    for key, value in {
        "embedding_length": h, "attention.head_count": 1,
        "attention.head_count_kv": 1, "block_count": 1,
        "feed_forward_length": h, "context_length": chat_context if chat else 8,
        "rope.dimension_count": h,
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
    tokens = alphabet + (["<|im_start|>", "<|im_end|>"] if chat else [])
    kinds = [1] * 256 + ([3, 3] if chat else [])
    if chat:
        metadata.append(("tokenizer.ggml.eos_token_id", 4, u32(257)))
    metadata += [
        ("tokenizer.ggml.model", 8, string("gpt2")),
        ("tokenizer.ggml.pre", 8, string("smollm" if chat else "gpt-2")),
        ("tokenizer.ggml.tokens", 9, u32(8) + u64(len(tokens)) + b"".join(map(string, tokens))),
        ("tokenizer.ggml.token_type", 9, u32(5) + u64(len(kinds)) + b"".join(map(u32,kinds))),
        ("tokenizer.ggml.merges", 9, u32(8) + u64(0)),
    ]
    tensors = [
        ("token_embd.weight", [h, len(tokens)], [float((i == 1 and j == 0) or (i == 65 and j == 1)) for i in range(len(tokens)) for j in range(h)]),
        ("output_norm.weight", [h], [1.] * h),
    ]
    for suffix in ("attn_norm", "attn_q", "attn_k", "attn_v", "attn_output",
                   "ffn_norm", "ffn_gate", "ffn_up", "ffn_down"):
        norm = suffix.endswith("norm")
        tensors.append(("blk.0." + suffix + ".weight", [h] if norm else [h, h],
                        [1.] * h if norm else [0.] * (h*h)))
    if cycle is not None:
        # A controlled next-symbol transition table for decoder tests. The
        # input embedding selects a column and the output maps it to a token.
        assert quantized and 1 <= len(cycle) <= h and len(set(cycle)) == len(cycle)
        inp = [0.] * (h*len(tokens))
        out = inp.copy()
        for j, symbol in enumerate(cycle):
            inp[h*symbol + j] = 1.
            out[h*cycle[(j+1) % len(cycle)]+j] = 1.
        tensors[0] = ("token_embd.weight",[h,len(tokens)],inp)
        tensors.append(("output.weight",[h,len(tokens)],out))
    directory = bytearray(b"GGUF" + u32(3) + u64(len(tensors)) + u64(len(metadata)))
    for key, typ, val in metadata:
        directory += string(key) + u32(typ) + val
    payload = bytearray()
    for name, dims, vals in tensors:
        kind = 2 if quantized and len(dims) == 2 else 0
        directory += string(name) + u32(len(dims)) + b"".join(u64(d) for d in dims) + u32(kind) + u64(len(payload))
        if kind == 2:
            for i in range(0, len(vals), 32):
                q = [int(x) + 8 for x in vals[i:i+32]]
                payload += struct.pack("<e", 1.) + bytes(q[j] | (q[j+16] << 4) for j in range(16))
        else:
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
        fixture(model, quantized=True)
        for packed in (False, True):
            with ref.open("wb") as out:
                subprocess.run([exporter, str(model), "8", *(["--packed"] if packed else [])],
                               stdout=out, check=True, timeout=30)
            result = json.loads(subprocess.check_output([decoder, str(ref), "3", "65"], timeout=30))
            assert result["tokens"] == [65, 65, 65], result
            assert result["load_seconds"] >= 0 and result["prefill_and_generate_seconds"] >= 0
            assert result["packed_kernel"] == ("scalar" if packed else None)
            if packed:
                assert result["backend"] == "cpu-ggml-packed-reference"
                assert result["weight_payload_bytes"] < fp32_bytes / 3
                capabilities = json.loads(subprocess.check_output([decoder, "--packed-kernels"], timeout=30))
                if capabilities["avx2"]:
                    candidate = json.loads(subprocess.check_output(
                        [decoder, str(ref), "3", "--packed-kernel=avx2", "65"], timeout=30))
                    assert candidate["packed_kernel"] == "avx2" and candidate["tokens"] == result["tokens"]
                    assert candidate["weight_payload_bytes"] == result["weight_payload_bytes"]
                for option in ("--packed-kernel=unknown", "--packed-kernel=scalar --packed-kernel=scalar"):
                    assert subprocess.run([decoder, str(ref), "1", *option.split(), "65"],
                                          capture_output=True, timeout=30).returncode != 0
            else:
                fp32_bytes = result["weight_payload_bytes"]
                assert subprocess.run([decoder, str(ref), "1", "--packed-kernel=scalar", "65"],
                                      capture_output=True, timeout=30).returncode != 0
        sys.path.insert(0, str(runner.parent))
        from chat_messages import pack_messages
        messages = [{"role":"system","content":"Rules"},{"role":"user","content":"Caffè?"}]
        frame = pack_messages(messages)
        tok = str(pathlib.Path(exporter).parent / "strato-tokenize")
        # A base tokenizer without special ChatML IDs must refuse the mode.
        assert subprocess.run([tok, str(model), "chatml"], input=frame, capture_output=True, timeout=30).returncode != 0
        fixture(model, chat=True)
        expected = [256, *b"system\nRules", 257, 10, 256, *"user\nCaffè?".encode(), 257, 10, 256, *b"assistant\n"]
        ids = subprocess.check_output([tok, str(model), "chatml"], input=frame, timeout=30)
        assert [int(x) for x in ids.split()] == expected
        from reference_service import Tokenizer
        resident = Tokenizer(tok,model,30)
        try:
            assert resident.request("chatml",frame).split()==ids.split()
            assert resident.request("encode",b"AB\n")==b"65 66 10"
            assert resident.request("decode",b"65 0 10 66")==b"A\x00\nB"
            try:
                resident.request("chatml",frame[:-1])
            except subprocess.CalledProcessError:
                pass
            else:
                raise AssertionError("invalid ChatML accepted")
            assert resident.request("chatml",frame).split()==ids.split()
        finally:
            resident.close()
        for bad in [frame[:-1], frame+b"extra", b"broken frame"]:
            assert subprocess.run([tok, str(model), "chatml"], input=bad, capture_output=True, timeout=30).returncode != 0
        # The raw text operation never interprets marker spellings as control IDs.
        raw = subprocess.check_output([tok, str(model), "encode"], input=b"<|im_start|>", timeout=30)
        assert [int(x) for x in raw.split()] == list(b"<|im_start|>")
        chat_result = json.loads(subprocess.check_output(
            [sys.executable, str(runner), str(model), "--rust-bin", str(pathlib.Path(exporter).parent),
             "--decoder", decoder, "--context", "64", "--new-tokens", "3", "--chatml"],
            input=json.dumps(messages).encode(), timeout=60))
        assert chat_result["prompt_token_ids"] == expected and chat_result["prompt_format"] == "smollm-chatml"
        assert 1 <= len(chat_result["tokens"]) <= 3
        from reference_service import ResidentModel
        digest = hashlib.sha256(model.read_bytes()).hexdigest()
        with ResidentModel(model, digest, pathlib.Path(exporter).parent, decoder,
                           context=64, packed=True, timeout=30) as engine:
            first = engine.generate("encode", b"A", 3)
            other = engine.generate("encode", b"\x01", 3)
            chat = engine.generate("chatml", frame, 3)
            repeat = engine.generate("encode", b"A", 3)
            assert first["tokens"] == repeat["tokens"] == [65,65,65]
            assert other["tokens"] == [1,1,1]
            assert chat["prompt_token_ids"] == expected
            import threading
            events=[]
            streamed=engine.stream("encode",b"A",3,events.append,threading.Event())
            assert [x["token_id"] for x in events]==first["tokens"]
            assert events[-1]["text"]==first["text"] and streamed["finish_reason"]==first["finish_reason"]
            stop=threading.Event()
            def cancel_after_first(event):
                stop.set()
            result=engine.stream("encode",b"\x01",3,cancel_after_first,stop)
            assert result["finish_reason"]=="cancelled" and result["native_generated_tokens"]==1
            assert engine.generate("encode",b"A",3)["tokens"]==first["tokens"]
            assert all(x["resident"] and x["load_seconds"] == 0 for x in (first,other,chat,repeat))
        assert not engine.alive
        print("GGUF to native decoder bridge: synthetic FP32, Q4_0, ChatML and resident reference passed")
if __name__ == "__main__":
    main()
