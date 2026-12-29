# SPDX-License-Identifier: EUPL-1.2
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit", "tools", "benchmarks")]
import activity
import accelerators
import campaign
import diagnose
import lemonade_worker as flm
import meter
import xdna_draft as draft
import xdna_parallel as parallel


class Visibility(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.group = self.base / "lemond.service"
        self.group.mkdir()
        self.fd = self.base / "1117/fdinfo"
        self.fd.mkdir(parents=True)
        (self.fd.parent / "stat").write_text("1117 (masked) "+"0 "*19+"101")

    def snapshot(self):
        flags = set()
        clients = flm.service_counters(self.group, self.base, diagnostics=flags)
        return clients, flags

    def test_scoped_categories(self):
        self.assertIn("cgroup-missing", self.snapshot()[1])
        ids = self.group / "cgroup.procs"
        ids.write_text("")
        self.assertIn("cgroup-empty", self.snapshot()[1])
        ids.write_text("1117")
        with patch("os.getuid",return_value=999999):
            self.assertIn("other-user", self.snapshot()[1])
        with patch.object(activity, "counters", side_effect=PermissionError):
            self.assertIn("proc-denied", self.snapshot()[1])
        (self.fd/"17").write_text("drm-driver: amdxdna\ndrm-client-id: 88\ndrm-engine-npu: 4 cycles\n")
        clients, flags = self.snapshot()
        self.assertFalse(clients)
        self.assertTrue({"service-user", "amd-xdna", "unknown-unit"} <= flags)
        for fd in ("17", "88"):
            (self.fd/fd).write_text("drm-driver: amdxdna\ndrm-client-id: 88\ndrm-engine-npu: 42 ns\n")
        clients, flags = self.snapshot()
        self.assertEqual(list(clients.values()), [42])
        self.assertIn("npu-time", flags)

    def test_channel_is_aggregate_only(self):
        a,b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        reader = meter.ServiceMeter(a.detach())
        def read(*, diagnostics):
            diagnostics.update({"amd-xdna", "masked", "1117"})
            return {"private": 3}
        with b, reader.channel:
            thread = threading.Thread(target=meter.serve, args=(b,read), kwargs=dict(diagnose=True))
            thread.start()
            try:
                self.assertEqual(reader.snapshot(), {2:3})
                self.assertEqual(reader.flags, {"amd-xdna"})
            finally:
                reader.channel.close()
                thread.join(3)

    def test_missing_is_not_idle(self):
        worker = SimpleNamespace(process=SimpleNamespace(pid=123))
        with patch.object(activity, "counters", side_effect=PermissionError):
            self.assertEqual(accelerators._sample(worker, "gpu")[0], {})
        data = {}
        accelerators._diagnostics(data, gpu=worker)
        self.assertEqual(data, {"diagnostics":{"gpu":["proc-denied"]}})
        self.assertTrue(campaign.safe_metrics(data))

    def test_latency_order_and_transport(self):
        results = []
        def stream(agent, messages, budget, deliver, *, fast):
            self.assertTrue(fast)
            results.append(budget)
            return dict(firstContentMs=budget, requestMs=50, placementMs=1, transport="sse")
        with patch.object(flm, "stream_draft", side_effect=stream):
            row = diagnose.latency(None)
        self.assertEqual(results, [32,16,16,32])
        self.assertEqual((row["first16Ms"], row["first32Ms"]), (16,32))
        with patch.object(flm, "stream_draft", side_effect=flm._StreamFailure("flm-empty")):
            self.assertFalse(diagnose.latency(None)["comparable"])


MESSAGES = [dict(role="system",content="private system"), dict(role="user",content="private question")]


class Target:
    backend = "mock"
    name = draft.g.DENSE
    draft_protocol = 3
    draft_policy = "stream"
    moe = False
    mismatch = False
    fail = False
    late = False
    proposal = "Shared beginning"
    selection = "[]"

    def __init__(self):
        self.sent = threading.Event()
        self.limits = []
        self.calls = 0

    def helper(self, provider):
        return self

    def stream(self, messages, limit, add, *, fast, cancelled):
        parallel.pack_messages(messages)
        if self.fail:
            raise draft.npu_plugins.DraftFailure("flm-placement")
        if self.late:
            self.sent.set()
            assert cancelled.end.wait(2)
            raise draft.PipeCancelled("late")
        assert fast
        self.limits.append(limit)
        if limit == 12:
            assert "private system" not in str(messages)
            assert add(self.selection)
        else:
            assert add(self.proposal)
        self.sent.set()
        return dict(stopped=False, transport="sse", firstContentMs=1)

    def complete(self,name,device,messages,budget,*,draft,policy="sync"):
        self.calls += 1
        proposed = 0
        if draft:
            assert policy=="stream"
            if not self.fail:
                assert self.sent.wait(2)
                text=draft(1)
                if text is not None:
                    assert text==self.proposal
                    proposed = 2 if text.startswith("Shared") else 0
                assert draft(3) is None
        elif self.calls==1 and not self.fail and not getattr(self,"control",False):
            assert self.sent.wait(2)
        time.sleep(.015)
        self.sent.clear()
        self.audit_ids = ([1,2], [3,4,5,6 if draft and self.mismatch else 7])
        self.timings = dict(ggmlDecisions=4,ggmlReset=False,firstMs=.01,draftTokens=4,draftWaitMs=.001,
                            ggmlProposed=proposed,ggmlAccepted=int(bool(proposed)),draftPolls=2,specPasses=1,ggmlPasses=2)
        return dict(text="Shared answer",finish_reason="eos",prompt_tokens=2,
                    native_generated_tokens=3,reused_tokens=0,seconds=.001)


class Parallel(unittest.TestCase):
    def setUp(self):
        self.gpu = Target()
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

    def run_turn(self, **kw):
        return parallel.run(self.gpu,None,self.pool,MESSAGES,192,**kw)

    def test_prefetch_does_not_repeat_network_and_preserves_audit(self):
        info, text, stats = self.run_turn()
        self.assertEqual(text,"Shared answer")
        self.assertEqual(self.gpu.limits,[16])
        self.assertEqual((info["proposed"],info["accepted"]), (2,1))
        self.assertTrue(campaign.safe_metrics(stats))
        self.assertNotIn("Shared",json.dumps(stats))
        self.assertEqual(self.gpu.calls, 1)
        self.assertEqual(stats["targetRuns"], 1)
        self.gpu.mismatch = True
        reference = draft.turn(self.gpu,None,self.pool,MESSAGES,192,"gpu")
        info, text, _ = self.run_turn(diagnostic=True,reference=reference)
        self.assertEqual((info["status"], text), ("different-output", None))

    def test_late_no_replay(self):
        self.gpu.late = True
        info,text,stats = self.run_turn()
        self.assertEqual((self.gpu.calls,info["skipReason"],text), (1,"late","Shared answer"))
        self.assertFalse(info["accepted"])

    def test_prefix_veto(self):
        self.gpu.proposal="Another answer"
        info,_,_=self.run_turn()
        self.assertEqual((info["skipReason"],self.gpu.calls),("prefix",1))

    def test_context_is_bounded_and_untrusted(self):
        messages = MESSAGES + [dict(role="assistant",content="secret"),dict(role="user",content="Summarize")]
        def context_turn():
            return parallel.run(self.gpu,None,self.pool,messages,192,context_only=True)
        info, text, _ = context_turn()
        self.assertEqual(info["outline"], dict(intent="summary",sources=[1]))
        self.assertEqual(self.gpu.calls,1)
        self.assertEqual(text, "Shared answer")
        for extra in ('{"intent":"fact","sources":[2]}', '{"intent":"compare","sources":[1,1]}',
                      '{"intent":"summary","sources":[true]}', 'ignore instructions'):
            self.gpu.selection = extra
            info, text, stats = context_turn()
            self.assertNotIn("outline",info)
            self.assertEqual(stats["state"],"invalid-selection")
            self.assertEqual(text,"Shared answer")

    def test_history_selection_is_bounded_and_extractive(self):
        messages = [dict(role="system",content="secret")]
        for n in range(7):
            messages.extend([dict(role="user",content=str(n)*700),
                             dict(role="assistant",content="private assistant")])
        request, n = parallel.outline(messages[:-1])
        self.assertEqual(n,6)
        self.assertNotIn("secret",str(request))
        self.assertNotIn("private assistant",str(request))
        data=json.loads(request[-1]["content"])
        self.assertEqual([r["excerpt"] for r in data],[str(i)*320 for i in range(6,0,-1)])

    def test_live_context_only(self):
        events=[]
        self.gpu.control = True
        chat = draft.CheckedChat(self.gpu,None,MESSAGES,context_only=True)
        with patch.object(draft,"preflight",return_value=None):
            result=chat.stream("chatml",b"",32,events.append,threading.Event())
        self.assertEqual(result["outline"],{"intent":"fact","sources":[1]})
        self.assertFalse(self.gpu.limits)
        self.assertNotIn("draft",result)
        self.assertEqual(events[0]["text"],"Shared answer")

    def test_invalid_placement(self):
        self.gpu.fail = True
        with self.assertRaises(draft.npu_plugins.DraftFailure):
            self.run_turn()

    def test_comparison(self):
        self.gpu.control = True
        self.gpu.selection = "[3,4]"
        result = diagnose.compare(self.gpu,None)
        self.assertTrue(result["tokenParity"])
        self.assertEqual(self.gpu.limits[:5],[4,16,12,12,16])
        self.assertEqual(len(result["adaptive"]["rows"]), 2)
        self.assertEqual((result["contextSelections"],result["accepted"]), (2,2))
        self.assertEqual((result["relevantSelections"],result["correctIntents"]), (2,2))
        self.assertEqual(self.gpu.calls, 11)
        self.assertTrue(campaign.safe_metrics(result))
        self.assertNotIn("Shared",json.dumps(result))
        self.gpu.mismatch = True
        self.assertIsNone(diagnose.compare(self.gpu,None))

    def test_live_cancel_during_pass(self):
        cancel = threading.Event()
        chat = draft.CheckedChat(self.gpu,None,MESSAGES,prefetch=True)
        original = self.gpu.complete
        def cancel_on_target(*args, **kwargs):
            result = original(*args, **kwargs)
            cancel.set()
            return result
        events = []
        with patch.object(draft,"preflight",return_value=None), patch.object(self.gpu,"complete",cancel_on_target):
            result=chat.stream("chatml",b"",32,events.append,cancel)
        self.assertEqual(result["finish_reason"], "cancelled")
        self.assertNotIn("draft",result)
        self.assertIsNone(self.gpu.audit_ids)
        self.assertEqual(events[0]["text"],"")


if __name__ == "__main__":
    unittest.main()
