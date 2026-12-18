# SPDX-License-Identifier: EUPL-1.2
import unittest
from precision import aggregate


def case(n, divergence):
    row = dict(positions=n, changed=1, first_change=1, mean_kl=divergence, max_kl=divergence,
               max_abs_logit=5, reference_nll=2, candidate_nll=2+divergence)
    return dict(tokens=n+1,digit8=row,digit16=dict(row))


class TestPrecision(unittest.TestCase):
    def test_positions(self):
        result = aggregate({"first":case(1,1),"second":case(3,0)})["digit16"]
        self.assertEqual(result["changed"],2)
        self.assertEqual(result["mean_kl"],0.25)
        self.assertEqual(result["max_kl"],1)
        self.assertEqual(result["candidate_nll"],2.25)

    def test_bad_rows(self):
        for key, value in [("changed",3),("first_change",0),("positions",1),
                           ("reference_nll",1),("mean_kl",float("nan")),("max_kl",0)]:
            data = case(2,1)
            data["digit16"][key] = value
            with self.assertRaises(ValueError):
                aggregate({"bad":data})
