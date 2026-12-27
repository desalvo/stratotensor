#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual resident C++ worker without Rust or external weights."""
from contextlib import closing
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import Worker, Unavailable


def fixture(path, packed=False):
    # Tied model, four embedding features, one layer, zero projections.
    content = bytearray(b"STRDEC2\0" if packed else b"STRDEC1\0")
    content.extend(struct.pack("<7I2fI",8,4,1,1,4,1,16,10000.0,1e-5,1))
    embedding=[float(i==1 and j==0 or i==3 and j==1) for i in range(8) for j in range(4)]
    tensors=[embedding,[1.0]*4,[1.0]*4,*([[0.0]*16]*4),[1.0]*4,*([[0.0]*16]*3)]
    for tensor in tensors:
        if packed: content.extend(struct.pack("<I",0))
        content.extend(struct.pack("<"+"f"*len(tensor),*tensor))
    path.write_bytes(content)


def digit_worker(decoder,ref):
    # A tied Q8_0 head and FP32 fallback projections in the same decoder.
    width=32
    data=bytearray(b"STRDEC2\0"+struct.pack("<7I2fI",8,width,1,1,width,1,16,10000.0,1e-5,1))
    data.extend(struct.pack("<I",8))
    for i in range(8):
        data.extend(struct.pack("<e32b",0.125,*[-128 if i==j else 0 for j in range(width)]))
    for n in [1,1,width,width,width,width,1,width,width,width]:
        data.extend(struct.pack("<I",0)+struct.pack("<f",float(n==1))*(n*width))
    ref.write_bytes(data)
    audit=[decoder,str(ref),"--audit-digits"]
    scores=json.loads(subprocess.check_output(audit,input=b"1 2 3 4 5 6",timeout=10))
    assert scores["protocol"]=="STRSCORE1" and scores["logit_bytes"]==5*8*4
    for key in ("digit8","digit16"):
        score=scores[key]
        assert score["positions"]==5 and score["changed"]==score["first_change"]==0
        assert score["mean_kl"]<1e-8 and score["max_abs_logit"]<1e-4
        assert 90<score["reference_nll"]<91 and abs(score["candidate_nll"]-score["reference_nll"])<1e-4
    for opts,invalid in [([],b"1"),([],b"2 8"),([],b"2 "*17),([],b"1 2"+b" "*65536),
                         (["--plan=digit8"],b"1 2"),(["1"],b"1 2"),([],b"1 invalid 2")]:
        result=subprocess.run(audit+opts,input=invalid,capture_output=True,timeout=10)
        assert result.returncode and not result.stdout
    for plan in ("digit8","digit16"):
        with closing(Worker([decoder,str(ref),"--worker","--plan="+plan,"--threads=2"],16,10)) as w:
            assert w.ready_info["index_bytes"]==288
            assert w.generate([1,2,3,4,5],7)["tokens"]==[5]*7
            assert w.stream([2],5,lambda ids:len(ids)<2)["tokens"]==[2,2]
            assert w.generate([6],3)["tokens"]==[6]*3


def branches(w):
    # Interleave two subtrees, a strict prefix, an exact duplicate and
    # a sibling that agrees with part of a previous generated output.
    prompts=[[6,7,8],[1,2,9],[6,7],[1,2,3],[6,7,8],[1,2,3,3,4],[1],[6,7,8,2]]
    for share in [True,False,True]:
        rows=w.branches(prompts,9,share=share)["branches"]
        assert [x["tokens"] for x in rows]==[[ids[-1]]*9 for ids in prompts]
        assert [x["reused"] for x in rows]==([2,2,0,1,2,3,0,3] if share else [0]*8)
    for frame in [b"fork 1 1 0",b"fork 1 2 1 3",b"fork 1 1 1 99",b"fork 256 16",
                  b"fork 2 0",b"fork 2 17",b"fork 3 1 1 1 1",b"separate 1 1 1 -1"]:
        assert "error" in w.read(5,frame+b"\n")
    for group,n in [([],1),([[1]]*17,1),([[1]]*16,65),([[False]],2),([[7]],0),([[3]*77],3)]:
        try:
            w.branches(group,n)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid branch accepted")
    assert w.generate([6,7,8],3)["tokens"]==[8]*3
    assert w.branches([[1,2],[1,3]],1)["branches"][0]["reused"]==0


