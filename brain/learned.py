"""Learned tasks: when a job in your apps worked, its steps are kept. Next time the same request runs from memory:
no AI, $0, as fast as Windows can go. Every step is still checked; if something looks different, the AI takes over.
Kept in learned_tasks.json on this PC. "Forget everything" erases it."""
import json
import re
from pathlib import Path

FILE = Path(__file__).with_name("learned_tasks.json")
# these mean something else each time
CHANGES = re.compile(r"\b(this|that|it|its|these|those|here|first|second|third|last|latest|next|newest|recent|today|tomorrow|again|previous|"
                     r"another|random|new|send|message|email|reply|delete|remove|close|save|saving|buy|pay|order|don't|not|saying|said|i|i'm|you|he|she|didn't|if|good|instead|tell)\b")
EASY = {"open", "click", "double_click", "right_click", "type", "key", "window", "scroll", "wait", "do", "set"}


def key(goal: str) -> str:
    from predictor import clean
    return " ".join(w for w in clean(goal).strip(" .!?").split() if w not in ("the", "a", "an", "my", "up", "please", "now"))


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(path, d):
    try:
        path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _said_values(k, steps):
    """The parts of the request that ended up in the steps: 'search spotify for jazz' typed 'jazz', 'text size to 125' set 125."""
    out = []
    for s in steps:
        vals = [s.get("text", "")] if s["op"] == "type" else [v for f, v in s.items() if f not in ("op", "name", "kind", "expect")] if s["op"] in ("do", "set") else []
        for v in vals:
            for one in v if isinstance(v, list) else [v]:
                if isinstance(one, bool) or not isinstance(one, (str, int, float)):
                    continue
                said = re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", _show(one).lower())).strip()
                if said and said not in out and re.search(rf"(?<!\w){re.escape(said)}(?!\w)", k):
                    out.append(said)
    return sorted(out, key=len, reverse=True)[:3]


def _show(x):
    return f"{x:g}" if isinstance(x, float) else str(x)


def _swap(x, was, now):
    """Replaces a value everywhere in a step, in texts and in lists. A number stays a number."""
    if isinstance(x, list):
        return [_swap(v, was, now) for v in x]
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return now if _show(x) == was else x
    if isinstance(x, str):
        return re.sub(rf"(?<!\w){re.escape(was)}(?!\w)", lambda m: now, x, flags=re.I)
    return x


def _template(k, steps):
    """'search spotify for jazz' where 'jazz' was typed -> ('search spotify for {1}', steps with {1}). Up to three places."""
    vals = _said_values(k, steps)
    if not vals:
        return None
    tk, out = k, [dict(s) for s in steps]
    for n, v in enumerate(vals, 1):
        if not re.search(rf"(?<!\w){re.escape(v)}(?!\w)", tk):
            continue                             # it was a part of a longer value
        tk = re.sub(rf"(?<!\w){re.escape(v)}(?!\w)", f"{{{n}}}", tk, count=1)
        out = [{f: x if f == "op" else _swap(x, v, f"{{{n}}}") for f, x in s.items()} for s in out]
    left = [w for w in tk.split() if not re.fullmatch(r"\{\d\}", w)]
    return (tk, out) if len(left) >= 2 else None


def _pattern(tk):
    return re.sub(r"\\\{(\d)\\\}", r"(?P<v\1>.+)", re.escape(tk))


def _fill(steps, got):
    out = []
    for s in steps:
        s = dict(s)
        for f, x in s.items():
            for n, v in got.items():
                x = _put(x, f"{{{n}}}", v) if f != "op" else x
            s[f] = x
        out.append(s)
    return out


def _put(x, mark, v):
    if isinstance(x, list):
        return [_put(i, mark, v) for i in x]
    if x == mark and re.fullmatch(r"-?\d+(?:\.\d+)?", v):
        return float(v) if "." in v else int(v)
    return x.replace(mark, v) if isinstance(x, str) else x


ORDER = re.compile(r"\b(?:left|right|top|bottom|above|below|next|to|into|from|with|and|then|before|after|instead)\b")     # here the order of the words matters


def _same(k):
    """The words of a request without their order: 'play jazz on spotify' = 'on spotify play jazz'."""
    return " ".join(sorted(k.split()))


def recall(goal: str, path=None):
    d, k = {t: v for t, v in _load(path or FILE).items() if not v.get("once")}, key(goal)
    if k in d:
        return d[k]["steps"]
    if CHANGES.search(k):
        return None
    for tk, v in d.items():
        if not re.search(r"\{\w\}", tk):
            if _same(tk) == _same(k) and len(k.split()) >= 3 and not ORDER.search(k):
                return v["steps"]
            continue
        old = "{x}" in tk
        m = re.fullmatch(re.escape(tk).replace(re.escape("{x}"), "(?P<vx>.+)") if old else _pattern(tk), k)
        if not m:
            continue
        got = {n[1:]: x for n, x in m.groupdict().items()}
        numbers = {n for s in v["steps"] for x in s.values() if isinstance(x, str) for n in re.findall(r"^\{(\d)\}$", x) if s["op"] == "set"}
        if all(len(x.split()) <= 8 and not re.search(r"\b(and|then)\b", x) for x in got.values()) and all(re.fullmatch(r"-?\d+(?:\.\d+)?", got.get(n, "0")) for n in numbers):
            return _fill(v["steps"], got)
    return None


# Tools that write something new for you each time, or need your yes: never from memory
FRESH = re.compile(r"word|slide|fill form|shut down|restart|sign out|empty bin|force quit|timer|alarm|sketch|picture|web results|list windows|tabs", re.I)


def learn(goal: str, steps: list, path=None, twice=False):
    """`twice`: only trusted when the AI chose the same steps on two separate times. One wrong choice is then never repeated."""
    k = key(goal)
    if not steps or len(steps) > 14 or len(k.split()) < 2 or CHANGES.search(k):
        return False
    for s in steps:
        if s["op"] not in EASY or (s["op"] in ("click", "double_click", "right_click", "set") and not s.get("name")):
            return False
        if s["op"] == "do" and (not s.get("name") or FRESH.search(str(s["name"]).replace("_", " "))):
            return False
        if s["op"] == "type" and re.search(r"\d{6,}|@", s.get("text", "")):
            return False                         # looks like a number or address you may not want kept
        if s["op"] == "type" and len(s.get("text", "")) > 60 and s["text"].lower()[:40] not in goal.lower():
            return False                         # it wrote something new for you: next time should be fresh, not the same text
    d = _load(path or FILE)
    before = d.pop(k, None)
    made = _template(k, steps)
    if made:
        k, steps = made
        before = d.pop(k, None) or before
    new = twice and not (before and before["steps"] == steps)
    d[k] = {"steps": steps} | ({"once": True} if new else {})
    while len(d) > 200:
        d.pop(next(iter(d)))
    _save(path or FILE, d)
    return not new


def unlearn(goal: str, path=None):
    d = _load(path or FILE)
    k = key(goal)
    gone = [t for t in d if t == k or _same(t) == _same(k) and not ORDER.search(k) or "{" in t and re.fullmatch(_pattern(t).replace(re.escape("{x}"), "(.+)"), k)]
    for t in gone:
        d.pop(t)
    if gone:
        _save(path or FILE, d)


def forget_all(path=None):
    (path or FILE).unlink(missing_ok=True)
