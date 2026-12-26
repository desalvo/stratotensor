# SPDX-License-Identifier: EUPL-1.2
"""Static provisioning and serial framing checks. Kernel boot is a separate CI test."""
import ipaddress
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/cluster"))
import moe_vm_lab as lab


class Guests(unittest.TestCase):
    def test_pairwise_interfaces_no_host_network(self):
        main = lab.network(0)
        self.assertEqual(len(main), 3)
        macs = set(main)
        for rank, addr in enumerate(main.values(), 1):
            worker = lab.network(rank)
            self.assertEqual(len(worker), 1)
            terminal, = worker.values()
            self.assertNotEqual(addr, terminal)
            self.assertIn(ipaddress.ip_address(terminal), ipaddress.ip_network(addr+"/30", strict=False))
            macs.update(worker)
        self.assertEqual(len(macs), 6)
        for rank in range(4):
            descriptors = [5, 6, 7] if rank == 0 else [5]
            args = lab.command("kernel", "root", rank, descriptors, "tcg")
            self.assertIn("-nodefaults", args)
            self.assertEqual([args[i+1] for i, a in enumerate(args) if a == "-netdev"],
                             [f"socket,id=link{i},fd={fd}" for i, fd in enumerate(descriptors)])
            self.assertFalse({"-nic", "-net", "-drive", "-fsdev", "-virtfs"} & set(args))

    def test_serial_frames_and_redaction(self):
        command = "print('boot');print('COORDINATOR');print('SEND 1');print('REPORT do-not-log')"
        with subprocess.Popen([sys.executable, "-IB", "-c", command], stdout=subprocess.PIPE) as p:
            deadline = time.monotonic()+5
            self.assertEqual(lab.receive(p, b"COORDINATOR", deadline), b"")
            self.assertEqual(lab.receive(p, b"SEND ", deadline), b"1")
            with self.assertRaises(RuntimeError) as exc:
                lab.receive(p, b"VERIFIED ", deadline)
            self.assertNotIn("do-not-log", str(exc.exception))

    def test_module_dependency_order_and_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("common", "pci", "net"):
                (root/f"{name}.ko").write_text(name)
            lines = [f"insmod {root}/common.ko\ninsmod {root}/{name}.ko\n" for name in ("pci", "net")]
            with patch.object(subprocess, "check_output", side_effect=lines):
                script = lab.modules(root)
            self.assertEqual(script.count("insmod"), 3)
            self.assertEqual([(root/f"driver{i}.ko").read_text() for i in range(3)], ["common", "pci", "net"])


if __name__ == "__main__":
    unittest.main()
