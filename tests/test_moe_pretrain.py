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
    def test_factor_probe(self):
        import moe_factor_probe as probe
        state = model.fresh(CFG,"model",.001)
        w = state[1]["0.0.up"]
        x = np.eye(8,dtype=np.float32)
        np.testing.assert_allclose(x @ probe.factor(w,8),w,atol=1.e-6)
        with self.assertRaises(ValueError):
            probe.factor(w,0)
        empty = probe.Observe(w)
        self.assertIs(probe.factor(w,3,empty),w)
        self.assertIs(probe.adaptive(empty,.95),w)
        with self.assertRaises(ValueError):
            probe.adaptive(empty,1.1)
        repeated = np.ones((32,8),dtype=np.float32)
        observed = repeated @ empty
        compact = probe.adaptive(empty,.99)
        self.assertEqual(compact.left.shape[1],1)
        np.testing.assert_allclose(repeated @ compact,observed,atol=2.e-6)
        identity = probe.Observe(x)
        _ = x @ identity
        self.assertIs(probe.adaptive(identity,.99),x)
        with self.assertRaises(ValueError):
            probe.probe(state,DATA,DATA,[2])
        result = probe.probe(state,DATA,DATA[:40],[2],benchmark=True)
        self.assertEqual(len(result["trials"]),2)
        self.assertAlmostEqual(result["baselineBitsPerByte"],model.evaluate(state,DATA[:40])["bitsPerByte"],places=5)
        for row in result["trials"]:
            self.assertLess(row["modelBytes"],result["modelBytes"])
            self.assertTrue(0 <= row["greedyAgreement"] <= 1)
            self.assertEqual(row["cpu"]["steps"],CFG["context"])
        np.testing.assert_array_equal(w,model.fresh(CFG,"model",.001)[1]["0.0.up"])

    def test_selective_checkpoint_reads(self):
        state = model.fresh(CFG,"model",.001)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"test.npz"
            model.save(state,path)
            for slots in (1,3,None):
                text, info = model.generate_checkpoint(path,"a",1,slots=slots)
                self.assertEqual(text,model.generate(state,"a",1))
                self.assertEqual(info["expertMisses"],CFG["layers"]*CFG["top_k"])
                self.assertLess(info["expertBytesRead"]+info["sharedBytes"],info["allWeightsBytes"])
                text, info = model.generate_checkpoint(path,"abc",25,slots=slots)
                self.assertEqual(text,model.generate(state,"abc",25))
                self.assertLessEqual(info["residentExperts"],CFG["layers"]*(slots or CFG["experts"]))
            with self.assertRaises(ValueError):
                model.generate_checkpoint(path,"a",1,slots=0)
            # Optimizer validation still applies to training and is unnecessary for inference.
            state[3]["token"].fill(-1)
            model.save(state,path)
            self.assertEqual(model.generate_checkpoint(path,"abc",3)[0],model.generate(state,"abc",3))
            with self.assertRaises(ValueError):
                model.load(path)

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

    def test_cache_and_sliding_absolute_positions(self):
        state=model.fresh(CFG,"synthetic",.002)
        for _ in range(5):
            model.step(state,DATA)
        decoder=model.Decoder(state)
        for start,end in ((0,3),(3,4),(4,9),(9,12)):
            actual=decoder.append(DATA[start:end])
            reference=model.forward(state[1],CFG,DATA[:end])[start:]
            np.testing.assert_allclose(actual,reference,atol=2e-5,rtol=2e-5)
        with self.assertRaises(ValueError):
            decoder.append([12])
        for prompt in ("a","abac "*5):
            self.assertEqual(model.generate(state,prompt,25),model.generate(state,prompt,25,cached=False))

    def test_accumulation_and_legacy_resume(self):
        import copy
        state=model.fresh(CFG,"a",.002,accumulate=4)
        legacy=model.fresh(CFG,"a",.002)
        legacy[0].update(format="strato-moe-byte-v1")
        del legacy[0]["accumulate"],legacy[0]["ancestors"]
        model.step(legacy,DATA)
        repeated=np.array([1]*60,dtype=np.uint8)
        single=model.fresh(CFG,"a",.002)
        model.step(state,repeated)
        model.step(single,repeated)
        for a,b in zip(state[1:],single[1:]):
            for k in a:
                np.testing.assert_allclose(a[k],b[k],atol=1e-6)
        for row in state[0]["routes"]:
            self.assertEqual(sum(row),4*12*3)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"state.npz"
            model.save(legacy,path)
            self.assertEqual(model.load(path)[0],legacy[0])
            model.save(state,path)
            resume=model.load(path)
            model.step(resume,DATA)
            model.step(state,DATA)
            self.assertEqual(resume[0],state[0])
            for k in state[1]:
                np.testing.assert_array_equal(resume[1][k],state[1][k])
            bad=copy.deepcopy(state)
            bad[0]["accumulate"]=True
            model.save(bad,path)
            with self.assertRaises(ValueError):
                model.load(path)

    def test_external_evaluation_boundaries_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            files=[Path(d)/str(i) for i in range(4)]
            for path,text in zip(files,[b"abcdefghij12345",b"ab",b"training",b"parent"]):
                path.write_bytes(text)
            state=model.fresh(CFG,model.fingerprint(files[2]),.002,ancestors=[model.fingerprint(files[3])])
            result=model.evaluate_documents(state,files[:2])
            a,b=result["documents"]
            self.assertEqual((a["windows"],a["targetBytes"],b["targetBytes"]),(2,14,1))
            self.assertAlmostEqual(result["crossEntropy"],(14*a["crossEntropy"]+b["crossEntropy"])/15)
            self.assertEqual(sum(a["routes"][0]),14*CFG["top_k"])
            self.assertEqual(state[0]["step"],0)
            for docs in ([files[0],files[0]],files[2:],files[3:],[]):
                with self.assertRaises(ValueError):
                    model.evaluate_documents(state,docs)

    def test_invalid_layout(self):
        for k,v in (("top_k",1),("top_k",5),("width",0),("experts",True),("layers",0)):
            with self.assertRaises(ValueError):
                model.initialize({**CFG,k:v})


if __name__=="__main__":
    unittest.main()
