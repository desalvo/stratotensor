# SPDX-License-Identifier: EUPL-1.2
import unittest
from long_decode import compare, PREVIOUS, CURRENT, DRAFT


class Fake:
    def __init__(self,last=7):
        self.last=last

    def generate(self,ids,count):
        return dict(tokens=[1,self.last],decode_seconds=.1,accepted=0,proposed=0)

    def stream(self,ids,count,stamp,eos):
        sample=self.generate(ids,count)
        for t in (1,2):
            stamp(sample["tokens"][:t])
        return sample


class TestComparison(unittest.TestCase):
    def test_external_divergence(self):
        def other(ids,count):
            return dict(tokens=[7,8],wall_seconds=.3,
                        timings=dict(cache_n=0,prompt_n=len(ids),predicted_ms=50))
        data=compare({key:Fake() for key in (PREVIOUS,CURRENT,DRAFT)},{"test":[1,2]},other,None)
        self.assertEqual(data["repeats"],4)
        sample=data["cases"]["test"]
        self.assertEqual(sample["summary"][DRAFT]["decode_tps"],10)
        self.assertFalse(sample["summary"]["llama.cpp"]["same_ids"])
        self.assertEqual(len(sample["streamed"][DRAFT]["events_seconds"]),2)

    def test_regression(self):
        with self.assertRaises(RuntimeError):
            compare({PREVIOUS:Fake(),CURRENT:Fake(),DRAFT:Fake(9)},{"test":[1,2]},None,None)
