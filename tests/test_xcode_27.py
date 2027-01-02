# SPDX-License-Identifier: EUPL-1.2
"""Check a runner mismatch before compiling an Apple target."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github/scripts/check-xcode-27.sh"


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "Needs a POSIX shell")
class XcodeRunner(unittest.TestCase):
    def test_architecture_toolchain_and_every_sdk(self):
        with tempfile.TemporaryDirectory() as work:
            for name, body in {
                "uname": 'echo "$CPU"',
                "xcodebuild": 'echo "Xcode $XC"; echo "Build version example"',
                "xcrun": 'test "$1" = --sdk && test "$3" = --show-sdk-version || exit 2\n'
                         'if [ "$2" = iphonesimulator ]; then echo "$SIM"; else echo "$SDK"; fi',
            }.items():
                command = Path(work) / name
                command.write_text("#!/bin/sh\n" + body + "\n")
                command.chmod(0o700)
            base = dict(PATH=work + os.pathsep + os.environ["PATH"], CPU="arm64", XC="27.2", SDK="27", SIM="27.1")

            def guard(*sdks, **changes):
                return subprocess.run(["bash", str(SCRIPT), *sdks], env={**base, **changes},
                                      capture_output=True, check=False).returncode

            platforms = ("macosx", "iphoneos", "iphonesimulator")
            self.assertEqual(guard(*platforms), 0)
            for args in ({"CPU": "x86_64"}, {"XC": "26.4"}, {"XC": "270"}, {"XC": "27 beta"},
                         {"SDK": "26"}, {"SIM": "26.2"}, {"SIM": "27x"}):
                self.assertNotEqual(guard(*platforms, **args), 0)
            self.assertNotEqual(guard(), 0)
            self.assertNotEqual(guard("unknown"), 0)


if __name__ == "__main__":
    unittest.main()
