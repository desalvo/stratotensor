# SPDX-License-Identifier: EUPL-1.2
"""Exercise the shipped worker on a tiny synthetic hybrid MoE without a GPU or downloads."""
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile


def fixture(path):
    def string(s):
        return struct.pack("<Q", len(s.encode())) + s.encode()

    def field(v, key=""):
        if isinstance(v, str):
            return struct.pack("<I", 8) + string(v)
        if isinstance(v, list):
            tag = 8 if isinstance(v[0], str) else 5 if key.endswith("token_type") else 4
            return struct.pack("<IIQ", 9, tag, len(v)) + b"".join(field(x)[4:] for x in v)
        if isinstance(v, float):
            return struct.pack("<If", 6, v)
        return struct.pack("<II", 4, v)

    # Single-byte BPE vocabulary. The synthetic output is never scored as natural language.
    plain = set(range(33,127)) | set(range(161,173)) | set(range(174,256))
    remap = iter(range(256,512))
    vocab = [chr(i if i in plain else next(remap)) for i in range(256)]
    vocab += ["<|im_start|>", "<|im_end|>", "<think>", "</think>", "aa"]
    meta = {"general.architecture":"qwen4exp", "general.name":"StratoTensor synthetic MoE",
            "tokenizer.ggml.model":"gpt2", "tokenizer.ggml.pre":"qwen2",
            "tokenizer.ggml.tokens":vocab, "tokenizer.ggml.token_type":[1]*256+[3]*4+[1],
            "tokenizer.ggml.merges":["a a"], "tokenizer.ggml.eos_token_id":257,
            "tokenizer.ggml.bos_token_id":256}
    config = {"context_length":4096, "embedding_length":64, "block_count":2,
              "attention.head_count":2, "attention.head_count_kv":1,
              "attention.layer_norm_rms_epsilon":1e-5, "feed_forward_length":128,
              "expert_count":4, "expert_used_count":2, "expert_feed_forward_length":64,
              "expert_shared_feed_forward_length":64, "full_attention_interval":2,
              "rope.dimension_sections":[8,4,4,0], "ssm.conv_kernel":4, "ssm.inner_size":64,
              "ssm.state_size":32, "ssm.time_step_rank":2, "ssm.group_count":2,
              "hyper_connection.count":2, "hyper_connection.low_rank":8,
              "attention.indexer.head_count":2, "attention.indexer.key_length":32,
              "attention.indexer.top_k":32, "attention.compress_ratios":[0,4]}
    meta.update({"qwen4exp."+k:v for k,v in config.items()})
    tensors = {"token_embd":(64,len(vocab)), "output":(64,len(vocab)), "output_hc_norm":(64,2),
               "output_hc_down":(128,8), "output_hc_up":(8,128)}
    for layer in ("blk.0.", "blk.1."):
        for block in ("hc_attn_", "hc_ffn_"):
            tensors[layer+block+"norm"] = (64,2)
            tensors[layer+block+"up"] = (8,128)
            tensors[layer+block+"down_inject"] = (128,10)
        tensors[layer+"ffn_gate_inp"] = (64,4)
        tensors[layer+"ffn_gate_inp_shexp"] = (64,)
        for mat in ("gate", "down", "up"):
            tensors[layer+"ffn_"+mat+"_exps"] = (64,64,4)
            tensors[layer+"ffn_"+mat+"_shexp"] = (64,64)
    tensors.update({"blk.0.attn_qkv_gate":(64,256), "blk.0.ssm_conv1d":(4,192),
                    "blk.0.ssm_dt.bias":(2,), "blk.0.ssm_a":(2,), "blk.0.ssm_beta_alpha":(64,4),
                    "blk.0.ssm_norm":(32,), "blk.0.ssm_out":(64,64),
                    "blk.1.attn_q":(64,128), "blk.1.attn_k":(64,32), "blk.1.attn_v":(64,32),
                    "blk.1.attn_output":(64,64), "blk.1.attn_q_norm":(32,), "blk.1.attn_k_norm":(32,),
                    "blk.1.indexer.q_proj":(64,64), "blk.1.indexer.k_proj":(64,32),
                    "blk.1.indexer.q_norm":(32,), "blk.1.indexer.k_norm":(32,)})
    header = bytearray(struct.pack("<4sIQQ", b"GGUF",3,len(tensors),len(meta)))
    for k,v in meta.items():
        header += string(k) + field(v,k)
    data = bytearray()
    rng = random.Random(42)
    for k,shape in tensors.items():
        name = k if k.endswith((".bias","ssm_a")) else k+".weight"
        header += string(name) + struct.pack("<I"+"Q"*len(shape)+"IQ",len(shape),*shape,0,len(data))
        count = math.prod(shape)
        values = [1.0]*count if "norm" in k else [rng.uniform(-.08,.08) for _ in range(count)]
        if k=="output":
            values[:32*64] = [0.]*(32*64)
            values[127*64:] = [0.]*((len(vocab)-127)*64)
        data += struct.pack("<%df"%count,*values)
        data += bytes(-len(data)%32)
    path.write_bytes(header+bytes(-len(header)%32)+data)


