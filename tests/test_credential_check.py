# SPDX-License-Identifier: EUPL-1.2
"""Synthetic regressions for the offline repository checks. No external API."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github"))
import credential_check as check


class Credentials(unittest.TestCase):
    def test_password_label_in_chat_prompts(self):
        value = secrets.token_hex(4)
        label = "password" + ": "
        for sample, line in [(json.dumps("query\n" + label + value), 1),
                             ("query\n" + label + value, 2),
                             (json.dumps(label.upper() + value), 1)]:
            self.assertEqual(list(check.fixed_credentials(sample)), [(line, "password-line")])
        for variable in ("{secrets.token_hex(16)}", "${variable}"):
            self.assertFalse(list(check.fixed_credentials(json.dumps("query\n" + label + variable))))

    def test_short_examples_without_persistent_credentials(self):
        value = secrets.token_hex(5)
        for label, sample in [
            ("url-userinfo", "https://" + "fixture:" + value + "@example.org/search"),
            ("query-credential", "https://example.org/?" + "token=" + value),
            ("bearer-literal", '"Bearer ' + value + '"'),
            ("literal-credential", json.dumps(dict(clientSecret=value))),
            ("literal-credential", "const token=" + json.dumps(value[:1]) + ".repeat(64)"),
        ]:
            with self.subTest(rule=label):
                self.assertEqual(list(check.fixed_credentials("ok\n"+sample)), [(2, label)])

    def test_generated_values_and_public_urls(self):
        for sample in ['const token=randomBytes(32).toString("hex")',
                       'password=secrets.token_urlsafe(32)', 'token:"https://example.org/token"',
                       'https://example.org/?q=public', 'Authorization:"Bearer "+token']:
            self.assertFalse(list(check.fixed_credentials(sample)))

    def test_report_contains_location_only(self):
        value = secrets.token_hex(12)
        with tempfile.TemporaryDirectory() as work, patch.object(check, "ROOT", Path(work)), \
                patch.object(check.subprocess, "check_output", return_value=b"fixture.json\0"):
            (Path(work) / "fixture.json").write_text(json.dumps(dict(password=value)))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(check.main(), 1)
            self.assertIn('fixture.json" line 1', output.getvalue())
            self.assertFalse(value in output.getvalue())

    def test_inventory_must_match_real_source(self):
        path = "tokenizer.py"
        with tempfile.TemporaryDirectory() as work, patch.object(check, "ROOT", Path(work)):
            source = Path(work) / path
            source.write_bytes(b"sample")
            manifest = Path(work) / check.INVENTORY
            manifest.parent.mkdir(parents=True)
            data = {"files": {path: hashlib.sha256(source.read_bytes()).hexdigest()}}
            manifest.write_text(json.dumps(data, indent=2))
            row = dict(File=check.INVENTORY, RuleID="generic-api-key", StartLine=3, EndLine=3)
            self.assertTrue(check.verified_digest(row, {path}))
            self.assertFalse(check.verified_digest(dict(row, RuleID="other"), {path}))
            self.assertFalse(check.verified_digest(row, set()))
            source.write_bytes(b"changed")
            self.assertFalse(check.verified_digest(row, {path}))

    def test_scanner_errors_are_fatal(self):
        for code in (1, 42):
            with patch.object(check.subprocess, "run") as run:
                run.return_value.returncode = code
                with self.assertRaises((ValueError, FileNotFoundError)):
                    check.scan("unused")


if __name__ == "__main__":
    unittest.main()
