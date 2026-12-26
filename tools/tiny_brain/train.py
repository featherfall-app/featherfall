"""Trains Featherfall's tiny brain (about 10 minutes on 2 CPU cores) and writes brain/tiny_brain.npz.
  pip install jax tokenizers==0.21.1 safetensors wordfreq numpy ; python train.py <folder with wordllama weights>
Word meanings: WordLlama (MIT), shrunk to 64 numbers per word. Everything on top is trained here."""
import json
import random
import re
import sys
import time
import zlib

import jax
import jax.numpy as jnp
import numpy as np
from safetensors.numpy import load_file
from tokenizers import Tokenizer
from wordfreq import top_n_list

import data
from exam import ALL as E1
from exam2 import ALL as E2
ALL = E1 + E2

WL, OUT = sys.argv[1], sys.argv[2]
STEPS = int(sys.argv[3]) if len(sys.argv) > 3 else 9000
rng, np_rng = random.Random(7), np.random.default_rng(7)
INTENTS = list(data.WAYS)
TAGS = ["O", "app", "site", "query", "target", "text", "place", "color"]
BUCKETS, SEM, CH, H, T = 4096, 64, 32, 96, 28

# ---- words -> meaning
emb = load_file(f"{WL}/weights/l2_supercat_256.safetensors")["embedding.weight"].astype(np.float32)
tok = Tokenizer.from_file(f"{WL}/tokenizers/l2_supercat_tokenizer_config.json")
common = [w for w in top_n_list("en", 26000) if re.fullmatch(r"[a-z0-9'.]+", w)]
extra = {w for v in [*data.L.values(), *data.P.values()] for w in re.findall(r"[a-z0-9'.]+", v)} | {w for p in data.POOL.values() for x in p for w in x.split()}
extra |= {w for x in data.START + data.END + data.FILL_IN for w in x.split()}
vocab = list(dict.fromkeys(common + sorted(extra)))
def mean(w):
    ids = tok.encode(w, add_special_tokens=False).ids or [0]
    v = emb[ids].mean(0)
    return v / (np.linalg.norm(v) + 1e-6)
V = np.stack([mean(w) for w in vocab])
mu = V.mean(0)
_, _, vt = np.linalg.svd((V - mu)[np_rng.choice(len(V), 8000, replace=False)], full_matrices=False)
S = (V - mu) @ vt[:SEM].T
S /= np.abs(S).max(1, keepdims=True) + 1e-6
S8 = np.round(S * 127).astype(np.int8)
IDX = {w: i for i, w in enumerate(vocab)}
print(len(vocab), "words")

def grams(w):
    x = f"<{w}>"
    return [zlib.crc32(x[i:i + n].encode()) % BUCKETS for n in (3, 4) for i in range(len(x) - n + 1)][:14] or [0]
GR = {}
def enc(toks):
    ids = np.full(T, -1, np.int32); g = np.full((T, 14), -1, np.int32)
    for i, w in enumerate(toks[:T]):
        ids[i] = IDX.get(w, -2)
        k = GR.get(w)
        if k is None:
            k = GR[w] = grams(w)
        g[i, :len(k)] = k
    return ids, g

def norm(t):
    return " ".join(w for w in t.split() if w not in ("uh", "um", "can", "you", "like", "please", "now"))
EXAM = {norm(s) for s, *_ in ALL}
WORDS = [w for w in common[:15000] if len(w) > 2]
def batch(n):
    ids, gr, ctx, y, tg = [], [], [], [], []
    while len(ids) < n:
        toks, tags, intent, d = data.one(rng, WORDS)
        if norm(" ".join(toks)) in EXAM or not toks:
            continue                                     # never practise on an exam sentence
        a, b = enc(toks)
        if rng.random() < .5:                            # sometimes hide a word's meaning, sometimes its spelling
            a = np.where((np_rng.random(T) < .06) & (a >= 0), -2, a)
        t = np.full(T, -1, np.int32); t[:len(tags)] = [TAGS.index(x) for x in tags]
        ids.append(a); gr.append(b); ctx.append(d); y.append(INTENTS.index(intent)); tg.append(t)
    return tuple(map(np.stack, (ids, gr))) + (np.array(ctx, np.float32), np.array(y), np.stack(tg))

# ---- the network: meaning + spelling -> two-way GRU -> what you want, and which words matter
def init(k):
    f = lambda s, k: jax.random.normal(k, s) * np.sqrt(2 / sum(s))
    ks = iter(jax.random.split(k, 40)); D = SEM + CH + 1
    p = {"C": jax.random.normal(next(ks), (BUCKETS, CH)) * .05, "unk": jnp.zeros(SEM), "P": f((D, H), next(ks)), "Pb": jnp.zeros(H)}
    for d in "fb":
        for g in "zrh":
            p[f"{d}W{g}"], p[f"{d}U{g}"], p[f"{d}b{g}"] = f((H, H), next(ks)), f((H, H), next(ks)), jnp.zeros(H)
    p |= {"A": f((2 * H, 1), next(ks)), "I1": f((4 * H + 1, 128), next(ks)), "I1b": jnp.zeros(128), "I2": f((128, len(INTENTS)), next(ks)), "I2b": jnp.zeros(len(INTENTS)),
          "T1": f((2 * H + 128, 64), next(ks)), "T1b": jnp.zeros(64), "T2": f((64, len(TAGS)), next(ks)), "T2b": jnp.zeros(len(TAGS))}
    return p
