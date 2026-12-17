#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual resident C++ worker without Rust or external weights."""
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


def main():
    if len(sys.argv)!=2:
        raise SystemExit("usage: worker_smoke.py DECODER")
    decoder=str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        ref=Path(tmp)/"tiny.bin"
        for packed in (False,True):
            fixture(ref,packed)
            opts=["--packed-kernel=scalar"] if packed else []
            command=[decoder,str(ref),"--worker",*opts]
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
