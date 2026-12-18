# SPDX-License-Identifier: EUPL-1.2
import unittest
from long_decode import compare, PREVIOUS, CURRENT, DRAFT, PRIOR_DRAFT, ACT, diagnostics


class Fake:
    def __init__(self,last=7):
        self.last=last

    def generate(self,ids,count):
        return dict(tokens=[1,self.last],decode_seconds=.1,accepted=0,proposed=0,decode_blocks=1,
                    activation_accepted=0,activation_proposed=0)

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
        data=compare({key:Fake() for key in (PREVIOUS,CURRENT,DRAFT,PRIOR_DRAFT,ACT)},{"test":[1,2]},other,None)
        self.assertEqual(data["repeats"],6)
        sample=data["cases"]["test"]
        self.assertEqual(sample["summary"][DRAFT]["decode_tps"],10)
        self.assertFalse(sample["summary"]["llama.cpp"]["same_ids"])
        self.assertEqual(len(sample["streamed"][DRAFT]["events_seconds"]),2)

    def test_regression(self):
        with self.assertRaises(RuntimeError):
            compare({PREVIOUS:Fake(),CURRENT:Fake(),DRAFT:Fake(9)},{"test":[1,2]},None,None)

    def test_activation_regression(self):
        group={key:Fake() for key in (PREVIOUS,CURRENT,DRAFT,PRIOR_DRAFT)}
        group[ACT]=Fake(10)
        with self.assertRaises(RuntimeError):
            compare(group,{"test":[1,2]},None,None)

    def test_diagnostics(self):
        def check(text):
            return diagnostics("sources",[1,2,3],[2,3],text)["source_correct"]
        self.assertTrue(check('{"source":"B","count":43}'))
        self.assertFalse(check('{"count":43.0,"source":"B"}'))
        self.assertFalse(check('{"count":2,"count":43,"source":"B"}'))
        self.assertFalse(check('{"count":43,"source":"C"}'))
        self.assertTrue(diagnostics("python",[2,3],[3],"def f(): pass")["defines_function"])
        self.assertFalse(diagnostics("python",[2,3],[3],"def f(")["python_syntax"])
        self.assertTrue(diagnostics("story",[1,2,3,4,5],[2,3,4,5],"")["exact_echo"])
