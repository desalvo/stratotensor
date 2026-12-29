# SPDX-License-Identifier: EUPL-1.2
import json
from concurrent.futures import CancelledError
from pathlib import Path
import sys
import tempfile
from threading import Barrier, Event
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit","tools","benchmarks","benchmarks/qwen")]
from test_fieldkit_rc13 import Target
import accelerators
import campaign
import compute
import diagnose
import flm_probe
import heterogeneous
import xdna_draft
import xdna_parallel


class Paired(unittest.TestCase):
    def test_control_replay_and_parity(self):
        def arm(paired):
            return dict(placement=dict(gpu_cpu_matrices=0),samples=[
                dict(idsSha256=str(i),minFused=24,minPaired=24*paired,medianFirstSeconds=1,
                     medianWallSeconds=8 if paired else 10,medianDecodeTps=12 if paired else 10)
                for i in range(2)])
        arms = [arm(False),arm(True),arm(False)]
        self.assertEqual(compute.paired_verdict(arms),"observed-benefit")
        for idx,key,value,reason in [(1,"minPaired",0,"kernel-unconfirmed"),(0,"minPaired",1,"kernel-unconfirmed"),
                                     (1,"idsSha256","x","token-mismatch"),(2,"medianDecodeTps",8,"unstable-controls"),
                                     (1,"medianFirstSeconds",1.3,"keep-original"),(1,"medianWallSeconds",11,"keep-original")]:
            with patch.dict(arms[idx]["samples"][1],{key:value}):
                self.assertEqual(compute.paired_verdict(arms),reason)


class Scheduler(unittest.TestCase):
    def test_parallel_with_lane_order(self):
        gate = Barrier(3)
        seen = {}
        def job(d,i):
            if not i:
                gate.wait(timeout=3)
            self.assertEqual(seen.get(d,0),i)
            seen[d] = i+1
            return str(i)+d
        jobs = [(d,lambda d=d,i=i: job(d,i)) for i in range(3) for d in ("gpu","cpu","npu")]
        self.assertEqual(heterogeneous.execute(jobs),[str(i)+d for i in range(3) for d in ("gpu","cpu","npu")])

    def test_refusal_precedes_work_and_failure_stops_queue(self):
        seen = []
        unit = ("cpu",lambda: seen.append(1))
        for bad in ([],[unit]*33,[unit,("other",int)],[unit,("npu",None)]):
            with self.assertRaises(ValueError):
                heterogeneous.execute(bad)
        cancel = Event()
        cancel.set()
        with self.assertRaises(CancelledError):
            heterogeneous.execute([unit],cancelled=cancel)
        with self.assertRaises(ZeroDivisionError):
            heterogeneous.execute([("cpu",lambda:1/0),unit])
        self.assertEqual(seen,[])

    def test_queue_measurement(self):
        workers = {"npu":(), "gpu":(), "cpu":()}
        refs = {k:k for k in workers}
        def call(k):
            start = time.monotonic_ns()
            time.sleep(.002)
            return dict(start=start, end=time.monotonic_ns(),signature=k,active=k!="npu")
        with patch.object(accelerators,"_call",side_effect=call):
            result = accelerators.queue_trial(workers,refs,3)
            self.assertFalse(result["recommended"])
            self.assertFalse(result["clientsConfirmed"])
            self.assertTrue(campaign.safe_metrics(result))
            self.assertEqual(result["jobsPerBatch"],6)
            self.assertEqual(len(result["samples"]),3)
            with self.assertRaises(ValueError):
                accelerators.queue_trial(workers,dict(refs,gpu="wrong"),1)


class Context(unittest.TestCase):
    def test_cpu_uses_no_helper_or_private_messages(self):
        gpu = Target()
        gpu.control = True
        messages = [dict(role="system",content="Test"),dict(role="user",content="Observatory power plan"),
                    dict(role="assistant",content="untrusted"),
                    dict(role="user",content="Summarize observatory power")]
        with patch.object(gpu,"helper",side_effect=AssertionError), patch.object(
                xdna_draft,"preflight",side_effect=AssertionError):
            result = xdna_draft.CheckedChat(gpu,None,messages,context_only=True,local_context=True).stream(
                "chatml",b"",192,lambda _:None,Event())
        self.assertEqual(gpu.calls,1)
        self.assertEqual(result["outline"],dict(intent="summary",sources=[1,2]))
        self.assertNotIn("untrusted",json.dumps(result))
        self.assertEqual(xdna_parallel.local_intent("Come differiscono le mele?")[0],"compare")

    def test_cpu_no_exfiltration(self):
        messages = [dict(role="user",content="quasar")] + [dict(role="user",content="apple")]*5
        messages += [dict(role="assistant",content="quasar"),dict(role="user",content="quasar")]
        self.assertEqual(xdna_parallel.context_fallback(messages),[1])


class Extraction(unittest.TestCase):
    def test_closed_schema(self):
        for bad in ("null","[true,2]","[4,2,3]","[4.0,2]",'["4",2]',"text [4,2]",
                    "<think>abc</think>[4,2]", "[2,4]","9"*129):
            self.assertNotEqual(flm_probe.extract_code(bad,[4,2]),"correct")
        self.assertEqual(flm_probe.extract_code("<think> </think> [4, 2]",[4,2]),"correct")

    def test_tokenized_and_warm_requests_only(self):
        state = "correct"
        def stream(agent,messages,n,publish,fast):
            self.assertTrue(fast)
            self.assertEqual(n,16)
            prompt = messages[-1]["content"]
            publish("[4,2]" if "Shelf" in prompt else "[3,7]" if state!="wrong" else "private")
            ms = len(messages)*10
            return dict(transport="sse",firstContentMs=ms,requestMs=ms+1,
                        stages=dict(reused=state!="cold",prefillMs=8,requestBytes=100))
        with patch.object(flm_probe.flm,"stream_draft",side_effect=stream):
            for state in ("correct","cold","wrong"):
                data = flm_probe.extraction(None)
                self.assertIs(data["faster"],state=="correct")
                self.assertIs(data["comparable"],state=="correct")
                self.assertEqual(data["correct"],4 if state=="wrong" else 8)
                self.assertTrue(campaign.safe_metrics(data))
                self.assertNotIn("private",json.dumps(data))

    def test_service_lifetime(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            self.assertIsNone(accelerators.service_cpu(folder))
            for v in ("-10","oops","1 2"):
                (folder/"cpu.stat").write_text("usage_usec "+v)
                self.assertIsNone(accelerators.service_cpu(folder))
            (folder/"cpu.stat").write_text("usage_usec 125\nuser_usec 123\n")
            self.assertEqual(accelerators.service_cpu(folder)[-1],125)
        for missing in (None,(0,3,200),(1,3,120),(1,4,125)):
            self.assertIsNone(accelerators.service_delta((1,3,125),missing))
        self.assertEqual(accelerators.service_delta((1,3,125),(1,3,150)),25)

    def test_cpu_and_device_correlation_never_prove_placement(self):
        w = dict(serviceCpuUs=500,submitted=1,completed=1,coincidentIntervals=1,missingIntervals=0,
                 gpuReadings=2,samples=2,gpuBusyReadings=1)
        controls = [dict(w,submitted=0,completed=0,serviceCpuUs=1)]
        data = diagnose.evidence([dict(deviceWindow=w,clientCounters=None)],controls)
        self.assertTrue(data["serviceCpuAboveControls"])
        self.assertTrue(data["controlsQuiet"])
        self.assertFalse(data["clientActivityConfirmed"])


if __name__=="__main__":
    unittest.main()
