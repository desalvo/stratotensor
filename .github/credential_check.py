#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Check tracked files, reporting locations only. Never print a match or source line."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = "docs/manuals/pdf/ARCHITECTURE-SOURCES.json"
# Short, low-entropy examples can still generate incidents. Keep the checks
# for these regressions independent of the general-purpose scanner.
PATTERNS = {
    # A password label at the start of a message line, including an escaped
    # newline inside a test prompt. Never include the value in diagnostics.
    "password-line": r"""(?:^[ \t]*|\\[nr][ \t]*|["'])(?:password|passwd)[ \t]*:[ \t]*[a-z0-9._~+!%/@#-]{4,256}(?=["']|\\[nr]|[ \t]*$)""",
    "url-userinfo": r"""\b[a-z][a-z0-9+.-]*://[^/\s:'"@?#]*:[^/\s'"@?#{}$]+@""",
    "query-credential": r"""[?&](?:access_token|token|key|api[_-]?key|password|client_secret|rlkey|x-amz-signature)=[a-z0-9._~+%/-]+""",
    "bearer-literal": r"""\bbearer[ \t]+[a-z0-9._~+/-]{8,}={0,2}["']""",
    "literal-credential": r"""(?<![?&])\b(?:password|passwd|new_password|client[_-]?secret|api[_-]?key|access[_-]?token|clientToken|upstreamToken|token|credential)["']?\s*[:=]\s*["'](?!https?://|%s["'])[^"'$\s{}]{1,256}["']""",
}
CHECKS = {name: re.compile(pattern, re.I) for name, pattern in PATTERNS.items()}


def fixed_credentials(text):
    for number, line in enumerate(text.splitlines(), 1):
        for name, check in CHECKS.items():
            if check.search(line):
                yield number, name


def verified_digest(item, tracked):
    # Gitleaks interprets paths containing "tokenizer" as assignments.
    # Require a full manifest entry and recompute the source hash. Never
    # skip the file, the rule or other findings on the same path.
    if (item["RuleID"] != "generic-api-key" or item["File"] != INVENTORY
            or item["StartLine"] != item["EndLine"] or item["StartLine"] < 1):
        return False
    line = (ROOT / INVENTORY).read_text(encoding="utf-8").splitlines()[item["StartLine"]-1]
    match = re.fullmatch(r'    "([\w./-]+)": "([a-f0-9]{64})",?', line)
    if not match or match[1] not in tracked:
        return False
    source = ROOT / match[1]
    return not source.is_symlink() and hashlib.sha256(source.read_bytes()).hexdigest() == match[2]


def scan(binary):
    # The report is local to this process and removed even when the gate fails.
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "findings.json"
        status = subprocess.run([binary, "dir", ".", "--no-banner", "--redact=100",
                                 "--ignore-gitleaks-allow", "--report-format=json",
                                 "--report-path", str(report), "--exit-code=42"], cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        if status not in (0, 42):
            raise ValueError("scanner failed")
        rows = json.loads(report.read_bytes())
        if not isinstance(rows, list) or bool(rows) != (status == 42):
            raise ValueError("invalid result")
        return rows


def main(binary=None):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    tracked = set(filter(None, names))
    findings = set()
    count = 0
    for name in sorted(tracked):
        path = ROOT / name
        if path.is_symlink():
            raise ValueError("unexpected link")
        data = path.read_bytes()
        if b"\0" in data[:8192] or data.startswith(b"%PDF-"):
            continue
        count += 1
        for line, rule in fixed_credentials(data.decode("utf-8", "replace")):
            findings.add((name, line, rule))
    if binary:
        rows = scan(binary)
        verified = 0
        for item in rows:
            if verified_digest(item, tracked):
                verified += 1
            else:
                findings.add((item["File"], item["StartLine"], item["RuleID"]))
        print(f"Gitleaks checked the checkout. {verified} source checksums verified.")
    for name, line, rule in sorted(findings):
        print(f"Review {json.dumps(name)} line {line} ({rule})")
    print(f"Checked {count} text files for fixed credentials. {len(findings)} finding(s) to review.")
    return int(bool(findings))


if __name__ == "__main__":
    try:
        sys.exit(main(*sys.argv[1:]))
    except (OSError, ValueError, TypeError, LookupError, subprocess.SubprocessError):
        sys.exit("Credential check could not complete.")
