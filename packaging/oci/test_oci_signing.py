# SPDX-License-Identifier: EUPL-1.2
"""Synthetic OCI configuration and inventory, real disposable OpenSSL signatures."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preview_signature as signing
import oci_inventory


class Signing(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.layers = ["sha256:" + letter*64 for letter in ("c", "d")]

    def preview(self, arch="arm64"):
        root = self.work / arch
        root.mkdir()
        config = json.dumps(dict(os="linux", architecture=arch, config=dict(User="10001",
            Entrypoint=["/usr/bin/strato"], Cmd=["info"], WorkingDir="/usr/share/stratotensor"),
            rootfs=dict(type="layers", diff_ids=self.layers))).encode()
        digest = hashlib.sha256(config).hexdigest()
        archive = self.work / "local.tar"
        with tarfile.open(archive, "w") as tar:
            info = tarfile.TarInfo("blobs/sha256/"+digest)
            info.size = len(config)
            tar.addfile(info, io.BytesIO(config))
        runtime = self.work / "runtime"
        runtime.write_text("v22.1.2\n"+"b"*64+"\n"+"".join(
            f"{name}\t1.2.3\t{arch}\tinstalled\n"
            for name in ("python3", "libssl3t64", "libstdc++6", "poppler-utils")))
        image, sha, run = "sha256:"+digest, "a"*40, "12345"
        oci_inventory.build(root/"materials", archive, image, runtime, sha, run)
        return root, sha, run, arch, signing.audit.digest(root/"materials/SHA256SUMS"), image

    def test_roundtrip_and_public_files_only(self):
        keys = set()
        for arch in ("arm64", "amd64"):
            args = self.preview(arch)
            result = signing.exercise(*args, self.layers)
            self.assertTrue(result["testSignatureVerified"])
            self.assertFalse(result["releaseSigned"])
            self.assertEqual(signing.verify(*args, result["publicKeySha256"]), result)
            keys.add(result["publicKeySha256"])
            folder = args[0] / "test-signature"
            self.assertEqual({p.name for p in folder.iterdir()}, {"public.der", "statement.json", "statement.sig"})
            body = json.loads((folder/"statement.json").read_bytes())
            self.assertEqual(body["rootfsDiffIds"], self.layers)
            self.assertEqual(body["materials"]["preview.spdx.json"],
                             signing.audit.digest(args[0]/"materials/preview.spdx.json"))
            self.assertEqual(body["source"], args[1])
        self.assertEqual(len(keys), 2)

    def test_identity_and_layer_order(self):
        args = self.preview()
        with self.assertRaisesRegex(ValueError, "layer identity"):
            signing.exercise(*args, self.layers[::-1])
        self.assertFalse((args[0]/"test-signature").exists())
        key = signing.exercise(*args, self.layers)["publicKeySha256"]
        for pos, bad in [(1,"b"*40), (2,"12346"), (3,"amd64"), (4,"f"*64), (5,"sha256:"+"f"*64), (6,"f"*64)]:
            supplied = [*args, key]
            supplied[pos] = bad
            with self.subTest(field=pos), self.assertRaises(ValueError):
                signing.verify(*supplied)

    def test_tampering(self):
        args = self.preview()
        key = signing.exercise(*args, self.layers)["publicKeySha256"]
        for path in sorted(args[0].glob("*/*")):
            data = path.read_bytes()
            path.write_bytes(bytes([data[0] ^ 1])+data[1:])
            with self.subTest(path=path.name), self.assertRaises((ValueError, subprocess.CalledProcessError)):
                signing.verify(*args, key)
            path.write_bytes(data)
        # Replacing the key and substituting its new fingerprint cannot authenticate the original statement.
        other = self.preview("amd64")
        other_key = signing.exercise(*other, self.layers)["publicKeySha256"]
        path = args[0] / "test-signature/public.der"
        path.write_bytes((other[0]/"test-signature/public.der").read_bytes())
        with self.assertRaisesRegex(ValueError, "signing key"):
            signing.verify(*args, key)
        with self.assertRaisesRegex(ValueError, "statement mismatch"):
            signing.verify(*args, other_key)


if __name__ == "__main__":
    unittest.main()