def consensus_worker(decoder,ref):
    # Every token maps to itself. Repeated trajectories, a mismatching
    # continuation and a non-multiple of eight all have known answers.
    width=32
    data=bytearray(b"STRDEC2\0"+struct.pack("<7I2fI",16,width,1,1,width,1,79,10000.0,1e-5,1))
    data.extend(struct.pack("<I",8))
    for i in range(16):
        data.extend(struct.pack("<e32b",0.125,*[-128 if i==j else 0 for j in range(width)]))
    for n in [1,1,width,width,width,width,1,width,width,width]:
        if n==1:
            data.extend(struct.pack("<I",0)+struct.pack("<f",1.0)*width)
        else:
            data.extend(struct.pack("<I",8)+bytes(34*width))
    ref.write_bytes(data)
    caps=json.loads(subprocess.check_output([decoder,"--packed-kernels"]))
    for kernel in ["scalar"]+(["avx2"] if caps["avx2"] else []):
        cmd=[decoder,str(ref),"--worker","--plan=digit16-draft","--threads=2","--packed-kernel="+kernel]
        with closing(Worker(cmd,79,15)) as w:
            branches(w)
            row=w.generate([6]*13,62)
            assert row["tokens"]==[6]*62 and row["accepted"]==row["proposed"]>0
            assert row["decode_blocks"]<=(10 if kernel=="avx2" else 17)
            row=w.generate([1,2,3,3,4,1,2,3],64)
            assert row["tokens"]==[3]*64 and row["proposed"]>row["accepted"]>0
            for n in range(1,17):
                assert w.generate([4]*13,n)["tokens"]==[4]*n
            stopped=w.stream([7]*14,12,lambda ids:len(ids)<3)
            assert stopped["cancelled"] and stopped["tokens"]==[7]*3 and not stopped["proposed"]
            assert w.generate([8]*23,5)["tokens"]==[8]*5
        cmd[3]="--plan=digit16-activation"
        with closing(Worker(cmd,79,15)) as w:
            # Matching single-token contexts, without any three-token
            # suffix match. Verify both a hit and a forced correction.
            for target in [8,7,8]:
                row=w.generate([7,3,7,4,7] if target==7 else [7,7,target,2,7],3)
                assert row["tokens"]==[7]*3 and row["activation_proposed"]>=1,(target,row)
                assert (row["activation_accepted"]>0)==(target==7)
            row=w.stream([7,7,7,2,7],8,lambda ids:len(ids)<3)
            assert row["cancelled"] and not row["activation_proposed"] and not row["proposed"]
            assert w.generate([7,7,8,2,7],2)["tokens"]==[7,7]
        with closing(Worker(cmd+["--eos=9"],79,15)) as w:
            assert w.generate([9]*13,52)["tokens"]==[9]
            assert "error" in w.read(5,b"fork 1 1 1 9\n")
        cmd[3]="--plan=digit16"
        with closing(Worker(cmd+["--eos=9"],79,15)) as w:
            rows=w.branches([[3,4,9],[3,4,1]],5)["branches"]
            assert rows[0]["tokens"]==[9] and rows[1]["tokens"]==[1]*5


