# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual Linux packed transport under sustained stop/retry traffic."""
import json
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
