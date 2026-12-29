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


def bridge(worker, model, env):
    """Use installed Python framing with CPU execution and synthetic proposals."""
    sys.path[:0] = [sys.argv[2]] if len(sys.argv)>2 else [str(Path(__file__).resolve().parents[1]/"tools")]
    from studio_ggml import Direct, PAIRED_MOE
    from reference_service import HipBenchmarkError
    target = object.__new__(Direct)
    target.__dict__.update(name=PAIRED_MOE, backend="cpu-check", tile=512, text_draft=True, routing={},
                           prefix_capable=False, audit=(512,False), moe=True, kv="default", selection="verify",
                           lookahead=False, sampling="verify", warmup=0, tmp=tempfile.TemporaryDirectory())
    target.process = subprocess.Popen([worker,"--cpu-check",model,"2"],env=env,stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        ready = target.read(30)
        assert ready["draftReplay"] and ready["draftProtocol"]==3 and ready["draftDiagnostics"]==1
        assert ready["draftRevision"]==2
        target.draft_diagnostics=target.draft_v2=True
        messages = [dict(role="system",content="Be brief"),dict(role="user",content="What is the next integer after 73?")]
        def run(draft=None, policy="sync"):
            return target.complete(PAIRED_MOE,target.backend,messages,24,draft=draft,policy=policy)
        text = run()["text"]
        ids = target.audit_ids
        def wrong():
            return text[:4]+("Z" if text[4]!="Z" else "Y")+text[5:]
        assert run(wrong)["text"]==text and target.audit_ids==ids
        assert target.timings["replayTokens"]==len(ids[0])+4 and target.timings["replayMs"]>0
        assert run(lambda:text)["text"]==text and not target.timings["replayTokens"]
        for proposal,after in (([None]*6,0),([None,text],7),([wrong()],5)):
            pending = iter(proposal)
            assert run(lambda:next(pending),"opportunistic")["text"]==text and target.audit_ids==ids
            assert target.timings["draftAfter"]==after and not target.timings["replayTokens"]
            assert (target.timings["ggmlAccepted"]>0)==(after==7)
        late_error = text[:9]+("Z" if text[9]!="Z" else "Y")+text[10:]
        assert run(lambda:late_error,"opportunistic")["text"]==text and target.audit_ids==ids
        assert target.timings["replayTokens"]==len(ids[0])+9
        # Multiple cumulative pieces, delayed beyond the legacy cutoff,
        # prefix divergence and a rejection after an intervening plain pass.
        for proposal,reason in ((lambda pos: None,None),
                (lambda pos: text if pos and pos>=17 else None,None),
                (lambda pos: wrong() if pos else None,"prefix"),
                (lambda pos: text[:8] if pos==5 else late_error if pos else None,"rejected")):
            assert run(proposal,"stream")["text"]==text and target.audit_ids==ids
            assert target.timings["halted"]==reason
            if reason=="rejected":
                assert target.timings["replayTokens"]==len(ids[0])+9
            elif target.timings["draftAfter"]:
                assert reason=="prefix" or target.timings["draftAfter"]>=17 and target.timings["ggmlAccepted"]>0
        assert run(lambda pos:text[:min(pos+4,24)] if pos else None,"stream")["text"]==text
        assert target.audit_ids==ids and len(target.timings["streamWindows"])>=2
        assert ready["draftAlignment"] is True
        target.draft_alignment=True
        for bad in (False, True):
            def shifted(pos):
                if pos!=9:
                    return None
                return ("Z" if text[5]!="Z" else "Y") + text[6:9] + (late_error if bad else text)[9:12]
            assert run(shifted,"aligned")["text"]==text and target.audit_ids==ids
            assert target.timings["alignedAt"]==9 and target.timings["sourceAfter"]==4
            assert target.timings["ggmlProposed"]==2 and target.timings["ggmlAccepted"]==(0 if bad else 2)
            assert target.timings["replayTokens"]==(len(ids[0])+9 if bad else 0)
        print("Verified streamed proposals, delayed admission and exact hybrid recovery",flush=True)
        # Force both memory bounds on this tiny synthetic CPU model. The real
        # service uses the minimum of live host and cgroup headroom.
        from unittest.mock import patch
        with patch("studio_ggml.snapshot_budget",return_value=0):
            assert run(wrong,"snapshot")["text"]==text and target.audit_ids==ids
            assert target.timings["snapshotLimitBytes"]==0 and target.timings["saveStatus"]=="over-limit"
            assert target.timings["replayTokens"]==len(ids[0])+4
        with patch("studio_ggml.snapshot_budget",return_value=128*1024**2):
            assert run(wrong,"snapshot")["text"]==text and target.audit_ids==ids
            assert target.timings["snapshotLimitBytes"]==128*1024**2
        assert target.timings["savedBytes"]>0 and target.timings["restoredTokens"]==len(ids[0])
        assert target.timings["replayTokens"]==4
        assert target.timings["saveStatus"]=="saved" and target.timings["restoreStatus"]=="restored"
        assert target.timings["requiredBytes"]==target.timings["writtenBytes"]==target.timings["savedBytes"]
        ref=target.complete(PAIRED_MOE,target.backend,messages,64)["text"]
        expected=target.audit_ids
        prefixes=[]
        def align(pos,prefix=None):
            if prefix is not None:
                assert pos==5 and prefix==ref[:5].encode()
                prefixes.append(pos)
            elif pos==5:
                return ("Z" if ref[0]!="Z" else "Y")+ref[1:]
            elif pos==7:
                return ref
        result=target.complete(PAIRED_MOE,target.backend,messages,64,draft=align,policy="realign")
        assert result["text"]==ref and target.audit_ids==expected and prefixes==[5]
        assert target.timings["rebasedAt"]==5 and target.timings["firstCommon"]==0
        assert target.timings["ggmlAccepted"]>0
        # First chunk agrees. A later one diverges before any offer.
        def delayed(pos,prefix=None):
            if prefix is not None:
                assert pos==7 and prefix==ref[:7].encode()
            elif pos==5:
                return ref[:3]
            elif pos==7:
                return ref[:4]+("Z" if ref[4]!="Z" else "Y")+ref[5:10]
            elif pos==9:
                return ref
        result=target.complete(PAIRED_MOE,target.backend,messages,64,draft=delayed,policy="realign")
        assert result["text"]==ref and target.audit_ids==expected
        t=target.timings
        assert (t["firstAt"],t["firstCommon"],t["firstCompared"])==(5,2,2)
        assert (t["rebasedAt"],t["rebaseCommon"],t["rebaseCompared"])==(7,4,7)
        assert t["ggmlAccepted"]>0
        assert run()["text"]==text and target.audit_ids==ids
        print("Verified late drafts, prefix admission, hybrid snapshot restore and subsequent clean request",flush=True)
        original = target.read
        def altered(*args):
            row = original(*args)
            if "replayTokens" in row:
                row["replayTokens"] = 0
            return row
        target.read = altered
        try:
            run(wrong)
        except HipBenchmarkError:
            assert not target.alive
        else:
            raise AssertionError("inconsistent replay receipt accepted")
    finally:
        target.close()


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
        # Exercise the actual recurrent + attention memory on both sides
        # of the tile boundary. Corrupt two different speculative blocks.
        audit = dict(env, STRATO_GGML_AUDIT="1", STRATO_GGML_TEXT_DRAFT="1",
                     STRATO_GGML_LOOKAHEAD="0", STRATO_GGML_WARMUP="0")
        def verify(frames):
            proc = subprocess.run([worker,"--cpu-check",model,"2"],cwd=work,env=audit,
                                  input=frames,stdout=subprocess.PIPE,timeout=90,check=True)
            ready, *records = map(json.loads,proc.stdout.splitlines())
            assert ready["draftReplay"] and ready["textDraft"] and ready["qwen4MoE"]
            assert ready["audit"] and not ready["prefix"] and not ready["continuation"]
            return records

        for frame in (short,long):
            control = b"24 "+frame.split(b" ",1)[1]
            baseline, = verify(control)
            text = bytes.fromhex(baseline["hex"])
            assert list(text)==baseline["outputIds"] and len(text)==24
            def offer(at):
                # Avoid creating an "aa" merge at the changed position.
                d = text if at is None else text[:at]+(b"Y" if text[at]==90 else b"Z")+text[at+1:]
                return control.replace(b"\n",b" D\n",1)+b"24\n"+d
            rows = iter(verify(offer(None)+offer(4)+offer(12)+offer(0)+control))
            for offset,accepted,proposed in ((0,20,20),(4,3,7),(12,10,14),(0,0,0)):
                assert next(rows)=={"draft":True}
                r = next(rows)
                assert r["replayTokens"] == (r["prompt"]+offset if offset else 0)
                assert 0 <= r["replaySeconds"] <= r["specTime"]
                assert (r["accepted"],r["proposed"]) == (accepted,proposed)
                assert not r["reused"] and r["passes"]+accepted==23
                assert all(r[k]==baseline[k] for k in ("inputIds","outputIds","hex","stop"))
            cold, = rows
            assert not cold["reused"] and cold["outputIds"]==baseline["outputIds"]
        bridge(worker, model, audit)
        print("Verified Qwen4 draft parity after early and late full state replay", flush=True)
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
