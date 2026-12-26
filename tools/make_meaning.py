"""Makes brain/words/meaning.npz from the free word table wink-embeddings-sg-100d (npm, MIT; built on GloVe, public domain).
Only needed once, by a developer:  npm pack wink-embeddings-sg-100d, unpack it, then:  python make_meaning.py <the .json file>"""
import json
import re
import sys
from pathlib import Path

import numpy as np

KEEP, DIM = 20000, 64
d = json.load(open(sys.argv[1], encoding="utf-8"))
words = [w for w in d["words"] if re.fullmatch(r"[a-z]{2,16}", w)]
extra = [w for w in words[KEEP:] if w in set(sys.argv[2].split(",") if len(sys.argv) > 2 else [])]
words = words[:KEEP] + extra
V = np.array([d["vectors"][w][:100] for w in words], dtype=np.float32)
V /= np.linalg.norm(V, axis=1, keepdims=True) + 1e-9
V -= V.mean(0)                                     # what all words share says nothing
u, s, vt = np.linalg.svd(V, full_matrices=False)
V = V @ vt[1:DIM + 1].T                            # the strongest direction is only "how common is this word"
V /= np.linalg.norm(V, axis=1, keepdims=True) + 1e-9
out = Path(__file__).resolve().parents[1] / "brain" / "words" / "meaning.npz"
np.savez_compressed(out, words=np.array("\n".join(words)), v=np.round(V * 127).astype(np.int8))
print(len(words), "words", out.stat().st_size // 1024, "KB")
for q in ("bigger", "folder", "screen", "wallpaper", "quiet", "printer"):
    i = words.index(q)
    print(q, [words[j] for j in np.argsort(-(V @ V[i]))[1:9]])
