# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import threading
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit", "tools", "benchmarks")]
from test_fieldkit_rc13 import Target, MESSAGES
import campaign
import diagnose
import xdna_parallel as parallel
import xdna_draft as draft
import lemonade_worker as flm


class Incremental(unittest.TestCase):
    def test_revision_and_halt(self):
        window = parallel.Window(None, parallel.perf_counter())
        offer = parallel.Offer(window)
        self.assertIsNone(offer(1))
        offer.publish("new")
        self.assertEqual(offer(3), "new")
        self.assertIsNone(offer(5))
        offer.publish("newer")
        self.assertEqual(offer(7), "newer")
        offer(None)
        self.assertFalse(window.end.is_set())  # still require the receipt
        offer.publish("ignored")
        self.assertIsNone(offer(9))
        second = parallel.Offer(window)
        second(None)
        self.assertFalse(window.end.is_set())
        second.publish("late")
        self.assertIsNone(second(11))

    def test_unconfirmed_proposal_cannot_escape(self):
        gpu = Target()
        original = gpu.stream
        def incomplete(*args, **kwargs):
            result = original(*args, **kwargs)
            return dict(result, stopped=True)
        gpu.stream = incomplete
        events = []
        with patch.object(draft,"preflight",return_value=None):
            with self.assertRaises(draft.npu_plugins.DraftFailure):
                draft.CheckedChat(gpu,None,MESSAGES,prefetch=True).stream(
                    "chatml",b"",192,events.append,threading.Event())
        self.assertFalse(events)
        self.assertIsNone(gpu.audit_ids)

    def test_gpu_fallback_does_not_contact_npu(self):
        gpu = Target()
        gpu.control = True
        parallel.observe(gpu,dict(accepted=0,generated=40),300,None)
        self.assertEqual(parallel.admission(gpu,192),"cooldown")
        with patch.object(gpu,"helper",side_effect=AssertionError), patch.object(
                draft,"preflight",side_effect=AssertionError):
            for _ in range(2):
                info = draft.CheckedChat(gpu,None,MESSAGES,prefetch=True).stream(
                    "chatml",b"",192,lambda _:None,threading.Event())
                self.assertEqual(info["draft"]["skipReason"],"cooldown")
        self.assertEqual(gpu.calls,2)
        self.assertIsNone(parallel.admission(gpu,192))

    def test_benefit_requires_accepted_and_lower_total(self):
        gpu = Target()
        gpu.moe = True
        self.assertEqual(parallel.admission(gpu,6),"short")
        record = dict(accepted=1,generated=100)
        parallel.observe(gpu,record,500,None)
        parallel.observe(gpu,record,500,"cooldown")
        parallel.observe(gpu,record,450,None)
        self.assertIsNone(parallel.admission(gpu,128))
        parallel.observe(gpu,record,501,None)
        self.assertEqual(parallel.admission(gpu,128),"cooldown")
        with patch.object(parallel,"perf_counter",return_value=gpu.parallel_cost["until"]+1):
            self.assertIsNone(parallel.admission(gpu,128))
        self.assertFalse(parallel.worthwhile(0,1,100))
        self.assertFalse(parallel.worthwhile(1,99,100))
        self.assertTrue(parallel.worthwhile(1,97,100))

    def test_real_target_turns_and_distractor(self):
        with ThreadPoolExecutor(1) as pool:
            gpu = Target()
            gpu.control = True
            messages, _ = diagnose.conversation(gpu,None,pool)
        self.assertEqual([m["role"] for m in messages],["system","user","assistant","user","assistant","user","assistant","user"])
        prompt,n = parallel.outline(messages)
        self.assertEqual(n,4)
        self.assertNotIn("Shared answer",str(prompt))
        self.assertIn("cafeteria", json.loads(prompt[1]["content"])[1]["excerpt"])
        def score(*sources):
            return diagnose.score(dict(outline=dict(intent="summary",sources=list(sources))))
        self.assertTrue(score(1,4,3)["exact"])
        self.assertEqual(score(1,2,4)["precision"],.5)
        self.assertEqual(score(1,2,4)["recall"],.5)
        self.assertFalse(score(1)["exact"])
        self.assertFalse(diagnose.score({})["valid"])

    def test_device_samples_never_claim_process_identity(self):
        w = diagnose.DeviceWindow()
        def add(render, percent, n):
            w.add(dict(scope=render,percent=percent),{(987654,0):(n,n)})
        add("renderD128",0,15)
        add("renderD128",90,18)
        add("renderD128",0,22)
        result = w.report()
        self.assertEqual((result["scope"],result["coincidentIntervals"],result["completed"]),
                         ("device-only",1,7))
        self.assertNotIn("987654",json.dumps(result))
        self.assertTrue(campaign.safe_metrics(result))
        add("renderD129",100,29)
        self.assertIsNone(w.report()["coincidentIntervals"])
        self.assertIsNone(diagnose.DeviceWindow().report()["submitted"])

    def test_idle_socket_stale_and_changed_binding(self):
        agent = SimpleNamespace(connection=Mock(return_value="new"))
        for binding, stamp, usable in [("flm",1,True),("flm",-20,False),("other",1,False)]:
            link=Mock()
            agent._draft_http=(link,stamp,binding)
            with patch("select.select",return_value=([],[],[])):
                selected=flm._draft_link(agent,"flm",5)
            self.assertEqual(selected,link if usable else "new")
            self.assertEqual(link.close.called, not usable)
            self.assertFalse(hasattr(agent,"_draft_http"))
