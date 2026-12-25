#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Exercise artifact selection and comparison without contacting GitHub or signing."""
import io
import hashlib
import textwrap
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
import runpy

retain = runpy.run_path(str(Path(__file__).with_name("retention.py")))["retain"]

SCRIPT = Path(__file__).with_name("prepare.sh").resolve()
STUDIO = "stratotensor-studio-server-0.1.0-0.early.35.el10.x86_64.rpm"
SEARCH = "stratotensor-plugin-searxng-0.1.0-0.early.35.el10.x86_64.rpm"
LEMONADE = "stratotensor-lemonade-server-2026.51.5-1.early.35.el10.x86_64.rpm"
GH = """#!/usr/bin/env python3
import fnmatch, os, shutil, sys
from pathlib import Path
root = Path(os.environ["FIXTURES"])
args = sys.argv[1:]
if args[:2] == ["release", "view"]:
    if os.environ.get("FAIL_LIST"):
        raise SystemExit(1)
    print("dnf-el10-1-1.tar.gz")
elif args[0] == "api":
    import json
    print(json.dumps({"workflow_runs":[dict(workflow_id=459598095, conclusion="success",
        event="push",head_branch="main",head_repository=dict(full_name=os.environ["ORIGIN"]),
        id=777,run_number=int(os.environ["CANDIDATE"]))]}))
elif args[:2] == ["release", "download"]:
    pattern = args[args.index("-p") + 1]
    dest = Path(args[args.index("-D") + 1]) if "-D" in args else Path(".")
    dest.mkdir(exist_ok=True)
    for path in (root / "published").iterdir():
        if fnmatch.fnmatch(path.name, pattern):
            shutil.copyfile(path, dest / path.name)
elif args[:2] == ["run", "download"]:
    assert args[2] == "777"
    source = "hip" if args[args.index("-n") + 1] == "studio-server-el10-x86_64" else "cuda"
    dest = Path(args[args.index("-D") + 1])
    dest.mkdir(exist_ok=True)
    for path in (root / source).iterdir():
        shutil.copyfile(path, dest / path.name)
else:
    raise SystemExit("unexpected fake gh invocation: " + repr(args))
"""


class PrepareTest(unittest.TestCase):
    def prepare(self, integrated, mismatch=False, candidate=None, origin="desalvo/stratotensor", fail_list=False, search=False):
        with tempfile.TemporaryDirectory() as temp:
            top = Path(temp)
            fixtures = top / "fixtures"
            for name in ("hip", "cuda", "published"):
                (fixtures / name).mkdir(parents=True)
            work = top / "work"
            work.mkdir()
            bin_dir = top / "bin"
            bin_dir.mkdir()
            gh = bin_dir / "gh"
            gh.write_text(GH)
            gh.chmod(0o755)
            with tarfile.open(fixtures / "published/dnf-el10-1-1.tar.gz", "w:gz") as archive:
                historical = ["stratotensor-release-early-1-1.el10.noarch.rpm"]
                historical += [f"stratotensor-studio-server-0.1.0-0.early.{n}.el10.x86_64.rpm" for n in (31, 33)]
                for name in historical:
                    content = name.encode()
                    info = tarfile.TarInfo("early-release/dnf/" + name)
                    info.size = len(content)
                    archive.addfile(info, io.BytesIO(content))
            names = [
                (STUDIO, "hip"),
                ("stratotensor-plugin-npu-lemonade-0.1.0-0.early.35.el10.x86_64.rpm", "hip"),
            ]
            names += [
                (f"stratotensor-plugin-{engine}-{api}-0.1.0-0.early.35.el10.x86_64.rpm", api)
                for engine in ("native", "llamacpp", "ggml") for api in ("hip", "cuda")
            ]
            if integrated:
                names.append((LEMONADE, "hip"))
            if search:
                names.append((SEARCH, "hip"))
            for name, folder in names:
                payload = name.encode()
                (fixtures / folder / name).write_bytes(payload)
                (fixtures / "published" / name).write_bytes(b"changed" if mismatch and name == (SEARCH if search else LEMONADE) else payload)
            env = dict(os.environ, PATH=str(bin_dir) + ":" + os.environ["PATH"],
                       FIXTURES=str(fixtures), SOURCE_RUN="777", BUILD="35")
            if candidate is not None:
                env.update(GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY="desalvo/stratotensor",
                           CANDIDATE=str(candidate), ORIGIN=origin, SOURCE_RUN="", BUILD="")
            if fail_list:
                env["FAIL_LIST"]="1"
            result = subprocess.run(["bash", str(SCRIPT)], cwd=work, env=env, capture_output=True)
            if fail_list or origin != "desalvo/stratotensor":
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any((work / "incoming").iterdir()))
                self.assertFalse((work / "verified").exists())
                return
            if mismatch:
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((work / "incoming" / LEMONADE).exists())
                return
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertFalse(list(work.glob("dnf-el10-*.tar.gz")))
            if candidate is not None and candidate <= 33:
                self.assertFalse((work / "verified").exists())
                self.assertFalse(any((work / "incoming").iterdir()))
                return
            self.assertEqual({p.name for p in (work / "incoming").glob("*.rpm")}, {n for n, _ in names})

    def test_recover_newer_studio_build(self):
        self.prepare(True, candidate=35)
        self.prepare(True, mismatch=True, candidate=35)

    def test_no_replay(self):
        for number in (31,33):
            self.prepare(True, candidate=number)

    def test_reject_foreign_source(self):
        self.prepare(True, candidate=35, origin="other/stratotensor")

    def test_listing_error_cannot_bootstrap(self):
        self.prepare(True, fail_list=True)

    def test_embedded_search(self):
        self.prepare(True, search=True)
        self.prepare(True, search=True, mismatch=True)

    def test_integrated_release(self):
        self.prepare(True)

    def test_historical_release(self):
        self.prepare(False)

    def test_reject_lemonade_artifact_mismatch(self):
        self.prepare(True, mismatch=True)


