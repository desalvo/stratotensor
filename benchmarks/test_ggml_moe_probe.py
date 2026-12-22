# SPDX-License-Identifier: EUPL-1.2
from contextlib import redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ggml_moe_probe as probe
import qwen_download as weights
import studio_bundled as bundled


class Shards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = weights.location(self.root, "fixture")
        self.folder.mkdir()
        parts = []
        for i in range(3):
            data = bytes([i])*1024
            (self.folder/str(i)).write_bytes(data)
            parts.append((str(i), hashlib.sha256(data).hexdigest(), len(data)))
        self.enterContext(patch.dict(weights.LARGE, {"fixture": (None, parts), "tiny": (None, parts[:1])}))

    def test_ceiling_and_revalidation(self):
        with patch.object(weights, "cpu_limit", return_value=8):
            barrier = threading.Barrier(3, timeout=5)
            verify = weights.valid
            def concurrent(path, sha):
                barrier.wait()
                return verify(path, sha)
            with patch.object(weights, "valid", concurrent):
                self.assertEqual(weights.verified_path(self.root, "fixture"), self.folder/"0")
            for part in self.folder.iterdir():
                data = part.read_bytes()
                part.write_bytes(bytes([255])*len(data))
                with self.assertRaises(weights.Unavailable):
                    weights.verified_path(self.root, "fixture")
                part.write_bytes(data)
            (self.folder/"2").unlink()
            with self.assertRaises(weights.Unavailable):
                weights.verified_path(self.root, "fixture")

    def test_small_quota_no_pool(self):
        self.folder.rename(weights.location(self.root,"tiny"))
        with patch.object(weights, "ThreadPoolExecutor", side_effect=AssertionError):
            weights.verified_path(self.root, "tiny")
            weights.location(self.root,"tiny").rename(self.folder)
            with patch.object(weights, "cpu_limit", return_value=1):
                weights.verified_path(self.root, "fixture")


class Probe(unittest.TestCase):
    def test_position(self):
        for a,b,n in [([1],[1],None),([1,2],[1,3],2),([1],[1,2],2),([1,2],[1],2),([1],[2],1)]:
            self.assertEqual(probe.divergence(a,b),n)

    def test_only_checkpoint_flag_changes(self):
        def argv(*args, **kwargs):
            options = bundled.audit_options(kwargs["audit_tile"], kwargs["audit_no_checkpoints"])
            return bundled.server_command("bin", "sock", "model", "name", 8, options)
        with patch.object(probe, "Stock", side_effect=argv):
            for tile in (512,1024):
                control = probe.launch("default",None,None,8,1,tile)
                treatment = probe.launch("noCheckpoints",None,None,8,1,tile)
                self.assertNotIn("--ctx-checkpoints",control)
                self.assertEqual(treatment,control + ["--ctx-checkpoints","0"])
                self.assertEqual(control[control.index("--ubatch-size")+1],str(tile))

    def test_comparison(self):
        report = dict(threads=8,tile=512,rows=[],proof={},startup=[])
        workers = []
        def launch(profile,*args):
            if workers:
                workers[-1].close.assert_called_once()
            worker = Mock(profile=profile,verify_ms=0,layers=41,buffer_mib=19861.46)
            workers.append(worker)
            return worker
        ids = [184422]*1046
        expected = [150922]*4
        def direct(worker, task):
            worker.audit_ids = (ids, expected)
            return ids, dict(probe.g.sample(ids,expected,"eos",32,.1,10,80),
                             vectorDispatched=False,prefillBlocks=3)
        def stock(worker, inputs, budget):
            self.assertEqual(inputs,ids)
            worker.decisions = list(expected)
            if worker.profile=="default" and task_name[0]!="count":
                worker.decisions[2] += 1
            return probe.g.sample(inputs,worker.decisions,"eos",budget,.12,10,95)
        task_name = [None]
        task = probe.g.benchmark_cases.task
        def workload(name,evidence):
            task_name[0] = name
            return task(name,evidence)
        with patch.object(probe,"launch",side_effect=launch), patch.object(probe.g,"direct",direct), \
             patch.object(probe.g,"reference",stock), patch.object(probe.g.benchmark_cases,"task",workload), \
             redirect_stderr(io.StringIO()):
            probe.compare(report,None,None,1)
        self.assertTrue(report["alignedMatch"] and report["alignedWinsBothOrders"])
        self.assertEqual(len(workers),7)
        workers[-1].close.assert_called_once()
        self.assertEqual(len(report["rows"]),72)
        self.assertEqual(report["status"],"partial")
        self.assertEqual(report["matchedOnEveryTask"],["direct","noCheckpoints"])
        self.assertNotRegex(json.dumps(report),"184422|150922|150923")
        long = report["observed"]["long"]
        self.assertEqual(long["default"]["differences"],[3])
        self.assertNotIn("directRateRatio",long["default"])
        self.assertEqual(long["noCheckpoints"]["directRateRatio"],1.2)
        self.assertTrue(long["noCheckpoints"]["directWinsBothOrders"])
        rows, proof = report["rows"],report["proof"]
        with self.assertRaises(ValueError):
            probe.summarize(rows[:-1],proof)
        rows[12]["output"] = "drift in a discarded warm call"
        self.assertNotIn("directRateRatio",probe.summarize(rows,proof)["long"]["noCheckpoints"])
        rows[12]["modelMiB"] -= 100
        with self.assertRaises(ValueError):
            probe.summarize(rows,proof)