SJ = jnp.asarray(S8, jnp.float32) / 127

def gru(p, d, x, m):
    def step(h, a):
        x, m = a
        z = jax.nn.sigmoid(x @ p[d + "Wz"] + h @ p[d + "Uz"] + p[d + "bz"]); r = jax.nn.sigmoid(x @ p[d + "Wr"] + h @ p[d + "Ur"] + p[d + "br"])
        n = (1 - z) * h + z * jnp.tanh(x @ p[d + "Wh"] + (r * h) @ p[d + "Uh"] + p[d + "bh"])
        h = jnp.where(m[:, None], n, h); return h, h
    xs, ms = x.swapaxes(0, 1), m.T
    return jax.lax.scan(step, jnp.zeros((x.shape[0], H)), (xs, ms), reverse=d == "b")[1].swapaxes(0, 1)

def forward(p, ids, gr, ctx, key=None):
    m = ids != -1
    sem = jnp.where((ids >= 0)[..., None], SJ[jnp.maximum(ids, 0)], p["unk"])
    gm = gr >= 0
    ch = (p["C"][jnp.maximum(gr, 0)] * gm[..., None]).sum(2) / jnp.maximum(gm.sum(2), 1)[..., None]
    x = jnp.concatenate([sem, ch * 4, jnp.broadcast_to(ctx[:, None, None], (*ids.shape, 1))], -1)
    x = jax.nn.relu(x @ p["P"] + p["Pb"])
    def drop(x, r, i):
        return x if key is None else x * jax.random.bernoulli(jax.random.fold_in(key, i), 1 - r, x.shape) / (1 - r)
    h = jnp.concatenate([gru(p, "f", drop(x, .15, 0), m), gru(p, "b", drop(x, .15, 1), m)], -1)
    a = jnp.where(m, (h @ p["A"])[..., 0], -1e9); a = jax.nn.softmax(a)[..., None]
    pool = jnp.concatenate([(h * a).sum(1), jnp.where(m[..., None], h, -1e9).max(1), ctx[:, None]], -1)
    f = jax.nn.relu(drop(pool, .25, 2) @ p["I1"] + p["I1b"])
    logits = f @ p["I2"] + p["I2b"]
    t = jax.nn.relu(jnp.concatenate([h, jnp.broadcast_to(f[:, None], (*ids.shape, 128))], -1) @ p["T1"] + p["T1b"]) @ p["T2"] + p["T2b"]
    return logits, t

def loss(p, b, key):
    ids, gr, ctx, y, tg = b
    l, t = forward(p, ids, gr, ctx, key)
    n = l.shape[-1]; lab = jax.nn.one_hot(y, n) * .95 + .05 / n
    li = -(lab * jax.nn.log_softmax(l)).sum(-1).mean()
    m = tg >= 0; lt = -jnp.take_along_axis(jax.nn.log_softmax(t), jnp.maximum(tg, 0)[..., None], -1)[..., 0]
    return li + .7 * (lt * m).sum() / m.sum()

@jax.jit
def step(p, o, b, key, i):
    l, g = jax.value_and_grad(loss)(p, b, key)
    norm_ = jnp.sqrt(sum((x ** 2).sum() for x in jax.tree.leaves(g))); g = jax.tree.map(lambda x: x * jnp.minimum(1, 1 / norm_), g)
    lr = 2.5e-3 * jnp.minimum(1, i / 300) * (.5 + .5 * jnp.cos(jnp.pi * i / STEPS)) + 2e-5
    m = jax.tree.map(lambda a, b: .9 * a + .1 * b, o[0], g); v = jax.tree.map(lambda a, b: .999 * a + .001 * b * b, o[1], g)
    p = jax.tree.map(lambda p, m, v: p - lr * (m / (1 - .9 ** i) / (jnp.sqrt(v / (1 - .999 ** i)) + 1e-8) + 1e-4 * p), p, m, v)
    return p, (m, v), l

fj = jax.jit(forward)
def exam(p):
    X = [enc(s.split()) for s, *_ in ALL]
    l, t = fj(p, np.stack([a for a, _ in X]), np.stack([b for _, b in X]), np.array([d for *_, d in ALL], np.float32))
    pr = np.asarray(jax.nn.softmax(l)); return pr.argmax(1), pr.max(1)

p = init(jax.random.PRNGKey(0)); o = (jax.tree.map(jnp.zeros_like, p),) * 2; t0 = time.time()
for i in range(1, STEPS + 1):
    p, o, l = step(p, o, batch(192), jax.random.PRNGKey(i), i)
    if i % 500 == 0:
        a, c = exam(p); good = [INTENTS[k] == e[1] for k, e in zip(a, ALL)]
        print(f"step {i} loss {float(l):.3f} exam {np.mean(good):.1%} {time.time() - t0:.0f}s", flush=True)
params = {k: np.asarray(v) for k, v in p.items()}
print("trained numbers:", sum(v.size for v in params.values()))
np.savez_compressed(OUT, words=np.array(" ".join(vocab)), sem=S8, intents=np.array(" ".join(INTENTS)), tags=np.array(" ".join(TAGS)),
                    **{f"p_{k}": v.astype(np.float16) for k, v in params.items()})
