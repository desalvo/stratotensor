# SPDX-License-Identifier: EUPL-1.2
"""Offline, deterministic multilayer tests with no downloaded model or data."""
from pathlib import Path
import hashlib
import json
import os
import select
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

# Keep the coordinator and child processes on the same reduction profile.
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import moe_pretrain as model
import moe_workers as workers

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


class Distributed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        cls.tool = Path(model.__file__).with_name("moe_workers.py")

        def openssl(*args):
            subprocess.run(["openssl", *args], cwd=cls.root, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=15)

        openssl("req", "-x509", "-nodes", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                "-subj", "/CN=temporary-training-ca", "-days", "1", "-keyout", "ca.key",
                "-out", "ca.crt", "-addext", "basicConstraints=critical,CA:TRUE")
        cls.digests = []
        for i in range(4):
            name = str(i)
            role = "serverAuth" if i else "clientAuth"
            (cls.root/"usage").write_text("basicConstraints=CA:FALSE\nsubjectAltName=IP:127.0.0.1\n"
                                         "extendedKeyUsage="+role+"\n")
            openssl("req", "-new", "-nodes", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                    "-subj", "/CN=training-"+name, "-keyout", name+".key", "-out", name+".csr")
            openssl("x509", "-req", "-in", name+".csr", "-CA", "ca.crt", "-CAkey", "ca.key",
                    "-set_serial", str(i+1), "-days", "1", "-extfile", "usage", "-out", name+".crt")
            (cls.root/(name+".key")).chmod(0o600)
            der = ssl.PEM_cert_to_DER_cert((cls.root/(name+".crt")).read_text())
            cls.digests.append(hashlib.sha256(der).hexdigest())

    def identity(self, i):
        return dict(ca=str(self.root/"ca.crt"), cert=str(self.root/f"{i}.crt"), key=str(self.root/f"{i}.key"))

    def workers(self, count, *, bad_client=False):
        result, processes = [], []
        for i in range(1, count+1):
            config = self.root/f"worker-{i}.json"
            listen = dict(ip="127.0.0.1", port=0, peer_sha256=self.digests[1 if bad_client else 0])
            config.write_text(json.dumps(dict(**self.identity(i), listen=listen)))
            proc = subprocess.Popen([sys.executable, "-IB", str(self.tool), "serve", str(config)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
            self.addCleanup(self.stop, proc)
            processes.append(proc)
            self.assertTrue(select.select([proc.stdout], [], [], 20)[0], "worker startup timeout")
            line = proc.stdout.readline()
            if not line:
                self.fail(proc.stderr.read().decode())
            port = json.loads(line)["port"]
            result.append(dict(ip="127.0.0.1", port=port, peer_sha256=self.digests[i]))
        return dict(**self.identity(0), max_step_bytes=32*1024**2, workers=result), processes

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=10)

    def equal(self, a, b):
        self.assertEqual(a[0], b[0])
        for x, y in zip(a[1:], b[1:]):
            self.assertEqual(x.keys(), y.keys())
            for key in x:
                self.assertEqual(x[key].tobytes(), y[key].tobytes(), key)

    def test_three_process_training_and_two_process_resume(self):
        corpus = self.root/"corpus"
        corpus.write_bytes(bytes(range(256))*8 + b"abac "*512)
        src = self.root/"reference.npz"
        dst = self.root/"parallel.npz"
        options = ["--train", str(corpus), "--save-every", "3"]
        arch = ["--width", "32", "--layers", "2", "--experts", "8", "--context", "48", "--accumulate", "5"]

        def run(*cmd):
            output = subprocess.check_output([sys.executable, "-IB", *cmd, *options], timeout=90, env=self.env)
            return [json.loads(row) for row in output.splitlines()][1:]

        reference = run(model.__file__, src, "--steps", "12", *arch)
        parallel = []
        for size in (3, 2):
            config, processes = self.workers(size)
            path = self.root/"coordinator.json"
            path.write_text(json.dumps(config))
            rows = run(self.tool, "train", path, dst, "--steps", "6", *(arch if size == 3 else ["--resume"]))
            for p in processes:
                self.assertEqual(p.wait(timeout=10), 0)
            self.assertEqual(len(rows), 2)
            stats = rows[-1]["workers"]
            self.assertEqual([x["windows"] for x in stats], [12,12,6] if size == 3 else [18,12])
            self.assertTrue(all(x["sentBytes"] > 0 and x["receivedBytes"] > 0 for x in stats))
            parallel.extend(rows)
        self.equal(model.load(src), model.load(dst))
        proof = json.loads(subprocess.check_output([sys.executable, "-IB", self.tool, "compare", src, dst,
                           "--evaluate", self.tool.parents[1]/"docs/architecture.md"], timeout=30, env=self.env))
        self.assertEqual(proof["step"], 12)
        self.assertEqual(proof["equalTensors"], 135)
        with self.assertRaises(ValueError):
            workers.compare(src, dst, [corpus])
        with self.assertRaises(ValueError):
            workers.compare(src, src, [corpus])
        changed = model.load(dst)
        changed[2]["head"][0,0] += 1.
        model.save(changed, dst)
        with self.assertRaisesRegex(ValueError, "first moment mismatch"):
            workers.compare(src, dst, [self.tool.parents[1]/"docs/architecture.md"])
        self.assertEqual(len(reference), len(parallel))
        for a,b in zip(reference, parallel):
            for key in ("step", "loss", "balance", "validation", "routes"):
                self.assertEqual(a[key], b[key])
        print("MoE CPU parity", json.dumps(dict(step=parallel[-1]["step"], validation=parallel[-1]["validation"],
              windows=60, workers=[parallel[1]["workers"],parallel[3]["workers"]]), allow_nan=False))

    def test_lost_worker_preserves_checkpoint_and_optimizer(self):
        config, processes = self.workers(3)
        state = model.fresh(CFG, "test", .002, accumulate=5)
        checkpoint = self.root/"interrupted.npz"
        with workers.Pool(config) as group:
            group.start(CFG, 5, 2)
            model.step(state, DATA, pool=group)
            model.save(state, checkpoint)
            processes[-1].kill()
            processes[-1].wait(timeout=10)
            with self.assertRaises((EOFError, OSError)):
                model.step(state, DATA, pool=group)
            self.equal(state, model.load(checkpoint))
            with self.assertRaises(ValueError):
                model.step(state, DATA, pool=group)
        resumed = model.load(checkpoint)
        model.step(resumed, DATA)
        baseline = model.fresh(CFG, "test", .002, accumulate=5)
        model.step(baseline, DATA)
        model.step(baseline, DATA)
        self.equal(resumed, baseline)

    def test_mutual_identity_checks(self):
        for bad_client in (True, False):
            cfg, _ = self.workers(2, bad_client=bad_client)
            if not bad_client:
                cfg["workers"][0]["peer_sha256"] = self.digests[3]
            with workers.Pool(cfg) as group:
                with self.assertRaises((ValueError, EOFError, OSError)):
                    group.start(CFG, 3, 1)
                self.assertEqual(group.channels, [])

    def test_worker_revision_and_protocol_mismatch(self):
        class Input:
            def read(self, length, deadline, *, allow_end=False):
                return self.payload.pop(0)
            def send(self, raw, deadline):
                self.reply = raw
        channel = Input()
        channel.payload = [bytes(32)]
        with self.assertRaisesRegex(ValueError, "mismatch"):
            workers.process(channel)
        self.assertFalse(hasattr(channel, "reply"))
        channel.payload = [workers.revision(), workers.CONFIG.pack(*(CFG[k] for k in workers.FIELDS)),
                           workers.REQUEST.pack(256,0)]
        with self.assertRaisesRegex(ValueError, "sequence"):
            workers.process(channel)
        self.assertEqual(channel.reply, workers.revision())

    def test_bounds_and_peer_reuse(self):
        peer = dict(ip="127.0.0.1", port=12345, peer_sha256=self.digests[1])
        for changes in (dict(ip="0.0.0.0"), dict(ip="example.org"), dict(port=True), dict(port=0),
                        dict(ip="224.0.0.1"), dict(peer_sha256="bad")):
            with self.assertRaises(ValueError):
                workers.endpoint({**peer, **changes})
        for other in (peer, {**peer, "port":12346}, {**peer, "peer_sha256":self.digests[2]}):
            with self.assertRaises(ValueError):
                workers.Pool(dict(**self.identity(0), max_step_bytes=32*1024**2, workers=[peer, other]))
        for changes in (dict(layers=9), dict(context=513), dict(experts=33), dict(width=4096)):
            with self.assertRaises(ValueError):
                workers.bounded({**CFG, **changes})

    def test_transfer_bound_checked_before_connect(self):
        nodes = [dict(ip="127.0.0.1", port=12345+i, peer_sha256=self.digests[i]) for i in (1, 2)]
        cfg = dict(**self.identity(0), max_step_bytes=1, workers=nodes)
        with workers.Pool(cfg) as group:
            with self.assertRaisesRegex(ValueError, "above max_step_bytes"):
                group.start(CFG, 2, 1)
            self.assertFalse(group.channels)
            group.budget = 16*1024**2
            with self.assertRaises(ValueError):
                group.start(CFG, 1, 10)
            with self.assertRaises(ValueError):
                group.start(CFG, 2, 100001)

    def test_document_training_and_held_out_parity(self):
        docs = self.tool.parents[1]/"docs"
        train = (docs/"accounts.md").read_bytes()+(docs/"recovery.md").read_bytes()
        data = np.frombuffer(train,dtype=np.uint8)
        cfg = dict(width=64,context=96,layers=2,experts=8,top_k=2,seed=42)
        def new():
            return model.fresh(cfg, hashlib.sha256(train).hexdigest(), .003, accumulate=4)
        serial, parallel = new(), new()
        peers, processes = self.workers(3)
        steps = 24
        before = time.monotonic()
        for _ in range(steps):
            model.step(serial, data)
        single = time.monotonic() - before
        with workers.Pool(peers) as group:
            group.start(cfg, 4, steps)
            before = time.monotonic()
            for _ in range(steps):
                model.step(parallel, data, pool=group)
            elapsed = time.monotonic() - before
            transfer = sum(s["sentBytes"] + s["receivedBytes"] for s in group.stats())
            self.assertLessEqual(transfer, steps*group.ceiling+len(processes)*(64+workers.CONFIG.size))
        for p in processes:
            self.assertEqual(p.wait(timeout=10), 0)
        self.equal(serial, parallel)
        sources = [docs/"it/README.md", docs/"architecture.md"]
        scores = model.evaluate_documents(parallel,sources)
        self.assertEqual(scores,model.evaluate_documents(serial,sources))
        print("MoE held-out parity", json.dumps(dict(parameters=sum(t.size for t in serial[1].values()),
              steps=steps, trainingBytes=steps*96*4, validationBytes=scores["targetBytes"],
              bitsPerByte=scores["bitsPerByte"], serialSeconds=single, distributedSeconds=elapsed,
              transferBytes=transfer, upperBoundPerStep=group.ceiling), allow_nan=False))

    def test_invalid_receipts_rejected_before_update(self):
        class Peer:
            requests = 0
            def send(self, raw, deadline):
                pass

            def read(self, n, deadline):
                chunk = self.data.pop(0)
                self.assert_size(chunk, n)
                return chunk

        peer = Peer()
        peer.assert_size = lambda chunk,n: self.assertEqual(len(chunk), n)
        routes = np.array([[12,12,12,0,0]]*2, dtype=">u4")
        shapes = workers.bounded(CFG)
        count = sum(np.prod(shapes[k]) for k in workers.gradient_keys(routes))
        header = workers.RESULT.pack(256, 1., .01)
        for payload in ([workers.RESULT.pack(257, 1., .01)], [workers.RESULT.pack(256, np.inf, .01)],
                        [header, bytes(40)], [header, routes.tobytes(), np.full(count, np.nan, "<f4").tobytes()]):
            peer.data = payload
            with self.assertRaises(ValueError):
                workers.exchange(peer, CFG, shapes, 256, None, bytes(13), 1)
        self.assertEqual(peer.requests, 0)


if __name__=="__main__":
    unittest.main()
