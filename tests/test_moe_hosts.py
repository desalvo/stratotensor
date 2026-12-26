# SPDX-License-Identifier: EUPL-1.2
"""Exercise all private MoE replay roles over loopback. No external hosts."""
from contextlib import ExitStack
from copy import deepcopy
import importlib
import json
from pathlib import Path
import secrets
import select
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/cluster"))
import moe_hosts as hosts
lab = importlib.import_module("moe-lab")


class HostReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        work = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for i in range(4):
            (work / str(i)).mkdir(mode=0o700)
        pins = lab.issue(work, ["127.0.0.1"] * 4)
        identity = dict(ca="ca.crt", cert="node.crt", key="node.key")
        cls.trial = secrets.token_hex(16)
        cmd = [sys.executable, "-IB", hosts.__file__, cls.trial]
        processes, peers = [], []
        for rank in [1, 2, 3]:
            folder = work / str(rank)
            node = dict(ip="127.0.0.1", port=0, peer_sha256=pins[0])
            (folder / "worker").write_text(json.dumps(dict(**identity, listen=node)))
            proc = subprocess.Popen([*cmd, "worker", str(rank), "worker", "report"], cwd=folder, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stack.callback(lab.finish, proc)
            processes.append(proc)
            if not select.select([proc.stderr], [], [], 15)[0]:
                raise TimeoutError("no worker port")
            port = json.loads(proc.stderr.readline())["port"]
            peers.append(dict(ip=node["ip"], port=port, peer_sha256=pins[rank]))
        directory = work / "0"
        pool = dict(**identity, workers=peers, max_step_bytes=32 * 1024**2)
        (directory / "pool").write_text(json.dumps(pool))
        cls.directory = directory / "snapshots"
        subprocess.run([*cmd, "coordinator", "pool", "snapshots", "report"], cwd=directory, timeout=60, check=True)
        for proc in processes:
            _, err = proc.communicate(timeout=10)
            if proc.returncode:
                raise RuntimeError(err)
        paths = [work / str(i) / "report" for i in range(4)]
        cls.reports = [json.loads(p.read_bytes()) for p in paths]
        cls.verify = [*cmd, "verify", cls.directory, *paths]
        if any(p.stat().st_mode & 0o077 for p in paths):
            raise RuntimeError("private receipt readable by other users")

    def test_loopback_recovery_and_redaction(self):
        clean = json.loads(subprocess.check_output([*self.verify, "--single-host"], timeout=30))
        self.assertEqual(clean["observedBoots"], 1)
        self.assertEqual(clean["sessions"], 5)
        self.assertEqual(clean["matchedStep"], 12)
        self.assertEqual(clean["equalTensors"], 135)
        self.assertFalse(clean["physicalHostQualification"])
        for private in [self.trial, self.reports[0]["kernel"], self.reports[1]["sessions"][0]["receipt"]]:
            self.assertNotIn(private, json.dumps(clean))
        print(json.dumps(clean))

    def test_loopback_cannot_claim_independent_boots(self):
        with self.assertRaisesRegex(ValueError, "separation"):
            hosts.verify(self.trial, self.reports, self.directory)
        copy = deepcopy(self.reports)
        copy[0]["privateAddresses"] = 3
        with self.assertRaisesRegex(ValueError, "separation"):
            hosts.verify(self.trial, copy, self.directory)

    def test_synthetic_distinct_boot_records_never_attest_physical_hosts(self):
        fixture = deepcopy(self.reports)
        fixture[0]["privateAddresses"] = 3
        for rank, worker in enumerate(fixture[1:], 1):
            worker["kernel"] = f"{rank:064x}"
            for phase in range(len(worker["sessions"])):
                fixture[0]["sessions"][phase][rank-1]["kernel"] = worker["kernel"]
        aggregate = hosts.verify(self.trial, fixture, self.directory)
        self.assertFalse(aggregate["physicalHostQualification"])
        self.assertEqual(aggregate["observedBoots"], 4)
        fixture[0]["sessions"][1][0]["kernel"] = fixture[2]["kernel"]
        with self.assertRaisesRegex(ValueError, "unmatched"):
            hosts.verify(self.trial, fixture, self.directory)

    def test_scores_checked_against_saved_checkpoints(self):
        changed = deepcopy(self.reports)
        changed[0]["proof"]["evaluation"]["bitsPerByte"] += .25
        with self.assertRaisesRegex(ValueError, "document score"):
            hosts.verify(self.trial, changed, self.directory, single_host=True)
        changed[0]["preservedCheckpoint"] = "0"*64
        with self.assertRaisesRegex(ValueError, "checkpoint digest"):
            hosts.verify(self.trial, changed, self.directory, single_host=True)

    def test_receipt_mismatch_or_interrupted_replay_fails(self):
        for index, key, bad in [(0, "source", "0"*64), (1, "run", "1"*32), (2, "rank", 3),
                                (2, "kernel", "a"*64), (0, "failedWaveSeconds", float("nan")),
                                (3, "sessions", []), (0, "sessions", [])]:
            bad_reports = deepcopy(self.reports)
            bad_reports[index][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                hosts.verify(self.trial, bad_reports, self.directory, single_host=True)
        for key, bad in [("receipt", "0"*32), ("windows", 3), ("maxRSSKiB", -1), ("interruptedSequence", 1)]:
            bad_reports = deepcopy(self.reports)
            bad_reports[3]["sessions"][0][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                hosts.verify(self.trial, bad_reports, self.directory, single_host=True)


if __name__ == "__main__":
    unittest.main()
