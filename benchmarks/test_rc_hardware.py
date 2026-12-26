# SPDX-License-Identifier: EUPL-1.2
"""Protocol checks use fixtures. Only the standalone collector emits hardware evidence."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc_hardware as rc


def lines(*records):
    return b"\n".join(json.dumps(r).encode() for r in records)


def kernel(name):
    return dict(kernel=name, rows=512, cols=1025, p50_ms=1, p95_ms=2, checksum=1.5, max_abs_error=0)


class NativeChecks(unittest.TestCase):
    def test_require_exact_revision(self):
        for invalid in ("main", "a"*7, "0"*39, "--version"):
            with self.assertRaises(ValueError):
                rc.snapshot(None, invalid, gpu=False, model=False)
        with patch.object(rc, "command", return_value=b"a"*40) as git:
            with self.assertRaisesRegex(ValueError, "HEAD"):
                rc.snapshot(None, "b"*40, gpu=False, model=False)
            self.assertEqual(git.call_count, 1)

    def test_only_archived_collector(self):
        for name, message in (("benchmarks/rc_hardware.py", "collector"), ("../outside", "source path")):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w") as archive:
                archive.addfile(tarfile.TarInfo(name))
            with tempfile.TemporaryDirectory() as work, patch.object(rc, "command",
                    side_effect=[b"a"*40, stream.getvalue()]):
                with self.assertRaisesRegex(ValueError, message):
                    rc.snapshot(Path(work).resolve(), "a"*40, gpu=False, model=False)

    def test_neon_and_packed_scope(self):
        scalar, arm = kernel("scalar"), kernel("neon")
        packed = lines(dict(classification="synthetic-candidate", avx2_supported=False))
        result = rc.cpu_checks(lines(scalar, arm), packed, "arm64")
        self.assertEqual(result["packedAVX2"]["status"], "unsupported")
        for group in ([scalar], [scalar, arm, arm], [scalar, kernel("avx2")],
                      [scalar, dict(arm, max_abs_error=.2)], [scalar, dict(arm, p95_ms=.1)], [scalar, dict(arm, checksum=2.)],
                      [scalar, dict(arm, p50_ms=float("nan"))], [scalar, dict(arm, rows=0)]):
            with self.assertRaises(ValueError):
                rc.cpu_checks(lines(*group), packed, "arm64")
        with self.assertRaises(ValueError):
            rc.cpu_checks(lines(scalar, arm), packed, "x86_64")

    def test_packed_error_is_independent_of_checksum(self):
        cases = [dict(ggml_type=k, classification="synthetic-candidate", rows=768, cols=1536,
                      trials=5, repetitions_per_trial=8, scalar_median_seconds=1.,
                      avx2_median_seconds=.1, checksum=1., max_abs_error=0.) for k in (2,8,12,13,14)]
        kernels = lines(kernel("scalar"), kernel("avx2"))
        self.assertEqual(rc.cpu_checks(kernels, lines(*cases), "x86_64")["packedAVX2"]["status"], "passed")
        cases[-1]["max_abs_error"] = 100
        with self.assertRaisesRegex(ValueError, "packed parity"):
            rc.cpu_checks(kernels, lines(*cases), "x86_64")

    def test_projections_require_all_eleven_types_and_valid_budget(self):
        info = dict(classification="physical-hip-projector-candidate", architecture="gfx1151",
                    device=0, device_budget_bytes=rc.MIB, device_total_bytes=2*rc.MIB,
                    device_free_bytes_at_start=rc.MIB, workspace_bytes=4096,
                    runtime_version=1, driver_version=1)
        cases = [dict(classification="physical-hip-synthetic-projection", ggml_type=t, rows=97, cols=768,
                      repetitions=8, device_weight_payload_bytes=1000, upload_seconds=.1,
                      cpu_scalar_median_seconds=.1, hip_transfer_inclusive_median_seconds=.1,
                      max_abs_error=0, equal=True, checksum=1.5) for t in rc.TYPES]

        def validate(first, rest):
            return rc.projections(lines(first, *rest), "gfx1151", 0, 1)

        self.assertEqual(len(validate(info, cases)["cases"]), 11)
        for override in (dict(architecture="gfx1103"), dict(device=3), dict(device=False),
                         dict(device_budget_bytes=2*rc.MIB), dict(workspace_bytes=rc.MIB),
                         dict(runtime_version=0), dict(device_free_bytes_at_start=3*rc.MIB)):
            with self.assertRaises(ValueError):
                validate({**info, **override}, cases)
        for override in (dict(equal=False), dict(equal=1), dict(device_weight_payload_bytes=0),
                         dict(ggml_type=1), dict(checksum=float("inf")), dict(rows=1)):
            with self.assertRaises(ValueError):
                validate(info, [{**cases[0], **override}, *cases[1:]])
        for malformed in (cases[:-1], cases+cases[:1], cases[::-1]):
            with self.assertRaises(ValueError):
                validate(info, malformed)

    def test_prompt_parity_rejects_missing_or_different_outputs(self):
        reference = [dict(operation=op, ids=[42], inputs=[21], finish="length", textSHA256="a"*64)
                     for op in ("encode", "chatml")]
        rc.parity(reference, deepcopy(reference))
        for key in ["ids", "inputs", "finish", "textSHA256"]:
            altered = deepcopy(reference)
            altered[0][key] = None
            with self.assertRaises(ValueError):
                rc.parity(reference, altered)
        with self.assertRaises(ValueError):
            rc.parity(reference, reference[:-1])

    def test_unsupported_is_not_a_pass(self):
        output = io.StringIO()
        argv = ["rc_hardware.py", "--commit", "a"*40, "--target", "metal"]
        with patch.object(sys, "argv", argv), patch.object(sys, "stdout", output), \
                patch.object(rc, "cpu", return_value={"status":"passed"}), patch.object(rc, "snapshot"):
            self.assertEqual(rc.main(), 2)
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "unsupported")
        self.assertEqual(report["model"]["status"], "skipped")
        self.assertEqual(report["gfx1151"]["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
