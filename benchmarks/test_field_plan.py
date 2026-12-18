# SPDX-License-Identifier: EUPL-1.2
from hashlib import sha256
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from field_plan import FieldPlan
from field_trial import trial


def digest(s):
    return sha256(s.encode()).hexdigest()


class MockWorker:
    def __init__(self):
        self.calls=[]

    def branches(self,prompts,n):
        self.calls.append(prompts)
        return {"branches":[{"tokens":[ids[-1]]} for ids in prompts]}


class Fields(unittest.TestCase):
    def test_exact(self):
        plan=FieldPlan("🔭 {north} / {south}.")
        rng=random.Random(582)
        for _ in range(1000):
            a,b=rng.randrange(10**rng.randrange(1,10)),rng.randrange(100)
            s=f"🔭 {a} / {b}."
            rows=plan.execute(s,digest(s),["south","north","south"])
            self.assertEqual([r["value"] for r in rows],[b,a,b])
            for r in rows:
                self.assertEqual(s[r["start"]:r["end"]],str(r["value"]))
                self.assertEqual(r["generated_tokens"],0)
            self.assertIsNot(rows[0],rows[2])

    def test_validation(self):
        for bad in ["","{x}/{x}","{x}{z}","{x}2","{x:04d}","{","{0}","{x.y}"]:
            with self.assertRaises(ValueError):FieldPlan(bad)
        plan=FieldPlan("A {n}.")
        w=MockWorker()
        for bad in ["A 00.","A 1.0.","A ２.","A -2.","A 9999999999.","A 2. ","A 1.A 2."]:
            with self.assertRaises(ValueError):plan.execute(bad,digest(bad),[[1],"n"],w)
        s="A 2."
        for invalid in [[True],[1.0],[-1],[],None,"absent",["2"]]:
            with self.assertRaises(ValueError):plan.execute(s,digest(s),[[1],invalid],w)
        with self.assertRaises(ValueError):plan.execute(s,digest("A 3."),[[1]],w)
        with self.assertRaises(ValueError):plan.execute(s,digest(s),[[2]]*5,w,256)
        self.assertEqual(w.calls,[])

    def test_mixed(self):
        plan=FieldPlan("A {n}.")
        w=MockWorker()
        s="A 7."
        rows=plan.execute(s,digest(s),[[9,8],"n",[9,4]],w)
        self.assertEqual(w.calls,[[[9,8],[9,4]]])
        self.assertEqual([r.get("value",r.get("tokens")) for r in rows],[[8],7,[4]])
        result=trial(w,lambda s:list(s.encode()),lambda ids:str(ids[0]))
        self.assertEqual(len(result),2)
        for item in result:
            self.assertEqual(item["free_mentions"],[False,False])
            self.assertEqual(len(item["mixed"]),8)
            self.assertEqual(len(item["samples_ms"]["full"]),4)