class ArchiveTest(unittest.TestCase):
    def test_archive_retry(self):
        # Exercise the actual write-enabled step offline, including its second attempt.
        workflow = (SCRIPT.parents[1]/".github/workflows/early-dnf.yml").read_text()
        script = textwrap.dedent(workflow.split("  archive:\n",1)[1].split("        run: |\n",1)[1])
        with tempfile.TemporaryDirectory() as temp:
            top = Path(temp)
            gh = top/"gh"
            gh.write_text("""#!/bin/bash
set -eu
case "$1 $2" in
  'run download') [[ "$3" == 42 && "$5" == signed-dnf-el10-42-1.tar.gz ]]
                  cp "$FIXTURES/original" "$FILE" ;;
  'release view') if test -f "$FIXTURES/published"; then echo "$FILE"; fi ;;
  'release upload') test ! -f "$FIXTURES/published"
                    cp "$4" "$FIXTURES/published" ;;
  'release download') mkdir verify; cp "$FIXTURES/published" "verify/$FILE" ;;
  *) exit 1 ;;
esac
""")
            gh.chmod(0o755)
            (top/"original").write_bytes(b"fixture")
            env = dict(os.environ, PATH=temp+":"+os.environ["PATH"], FIXTURES=temp,
                       GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="2", FILE="dnf-el10-42-1.tar.gz",
                       DIGEST=hashlib.sha256(b"fixture").hexdigest())
            def attempt(**kwargs):
                with tempfile.TemporaryDirectory(dir=temp) as work:
                    return subprocess.run(["bash","-c",script],env={**env,**kwargs},cwd=work,capture_output=True)
            self.assertNotEqual(attempt(DIGEST="0"*64).returncode,0)
            self.assertNotEqual(attempt(FILE="dnf-el10-41-1.tar.gz").returncode,0)
            asset=top/"published"
            self.assertFalse(asset.exists())
            for _ in range(2):
                result=attempt()
                self.assertEqual(result.returncode,0,result.stderr.decode())
                self.assertEqual(asset.read_bytes(),b"fixture")
            asset.write_bytes(b"mismatch")
            self.assertNotEqual(attempt().returncode,0)
            self.assertEqual(asset.read_bytes(),b"mismatch")


class WindowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for channel in ("early-release","stable"):
            (self.root/channel/"dnf").mkdir(parents=True)
        self.early = self.root/"early-release/dnf"
        self.stable = self.root/"stable/dnf"

    def test_channels_and_repeated_rotation(self):
        bootstrap = self.early/"stratotensor-release-early-1-1.el10.noarch.rpm"
        bootstrap.write_bytes(b"immutable")
        builds = [2,3,7,9,10,12,17,28,34,41,46,99,100]
        for n in reversed(builds):
            for arch in ("x86_64","aarch64"):
                for package in ("studio-server-0.1.0-0","plugin-ggml-hip-0.1.0-0","lemonade-server-2026.51.5-1"):
                    (self.early/f"stratotensor-{package}.early.{n}.el10.{arch}.rpm").touch()
            (self.stable/f"stratotensor-studio-server-1.{n}.0-1.el10.x86_64.rpm").touch()
        expected = [(n,) for n in builds[-10:]]
        self.assertEqual(retain(self.early,"early-release"),expected)
        self.assertEqual(len(list(self.stable.glob("*.rpm"))),len(builds))
        self.assertEqual(retain(self.early,"early-release"),expected)
        self.assertEqual(bootstrap.read_bytes(),b"immutable")
        self.assertEqual(len(list(self.early.glob("*.rpm"))),61)
        self.assertEqual(retain(self.stable,"stable"),[((1,n,0),1) for n in builds[-10:]])
        self.assertEqual(len(list(self.stable.glob("*.rpm"))),10)

    def test_stable_sequence_and_small_windows(self):
        for n in range(1,12):
            for package in ("studio-server-1.0.0-1","plugin-npu-lemonade-1.0.0-1","lemonade-server-2026.51.5-1"):
                (self.stable/f"stratotensor-{package}.stable.{n}.el10.x86_64.rpm").touch()
            if n==3:
                self.assertEqual(len(retain(self.stable,"stable")),3)
        self.assertEqual(retain(self.stable,"stable"),[(n,) for n in range(2,12)])
        self.assertEqual(len(list(self.stable.glob("*.rpm"))),30)

    def test_refuse_mixed_or_indexed_input_before_removal(self):
        for n in range(12):
            (self.early/f"stratotensor-core-0.1.0-0.early.{n}.x86_64.rpm").touch()
        for bad in ("stratotensor-core-1.0.0-1.el10.x86_64.rpm",
                    "stratotensor-plugin-ggml-hip-0.1.0-0.early.45.el10.x86_64.rpm", "unknown.rpm"):
            (self.early/bad).touch()
            with self.assertRaises(ValueError):
                retain(self.early,"early-release")
            self.assertEqual(len(list(self.early.glob("*.rpm"))),13)
            (self.early/bad).unlink()
        (self.early/"repodata").mkdir()
        with self.assertRaises(ValueError):
            retain(self.early,"early-release")
        self.assertEqual(len(list(self.early.glob("*.rpm"))),12)


if __name__ == "__main__":
    unittest.main()
