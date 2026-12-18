# SPDX-License-Identifier: EUPL-1.2
import unittest
from prefix_groups import compare, reused


class Engine:
    def generate(self,ids,n):
        return {"tokens":ids[-1:]*n}

    def branches(self,prompts,n,share):
        rows=[self.generate(ids,n) for ids in prompts]
        for r,k in zip(rows,reused(prompts)):
            r["reused"]=k if share else 0
        return {"branches":rows}


class TestFork(unittest.TestCase):
    def test_prefix_order(self):
        p=[[2,3,4],[5,4],[2,3],[2,3,4],[2,3,4,0],[1]]
        self.assertEqual(reused(p),[2,0,0,2,3,0])
        engine=Engine()
        def ll(ids,n,cache):
            return dict(engine.generate(ids,n),timings=dict(cache_n=0,prompt_n=len(ids)))
        data=compare(engine,engine,{"g":(p,4)},ll)
        self.assertEqual(len(data["g"]["samples"]["fork"]),4)
        self.assertTrue(all(data["g"]["samples"]["fork"][0]["equal"]))

    def test_wrong_reuse(self):
        class Bad(Engine):
            def branches(self,prompts,n,share):
                return super().branches(prompts,n,False)
        with self.assertRaises(RuntimeError):
            compare(Bad(),Engine(),{"g":([[1,2],[1,3]],3)})

    def test_external_cache_per_subtree(self):
        engine=Engine()
        flags=[]
        def ll(ids,n,cache):
            flags.append(cache)
            hits=int(cache)
            return dict(engine.generate(ids,n),timings=dict(cache_n=hits,prompt_n=len(ids)-hits))
        p=[[3,1],[1,1],[3,2],[2,1]]
        compare(engine,engine,{"g":(p,2)},ll)
        self.assertEqual(flags,[False,False,False,True]*4)

    def test_restore_from_previous_group(self):
        engine=Engine()
        def restore(ids,n,cache):
            hits=len(ids)-1 if cache else 0
            return dict(engine.generate(ids,n),timings=dict(cache_n=hits,prompt_n=len(ids)-hits))
        with self.assertRaisesRegex(RuntimeError,"exceeds request-local"):
            compare(engine,engine,{"g":([[1,2,3],[1,4,5]],2)},restore)
