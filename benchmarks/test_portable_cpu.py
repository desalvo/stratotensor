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

    def test_position_and_count_are_independent(self):
        original = quality([Fixture(), Fixture()])
        opposite = quality([Fixture(replies=("43", "28")) for _ in range(2)], crossover=True)
        rows = original + opposite
        self.assertEqual([(r["expected"], r["station_position"]) for r in rows],
                         [(28, 11), (43, 2), (43, 11), (28, 2)])
        self.assertEqual(len({r["prompt_frame_sha256"] for r in rows}), 4)
        self.assertTrue(all(r["exact"] for r in rows))
        replies = ("Station 11 has 28 sensors. Station 11 has 43 sensors.", "60")
        bad = quality([Fixture(replies=replies) for _ in range(2)])
        self.assertEqual([r["first_count"] for r in bad], [28, 60])
        self.assertFalse(any(r["exact"] for r in bad))
        with self.assertRaises(RuntimeError):
            quality([Fixture(), Fixture(replies=("43", "28"))], crossover=True)

    def test_focused_generation_is_measured_independently(self):
        rows = quality([Fixture(replies=("28", "13")) for _ in range(2)], focused=True)
        self.assertEqual([r["exact"] for r in rows], [True, False])
        self.assertEqual([r["station_position"] for r in rows], [11, 2])

    def test_correct_statements_are_distinct_from_numeric_only_answers(self):
        replies = ("Station 11 has 28 sensors.", "43")
        rows = quality([Fixture(replies=replies) for _ in range(2)], focused=True, example=True)
        self.assertEqual([r["full_statement"] for r in rows], [True, False])
        self.assertEqual([r["exact"] for r in rows], [False, True])

    def test_completeness_and_numeric_accuracy(self):
        self.assertTrue(all(r["exact"] for r in quality([Fixture(), Fixture()])))
        self.assertFalse(any(r["exact"] for r in quality([Fixture(finish="length") for _ in range(2)])))
        for text in ("128", "28 or 36", "28\n43", "28.5"):
            self.assertFalse(quality([Fixture(replies=(text, "43")) for _ in range(2)])[0]["exact"])
        with self.assertRaises(RuntimeError):
            quality([Fixture(), Fixture(replies=("26", "43"))])


if __name__ == "__main__":
    unittest.main()
