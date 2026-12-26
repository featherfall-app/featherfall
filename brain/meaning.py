"""Which words mean nearly the same? A small table (1 MB, on your PC, no internet) made from GloVe, a free word table.
"bigger" is near "larger", "quiet" near "silent". Used to find the right tool whatever words you use. Costs nothing."""
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

FILE = Path(__file__).with_name("words") / "meaning.npz"
STOP = set("""a an the my your our his her its this that these those it i you we they he she me him them us to of in on at for from with by and or but so if as is am are was were be been being do does did
can could would should will shall may might must have has had please just really very um uh like okay ok hey now then there here what which who how when where why some any all make want need get let put give go
featherfall thing things something stuff kind sort bit little lot too also only not no don't isn't can't i'm it's that's im want wanna gonna up out into onto about than more most way""".split())
KEEP_SMALL = {"up", "out", "on", "off"}


@lru_cache(maxsize=1)
def table():
    try:
        d = np.load(FILE)
        words = str(d["words"]).split("\n")
        return {w: i for i, w in enumerate(words)}, d["v"].astype(np.float32) / 127
    except (OSError, ValueError, KeyError):
        return {}, np.zeros((1, 64), np.float32)


@lru_cache(maxsize=20000)
def stem(w):
    for a, b in (("ies", "y"), ("sses", "ss"), ("ches", "ch"), ("shes", "sh"), ("xes", "x"), ("ss", "ss"), ("s", "")):
        if w.endswith(a) and len(w) > 3 + (a == "s"):
            w = w[:-len(a)] + b
            break
    for a in ("ing", "ed"):
        if w.endswith(a) and len(w) > len(a) + 3:
            w = w[:-len(a)]
            w = w[:-1] if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls" else w
            break
    return w[:-1] if w.endswith("e") and len(w) > 4 else w


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", re.sub(r"(?<=\w)['’](?:s|re|m|ll|ve|d)\b", "", text.lower().replace("wi-fi", "wifi"))) if w not in STOP and (len(w) > 1 or w.isdigit())]


@lru_cache(maxsize=20000)
def vec(w):
    ix, V = table()
    for c in (w, stem(w), stem(w) + "e", w.rstrip("s")):
        if c in ix:
            return V[ix[c]]
    return None
