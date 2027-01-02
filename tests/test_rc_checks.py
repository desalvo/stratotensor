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
        for num, flow in enumerate(rc.MANUAL + rc.EXTRA + rc.VIRTUAL, 1):
            self.runs[flow] = dict(id=num, head_sha=SHA, event="workflow_dispatch", head_branch="main",
                                   path=".github/workflows/"+flow, head_repository=dict(full_name=rc.REPO),
                                   status="completed", conclusion="success", run_attempt=1,
                                   created_at=f"2026-12-26T01:0{num}:00Z", updated_at=f"2026-12-26T01:0{num}:50Z")
            if flow in rc.EXTRA + rc.VIRTUAL:
                self.runs[flow]["event"] = "push"
            self.jobs[num] = [dict(id=num*100+i, name=name, status="completed", conclusion="success",
                                   head_sha=SHA, run_id=num,
                                   steps=[dict(name=title, status="completed", conclusion="success")
                                          for title in rc.steps(flow, name)])
                              for i,name in enumerate(rc.REQUIRED[flow] + rc.ADDITIONAL.get(flow, ()))]
        self.enabled = set(self.runs)
        self.additional = {}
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
            query = "event=workflow_dispatch" if flow in rc.MANUAL else "branch=main"
            self.assertIn(query+"&head_sha="+SHA, path)
            rows = [self.runs[flow]] if flow in self.enabled else []
            rows.extend(self.additional.get(flow, []))
            return {"total_count":len(rows), "workflow_runs":deepcopy(rows)}
        self.assertIn("/jobs?filter=latest", path)
        jobs = self.jobs[int(path.split("/")[2])]
        return {"total_count":len(jobs), "jobs":deepcopy(jobs)}

    def test_read_only_default(self):
        result = rc.check(SHA)
        self.assertTrue(result["manualCIPassed"])
        self.assertEqual(result["verifiedJobs"], 14)
        self.assertNotIn("extendedCIPassed", result)
        self.assertEqual(len(result["workflows"][rc.BOOT]["jobs"]), 11)
        self.assertIn("rc-evidence", result["workflows"][rc.APPLE]["jobs"])
        self.assertEqual(self.writes, [])

    def test_xcode_sdk_proof_required_on_both_mac_jobs(self):
        for flow, label in ((rc.APPLE, rc.NATIVE), (rc.TRIAL, "trial (xcode-27)")):
            job = next(item for item in self.jobs[self.runs[flow]["id"]] if item["name"] == label)
            step = next(s for s in job["steps"] if s["name"] == "Verify Xcode 27 and macOS SDK")
            step["conclusion"] = "skipped"
            with self.assertRaises(rc.Blocked):
                rc.check(SHA, extended=True)
            step["conclusion"] = "success"

    def test_extended_mixed_history_is_read_only(self):
        self.runs[rc.CLUSTER]["event"] = "workflow_dispatch"
        # An older failure and an unrelated trigger cannot replace the latest eligible run.
        self.additional[rc.TRIAL] = [dict(self.runs[rc.TRIAL], id=1, conclusion="failure"),
                                     dict(self.runs[rc.TRIAL], id=30, event="pull_request")]
        result = rc.check(SHA, extended=True)
        self.assertTrue(result["manualCIPassed"])
        self.assertTrue(result["extendedCIPassed"])
        self.assertEqual(result["verifiedJobs"], 23)
        flows = result["workflows"]
        self.assertEqual([len(flows[f]["jobs"]) for f in rc.EXTRA], [3, 2, 4])
        self.assertEqual(flows[rc.CLUSTER]["event"], "workflow_dispatch")
        self.assertEqual(flows[rc.TRIAL]["event"], "push")
        self.assertIn("trial (xcode-27)", flows[rc.TRIAL]["jobs"])
        self.assertIn("packages (ubuntu-24.04-arm)", flows[rc.PREVIEW]["jobs"])
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, start=True, extended=True)
        for flow in rc.EXTRA:
            with self.assertRaises(rc.Blocked):
                rc.dispatch(flow, SHA, 0)
        self.assertEqual(self.writes, [])

    def test_extended_rejects_stale_incomplete_or_untrusted_runs(self):
        for flow in rc.EXTRA:
            run = self.runs[flow]
            for key, value in (("head_branch", "dev"), ("head_sha", "b"*40), ("event", "pull_request"),
                               ("head_repository", dict(full_name="another/fork")), ("path", "other.yml")):
                with self.subTest(flow=flow, key=key), patch.dict(run, {key:value}), self.assertRaises(rc.Blocked):
                    rc.check(SHA, extended=True)
            for event in ("push", "workflow_dispatch"):
                newer = dict(run, event=event, id=99, status="in_progress", conclusion=None)
                with patch.dict(self.additional, {flow:[newer]}), self.assertRaises(rc.Blocked):
                    rc.check(SHA, extended=True)
            self.enabled.remove(flow)
            with self.assertRaises(rc.Blocked):
                rc.check(SHA, extended=True)
            self.enabled.add(flow)
        self.assertEqual(self.writes, [])

    def test_extended_requires_all_nine_extra_jobs_and_their_critical_steps(self):
        for flow in rc.EXTRA:
            run_id = self.runs[flow]["id"]
            jobs = self.jobs[run_id]
            for job in [j for j in jobs if j["name"] in rc.REQUIRED[flow]]:
                with self.subTest(name=job["name"]):
                    with patch.dict(self.jobs, {run_id:[j for j in jobs if j != job]}), self.assertRaises(rc.Blocked):
                        rc.check(SHA, extended=True)
                    with patch.dict(job, steps=[]), self.assertRaises(rc.Blocked):
                        rc.check(SHA, extended=True)
                    self.assertTrue(job["steps"])
                    for step in job["steps"]:
                        with patch.dict(step, conclusion="skipped"), self.assertRaises(rc.Blocked):
                            rc.check(SHA, extended=True)
        self.assertEqual(self.writes, [])

    def test_extended_rechecks_latest_evidence(self):
        def changed(path, payload=None):
            data = self.api(path, payload)
            if path.startswith("actions/runs/5/jobs?"):
                self.runs[rc.TRIAL]["run_attempt"] += 1
            return data
        with patch.object(rc, "api", side_effect=changed), self.assertRaisesRegex(rc.Blocked, "evidence changed"):
            rc.check(SHA, extended=True)
        self.assertEqual(self.writes, [])

    def test_virtual_requires_all_labs_and_test_signatures(self):
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, virtual=True)
        for job in self.jobs[1] + self.jobs[2]:
            if job["name"] == rc.NATIVE:
                job["steps"].append(dict(name="Build the Metal probe and check Q4_K when a device is exposed",
                                         status="completed", conclusion="success"))
            if job["name"] == "studio":
                job["steps"][-1]["name"] += " (synthetic service and local speech recognition)"
                job["steps"].append(dict(name="Validate paired cancellation and large model admission",
                                         status="completed", conclusion="success"))
            if job["name"] == "rust-ffi":
                job["steps"].append(dict(name="Run sustained packed worker cancellation and recovery",
                                         status="completed", conclusion="success"))
        record = rc.check(SHA, virtual=True)
        self.assertTrue(record["virtualCIPassed"])
        self.assertFalse(record["stableQualified"])
        self.assertFalse(record["publicationAuthorized"])
        self.assertEqual(record["verifiedJobs"], 34)
        self.assertEqual(record["requiredJobs"], 34)
        for jobs in self.jobs.values():
            for job in jobs:
                with self.subTest(job=job["name"]), patch.dict(job, conclusion="skipped"), self.assertRaises(rc.Blocked):
                    rc.check(SHA, virtual=True)
        with self.assertRaises(rc.Blocked):
            rc.check(SHA, start=True, virtual=True)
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
            rows = [j for j in self.jobs[number] if j["name"] in rc.REQUIRED[rc.MANUAL[number-1]]]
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
