"""Featherfall's own small AI model. It runs on this PC, offline and free, in about a millisecond.

It reads a sentence and says WHAT you want (50 kinds of request), WHICH words matter (the app, the search, the place…)
and HOW SURE it is. Nothing here is a phrase list: it learned from practice sentences (tools/tiny_brain) and it
understands wordings it never saw. The numbers it learned live in tiny_brain.npz.

It also learns from YOU: when a bigger AI had to help with a request, that sentence and what it turned out to mean are
kept in my_words.json, and similar sentences are understood locally from then on.

Sure -> do it now. Not sure -> hand over to the next brain: Claude Haiku -> Claude Sonnet -> Gemini.
"""
import json
import re
import time
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
MODEL, MINE = HERE / "tiny_brain.npz", HERE / "my_words.json"
T, BUCKETS = 28, 4096
AI = {"draw", "teach", "tutor", "question", "task", "chatter"}      # not something the PC can do alone
SURE = 0.85             # below this the next brain decides
CAREFUL = {"close_window": 0.90, "close_tab": 0.88, "type": 0.90, "click": 0.86}      # annoying if wrong: be surer


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


class Thought:
    """What the tiny brain made of a sentence."""
    __slots__ = ("intent", "sure", "slots", "second", "ms", "vec", "mine", "said")

    def __init__(self, intent, sure, slots, second, ms, vec, mine=False, said=""):
        self.said = said
        self.intent, self.sure, self.slots, self.second, self.ms, self.vec, self.mine = intent, sure, slots, second, ms, vec, mine

    @property
    def certain(self):
        return self.sure >= CAREFUL.get(self.intent, SURE)

    def __repr__(self):
        s = " ".join(f"{k}={v!r}" for k, v in self.slots.items())
        return f"{self.intent} {self.sure:.0%}{' ' + s if s else ''}{' (learned from you)' if self.mine else ''}"


