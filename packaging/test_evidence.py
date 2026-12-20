# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import evidence as ev


class Evidence(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.meta = {}
        for component in ev.COMPONENTS:
            name = "stratotensor-"+component
            path = self.root/(name+"_0.1.0~early.1_amd64.deb")
            path.write_bytes(name.encode())
            dep = "stratotensor-"+ev.PARENTS[component]+" (= 0.1.0~early.1)" if component in ev.PARENTS else ""
            self.meta[path] = [name,"0.1.0~early.1","amd64",dep]
        self.core = next(iter(self.meta))
        self.args = (self.root,"deb","a"*40,1780000000,"12345")
        self.enterContext(patch.object(ev,"metadata",side_effect=self.meta.__getitem__))

    def test_roundtrip(self):
        ev.build(*self.args,False)
        ev.build(*self.args,True)
        sbom=json.loads((self.root/"preview.spdx.json").read_bytes())
        self.assertEqual(len(sbom["relationships"]),15)
        self.assertEqual(len(sbom["packages"]),8)
        self.core.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError,"mismatch"):
            ev.build(*self.args,True)

    def test_metadata(self):
        self.meta[self.core][2]="arm64"
        with self.assertRaisesRegex(ValueError,"mixed"):
            ev.build(*self.args,False)
        self.meta[self.core][3]="stratotensor-other"
        with self.assertRaisesRegex(ValueError,"dependency"):
            ev.build(*self.args,False)
        self.core.unlink()
        with self.assertRaisesRegex(ValueError,"eight"):
            ev.build(*self.args,False)

    def test_reject_stale_provenance(self):
        ev.build(*self.args,False)
        with self.assertRaisesRegex(ValueError,"mismatch"):
            ev.build(*self.args[:-1],"12346",True)


if __name__=="__main__":
    unittest.main()
