#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Verify same-commit manual GitHub checks. Only --start requests CI. Never tag or publish."""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time

REPO = "desalvo/stratotensor"
BOOT = "ci.yml"
APPLE = "macos.yml"
OS = ("ubuntu-24.04", "ubuntu-24.04-arm", "windows-2022")
NATIVE = "macOS 26 ARM64 build and model parser"
REQUIRED = {
    BOOT: ("scope", "studio", "rust-ffi", "sanitizer", "bootstrap-gate",
           *(f"{job} ({os})" for os in OS for job in ("build", "model-parser"))),
    APPLE: ("scope", NATIVE, "rc-evidence"),
}
STEPS = {
    NATIVE: ("Run cmake -S . -B build", "Run cmake --build build", "Run ctest --test-dir build",
             "Test the Rust model parser"),
    "rc-evidence": ("Require macOS and full Bootstrap CI on the same candidate",),
    "studio": ("Validate multilayer sparse pretraining and replay", "Studio browser conversation smoke"),
}


class Blocked(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def api(path, payload=None):
    cmd = ["gh", "api", "--hostname", "github.com", f"repos/{REPO}/{path}"]
    if payload is not None:
        cmd.extend(["--method", "POST", "--input", "-"])
    result = subprocess.run(cmd, input=json.dumps(payload) if payload else None, text=True,
                            capture_output=True, timeout=40)
    require(result.returncode == 0, "GitHub request failed. Check access and the run list before retrying.")
    return json.loads(result.stdout) if result.stdout.strip() else None


def current(sha):
    require(api("git/ref/heads/main")["object"]["sha"] == sha, "main has moved")


def latest(flow, sha):
    result = api(f"actions/workflows/{flow}/runs?event=workflow_dispatch&head_sha={sha}&per_page=100")
    runs = result["workflow_runs"]
    require(result["total_count"] == len(runs), "incomplete workflow history")
    if not runs:
        return None
    run = max(runs, key=lambda x: x["id"])
    require(type(run["id"]) is int and run["id"] > 0 and run["head_sha"] == sha and
            run["event"] == "workflow_dispatch" and run["head_branch"] == "main" and
            run["head_repository"]["full_name"] == REPO and run["path"] == ".github/workflows/"+flow,
            "unexpected branch, revision, repository or trigger")
    return run


def verified(flow, run):
    require(run and run["status"] == "completed" and run["conclusion"] == "success",
            f"{flow} needs a successful manual run")
    rid, attempt = run["id"], run["run_attempt"]
    require(type(attempt) is int and attempt > 0, "missing run attempt")
    result = api(f"actions/runs/{rid}/jobs?filter=latest&per_page=100")
    jobs = result["jobs"]
    require(result["total_count"] == len(jobs), "incomplete job list")
    proof = {}
    for name in REQUIRED[flow]:
        items = [j for j in jobs if j["name"] == name]
        require(len(items) == 1, f"missing or duplicate job {name}")
        job = items[0]
        require(job["run_id"] == rid and job["head_sha"] == run["head_sha"] and
                job["status"] == "completed" and job["conclusion"] == "success", f"check failed for {name}")
        for prefix in STEPS.get(name, ()):
            hits = [s for s in job["steps"] if s["name"].startswith(prefix)]
            require(len(hits) == 1 and hits[0]["conclusion"] == "success", f"missing or failed step {prefix}")
        proof[name] = job["id"]
    return dict(url=f"https://github.com/{REPO}/actions/runs/{rid}", attempt=attempt, jobs=proof)


def timestamp(value):
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.tzinfo is not None, "invalid time zone")
    return stamp


def dispatch(flow, sha, end):
    current(sha)
    before = latest(flow, sha)
    require(not before or before["status"] == "completed", f"{flow} already running")
    if flow == BOOT:
        # A new dispatch shares a concurrency group with the push on main.
        running = api("actions/workflows/ci.yml/runs?branch=main&per_page=100")
        require(all(r["status"] == "completed" for r in running["workflow_runs"]),
                "wait for existing main checks before requesting Bootstrap")
    body = {"ref": "main"}
    if flow == APPLE:
        body["inputs"] = {"require_rc_evidence": "true"}
    api(f"actions/workflows/{flow}/dispatches", body)
    observed = None
    while time.monotonic() < end:
        current(sha)
        run = latest(flow, sha)
        if run and (not before or run["id"] > before["id"]):
            if observed is None:
                observed = run["id"]
                print(f"{flow} https://github.com/{REPO}/actions/runs/{observed}", file=sys.stderr)
            require(run["id"] == observed, "another dispatch superseded this run")
            if run["status"] == "completed":
                return run
        time.sleep(20)
    raise Blocked("wait expired, runs were not cancelled. Inspect Actions before retrying")


def check(sha, start=False):
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "use a full lower-case commit SHA")
    current(sha)
    deadline = time.monotonic()+5400
    runs, proof = {}, {}
    for flow in (BOOT, APPLE):
        run = dispatch(flow, sha, deadline) if start else latest(flow, sha)
        proof[flow] = verified(flow, run)
        runs[flow] = run
    require(timestamp(runs[BOOT]["updated_at"]) <= timestamp(runs[APPLE]["created_at"]),
            "macOS was requested before the latest Bootstrap completion")
    for flow, original in runs.items():
        fresh = latest(flow, sha)
        require(fresh and all(fresh[k] == original[k] for k in ("id", "run_attempt", "status", "conclusion")),
                "evidence changed during verification")
    current(sha)
    return dict(repository=REPO, commit=sha, manualCIPassed=True, workflows=proof,
                scope="Manual CI only. Hardware, product acceptance, signing and publication are separate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    parser.add_argument("--start", action="store_true", help="dispatch Bootstrap then macOS after success")
    args = parser.parse_args()
    try:
        result = check(args.sha, args.start)
    except (Blocked, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, Blocked) else "missing gh, invalid response or transport error"
        print(json.dumps(dict(manualCIPassed=False, error=reason)), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
