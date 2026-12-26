# SPDX-License-Identifier: EUPL-1.2
"""Offline causal byte Transformer. Optional operator-installed NumPy, CPU only."""
import argparse
import hashlib
import math
import time
import json
import os
from pathlib import Path
import tempfile

import numpy as np


def softmax(x):
    p = np.exp(x - x.max(axis=-1, keepdims=True))
    return p / p.sum(axis=-1, keepdims=True)


def norm(x):
    inv = (1e-5 + (x*x).mean(axis=-1, keepdims=True))**-.5
    return x*inv, inv


def dn(y, inv, dy):
    return inv*(dy - y*(dy*y).mean(axis=-1, keepdims=True))


def layout(width, context, layers, experts, top_k, seed):
    if (any(type(i) is not int for i in (width, context, layers, experts, top_k, seed))
            or not (4 <= width <= 4096 and 4 <= context <= 4096 and 1 <= layers <= 128
                    and 2 <= top_k < experts <= 256 and 0 <= seed < 2**31)):
        raise ValueError("invalid architecture or seed")
    d = width
    shapes = dict(token=(256,d), position=(context,d), head=(d,256))
    for layer in range(layers):
        pre = f"{layer}."
        for key in ("q","k","v","o"):
            shapes[pre+key] = (d,d)
        shapes[pre+"router"] = (d,experts)
        for e in range(experts):
            shapes[pre+str(e)+".up"] = (d,2*d)
            shapes[pre+str(e)+".down"] = (2*d,d)
    return shapes


def initialize(config, dtype=np.float32):
    rng = np.random.default_rng(config["seed"])
    return {k:rng.standard_normal(shape,dtype=dtype)/float(shape[-2] if k not in ("position","token")
            else shape[1])**.5 for k,shape in layout(**config).items()}


def forward(w, config, ids, targets=None, grad=None, balance=.01, *, kv=None, offset=0):
    """Pre-norm residual blocks. Group token rows by expert, retaining selected rows only."""
    n, d = len(ids), config["width"]
    if (offset < 0 or n < 1 or offset+n > config["context"] or offset and kv is None or
            kv is not None and (targets is not None or grad is not None)):
        raise ValueError("invalid inference cache range")
    x = w["token"][ids]+w["position"][offset:offset+n]
    counts, tape, aux = [], [], 0.
    mask = np.triu_indices(n,1)
    for layer in range(config["layers"]):
        p = f"{layer}."
        a, ia = norm(x)
        q,k,v = (a @ w[p+t] for t in "qkv")
        if kv is not None:
            keys,values = kv[layer]
            keys[offset:offset+n],values[offset:offset+n] = k,v
            k,v = keys[:offset+n],values[:offset+n]
        scores = q @ k.T / d**.5
        scores[mask[0],offset+mask[1]] = -np.inf
        att = softmax(scores)
        ctx = att @ v
        y = x + ctx @ w[p+"o"]
        b, ib = norm(y)
        logits = b @ w[p+"router"]
        selected = np.argsort(-logits,axis=1,kind="stable")[:,:config["top_k"]]
        gates = softmax(np.take_along_axis(logits,selected,axis=1))
        count = np.bincount(selected.ravel(),minlength=config["experts"])
        counts.append(count)
        # Dispatch fractions are piecewise constant. The auxiliary gradient
        # flows through the probability of every expert, including idle ones.
        probs = softmax(logits)
        load = (balance*len(count)/selected.size*count).astype(x.dtype)
        aux += float(probs.mean(axis=0) @ load)
        mix = np.zeros_like(y)
        cache = []
        for e in np.flatnonzero(count):
            rows, rank = np.where(selected == e)
            key = p+str(e)+"."
            h = np.maximum(0,b[rows] @ w[key+"up"])
            out = h @ w[key+"down"]
            gate = gates[rows,rank,None]
            mix[rows] += gate*out
            if grad is not None:
                cache.append((e,rows,key,h,out,gate))
        if grad is not None:
            tape.append((p,a,ia,q,k,v,att,ctx,b,ib,mix,probs,load,cache))
        x = y+mix
    final, inv = norm(x)
    logits = final @ w["head"]
    if targets is None:
        return logits
    logits -= logits.max(axis=1,keepdims=True)
    loss = float((np.log(np.exp(logits).sum(axis=1))-logits[np.arange(n),targets]).mean())
    if grad is None:
        return loss,aux,np.array(counts)
    delta = softmax(logits)
    delta[np.arange(n),targets] -= 1
    delta /= n
    grad["head"] = final.T @ delta
    dx = dn(final,inv,delta @ w["head"].T)
    for p,a,ia,q,k,v,att,ctx,b,ib,mix,probs,load,cache in reversed(tape):
        ds = probs*(load-(probs @ load)[:,None])/n
        db = np.zeros_like(b)
        for e,rows,key,h,out,gate in cache:
            do = gate*dx[rows]
            ds[rows,e] += (do*(out-mix[rows])).sum(axis=1)
            grad[key+"down"] = h.T @ do
            dh = (do @ w[key+"down"].T)*(h>0)
            grad[key+"up"] = b[rows].T @ dh
            db[rows] += dh @ w[key+"up"].T
        grad[p+"router"] = b.T @ ds
        dy = dx + dn(b,ib,db+ds @ w[p+"router"].T)
        grad[p+"o"] = ctx.T @ dy
        dc = dy @ w[p+"o"].T
        da = dc @ v.T
        ds = att*(da-(da*att).sum(axis=1,keepdims=True))/d**.5
        dx = np.zeros_like(a)
        for t,g in zip("qkv",(ds @ k,ds.T @ q,att.T @ dc)):
            grad[p+t] = a.T @ g
            dx += g @ w[p+t].T
        dx = dy + dn(a,ia,dx)
    grad["position"] = np.zeros_like(w["position"])
    grad["position"][:n] = dx
    grad["token"] = np.zeros_like(w["token"])
    np.add.at(grad["token"],ids,dx)
    return loss,aux,np.array(counts)


