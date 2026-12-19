# SPDX-License-Identifier: EUPL-1.2
"""Exercise the private provider transport without external models or network."""
import hashlib
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import BadRequest
import studio_models
import studio_bundled

FIXTURE = '''#!/usr/bin/env python3
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer
import json
from pathlib import Path
import sys

def arg(name):
    return sys.argv[sys.argv.index(name) + 1]

assert arg("--threads") == arg("--threads-batch") == "1"
assert Path(arg("--model")).read_bytes() == b"test"
assert (Path.cwd().stat().st_mode & 0o777) == 0o700
assert "--no-ui" in sys.argv and "--no-cache-prompt" in sys.argv

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        assert self.path == "/v1/health"
        self.send({"status": "ok"})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["model"] == arg("--alias")
        self.send(dict(model=body["model"], choices=[dict(message=dict(content="Hello"), finish_reason="stop")],
                       usage=dict(prompt_tokens=5, completion_tokens=1)))

with UnixStreamServer(arg("--host"), Handler) as server:
    server.serve_forever()
'''


class PrivateProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        binary = self.root / "fixture"
        binary.write_text(FIXTURE)
        binary.chmod(0o700)
        for module in (studio_models, studio_bundled):
            swap = patch.object(module, "BINARY", binary)
            swap.start()
            self.addCleanup(swap.stop)
        self.name = next(iter(studio_bundled.WEIGHTS))
        digest = hashlib.sha256(b"test").hexdigest()
        swap = patch.dict(studio_bundled.WEIGHTS, {self.name: ("test/test", "test.gguf", digest)})
        swap.start()
        self.addCleanup(swap.stop)
        self.model = self.root / (self.name + ".gguf")
        self.profile = dict(model=self.name, device="cpu", threads=1)
        self.runtime = studio_models.StudioModels(self.root, object(), None, 1)
        self.addCleanup(self.runtime.close)

    def test_simultaneous(self):
        from unittest.mock import Mock
        import time
        runtime = self.runtime
        gpu = "hip:gfx1151:0"
        runtime.devices[gpu] = ("hip", "gfx1151", 0, "test")
        cpu, acc, npu = Mock(), Mock(), Mock()
        runtime.providers = {"lemonade": npu}
        runtime.primary, runtime.factory = cpu, Mock(return_value=acc)
        cpu.model = self.model
        self.model.touch()
        cpu.prepare.return_value = acc.prepare.return_value = [1, 2]
        npu.inventory.return_value = {"x": "lemonade:npu"}
        def simulate(**kw):
            time.sleep(.025)
            return dict(tokens=[7], **kw)
        cpu.worker.generate.side_effect = lambda *_: simulate()
        acc.worker.generate.side_effect = lambda *_: simulate(gpu_projections=6)
        npu.complete.side_effect = lambda *_: simulate(native_generated_tokens=1)
        data = dict(action="simultaneous", gpu=gpu, npu="lemonade/x")
        r = runtime.run(data)
        self.assertEqual(len(r["results"]), 3)
        self.assertEqual(r["gpuProjections"], 6)
        self.assertGreater(r["requestsPerSecond"], 0)
        npu.inventory.return_value = {"x": "lemonade:cpu"}
        with self.assertRaises(BadRequest):
            runtime.run(data)
        npu.inventory.return_value = {"x": "lemonade:npu"}
        acc.worker.generate.side_effect = lambda *_: simulate(gpu_projections=0)
        with self.assertRaises(studio_models.Unavailable):
            runtime.run(data)

    def test_remove(self):
        self.model.symlink_to(self.root / "fixture")
        for value in (self.name, "../fixture", studio_models.DEFAULT, "ollama/test"):
            with self.assertRaises(BadRequest):
                self.runtime.remove(value)
        self.model.unlink()
        self.model.touch()
        self.runtime.remove(self.name)
        self.assertFalse(self.model.exists())
        name = next(iter(studio_models.LARGE))
        path = self.root / (".partial-" + name)
        path.mkdir()
        (path / studio_models.LARGE[name][1][0][0]).touch()
        job = self.runtime.downloads
        job.job = dict(model=name)
        job.thread = threading.current_thread()
        with self.assertRaises(BadRequest):
            self.runtime.remove(name)
        job.thread = None
        self.runtime.remove(name)
        self.assertFalse(path.exists())

    def test_worker(self):
        self.model.write_bytes(b"test")
        result = self.runtime.run(dict(action="benchmark", profile=self.profile))
        self.assertEqual(result["backend"], "llama.cpp-cpu")
        self.assertEqual(result["tokens"], 1)
        worker = self.runtime.extra
        events = []
        model = self.runtime.select(self.profile, [dict(role="user", content="Hi")])
        model.stream("chatml", None, 8, events.append, threading.Event())
        self.assertEqual(events[0]["text"], "Hello")
        self.assertIs(worker, self.runtime.extra)
        self.assertTrue(Path(worker.socket).is_socket())
        self.runtime.close()
        self.assertFalse(worker.alive)
        self.assertFalse(Path(worker.socket).exists())

    def test_reject(self):
        with self.assertRaises(BadRequest):
            self.runtime.select(self.profile)
        self.model.write_bytes(b"invalid")
        with self.assertRaises(BadRequest):
            self.runtime.select(dict(self.profile, threads=0, device="hip:gfx1151:0"))
        with self.assertRaises(ValueError):
            self.runtime.select(self.profile)
        self.assertIsNone(self.runtime.extra)


if __name__ == "__main__":
    unittest.main()
