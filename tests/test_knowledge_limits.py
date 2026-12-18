# SPDX-License-Identifier: EUPL-1.2
"""Exercise the Knowledge subprocess limits without capping the test runner."""
from pathlib import Path
import resource
import subprocess
import sys
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import knowledge_rpc as rpc

MIB = 1024**2
INF = resource.RLIM_INFINITY
AS = resource.RLIMIT_AS


class Limits(unittest.TestCase):
    def simulate(self, platform, reserved, inherited=(INF, INF), ignore=False):
        limits = {AS: inherited, resource.RLIMIT_CPU: (5, 9), resource.RLIMIT_CORE: (INF, INF)}
        def apply(key, pair):
            soft, hard = pair
            if key == AS and soft < reserved:
                raise ValueError("map already larger than target")
            self.assertTrue(hard == INF or soft <= hard)
            self.assertTrue(limits[key][1] == INF or hard <= limits[key][1])
            if not ignore:
                limits[key] = pair
        with patch.object(rpc.sys, "platform", platform), \
             patch.object(resource, "getrlimit", limits.__getitem__), \
             patch.object(resource, "setrlimit", side_effect=apply) as setter:
            rpc.apply_limits()
            self.assertLessEqual(setter.call_count, 45)
        self.assertEqual(limits[resource.RLIMIT_CPU], (5, 5))
        self.assertEqual(limits[resource.RLIMIT_CORE], (0, 0))
        self.assertEqual(limits[AS][0], limits[AS][1])
        return limits[AS][0]

    def test_large_apple_silicon_vm_map(self):
        for size in (17 * MIB, 415 * 1024 * MIB + 12345):
            cap = self.simulate("darwin", size)
            self.assertLessEqual(cap - size, 384 * MIB)
            self.assertGreaterEqual(cap - size, 352 * MIB)

    def test_stricter_parent(self):
        self.assertEqual(self.simulate("darwin", 71*MIB, (93*MIB, 128*MIB)), 93*MIB)
        self.assertEqual(self.simulate("linux", 0, (200*MIB, INF)), 200*MIB)

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            self.simulate("darwin", 300*MIB, (200*MIB, 200*MIB))
        with self.assertRaises(ValueError):
            self.simulate("darwin", 0, ignore=True)

    def test_linux_absolute_cap(self):
        self.assertEqual(self.simulate("linux", 0), 384*MIB)

    def test_real_child(self):
        subprocess.run([sys.executable, "-IB", "-c", """
import sys, resource
sys.path.insert(0, sys.argv[1])
import knowledge_rpc
knowledge_rpc.apply_limits()
for key in (resource.RLIMIT_AS, resource.RLIMIT_CPU, resource.RLIMIT_CORE):
    soft, hard = resource.getrlimit(key)
    assert soft == hard and hard != resource.RLIM_INFINITY
import sqlite3
assert sqlite3.connect(':memory:').execute('select 42').fetchone() == (42,)
""", str(TOOLS)], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
