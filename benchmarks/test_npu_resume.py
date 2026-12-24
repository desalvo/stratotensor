# SPDX-License-Identifier: EUPL-1.2
"""Model persistence across clean stops of the packaged Lemonade service."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from lemonade_worker import Lemonade, Unavailable, resume_model

NAME="qwen3-0.6b-FLM"


class Resume(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"resume.json"
        self.agent=Lemonade("lemonade","http://127.0.0.1:13305/v1")
        self.row=dict(model_name=NAME,type="llm",recipe="flm",backend_alive=True,loaded=True,
                      device="npu",status="ready",checkpoint="qwen3:0.6b")
        self.model=dict(id=NAME,recipe="flm",downloaded=True,user_registered=False,labels=["chat"])
        self.ready=[self.row]
        self.loads=[]
        self.fail=0
        self.agent.request=self.request

    def request(self,endpoint,body=None):
        if self.fail:
            self.fail-=1
            raise Unavailable("warming")
        if endpoint=="/health":
            return dict(all_models_loaded=self.ready)
        if endpoint=="/system-info":
            return dict(devices=dict(amd_npu=dict(available=True,family="XDNA2")),
                        recipes=dict(flm=dict(backends=dict(npu=dict(state="installed")))))
        if endpoint=="/models?show_all=true":
            return dict(data=[self.model])
        self.assertEqual(endpoint,"/load")
        self.assertEqual(body,dict(model_name=NAME))
        self.loads.append(body["model_name"])
        self.ready=[self.row]
        return {}

    def action(self,action):
        return resume_model(self.agent,action,self.path,attempts=3,pause=lambda _:None)

    def test_restart_once_after_cold_start(self):
        self.assertEqual(self.action("save"),"saved")
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.assertEqual(json.loads(self.path.read_bytes()),dict(model=NAME,recipe="flm"))
        self.ready=[]
        self.fail=2
        self.assertEqual(self.action("restore"),"restored")
        self.assertEqual(self.action("restore"),"nothing-saved")
        self.assertEqual(self.loads,[NAME])
        self.ready=[]
        self.action("save")
        self.action("restore")
        self.assertEqual(self.loads,[NAME])

    def test_unload_busy_cpu_hybrid_ambiguous_clear_previous(self):
        for rows in ([],[dict(self.row,status="loading")],[dict(self.row,device="cpu")],
                     [dict(self.row,device="gpu|npu")],[self.row,self.row],
                     [dict(self.row,backend_alive=False)],[dict(self.row,model_name="../bad")]):
            self.ready=[self.row]
            self.action("save")
            self.ready=rows
            self.action("save")
            self.assertFalse(self.path.exists())
        self.assertFalse(self.loads)

    def test_no_download_replacement_or_foreign_models(self):
        for change in (dict(downloaded=False),dict(user_registered=True),dict(recipe="other"),
                       dict(cloud_provider="remote"),dict(id="other")):
            self.action("save")
            self.ready=[]
            with patch.dict(self.model,change):
                self.assertEqual(self.action("restore"),"not-eligible")
            self.ready=[self.row]
        self.action("save")
        self.assertEqual(self.action("restore"),"occupied")
        self.assertFalse(self.loads)

    def test_invalid_disabled_and_timeout(self):
        self.action("save")
        self.path.chmod(0o644)
        self.assertEqual(self.action("restore"),"invalid-state")
        self.action("save")
        with patch.dict(os.environ,STRATO_NPU_RESUME="0"):
            self.assertEqual(self.action("restore"),"disabled")
            self.assertFalse(self.path.exists())
        self.action("save")
        self.fail=4
        self.assertEqual(self.action("restore"),"unavailable")
        self.assertFalse(self.path.exists())
        self.assertFalse(self.loads)
