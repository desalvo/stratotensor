# SPDX-License-Identifier: EUPL-1.2
"""Offline, deterministic multilayer tests with no downloaded model or data."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import moe_pretrain as model

CFG = dict(width=8,context=12,layers=2,experts=5,top_k=3,seed=12)
DATA = np.frombuffer(b"abac "*100,dtype=np.uint8)


class Pretrain(unittest.TestCase):
    def test_derivatives_and_causality(self):
        w = model.initialize(CFG,np.float64)
        ids,targets = DATA[:12],DATA[1:13]
        logits = model.forward(w,CFG,ids)
        np.testing.assert_allclose(logits[:6],model.forward(w,CFG,ids[:6]),atol=1e-10)
        g = {}
        loss,aux,count = model.forward(w,CFG,ids,targets,g)
        self.assertTrue(np.all(count.sum(axis=1)==36))
        self.assertGreater(aux,0)
        for k,delta in g.items():
            pos = np.unravel_index(abs(delta).argmax(),delta.shape)
            old = w[k][pos]
            w[k][pos] = old+1e-6
            plus = sum(model.forward(w,CFG,ids,targets)[:2])
            w[k][pos] = old-1e-6
            minus = sum(model.forward(w,CFG,ids,targets)[:2])
            w[k][pos] = old
            self.assertAlmostEqual(delta[pos],(plus-minus)/2e-6,6,k)

    def test_transfer_and_replay(self):
        state = model.fresh(CFG,"synthetic",.01)
        def valid():
            return model.forward(state[1],CFG,DATA[-13:-1],DATA[-12:])[0]
        before = valid()
        for _ in range(60):
            model.step(state,DATA[:400])
        self.assertLess(valid(),before/2)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"base.npz"
            model.save(state,path)
            other = model.load(path)
            self.assertEqual(model.generate(state,"abc",5),model.generate(other,"abc",5))
            model.step(state,DATA)
            model.step(other,DATA)
            self.assertEqual(state[0],other[0])
            for a,b in zip(state[1:],other[1:]):
                for k in a:
                    np.testing.assert_array_equal(a[k],b[k])
            child = model.fresh(CFG,"new",.001,model.load(path)[1])
            model.step(child,DATA[::-1])
            self.assertEqual(model.load(path)[0]["step"],60)
            self.assertEqual(child[0]["step"],1)
            child[0]["routes"][0][0] += 1
            model.save(child,path)
            with self.assertRaises(ValueError):
                model.load(path)

    def test_invalid_layout(self):
        for k,v in (("top_k",1),("top_k",5),("width",0),("experts",True),("layers",0)):
            with self.assertRaises(ValueError):
                model.initialize({**CFG,k:v})


if __name__=="__main__":
    unittest.main()
