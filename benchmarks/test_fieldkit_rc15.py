# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit", "tools", "benchmarks")]
from test_fieldkit_rc13 import Target, MESSAGES
import campaign
import diagnose
import studio_ggml
import xdna_parallel as parallel
import xdna_draft as draft


class Synchronized(unittest.TestCase):
    def test_strict_history(self):
        for text, code in [("", "empty"), (" "*128+"[]","size"), ("[2","json"),
                           ("[3] private","json"), ("{}","container"), ("[1]","current"),
                           ("[0]","range"), ("[5]","range"), ("[2,3,4]","count"),
                           ("[true]","type"), ('["2"]',"type"), ("[2.0]","type"),
                           ("[2,2]","duplicate")]:
            self.assertEqual(parallel.previous_sources(text,4), (None,code))
        for text, sources in [("[]",[1]), (" [4, 3] ",[1,4,3])]:
            self.assertEqual(parallel.previous_sources(text,4), (sources,None))

    def test_live_private_failure_and_current(self):
        gpu = Target()
        body = MESSAGES + [dict(role="assistant",content="secret"),dict(role="user",content="Riassumi")]
        with patch.object(draft,"preflight",return_value=None):
            for value, expected in [("[2]",dict(intent="summary",sources=[1,2])),
                                    ("private answer",dict(intent="unavailable",sources=[],issue="json"))]:
                gpu.selection = value
                result = draft.CheckedChat(gpu,None,body,context_only=True).stream(
                    "chatml",b"",192,lambda _:None,threading.Event())
                self.assertEqual(result["outline"],expected)
                self.assertNotIn("private",json.dumps(result))
        gpu.control = True
        with patch.object(gpu,"helper",side_effect=AssertionError), patch.object(
                draft,"preflight",side_effect=AssertionError):
            result = draft.CheckedChat(gpu,None,MESSAGES,context_only=True).stream(
                "chatml",b"",192,lambda _:None,threading.Event())
        self.assertEqual(result["outline"]["sources"],[1])

    def test_receipt_requires_verified_window(self):
        receipt = dict(alignedAt=97,sourceAfter=5,anchorWidth=4,sourceTokens=9,missedAnchors=1)
        def verify(**extra):
            return studio_ggml.alignment_receipt({**receipt,**extra},95,192,[[97,2,2]])
        self.assertEqual(verify(),receipt)
        for override in (dict(alignedAt=96),dict(anchorWidth=2),dict(sourceAfter=True),
                         dict(sourceTokens=7),dict(missedAnchors=13),dict(anchorWidth=6)):
            with self.assertRaises(ValueError):
                verify(**override)

    def test_acknowledged_stop_and_reuse(self):
        gpu = Target()
        def stream(messages, limit, add, *, fast, cancelled):
            self.assertTrue(add("Shared beginning"))
            gpu.sent.set()
            self.assertTrue(closed.wait(2))
            self.assertFalse(add("unused"))
            return dict(stopped=True,transport="sse",firstContentMs=1)
        gpu.stream = stream
        complete = gpu.complete
        def verify(*a, **kw):
            value = complete(*a, **kw)
            kw["draft"](None)
            closed.set()
            return value
        gpu.complete = verify
        with ThreadPoolExecutor(1) as pool:
            for _ in range(2):
                closed = threading.Event()
                record, answer, stats = parallel.run(gpu,None,pool,MESSAGES,192,diagnostic=True)
                self.assertTrue(stats["earlyStop"])
                self.assertEqual((stats["chunks"],record["accepted"],answer),(2,1,"Shared answer"))
                self.assertNotIn("unused",json.dumps(stats))

    def test_estimated_late_arrival_has_bounded_backoff(self):
        gpu = Target()
        record = dict(accepted=0,generated=100)
        parallel.observe(gpu,record,600,None,first_ms=450)
        for reason in ("cooldown","cooldown","late","late"):
            self.assertEqual(parallel.admission(gpu,32),reason)
            parallel.observe(gpu,record,500,reason)
        self.assertIsNone(parallel.admission(gpu,32))
        self.assertIsNone(parallel.admission(gpu,192))
        self.assertTrue(campaign.safe_metrics(gpu.parallel_cost))

    def test_disjoint_scopes(self):
        window = dict(submitted=3,completed=3,gpuBusyReadings=2,coincidentIntervals=1,
                      missingIntervals=0,samples=3,gpuReadings=3)
        control = dict(window,submitted=0,completed=0,coincidentIntervals=0)
        row = dict(deviceWindow=window,clientCounters=dict(gpu="active",npu="missing"))
        data = diagnose.evidence([row],[control])
        self.assertTrue(data["controlsQuiet"] and data["coincidentInEveryProbe"])
        self.assertFalse(data["clientActivityConfirmed"])
        self.assertIsNone(diagnose.evidence([row],[dict(control,missingIntervals=1)])["controlsQuiet"])
        self.assertFalse(diagnose.evidence([row],[window])["controlsQuiet"])
        row["clientCounters"]["npu"] = "active"
        self.assertTrue(diagnose.evidence([row],[control])["clientActivityConfirmed"])

    def test_adaptive_turns_bypass_with_zero_proposals(self):
        gpu = Target()
        gpu.control, gpu.proposal, gpu.selection = True, "other", "[4,3]"
        def snapshot():
            return dict(gpu={12345678:0},npu={})
        # Context mocks have no GPU polls. Synchronize their synthetic reply
        # rather than depending on the OS scheduling it within a 15 ms nap.
        real_run = parallel.run
        complete = gpu.complete
        def run(*a, **kw):
            if kw.get("context_only"):
                gpu.sent.clear()
                def wait_selection(*args, **kwargs):
                    self.assertTrue(gpu.sent.wait(2))
                    return complete(*args, **kwargs)
                with patch.object(gpu, "complete", side_effect=wait_selection):
                    return real_run(*a, **kw)
            return real_run(*a, **kw)
        with patch.object(parallel, "run", side_effect=run):
            data = diagnose.compare(gpu,None,snapshot)
        self.assertEqual(data["adaptive"]["bypasses"],2)
        self.assertEqual([r["state"] for r in data["adaptive"]["rows"]], ["cooldown"]*2)
        self.assertEqual(gpu.limits,[4,16,12,12,16])
        self.assertEqual(data["recommendation"],"gpu")
        self.assertEqual(data["relevantSelections"],2)
        self.assertIsNone(data["performance"]["acceptanceRate"])
        self.assertTrue(campaign.safe_metrics(data))
        self.assertNotIn("12345678",json.dumps(data))
        self.assertNotIn("Shared",json.dumps(data))


if __name__ == "__main__":
    unittest.main()
