"""Second pass on what you said: a much stronger offline speech model (NVIDIA Parakeet, 0.6B) re-reads the whole
sentence once you pause. The fast model still shows words live and wakes Featherfall up; this one decides what you meant.
Between the two sits a small ear (Parakeet, 110M, about four times quicker): it reads along while you talk, so the notch shows the
right words and the AI can start before the strong ear is done. Do both hear the same, nobody waits twice.
Free, and your voice never leaves the PC. Install once: py setup_models.py --best

Measured on 180 spoken commands (computer voices with Indian, Arabic, Chinese, Korean and Spanish accents, with noise):
wrong words: this one 19%, the one before 24%, the small ear 34%. Same speed as the one before.
"""
import collections
import difflib
import os
import re
from pathlib import Path

MODELS = Path(__file__).parent / "models"
BEST, OLD = "sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming", "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
SMALL = "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8"


def folder():
    """The best strong ear that's installed, or None."""
    whole = lambda d: (d / "tokens.txt").exists() and (d / "joiner.int8.onnx").exists() and (d / "encoder.int8.onnx").exists() and (d.name != BEST or (d / "encoder.int8.weights").exists())
    return next((MODELS / n for n in (BEST, OLD) if whole(MODELS / n)), None)


def available() -> bool:
    return folder() is not None


def small_available() -> bool:
    return (MODELS / SMALL / "tokens.txt").exists() and (MODELS / SMALL / "model.int8.onnx").exists()


def tidy(text: str) -> str:
    t = text.lower().replace("’", "'")
    t = re.sub(r"(?<=\w)\.(?=\w)", "\0", t)              # keep the dot in openai.com
    t = re.sub(r"[^\w\s'\0+-]", " ", t).replace("\0", ".")
    t = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", t)           # three-dimensional, lo-fi
    return " ".join(t.split()).replace("lo fi", "lofi")


RAW = collections.deque(maxlen=6)          # what the model really wrote, with its commas and capitals


def as_written(text: str) -> str:
    """'hi gemini how are you' -> 'Hi Gemini, how are you?', the way you'd write it. '' when that's not known."""
    t = with_commas(text, 1, lambda w: re.sub(r"^[^\w'“(]+", "", w))
    if t and len(t.split()) < 7 and t.count(".") == 1:
        t = t.rstrip(".")                  # "Buy milk." in a search box or a cell: no full stop
    return t


def with_commas(text: str, least=3, keep=None) -> str:
    """'a table with name age and city' -> 'a table with name, age and city', as you said it. '' when that's not known."""
    want = text.lower().split()
    if len(want) < least:
        return ""
    for raw in reversed(RAW):
        words = []                         # (as compared, as written)
        for w in raw.split():
            t = tidy(w).split()
            if not t or re.fullmatch(r"u+m+|u+h+|e+r+m*|a+h+", t[0]):
                continue
            own = re.sub(r"[^\w'.+-]", "", w).strip(".")
            if keep:
                words += [(x, x if len(t) > 1 and i < len(t) - 1 else x + w[len(w.rstrip(",.?!;:")):] if len(t) > 1 else keep(w)) for i, x in enumerate(t)]
                continue
            for i, x in enumerate(t):
                words.append((x, (own if len(t) == 1 else x) + ("," if w.endswith((",", ";", ".", "?")) and i == len(t) - 1 else "")))
        n = len(want)
        for i in range(len(words) - n, -1, -1):
            if [a for a, _ in words[i:i + n]] == want:
                return " ".join(b for _, b in words[i:i + n]).strip(", ")
    return ""


NAME = "featherfall"
HELLO = {"hey", "hay", "hi", "okay", "ok", "so", "uh", "um", "oh", "ah", "the", "and", "a", "yo", "hello"}


def _name(s, first) -> float:
    """How much this sounds like the name (0 = not it). Ears slip: "father fall", "feder fall", "feather fold".
    At the start of a sentence it may sound a bit less like it than in the middle of one."""
    s = s.replace("'", "")
    if s == NAME:
        return 1.0
    if s.startswith("father"):             # "my father fell asleep" is a family story
        return .9 if first and s in ("fatherfall", "fatherfalls") else 0.0
    alike = difflib.SequenceMatcher(None, s, NAME).ratio() if 8 <= len(s) <= 13 else 0.0
    if first and (s[:1] == "f" or s[:1] == "b" and s.endswith("fall")):
        return alike if alike >= .72 else 0.0
    return alike if alike >= .84 and s[:1] in "fvpw" else 0.0


def _here(words, i, first):
    """The end of the name if it starts at word i, else None. The best fit counts: one word, two or three."""
    fits = [(k, -n) for n in (1, 2, 3) if i + n <= len(words) and (k := _name("".join(words[i:i + n]), first)) and (n < 3 or k >= .8)]
    return i - max(fits)[1] if fits else None


def name_end(words, last=False):
    """The index of the first word after the name, or None. last=True looks for the last time it was said, anywhere."""
    lead = 0
    while lead < min(2, len(words)) and words[lead] in HELLO:
        lead += 1
    order = range(len(words) - 1, -1, -1) if last else range(lead + 1)
    return next((e for i in order if (e := _here(words, i, i <= lead)) is not None), None)


def after_wake(text: str):
    """'father fall open chrome' -> 'open chrome'; None if it doesn't start with something like the name."""
    w = text.split()
    end = name_end(w)
    if end is None:                        # "i'll featherfall…": clearly the name, a short word or two late
        for skip in (1, 2):
            if len(w) > skip and all(len(x) <= 5 for x in w[:skip]) and (end := _here(w, skip, False)) is not None:
                break
    return None if end is None else " ".join(w[end:])


