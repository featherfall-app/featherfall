"""Interrupting Featherfall while it talks, even on laptop speakers.

The mic hears Featherfall's own voice too, so we compare what was heard with what Featherfall is saying:
only words that are NOT its own count as you.
"""
import difflib
import re

STOP = {"stop", "wait", "quiet", "enough", "cancel", "silence", "shush", "pause"}
STOP_PHRASES = ("shut up", "hold on", "be quiet", "stop it", "never mind", "that's enough")
LESSON = {"next", "back", "repeat", "close", "skip"}
ASK = re.compile(r"^(can you|could you|open|close|switch|go to|scroll|type|write|click|show|draw|teach|explain|"
                 r"what|why|how|where|who|search|play|make|change|minimize|maximize|no )\b")


def _words(s):
    return re.findall(r"[a-z']+", s.lower())


def yours(heard: str, saying: str) -> list:
    """The words at the end of what was heard that Featherfall did not say itself."""
    own = set(_words(saying))
    out = []
    for w in reversed(_words(heard)):
        mine = w in own or (len(w) > 3 and any(
            abs(len(w) - len(o)) <= 3 and difflib.SequenceMatcher(None, w, o).ratio() >= 0.7 for o in own))
        if mine:
            break
        out.append(w)
    return out[::-1]


def interruption(heard: str, saying: str, lesson: bool):
    """None, ("stop", ""), ("lesson", word) or ("ask", words): what you want while it's talking."""
    own = set(_words(saying))
    tail = yours(heard, saying)
    recent = _words(heard)[-6:]
    if any(w in STOP and w not in own for w in recent) or any(
            p in " ".join(recent) and p not in saying for p in STOP_PHRASES):
        return "stop", ""
    if lesson:
        for w in recent:
            if w in LESSON and w not in own:
                return "lesson", w
    t = " ".join(tail)
    if len(tail) >= 3 and ASK.match(t):
        return "ask", t
    return None
