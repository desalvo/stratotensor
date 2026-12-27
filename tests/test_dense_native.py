# SPDX-License-Identifier: EUPL-1.2
"""Pinned dense admission, resumption and pipe controls without model downloads."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import reference_service as service
import studio_models as studio
import qwen_download as downloads

GIB=1024**3


class Dense(unittest.TestCase):
    def test_exact_profiles_and_portable_catalog(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.object(studio,"BINARY",Path(root)/"absent"), patch.object(studio,"configured",return_value={}):
                runtime=studio.StudioModels(Path(root),Mock(memory=None),Mock(),1)
                entries={row["id"]:row for row in runtime.catalog()["models"]}
                for name in service.DENSE_GIB:
                    self.assertIn("native:cpu",entries[name]["devices"])
                    self.assertNotIn("cpu",entries[name]["devices"])
                    self.assertEqual("native:digit16" in entries[name]["devices"],name == studio.NATIVE_QWEN)
                    self.assertEqual(service.dense_name(studio.LARGE[name][1][0][1]),name)
                self.assertNotIn("Qwen3-8B-Q8_0",entries)
                self.assertIsNone(service.dense_name(studio.LARGE["Qwen3-8B-Q8_0"][1][0][1]))
                with self.assertRaises(service.BadRequest):
                    runtime.select(dict(model="Qwen3-14B-Q4_K_M",device="native:digit16",threads=1))
                with self.assertRaises(ValueError):
                    service.ResidentModel(None,studio.LARGE["Qwen3-8B-Q4_K_M"][1][0][1],None,None,plan="qwen16")

    def test_invalid_prefill_setting_fails_before_weight_copy(self):
        with patch.dict(service.os.environ, STRATO_NATIVE_PREFILL_WIDTH="255"), \
                patch.object(service,"snapshot_model") as copy:
            with self.assertRaisesRegex(ValueError,"prefill width"):
                service.ResidentModel(None,studio.LARGE["Qwen3-32B-Q4_K_M"][1][0][1],
                                      None,None,plan="block",packed=True,kernel="avx2")
            copy.assert_not_called()

    def test_memory_disk_and_context(self):
        model=Mock()
        space=Mock()
        with patch("device_memory.available") as room, patch("device_memory.policy",return_value={"reserveMiB":256}), \
             patch.object(service.shutil,"disk_usage",return_value=space):
            for name,layers in zip(list(service.DENSE_GIB)[1:],(36,40,64)):
                payload=studio.LARGE[name][1][0][2]
                model.stat.return_value.st_size=payload
                space.free=payload+GIB
                minimum=payload+4096*layers*8192+1280*1024**2
                room.return_value=minimum
                service.check_dense_room(name,4096,model,".",True)
                with self.assertRaisesRegex(ValueError,"scratch"):
                    service.check_dense_room(name,4096,model,".",False)
                room.return_value=minimum-1
                with self.assertRaisesRegex(ValueError,"insufficient memory"):
                    service.check_dense_room(name,4096,model,".",True)
                room.return_value=minimum-payload+4*GIB
                service.check_dense_room(name,4096,model,".",True,mapped=True)
                with self.assertRaisesRegex(ValueError,"Linux pipe"):
                    service.check_dense_room(name,4096,model,".",False,mapped=True)
                room.return_value-=1
                with self.assertRaisesRegex(ValueError,"insufficient memory"):
                    service.check_dense_room(name,4096,model,".",True,mapped=True)
                model.stat.return_value.st_size=service.DENSE_GIB[name]*GIB
                with self.assertRaisesRegex(ValueError,"exceeds"):
                    service.check_dense_room(name,4096,model,".",True)

    def test_wrong_partial_restarted_once(self):
        name="Qwen3-8B-Q4_K_M"
        content=b"complete model"
        entry=("example/model",[("p",hashlib.sha256(content).hexdigest(),len(content))])
        calls=[]
        def fetch(cmd,**options):
            resume="--continue-at" in cmd
            calls.append(resume)
            path=Path(cmd[cmd.index("--output")+1])
            path.write_bytes(b"bad resumed" if resume else content)
            return subprocess.CompletedProcess(cmd,0)
        with tempfile.TemporaryDirectory() as root, patch.dict(downloads.LARGE,{name:entry}), \
             patch.object(downloads.subprocess,"run",side_effect=fetch):
            root=Path(root)
            stage=root/(".partial-"+name)
            stage.mkdir()
            (stage/"p").write_bytes(b"bad")
            job=downloads.Downloads(root)
            job.start(name)
            job.thread.join(10)
            self.assertEqual(job.status()["status"],"done")
            self.assertEqual(calls,[True,False])
            self.assertEqual(downloads.verified_path(root,name).read_bytes(),content)

    def test_local_file_is_never_downloaded(self):
        with patch.dict(downloads.LOCAL,{"Local-owned":{}}),patch.dict(downloads.LARGE,{"Local-owned":("",[])}):
            with self.assertRaises(service.BadRequest):
                downloads.Downloads(None).start("Local-owned")


if __name__=="__main__":
    unittest.main()
