# SPDX-License-Identifier: EUPL-1.2
"""Bind RC13 Studio, plugins and the installed benchmark test to one main push."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import rc_checks as rc

STUDIO = "studio-rpm.yml"
KIT = "rc13-fieldkit.yml"
RECEIPT = "virtual-rc.yml"
COMPARE = "qwen-comparison.yml"


def push(flow, sha):
    result = rc.api(f"actions/workflows/{flow}/runs?branch=main&event=push&head_sha={sha}&per_page=100")
    runs = result["workflow_runs"]
    rc.require(len(runs) == result["total_count"] == 1, f"need one {flow} push")
    run, = runs
    rc.require(run["path"] == f".github/workflows/{flow}" and run["head_sha"] == sha and
               run["event"] == "push" and run["head_branch"] == "main" and
               run["head_repository"]["full_name"] == rc.REPO and
               "[rc13-dnf]" in run["head_commit"]["message"] and
               type(run["run_number"]) is int and run["run_number"] > 0, "unexpected build")
    return run


def green(run):
    return run and run["status"] == "completed" and run["conclusion"] == "success"


def wait_for(get, label, deadline):
    print(f"Waiting for {label}", file=sys.stderr, flush=True)
    while time.monotonic() < deadline:
        run = get()
        if run and run["status"] == "completed":
            rc.require(green(run), f"check {label} failed, see {run['html_url']}")
            print(run["html_url"], file=sys.stderr, flush=True)
            return run
        time.sleep(30)
    raise rc.Blocked(f"timed out waiting for {label}")


def qualify(sha):
    # Bootstrap push and dispatch share a cancellation group. Always finish the push first.
    end = time.monotonic() + 140 * 60
    wait_for(lambda: push(rc.BOOT, sha), rc.BOOT, end)
    for flow in rc.MANUAL:
        current = rc.latest(flow, sha)
        if not current:
            current = rc.dispatch(flow, sha, end)
        elif current["status"] != "completed":
            current = wait_for(lambda: rc.latest(flow, sha), flow, end)
        rc.verified(flow, current, virtual=True)
    for flow in (*rc.EXTRA, *rc.VIRTUAL, KIT, COMPARE):
        wait_for(lambda: push(flow, sha), flow, end)
    proof = rc.check(sha, virtual=True)
    print(json.dumps(proof, indent=2))
    if not rc.latest(RECEIPT, sha):
        rc.current(sha)
        rc.api(f"actions/workflows/{RECEIPT}/dispatches", {"ref": "main"})
    wait_for(lambda: rc.latest(RECEIPT, sha), RECEIPT, end)
    rc.current(sha)


def contents(build):
    version = f"0.1.0-0.early.{build}.rc13.el10.x86_64.rpm"
    def plugins(backend):
        return {f"stratotensor-plugin-{engine}-{backend}-{version}" for engine in ("ggml", "llamacpp", "native")}
    server = plugins("hip") | {f"stratotensor-{name}-{version}" for name in
                               ("studio-server", "plugin-npu-lemonade", "plugin-searxng")}
    server.add(f"stratotensor-lemonade-server-2026.51.5-1.early.{build}.rc13.el10.x86_64.rpm")
    return server, plugins("cuda"), {f"stratotensor-rc13-0.1.0-0.rc13.{build}.el10.x86_64.rpm"}


def verify(folder, expected):
    rc.require({p.name for p in folder.glob("*.rpm")} == expected, "wrong RPM set")
    manifest = folder / "SHA256SUMS"
    rc.require(manifest.is_file() and not manifest.is_symlink(), "invalid manifest")
    lines = manifest.read_text().splitlines()
    for name in sorted(expected):
        path = folder / name
        rc.require(path.is_file() and not path.is_symlink() and path.stat().st_size, "invalid RPM")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        rc.require([line for line in lines if line.endswith(" " + name)] == [f"{digest}  {name}"],
                   f"unverified {name}")


def stage(sha):
    studio, kit = push(STUDIO, sha), push(KIT, sha)
    build = studio["run_number"]
    rc.require(str(studio["id"]) == os.environ["SOURCE_RUN"] and str(build) == os.environ["BUILD"]
               and green(studio) and green(kit) and green(push(COMPARE, sha))
               and green(rc.latest(RECEIPT, sha)), "missing matching RC13 evidence")
    rc.check(sha, virtual=True)
    info = json.loads(subprocess.check_output(
        ["gh", "release", "view", "server-packages-early", "--json", "isPrerelease,isDraft"]))
    rc.require(info["isPrerelease"] and not info["isDraft"], "expected the existing Early prerelease")
    # Restore the previous signed window only. There are no unsigned RC release assets.
    subprocess.run(["bash", "dnf/prepare.sh"], check=True,
                   env={**os.environ, "SOURCE_RUN": "", "BUILD": "", "RESTORE_ONLY": "1"})
    groups = contents(build)
    dest = Path("site/early-release/dnf")
    data = [(studio, "studio-server-el10-x86_64"), (studio, "studio-cuda-el10-x86_64"),
            (kit, "rc13-fieldkit-el10-x86_64-" + sha)]
    for (run, name), expected in zip(data, groups, strict=True):
        folder = Path("verified") / name
        subprocess.run(["gh", "run", "download", str(run["id"]), "-n", name, "-D", str(folder)], check=True)
        verify(folder, expected)
        if run == kit:
            for file, status in (("offline-smoke.json", "ok"), ("installed-cpu.json", "partial")):
                report = json.loads((folder / file).read_bytes())
                rc.require(report["schema"] == "stratotensor.fieldkit.v1" and report["commit"] == sha and
                           report["status"] == status, "unexpected installed test report")
        for file in expected:
            rc.require(not (dest / file).exists(), "refusing to re-sign an existing NEVRA")
            shutil.copyfile(folder / file, Path("incoming") / file)
    rc.current(sha)


if __name__ == "__main__":
    revision = os.environ["GITHUB_SHA"]
    rc.require(re.fullmatch("[0-9a-f]{40}", revision) and os.environ["GITHUB_REPOSITORY"] == rc.REPO,
               "unexpected repository or revision")
    rc.current(revision)
    if sys.argv[1:] == ["sequence"]:
        print(push(STUDIO, revision)["run_number"])
    elif sys.argv[1:] == ["qualify"]:
        qualify(revision)
    elif sys.argv[1:] == ["stage"]:
        stage(revision)
    else:
        raise SystemExit("expected sequence, qualify or stage")
