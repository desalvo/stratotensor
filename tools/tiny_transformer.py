# SPDX-License-Identifier: EUPL-1.2
"""Bounded CPU training reference. One causal attention head, pre-RMSNorm, ReLU and Adam."""
import base64
import hashlib
import json
import math
import operator
import random

WIDTH, CONTEXT, RANK = 12, 16, 2
SCALE = WIDTH ** -0.5
FORMAT = "stratotensor-tiny-v1"
ADAPTED = ("q", "v", "head")
SIZES = dict(pos=(CONTEXT, WIDTH), q=(WIDTH, WIDTH), k=(WIDTH, WIDTH),
             v=(WIDTH, WIDTH), out=(WIDTH, WIDTH), up=(2*WIDTH, WIDTH), down=(WIDTH, 2*WIDTH))


def encode_json(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), ensure_ascii=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def zeros(n, m):
    return [[0.] * m for _ in range(n)]


def blank(weights):
    return {name: zeros(len(w), len(w[0])) for name, w in weights.items()}


def dot(x, y):
    return sum(map(operator.mul, x, y))


def add(x, y):
    return list(map(operator.add, x, y))


def accumulate(dest, src, scale=1.):
    for i, v in enumerate(src):
        dest[i] += v * scale


def linear(w, x):
    return [dot(row, x) for row in w]


def backward(w, dw, x, dy):
    dx = [0.] * len(x)
    for row, grad, g in zip(w, dw, dy):
        accumulate(dx, row, g)
        accumulate(grad, x, g)
    return dx


def norm(x):
    inv = (1e-5 + dot(x, x)/len(x)) ** -0.5
    return [v * inv for v in x]


def norm_grad(x, dy):
    inv = (1e-5 + dot(x, x)/len(x)) ** -0.5
    proj = dot(x, dy) * inv**2 / len(x)
    return [(g - v*proj)*inv for v, g in zip(x, dy)]


def softmax(values):
    top = max(values)
    p = [math.exp(v-top) for v in values]
    total = sum(p)
    return [v/total for v in p]


def forward(w, ids, targets=None, grad=None):
    """Teacher forcing. Earlier positions cannot read a later key or value."""
    n = len(ids)
    x = [add(w["token"][t], w["pos"][i]) for i, t in enumerate(ids)]
    inputs = [norm(row) for row in x]
    q, k, v = [[linear(w[key], row) for row in inputs] for key in ("q", "k", "v")]
    if grad is not None:
        dq, dk, dv = (zeros(n, WIDTH) for _ in range(3))
    loss = 0.
    for i in range(n):
        if targets is None and i != n-1:
            continue
        att = softmax([SCALE*dot(q[i], k[j]) for j in range(i+1)])
        ctx = [0.]*WIDTH
        for j, p in enumerate(att):
            accumulate(ctx, v[j], p)
        y = add(x[i], linear(w["out"], ctx))
        yn = norm(y)
        hid = [max(0., a) for a in linear(w["up"], yn)]
        z = add(y, linear(w["down"], hid))
        zn = norm(z)
        probs = softmax(linear(w["head"], zn))
        if targets is None:
            return probs
        loss -= math.log(max(probs[targets[i]], 1e-300))
        if grad is None:
            continue
        probs[targets[i]] -= 1.
        dz = norm_grad(z, backward(w["head"], grad["head"], zn, [p/n for p in probs]))
        dh = backward(w["down"], grad["down"], hid, dz)
        dyn = backward(w["up"], grad["up"], yn, [d if a > 0 else 0. for d, a in zip(dh, hid)])
        dy = add(dz, norm_grad(y, dyn))
        accumulate(grad["token"][ids[i]], dy)
        accumulate(grad["pos"][i], dy)
        dc = backward(w["out"], grad["out"], ctx, dy)
        mean = dot(dc, ctx)
        for j, p in enumerate(att):
            ds = SCALE*p*(dot(dc, v[j])-mean)
            accumulate(dq[i], k[j], ds)
            accumulate(dk[j], q[i], ds)
            accumulate(dv[j], dc, p)
    if grad is not None:
        for i, t in enumerate(ids):
            dx = [0.]*WIDTH
            for key, g in (("q", dq), ("k", dk), ("v", dv)):
                accumulate(dx, backward(w[key], grad[key], inputs[i], g[i]))
            delta = norm_grad(x[i], dx)
            accumulate(grad["token"][t], delta)
            accumulate(grad["pos"][i], delta)
    return loss/n


def pack4(matrix):
    """Symmetric row scales. Two signed offset codes per byte."""
    packed = []
    for row in matrix:
        scale = max(map(abs, row))/7 or 1.
        codes = [round(x/scale)+8 for x in row]
        raw = bytes(a | (b << 4) for a, b in zip(codes[::2], codes[1::2], strict=True))
        packed.append([scale, base64.b64encode(raw).decode("ascii")])
    return packed


def unpack4(packed):
    return [[scale*(code-8) for b in base64.b64decode(raw, validate=True)
             for code in (b & 15, b >> 4)] for scale, raw in packed]


def effective(state):
    if state["mode"] in ("scratch", "continue"):
        return state["weights"]
    w = dict(state["base"])
    if state["mode"] == "qlora":
        w = {name: unpack4(rows) for name, rows in w.items()}
    for key in ADAPTED:
        a, b = state["weights"][key+"_a"], state["weights"][key+"_b"]
        w[key] = [add(row, [dot(col, factors) for col in zip(*a)]) for row, factors in zip(w[key], b)]
    return w


