# SPDX-License-Identifier: EUPL-1.2
"""Small, offline fixtures for the real multi-file installer."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_gguf import compare, measure
from compare import long_request, score_long
from qwen_download import LARGE, Downloads, ready, verified_path, Unavailable


class Shards(unittest.TestCase):
    def test_local_replay_releases_workers_and_compares_every_answer(self):
        runtime = Mock()
        worker = runtime.select.return_value
        worker.backend = "llama.cpp-hip"
        worker.provider.configure_mock(layout={"kvMiB":680}, layers=40, buffer_mib=42000,
                                       verify_ms=12, alive=True)
        device = "llama:fit:hip:gfx1151:0"
        def trial(answers):
            worker.complete.side_effect = [dict(text=reply,prompt_tokens=254,native_generated_tokens=2,
                                                finish_reason="eos",seconds=3) for reply in answers]
            return measure(runtime, "Local-run", device, 4, 1)
        a = trial(["28","43"]*2)
        b = trial(["28","43","28","13"])
        self.assertEqual(worker.provider.generation_timeout, 600)
        self.assertEqual((a["count"],a["exact"],b["exact"]),(2,2,1))
        self.assertNotIn("text", a["samples"][0])
        self.assertTrue(compare([a,a])["sameReplies"])
        self.assertFalse(compare([a,b])["sameReplies"])
        self.assertFalse(compare([b])["sameReplies"])
        self.assertFalse(compare([a,b])["allExact"])
        worker.provider.layers = 0
        with self.assertRaises(RuntimeError):
            trial([])
        self.assertEqual(runtime.close.call_count,3)

    def test_cache_report_requires_real_long_prompt_and_complete_numeric_reply(self):
        prompt = long_request()["messages"][-1]["content"]
        self.assertEqual(prompt.count("Station 211 has 28 sensors."), 1)
        self.assertEqual(prompt.count(" has "), 450)
        data = dict(usage=dict(prompt_tokens=4970,completion_tokens=3),
                    choices=[dict(message=dict(content="28"),finish_reason="stop")])
        self.assertTrue(score_long(data)["exact"])
        data["choices"][0]["finish_reason"]="length"
        self.assertFalse(score_long(data)["exact"])
        for n in (1,4096,8185,True):
            data["usage"]["prompt_tokens"]=n
            with self.assertRaises(RuntimeError):
                score_long(data)

    def test_catalog(self):
        for name, (_, parts) in LARGE.items():
            self.assertEqual(len(parts), 3 if name.startswith("Qwen4-") else 1)
            for i, (filename, digest, size) in enumerate(parts, 1):
                suffix = f"-{i:05}-of-00003" if len(parts) == 3 else ""
                self.assertEqual(filename, name + suffix + ".gguf")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertGreater(size, 0)

    def test_resume_and_reject(self):
        name = "Qwen4-35B-A3B-Q4_K_M"
        files = {f: f.encode() for f, _, _ in LARGE[name][1]}
        parts = [(f, hashlib.sha256(b).hexdigest(), len(b)) for f, b in files.items()]
        calls = []

        def fetch(cmd, **kwargs):
            path = Path(cmd[cmd.index("--output") + 1])
            calls.append(path.name)
            body = files[path.name]
            if len(calls) == 2:
                path.write_bytes(body[:5])
                return subprocess.CompletedProcess(cmd, 18)
            if len(calls) == 3:
                self.assertIn("--continue-at", cmd)
                self.assertEqual(path.read_bytes(), body[:5])
            path.write_bytes(b"bad" if len(calls) == 4 else body)
            return subprocess.CompletedProcess(cmd, 0)

        with tempfile.TemporaryDirectory() as tmp, patch.dict(LARGE, {name: ("test/test", parts)}), \
                patch("qwen_download.subprocess.run", side_effect=fetch):
            root = Path(tmp)
            for expected in ["failed", "failed", "done"]:
                downloads = Downloads(root)
                downloads.start(name)
                downloads.thread.join(timeout=3)
                self.assertEqual(downloads.status()["status"], expected)
                self.assertEqual(ready(root, name), expected == "done")
            self.assertEqual(len(calls), 5)
            first = verified_path(root, name)
            self.assertEqual(first.name, parts[0][0])
            first.chmod(0o600)
            first.write_bytes(b"altered")
            with self.assertRaises(Unavailable):
                verified_path(root, name)


if __name__ == "__main__":
    unittest.main()