def fresh(config, digest, lr, weights=None, *, accumulate=1, ancestors=()):
    if type(accumulate) is not int or not 1 <= accumulate <= 256:
        raise ValueError("invalid accumulation factor")
    if not np.isfinite(lr) or not 0 < lr <= .1:
        raise ValueError("invalid learning rate")
    w = initialize(config) if weights is None else weights
    meta = dict(format="strato-moe-byte-v2",config=config,step=0,sha256=digest,lr=lr,
                accumulate=accumulate, ancestors=sorted(set(ancestors)),
                routes=[[0]*config["experts"] for _ in range(config["layers"])])
    return meta,w,{k:np.zeros_like(v) for k,v in w.items()},{k:np.zeros_like(v) for k,v in w.items()}


def local_gradients(w, cfg, windows):
    for window in windows:
        gradient = {}
        loss, penalty, counts = forward(w, cfg, window[:-1], window[1:], gradient)
        yield loss, penalty, counts, gradient


def step(state, train, *, pool=None):
    meta,w,m,v = state
    cfg,t = meta["config"],meta["step"]+1
    n = cfg["context"]
    rng = np.random.default_rng([cfg["seed"],t])
    batch = meta.get("accumulate",1)
    g = {}
    loss = aux = 0.
    routes = np.zeros((cfg["layers"],cfg["experts"]),dtype=np.int64)
    windows = []
    for _ in range(batch):
        i = rng.integers(len(train)-n)
        windows.append(train[i:i+n+1])
    results = (local_gradients(w, cfg, windows) if pool is None
               else pool.gradients(cfg, w, t, windows))
    for ce, penalty, counts, gradient in results:
        loss += ce/batch
        aux += penalty/batch
        routes += counts
        for key,value in gradient.items():
            if key in g:
                g[key] += value
            else:
                g[key] = value if pool is None else value.copy()
    # Inactive experts have zero gradient for the corresponding windows.
    # Average before a single global clip and a single Adam update.
    if batch > 1:
        for value in g.values():
            value /= batch
    size = sum(float(np.vdot(x,x)) for x in g.values())**.5
    if not np.isfinite(loss+aux+size):
        raise ValueError("nonfinite training step")
    rate = meta["lr"]*(1-.999**t)**.5/(1-.9**t)
    for k in w:
        delta = g.get(k,0.)/max(1.,size)
        m[k] *= .9
        m[k] += .1*delta
        v[k] *= .999
        v[k] += .001*delta*delta
        w[k] -= rate*m[k]/(np.sqrt(v[k])+1e-8)
    meta.update(step=t,routes=(np.asarray(meta["routes"])+routes).tolist())
    return loss,aux