LITTLE = set("a an the please um uh ah oh er so okay ok just like and then now can could you would will for me to of this that my".split())
AS_WORD = dict(zip("0 1 2 3 4 5 6 7 8 9 10 11 12 1st 2nd 3rd 4th 5th 6th 7th 8th 9th 10th".split(), "zero one two three four five six seven eight nine ten eleven twelve first second third fourth fifth sixth seventh eighth ninth tenth".split()))


def alike(a: str, b: str) -> bool:
    """Did both ears hear the same request? Little words and endings don't count: "open the settings" = "open settings"."""
    def cut(t):
        out = [AS_WORD.get(w, w) for w in tidy(t).replace("%", " percent").split() if w not in LITTLE]
        return [re.sub(r"(?:'s|s|ed|ing)$", "", w) if len(w) > 4 else w for w in out]
    x, y = cut(a), cut(b)
    return x == y and (bool(x) or tidy(a) == tidy(b))


class SmallEar:
    """Reads the sentence so far in a fraction of the time. Good enough to show the words and to get the AI started."""

    def __init__(self):
        import numpy as np
        import sherpa_onnx
        d = MODELS / SMALL
        self.rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(d / "model.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2)
        self.read(np.zeros(16000, dtype=np.float32))

    def read(self, audio) -> str:
        s = self.rec.create_stream()
        s.accept_waveform(16000, voiced(audio))
        self.rec.decode_stream(s)
        return tidy(s.result.text)

    def called(self, audio):
        """(what comes after the name or None, does it sound like the name could be in there?)"""
        t = self.read(audio)
        first = "".join(t.split()[:3]).replace("'", "")
        return after_wake(t), any(difflib.SequenceMatcher(None, first[:n], NAME).ratio() > .58 for n in (9, 11, 13))


class Hearing:
    def __init__(self):
        import sherpa_onnx
        d = folder()
        self.name = d.name
        f = lambda n: str(d / n)
        self.rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f("encoder.int8.onnx"), decoder=f("decoder.int8.onnx"), joiner=f("joiner.int8.onnx"),
            tokens=f("tokens.txt"), num_threads=max(2, min(6, (os.cpu_count() or 4) // 2)), model_type="nemo_transducer")
        import numpy as np
        self.read(np.zeros(16000, dtype=np.float32))     # warm up

    def write(self, audio) -> str:
        """For dictation: exactly as the model writes it, with capitals and punctuation."""
        s = self.rec.create_stream()
        s.accept_waveform(16000, audio)
        self.rec.decode_stream(s)
        return s.result.text.strip()

    def raw(self, audio) -> str:
        s = self.rec.create_stream()
        s.accept_waveform(16000, audio)
        self.rec.decode_stream(s)
        return s.result.text

    def read(self, audio) -> str:
        RAW.append(self.raw(audio))
        return tidy(RAW[-1])


NOISE = re.compile(r"(?:(?:m+h*m+|h+m+|u+h+|u+m+|a+h+|e+r+m*|oh)[ .,]*)+", re.I)


def voiced(audio):
    """Without the silence before you spoke: listening to nothing takes as long as listening to words."""
    import numpy as np
    n = 800                                    # 50 ms
    if len(audio) < 8 * n:
        return audio
    level = np.sqrt((audio[:len(audio) // n * n].reshape(-1, n) ** 2).mean(1))
    loud = np.flatnonzero(level > max(.004, float(np.percentile(level, 15)) * 2.2))
    return audio[max(0, int(loud[0]) - 7) * n:] if len(loud) else audio


def gap(audio) -> int:
    """The middle of a real silence at the end of this sound, or 0. Soft speech is not a silence: compared with how loud you are."""
    import numpy as np
    n = 400                                    # 25 ms
    if len(audio) < 40 * n:
        return 0
    level = np.sqrt((audio[len(audio) % n:].reshape(-1, n) ** 2).mean(1))
    limit = max(.0025, .06 * float(np.percentile(level, 92)))
    quiet = 0
    while quiet < len(level) and level[-1 - quiet] < limit:
        quiet += 1
    return len(audio) - quiet * n // 2 if quiet >= 9 else 0


def join(parts) -> str:
    """Pieces of one sentence. A word at the seam that both pieces heard counts once."""
    out = []
    for p in parts:
        new = p.split()
        for k in (3, 2, 1):
            if len(out) >= k and [tidy(w) for w in out[-k:]] == [tidy(w) for w in new[:k]]:
                new = new[k:]
                break
        out += new
    return " ".join(out)


class Sentence:
    """The second listen for one sentence. Every pause it reads only what's new, never the whole sentence again,
    so a long sentence is ready as fast as a short one. Runs in one thread, one piece after the other."""
    PIECE = 3 * 16000                          # shorter pieces are read together with the next one: words need company

    def __init__(self, ear):
        self.ear, self.at, self.done = ear, 0, []

    def read(self, sound, paused=True):
        if not hasattr(self.ear, "raw"):
            return self.ear.read(sound)
        if len(sound) < self.at:               # older sound was dropped meanwhile: start over
            self.at, self.done = 0, []
        new = sound[self.at:]
        said = self.ear.raw(voiced(new)).strip() if len(new) > 1600 else ""
        if self.done and NOISE.fullmatch(said):
            said = ""
        parts = self.done + ([said] if said else [])
        if paused and said and len(new) >= self.PIECE and (cut := gap(new)):
            self.at, self.done = self.at + cut, parts            # cut in the middle of the silence
        RAW.append(join(parts))
        return tidy(RAW[-1])
