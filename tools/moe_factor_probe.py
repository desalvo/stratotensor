# SPDX-License-Identifier: EUPL-1.2
"""Offline diagnostic for reference CPU MoE checkpoints. Never modifies the model."""
import argparse
import json
import statistics
import time
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import moe_pretrain as model


class Projection:
    """Apply two small maps without expanding the original matrix."""
    __array_priority__ = 1000

    def __init__(self, left, right):
        self.left = np.ascontiguousarray(left)
        self.right = np.ascontiguousarray(right)
        self.nbytes = self.left.nbytes + self.right.nbytes

    def __rmatmul__(self, x):
        return (x @ self.left) @ self.right


class Observe:
    __array_priority__ = 1000

    def __init__(self, w):
        self.w = w
        self.gram = np.zeros((w.shape[1],)*2, dtype=np.float64)
        self.rows = 0

    def __rmatmul__(self, x):
        y = x @ self.w
        z = y.astype(np.float64)
        self.gram += z.T @ z
        self.rows += len(x)
        return y


def factor(w, rank, observation=None):
    if not 1 <= rank <= min(w.shape):
        raise ValueError("invalid projection rank")
    if observation is None:
        _, _, vt = np.linalg.svd(w, full_matrices=False)
        basis = vt[:rank].T
    else:
        if observation.rows < rank or not np.trace(observation.gram):
            return w
        _, vectors = np.linalg.eigh(observation.gram)
        basis = vectors[:, -rank:].astype(w.dtype)
    return Projection(w @ basis, basis.T)


def adaptive(observation, energy):
    """Choose the smallest useful local rank from calibration alone."""
    if not 0 < energy <= 1:
        raise ValueError("invalid retained energy")
    w = observation.w
    if observation.rows < min(w.shape) or not np.trace(observation.gram):
        return w
    values, vectors = np.linalg.eigh(observation.gram)
    cumulative = np.cumsum(np.maximum(0.,values[::-1]))
    rank = 1+int(np.searchsorted(cumulative,cumulative[-1]*energy))
    if rank*sum(w.shape) >= w.size:
        return w
    basis = vectors[:, -rank:].astype(w.dtype)
    return Projection(w @ basis, basis.T)


def score(meta, weights, data):
    n = meta["config"]["context"]
    loss, predictions = 0., []
    for start in range(0,len(data)-1,n):
        end = min(start+n,len(data)-1)
        logits = model.forward(weights,meta["config"],data[start:end])
        labels = data[start+1:start+n+1]
        predictions.append(logits.argmax(axis=1))
        z = logits.astype(np.float64)
        z -= z.max(axis=1,keepdims=True)
        loss += (np.log(np.exp(z).sum(axis=1))-z[np.arange(len(z)),labels]).sum()
    return float(loss/(len(data)-1)/np.log(2)), np.concatenate(predictions)


def latency(meta, dense, candidate, data):
    """Same teacher-forced byte path for each variant, private KV for every pass."""
    ids = data[:meta["config"]["context"]]
    samples = [[],[]]
    for i in range(8):
        for j in (i%2,1-i%2):
            decoder = model.Decoder((meta,(dense,candidate)[j]))
            start = time.perf_counter_ns()
            for pos in range(len(ids)):
                decoder.append(ids[pos:pos+1])
            elapsed = time.perf_counter_ns()-start
            if i:
                samples[j].append(elapsed/len(ids)/1000)
    return dict(steps=len(ids), denseUs=statistics.median(samples[0]),
                factorUs=statistics.median(samples[1]))


def probe(state, calibration, evaluation, ranks, *, benchmark=False, energy=None):
    meta, weights = state[:2]
    if min(len(calibration),len(evaluation)) < 2:
        raise ValueError("missing text")
    if np.array_equal(calibration,evaluation):
        raise ValueError("evaluation duplicates calibration")
    experts = {k:Observe(w) for k,w in weights.items() if k.endswith((".up",".down"))}
    score(meta, {**weights, **experts}, calibration)
    baseline, ref = score(meta,weights,evaluation)
    size = sum(w.nbytes for w in weights.values())
    expert_size = sum(ob.w.nbytes for ob in experts.values())
    results = []
    def record(method, rank, maps):
        payload = sum(w.nbytes for w in maps.values())
        bpb, pred = score(meta, {**weights, **maps},evaluation)
        row = dict(method=method, rank=rank,
                   denseFallbacks=sum(isinstance(w,np.ndarray) for w in maps.values()),
                   expertBytes=payload, modelBytes=size-expert_size+payload, bitsPerByte=bpb,
                   greedyAgreement=float((pred==ref).mean()))
        if method=="adaptive":
            row.update(energy=energy,ranks={k:w.left.shape[1] if isinstance(w,Projection) else None
                                            for k,w in maps.items()})
        if benchmark:
            row["cpu"] = latency(meta,weights,{**weights, **maps},evaluation[:-1])
        results.append(row)
    for rank in ranks:
        for calibrated in (False,True):
            maps = {k:factor(ob.w,rank,ob if calibrated else None) for k,ob in experts.items()}
            record("activation" if calibrated else "weight",rank,maps)
    if energy is not None:
        record("adaptive",None,{k:adaptive(ob,energy) for k,ob in experts.items()})
    return dict(targetBytes=len(ref), baselineBitsPerByte=baseline, expertBytes=expert_size,
                modelBytes=size, trials=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint",type=Path)
    parser.add_argument("calibration",type=Path)
    parser.add_argument("evaluation",type=Path)
    parser.add_argument("--ranks",type=int,nargs="+",default=[8,16,24,32])
    parser.add_argument("--benchmark",action="store_true")
    parser.add_argument("--energy",type=float,help="adaptive per-projection retention in (0,1]")
    args = parser.parse_args()
    state = model.load(args.checkpoint)
    meta = state[0]
    forbidden = set(meta.get("ancestors",[])) | {meta["sha256"]}
    inputs = []
    for p in (args.calibration,args.evaluation):
        digest = model.fingerprint(p)
        if digest in forbidden:
            parser.error("duplicated input or training document")
        forbidden.add(digest)
        inputs.append(np.memmap(p,mode="r",dtype=np.uint8))
    result = probe(state,*inputs,args.ranks,benchmark=args.benchmark,energy=args.energy)
    print(json.dumps(result,allow_nan=False,indent=2))


if __name__ == "__main__":
    main()
