# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual Linux packed transport under sustained stop/retry traffic."""
import json
import subprocess
import struct
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root/"tools"), str(root/"tests")]
from decoder_bridge import fixture
from reference_service import packed_worker, Unavailable


def sample(worker):
    proc = Path("/proc")/str(worker.process.pid)
    rss = next(line for line in (proc/"status").read_text().splitlines() if line.startswith("VmRSS:"))
    return (len(list(Path("/proc/self/fd").iterdir())), len(list((proc/"fd").iterdir())), int(rss.split()[1]))


def mapped_checks(exporter, decoder, path, options):
    fixture(path, quantized=True, chat=True, cycle=[65,66,67,68], chat_context=256)
    export = [exporter, path, "256", "--packed-index"]
    def load():
        return packed_worker(export, decoder, options, 256, 10, 1024**3, mapped_path=path)
    def reject(start):
        try:
            invalid = start()
        except Unavailable:
            return
        invalid.close()
        raise AssertionError("invalid index or mutable snapshot admitted")
    reject(load)
    path.chmod(0o400)
    try:
        index = subprocess.check_output(export)
        assert index[:8] == b"STRIDX2\0"
        # Forge a length, an overflowing offset, and an overlapping output.
        for offset, value in [(60, 1), (52, 2**64-1), (204, struct.unpack_from("<Q",index,52)[0])]:
            bad = bytearray(index)
            struct.pack_into("<Q",bad,offset,value)
            command = [sys.executable, "-Ic", "import sys; sys.stdout.buffer.write(bytes.fromhex(sys.argv[1]))",
                       bad.hex()]
            with path.open("rb") as snapshot:
                from reference_service import _packed_worker
                fd = snapshot.fileno()
                reject(lambda: _packed_worker(command, decoder, [*options, f"--mapped-gguf-fd={fd}"],
                                               256, 10, 1024**3, (fd,)))
        worker = load()
        try:
            assert worker.ready_info["file_backed"] and worker.ready_info["prefill_width"] == 64
            for n in (*range(1, 68), 127, 128, 129, 252):
                ids = [68]*(n-1)+[65]
                result = worker.stream(ids, 4, lambda tokens: len(tokens)<2, 257)
                assert result["cancelled"] and result["tokens"] == [66,67]
                result = worker.generate(ids,4)
                assert result["tokens"] == [66,67,68,65]
                assert result["prefill_blocks"] == (n+63)//64
        finally:
            worker.close()
    finally:
        path.chmod(0o600)


def main(exporter, decoder):
    options = ["--plan=block", "--threads=2", "--packed-kernel=scalar", "--eos=257"]
    cycle = [65, 66, 67, 68]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"cycle.gguf"
        fixture(path, quantized=True, chat=True, cycle=cycle)
        def start():
            return packed_worker([exporter, path, "64", "--packed"], decoder, options, 64, 10, 1024**3)

        nfd = len(list(Path("/proc/self/fd").iterdir()))
        worker = start()
        try:
            for i in range(2048):
                ids = [65]*(i % 59) + [cycle[i % 4]]
                cancel = i % 4 in (0, 3)
                if i % 4 == 2:
                    result = worker.generate(ids, 5)
                else:
                    result = worker.stream(ids, 5, lambda tokens: not cancel or len(tokens) < 2, 257)
                    assert result["cancelled"] is cancel
                assert result["tokens"] == [cycle[(i+k+1) % 4] for k in range(2 if cancel else 5)]
                if i == 127:
                    before = sample(worker)
            after = sample(worker)
            assert before[:2] == after[:2] and after[2] - before[2] <= 32*1024, (before, after)
            worker.process.kill()
            worker.process.wait(timeout=5)
            try:
                worker.generate([65], 1)
            except Unavailable:
                pass
            else:
                raise AssertionError("terminated process accepted work")
        finally:
            worker.close()
        worker = start()
        try:
            assert worker.generate([65], 4)["tokens"] == [66, 67, 68, 65]
        finally:
            worker.close()
        mapped_checks(exporter,decoder,path,options)
        path.write_bytes(b"GGUF")
        try:
            worker = start()
        except Unavailable:
            pass
        else:
            worker.close()
            raise AssertionError("truncated export was accepted")
        assert len(list(Path("/proc/self/fd").iterdir())) == nfd
        print(json.dumps(dict(requests=2048, cancellations=1024, fds=after[:2],
                              warm_kib=before[2], final_kib=after[2], restart=True)))


if __name__ == "__main__":
    main(*sys.argv[1:])
