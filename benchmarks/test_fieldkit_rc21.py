# SPDX-License-Identifier: EUPL-1.2
"""Synthetic RC21 invariants. No model downloads, listeners or real device claims."""
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/d) for d in ("benchmarks/fieldkit","tools","benchmarks","benchmarks/qwen")]
import campaign
import paired35
import rc21_report as reader
import sustained as s
import tiles
import xdna_parallel as xp


class History(unittest.TestCase):
    def test_logit_gaps_are_private(self):
        a=((20,123,30),(.1,.002,.2))
        b=((20,999,30),(.2,.004,.5))
        self.assertIsNone(s.divergence(a,a))
        self.assertEqual(s.divergence(a,b),dict(index=1,fullGap=.002,scopedGap=.004))
        self.assertEqual(s.divergence(a,((20,),()))["index"],1)
        self.assertIsNone(s.divergence(a,((20,7),(.1,-1)))["scopedGap"])

    def test_aligned_guard_and_changed_chat(self):
        for moe in (False,True):
            engine=SimpleNamespace(moe=moe)
            def run(reuse,restored=100,changed=False):
                initial=dict(reused=0,generated=8,inputCount=1024,outputSha256="a"*64,stop="length",
                             checkpointRequired=100,checkpointSaved=100,checkpointFailed=False)
                row=dict(reused=reuse,alignedPrefix=True,checkpointRestored=restored)
                with patch.object(s,"chat",side_effect=[("OK",initial),("out",row)]):
                    return s.turn(engine,0,False,True,42,change_scope=changed)
            self.assertTrue(run(512)["hit"])
            self.assertFalse(run(0,0)["hit"])
            with self.assertRaises(ValueError):
                run(1024)
            with self.assertRaises(ValueError):
                run(512,changed=True)
            if moe:
                with self.assertRaises(ValueError):
                    run(512,0)

    def test_independent_public_log(self):
        observations=s.public_log()[1]["content"].splitlines()[1:-1]
        self.assertEqual(len(set(observations)),48)
        self.assertTrue(all("pressure" in row and "temperature" in row for row in observations))

    def test_exact_paired_evidence(self):
        order=[]
        closed=[]
        def start(kind):
            self.assertEqual(order,closed)
            order.append(kind)
            return SimpleNamespace(layers=41,buffer_mib=100,close=lambda:closed.append(kind))
        ids=[3,7,9]
        def sample(t,digest):
            return dict(output=digest,prompt=s.ggml.digest(ids),firstMs=50,decodeTPS=191,
                        prefillMs=42,decodeMs=1000,decisions=192,stop="length",callMs=t)
        def run(digest):
            with patch.object(paired35,"direct_turn",return_value=(ids,sample(2000,"a"*64))), \
                 patch.object(paired35,"reference_turn",return_value=sample(1800,digest)) as call:
                result=paired35.measure(start,4096)
                self.assertEqual(call.call_count,22)
                self.assertEqual(call.call_args.args[1:],(ids,192))
                return result
        good=run("a"*64)
        self.assertTrue(good["eligible"])
        self.assertTrue(reader.paired(good,True)["eligible"])
        with patch.dict(good["proof"][-1],outputSha256="b"*64), self.assertRaises(ValueError):
            reader.paired(good,True)
        times=good["arms"]["llama"]["rows"]
        with patch.dict(times[5],callMs=6000):
            # One outlier is above nearest-rank p95 for n=20.
            self.assertTrue(reader.paired(good,True)["eligible"])
            with patch.dict(times[6],callMs=6000),self.assertRaises(ValueError):
                reader.paired(good,True)
        self.assertEqual(order,["ggml","llama","llama","ggml"])
        self.assertEqual(closed,order)
        bad=run("b"*64)
        self.assertFalse(bad["eligible"] or bad["parity"])
        self.assertTrue(campaign.safe_metrics(bad))

    def test_stream_requires_every_token_and_final_receipt(self):
        class Events(io.BytesIO):
            status=200
            def getheader(self,*args):
                return "text/event-stream; charset=utf-8"
        def get(events):
            chunks=Events(b"".join(b"data: "+json.dumps(e).encode()+b"\n\n" for e in events))
            with patch.object(paired35,"perf_counter",side_effect=[.01,.02,.03,.04,.05,.06,.07,.08,.09,.10,.11,.12]):
                return paired35.stream_result(chunks,[3,7,9],2,0)
        start=dict(index=0,tokens_evaluated=3,tokens_predicted=0,stop=False,tokens=[])
        a=dict(start,tokens=[11],tokens_predicted=1)
        b=dict(start,tokens=[12],tokens_predicted=2)
        final=dict(start,tokens_predicted=2,stop=True,truncated=False,stop_type="limit",
                   timings=dict(prompt_ms=7,predicted_ms=14,predicted_n=2,prompt_n=3,cache_n=0))
        result=get([start,a,b,final])
        self.assertEqual(result["firstMs"],50)
        self.assertEqual(result["prefillMs"],7)
        self.assertEqual(result["decodeMs"],14)
        self.assertEqual(result["output"],s.ggml.digest([11,12]))
        for frames in ([b,final],[a,a,final],[a,b],[a,b,dict(final,truncated=True)]):
            with self.assertRaises(ValueError):
                get(frames)

    def test_direct_observes_first_signal_separately(self):
        engine=SimpleNamespace(timings=dict(prefillCallMs=9))
        def fake(e,task):
            e.on_first()
            return [3],dict(firstMs=12,decodeTPS=50,decisions=3)
        with patch.object(s.ggml,"direct",side_effect=fake), patch.object(
                paired35,"perf_counter",side_effect=[0,.015,.060]):
            _,row=paired35.direct_turn(engine)
        self.assertEqual((row["firstMs"],row["prefillMs"],row["decodeMs"]),(15,9,40))
        self.assertIsNone(engine.on_first)

    def test_graph_cache_tail(self):
        def sample(full):
            r=dict(finish_reason="length",cancelled=False,resident=True,tokens=list(range(32)),
                   gpu_cpu_overlap=False,gpu_projections=33,prompt_token_ids=[1]*173,
                   gpu_paired_prefill=396,gpu_paired=1116,gpu_tile_width=4,gpu_graph_capacity=128,
                   gpu_tile_specialized=0,gpu_graph_entries=128,gpu_graph_full=full,gpu_graph_tail_full=full,
                   gpu_graph_direct=full,gpu_graph_builds=0,gpu_prefill_fused=396,gpu_graph_failures=0,
                   gpu_graph_runs=1512-full,gpu_tile_graphs=396-full,first_token_seconds=.5,
                   prompt_tokens=173,gpu_tile_registers=123,gpu_tile_local_bytes=0,
                   gpu_tile_blocks_per_cu=12,gpu_tile_tails=36,gpu_tile_weight_bytes=10,gpu_tile_input_values=20)
            engine=SimpleNamespace(generate=lambda *a:dict(r))
            return tiles.samples(engine,"prompt",4,True,128)
        self.assertTrue(sample(0)["confirmed"])
        short=sample(16)
        self.assertFalse(short["confirmed"])
        self.assertEqual(short["orderEvidence"][0]["tailFull"],160)
        self.assertEqual(short["graphFailures"],0)


