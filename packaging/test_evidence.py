# SPDX-License-Identifier: EUPL-1.2
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import audit_preview as audit
import oci_inventory as oci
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


def anchor(root):
    path = root/"SHA256SUMS"
    files = sorted(p for p in root.iterdir() if p != path)
    path.write_text("".join(audit.digest(p)+"  "+p.name+"\n" for p in files))
    return audit.digest(path)


class IndependentAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.root = self.work/"artifact"
        self.sha = "a"*40
        self.run_id = "12345"

    def change(self, name, update):
        path = self.root/name
        obj = json.loads(path.read_bytes())
        update(obj)
        path.write_text(json.dumps(obj))

    def native(self, fmt):
        self.root.mkdir()
        cpu, version = ("amd64","0.1.0~early.1") if fmt == "deb" else ("aarch64","0.1.0-0.early.1")
        meta = {}
        for component in ev.COMPONENTS:
            name = "stratotensor-"+component
            parent = ev.PARENTS.get(component)
            suffix = f" (= {version})" if fmt == "deb" else f" = {version}"
            deps = ["stratotensor-"+parent+suffix] if parent else []
            path = self.root/(name+"."+fmt)
            path.write_bytes(name.encode())
            meta[path] = (name,version,cpu,deps)
        with patch.object(ev,"metadata",side_effect=lambda p: (*meta[p][:3], ",".join(meta[p][3]))):
            ev.build(self.root,fmt,self.sha,1780000000,self.run_id,False)
        self.enterContext(patch.object(audit,"declared",side_effect=lambda p,_: meta[p]))
        self.args = (self.root,fmt,self.sha,self.run_id,cpu)
        return meta

    def test_native_anchor_and_files(self):
        self.native("deb")
        trusted = anchor(self.root)
        self.assertEqual(audit.audit(*self.args,trusted)["spdxPackages"],8)
        illegal = self.root/"extra"
        illegal.write_text("")
        with self.assertRaisesRegex(ValueError,"unlisted"):
            audit.audit(*self.args,trusted)
        illegal.unlink()
        name = self.root/"stratotensor-core.deb"
        actual = self.work/"outside"
        name.rename(actual)
        name.symlink_to(actual)
        with self.assertRaisesRegex(ValueError,"file digest"):
            audit.audit(*self.args,trusted)
        name.unlink()
        actual.rename(name)
        name.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError,"file digest"):
            audit.audit(*self.args,trusted)
        anchor(self.root)
        with self.assertRaisesRegex(ValueError,"untrusted"):
            audit.audit(*self.args,trusted)

    def test_manifest_paths_and_duplicate_keys(self):
        self.native("deb")
        sums = self.root/"SHA256SUMS"
        for name in ("../escape", "/absolute", "a\\b", "stratotensor-duplicate.deb"):
            sums.write_text(("0"*64+"  "+name+"\n")*2)
            with self.assertRaisesRegex(ValueError,"manifest entry"):
                audit.audit(*self.args, audit.digest(sums))
        (self.root/audit.SBOM).write_text('{"name":"a","name":"b"}')
        with self.assertRaisesRegex(ValueError,"duplicate JSON"):
            audit.audit(*self.args,anchor(self.root))

    def test_rpm_subject_identity_and_external_expectations(self):
        self.native("rpm")
        trusted = anchor(self.root)
        audit.audit(*self.args,trusted)
        for pos, bad in [(2,"b"*40), (3,"12346"), (4,"x86_64")]:
            args = list(self.args)
            args[pos] = bad
            with self.assertRaises(ValueError):
                audit.audit(*args,trusted)
        self.change(audit.STATEMENT,lambda s:s["subject"].pop())
        with self.assertRaisesRegex(ValueError,"subjects"):
            audit.audit(*self.args,anchor(self.root))

    def test_unrelated_dependency(self):
        self.native("deb")
        self.change(audit.SBOM,lambda s:s["relationships"].pop())
        with self.assertRaisesRegex(ValueError,"relationships"):
            audit.audit(*self.args,anchor(self.root))

    @unittest.skipUnless(shutil.which("dpkg-deb"), "requires dpkg-deb")
    def test_real_debian_headers(self):
        self.root.mkdir()
        for component in ev.COMPONENTS:
            name = "stratotensor-"+component
            build = self.work/name
            (build/"DEBIAN").mkdir(parents=True)
            data = (f"Package: {name}\nVersion: 0.1.0~early.1\nArchitecture: amd64\n"
                    "Maintainer: Test <test@example.invalid>\nDescription: fixture\n")
            if component in ev.PARENTS:
                data += "Depends: stratotensor-"+ev.PARENTS[component]+" (= 0.1.0~early.1)\n"
            (build/"DEBIAN/control").write_text(data)
            subprocess.run(["dpkg-deb","--root-owner-group","--build",build,self.root/(name+".deb")],
                           check=True, stdout=subprocess.DEVNULL, timeout=30)
        ev.build(self.root,"deb",self.sha,1780000000,self.run_id,False)
        result = audit.audit(self.root,"deb",self.sha,self.run_id,"amd64",anchor(self.root))
        self.assertEqual(result["spdxPackages"],8)

    def container(self, legacy=False):
        config = json.dumps(dict(os="linux",architecture="arm64",config=dict(User="10001",
            Entrypoint=["/usr/bin/strato"],Cmd=["info"],WorkingDir="/usr/share/stratotensor"),
            rootfs=dict(type="layers",diff_ids=["sha256:"+"a"*64]))).encode()
        digest = hashlib.sha256(config).hexdigest()
        archive = self.work/"image.tar"
        with tarfile.open(archive,mode="w") as tar:
            info = tarfile.TarInfo(digest+".json" if legacy else "blobs/sha256/"+digest)
            info.size = len(config)
            tar.addfile(info, io.BytesIO(config))
        records = self.work/"records"
        records.write_text("v22.1.2\n"+"b"*64+"\n"+"".join(name+"\t1.2.3\tarm64\tinstalled\n"
                           for name in ("python3","libssl3t64","libstdc++6","poppler-utils")))
        self.image = "sha256:"+digest
        oci.build(self.root, archive, self.image, records, self.sha, self.run_id)
        self.args = (self.root,"oci",self.sha,self.run_id,"arm64")

    def test_oci_identity_and_layers(self):
        self.container()
        trusted = audit.digest(self.root/"SHA256SUMS")
        self.assertEqual(audit.audit(*self.args,trusted,self.image)["spdxPackages"],6)
        with self.assertRaisesRegex(ValueError,"image config"):
            audit.audit(*self.args,trusted,"sha256:"+"f"*64)
        self.change(audit.STATEMENT, lambda obj: obj["predicate"]["buildDefinition"]
                    ["externalParameters"]["rootfsDiffIds"].clear())
        with self.assertRaisesRegex(ValueError,"build identity"):
            audit.audit(*self.args,anchor(self.root),self.image)

    def test_oci_runtime_mismatch(self):
        self.container(legacy=True)
        self.change(audit.SBOM, lambda obj: obj["packages"][1].update(versionInfo="0.0.1"))
        with self.assertRaisesRegex(ValueError,"Node binary"):
            audit.audit(*self.args,anchor(self.root),self.image)


if __name__=="__main__":
    unittest.main()
