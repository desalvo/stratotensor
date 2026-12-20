# SPDX-License-Identifier: EUPL-1.2
import json
import unittest
from qwen_quality import correct, inputs


class Quality(unittest.TestCase):
    def test_strict_numeric(self):
        for text in ("28"," 28.\n"):
            self.assertTrue(correct(text,28,True))
        for text in ("28 or 43","28 sensors","2","028","28.1"):
            self.assertFalse(correct(text,28,True))
        self.assertFalse(correct("28",28,False))

    def test_source(self):
        pairs=list(inputs())
        self.assertEqual(len(pairs),5)
        for i,(_,frame,expected) in enumerate(pairs[2:]):
            self.assertEqual(frame.count(expected["identifier"].encode()),1)
            self.assertEqual(frame.count(expected["time"].encode()),1)
            self.assertEqual(sum(frame.index(key)<frame.index(b"[north]") for key in (b"[old]",b"[south]")),i)
            answer=json.dumps(expected)
            self.assertTrue(correct(answer,expected,True))
            self.assertFalse(correct(answer,expected,False))
            for bad in (answer.replace("north","old"),answer.replace("{",'{"source":"old",'),
                        answer+" other",json.dumps(dict(expected,extra=True))):
                self.assertFalse(correct(bad,expected,True))


if __name__=="__main__":
    unittest.main()