def save(state, path):
    meta,*blocks = state
    arrays = {p+k:v for p,b in zip("wmv",blocks) for k,v in b.items()}
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        name = Path(tmp.name)
        try:
            np.savez(tmp,metadata=json.dumps(meta,allow_nan=False),**arrays)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(name,path)
        finally:
            name.unlink(missing_ok=True)


def metadata(data):
    meta = json.loads(data["metadata"].item())
    cfg = meta["config"]
    shapes = layout(**cfg)
    routes = np.asarray(meta["routes"])
    version = meta["format"]
    batch = meta.get("accumulate",1)
    if (version not in ("strato-moe-byte-v1","strato-moe-byte-v2") or
            version=="strato-moe-byte-v1" and ("accumulate" in meta or "ancestors" in meta) or
            version=="strato-moe-byte-v2" and ("accumulate" not in meta or "ancestors" not in meta) or
            type(batch) is not int or not 1 <= batch <= 256 or
            not isinstance(meta.get("ancestors",[]),list) or
            any(not isinstance(x,str) for x in meta.get("ancestors",[])) or
            type(meta["step"]) is not int or meta["step"] < 0
            or not 0 < meta["lr"] <= .1 or routes.shape != (cfg["layers"],cfg["experts"])
            or routes.dtype.kind != "i" or np.any(routes<0)
            or np.any(routes>meta["step"]*batch*cfg["context"])
            or np.any(routes.sum(axis=1)!=meta["step"]*batch*cfg["context"]*cfg["top_k"])):
        raise ValueError("invalid checkpoint")
    return meta, shapes


def load(path, *, validate=None):
    with np.load(path,allow_pickle=False) as data:
        meta, shapes = metadata(data)
        if validate is not None:
            validate(meta)
        blocks = []
        for p in "wmv":
            block = {}
            for k,shape in shapes.items():
                a = data[p+k]
                if (a.shape != shape or a.dtype != np.float32 or not np.isfinite(a).all()
                        or p=="v" and (a<0).any()):
                    raise ValueError("invalid tensor")
                block[k] = a
            blocks.append(block)
        return meta,*blocks


