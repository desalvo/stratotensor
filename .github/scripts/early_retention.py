# SPDX-License-Identifier: EUPL-1.2
"""Bound Early storage only after the public Rocky job and signature checks."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dnf"))
import snapshot
from snapshot import require
from retention import EARLY_KEEP

REPO = "desalvo/stratotensor"
RELEASE_ID = 488359019
CHANNEL = "https://desalvo.github.io/stratotensor/early-release"
SIGNER_FILE_SHA256 = "f25e32fd50213b2b5f10f8d96534982d1f7c5209212fde2345f116fbcaf9fd46"
SEEDS = {2, 3, 34}  # dnf/prepare.sh historical cold start
LEGACY = re.compile(r"dnf-el10-([1-9][0-9]*)-([1-9][0-9]*)\.tar\.gz")
RPM = re.compile(
    r"stratotensor-(?:studio-server|plugin-(?:(?:ggml|llamacpp|native)-(?:hip|cuda)|npu-lemonade|searxng)"
    r"|lemonade-server)-[0-9.]+-[0-9]+\.early\.([1-9][0-9]*)\.el10\.x86_64\.rpm(?:\.sha256)?"
)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"]))


def current():
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main"
            and api("commits/main")["sha"] == os.environ["GITHUB_SHA"], "not current main")
    run = api("actions/workflows/early-dnf.yml/runs?branch=main&status=success&per_page=1")["workflow_runs"][0]
    require(run["head_repository"]["full_name"] == REPO and run["head_branch"] == "main" and
            run["conclusion"] == "success" and run["path"] == ".github/workflows/early-dnf.yml",
            "wrong signing workflow")
    return run["id"]


def release():
    data = api("releases/tags/" + snapshot.TAG)
    require(data["id"] == RELEASE_ID and data["tag_name"] == snapshot.TAG
            and data["prerelease"] and not data["draft"], "wrong release")
    assets = {x["name"]: x for x in data["assets"]}
    require(len(assets) == len(data["assets"]), "duplicate release names")
    return assets


def verified_index(run, assets, work):
    jobs = api(f"actions/runs/{run}/jobs")["jobs"]
    digest, = [j["name"].removeprefix("Archive SHA256 ") for j in jobs
               if j["conclusion"] == "success" and j["name"].startswith("Archive SHA256 ")]
    require(re.fullmatch("[a-f0-9]{64}", digest), "missing archive evidence")
    name, = [n for n, a in assets.items() if (m := snapshot.INDEX.fullmatch(n))
             and int(m[1]) == run and a["digest"] == "sha256:" + digest]
    snapshot.download([name], work)
    data = snapshot.read_index(work / name, digest)
    for obj in data["objects"]:
        asset = assets[obj]
        require(asset["state"] == "uploaded" and asset["size"] > 0 and
                asset["digest"] == "sha256:" + snapshot.OBJECT.fullmatch(obj)[2], "missing release object")
    return name, data


def verify_public(data, work):
    # The published release files and both signatures must still match this exact index.
    files = data["files"]
    key = "RPM-GPG-KEY-stratotensor-early"
    require(files[key] == SIGNER_FILE_SHA256, "unexpected Early key")
    for item in [key, "SHA256SUMS", "SHA256SUMS.asc", "dnf/repodata/repomd.xml", "dnf/repodata/repomd.xml.asc"]:
        path = work / item
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-q", "--proto", "=https", "-fsS", "--retry", "4", "--max-time", "30",
                        "-o", str(path), f"{CHANNEL}/{item}?sha256={files[item]}"], check=True)
        require(snapshot.sha(path) == files[item], "public feed differs from snapshot")
    home = work / "trust"
    home.mkdir(mode=0o700)
    gpg = ["gpg", "--homedir", str(home), "--batch", "--no-auto-key-retrieve"]
    subprocess.run([*gpg, "--import", str(work / key)], check=True)
    for name in ("SHA256SUMS", "dnf/repodata/repomd.xml"):
        subprocess.run([*gpg, "--verify", str(work / (name + ".asc")), str(work / name)], check=True)
    signed = (work / "SHA256SUMS").read_text().splitlines()
    expected = [f"{value}  {name}" for name, value in files.items() if name not in ("SHA256SUMS","SHA256SUMS.asc")]
    require(sorted(signed) == sorted(expected), "unverified file inventory")


def check_payload(files, build):
    """Require the full RC set, including the matching kit, before deleting any asset."""
    prefix = "dnf/stratotensor-"
    suffix = ".el10.x86_64.rpm"
    server = f"{prefix}studio-server-0.1.0-0.early.{build}."
    servers = [n for n in files if n.startswith(server)]
    require(len(servers) == 1, "missing or duplicate Studio")
    candidate = servers[0].removeprefix(server).removesuffix(suffix)
    require(re.fullmatch(r"rc[1-9][0-9]*", candidate), "expected an Early RC")
    version = f"{build}.{candidate}{suffix}"
    required = {f"{prefix}plugin-{plugin}-0.1.0-0.early.{version}" for plugin in (
        "native-hip", "native-cuda", "llamacpp-hip", "llamacpp-cuda",
        "ggml-hip", "ggml-cuda", "npu-lemonade", "searxng")}
    required.update({server + candidate + suffix, f"{prefix}{candidate}-0.1.0-0.{candidate}.{build}{suffix}"})
    require(required <= files.keys() and any(
        n.startswith(prefix + "lemonade-server-") and n.endswith(".early." + version)
        for n in files), f"incomplete Early build {build}")


def plan(assets, name, data):
    run = int(snapshot.INDEX.fullmatch(name)[1])
    live = {name, *data["objects"]}
    builds = {int(snapshot.group(n)[6:]) for n in data["files"] if n.startswith("dnf/stratotensor-studio-server-")}
    # Never retire older builds against a truncated or mismatched index.
    objects = {int(m[1][6:]) for obj in data["objects"]
               if (m := snapshot.OBJECT.fullmatch(obj)) and m[1] != "meta"}
    require(len(builds) == EARLY_KEEP and objects == builds and
            all(f"dnf/stratotensor-release-early-1-{i}.el10.noarch.rpm" in data["files"]
                for i in range(1, 16)), "incomplete rollback or bootstrap window")
    for build in builds:
        check_payload(data["files"], build)
    cutoff = assets[name]["created_at"]
    stale = []
    for n, asset in assets.items():
        if (n in live or asset["created_at"] >= cutoff or asset["state"] != "uploaded"
                or asset["uploader"]["login"] != "github-actions[bot]" or not asset["size"]
                or not re.fullmatch("sha256:[0-9a-f]{64}", asset.get("digest") or "")):
            continue
        if m := LEGACY.fullmatch(n) or snapshot.INDEX.fullmatch(n):
            obsolete = int(m[1]) < run
        elif m := RPM.fullmatch(n):
            obsolete = int(m[1]) < min(builds) and int(m[1]) not in SEEDS
        elif m := snapshot.OBJECT.fullmatch(n):
            obsolete = (m[1] == "meta" or int(m[1][6:]) < min(builds)) and asset["digest"] == "sha256:" + m[2]
        else:
            continue
        if obsolete:
            stale.append({k: asset[k] for k in ("id", "name", "digest", "size")})
    require(len({x["id"] for x in stale}) == len(stale) and
            not {assets[n]["id"] for n in live} & {x["id"] for x in stale}, "unsafe asset selection")
    return sorted(builds), sorted(stale, key=lambda a: (not a["name"].startswith("dnf-"), a["id"]))


TRANSFER = re.compile(r"signed-dnf(?:-el10-([1-9][0-9]*)-[1-9][0-9]*\.(?:tar\.gz|json))?")


def pages(endpoint, key):
    for page in range(1, 101):
        sep = "&" if "?" in endpoint else "?"
        rows = api(f"{endpoint}{sep}per_page=100&page={page}")[key]
        yield from rows
        if len(rows) < 100:
            return
    raise ValueError("incomplete inventory")


def transfers(run, workflows, artifacts):
    ids = {w["id"]: w["head_sha"] for w in workflows if w["id"] <= run and
           w["path"] == ".github/workflows/early-dnf.yml" and w["status"] == "completed" and
           w["head_branch"] == "main" and (w.get("head_repository") or {}).get("full_name") == REPO}
    require(run in ids, "signing run missing")
    stale = {}
    for item in artifacts:
        match = TRANSFER.fullmatch(item["name"])
        origin = item.get("workflow_run") or {}
        rid = origin.get("id")
        if (not match or item["expired"] or rid not in ids or origin.get("head_branch") != "main"
                or origin.get("repository_id") != 1499316085 or origin.get("head_repository_id") != 1499316085
                or origin.get("head_sha") != ids[rid] or (match[1] and int(match[1]) != rid)):
            continue
        stale[item["id"]] = dict(id=item["id"], name=item["name"], run=rid, size=item["size_in_bytes"],
                                  digest=item.get("digest"))
    return list(stale.values())


def pending_transfers(run):
    return transfers(run, pages("actions/workflows/early-dnf.yml/runs?branch=main", "workflow_runs"),
                     pages("actions/artifacts", "artifacts"))


def remove(path):
    # A retry may only address the same immutable numeric asset ID.
    require(re.fullmatch(r"(releases/assets|actions/artifacts)/[1-9][0-9]*", path),
            "unexpected deletion path")
    for attempt in range(5):
        result = subprocess.run(["gh", "api", "--include", "-X", "DELETE", f"repos/{REPO}/{path}"],
                                capture_output=True, text=True)
        if result.returncode == 0:
            time.sleep(1)
            return
        response = (result.stdout + result.stderr).lower()
        if "rate limit" not in response and "http 429" not in response:
            raise RuntimeError(f"deletion failed for {path}: {result.stderr[:200]}")
        after = re.search(r"retry-after: *([0-9]+)", response)
        reset = re.search(r"x-ratelimit-reset: *([0-9]+)", response)
        delay = int(after[1]) + 2 if after else 60 * 2**attempt
        if reset and re.search(r"x-ratelimit-remaining: *0\b", response):
            delay = max(delay, int(reset[1]) - int(time.time()) + 5)
        print(f"GitHub requested a pause. Retrying in {delay}s.", flush=True)
        time.sleep(delay)
    raise RuntimeError("GitHub rate limit persisted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    run = current()
    assets = release()
    with tempfile.TemporaryDirectory() as tmp:
        name, data = verified_index(run, assets, Path(tmp))
        verify_public(data, Path(tmp))
    builds, stale = plan(assets, name, data)
    copies = pending_transfers(run)
    if os.environ.get("INITIAL_RETIREMENT") == "true":
        require(name == "dnf-el10-52528333273-1.json", "unexpected RC15 index")
        # Full first pass is pinned to the reviewed list. A retry may only remove a subset.
        allowed = json.loads((Path(__file__).resolve().parents[2] / ".handoff/rc15-retirement.json").read_text())
        require(allowed["index"] == name and allowed["channel"] == snapshot.TAG, "different channel")
        require({a["id"] for a in stale} <= set(allowed["release_assets"]) and
                {a["id"] for a in copies} <= set(allowed["transfer_artifacts"]), "unreviewed assets")
        if os.environ.get("GITHUB_RUN_ATTEMPT") == "1":
            require(len(stale) == 673 and len(copies) == 76, "inventory changed before first run")
    report = dict(index=name, builds=builds, obsolete=stale, transfers=copies,
                  totalBytes=sum(a["size"] for a in stale + copies))
    Path("early-retention.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {name}. Protected {builds}. Eligible: {len(stale)} release files and {len(copies)} transfers, {report['totalBytes']} bytes.", flush=True)
    if not args.apply:
        return
    require(os.environ.get("PUBLIC_JOB") == "success", "public Rocky job did not pass")
    for i, item in enumerate(copies):
        if i % 25 == 0:
            require(current() == run, "archive superseded")
        require(type(item["id"]) is int and item["id"] > 0, "invalid transfer id")
        remove("actions/artifacts/" + str(item["id"]))
    require(not pending_transfers(run), "transfer cleanup incomplete")
    print(f"Confirmed removal of {len(copies)} temporary Early transfers.", flush=True)
    for i, asset in enumerate(stale):
        if i % 50 == 0:
            require(current() == run, "a newer archive or source superseded this cleanup")
            print(f"Verified current main, processed {i}/{len(stale)}", flush=True)
        require(type(asset["id"]) is int and asset["id"] > 0, "invalid asset id")
        remove("releases/assets/" + str(asset["id"]))
    remaining = release()
    require(current() == run and not {x["id"] for x in stale} & {x["id"] for x in remaining.values()},
            "incomplete cleanup or superseded source")
    for n in assets.keys() - {x["name"] for x in stale}:
        require(remaining[n]["id"] == assets[n]["id"] and remaining[n]["digest"] == assets[n]["digest"],
                "protected file changed")
    print(f"Confirmed removal of {len(stale)} assets. Preserved all {len(assets)-len(stale)} protected assets.")


if __name__ == "__main__":
    main()
