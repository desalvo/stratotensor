# SPDX-License-Identifier: EUPL-1.2
"""Synthetic GitHub responses. Never contact a remote repository from these tests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import rc_checks as rc

SHA = "a"*40


class Evidence(unittest.TestCase):
    def setUp(self):
        self.runs = {}
        self.jobs = {}
        self.writes = []
        self.head = SHA
        for num, flow in enumerate((rc.BOOT, rc.APPLE), 1):
            self.runs[flow] = dict(id=num, head_sha=SHA, event="workflow_dispatch", head_branch="main",
                                   path=".github/workflows/"+flow, head_repository=dict(full_name=rc.REPO),
                                   status="completed", conclusion="success", run_attempt=1,
                                   created_at=f"2026-12-26T01:0{num}:00Z", updated_at=f"2026-12-26T01:0{num}:50Z")
            self.jobs[num] = [dict(id=num*100+i, name=name, status="completed", conclusion="success",
                                   head_sha=SHA, run_id=num,
                                   steps=[dict(name=title, conclusion="success") for title in rc.STEPS.get(name, ())])
                              for i,name in enumerate(rc.REQUIRED[flow])]
        self.enabled = {rc.BOOT, rc.APPLE}
        self.busy = False
        mock = patch.object(rc, "api", side_effect=self.api)
        mock.start()
        self.addCleanup(mock.stop)

    def api(self, path, payload=None):
        if path == "git/ref/heads/main":
            return {"object": {"sha":self.head}}
        if path == "actions/workflows/ci.yml/runs?branch=main&per_page=100":
            return {"workflow_runs":[{"status":"in_progress" if self.busy else "completed"}]}
        if path.startswith("actions/workflows/"):
            flow = path.split("/")[2]
            if path.endswith("/dispatches"):
                self.writes.append((flow,payload))
                self.enabled.add(flow)
                return
            self.assertIn("event=workflow_dispatch&head_sha="+SHA, path)
            rows = [self.runs[flow]] if flow in self.enabled else []
            return {"total_count":len(rows), "workflow_runs":deepcopy(rows)}
        self.assertIn("/jobs?filter=latest", path)
        jobs = self.jobs[int(path.split("/")[2])]
        return {"total_count":len(jobs), "jobs":deepcopy(jobs)}

    def test_read_only_default(self):
        result = rc.check(SHA)
        self.assertTrue(result["manualCIPassed"])
        self.assertEqual(len(result["workflows"][rc.BOOT]["jobs"]), 11)
        self.assertIn("rc-evidence", result["workflows"][rc.APPLE]["jobs"])
        self.assertEqual(self.writes, [])

    def test_order_and_explicit_gate(self):
        self.enabled.clear()
        rc.check(SHA, start=True)
        self.assertEqual(self.writes, [(rc.BOOT, {"ref":"main"}),
                         (rc.APPLE, {"ref":"main", "inputs":{"require_rc_evidence":"true"}})])

    def test_busy_or_moved_branch_never_dispatches(self):
        self.busy = True
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, start=True)
        self.busy = False
        self.head = "b"*40
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, start=True)
        self.assertEqual(self.writes, [])

    def test_failed_bootstrap_stops_chain(self):
        self.enabled.clear()
        self.jobs[1][1]["conclusion"] = "failure"
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, start=True)
        self.assertEqual(self.writes, [(rc.BOOT, {"ref":"main"})])

    def test_wrong_workflow_event_or_source(self):
        for key,value in (("path","other.yml"),("head_sha","b"*40),("event","push"),("head_branch","other"),
                          ("head_repository",dict(full_name="another/fork")),("conclusion","cancelled"),
                          ("created_at","2026-12-26T01:01:40Z")):
            with self.subTest(key=key), patch.dict(self.runs[rc.APPLE], {key:value}), self.assertRaises(rc.Blocked):
                rc.check(SHA)

    def test_missing_duplicate_skipped_or_failed_job(self):
        for number in (1, 2):
            rows = self.jobs[number]
            for bad in (rows[:-1], rows+[rows[-1]], rows[:-1]+[{**rows[-1], "conclusion":"skipped"}],
                        rows[:-1]+[{**rows[-1], "head_sha":"0"*40}]):
                with patch.dict(self.jobs,{number:bad}), self.assertRaises(rc.Blocked):
                    rc.check(SHA)
        for step in self.jobs[2][1]["steps"]:
            with patch.dict(step,conclusion="failure"), self.assertRaises(rc.Blocked):
                rc.check(SHA)

    def test_rerun_during_verification_is_rejected(self):
        original = self.api
        def changing(path, payload=None):
            data = original(path, payload)
            if path.startswith("actions/runs/2/jobs?"):
                self.runs[rc.BOOT]["run_attempt"] += 1
            return data
        with patch.object(rc,"api",side_effect=changing), self.assertRaises(rc.Blocked):
            rc.check(SHA)

    def test_empty_history_and_bad_sha(self):
        self.enabled.clear()
        for sha in (SHA, "main", "a"*7, SHA+"?"):
            with self.assertRaises(rc.Blocked):
                rc.check(sha)
        self.assertEqual(self.writes, [])


if __name__ == "__main__":
    unittest.main()