class InferenceWeights:
    """Load shared tensors once and expert pairs only after real router decisions."""
    def __init__(self, data, shapes, cfg, slots):
        self.data, self.shapes = data, shapes
        # A ceiling, never a preallocation. A pair has two 2*d*d float matrices.
        pair_bytes = 16*cfg["width"]**2
        auto = max(1, (256 << 20)//(pair_bytes*cfg["layers"]))
        self.slots = min(cfg["experts"], auto) if slots is None else slots
        if type(self.slots) is not int or not 1 <= self.slots <= cfg["experts"]:
            raise ValueError("invalid expert cache size")
        self.resident = [{} for _ in range(cfg["layers"])]
        self.hits = self.misses = self.clock = self.shared_bytes = self.expert_bytes = 0
        self.frequency = np.zeros((cfg["layers"],cfg["experts"]),dtype=np.int32)
        self.shared = {}
        for k in shapes:
            if k.count(".") != 2:
                self.shared[k] = self.read(k)
                self.shared_bytes += self.shared[k].nbytes

    def read(self, key):
        a = self.data["w"+key]
        if a.shape != self.shapes[key] or a.dtype != np.float32 or not np.isfinite(a).all():
            raise ValueError("invalid inference tensor")
        a.flags.writeable = False
        return a

    def __getitem__(self, key):
        if key in self.shared:
            return self.shared[key]
        layer, expert, projection = key.split(".")
        i, e = int(layer), int(expert)
        cache = self.resident[i]
        # Count one dispatch per up/down pair. Only actual selection changes priority.
        if projection == "up":
            self.clock += 1
            if self.clock % (16*len(self.resident)) == 0:
                self.frequency //= 2
            self.frequency[i,e] += 1
            if e in cache:
                self.hits += 1
        if e not in cache:
            self.misses += 1
            if len(cache) >= self.slots:
                evict = min(cache, key=lambda a: (self.frequency[i,a],cache[a][0]))
                del cache[evict]
            pair = {k:self.read(f"{i}.{e}.{k}") for k in ("up","down")}
            self.expert_bytes += sum(a.nbytes for a in pair.values())
            cache[e] = (self.clock,pair)
        pair = cache[e][1]
        cache[e] = (self.clock,pair)
        return pair[projection]

    def stats(self):
        return dict(sharedBytes=self.shared_bytes, expertBytesRead=self.expert_bytes,
                    residentExperts=sum(map(len,self.resident)), slotsPerLayer=self.slots,
                    expertMisses=self.misses, expertHits=self.hits,
                    allWeightsBytes=sum(4*math.prod(shape) for shape in self.shapes.values()))


def generate_checkpoint(path, prompt, tokens, *, cached=True, slots=None):
    with np.load(path,allow_pickle=False) as data:
        meta, shapes = metadata(data)
        weights = InferenceWeights(data, shapes, meta["config"], slots)
        text = generate((meta,weights),prompt,tokens,cached=cached)
        return text, weights.stats()


class Decoder:
    """One private KV cache per generation. Reset when absolute positions shift."""
    def __init__(self,state):
        self.cfg,self.w = state[0]["config"],state[1]
        cfg = self.cfg
        self.kv = np.empty((cfg["layers"],2,cfg["context"],cfg["width"]),dtype=self.w["token"].dtype)
        self.length = 0

    def append(self, ids):
        if not len(ids) or self.length+len(ids)>self.cfg["context"]:
            raise ValueError("decoder context exceeded")
        logits = forward(self.w,self.cfg,ids,kv=self.kv,offset=self.length)
        self.length += len(ids)
        return logits


def generate(state, prompt, tokens, *, cached=True):
    cfg = state[0]["config"]
    ids = list(prompt.encode())
    if not ids or not 1 <= tokens <= 4096:
        raise ValueError("empty prompt or invalid token count")
    decoder = Decoder(state) if cached and len(ids)<cfg["context"] else None
    for _ in range(tokens):
        if decoder is not None and decoder.length<cfg["context"]:
            logits = decoder.append(ids[decoder.length:])
        else:
            # Learned absolute positions invalidate all cached keys after a slide.
            decoder = None
            logits = forward(state[1],cfg,ids[-cfg["context"]:])
        ids.append(int(logits[-1].argmax()))
    return bytes(ids[-tokens:]).decode(errors="replace")


def fingerprint(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def evaluate(state, data):
    """Score each next byte once. Reset the context at every window."""
    if len(data)<2:
        raise ValueError("evaluation needs at least two bytes")
    cfg = state[0]["config"]
    n = cfg["context"]
    count = len(data)-1
    total = 0.
    routes = np.zeros((cfg["layers"],cfg["experts"]),dtype=np.int64)
    for start in range(0,count,n):
        end = min(start+n,count)
        loss,_,used = forward(state[1],cfg,data[start:end],data[start+1:end+1])
        total += loss*(end-start)
        routes += used
    loss = total/count
    if not math.isfinite(loss):
        raise ValueError("nonfinite evaluation")
    return dict(targetBytes=count, windows=(count+n-1)//n, crossEntropy=loss,
                bitsPerByte=loss/math.log(2), bytePerplexity=math.exp(loss),
                routes=routes.tolist(), unusedExperts=(routes==0).sum(axis=1).tolist())


def evaluate_documents(state, paths):
    forbidden = set(state[0].get("ancestors",[])) | {state[0]["sha256"]}
    reports = []
    for path in paths:
        digest = fingerprint(path)
        if digest in forbidden:
            raise ValueError("evaluation duplicates training or another evaluation document")
        forbidden.add(digest)
        report = evaluate(state,np.memmap(path,mode="r",dtype=np.uint8))
        reports.append(dict(sha256=digest, **report))
    if not reports:
        raise ValueError("missing evaluation documents")
    count = sum(r["targetBytes"] for r in reports)
    mean = sum(r["crossEntropy"]*r["targetBytes"] for r in reports)/count
    return dict(step=state[0]["step"], documents=reports, targetBytes=count,
                crossEntropy=mean, bitsPerByte=mean/math.log(2), bytePerplexity=math.exp(mean))


def main(argv=None, *, pool=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint",type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--train",type=Path,help="raw byte corpus, final fifth held out")
    actions.add_argument("--prompt")
    actions.add_argument("--evaluate",nargs="+",type=Path,metavar="DOCUMENT",
                         help="evaluate complete documents independently without changing the model")
    parser.add_argument("--accumulate",type=int,help="windows per Adam step, 1 to 256")
    parser.add_argument("--no-cache",action="store_true",help="recompute the full prefix during generation")
    parser.add_argument("--expert-cache",type=int,help="resident expert pairs per layer for inference")
    parser.add_argument("--io-stats",action="store_true",help="report logical weight reads on stderr")
    parser.add_argument("--tokens",type=int,default=64)
    parser.add_argument("--steps",type=int,default=100)
    parser.add_argument("--lr",type=float)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--resume",action="store_true")
    source.add_argument("--base",type=Path)
    defaults = dict(width=64,context=128,layers=2,experts=8,top_k=2,seed=42)
    for key in defaults:
        parser.add_argument("--"+key.replace("_","-"),type=int)
    parser.add_argument("--save-every", type=int, help="steps per checkpoint (default 100)")
    args = parser.parse_args(argv)
    if (pool is not None or args.save_every is not None) and args.train is None:
        parser.error("workers and checkpoint intervals require --train")
    if args.save_every is not None and args.save_every < 1:
        parser.error("--save-every must be positive")
    path = args.checkpoint
    if (args.io_stats or args.expert_cache is not None) and args.prompt is None:
        parser.error("expert cache options require --prompt")
    if args.no_cache and args.prompt is None:
        parser.error("--no-cache requires --prompt")
    if args.train is None and (args.base or args.resume or args.accumulate is not None or
            args.lr is not None or any(getattr(args,k) is not None for k in defaults)):
        parser.error("training options require --train")
    if args.evaluate:
        try:
            result = evaluate_documents(load(path),args.evaluate)
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(dict(checkpoint=fingerprint(path),**result),allow_nan=False))
        return
    if args.prompt is not None:
        import sys
        text, stats = generate_checkpoint(path,args.prompt,args.tokens,cached=not args.no_cache,slots=args.expert_cache)
        if args.io_stats:
            print(json.dumps(stats),file=sys.stderr)
        print(text)
        return
    if args.steps < 1 or (path.exists() and not args.resume) or path.resolve()==args.train.resolve():
        parser.error("use positive steps and a fresh output, or resume its original corpus")
    if (args.resume or args.base) and any(getattr(args,k) is not None for k in defaults):
        parser.error("architecture and seed are inherited")
    if args.resume and (args.lr is not None or args.accumulate is not None):
        parser.error("resume preserves learning rate and accumulation")
    if args.accumulate is not None and not 1 <= args.accumulate <= 256:
        parser.error("--accumulate must be 1..256")
    digest = fingerprint(args.train)
    data = np.memmap(args.train,mode="r",dtype=np.uint8)
    split = len(data)*4//5
    if args.resume or args.base:
        def validate(meta):
            batch = meta.get("accumulate", 1) if args.resume else args.accumulate or 1
            pool.check(meta["config"], batch, args.steps)

        state = load(args.base or path, validate=validate if pool is not None else None)
        cfg = state[0]["config"]
        if args.resume and state[0]["sha256"] != digest:
            parser.error("corpus mismatch")
    else:
        cfg = {k:v if getattr(args,k) is None else getattr(args,k) for k,v in defaults.items()}
    layout(**cfg)
    n = cfg["context"]
    if min(split,len(data)-split)<=n:
        parser.error("both partitions need at least context + 1 bytes")
    if not args.resume:
        parent = [*state[0].get("ancestors",[]),state[0]["sha256"]] if args.base else []
        if pool is not None:
            pool.check(cfg, args.accumulate or 1, args.steps)
        state = fresh(cfg,digest,.003 if args.lr is None else args.lr,state[1] if args.base else None,
                      accumulate=args.accumulate or 1, ancestors=parent)
    batch = state[0].get("accumulate",1)
    if pool is not None:
        pool.start(cfg, batch, args.steps)
    print(json.dumps(dict(config=cfg,parameters=sum(a.size for a in state[1].values()),sha256=digest,
                          windowsPerStep=batch,bytesPerStep=batch*n)))
    started = time.monotonic()
    for i in range(args.steps):
        loss,aux = step(state,data[:split],pool=pool)
        if i+1==args.steps or state[0]["step"]%(args.save_every or 100)==0:
            valid = forward(state[1],cfg,data[split:split+n],data[split+1:split+n+1])[0]
            report = dict(step=state[0]["step"], loss=loss, balance=aux, validation=valid,
                          routes=state[0]["routes"], bytesPerSecond=(i+1)*batch*n/max(time.monotonic()-started,1e-9))
            if pool is not None:
                report["workers"] = pool.stats()
                report["maxTransferBytesPerStep"] = pool.ceiling
            line = json.dumps(report, allow_nan=False)
            save(state,path)
            print(line, flush=True)


if __name__=="__main__":
    main()