class TinyBrain:
    def __init__(self, path=MODEL, mine=MINE):
        z = np.load(path)
        self.sem = z["sem"]
        self.idx = {w: i for i, w in enumerate(str(z["words"]).split(" "))}
        self.intents, self.tags = str(z["intents"]).split(" "), str(z["tags"]).split(" ")
        self.p = {k[2:]: z[k].astype(np.float32) for k in z.files if k.startswith("p_")}
        self.mine_path, self.mine = mine, []
        try:
            for m in json.loads(Path(mine).read_text(encoding="utf-8")):
                self.mine.append((self._forward(m["said"].split(), m.get("drawing", 0))[2], m))
        except Exception:
            pass

    # ----- the network -----
    def _word(self, w):
        i = self.idx.get(w)
        sem = self.sem[i].astype(np.float32) / 127 if i is not None else self.p["unk"]
        x = f"<{w}>"
        g = [zlib.crc32(x[i:i + n].encode()) % BUCKETS for n in (3, 4) for i in range(len(x) - n + 1)][:14] or [0]
        return np.concatenate([sem, self.p["C"][g].mean(0) * 4])

    def _gru(self, d, xs):
        p, h, out = self.p, np.zeros(self.p["Pb"].shape[0], np.float32), []
        for x in (xs if d == "f" else xs[::-1]):
            z = _sig(x @ p[d + "Wz"] + h @ p[d + "Uz"] + p[d + "bz"])
            r = _sig(x @ p[d + "Wr"] + h @ p[d + "Ur"] + p[d + "br"])
            h = (1 - z) * h + z * np.tanh(x @ p[d + "Wh"] + (r * h) @ p[d + "Uh"] + p[d + "bh"])
            out.append(h)
        return np.stack(out if d == "f" else out[::-1])

    def _forward(self, words, drawing):
        p, words = self.p, words[:T]
        x = np.stack([np.append(self._word(w), np.float32(drawing)) for w in words])
        x = np.maximum(x @ p["P"] + p["Pb"], 0)
        h = np.concatenate([self._gru("f", x), self._gru("b", x)], 1)
        a = (h @ p["A"])[:, 0]
        a = np.exp(a - a.max())
        pool = np.concatenate([(h * (a / a.sum())[:, None]).sum(0), h.max(0), [np.float32(drawing)]])
        f = np.maximum(pool @ p["I1"] + p["I1b"], 0)
        l = f @ p["I2"] + p["I2b"]
        t = np.maximum(np.concatenate([h, np.repeat(f[None], len(words), 0)], 1) @ p["T1"] + p["T1b"], 0) @ p["T2"] + p["T2b"]
        e = np.exp(l - l.max())
        return e / e.sum(), t, f / (np.linalg.norm(f) + 1e-6)

    # ----- understanding -----
    def think(self, text, drawing=False) -> Thought | None:
        t0 = time.perf_counter()
        words = re.findall(r"[a-z0-9'.]+", text.lower())
        if not words:
            return None
        probs, tags, vec = self._forward(words, 1.0 if drawing else 0.0)
        order = np.argsort(-probs)
        intent, sure, slots, mine = self.intents[order[0]], float(probs[order[0]]), self._slots(words, tags), False
        # something very close to what you said before, that a bigger brain solved: trust that
        best = max(((float(v @ vec), m) for v, m in self.mine), key=lambda s: s[0], default=(0, None))
        if best[1] and best[0] > 0.93 and _alike(words, best[1]["said"].split()) and (sure < 0.95 or best[1]["intent"] == intent):
            intent, sure, mine = best[1]["intent"], max(sure if best[1]["intent"] == intent else 0, min(0.97, best[0])), True
        return Thought(intent, sure, slots, self.intents[order[1]], (time.perf_counter() - t0) * 1000, vec, mine, " ".join(words))

    def _slots(self, words, tags):
        pick, out = tags.argmax(1), {}
        runs, start = [], 0
        for i in range(1, len(words[:T]) + 1):
            if i == len(pick) or pick[i] != pick[start]:
                if self.tags[pick[start]] != "O":
                    runs.append((self.tags[pick[start]], start, i))
                start = i
        for name, a, b in runs:                      # longest run of each kind; small gaps ("lofi uh beats") are closed
            text = " ".join(w for w in words[a:b] if w not in ("uh", "um"))
            if name in out and name in ("query", "text", "target", "app") and a - out[name][2] <= 1:
                gap = " ".join(w for w in words[out[name][2]:a] if w not in ("uh", "um", "like"))      # "see you at [the] library"
                out[name] = (" ".join(f"{out[name][0]} {gap} {text}".split()), out[name][1], b)
            elif name not in out or b - a > out[name][2] - out[name][1]:
                out[name] = (text, a, b)
        for k in ("app", "query", "target"):
            if k in out:
                out[k] = (re.sub(r"^(?:my|the|some|a|an) (?=\S)", "", out[k][0]), 0, 0)
        return {k: v[0] for k, v in out.items() if v[0]}

    # ----- learning from you -----
    def learn(self, said, intent, drawing=False):
        """A bigger brain worked out what this meant: remember it (text only, on this PC)."""
        words = re.findall(r"[a-z0-9'.]+", said.lower())
        if intent not in self.intents or not 2 <= len(words) <= 14:
            return
        self.mine = [(v, m) for v, m in self.mine if m["said"] != " ".join(words)][-300:]
        m = {"said": " ".join(words), "intent": intent, "drawing": int(bool(drawing))}
        self.mine.append((self._forward(words, m["drawing"])[2], m))
        self._keep()

    def unlearn(self, said):
        words = " ".join(re.findall(r"[a-z0-9'.]+", said.lower()))
        n = len(self.mine)
        self.mine = [(v, m) for v, m in self.mine if m["said"] != words]
        if len(self.mine) != n:
            self._keep()

    def forget(self):
        self.mine = []
        Path(self.mine_path).unlink(missing_ok=True)

    def _keep(self):
        try:
            Path(self.mine_path).write_text(json.dumps([m for _, m in self.mine], ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass


def _alike(a, b):
    """Share most of their meaningful words, so one lucky match can't trigger something else."""
    skip = {"the", "a", "an", "to", "my", "can", "you", "please", "uh", "um", "like", "just", "now", "it", "this", "that"}
    a, b = set(a) - skip, set(b) - skip
    return bool(a and b) and len(a & b) / len(a | b) >= 0.6


_brain = None


def get():
    """The one shared brain (None if its file is missing)."""
    global _brain
    if _brain is None:
        try:
            _brain = TinyBrain()
        except Exception as e:
            print(f"(tiny brain off: {str(e)[:120]})")
            _brain = False
    return _brain or None
