# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("benchmarks/fieldkit", "tools", "benchmarks")]
import accelerators
import activity
import campaign
import meter
import studio_bundled


class Evidence(unittest.TestCase):
    def test_meter_client_set_regression_disconnect(self):
        samples = iter([{"secret": 50}, {"secret": 55}, {"reopened": 80}, {"reopened": 0}, {}])
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        reader = meter.ServiceMeter(a.detach())
        with b, reader.channel:
            thread = Thread(target=meter.serve, args=(b, lambda: next(samples)))
            thread.start()
            try:
                rows = [reader.snapshot() for _ in range(5)]
                self.assertNotIn("secret", json.dumps(rows))
                self.assertEqual([accelerators._counter_state(l, r) for l, r in zip(rows, rows[1:])],
                                 ["active", "changed", "changed", "missing"])
            finally:
                reader.channel.close()
                thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(reader.snapshot(), {})

    def test_reject_stale_reply(self):
        a,b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        reader = meter.ServiceMeter(a.detach())
        with b, reader.channel:
            b.sendall(meter.REPLY.pack(0, 1, 200))
            self.assertEqual(reader.snapshot(), {})

    def test_engine_cycles_are_not_wall_time(self):
        with tempfile.TemporaryDirectory() as work:
            proc = Path(work)
            path = proc / "42"
            fd = path / "fdinfo"
            fd.mkdir(parents=True)
            (path / "stat").write_text("42 (name) "+"0 "*19+"101")
            def update(value):
                (fd/"2").write_text("drm-driver: amdgpu\ndrm-client-id: 12\n"
                                    f"drm-cycles-compute0: {value}\ndrm-total-cycles-compute0: 10000\n"
                                    "drm-engine-capacity-gfx: 1\ndrm-engine-gfx0: 0 ns\n")
                return activity.counters(42, proc, include_gpu_cycles=True)[2]
            before, after = update(50), update(56)
            self.assertEqual(len(after), 2)
            self.assertEqual(sum(activity.counters(42,proc)[2].values()), 0)
            self.assertEqual(accelerators._counter_state(before,after), "cycles")
            self.assertEqual(accelerators._counter_state(after,after), "idle")
            self.assertEqual(accelerators._counter_state(after,before), "changed")

    def test_only_affected_workloads(self):
        names = list(campaign.PAIRED)+["Qwen3-32B-Q4_K_M"]
        plan = list(campaign.plan(names,names,False,True))
        self.assertEqual(len(plan),7)
        self.assertTrue(all("npu" in k and why is None for k, _, why in plan))
        self.assertEqual(len(list(campaign.plan([],[],False,True))),4)
        self.assertEqual(len(list(campaign.plan(names[:1],[],False,True))),4)

    def test_full_fit_and_tight_budget(self):
        mib = studio_bundled.memory.MIB
        response = subprocess.CompletedProcess([],0,b"  ROCm0: test (65536 MiB, 60000 MiB free)")
        with patch("studio_bundled.subprocess.run",return_value=response), \
             patch("device_memory.available",return_value=60*1024*mib), \
             patch("device_memory.worker_policy",return_value=dict(reserveMiB=4352,capMiB=40960)):
            for limit, full in [(20479,False),(20480,True),(40960,True)]:
                plan = dict(preferFull=True, limit=limit)
                device = studio_bundled.hip_device(Path("/tmp"),{},api="hip",arch="gfx1151",
                           payload=20480*mib, moe=True, fit=plan)
                self.assertEqual(plan["full"],full)
                self.assertEqual(plan["limit"],limit)
                args = studio_bundled.fit_options(device,plan)
                self.assertEqual("--gpu-layers" in args,full)
                self.assertEqual(args[args.index("--fit")+1], "off" if full else "on")


if __name__ == "__main__":
    unittest.main()
