# SPDX-License-Identifier: EUPL-1.2
"""Enforce the published RC21 build independently of the submitted JSON."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rc21_report as report
from test_rc18_report import fixture, row


class Publication(unittest.TestCase):
    def sustained(self):
        doc=fixture(row("npu"),row("gpu-followup"),row("gpu-npu"))
        doc.update(sustained=True,acceleratorsOnly=True,commit=report.SOURCE,architecture="gfx1151",
                   device=0,repeats=20)
        return doc

    def test_partial_is_not_qualification(self):
        raw=json.dumps(self.sustained()).encode()
        parsed=report.summarize(raw)
        self.assertEqual(parsed["commit"],report.SOURCE)
        self.assertEqual(parsed["counts"]["skipped"],3)
        self.assertEqual(parsed["counts"]["ok"],0)

    def test_installation_cannot_override_publication(self):
        doc=self.sustained()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"result.json"
            def read(source):
                path.write_text(json.dumps(doc))
                return subprocess.run([sys.executable,"-IB",report.__file__,str(path),"--source",source],
                                      capture_output=True,text=True,timeout=15)
            self.assertEqual(read(report.SOURCE).returncode,0)
            for other in (report.old.SOURCE, "380886d6086005b1ad4a5f2bf2a5ab32972ae7be"):
                doc["commit"]=other
                self.assertNotEqual(read(other).returncode,0)
                with self.assertRaises(ValueError):
                    report.summarize(json.dumps(doc).encode())

    def test_short_report_uses_same_revision(self):
        data=fixture(row("npu"),row("gpu-npu-draft"),diagnostic=True)
        data.update(sustained=False,repeats=3,commit=report.SOURCE)
        self.assertEqual(report.summarize(json.dumps(data).encode())["commit"],report.SOURCE)
        with self.assertRaises(ValueError):
            report.old.summarize(json.dumps(data).encode())


if __name__=="__main__":
    unittest.main()