def adapter_grad(weights, dw):
    result = blank(weights)
    for key in ADAPTED:
        a, b = weights[key+"_a"], weights[key+"_b"]
        for i, row in enumerate(dw[key]):
            for j in range(RANK):
                accumulate(result[key+"_a"][j], row, b[i][j])
                result[key+"_b"][i][j] = dot(a[j], row)
    return result


def tokenize(state, text):
    if state["tokenizer"] == "byte":
        return list(text.encode())
    ids = {c: i+1 for i, c in enumerate(state["alphabet"])}
    return [ids.get(c, 0) for c in text]


def corpus(state, text):
    if digest(text) != state["corpus_sha256"]:
        raise ValueError("corpus mismatch")
    ids = tokenize(state, text)
    split = len(ids)*4//5
    return ids[:split], ids[split:]


def initialize(mode, tokenizer, text, seed, parent=None):
    if mode not in ("scratch", "continue", "lora", "qlora") or tokenizer not in ("char", "byte"):
        raise ValueError("unsupported training mode")
    if (parent is None) != (mode == "scratch") or (parent and parent["tokenizer"] != tokenizer):
        raise ValueError("incompatible checkpoint")
    if not 96 <= len(text) or len(text.encode()) > 32768 or len(set(text)) < 2:
        raise ValueError("dataset size")
    rng = random.Random(seed)

    def init(n, m):
        return [[rng.gauss(0., m**-0.5) for _ in range(m)] for _ in range(n)]

    alphabet = parent["alphabet"] if parent else "".join(sorted(set(text[:len(text)*4//5]))) if tokenizer == "char" else ""
    if len(alphabet) > 127:
        raise ValueError("choose byte tokenizer")
    vocab = len(alphabet)+1 if tokenizer == "char" else 256
    state = dict(format=FORMAT, mode=mode, seed=seed, step=0, alphabet=alphabet, tokenizer=tokenizer,
                 corpus_sha256=digest(text), base={}, width=WIDTH, context=CONTEXT)
    train, _ = corpus(state, text)
    if tokenizer == "char" and (0 in train or len(set(train)) < 2):
        raise ValueError("corpus incompatible with vocabulary")
    if parent:
        weights = effective(parent)
    else:
        shapes = dict(SIZES, token=(vocab, WIDTH), head=(vocab, WIDTH))
        weights = {name: init(n, m) for name, (n, m) in shapes.items()}
    if mode in ("lora", "qlora"):
        state["base"] = {key: pack4(w) for key, w in weights.items()} if mode == "qlora" else weights
        adapters = {}
        for key in ADAPTED:
            adapters[key+"_a"] = init(RANK, WIDTH)
            adapters[key+"_b"] = zeros(len(weights[key]), RANK)
        weights = adapters
    # Keep a child independent even if a caller retains a live parent object.
    state.update(weights={k: [r[:] for r in rows] for k, rows in weights.items()},
                 first=blank(weights), second=blank(weights), lr=0.012)
    return state


def step(state, train):
    # The sample is a pure function of the seed and step. No hidden RNG state on recovery.
    t = state["step"] + 1
    offset = random.Random((state["seed"] << 32) + t).randrange(len(train)-CONTEXT)
    sample = train[offset:offset+CONTEXT+1]
    w = effective(state)
    dw = blank(w)
    loss = forward(w, sample[:-1], sample[1:], dw)
    if state["base"]:
        dw = adapter_grad(state["weights"], dw)
    size = math.sqrt(sum(dot(r, r) for rows in dw.values() for r in rows))
    if not math.isfinite(loss+size):
        raise ValueError("nonfinite gradient")
    scale = 1./max(1., size)
    lr = state["lr"] * math.sqrt(1.-0.999**t)/(1.-0.9**t)
    for key, rows in state["weights"].items():
        for row, g, m, v in zip(rows, dw[key], state["first"][key], state["second"][key]):
            for i, delta in enumerate(g):
                d = delta * scale
                m[i] = 0.9*m[i] + 0.1*d
                v[i] = 0.999*v[i] + 0.001*d*d
                row[i] -= lr * m[i] / (math.sqrt(v[i])+1e-8)
    state["step"] = t
    return loss


def evaluate(state, valid):
    # Up to eight fixed, disjoint target windows, all in the held-out tail.
    w = effective(state)
    count = min(8, (len(valid)-1)//CONTEXT)
    offsets = [i*(len(valid)-1-CONTEXT)//max(1, count-1) for i in range(count)]
    return sum(forward(w, valid[i:i+CONTEXT], valid[i+1:i+CONTEXT+1]) for i in offsets)/count


def generate(state, prompt, count):
    if not isinstance(prompt, str) or not 1 <= len(prompt.encode()) <= 1024 or type(count) is not int or not 1 <= count <= 64:
        raise ValueError("invalid generation")
    ids = tokenize(state, prompt)
    if state["tokenizer"] == "char" and 0 in ids:
        raise ValueError("prompt outside vocabulary")
    w = effective(state)
    for _ in range(count):
        probs = forward(w, ids[-CONTEXT:])
        ids.append(max(range(len(probs)), key=probs.__getitem__))
    new = ids[-count:]
    if state["tokenizer"] == "byte":
        return bytes(new).decode("utf-8", errors="replace")
    return "".join(("\ufffd"+state["alphabet"])[i] for i in new)
