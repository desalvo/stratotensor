# SPDX-License-Identifier: EUPL-1.2
import unittest
from portable_cpu import measure, quality, paired_exact, quality_matrix


class Fixture:
    def __init__(self, value=1, finish="eos", replies=("28", "43.")):
        self.worker = self
        self.value = value
        self.finish = finish
        self.replies = iter(replies)
        self.frames = []

    def prepare(self, operation, prompt, n):
        return [len(prompt)]

    def generate(self, *args):
        if len(args) == 2:
            return dict(tokens=[self.value])
        self.frames.append(args[1])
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

    def test_examples_are_separate_from_focusing_and_keep_the_raw_inputs(self):
        raw = ("28", "13", "43", "9")
        guided = ("28", "43", "13", "9")
        engines = [Fixture(replies=raw * 3 + guided) for _ in range(2)]
        report = quality_matrix(engines)
        self.assertEqual(len(report["answers"]), 2)
        self.assertEqual(len(report["crossover"]), 2)
        self.assertEqual([r["text"] for r in report["answers"] + report["crossover"]], list(raw))
        self.assertEqual([r["text"] for r in report["full_example"]], list(guided))
        self.assertEqual(report["paired_exact"]["example_on_full"],
                         dict(gained=1, lost=1, both_exact=1, neither_exact=1))
        self.assertEqual(report["paired_exact"]["example_on_focused"],
                         dict(gained=0, lost=0, both_exact=2, neither_exact=2))
        left, right = [e.frames for e in engines]
        self.assertEqual(left, right)
        self.assertEqual(len(left), 16)
        for i in range(4):
            self.assertEqual(left[i].count(b" sensors."), 20)
            self.assertEqual(left[4+i].count(b" sensors."), 1)
            self.assertEqual(left[8+i].count(b" sensors."), 2)
            self.assertEqual(left[12+i].count(b" sensors."), 21)
            self.assertTrue(left[12+i].endswith(left[i][left[i].index(b"Station "):]))
            self.assertIn(b"Station 7 has 19 sensors.", left[12+i])

    def test_matrix_requires_all_pairs_and_both_decoders(self):
        replies = ("28", "43", "43", "28") * 4
        for index in (0, 3, 5, 9, 15):
            changed = list(replies)
            changed[index] = "incorrect"
            with self.assertRaisesRegex(RuntimeError, "answer parity failure"):
                quality_matrix([Fixture(replies=replies), Fixture(replies=changed)])
        rows = quality_matrix([Fixture(replies=replies) for _ in range(2)])["full_example"]
        for left, right in ((rows, rows[::-1]), (rows[:3], rows[:3]), (rows[:1]*4, rows[:1]*4)):
            with self.assertRaises(RuntimeError):
                paired_exact(left, right)

    def test_completeness_and_numeric_accuracy(self):
        self.assertTrue(all(r["exact"] for r in quality([Fixture(), Fixture()])))
        self.assertFalse(any(r["exact"] for r in quality([Fixture(finish="length") for _ in range(2)])))
        for text in ("128", "28 or 36", "28\n43", "28.5"):
            self.assertFalse(quality([Fixture(replies=(text, "43")) for _ in range(2)])[0]["exact"])
        with self.assertRaises(RuntimeError):
            quality([Fixture(), Fixture(replies=("26", "43"))])


if __name__ == "__main__":
    unittest.main()