class Classification(unittest.TestCase):
    def test_balanced_unseen_and_cpu(self):
        for start in (0,20):
            pairs=set()
            for i in range(start,start+20):
                text,label,swap=s.example(i)
                pairs.add((text,swap))
                expected=s.document(i,"split")[1]
                self.assertEqual(s.local_document(text,swap),expected)
                for mode in s.VARIANTS:
                    messages,gold=s.document(i,mode)
                    self.assertEqual(gold,expected)
                    self.assertEqual(len(messages)==2,mode in ("split","splitHint"))
                    self.assertEqual(messages[-1]["content"].endswith("/no_think"),mode in ("compact","splitHint"))
            self.assertEqual(len(pairs),20)
        self.assertIsNone(s.local_document("Snow and payment",False))
        self.assertIsNone(s.local_document("Unrelated",False))
        self.assertFalse(set(s.DOCUMENTS[:5]) & set(s.DOCUMENTS[5:]))

    def simulate(self,kind,grammar=False):
        def reply(provider,messages,limit,deliver,*,fast,trace,binary_choice=False):
            trace.update(reasoningObserved=False)
            body=" ".join(m["content"] for m in messages)
            text=next(v for pair in s.DOCUMENTS for v in pair if v in body)
            digit=s.local_document(text,"weather=1" in body)
            if binary_choice:
                raise s.flm._StreamFailure("grammar-unsupported")
            deliver(digit if kind=="good" else kind)
            return dict(transport="sse",stages=dict(reused=False),firstContentMs=1,requestMs=2,placementMs=1)
        with patch.object(s.flm_probe,"endpoint",return_value=(("helper","model"),{"supports_grammar":grammar,"chat_template":"test-template"})), \
             patch.object(s.flm,"stream_draft",side_effect=reply):
            return s.templates(SimpleNamespace())

    def test_no_constant_no_leakage(self):
        for kind in ("2","2 plus private explanation","<think>private</think>1"):
            report=self.simulate(kind)
            self.assertIsNone(report["selected"])
            self.assertFalse(report["eligible"])
            self.assertNotIn("private",json.dumps(report))
            self.assertTrue(campaign.safe_metrics(report))
            for arm in report["arms"].values():
                self.assertEqual(arm["correct"],10 if kind=="2" else 0)

    def test_advertised_grammar_only(self):
        self.assertNotIn("grammar",self.simulate("good")["arms"])
        report=self.simulate("good",True)
        self.assertIn(report["selected"],s.VARIANTS)
        self.assertEqual(report["arms"]["grammar"]["valid"],0)
        self.assertEqual(report["arms"]["split"]["byClass"],dict(invoice=10,weather=10))
        self.assertLess(len(json.dumps(report)),campaign.MAX_RESULT)

    def test_reader_rechecks_labels(self):
        report=self.simulate("good")
        data=dict(templates=report,npuClient="active")
        self.assertIn(reader.labels(data,True)["selected"],s.VARIANTS)
        with patch.dict(report["arms"]["compact"]["rows"][0],digit=2),self.assertRaises(ValueError):
            reader.labels(data,True)

    def test_pinned_input_and_failure(self):
        source="a"*40
        doc=dict(schema="stratotensor.fieldkit.v1",commit=source,selfTest=False,sustained=True,
                 acceleratorsOnly=True,diagnostic=False,repeats=20,architecture="gfx1151",device=0,
                 counts=dict(ok=0,skipped=3,failed=0,inconclusive=0),status="partial",exitCode=2,
                 results=[dict(kind=k,model=None,status="skipped",metrics={})
                          for k in ("npu","gpu-followup","gpu-npu")])
        raw=json.dumps(doc).encode()
        self.assertEqual(reader.summarize(raw,source)["counts"]["skipped"],3)
        with self.assertRaises(ValueError):
            reader.summarize(raw,"b"*40)
        doc.update(status="failed",exitCode=1,counts=dict(ok=0,skipped=2,failed=1,inconclusive=0))
        doc["results"][1]["status"]="failed"
        with self.assertRaises(ValueError):
            reader.summarize(json.dumps(doc).encode(),source)

    def test_template_binding_cannot_drift(self):
        target=(("helper","model"),{"chat_template":"test-template"})
        with patch.object(s.flm_probe,"endpoint",return_value=target):
            proof=self.simulate("good")
            self.assertTrue(s.binding_matches(None,proof))
            with patch.dict(target[1],chat_template="changed"):
                self.assertFalse(s.binding_matches(None,proof))
            with patch.dict(proof,templateSha256=None):
                self.assertFalse(s.binding_matches(None,proof))

    def test_trace_per_request(self):
        trace={}
        s.flm._trace_frame(trace,{"timings":dict(queue_ms=5,tokenize_ms=1,prompt_ms=24,
                          first_send_ms=35,predicted_ms=41,first_token_ms=float("nan"))})
        self.assertEqual(trace,dict(queueMs=5,tokenizeMs=1,serverPrefillMs=24,firstSendMs=35,decodeMs=41))

    def test_predicted_budget_and_reprobe(self):
        gpu=SimpleNamespace(moe=True)
        record=dict(generated=192,proposed=0,accepted=0)
        for t in (550,560,580,1720):
            xp.observe(gpu,record,3840,None,t,timing=dict(alignmentEnabled=True))
            while xp.admission(gpu,192)=="cooldown":
                xp.observe(gpu,record,3840,"cooldown")
        self.assertEqual(xp.admission(gpu,192),"late")
        for _ in range(2):
            xp.observe(gpu,record,3840,"late")
        self.assertIsNone(xp.admission(gpu,192))
        xp.observe(gpu,dict(record,accepted=1),3580,None,150,timing=dict(alignmentEnabled=True))
        self.assertEqual(gpu.parallel_cost["arrival"],[])
        self.assertTrue(campaign.safe_metrics(gpu.parallel_cost))

    def test_no_automatic_promotion_without_evidence(self):
        self.assertEqual(s.schedule_choice({},[]),"cpu")
        def arm(total,doc):
            return dict(batchMs=dict(median=total),documentMs=dict(p95=doc),firstMs=dict(p95=140),
                        rows=[dict(device=dict(serviceCpuUs=100000))])
        arms=dict(parallel=arm(2744,1827),staggered=arm(2741,2099))
        self.assertEqual(s.schedule_choice(arms,list(arms)),"parallel")
        self.assertEqual(s.schedule_choice(arms,["staggered"]),"staggered")
        self.assertFalse(s.binding_matches(None,None))


if __name__=="__main__":
    unittest.main()
