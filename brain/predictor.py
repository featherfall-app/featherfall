"""The offline predictor: guesses what you want while you're still talking.

Every time a new word arrives, the partial sentence becomes a "prediction vector"
and is compared with each intent's vector. When one intent lines up clearly,
we place a HOLD in memory: the speculation we start preparing for.
This runs in microseconds, so it never slows the speech down.
"""
from dataclasses import dataclass, field
import math
import re
import time
import zlib

DIM = 4096

# Example phrases per intent. More examples = better guesses. Add your own!
INTENTS = {
    "point_at": ["where is the", "where is", "show me where", "find the button", "where do i click",
                 "point to the", "which button", "where can i find", "how do i find the", "tell me where the", "where the button is",
                 "i can't find the", "show me the"],
    "explain": ["what is this", "what does this do", "explain this", "what is", "why is",
                "tell me about", "what does it mean", "what does that button do"],
    "teach": ["how do i", "teach me how to", "show me how to", "how can i", "walk me through",
              "help me learn", "how do you", "teach me", "teach me the", "teach me about", "explain the theorem",
              "how does", "help me understand", "what is the formula for", "solve this"],
    "open_app": ["open", "open the app", "launch", "start the app", "open chrome", "open notepad",
                 "open settings", "go to the website"],
    "click": ["click", "click on the", "press the", "tap the", "select the", "click the button"],
    "type_text": ["type", "write", "type this", "enter the text", "fill in the", "write an email"],
    "draw": ["draw a", "circle the", "underline the", "highlight the", "draw an arrow", "draw a box"],
    "scroll": ["scroll down", "scroll up", "go down", "go up the page", "scroll to the bottom"],
    "stop": ["stop", "cancel", "never mind", "stop that", "forget it"],
}

HOLD_CONF = 0.38     # how well the vector must align before we commit a hold
HOLD_MARGIN = 0.08   # how far ahead of the second-best intent it must be
MIN_WORDS = 1


def _bucket(token: str) -> int:
    return zlib.crc32(token.encode()) % DIM


# When people correct themselves, only what comes after the correction counts.
CORRECTIONS = ("actually", "i mean", "no wait", "wait no", "sorry", "scratch that", "instead")
FILLERS = {"uh", "um", "uhm", "er", "erm", "hmm", "like", "please", "hey", "featherfall", "okay", "ok", "so", "just",
           "basically", "yeah", "well"}
# Polite openers carry no intent: "can you draw a circle" means "draw a circle".
POLITE = ("can you", "could you", "would you", "will you", "can u", "i want you to", "i need you to", "for me",
          "i want to", "i wanna", "let's", "lets")


# Command words this speech model often gets wrong, only fixed where a command would start
REPAIR = [(r"^(?:kenny|can he|can i you|canyon|then you|kenya|candy)(?: or kenny)? (?=\w)", "can you "),
          (r"\b(?:sarch|serch|surge)\b", "search"), (r"\b(?:cromb|crumb|krome|chrom)\b", "chrome"),
          (r"\b(?:you tube|yoshiu|u tube)\b", "youtube"), (r"\bone ?note\b", "onenote"), (r"\bpower ?point\b", "powerpoint"),
          (r"^((?:can|could|will|would) you |please )?(?:tie|tight|tip) (?=\S)", r"\1type "),
          (r"^((?:can|could|will|would) you |please )?(?:will ride|we'll write|will write|ride|rite|right) (?=(?:a|an|me|some|the)\b)",
           r"\1write "),
          (r"^((?:can|could|will|would) you |please )?(?:thraw|throw|drawl|straw|through) (?=(?:a|an|the|me)\b)", r"\1draw "), (r"\bthraw\b", "draw"),
          (r"\bdual click\b", "double click"), (r"\bminimi[sz]e this vendor\b", "minimize this window"), (r"\bthis vendor\b", "this window"),
          (r"^((?:can|could|will|would) you |please |now )?(?:raise|array|erased) (?=(?:this|that|it|all|the (?:numbers?|text|words?|page|passage))\b)", r"\1erase "),
          (r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth) radio\b", r"\1 video"), (r"\bdeck ?s[tz]\w*\b|\bdesk ?tops?\b", "desktop"), (r"\bcolumn (?:8|eight|hey|eh|ay)\b", "column a"), (r"\bcolumn (?:be|bee)\b", "column b"), (r"\bcolumn (?:see|sea)\b", "column c"),
          (r"\b(?:notepath|note path|note pad|no pad)\b", "notepad"), (r"\bshort short\b", "short")]


JUNK = [r"\bi guess\b", r"\byou know\b", r"\bkind of\b", r"\bsort of\b", r"\bor something(?: like that)?$", r"\bi think\b", r"\bif you can\b",
        r"\bas well\b", r"\bspecifically\b", r"(?:\s+(?:and|then|like|so|but|or|also|um|uh))+$"]           # "open youtube and uh like" -> "open youtube"


