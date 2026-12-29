# SPDX-License-Identifier: EUPL-1.2
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc15
from retention import retain


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "early-release/dnf"
        self.dest.mkdir(parents=True)
        self.files = set.union(*rc15.contents(85))

    def test_artifacts(self):
        self.assertEqual(len(self.files), 11)
        lines = []
        for name in self.files:
            (self.dest / name).write_text(name)
            lines.append(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}")
        manifest = self.dest / "SHA256SUMS"
        manifest.write_text("\n".join(lines))
        rc15.verify(self.dest, self.files)
        (self.dest / "extra.rpm").touch()
        with self.assertRaises(rc15.rc.Blocked):
            rc15.verify(self.dest, self.files)
        (self.dest / "extra.rpm").unlink()
        manifest.write_text("\n".join(lines + lines))
        with self.assertRaises(rc15.rc.Blocked):
            rc15.verify(self.dest, self.files)
        manifest.write_text("\n".join(lines))
        (self.dest / sorted(self.files)[0]).write_text("different")
        with self.assertRaises(rc15.rc.Blocked):
            rc15.verify(self.dest, self.files)

    def test_rc_window(self):
        for n in range(75, 85):
            (self.dest / f"stratotensor-studio-server-0.1.0-0.early.{n}.el10.x86_64.rpm").touch()
        for name in self.files:
            (self.dest / name).touch()
        self.assertEqual(retain(self.dest, "early-release"), [(i,) for i in range(76, 86)])
        self.assertEqual(len(list(self.dest.glob("*.rpm"))), 20)
        for n in range(86, 96):
            (self.dest / f"stratotensor-studio-server-0.1.0-0.early.{n}.el10.x86_64.rpm").touch()
        retain(self.dest, "early-release")
        self.assertFalse(any(self.dest.glob("*rc15*")))

    def test_missing_kit_or_wrong_sequence(self):
        for name in rc15.contents(85)[0]:
            (self.dest / name).touch()
        with self.assertRaises(ValueError):
            retain(self.dest, "early-release")
        (self.dest / next(iter(rc15.contents(86)[2]))).touch()
        with self.assertRaises(ValueError):
            retain(self.dest, "early-release")

    def test_upgrade_candidate_boundary(self):
        for name in rc15.contents(87)[0] | rc15.contents(87)[2]:
            (self.dest / name.replace("rc15", "rc11")).touch()
        for name in self.files:
            (self.dest / name).touch()
        self.assertEqual(retain(self.dest, "early-release"), [(85,), (87,)])
        kit = next(self.dest.glob("stratotensor-rc11-*.rpm"))
        kit.rename(self.dest / kit.name.replace("rc11", "rc15"))
        with self.assertRaises(ValueError):
            retain(self.dest, "early-release")

    def test_five_generations(self):
        for i in (11, 12, 13, 14, 15):
            for name in set.union(*rc15.contents(76+i)):
                (self.dest / name.replace("rc15", "rc"+str(i))).touch()
        self.assertEqual(retain(self.dest,"early-release"), [(87,), (88,), (89,), (90,), (91,)])

    def test_no_rc_in_stable(self):
        root = self.dest.parents[1] / "stable/dnf"
        root.mkdir(parents=True)
        for item in self.files:
            (root / item.replace(".early.", ".stable.")).touch()
        with self.assertRaises(ValueError):
            retain(root, "stable")

    def test_push_origin(self):
        run = dict(path=".github/workflows/studio-rpm.yml", head_sha="a"*40, event="push",
                   head_branch="main", head_repository={"full_name": rc15.rc.REPO},
                   run_number=85, head_commit={"message": "Test [rc15-dnf]"})
        with patch.object(rc15.rc, "api", return_value={"workflow_runs":[run], "total_count":1}):
            self.assertEqual(rc15.push(rc15.STUDIO, "a"*40), run)
            for key, wrong in (("event","pull_request"), ("head_branch","tmp"), ("head_sha","b"*40),
                               ("head_commit",{"message":"test"}), ("head_repository",{"full_name":"other/repo"})):
                with patch.dict(run, {key: wrong}), self.assertRaises(rc15.rc.Blocked):
                    rc15.push(rc15.STUDIO, "a"*40)


if __name__ == "__main__":
    unittest.main()
