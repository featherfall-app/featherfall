"""Dictation: say "start dictation" (or "type here", "write this down") and everything you say is typed where the cursor is,
in any app, with capitals and punctuation, until you say "stop dictation".

How it stays correct:
- Every piece is read by the strong offline model (Parakeet), together with the piece before it. If you only paused in the
  middle of a sentence, the full stop it had put there is taken back.
- Said on its own: "new line", "new paragraph", "scratch that", "press enter", "stop dictation". Inside a sentence: "comma", "question mark"…
- It never types into a password box or a terminal. A new line in a chat never sends the message.
Free, and your voice never leaves the PC.
"""
import difflib
import re

FILL = re.compile(r"(?:(?<=^)|(?<=[\s,.?!]))(?:u+m+|u+h+|e+r+m*|hm+|mm+)\b[,.]?\s*", re.I)
STOP = re.compile(r"(?:(?:okay|ok|please|now|and|featherfall|feather fall) )*(?:stop|end|finish|quit|exit|turn off|done with|close)(?: the| this)? (?:dictation|dictating|dictate|typing|writing)(?: mode| now| please)*|(?:i'm |i am )?done dictating|that's (?:all|it) for (?:the )?dictation|stop listening")
SCRATCH = re.compile(r"(?:no )?(?:scratch|delete|undo|remove|erase|take back) (?:that|this|the last (?:one|part|sentence|bit))")
LINE = re.compile(r"(?:go to (?:the )?|start (?:a )?|make (?:a )?)?(?:new|next) line")
PARA = re.compile(r"(?:start (?:a )?|make (?:a )?)?(?:new|next) paragraph")
ENTER = re.compile(r"(?:press|hit) enter")
MARKS = {"comma": ",", "full stop": ".", "question mark": "?", "exclamation mark": "!", "exclamation point": "!", "semicolon": ";", "colon": ":",
         "open quote": "“", "close quote": "”", "open bracket": "(", "close bracket": ")", "dash": " –", "hyphen": "-"}
APP = r"(?P<app>[\w .'-]+?)"
POLITE = r"(?:(?:um+|uh+|er|ah|oh|like|so|okay|ok|now|please|yeah|yes|no|hey|well|just|and|also|then|lift ?off|can you|could you|will you|would you|you|kindly|i want you to|i need you to|you can|you to|let me|let's|i'd like to|i would like to|i want to|i need to|i wanna|i'm seeing|i'm saying|i am saying) )*"
WHERE = rf"(?: (?:in|on|into|inside|for|to) (?:the |this |my |a )?{APP})?"
START = [re.compile(POLITE + p + r"(?: (?:please|now|for me))*") for p in (
    rf"(?:(?:start|begin|take|turn on|open|enable|do|go into|switch to|use) )?(?:the |a |some )?(?:dictation|dictating|dictate)(?: mode)?(?: here)?{WHERE}",
    rf"(?:start |begin )?(?:typing|type|write|writing|put|note|jot)(?: down)? (?:what|whatever|everything|exactly what|the words)(?: that)? (?:i say|i'm saying|i am saying|i tell you|i'm telling you)(?: here)?{WHERE}",
    rf"(?:start |begin )?(?:typing|type|write|writing)(?: (?:something|some text|some words|stuff|this|it|a (?:message|text)))?(?: down)? here{WHERE}",
    r"(?:(?:write|type|note|jot)(?: (?P<new>something|some notes|a note|notes|stuff|some stuff|a few things|this|it))? down|(?:write|type) something|take (?:some |a )?notes?(?: down)?)",
)]
WITH = re.compile(POLITE + r"(?:type|write|put)(?: down)? here (?!(?:in|on|into|inside|for|to|please|now)\b)(?P<text>.+)")


def _plain(text):
    t = re.sub(r"[^\w' ]+", " ", text.lower())
    t = " ".join(t.split())
    return re.sub(r"(?<=\w) (?:(?:and )?can you )(?:write|type)$", "", t)          # "…write here on gemini can you write"


def wants(text):
    """None, or how to begin: {"app": "gemini"} · {"new": True} = needs a place to write · {"text": "…"} = just type this here."""
    t = _plain(text)
    m = WITH.fullmatch(t)
    if m:
        return {"text": m["text"]}
    for p in START:
        m = p.fullmatch(t)
        if m:
            d = m.groupdict()
            app = re.sub(r"^(?:the|my|this) ", "", (d.get("app") or "").strip())
            if app in ("here", "this", "it", "me", "box", "field", "text box", "screen", "page", "window", "app"):
                app = ""
            return {"app": app, "new": p is START[3]}
    return None