def clean(text: str) -> str:
    text = " ".join(w for w in text.lower().split() if w not in ("uh", "um", "uhm", "er", "erm", "hmm"))
    for wrong, right in REPAIR:
        text = re.sub(wrong, right, text)
    for j in JUNK:
        text = re.sub(j, " ", text)
    text = re.sub(r"\b(can you|could you) (?:left|lift) ?off (?=\1)", "", " ".join(text.split()))
    t = " " + text.lower() + " "
    t = re.sub(r" instead of ", " insteadof ", t)        # "on the right instead of the center" is not a correction
    # "remove this can you make a helicopter" is two requests: keep them apart
    t = re.sub(r"^((?: (?:can|could|will|would) you| uh| um| like| just| please| now| featherfall| okay| so)* (?:remove|clear|erase|delete|close|open|play|minimi[sz]e|maximi[sz]e|save|hide|stop|mute|pause)(?: \w+){1,5}?) (?:and |then )?(?:now )?(?:can|could|will) you (?=\w+ \w)",
               r"\1 and ", t)
    t = re.sub(r" (and|then) instead ", r" \1 ", t)      # "erase this and instead write a poem" is two jobs, not a correction
    t = re.sub(r"(?: (?:instead|actually|sorry|i mean))+ $", " ", t)       # "give me a poem instead": the end isn't a new start
    cut = max((t.rfind(" " + c + " ") + len(c) + 1 for c in CORRECTIONS if (" " + c + " ") in t), default=0)
    t = " " + t[cut:] + " "
    words = [w for w in t.split() if w not in FILLERS]
    t = " " + " ".join(words) + " "
    changed = True
    while changed:                       # "can you can you open" -> "open"
        changed = False
        for p in POLITE:
            if " " + p + " " in t:
                t = t.replace(" " + p + " ", " ")
                changed = True
    t = " ".join(t.split())
    t = re.sub(r"\b(\w+(?: \w+){0,3}) \1\b", r"\1", t)          # "put this put this screen" -> once
    t = re.sub(r"\brandomi[sz]e (?=this|the|it|my)", "maximize ", t)
    # "put this on the left side and claude on the right side" = two moves
    t = re.sub(r"\b(put|move|snap|place)\b((?: \w+){1,6}? (?:left|right|top|bottom)(?: side| half)?) and (?!put |move |snap |place )(?=(?:the |my )?\w.* (?:on|to|in|at) the (?:left|right|top|bottom))", r"\1\2 and \1 ", t)
    return t.replace("insteadof", "instead of")


def corrected(text: str) -> bool:
    t = " " + text.lower() + " "
    return any((" " + c + " ") in t for c in CORRECTIONS)


def vectorize(text: str) -> dict:
    """Sparse, normalized vector from words and word pairs."""
    words = clean(text).split()
    v: dict = {}
    for w in words:
        b = _bucket("w:" + w); v[b] = v.get(b, 0.0) + 1.0
    for a, b2 in zip(words, words[1:]):
        b = _bucket(f"b:{a}_{b2}"); v[b] = v.get(b, 0.0) + 1.5
    n = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / n for k, x in v.items()}


def cosine(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(k, 0.0) for k, x in a.items())


def _centroid(phrases) -> dict:
    total: dict = {}
    for p in phrases:
        for k, x in vectorize(p).items():
            total[k] = total.get(k, 0.0) + x
    n = math.sqrt(sum(x * x for x in total.values())) or 1.0
    return {k: x / n for k, x in total.items()}


CENTROIDS = {name: _centroid(ph) for name, ph in INTENTS.items()}


def score(text: str) -> list:
    """[(intent, similarity), ...] best first."""
    v = vectorize(text)
    return sorted(((name, cosine(v, c)) for name, c in CENTROIDS.items()), key=lambda t: -t[1])


@dataclass
class Hold:
    intent: str
    confidence: float
    text: str
    at: float                      # perf_counter time the hold was placed
    prepared: dict = field(default_factory=dict)   # pieces 3-4 fill this (screen, UI elements)


@dataclass
class Prediction:
    intent: str
    confidence: float
    margin: float
    micros: float                  # how long the prediction took


class Predictor:
    """Feed it the growing transcript; it keeps the current hold."""

    def __init__(self, on_hold=None):
        self.on_hold = on_hold
        self.reset()

    def reset(self):
        self.first_hold: Hold | None = None   # the original speculation: drift is measured from here
        self.hold: Hold | None = None         # the latest speculation: what's prepared right now
        self.holds = 0
        self.last: Prediction | None = None

    def update(self, partial: str) -> Prediction | None:
        if len(partial.split()) < MIN_WORDS:
            return None
        t = time.perf_counter()
        ranked = score(partial)
        (best, conf), (_, second) = ranked[0], ranked[1]
        p = Prediction(best, conf, conf - second, (time.perf_counter() - t) * 1e6)
        self.last = p
        if conf >= HOLD_CONF and p.margin >= HOLD_MARGIN and (self.hold is None or self.hold.intent != best):
            self.hold = Hold(best, conf, partial, time.perf_counter())
            self.first_hold = self.first_hold or self.hold
            self.holds += 1
            if self.on_hold:
                self.on_hold(self.hold)
        return p
