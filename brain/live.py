"""The live map: Featherfall already knows what's on the screen before you ask.

A quiet helper notices when another window comes to the front, reads its buttons once, and keeps them. When you speak, nothing
has to be read first. It also gives the names on the screen to the hearing: "close cloud" with Claude open means Claude.
It stays on this PC, never reads private windows, and uses at most about a tenth of one processor core.
"""
import concurrent.futures
import difflib
import json
import re
import sys
import threading
import time
from pathlib import Path

import uia
import winctl

FRESH = 1.2                              # seconds a picture of the screen counts as "now" while something could still move
CALM = 12.0                              # and this long when no key or mouse was touched since


def _idle_since():
    """When you last touched the mouse or keyboard (on time.monotonic's clock)."""
    if sys.platform != "win32":
        return 0.0
    import ctypes

    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]
    x = Last(8, 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(x))
    gone = (ctypes.windll.kernel32.GetTickCount() - x.tick) & 0xFFFFFFFF
    return time.monotonic() - gone / 1000


# In some programs (many are a web page inside) listing everything takes seconds, and they stand still meanwhile. Nobody waits longer than
# WAIT for a list: then the AI looks at a picture. Slow twice in a row: that program isn't listed at all for two weeks. Measured on this PC, no names in here.
SLOW_FILE = Path(__file__).with_name("slow_windows.json")
SLOW_MS, WAIT = 1200, 1.5
_slow = None


def app_of(title):
    return re.sub(r"^\(\d+\)\s*", "", re.split(r"\s[-–—]\s", str(title or ""))[-1]).strip().lower()[:40]


def forget():
    global _slow
    _slow = {}
    SLOW_FILE.unlink(missing_ok=True)


def slow(title, ms=None):
    """Does it take seconds to list what's in this program's window? ms = how long it just took."""
    global _slow
    if _slow is None:
        try:
            _slow = {k: v for k, v in json.loads(SLOW_FILE.read_text(encoding="utf-8")).items() if isinstance(v, list) and len(v) == 2}
        except (OSError, ValueError, AttributeError):
            _slow = {}
    app = app_of(title)
    if not app or winctl.BROWSER.search(str(title)):
        return False                             # (Chrome hands its pages over by itself)
    n, at = _slow.get(app) or [0, 0]
    if ms is not None and (ms > SLOW_MS or n):
        n, at = min(3, n + 1) if ms > SLOW_MS else 0, int(time.time())
        _slow[app] = [n, at]
        if n == 2:
            print(f"  ({app} takes {ms / 1000:.1f} s to list its buttons: from now on I look at it instead)")
        try:
            SLOW_FILE.write_text(json.dumps(_slow), encoding="utf-8")
        except OSError:
            pass
    age = time.time() - at
    return n >= 2 and age < 14 * 86400 or n == 1 and age < 45          # (the first list of a program is often slow only once)


