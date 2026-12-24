# SPDX-License-Identifier: EUPL-1.2
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("ci_scope", Path(__file__).resolve().parents[1]/".github/ci_scope.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class Scope(unittest.TestCase):
    @patch.object(ci.subprocess, "run")
    def test_application_changes_and_fail_closed(self, run):
        sha = "a"*40
        diff = run.return_value
        diff.returncode = 0
        diff.stdout = b"tools/personal_memory.py\0apps/web/index.html\0README.md\0"
        self.assertEqual(ci.scope("push", sha), "studio")
        for event in ("pull_request", "workflow_dispatch"):
            self.assertEqual(ci.scope(event, sha), "full")
        self.assertEqual(ci.scope("push", ""), "full")
        diff.returncode = 128
        self.assertEqual(ci.scope("push", sha), "full")
        diff.returncode = 0
        for path in (b"", b"src/main.cpp", b"CMakeLists.txt", b"tools/reference_service.py",
                     b".github/workflows/macos.yml", b".github/workflows/trial.yml",
                     b"rust/a", b"tests/decoder_bridge.py", b"include/x", b"future-runtime"):
            diff.stdout = b"apps/web/app.mjs\0"+path+b"\0" if path else b""
            self.assertEqual(ci.scope("push", sha), "full")


if __name__ == "__main__":
    unittest.main()