def marks(text: str) -> str:
    """Spoken punctuation -> the sign, only where it can't be an ordinary word ("a comma", "the colon")."""
    for word, sign in MARKS.items():
        gap = "" if sign in "“(" else r"[\s,.]*"
        end = r"[,.]?" if sign not in "“(" else r"[,.]?\s*"
        text = re.sub(rf"(?<!\ba)(?<!\bthe)(?<!\ban)(?<!\ba\s)(?<!\bthe\s)(?<!\ban\s){gap}(?:(?<=\s)|(?<=[,.])|^)\b{word}\b{end}(?!\s+(?:of|is|was|in|key|separated)\b)", sign, text, flags=re.I)
    text = re.sub(r"[\s,]+period(?:[.,]|$)(?=\s+[A-Z]|\s*$)", ".", text)
    text = re.sub(r"[\s,.]*\bnew paragraph\b[\s,.]*", "\n\n", text, flags=re.I)
    text = re.sub(r"(?<!\ba)[\s,.]*\b(?:new|next) line\b[\s,.]*", "\n", text, flags=re.I)
    text = re.sub(r"([.?!\n]\s*)([a-z])", lambda m: m[1] + m[2].upper(), text)
    return text


def tidy(raw: str) -> str:
    """What the model wrote -> what you'd have typed: no ums, no doubled words."""
    t = FILL.sub("", " " + raw.replace("’", "'")).strip(" ,")
    t = re.sub(r"\b(i|the|a|to|and|it|is|we|you|of|in|that|my) \1\b", r"\1", t, flags=re.I)        # "I I think", "the the"
    t = re.sub(r"\s+([,.?!;:])", r"\1", t)
    t = re.sub(r"([,.?!])\1+", r"\1", t)
    t = marks(re.sub(r" {2,}", " ", t))
    return t[:1].upper() + t[1:] if raw.strip()[:1].isupper() or FILL.match(raw) else t


class Dictation:
    """Turns sound pieces into keystrokes. steps(raw, joined) -> [("back", 1), ("type", " and more")]."""

    def __init__(self):
        self.done = []                 # every piece typed so far, exactly as typed
        self.last_raw = ""

    def _stops(self, said):
        return bool(said) and bool(STOP.fullmatch(said) or len(said.split()) <= 3 and max(
            difflib.SequenceMatcher(None, said, w).ratio() for w in ("stop dictation", "stop dictating", "end dictation")) >= 0.82)

    def _key(self, words):
        return re.findall(r"[a-z0-9']+", words.lower())

    def rest(self, joined: str):
        """The new part of the joined reading, and whether the sentence simply went on. None when the two readings don't line up."""
        old, words = self._key(self.last_raw), joined.split()
        if not old or len(words) <= len(old) // 2:
            return None
        flat = [(w, i) for i, x in enumerate(words) for w in self._key(x)]
        best, at = 0.0, 0
        for n in range(max(1, len(old) - 2), min(len(flat), len(old) + 2) + 1):
            r = difflib.SequenceMatcher(None, old, [w for w, _ in flat[:n]]).ratio()
            if r > best or r == best and n == len(old):
                best, at = r, n
        if best < 0.8 or at >= len(flat):
            return None
        cut = flat[at][1]
        return " ".join(words[cut:]), not re.search(r"[.?!]$", words[cut - 1])

    def steps(self, raw: str, joined: str = "") -> list:
        said = " ".join(re.sub(r"[^\w' ]+", " ", raw.lower()).split())
        if not said:
            return []
        new = self.rest(joined) if joined and self.done else None          # the same words, read together with the piece before
        if any(self._stops(x) for x in (said, " ".join(re.sub(r"[^\w' ]+", " ", new[0].lower()).split()) if new else "")):
            return [("stop", "")]
        if SCRATCH.fullmatch(said) or len(said.split()) == 2 and difflib.SequenceMatcher(None, said, "scratch that").ratio() >= 0.8:
            self.last_raw = ""
            return [("back", len(self.done.pop()))] if self.done else []
        if LINE.fullmatch(said) or PARA.fullmatch(said):
            self.last_raw = ""
            self.done.append("\n" if LINE.fullmatch(said) else "\n\n")
            return [("type", self.done[-1])]
        if ENTER.fullmatch(said):
            self.last_raw, self.done = "", []
            return [("enter", "")]
        out, on = [], False
        before = self.done[-1] if self.done else ""
        both = self.rest(joined) if joined and before and not before.endswith("\n") else None
        if both:
            raw, on = both
        text = tidy(raw)
        if not text:
            return []
        if on and re.search(r"[.?!]$", before):           # you only paused: the sentence went on
            out.append(("back", 1))
            self.done[-1] = before = before[:-1]
        if on and not re.match(r"(?:I|I'\w+)\b", text) and raw[:1].islower():
            text = text[:1].lower() + text[1:]
        if before and not before.endswith(("\n", " ", "“", "(")) and not text.startswith(("\n", ",", ".", "?", "!", ";", ":", ")", "”")):
            text = " " + text
        self.done.append(text)
        self.last_raw = raw
        out.append(("type", text))
        return out