class Live:
    """Wraps the screen reader: same functions, plus glance() = the newest picture of the screen, instantly when there is one."""

    def __init__(self, ui, bounds, private):
        self.ui, self.bounds, self.private = ui, bounds, private
        self.snap, self.at, self.key, self.cost, self.rest = None, 0.0, None, 0.0, 0.0
        self.on, self.used, self.asked = True, 0, 0
        self.eyes = False                        # there's an AI that can look at pictures: then nobody has to wait for a slow list
        self.stuck = None                        # the window whose list is still on its way
        threading.Thread(target=self._watch, daemon=True, name="live-map").start()

    def __getattr__(self, name):
        return getattr(self.ui, name)

    def _front(self):
        return winctl.foreground_hwnd(), winctl.foreground_title()

    def _watch(self):
        last, since = None, 0.0
        while self.on:
            time.sleep(.12)
            try:
                now = self._front()
                if now != last:
                    last, since = now, time.monotonic()
                    continue
                wait = time.monotonic() - since
                if self.eyes and slow(now[1]):
                    continue                     # listing it over and over would make that program slow for you
                if now == self.key or wait < .3 or time.monotonic() < self.rest or not now[0] or self.private(now[1]):
                    continue                     # known already, still opening, resting, or private
                self._read(now)
            except Exception:
                time.sleep(1)

    def _read(self, key):
        t = time.monotonic()
        snap = self.ui.snapshot(self.bounds()).result(timeout=6)
        self.cost = time.monotonic() - t
        self.rest = time.monotonic() + min(10, self.cost * 9)     # at most a tenth of the time
        if self._front() == key:
            self.snap, self.at, self.key = snap, t, key

    def snapshot(self, bounds):
        t, key = time.monotonic(), self._front()
        out = concurrent.futures.Future()
        blank = lambda: uia.UISnapshot([], key[1], 0.0, key[0], False)          # "this window can only be looked at"
        if self.eyes and (slow(key[1]) or self.stuck == key[0]):
            out.set_result(blank())
            return out
        f = self.ui.snapshot(bounds)

        def give(what, error=None):
            try:
                out.set_exception(error) if error else out.set_result(what)
            except concurrent.futures.InvalidStateError:
                pass                             # it was answered already

        def keep(g):
            self.stuck = None if self.stuck == key[0] else self.stuck
            if g.cancelled():
                return out.cancel()
            if g.exception():
                return give(None, g.exception())
            if self._front() == key and not self.private(key[1]):
                self.snap, self.at, self.key = g.result(), t, key
                slow(key[1], g.result().ms)
            give(g.result())
        f.add_done_callback(keep)
        if self.eyes and not out.done():
            def late():
                if not out.done():
                    self.stuck = key[0]          # the list goes on in the background, and shows how long it really takes
                    give(blank())
            c = threading.Timer(WAIT, late)
            c.daemon = True
            c.start()
            out.add_done_callback(lambda _: c.cancel())
        return out

    def glance(self, bounds):
        """For the first look at a request. Never old: another window, a click or a key makes it read again."""
        self.asked += 1
        age = time.monotonic() - self.at
        if self.snap and self.snap.elements and self._front() == self.key and (age < FRESH or age < CALM and _idle_since() < self.at and not winctl.BROWSER.search(self.key[1] or "")):
            self.used += 1
            f = concurrent.futures.Future()
            f.set_result(self.snap)
            return f
        return self.snapshot(bounds)

    def act(self, *a, **k):
        self.key, self.at = None, 0.0            # something is about to change
        return self.ui.act(*a, **k)

    def names(self):
        """What can be named right now: open windows and what's on the screen."""
        out = [re.split(r"\s[-–—]\s", t)[-1] for _, t in winctl.list_windows() if not self.private(t)]
        if self.snap and self._front() == self.key:
            out += [e.name for e in self.snap.elements if e.kind in ("button", "tab", "menuitem", "link", "listitem", "checkbox") and 2 < len(e.name) < 32]
        return list(dict.fromkeys(n.strip() for n in out if n.strip()))[:200]


VERB = re.compile(r"\b(click(?: on)?|press|tap|select|close|minimi[sz]e|maximi[sz]e|switch to|go to|focus on|bring up|except(?: for)?|except the|and) (?:the |my )?(?P<w>[a-z][a-z' ]*?)(?= (?:window|app|tab|button|and|then|on|to|please)\b|$)")
PLAIN = set("it this that them everything all window windows tab tabs app apps folder folders file files left right top bottom screen here there one two first last next back terminal terminals browser desktop".split())


def fix(text, names):
    """A misheard name that sounds like exactly one thing on your screen -> that name. Everything else stays as you said it."""
    from apps import COMMON, _sound
    if not names:
        return text
    low = {n.lower() for n in names}
    words = {w for n in low for w in re.findall(r"[a-z]+", n)}
    out = text
    for m in VERB.finditer(text.lower()):
        w = m["w"].strip()
        if not w or len(w) < 4 or len(w.split()) > 3 or w in low or w in COMMON or any(x in words or x in PLAIN for x in w.split()):
            continue
        key = _sound(w.replace(" ", ""))
        got = sorted(((difflib.SequenceMatcher(None, key, _sound(re.sub(r"[^a-z]", "", n))).ratio(), n) for n in low if abs(len(n) - len(w)) <= 3 and n[:1] == w[:1]), reverse=True)
        if got and got[0][0] >= .72 and (len(got) < 2 or got[0][0] - got[1][0] > .12):
            out = re.sub(rf"\b{re.escape(w)}\b", got[0][1], out, count=1, flags=re.I)
    return out


_apps = None


def early_open(text):
    """ "open spotify" is certain before you've stopped talking: the app that can start already, or "". """
    global _apps
    m = re.fullmatch(r"(?:(?:can|could) you )?(?:please )?(?:open|launch|start)(?: up)? (?:the |my )?([a-z0-9][a-z0-9 ]{2,30}?)(?: app)?", text.strip().lower())
    if not m:
        return ""
    import apps
    if _apps is None:
        apps.installed_apps()
        _apps = set(apps._PATHS) | {k for k, v in apps.BUILTIN.items() if not v.startswith("http")}
    w = m[1].strip()
    if w not in _apps or w in ("word", "google", "windows", "settings", "camera", "command prompt", "powershell", "terminal", "task manager", "explorer", "microsoft edge", "store") or any(a.startswith(w + " ") for a in _apps):
        return ""                                # it could still become something else: "open word document …"
    return w
