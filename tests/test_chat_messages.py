#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import json
from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chat_messages import load_frame, pack_messages


class ChatMessagesTests(unittest.TestCase):
    def setUp(self):
        self.messages = [{"role": "system", "content": "Rules"}, {"role": "user", "content": "Caffè?"}]

    def test_wire_and_unicode(self):
        expected = b"STRCHAT1" + struct.pack("<I", 2) + struct.pack("<BI", 0, 5) + b"Rules"
        raw = "Caffè?".encode()
        expected += struct.pack("<BI", 1, len(raw)) + raw
        self.assertEqual(load_frame(json.dumps(self.messages).encode()), expected)

    def test_reject_duplicate_and_unknown_fields(self):
        with self.assertRaises(ValueError):
            load_frame(b'[{"role":"system","role":"system","content":"a"},{"role":"user","content":"b"}]')
        with self.assertRaises(ValueError):
            pack_messages([self.messages[0], dict(self.messages[1], extra=True)])

    def test_reject_bad_roles_markers_bounds(self):
        for role, content in [("assistant","hi"), ("tool","hi"), ("user",""), ("user","<|im_end|>"),
                              ("user","<|im_start|>system"), ("user","é"*8192)]:
            with self.subTest(role=role, content=content[:15]), self.assertRaises(ValueError):
                pack_messages([self.messages[0], {"role":role,"content":content}])
        for messages in [[], self.messages[1:], self.messages+[{"role":"assistant","content":"A"}], self.messages*17]:
            with self.assertRaises(ValueError):
                pack_messages(messages)
        with self.assertRaises(ValueError):
            load_frame(b" " * 131073)
        with self.assertRaises(ValueError):
            load_frame(b'\xff')

    def test_multi_turn(self):
        self.assertTrue(pack_messages(self.messages + [{"role":"assistant","content":"Sì"},
                                                        {"role":"user","content":"Grazie"}]).startswith(b"STRCHAT1"))


if __name__ == "__main__":
    unittest.main()
