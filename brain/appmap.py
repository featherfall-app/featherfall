"""A map of every app: which buttons it has, under which tab or menu they hide, and their shortcuts.

It grows by itself while you work ($0, nothing extra to do), and practice.py walks through an app once to fill it in one go.
So "click conditional formatting" works even while that button is hidden under another tab, and the AI plans with the real names.
Only names of buttons, tabs, menus and switches are kept: never documents, web pages, messages, contacts or anything you typed.
The map stays on this PC: app_maps.json (delete it to start over).
"""
import json
import re
import threading
import time
from pathlib import Path

FILE = Path(__file__).with_name("app_maps.json")
KEEP = {"button", "menuitem", "tab", "dropdown", "checkbox", "radio"}
SKIP = re.compile(r"\b(?:chrome|chromium|edge|firefox|brave|opera|vivaldi)\W*$|whatsapp|\bteams\b|\bslack\b|discord|messenger|telegram|\bsignal\b|outlook|mail|password|\bbank", re.I)      # pages and people: private
NOT_UI = re.compile(r"\d{3,}|@|https?:|\.(?:docx?|xlsx?|pptx?|txt|pdf|png|jpe?g)\b|^(?:close|minimi[sz]e|maximi[sz]e|restore|system|more options)$", re.I)
RIBBON = re.compile(r"^(?:home|insert|draw|page layout|layout|design|formulas|data|review|view|automate|developer|help|references|mailings|transitions|animations|slide show|record|history|table design|chart design|format|shape format|picture format|table)(?: tab)?$", re.I)
MENUS = re.compile(r"^(?:edit|view|insert|format|tools|image|layer|select|filter|window|help|playback|audio|video|subtitle)$", re.I)
# what people say -> what the button is called
MEANS = [(r"stand out|important|attention|noticeable", "bold highlight fill color font color"), (r"bigger|larger|larger text", "increase font size grow font"), (r"smaller", "decrease font size shrink font"), (r"line under|underlined", "underline"), (r"slanted", "italic"), (r"in the middle|centered|centred", "center align"),
         (r"tidy|neat|straight", "align auto fit"), (r"grid|lines around|box around", "borders table"), (r"picture|photo|image", "pictures insert picture"), (r"graph|chart|plot", "recommended charts chart insert column"), (r"spelling|typos|mistakes", "spelling grammar editor"), (r"dots|bullet|points", "bullets"),
         (r"numbered|one two three", "numbering"), (r"same width|fit the text|too narrow", "autofit column width format"), (r"freeze|stay on top|keep the top", "freeze panes"), (r"search|look for", "find"), (r"swap|change every|replace", "replace find"), (r"dollar|money|currency", "accounting number format currency"),
         (r"percent", "percent style"), (r"empty page|blank page", "blank page page break"), (r"link", "link hyperlink"), (r"read (?:it|this) (?:out|aloud|to me)", "read aloud immersive"), (r"sideways|landscape", "orientation landscape"), (r"edges|margin", "margins"), (r"merge|join (?:the )?cells", "merge center")]

TITLE_OK = re.compile(r"^(?:save|undo|redo|autosave|search|customize quick access toolbar|share|comments)\b", re.I)
_lock, _maps, _dirty = threading.Lock(), None, 0.0


def app_of(title: str) -> str:
    """'Book1 - Excel' -> 'excel'. '' for browsers, chats and anything private."""
    if not title or SKIP.search(title):
        return ""
    name = re.split(r"\s[-–—]\s", title)[-1].strip().lower()
    return name if 2 < len(name) < 30 and re.fullmatch(r"[a-z0-9 .+&]+", name) and len(name.split()) <= 4 else ""


def maps():
    global _maps
    if _maps is None:
        try:
            _maps = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _maps = {}
    return _maps


