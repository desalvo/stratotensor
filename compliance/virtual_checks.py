# SPDX-License-Identifier: EUPL-1.2
"""Run the mapped isolation, recovery and parser tests and check exact CI/EL10 wheels."""
import concurrent.futures
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = {
    "authentication-and-revocation": "test_accounts",
    "private-data-and-export": "test_workspace",
    "web-egress-and-redirects": "test_knowledge_web",
    "source-scope-and-integrity": "test_rag",
    "restore-and-audit": "test_recovery",
    "document-escaping-and-bounds": "test_documents",
    "subprocess-limits": "test_knowledge_limits",
    "credential-handling": "test_credential_check",
}
PINS = ("packaging/searxng/constraints.txt", "tests/media-requirements.txt")
KNOWN = {"MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "PSF-2.0", "ISC License",
         "MIT License", "BSD License", "ISC", "Apache Software License"}
# SPDX expressions take precedence. Some older releases only declare Trove families.
def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def require(value, message):
    if not value:
        raise ValueError(message)


def parse(text):
    rows = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([a-zA-Z0-9][a-zA-Z0-9_.-]*)==([0-9][a-zA-Z0-9.]*) --hash=sha256:([a-f0-9]{64})", line)
        require(match, "expected one exact version and SHA-256 per line")
        name, version, digest = match.groups()
        key = normalize(name)
        require(key not in rows, f"{key}: duplicate pin")
        rows[key] = (version, digest)
    require(rows, "empty pin set")
    return rows


def review(name, version, digest, data):
    info = data["info"]
    require(normalize(info["name"]) == name and info["version"] == version, f"{name}: mismatched release")
    wheels = [x for x in data["urls"] if x["packagetype"] == "bdist_wheel" and
              x["digests"]["sha256"] == digest and x["yanked"] is False]
    require(len(wheels) == 1, f"{name}: missing or yanked wheel")
    issues = data["vulnerabilities"]
    require(isinstance(issues, list), f"{name}: missing advisory data")
    active = [x["id"] for x in issues if not x.get("withdrawn")]
    require(not active, f"{name}: active advisories {active}")
    label = info.get("license_expression") or info.get("license")
    families = {c.split(" :: ")[-1] for c in info.get("classifiers", []) if c.startswith("License :: OSI Approved :: ")}
    # Older metadata with a full license body or no expression is reviewed per package.
    exceptions = {"certifi": ("MPL-2.0", {"Mozilla Public License 2.0 (MPL 2.0)"}),
                  "python-dateutil": ("Dual License", {"BSD License", "Apache Software License"}),
                  "isodate": ("Copyright (c) 2021,", {"BSD License"})}
    if name in exceptions:
        prefix, expected = exceptions[name]
        require(str(label).startswith(prefix) and families == expected, f"{name}: license review required")
        label = prefix if name != "isodate" else "BSD License"
    elif not label:
        require(families and families <= KNOWN, f"{name}: unknown license family")
        label = " / ".join(sorted(families))
    else:
        require(label in KNOWN, f"{name}: license review required")
    return dict(name=name, version=version, sha256=digest, licenseMetadata=label, activeAdvisories=active)


def check_wheel(item):
    name, (version, digest) = item
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                data = json.loads(response.read(4*1024*1024))
            return review(name, version, digest, data)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def controls():
    sys.path.insert(0, str(ROOT / "tests"))
    receipts = {}
    for threat, module in CONTROLS.items():
        suite = unittest.defaultTestLoader.loadTestsFromName(module)
        tests = []
        def visit(item):
            if isinstance(item, unittest.TestSuite):
                for child in item:
                    visit(child)
            else:
                tests.append(item.id())
        visit(suite)
        with contextlib.redirect_stdout(sys.stderr):
            result = unittest.TextTestRunner().run(suite)
        require(tests and result.testsRun == len(set(tests)) and result.wasSuccessful()
                and not result.skipped and not result.expectedFailures, f"{threat}: incomplete verification")
        receipts[threat] = dict(tests=tests, sha256=hashlib.sha256((ROOT/"tests"/(module+".py")).read_bytes()).hexdigest())
    return receipts


def main():
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    require(os.environ.get("GITHUB_SHA", sha) == sha, "wrong source revision")
    report = dict(source=sha, controls=controls(), pins={}, releaseApproved=False,
                  scope="Selected technical controls and pinned wheel metadata. No legal or deployment attestation.")
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for path in PINS:
            report["pins"][path] = list(pool.map(check_wheel, parse((ROOT/path).read_text()).items()))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
