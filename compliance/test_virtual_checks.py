# SPDX-License-Identifier: EUPL-1.2
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import virtual_checks as gate


class WheelGate(unittest.TestCase):
    def setUp(self):
        self.digest = "a"*64
        self.record = dict(info=dict(name="Demo_Lib", version="1", license_expression="MIT"),
                           urls=[dict(packagetype="bdist_wheel", digests=dict(sha256=self.digest), yanked=False)],
                           vulnerabilities=[])

    def test_require_exact_hash_and_unique_names(self):
        pin = "Demo_Lib==1 --hash=sha256:"+self.digest
        self.assertEqual(gate.parse(pin), {"demo-lib": ("1", self.digest)})
        for bad in ("", pin[:-1], pin.replace("==", ">="), pin+"\n"+pin.replace("_", "-")):
            with self.assertRaises(ValueError):
                gate.parse(bad)

    def test_fail_closed(self):
        def review(data):
            return gate.review("demo-lib", "1", self.digest, data)
        self.assertEqual(review(self.record)["licenseMetadata"], "MIT")
        for field, value in [("name", "other"), ("version", "2"), ("license_expression", "unknown")]:
            data = deepcopy(self.record)
            data["info"][field] = value
            with self.assertRaises(ValueError):
                review(data)
        for field, value in [("yanked", True), ("digests", {"sha256": "b"*64}), ("packagetype", "sdist")]:
            data = deepcopy(self.record)
            data["urls"][0][field] = value
            with self.assertRaises(ValueError):
                review(data)
        with self.assertRaises(ValueError):
            review(dict(self.record, vulnerabilities=[dict(id="fixture")]))
        with self.assertRaises(KeyError):
            review({k:v for k,v in self.record.items() if k != "vulnerabilities"})


if __name__ == "__main__":
    unittest.main()
