# SPDX-License-Identifier: EUPL-1.2
"""Portable self-test contracts, offline with disposable local data only."""
import contextlib
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packaging/trial"), str(ROOT / "tools")]
import trial
import build as kit
import accounts


class PortableTrial(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def test_repeatable_archive_and_modes(self):
        for name in ("strato-devices", "strato-decode", "strato-tokenize", "strato-export-decoder"):
            (self.work / name).write_bytes(name.encode())
        def pack(folder):
            dest = self.work / folder
            kit.build(self.work, self.work, dest)
            return next(dest.glob("*.tar.gz"))
        first, second = pack("a"), pack("b")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with tarfile.open(first) as archive:
            members = archive.getmembers()
            self.assertTrue(all(m.mtime == m.uid == m.gid == 0 for m in members))
            self.assertFalse(any("__pycache__" in m.name for m in members))
            self.assertEqual(archive.getmember("StratoTensor/Start.command").mode, 0o755)
            self.assertEqual(archive.getmember("StratoTensor/COMMIT").mode, 0o644)
        link = tarfile.TarInfo("link")
        link.type = tarfile.SYMTYPE
        with self.assertRaises(ValueError):
            kit.packed_entry(link)

    def test_station_fields_verify_citations_and_abstention(self):
        store = self.work / "store"
        password = trial.initialize(store, True)
        token = accounts.handle(store, "login", dict(token="", body=dict(name="admin", password=password)))["token"]
        def call(op, body):
            return accounts.handle(store, op, dict(token=token, body=body))

        call("sandbox-plugin-set", dict(name="rag", enabled=True))
        call("ingest", dict(id="sample", label="Example", text="turquoise"))
        responses, sources = [], {}
        def request(path, data):
            self.assertTrue(path.startswith("/api/v1/knowledge/"))
            if path.endswith("/ingest"):
                sources[data["id"]] = data["text"]
            result = call(path.split("/")[-1], data)
            responses.append(result)
            return result

        receipt = trial.check_station_fields(request)
        self.assertEqual(receipt["generated_tokens"], 0)
        self.assertEqual([x["value"] for x in receipt["results"]], [28, 43])
        self.assertEqual([x["value"] for x in receipt["crossover"]], [43, 28])
        combined = receipt["results"] + receipt["crossover"]
        self.assertEqual(len({x["sha256"] for x in combined}), 4)
        self.assertEqual(len(sources), 4)
        for hit, position in zip(combined, (11, 2, 11, 2), strict=True):
            text = sources[hit["source_id"]]
            self.assertEqual(text[:hit["start"]].count("Station ") + 1, position)
            self.assertEqual(text[hit["start"]:hit["end"]], f"Station 11 has {hit['value']} sensors")
            self.assertEqual(text[hit["value_start"]:hit["value_end"]], str(hit["value"]))
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), hit["sha256"])
        self.assertEqual(receipt["conflict"], "ambiguous")
        self.assertEqual(receipt["inactive"], "missing")
        # A correct number without matching source evidence cannot pass.
        for target, change in zip(combined, (dict(value=51), dict(sha256="0"*64), dict(value_start=0),
                                             dict(source_id="ordered")), strict=True):
            with self.subTest(target=target["source_id"], change=change):
                def replay():
                    for row in responses:
                        if row.get("results") and row["results"][0].get("source_id") == target["source_id"]:
                            yield dict(row, results=[dict(row["results"][0], **change), row["results"][1]])
                        else:
                            yield row
                records = replay()
                with self.assertRaises(RuntimeError):
                    trial.check_station_fields(lambda *args: next(records))

    def test_required_native_tools_and_architecture(self):
        for name in ("strato-devices", "strato-decode", "strato-tokenize", "strato-export-decoder"):
            (self.work / name).write_bytes(name.encode())
        self.enterContext(patch.object(trial, "BIN", self.work))
        cpu = dict(id="cpu:0", name="arm64", state="ready")
        inventory = dict(available=True, devices=[cpu])
        for machine in ("arm64", "aarch64"):
            with patch.object(trial.platform, "machine", return_value=machine):
                receipt = trial.native_inventory(inventory)
                self.assertEqual(receipt["machine"], machine)
                self.assertEqual(receipt["binaries"]["strato-decode"], hashlib.sha256(b"strato-decode").hexdigest())
                with self.assertRaises(RuntimeError):
                    trial.native_inventory(dict(available=False, devices=[]))
        with patch.object(trial.platform, "machine", return_value="x86_64"), self.assertRaises(RuntimeError):
            trial.native_inventory(inventory)
        (self.work / "strato-tokenize").unlink()
        with patch.object(trial.platform, "machine", return_value="arm64"), self.assertRaises(FileNotFoundError):
            trial.native_inventory(inventory)

    def test_unavailable_gpu_is_removed_from_runtime_selection(self):
        gpu = ("hip", "gfx1151", 0, self.work / "decoder")
        other = ("hip", "gfx1151", 1, self.work / "decoder")
        qualified = [gpu, other]
        entry = dict(api=gpu[0], architecture=gpu[1], device=gpu[2])
        probe = dict(selected=entry, candidates=[dict(entry, status="passed")])

        def load(target):
            if target:
                raise OSError("no longer available")
            return "cpu-model"

        with contextlib.redirect_stderr(io.StringIO()):
            model, target, reason = trial.load_selected(load, gpu, "auto", "auto", probe, qualified)
        self.assertEqual((model, target), ("cpu-model", None))
        self.assertIn("CPU", reason)
        self.assertEqual(qualified, [other])
        self.assertEqual(probe["failed_load"], entry)
        self.assertEqual(probe["selected"], "cpu")
        self.assertEqual(probe["candidates"][0]["status"], "passed")
        with self.assertRaises(OSError):
            trial.load_selected(load, gpu, "explicit", "hip", None, [gpu])


if __name__ == "__main__":
    unittest.main()