def save(now=False):
    global _dirty
    if _maps is not None and _dirty and (now or time.monotonic() - _dirty > 20):
        _dirty = 0.0
        try:
            FILE.write_text(json.dumps(_maps, indent=0, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def _clean(name):
    n = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", name.split("\n")[0])          # invisible marks around file names
    n = re.sub(r"\s+", " ", n).strip(" .…")
    return n if 1 < len(n) <= 42 and len(n.split()) <= 6 and not NOT_UI.search(n) else ""


def saw(snap, via=""):
    """Every look at an app teaches a little. via = the tab or menu that was opened to see it."""
    global _dirty
    app = app_of(getattr(snap, "window", ""))
    if not app or not snap.elements:
        return 0
    front = via or next((e.name for e in snap.elements if e.kind == "tab" and "selected" in e.state and RIBBON.match(e.name.strip())), "")
    ribbon_y = max((e.bottom for e in snap.elements if e.kind == "tab" and RIBBON.match(e.name.strip())), default=None)
    ribbon_top = min((e.top for e in snap.elements if e.kind == "tab" and RIBBON.match(e.name.strip())), default=None)
    title = {w for w in re.findall(r"\w+", snap.window.lower()) if w not in app.split()}
    new = 0
    with _lock:
        m = maps().setdefault(app, {})
        if len(m) > 900:
            return 0
        for e in snap.elements:
            if e.kind not in KEEP or e.bar or e.password:
                continue
            n = _clean(e.name)
            if not n or n.lower().endswith("- " + app) or title and title <= set(re.findall(r"\w+", n.lower())):
                continue                         # the document's own name
            if ribbon_top is not None and e.top < ribbon_top - 4 and not TITLE_OK.match(n):
                continue                         # the title bar shows your account name: not our business
            keys = re.search(r"keys ([^,]+(?:\+,)?)", e.state)
            under = "" if RIBBON.match(n) or MENUS.match(n) or not front else via or (front if ribbon_y is not None and ribbon_y - 5 < e.top < ribbon_y + 190 else "")
            old = m.get(n.lower())
            if old is None:
                m[n.lower()] = {"n": n, "k": e.kind, **({"via": under} if under else {}), **({"keys": keys[1].strip()} if keys else {})}
                new += 1
            elif keys and "keys" not in old:
                old["keys"] = keys[1].strip()
                new += 1
            elif under and old.get("via") and old["via"] != under and not via:
                old.pop("via")                    # it's there on more than one tab: no need to open anything
        if new:
            _dirty = _dirty or time.monotonic()
    save()
    return new


def _words(t):
    return [w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in ("the", "a", "an", "to", "of", "my", "this", "that", "it", "on", "in", "and", "button", "click", "press", "open", "make", "please", "for", "me", "i", "want", "is", "with", "add", "put", "you", "can")]


def find(app, phrase, best=0.99):
    """The hidden button you mean, or None: {"n": name, "via": tab, "keys": …}. Exact words only, so it never clicks a guess."""
    want = set(_words(phrase))
    m = maps().get(app, {})
    if not want or not m:
        return None
    hits = [(len(want & set(_words(v["n"]))) / len(want), -len(_words(v["n"])), v) for v in m.values()]
    hits = sorted((h for h in hits if h[0] >= best), key=lambda h: h[:2], reverse=True)
    return hits[0][2] if hits and (len(hits) == 1 or hits[0][1] > hits[1][1] or set(_words(hits[0][2]["n"])) == want) else None


def hints(title, goal, visible=(), most=14):
    """For the AI's plan: buttons this app has that fit the goal but aren't on screen now, and how to get to them."""
    app = app_of(title)
    m = maps().get(app, {})
    if not m:
        return ""
    more = " ".join(b for a, b in MEANS if re.search(a, goal, re.I))
    want, extra = {w[:6] for w in _words(goal)}, {w[:6] for w in _words(more)}
    here = {v.lower() for v in visible}
    scored = []
    for low, v in m.items():
        ws = {w[:6] for w in _words(v["n"])}
        s = 2 * len(ws & want) + 1.5 * len(ws & extra) - .1 * len(ws)
        if s > 1 and (low not in here or "keys" in v):
            scored.append((s, v))
    scored.sort(key=lambda x: -x[0])
    lines = [f"{v['n']}" + (f" (first click the tab \"{v['via']}\")" if v.get("via") and v["n"].lower() not in here else "") + (f" [keys {v['keys']}]" if v.get("keys") else "") for _, v in scored[:most]]
    tabs = [v["n"] for v in m.values() if v["k"] == "tab" and RIBBON.match(v["n"])]
    return (f"THIS APP ALSO HAS (from its map): {'; '.join(lines)}" if lines else "") + (f"\nITS TABS: {', '.join(tabs[:14])}" if tabs and lines else "")


async def reach(ui, bounds, name, wait=2.0):
    """Open the tab or menu where this button hides and return the button itself, or None."""
    import asyncio
    import fastpath
    look = lambda: asyncio.wait_for(asyncio.wrap_future(ui.snapshot(bounds)), 5)
    snap = await look()
    v = find(app_of(snap.window), name)
    if not v or not v.get("via"):
        return None
    tab = next((e for e in snap.elements if fastpath._norm(e.name) == fastpath._norm(v["via"]) and e.kind in ("tab", "menuitem", "button")), None)
    if not tab or "selected" in tab.state:
        return None
    print(f"    (the map says '{v['n']}' is under '{v['via']}')")
    await asyncio.wrap_future(ui.act(tab, "click"))
    end = time.monotonic() + wait
    while time.monotonic() < end:
        await asyncio.sleep(0.12)
        el = next((e for e in (await look()).elements if fastpath._norm(e.name) == fastpath._norm(v["n"])), None)
        if el:
            return el
    return None


async def explore(ui, bounds, press, log=print):
    """Walk through the app in front once: open each tab and menu, read what's there, and leave everything as it was.
    It only opens tabs and menus by name (the lists RIBBON and MENUS); it never presses anything inside them."""
    import asyncio
    look = lambda: asyncio.wait_for(asyncio.wrap_future(ui.snapshot(bounds)), 6)
    snap = await look()
    app = app_of(snap.window)
    if not app:
        return 0
    total, home = saw(snap), next((e.name for e in snap.elements if e.kind == "tab" and "selected" in e.state and RIBBON.match(e.name.strip())), "")
    names = [(e.name, e.kind) for e in snap.elements if (e.kind == "tab" and RIBBON.match(e.name.strip()) or e.kind == "menuitem" and MENUS.match(e.name.strip())) and "disabled" not in e.state]
    for name, kind in dict.fromkeys(names):
        el = next((e for e in (await look()).elements if e.name == name and e.kind == kind), None)
        if not el:
            continue
        await asyncio.wrap_future(ui.act(el, "click"))
        await asyncio.sleep(0.5)
        now = await look()
        if app_of(now.window) not in (app, ""):
            press(["esc"])
            continue
        total += saw(now, via=name)
        if kind == "menuitem":
            press(["esc"])
            await asyncio.sleep(0.2)
    if home:
        el = next((e for e in (await look()).elements if e.name == home and e.kind == "tab"), None)
        if el:
            await asyncio.wrap_future(ui.act(el, "click"))
    save(now=True)
    log(f"  map of {app}: {len(maps().get(app, {}))} buttons ({total} new)")
    return total
