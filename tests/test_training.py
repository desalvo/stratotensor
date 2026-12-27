# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual CPU model, including packaged copies, without external weights."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, sys.argv.pop(1) if len(sys.argv)>1 and Path(sys.argv[1]).is_dir()
                else str(Path(__file__).resolve().parents[1]/"tools"))
import tiny_transformer as model

DATA = "abac "*96


class Training(unittest.TestCase):
    def test_causality_gradients_and_attention(self):
        state = model.initialize("scratch", "char", DATA, 11)
        w = model.effective(state)
        grad = model.blank(w)
        x, y = [1, 2, 1, 3], [2, 1, 3, 1]
        loss = model.forward(w, x, y, grad)
        import math
        expected = sum(-math.log(model.forward(w, x[:i+1])[t]) for i, t in enumerate(y))/len(y)
        self.assertAlmostEqual(expected, loss, 12)
        self.assertNotEqual(model.forward(w, [1, 2, 1]), model.forward(w, [1, 3, 1]))
        for key, rows in w.items():
            _, i, j = max((abs(g), i, j) for i, row in enumerate(grad[key]) for j, g in enumerate(row))
            value = rows[i][j]
            rows[i][j] = value+1e-6
            plus = model.forward(w, x, y)
            rows[i][j] = value-1e-6
            minus = model.forward(w, x, y)
            rows[i][j] = value
            self.assertAlmostEqual(grad[key][i][j], (plus-minus)/2e-6, 6, key)

    def test_external_document_scores_all_targets(self):
        state=model.initialize("scratch","char",DATA,42,experts=4)
        text="baac "*5
        w=model.effective(state)
        ids=model.tokenize(state,text)
        saved=model.encode_json(state)
        report=model.score_document(state,text)
        a=model.forward(w,ids[:16],ids[1:17])
        b=model.forward(w,ids[16:-1],ids[17:])
        self.assertAlmostEqual(report["loss"],(16*a+8*b)/24)
        self.assertEqual(sum(report["routes"]),48)
        self.assertEqual(model.encode_json(state),saved)
        for text in ("a","z1","a"*2049):
            with self.assertRaises(ValueError):
                model.score_document(state,text)

    def test_training_replay_and_transfer(self):
        base = model.initialize("scratch", "char", DATA, 42)
        train, valid = model.corpus(base, DATA)
        before = model.evaluate(base, valid)
        for _ in range(120):
            model.step(base, train)
        self.assertLess(model.evaluate(base, valid), before/10)
        self.assertEqual(model.generate(base, "ab", 8), "ac abac ")
        original = copy.deepcopy(base)
        for mode in ("continue", "lora", "qlora"):
            dataset = "acab "*96
            child = model.initialize(mode, "char", dataset, 42, base)
            train, valid = model.corpus(child, dataset)
            before = model.evaluate(child, valid)
            saved = copy.deepcopy(child["base"])
            if mode == "qlora":
                self.assertIsInstance(saved["q"][0][1], str)
                self.assertNotEqual(model.unpack4(saved["q"]), base["weights"]["q"])
            if mode != "continue":
                self.assertSetEqual(set(child["weights"]), {s+t for s in ("q","v","head") for t in ("_a","_b")})
            for _ in range(25):
                model.step(child, train)
            restarted = json.loads(model.encode_json(child))
            for _ in range(35):
                model.step(child, train)
                model.step(restarted, train)
            self.assertEqual(model.digest(model.encode_json(child)), model.digest(model.encode_json(restarted)))
            self.assertEqual(child["base"], saved)
            self.assertLess(model.evaluate(child, valid), before/2)
            self.assertEqual(base, original)

    def test_moe_routing_gradients(self):
        w = model.initialize("scratch", "char", DATA, 11, experts=4)["weights"]
        grad, routes = model.blank(w), [0]*4
        x, y = [1, 2, 1, 3], [2, 1, 3, 1]
        model.forward(w, x, y, grad, routes)
        self.assertEqual(sum(routes), 2*len(x))
        for key in w:
            _, i, j = max((abs(g), i, j) for i, row in enumerate(grad[key]) for j, g in enumerate(row))
            value = w[key][i][j]
            w[key][i][j] = value+1e-6
            plus = model.forward(w, x, y)
            w[key][i][j] = value-1e-6
            minus = model.forward(w, x, y)
            w[key][i][j] = value
            self.assertAlmostEqual(grad[key][i][j], (plus-minus)/2e-6, 6, key)
        self.assertGreater(max(map(abs,sum(grad["router"],[]))),0)
        w["router"] = model.zeros(4,model.WIDTH)
        del w["expert.2.up"], w["expert.3.down"]  # unselected experts must never execute
        routes = [0]*4
        model.forward(w, x, routes=routes)
        self.assertEqual(routes,[1,1,0,0])

    def test_moe_transfer_replay_and_layout(self):
        for e in (4,8):
            base = model.initialize("scratch","char",DATA,42,experts=e)
            train, valid = model.corpus(base,DATA)
            before = model.evaluate(base,valid)
            router = copy.deepcopy(base["weights"]["router"])
            for _ in range(80):
                model.step(base,train)
            self.assertNotEqual(router,base["weights"]["router"])
            self.assertLess(model.evaluate(base,valid),before/5)
            self.assertEqual(len(model.generate(base,"ab",8)),8)
            model.validate_layout(base)
            for mode in ("continue","lora","qlora"):
                child = model.initialize(mode,"char",DATA,42,base)
                self.assertEqual(child["routes"],[0]*e)
                model.step(child,train)
                copy2 = json.loads(model.encode_json(child))
                for state in (copy2,child):
                    model.step(state,train)
                    model.validate_layout(state)
                self.assertEqual(child,copy2)
            with self.assertRaises(ValueError):
                model.initialize("continue","char",DATA,42,base,experts=4)
            base["routes"][0] += 1
            with self.assertRaises(ValueError):
                model.validate_layout(base)
            base["routes"][0] -= 1
            base["first"]["router"].pop()
            with self.assertRaises(ValueError):
                model.validate_layout(base)

    def test_restart_rejects_malformed_optimizer_vocabulary_and_quantized_base(self):
        base = model.initialize("scratch", "char", DATA, 11, experts=4)
        train, _ = model.corpus(base, DATA)
        model.step(base, train)
        child = model.initialize("qlora", "char", DATA, 11, base)
        model.step(child, train)
        snapshot = model.encode_json(child)
        for key, value in (("step", True), ("lr", 0), ("lr", float("inf")), ("seed", False),
                           ("mode", "other"), ("alphabet", "abba"), ("tokenizer", "unknown")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                model.validate_layout(dict(child, **{key: value}))
        for field, key, value in (("base", "q", -1), ("second", "q_a", -0.5), ("weights", "v_b", True)):
            bad = json.loads(snapshot)
            bad[field][key][0][0] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                model.validate_layout(bad)
        bad = json.loads(snapshot)
        bad["base"]["q"][0][1] = "AAAAAAAA"
        with self.assertRaises(ValueError):
            model.validate_layout(bad)
        resumed = json.loads(snapshot)
        model.validate_layout(resumed)
        for _ in range(3):
            self.assertEqual(model.step(child, train), model.step(resumed, train))
        self.assertEqual(model.encode_json(child), model.encode_json(resumed))

    def test_boundaries_and_tokenizers(self):
        data = "abcd "*80+"Ω"*100
        s = model.initialize("scratch", "char", data, 42)
        train, valid = model.corpus(s, data)
        self.assertNotIn(0, train)
        self.assertEqual(set(valid), {0})
        self.assertNotIn("Ω", s["alphabet"])
        with self.assertRaises(ValueError):
            model.generate(s, "Ω", 1)
        with self.assertRaises(ValueError):
            model.initialize("continue", "byte", data, 42, s)
        with self.assertRaises(ValueError):
            model.corpus(s, DATA)
        s = model.initialize("scratch", "byte", data, 42)
        self.assertEqual(model.tokenize(s, "Ω"), list("Ω".encode()))
        model.step(s, model.corpus(s, data)[0])
        self.assertLess(len(model.encode_json(s)), 800000)
        with self.assertRaises(ValueError):
            model.generate(s, "x", 65)


if __name__ == "__main__":
    unittest.main()