def main():
    if len(sys.argv)!=2:
        raise SystemExit("usage: worker_smoke.py DECODER")
    decoder=str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        ref=Path(tmp)/"tiny.bin"
        digit_worker(decoder,ref)
        consensus_worker(decoder,ref)
        for packed in (False,True):
            fixture(ref,packed)
            opts=["--packed-kernel=scalar"] if packed else []
            command=[decoder,str(ref),"--worker",*opts]
            if packed:
                for plan in ("block","draft","layered"):
                    cmd=[*command,"--plan="+plan,"--threads=2"]
                    with closing(Worker(cmd,16,10)) as probe:
                        limit=probe.ready_info["row_team_limit"]
                        assert type(limit) is int and limit>=8
                        out=probe.generate([1,1,1,1,1],10)
                        assert out["tokens"]==[1]*10 and out["prefill_blocks"]==2
                        assert (out["accepted"]>0)==(plan!="block")
                        assert (out["index_bytes"]>0)==(plan=="layered")
                        assert out["refined_rows"]<=out["screened_rows"]
                        stopped=probe.stream([1,1,1],8,lambda ids:len(ids)<3)
                        assert stopped["cancelled"] and stopped["tokens"]==[1]*3
                        assert stopped["proposed"]==0 and stopped["decode_blocks"]==2
                        assert probe.generate([3],3)["tokens"]==[3]*3
                # The CLI admits nine threads on sufficiently large hosts.
                # Exercise the actual boundary, independently of Studio's quota.
                if limit>=9:
                    with closing(Worker([*command,"--plan=draft","--threads=9"],16,10)) as wide:
                        assert wide.ready_info["threads"]==9 and wide.generate([1],2)["tokens"]==[1,1]
                for extra in (["--plan=block","--prefill-width=256"],["--prefill-width=65"],
                              ["--plan=digit8"],["--plan=digit16"],["--plan=wrong"],["--plan=draft",f"--threads={limit+1}"],["--threads=2"],
                              ["--plan=draft","--plan=layered"],["--plan=block","--threads=0"]):
                    assert subprocess.run([*command,*extra],input=b"",capture_output=True,timeout=10).returncode
            # Semantic failures recover, while frames exceeding the fixed cap terminate.
            result=subprocess.run(command,input=b"3 1\n3 99\n3 3\n3 1\n0 1\n3 1\n",
                                  capture_output=True,check=True,timeout=10)
            rows=[json.loads(line) for line in result.stdout.splitlines()]
            assert rows[0]["ready"] and rows[0]["protocol"]=="STRWORK1"
            assert rows[1]["tokens"]==rows[4]["tokens"]==rows[6]["tokens"]==[1,1,1], rows
            assert rows[2].get("error") and rows[5].get("error"), rows
            assert rows[3]["tokens"]==[3,3,3]
            assert rows[1]["resident"] and rows[1]["load_seconds"]==0
            cli=json.loads(subprocess.check_output([decoder,str(ref),"3",*opts,"1"],timeout=10))
            assert cli["tokens"]==rows[1]["tokens"] and not cli["resident"]
            for bad in (b"3 1", b" " * 65537 + b"\n"):
                failed=subprocess.run(command,input=bad,capture_output=True,timeout=10)
                assert failed.returncode!=0
            for bad_credit in (b"stream 3 1\nwrong\n",b"stream 3 1\n"):
                failed=subprocess.run(command,input=bad_credit,capture_output=True,timeout=10)
                assert failed.returncode!=0
            worker=Worker(command,16,10)
            try:
                assert worker.generate([1],3)["tokens"]==[1,1,1]
                assert worker.generate([3],3)["tokens"]==[3,3,3]
                assert worker.generate([1],3)["tokens"]==[1,1,1]
                seen=[]
                streamed=worker.stream([1],3,lambda ids: seen.append(ids) or True)
                assert seen==[[1],[1,1],[1,1,1]] and streamed["tokens"]==[1,1,1] and not streamed["cancelled"]
                stopped=worker.stream([3],3,lambda ids: len(ids)<2)
                assert stopped["cancelled"] and stopped["tokens"]==[3,3] and worker.alive
                assert worker.generate([1],3)["tokens"]==[1,1,1]
                try:
                    worker.generate([99],3)
                    raise AssertionError("worker accepted invalid ID")
                except Unavailable:
                    assert not worker.alive
            finally:
                worker.close()
    print("Resident native worker: FP32/packed, parity, repeat isolation, framing, streaming credits, cancellation and failure recovery passed")


if __name__=="__main__":
    main()
