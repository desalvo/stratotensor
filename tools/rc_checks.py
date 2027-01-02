#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Verify same-commit GitHub checks. Only --start requests CI. Never tag or publish."""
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
TRIAL = "trial.yml"
CLUSTER = "cluster.yml"
PREVIEW = "package-preview.yml"
MANUAL = (BOOT, APPLE)
EXTRA = (TRIAL, CLUSTER, PREVIEW)
PERFORMANCE, SIGNING, QWEN = "performance.yml", "repository-test.yml", "native-qwen.yml"
VIRTUAL = (PERFORMANCE, SIGNING, QWEN)
ADDITIONAL = {BOOT: ("assurance",), CLUSTER: ("virtual-training",),
              QWEN: ("dense (8B)", "dense (14B)", "dense (32B)"), PERFORMANCE: ("sdk (hip)", "sdk (cuda)")}
LINUX = ("ubuntu-24.04", "ubuntu-24.04-arm")
OS = (*LINUX, "windows-2022")
NATIVE = "Xcode 27 ARM64 build and model parser"
REQUIRED = {
    BOOT: ("scope", "studio", "rust-ffi", "sanitizer", "bootstrap-gate",
           *(f"{job} ({os})" for os in OS for job in ("build", "model-parser"))),
    APPLE: ("scope", NATIVE, "rc-evidence"),
    TRIAL: ("trial (ubuntu-24.04)", "trial (ubuntu-24.04-arm)", "trial (xcode-27)"),
    CLUSTER: ("distributed-training", "quorum"),
    PERFORMANCE: ("hosted", "hosted-cpu-baselines"),
    SIGNING: ("verify",),
    QWEN: ("native",),
    PREVIEW: tuple(f"{job} ({os})" for os in LINUX for job in ("packages", "oci")),
}
CMAKE = ("Run cmake -S . -B build", "Run cmake --build build", "Run ctest --test-dir build")
PORTABLE = ("Build and pack", "Run extracted trial with pinned weights")
STEPS = {
    "scope": ("Run python3 -B tests/test_ci_scope.py", "Run python3 -B .github/ci_scope.py"),
    "rust-ffi": ("Run python3 tests/decoder_bridge.py", "Native Linux HTTP service integration"),
    "sanitizer": CMAKE,
    "bootstrap-gate": ("Run set -eu",),
    **{f"build ({os})": CMAKE + (("Verify native CPU kernels from pinned source",)
                               if os.startswith("ubuntu-") else ()) for os in OS},
    **{f"model-parser ({os})": ("Run cargo test --manifest-path rust/strato-model/Cargo.toml --locked --offline",)
       for os in OS},
    NATIVE: ("Verify Xcode 27 and macOS SDK",) + CMAKE + ("Test the Rust model parser",),
    "rc-evidence": ("Require macOS and full Bootstrap CI on the same candidate",),
    "studio": ("Validate multilayer sparse pretraining and replay", "Studio browser conversation smoke"),
    "trial (xcode-27)": ("Verify Xcode 27 and macOS SDK", "Select Python 3.12 on Apple Silicon", *PORTABLE),
    "trial (ubuntu-24.04)": (*PORTABLE, "Exercise extracted Linux kit on Rocky 10",
                             "Verify install, restart and persistent RAG in a disposable systemd user session"),
    "trial (ubuntu-24.04-arm)": (*PORTABLE, "Alternate portable ARM64 decoders on the same host and compare token IDs"),
    "virtual-training": ("Replay interrupted training across four Linux guests",),
    "assurance": ("Run mapped security controls and review pinned wheels",),
    "verify": ("Build unsigned preview packages", "Test disposable signing key and repository metadata"),
    "native": ("Require Qwen3 CPU parity, grounding and host attention replay",),
    **{job: ("Verify large native Qwen chat and stream recovery",) for job in ADDITIONAL[QWEN]},
    **{job: ("Compile native accelerator workers",) for job in ADDITIONAL[PERFORMANCE]},
    "hosted": ("Verify the shared quantized projection on software Vulkan", "Run python3 -m unittest discover"),
    "hosted-cpu-baselines": ("Run bash benchmarks/hosted_cpu.sh",),
    "distributed-training": ("Recover training after losing a worker on a private bridge",),
    "quorum": ("Run node --test apps/cluster/*.test.mjs", "Three-member leader failure, quorum loss and encrypted recovery"),
    **{f"packages ({os})": ("Run python3 -B packaging/test_evidence.py",
                            "Run bash packaging/build-preview.sh DEB && bash packaging/verify-preview.sh deb",
                            "Run bash packaging/build-preview.sh RPM && bash packaging/verify-preview.sh rpm")
       for os in LINUX},
    **{f"oci ({os})": ("Run docker build --iidfile", "Run bash packaging/oci/verify.sh") for os in LINUX},
}


