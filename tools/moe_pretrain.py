# SPDX-License-Identifier: EUPL-1.2
"""Offline causal byte Transformer. Optional operator-installed NumPy, CPU only."""
import argparse
import hashlib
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


def forward(w, config, ids, targets=None, grad=None, balance=.01):
    """Pre-norm residual blocks. Group token rows by expert, retaining selected rows only."""
    n, d = len(ids), config["width"]
    x = w["token"][ids]+w["position"][:n]
    counts, tape, aux = [], [], 0.
    mask = np.triu_indices(n,1)
    for layer in range(config["layers"]):
        p = f"{layer}."
        a, ia = norm(x)
        q,k,v = (a @ w[p+t] for t in "qkv")
        scores = q @ k.T / d**.5
        scores[mask] = -np.inf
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


def fresh(config, digest, lr, weights=None):
    if not np.isfinite(lr) or not 0 < lr <= .1:
        raise ValueError("invalid learning rate")
    w = initialize(config) if weights is None else weights
    meta = dict(format="strato-moe-byte-v1",config=config,step=0,sha256=digest,lr=lr,
                routes=[[0]*config["experts"] for _ in range(config["layers"])])
    return meta,w,{k:np.zeros_like(v) for k,v in w.items()},{k:np.zeros_like(v) for k,v in w.items()}


def step(state, train):
    meta,w,m,v = state
    cfg,t = meta["config"],meta["step"]+1
    n = cfg["context"]
    i = np.random.default_rng([cfg["seed"],t]).integers(len(train)-n)
    g = {}
    loss,aux,routes = forward(w,cfg,train[i:i+n],train[i+1:i+n+1],g)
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


def load(path):
    with np.load(path,allow_pickle=False) as data:
        meta = json.loads(data["metadata"].item())
        cfg = meta["config"]
        shapes = layout(**cfg)
        routes = np.asarray(meta["routes"])
        if (meta["format"] != "strato-moe-byte-v1" or type(meta["step"]) is not int or meta["step"] < 0
                or not 0 < meta["lr"] <= .1 or routes.shape != (cfg["layers"],cfg["experts"])
                or routes.dtype.kind != "i" or np.any(routes<0)
                or np.any(routes>meta["step"]*cfg["context"])
                or np.any(routes.sum(axis=1)!=meta["step"]*cfg["context"]*cfg["top_k"])):
            raise ValueError("invalid checkpoint")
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


def generate(state, prompt, tokens):
    cfg = state[0]["config"]
    ids = list(prompt.encode())
    if not ids or not 1 <= tokens <= 4096:
        raise ValueError("empty prompt or invalid token count")
    for _ in range(tokens):
        seq = ids[-cfg["context"]:]
        ids.append(int(forward(state[1],cfg,seq)[-1].argmax()))
    return bytes(ids[-tokens:]).decode(errors="replace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint",type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--train",type=Path,help="raw byte corpus, final fifth held out")
    actions.add_argument("--prompt")
    parser.add_argument("--tokens",type=int,default=64)
    parser.add_argument("--steps",type=int,default=100)
    parser.add_argument("--lr",type=float)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--resume",action="store_true")
    source.add_argument("--base",type=Path)
    defaults = dict(width=64,context=128,layers=2,experts=8,top_k=2,seed=42)
    for key in defaults:
        parser.add_argument("--"+key.replace("_","-"),type=int)
    args = parser.parse_args()
    path = args.checkpoint
    if args.prompt is not None:
        print(generate(load(path),args.prompt,args.tokens))
        return
    if args.steps < 1 or (path.exists() and not args.resume) or path.resolve()==args.train.resolve():
        parser.error("use positive steps and a fresh output, or resume its original corpus")
    if (args.resume or args.base) and any(getattr(args,k) is not None for k in defaults):
        parser.error("architecture and seed are inherited")
    if args.resume and args.lr is not None:
        parser.error("resume preserves learning rate")
    with args.train.open("rb") as f:
        digest = hashlib.file_digest(f,"sha256").hexdigest()
    data = np.memmap(args.train,mode="r",dtype=np.uint8)
    split = len(data)*4//5
    if args.resume or args.base:
        state = load(args.base or path)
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
        state = fresh(cfg,digest,.003 if args.lr is None else args.lr,state[1] if args.base else None)
    print(json.dumps(dict(config=cfg,parameters=sum(a.size for a in state[1].values()),sha256=digest)))
    for i in range(args.steps):
        loss,aux = step(state,data[:split])
        if i+1==args.steps or state[0]["step"]%100==0:
            valid = forward(state[1],cfg,data[split:split+n],data[split+1:split+n+1])[0]
            print(json.dumps(dict(step=state[0]["step"],loss=loss,balance=aux,validation=valid,
                                  routes=state[0]["routes"]),allow_nan=False),flush=True)
            save(state,path)


if __name__=="__main__":
    main()
