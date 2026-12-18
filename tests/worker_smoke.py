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


def main():
    if len(sys.argv)!=2:
        raise SystemExit("usage: worker_smoke.py DECODER")
    decoder=str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        ref=Path(tmp)/"tiny.bin"
        digit_worker(decoder,ref)
        for packed in (False,True):
            fixture(ref,packed)
            opts=["--packed-kernel=scalar"] if packed else []
            command=[decoder,str(ref),"--worker",*opts]
            if packed:
                for plan in ("block","draft","layered"):
                    cmd=[*command,"--plan="+plan,"--threads=2"]
                    with closing(Worker(cmd,16,10)) as probe:
                        out=probe.generate([1,1,1,1,1],10)
                        assert out["tokens"]==[1]*10 and out["prefill_blocks"]==2
                        assert (out["accepted"]>0)==(plan!="block")
                        assert (out["index_bytes"]>0)==(plan=="layered")
                        assert out["refined_rows"]<=out["screened_rows"]
                        stopped=probe.stream([1,1,1],8,lambda ids:len(ids)<3)
                        assert stopped["cancelled"] and stopped["tokens"]==[1]*3
                        assert stopped["proposed"]==0 and stopped["decode_blocks"]==2
                        assert probe.generate([3],3)["tokens"]==[3]*3
                for extra in (["--plan=digit8"],["--plan=digit16"],["--plan=wrong"],["--plan=draft","--threads=9"],["--threads=2"],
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