def steps(flow, name):
    if flow == BOOT and name == "scope":
        return (*STEPS[name], "Check tracked credentials and scan the checkout with Gitleaks")
    return STEPS[name]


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
    # Select the newest record before checking success. A pending or failed
    # replacement must never be hidden by choosing an older green run.
    query = "event=workflow_dispatch" if flow in MANUAL else "branch=main"
    result = api(f"actions/workflows/{flow}/runs?{query}&head_sha={sha}&per_page=100")
    runs = result["workflow_runs"]
    require(result["total_count"] == len(runs), "incomplete workflow history")
    if flow in MANUAL:
        require(all(r["event"] == "workflow_dispatch" for r in runs), "unexpected manual workflow trigger")
    candidates = [r for r in runs if r["event"] in ("workflow_dispatch", "push")]
    if not candidates:
        return None
    run = max(candidates, key=lambda x: x["id"])
    require(type(run["id"]) is int and run["id"] > 0 and run["head_sha"] == sha and
            run["head_branch"] == "main" and
            run["head_repository"]["full_name"] == REPO and run["path"] == ".github/workflows/"+flow,
            "unexpected branch, revision, repository or trigger")
    return run


def verified(flow, run, *, virtual=False):
    require(run and run["status"] == "completed" and run["conclusion"] == "success",
            f"{flow} needs a successful {'manual' if flow in MANUAL else 'push or manual'} run")
    rid, attempt = run["id"], run["run_attempt"]
    require(type(attempt) is int and attempt > 0, "missing run attempt")
    result = api(f"actions/runs/{rid}/jobs?filter=latest&per_page=100")
    jobs = result["jobs"]
    require(result["total_count"] == len(jobs), "incomplete job list")
    proof = {}
    required = REQUIRED[flow] + (ADDITIONAL.get(flow, ()) if virtual else ())
    for name in required:
        items = [j for j in jobs if j["name"] == name]
        require(len(items) == 1, f"missing or duplicate job {name}")
        job = items[0]
        require(type(job["id"]) is int and job["id"] > 0 and job["id"] not in proof.values() and
                job["run_id"] == rid and job["head_sha"] == run["head_sha"] and
                job["status"] == "completed" and job["conclusion"] == "success", f"check failed for {name}")
        expected = steps(flow, name)
        if virtual and name == NATIVE:
            expected += ("Build the Metal probe and check Q4_K when a device is exposed",)
        if virtual and name == "studio":
            expected = (*expected[:-1], "Studio browser conversation smoke (synthetic service and local speech recognition)",
                        "Validate paired cancellation and large model admission")
        if virtual and name == "rust-ffi":
            expected += ("Run sustained packed worker cancellation and recovery",)
        for prefix in expected:
            hits = [s for s in job["steps"] if isinstance(s.get("name"), str) and s["name"].startswith(prefix)]
            require(len(hits) == 1 and hits[0]["status"] == "completed" and hits[0]["conclusion"] == "success",
                    f"{name} missing or failed step {prefix}")
        proof[name] = job["id"]
    return dict(url=f"https://github.com/{REPO}/actions/runs/{rid}", event=run["event"], attempt=attempt, jobs=proof)


def timestamp(value):
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.tzinfo is not None, "invalid time zone")
    return stamp


def dispatch(flow, sha, end):
    require(flow in MANUAL, "only Bootstrap and macOS can be dispatched")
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


def check(sha, start=False, *, extended=False, virtual=False):
    extended = extended or virtual
    require(not (start and extended), "--extended is read-only and cannot be combined with --start")
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "use a full lower-case commit SHA")
    current(sha)
    deadline = time.monotonic()+5400
    runs, proof = {}, {}
    for flow in MANUAL:
        run = dispatch(flow, sha, deadline) if start else latest(flow, sha)
        proof[flow] = verified(flow, run, virtual=virtual)
        runs[flow] = run
    require(timestamp(runs[BOOT]["updated_at"]) <= timestamp(runs[APPLE]["created_at"]),
            "macOS was requested before the latest Bootstrap completion")
    if extended:
        for flow in EXTRA + (VIRTUAL if virtual else ()):
            runs[flow] = latest(flow, sha)
            proof[flow] = verified(flow, runs[flow], virtual=virtual)
    for flow, original in runs.items():
        fresh = latest(flow, sha)
        require(fresh and all(fresh[k] == original[k] for k in ("id", "event", "run_attempt", "status", "conclusion")),
                "evidence changed during verification")
    current(sha)
    result = dict(repository=REPO, commit=sha, manualCIPassed=True, workflows=proof,
                  verifiedJobs=sum(len(entry["jobs"]) for entry in proof.values()))
    if extended:
        result["extendedCIPassed"] = True
    scope = "Manual CI, Portable Studio, cluster and package previews." if extended else "Manual CI only."
    if virtual:
        count = sum(map(len, REQUIRED.values())) + sum(map(len, ADDITIONAL.values()))
        require(count == result["verifiedJobs"], "virtual matrix incomplete")
        result.update(virtualCIPassed=True, requiredJobs=count, stableQualified=False, publicationAuthorized=False)
        scope = "Virtual RC CI including four Linux guests, CPU comparisons, Qwen3, controls and test signatures."
    result["scope"] = scope + " Hardware, product acceptance, signing and publication are separate."
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="dispatch Bootstrap then macOS after success")
    mode.add_argument("--extended", action="store_true",
                      help="also verify the latest main trial, cluster and package runs (read only)")
    mode.add_argument("--virtual-rc", action="store_true", help="verify full virtual RC matrix and test signatures, read only")
    args = parser.parse_args()
    try:
        result = check(args.sha, args.start, extended=args.extended, virtual=args.virtual_rc)
    except (Blocked, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, Blocked) else "missing gh, invalid response or transport error"
        key = "virtualCIPassed" if args.virtual_rc else "extendedCIPassed" if args.extended else "manualCIPassed"
        print(json.dumps({key: False, "error": reason}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