def check(worker):
    with tempfile.TemporaryDirectory() as work:
        model = Path(work)/"tiny.gguf"
        fixture(model)
        def request(text):
            body = b"STRCHAT1"+struct.pack("<I",2)
            for role,content in enumerate((b"Be brief",text)):
                body += struct.pack("<BI",role,len(content))+content
            return f"8 {len(body)}\n".encode()+body

        short = request(b"What is the next integer after 73?")
        long = request(b"Compare these rows. "+b"Record 123. "*55+b"Summarize.")
        invalid = request(b"invalid").replace(b"STRCHAT1",b"STRCHAT2")
        reference = {}
        for mode in ("0","1","verify"):
            env = dict(os.environ, STRATO_GGML_GREEDY=mode, STRATO_GGML_LOOKAHEAD="1",
                       STRATO_GGML_WARMUP="1", STRATO_GGML_KV="default")
            proc = subprocess.run([worker,"--cpu-check",model,"2"],cwd=work,env=env,
                                  input=short+invalid+long+short,stdout=subprocess.PIPE,timeout=90,check=True)
            ready, first, rejected, extended, second = map(json.loads,proc.stdout.splitlines())
            assert ready["device"]=="CPU" and ready["qwen4MoE"] and not ready["prefix"]
            assert (ready["activeExperts"],ready["expertCount"]) == (2,4)
            assert rejected == {"error":"context"} and extended["prompt"]>512
            for record in (first,extended,second):
                assert record["generated"]==8 and record["hex"] and record["prompt"]>32
                assert not record["reused"] and not record["lookahead"] and record["passes"]==7
                assert record["selection"]=={"0":"host","1":"graph","verify":"verify"}[mode]
                assert reference.setdefault(record["prompt"],record["hex"]) == record["hex"]
        assert len(reference)==2
        # One decision leaves the entire evaluated state at the prompt boundary.
        # Extend it with an assistant turn. Changing only the owner must clear it.
        def turn(scope, follow=False):
            parts = [b"Be brief",b"What is the next integer after 73?"]
            if follow:
                parts.extend([b"74", b"What comes after it?"])
            frame = b"STRCHAT1"+struct.pack("<I",len(parts))
            for role,content in zip((0,1,2,1),parts):
                frame += struct.pack("<BI",role,len(content))+content
            return f"1 {len(frame)} {scope}\n".encode()+frame
        a,b = "a"*64,"b"*64
        env.update(STRATO_GGML_F16_FLASH="1", STRATO_GGML_MOE_CONTINUE="1")
        proc = subprocess.run([worker,"--cpu-check",model,"2"],cwd=work,env=env,
                              input=turn(a)+turn(a,True)+turn(a)+turn(b,True),
                              stdout=subprocess.PIPE,timeout=90,check=True)
        ready,first,hot,second,cold = map(json.loads,proc.stdout.splitlines())
        assert ready["continuation"] and not ready["prefix"]
        assert hot["reused"]==first["prompt"]>0 and hot["prompt"]>hot["reused"]
        assert not first["reused"] and not second["reused"] and not cold["reused"]
        assert hot["hex"]==cold["hex"] and hot["generated"]==cold["generated"]==1
        print("Verified append-only Qwen4 hybrid continuation and isolation on CPU", flush=True)
        print("Verified synthetic Qwen4 hybrid MoE top-2/4, short/long/short on host, graph and verify", flush=True)


if __name__=="__main__":
    check(Path(sys.argv[1]).resolve())
