"""Who does it: the quick model (Haiku, or a free one) or the strong one (Sonnet, about 20 times the price)?

An AI is bad at knowing beforehand that it will fail, so its own opinion is only one of three signals:
  1. before    the first AI says the job is hard, or the quick one asks for help itself
  2. during    evidence: a step failed twice, nothing changes on the screen, or the check says it isn't done
  3. memory    this file: how often the quick one really managed this program on this PC (who_helps.json)
"""
import json
import re
import time
from pathlib import Path

FILE = Path(__file__).with_name("who_helps.json")
DAYS, KEEP = 30, 16
_all = None


def place(title):
    """The program or website a task is about: "Inbox (3) - you@x.com - Gmail - Google Chrome" -> gmail, "budget - Excel" -> excel."""
    import winctl
    parts = [p.strip() for p in re.split(r"\s[-–—|]\s", re.sub(r"^\(\d+\)\s*", "", str(title or ""))) if p.strip()]
    if not parts:
        return "desktop"
    if len(parts) > 1 and winctl.BROWSER.search(parts[-1]):
        parts = parts[:-1]
        if len(parts[-1]) > 28:
            return "a web page"
    return parts[-1].lower()[:28]


def _load():
    global _all
    if _all is None:
        try:
            _all = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _all = {}
    return _all


def _recent(where):
    return [r for r in _load().get(where, []) if isinstance(r, list) and len(r) == 3 and time.time() - r[2] < DAYS * 86400]


def note(where, strong, ok):
    """How it ended. Only real results count: not "stopped by you", not "you said no"."""
    if not where:
        return
    _load()[where] = (_recent(where) + [["strong" if strong else "quick", 1 if ok else 0, int(time.time())]])[-KEEP:]
    try:
        FILE.write_text(json.dumps(_all), encoding="utf-8")
    except OSError:
        pass


def was_wrong(where):
    """You said that it was wrong, right after it said done."""
    rows = _load().get(where) or []
    if rows and rows[-1][1]:
        rows[-1][1] = 0
        try:
            FILE.write_text(json.dumps(_all), encoding="utf-8")
        except OSError:
            pass


def forget():
    global _all
    _all = {}
    FILE.unlink(missing_ok=True)


def strong_first(where):
    """Did the quick one fail here at least twice lately, and more than one time in four? Then the strong one starts.
    After four good runs of the strong one, the quick one may try again: programs change, and it's cheaper."""
    rows = _recent(where)
    quick = [ok for who, ok, _t in rows if who == "quick"][-8:]
    if [who == "strong" and ok for who, ok, _t in rows[-4:]].count(True) == 4:
        return False
    bad = quick.count(0)
    return bad >= 2 and bad * 4 > len(quick)
