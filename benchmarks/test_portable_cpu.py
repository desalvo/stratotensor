# SPDX-License-Identifier: EUPL-1.2
import unittest
from portable_cpu import measure, quality


class Fixture:
    def __init__(self, value=1, finish="eos", replies=("28", "43.")):
        self.worker = self
        self.value = value
        self.finish = finish
        self.replies = iter(replies)

    def prepare(self, operation, prompt, n):
        return [len(prompt)]

    def generate(self, *args):
        if len(args) == 2:
            return dict(tokens=[self.value])
        return dict(prompt_token_ids=[len(args[1])], prompt_tokens=1, tokens=[self.value],
                    text=next(self.replies), finish_reason=self.finish)


class PortableTest(unittest.TestCase):
    def test_compare(self):
        cases = measure([Fixture(), Fixture()])
        self.assertEqual(set(cases), {"short", "unicode", "records"})
        self.assertEqual(len(cases["records"]["candidate_ms"]), 4)
        with self.assertRaises(RuntimeError):
            measure([Fixture(), Fixture(2)])

    def test_completeness_and_numeric_accuracy(self):
        self.assertTrue(all(r["exact"] for r in quality([Fixture(), Fixture()])))
        self.assertFalse(any(r["exact"] for r in quality([Fixture(finish="length") for _ in range(2)])))
        for text in ("128", "28 or 36", "28\n43", "28.5"):
            self.assertFalse(quality([Fixture(replies=(text, "43")) for _ in range(2)])[0]["exact"])
        with self.assertRaises(RuntimeError):
            quality([Fixture(), Fixture(replies=("26", "43"))])


if __name__ == "__main__":
    unittest.main()
