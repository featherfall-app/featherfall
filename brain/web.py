"""Web pages from the inside: the other end of the Chrome extension (folder "chrome").

Instead of looking at Chrome from the outside, Featherfall asks the page itself: which buttons, links and boxes are there, what
does it say, press this one. It works in your own Chrome, where you're signed in.

Safe by design: it listens only on this PC (127.0.0.1), only to an extension that knows the secret of this start, never to a web
page. Banks, payment, password and sign-in pages are off, and password, card and code boxes are never read or filled.
Without the extension everything still works like before, by reading the screen.
"""
import asyncio
import concurrent.futures
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, urlparse

import system
import uia
import winctl
from tools import _made, _need, tool

FOLDER = Path(__file__).resolve().parents[1] / "chrome"
BROWSER = re.compile(r"(?:google chrome|microsoft\W*edge|brave)\W*$", re.I)


class Link:
    """The one open line to the extension."""

    def __init__(self):
        self.ws, self.loop, self.waiting, self.n, self.server, self.token = None, None, {}, 0, None, ""

    async def start(self, folder=FOLDER):
        """Opens the door for the extension and writes the secret where only it can read it."""
        try:
            from websockets.asyncio.server import serve
        except ImportError:
            print("(web pages from the inside: needs a newer 'websockets'. Run: py -m pip install -U websockets)")
            return False
        self.loop, self.token = asyncio.get_running_loop(), secrets.token_hex(24)
        self.server = await serve(self._talk, "127.0.0.1", 0, max_size=8_000_000, ping_interval=20, process_request=self._door)
        port = self.server.sockets[0].getsockname()[1]
        try:
            folder.mkdir(exist_ok=True)
            (folder / "pair.json").write_text(json.dumps({"port": port, "token": self.token}), encoding="utf-8")
        except OSError as e:
            print(f"(web pages from the inside: {e})")
            return False
        return True

    def _door(self, conn, request):
        """Only our extension: the right secret, and coming from an extension, never from a web page."""
        given = (parse_qs(urlparse(request.path).query).get("token") or [""])[0]
        if not hmac.compare_digest(given.encode(), self.token.encode()) or not str(request.headers.get("Origin", "")).startswith("chrome-extension://"):
            return conn.respond(403, "no\n")
        return None

    async def _talk(self, ws):
        first, self.ws = self.ws is None, ws
        if first:
            print("  Chrome is connected: web pages are read from the inside.")
        try:
            async for raw in ws:
                d = json.loads(raw)
                f = self.waiting.pop(d.get("id"), None)
                if f and not f.done():
                    f.set_result(d)
        except Exception:
            pass
        finally:
            if self.ws is ws:
                self.ws = None
                for f in self.waiting.values():
                    f.done() or f.set_result({"ok": False, "why": "Chrome was closed"})
                self.waiting.clear()

    async def call(self, do, timeout=8.0, **k):
        ws = self.ws
        if ws is None:
            return {"ok": False, "why": "Chrome isn't connected"}
        self.n += 1
        n, f = self.n, self.loop.create_future()
        self.waiting[n] = f
        try:
            await ws.send(json.dumps({"id": n, "do": do, **{a: b for a, b in k.items() if b is not None}}))
            return await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            return {"ok": False, "why": "the page didn't answer in time"}
        except Exception as e:
            return {"ok": False, "why": f"the line to Chrome broke: {type(e).__name__}"}
        finally:
            self.waiting.pop(n, None)

    def ask(self, do, timeout=8.0, **k):
        """The same, for functions that run beside the main loop."""
        if self.ws is None or self.loop is None:
            return {"ok": False, "why": "Chrome isn't connected. Open chrome://extensions and check Featherfall"}
        job = asyncio.run_coroutine_threadsafe(self.call(do, timeout, **k), self.loop)
        try:
            return job.result(timeout + 2)
        except concurrent.futures.TimeoutError:
            job.cancel()
            return {"ok": False, "why": "the page didn't answer in time"}


LINK = Link()


def on():
    return LINK.ws is not None


COMING = {"name": "", "at": -1e9}         # a page that was opened a moment ago ("open youtube and play the seventh video")


def coming(url):
    """Remember which page is on its way, so the next step isn't done on the old one."""
    h = _host(url).split(".")
    COMING.update(name=h[-2] if len(h) > 1 else h[0], at=time.monotonic())


def arrived(seconds=6.0):
    """Waits until the page that was just opened is really the one in front."""
    if not COMING["name"] or time.monotonic() - COMING["at"] > 12 or not on():
        return
    name, COMING["name"] = COMING["name"], ""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        d = LINK.ask("where", 2.0)
        if d.get("ok") and d.get("ready") and name in str(d.get("host", "")).split("."):
            return
        time.sleep(.08)
    print(f"    ({name} isn't in front yet after {seconds:.0f} s)")


def settle(seconds=5.0):
    """After "back" or "refresh": waits until the page has finished loading. Its title, or "" when Chrome can't say."""
    if not on():
        return ""
    time.sleep(.15)
    end, d = time.monotonic() + seconds, {}
    while time.monotonic() < end:
        d = LINK.ask("where", 2.0)
        if not d.get("ok") or d.get("ready") and not d.get("loading"):
            break
        time.sleep(.1)
    return str(d.get("title") or "") if d.get("ok") else ""


def _get(do, timeout=8.0, **k):
    if not k.get("el"):
        arrived()
    d = LINK.ask(do, timeout, **k)
    if not d.get("ok"):
        raise ValueError(f"no: {d.get('why', 'the page did not answer')}")
    return d


# ---------- the screen reader, now with web pages ----------
@dataclass
class Ref:
    tab: int
    el: str = ""
    frame: int | None = None
    what: str = "page"                      # page | tab | address


def page_area(hwnd):
    """Where the web page is inside Chrome's window, in real pixels."""
    if not winctl.sys.platform == "win32":
        return None
    import ctypes
    from ctypes import wintypes
    u, best = ctypes.windll.user32, []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        b = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(wintypes.HWND(h), b, 64)
        if b.value == "Chrome_RenderWidgetHostHWND" and u.IsWindowVisible(wintypes.HWND(h)):
            r = wintypes.RECT()
            u.GetWindowRect(wintypes.HWND(h), ctypes.byref(r))
            best.append((r.left, r.top, r.right, r.bottom))
        return True
    u.EnumChildWindows(wintypes.HWND(hwnd), proto(cb), 0)
    return max(best, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)


def _same_page(a, b):
    """Is the page Chrome talks about really the one in the window in front?"""
    f = lambda t: re.sub(r"^\(\d+\)\s*|\W+", "", str(t).lower())[:30]
    return bool(f(a)) and f(b).startswith(f(a)[:25]) or not f(a)


def _private(title):
    import agent
    return bool(agent.PRIVATE.search(title))


class WebUI:
    """Same as the Windows reader, but when a web page is in front, it asks the page itself."""

    def __init__(self, ui):
        self.ui, self.last = ui, None
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="web")

    def __getattr__(self, name):
        return getattr(self.ui, name)

    def _inside(self):
        import agent
        t = winctl.foreground_title()
        return on() and bool(BROWSER.search(t)) and not agent.PRIVATE.search(t)

    def snapshot(self, bounds):
        return self.pool.submit(self._snap, bounds) if self._inside() else self.ui.snapshot(bounds)

    def _snap(self, bounds):
        t0, title, hwnd = time.perf_counter(), winctl.foreground_title(), winctl.foreground_hwnd()
        d = LINK.ask("elements", 4.0)
        if not d.get("ok") or d.get("private") or not _same_page(d.get("title", ""), title) or not d.get("els"):
            return self.ui.snapshot(bounds).result(timeout=5)
        area = page_area(hwnd) or bounds and (bounds[0], bounds[1] + 90, bounds[0] + bounds[2], bounds[1] + bounds[3]) or (0, 0, d["w"], d["h"])
        k = (area[2] - area[0]) / max(1, d["w"])                # css pixels -> real pixels, zoom included
        els = []
        tabs = LINK.ask("tab_list", 2.0).get("tabs") or []
        els.append(uia.El(0, "textbox", "Address and search bar", area[0], area[1] - 40, area[2], area[1], value="", ref=Ref(d["tab"], what="address"), bar=True))
        for t in tabs[:25]:
            if t.get("title") and not _private(t["title"]):
                els.append(uia.El(0, "tab", t["title"], area[0], area[1] - 70, area[0] + 200, area[1] - 45, ref=Ref(t["id"], what="tab"), bar=True, state="selected" if t["active"] and t["id"] == d["tab"] else ""))
        for e in d["els"][:uia.MAX_ELEMENTS + 40]:
            x0, y0, x1, y1 = e["r"]
            val = e.get("value", "")
            if e.get("opts"):
                val += f" (choices: {', '.join(e['opts'])})"
            state = ", ".join(s for s in (e.get("state", ""), "" if e.get("seen") else "further down" if y0 > 0 else "further up") if s)
            els.append(uia.El(0, e["kind"], e["name"], area[0] + x0 * k, area[1] + y0 * k, area[0] + x1 * k, area[1] + y1 * k, bool(e.get("pw")), val, Ref(d["tab"], e["id"], e.get("frame")), False, state))
        for i, e in enumerate(els):
            e.id = i + 1
        return uia.UISnapshot(els, title, (time.perf_counter() - t0) * 1000, hwnd, True)

    def act(self, el, action, text="", force_mouse=False):
        if not isinstance(el.ref, Ref):
            self.last = None
            return self.ui.act(el, action, text, force_mouse)
        return self.pool.submit(self._act, el, action, text)

    def _act(self, el, action, text):
        r = el.ref
        if r.what == "tab":
            d = LINK.ask("tab_go", to=r.tab)
            return f"switched to {el.name}" if d.get("ok") else f"refused: {d.get('why')}"
        if r.what == "address":
            return go_to(text)[1] if action == "type" else "clicked the address bar"
        where = {"tab": r.tab, "frame": r.frame}
        if action == "type":
            if el.password:
                return "refused: that's a private box, type it yourself"
            d = LINK.ask("choose" if el.kind == "dropdown" and el.value else "type", el=r.el, text=text, **where)
            self.last = r if d.get("ok") else None
            return f"typed into {el.name}" if d.get("ok") else f"refused: {d.get('why')}"
        if action == "set":
            d = LINK.ask("slide", el=r.el, value=text, **where)
            return f"set {el.name} to {d.get('value')}" if d.get("ok") else f"refused: {d.get('why')}"
        if action == "right_click":
            x, y = el.center
            uia._mouse_click(x, y, right=True)
            return f"right-clicked {el.name}"
        title, box = winctl.foreground_title(), []
        import threading
        job = threading.Thread(target=lambda: box.append(LINK.ask("click", 9.0, el=r.el, double=action == "double_click" or None, **where)), daemon=True)
        job.start()
        end = time.perf_counter() + 9.5
        while job.is_alive() and time.perf_counter() < end:
            job.join(.1)
            if job.is_alive() and winctl.foreground_title() != title:
                job.join(.7)                     # another page is there: the old one can't answer any more, and doesn't have to
                break
        d = box[0] if box else {"ok": winctl.foreground_title() != title, "leaves": True, "why": "the page didn't answer in time"}
        if d.get("ok") and d.get("leaves"):
            end = time.perf_counter() + 1.5
            while winctl.foreground_title() == title and time.perf_counter() < end:
                time.sleep(.05)
        if not d.get("ok"):
            raise ValueError(str(d.get("why")))
        self.last = r if el.kind == "textbox" else None
        return f"clicked {el.name}" + ("" if d.get("changed") or d.get("open") or d.get("leaves") else " (nothing visible changed)")

    def press_enter(self):
        """Enter in the box that was just filled, wherever the keyboard is right now."""
        r, self.last = self.last, None
        d = LINK.ask("enter", 10.0, el=r.el, tab=r.tab, frame=r.frame)
        if not d.get("ok"):
            raise ValueError(str(d.get("why")))
        return "pressed enter"

    def focused(self):
        return self.pool.submit(self._focused) if self._inside() else self.ui.focused()

    def _focused(self):
        d = LINK.ask("focused", 2.0)
        if not d.get("ok") or not d.get("kind"):
            return self.ui.focused().result(timeout=2)
        return ("password", "") if d.get("pw") else (d["kind"], d.get("text", ""))

    def page_text(self, most=30000):
        return self.pool.submit(self._text, most) if self._inside() else self.ui.page_text(most)

    def _text(self, most):
        d = LINK.ask("text", 5.0)
        if d.get("ok") and len(d.get("text", "")) > 200:
            return d["text"][:most]
        return self.ui.page_text(most).result(timeout=5)


def _page_rows(question):
    """(all of the page's text, its lines, how well every line fits the question)"""
    d = LINK.ask("text", 1.5)
    text = str(d.get("text", "")) if d.get("ok") else ""
    import meaning
    q = [(w, meaning.vec(w)) for w in dict.fromkeys(meaning.tokens(question))][:14]
    rows = [r.strip()[:260] for line in text[:60000].split("\n") for r in (re.split(r"(?<=[.!?]) ", line) if len(line) > 200 else [line]) if len(r.strip()) > 2][:1500]
    seen = {}
    for r in rows:
        for w in set(meaning.tokens(r)):
            seen[w] = seen.get(w, 0) + 1

    def fits(r):
        words, total = set(meaning.tokens(r)), 0.0
        stems = {meaning.stem(w) for w in words}
        for w, v in q:
            if meaning.stem(w) in stems:
                total += 1.0 / (1 + .15 * seen.get(w, 0))
            elif v is not None:
                near = max((float(v @ x) for x in map(meaning.vec, words) if x is not None), default=0)
                total += max(0.0, near - .5) * 1.2
        return total
    return text, rows, [fits(r) for r in rows]


def passages(question, most=900):
    """The parts of the open page that have to do with your question, also from far below the edge of the screen."""
    text, rows, score = _page_rows(question)
    if len(text) < most:
        return text
    best = sorted(range(len(rows)), key=lambda i: -score[i])[:7]
    keep = sorted({j for i in best if score[i] > .25 for j in (i - 1, i, i + 1) if 0 <= j < len(rows)})      # with its neighbours: a heading, the next line
    out = ""
    for i in sorted(keep, key=lambda i: -max(score[max(0, i - 1):i + 2])):
        if len(out) + len(rows[i]) < most:
            out += rows[i] + "\n"
    chosen = set(out.split("\n"))
    return "\n".join(dict.fromkeys(rows[i] for i in keep if rows[i] in chosen))


SHOW = re.compile(r"\bshow me (?:where|that|the (?:part|place|bit))\b|\bwhere (?:does|do|is|it is|it's) .*\b(?:say|says|written|mention\w*|talk\w*)\b|\b(?:say|says|mention\w*|written) (?:anywhere|somewhere|something)\b|\bfind the (?:part|place|bit|section)\b", re.I)


def jump(question):
    """"Where does it say how to send something back?" -> goes to that line and marks it. (what stands there, or "")"""
    _text, rows, score = _page_rows(re.sub(r"\b(?:show me|find|where|does|it|say|says|anywhere|something|the part|about|written|mention\w*|page)\b", " ", question, flags=re.I))
    if not rows or max(score) < .8:
        return ""
    i = max(range(len(rows)), key=lambda i: (score[i], -i))
    d = LINK.ask("find", 4.0, text=rows[i][:120])
    if not d.get("ok"):
        return ""
    after = rows[i + 1] if i + 1 < len(rows) and len(rows[i]) < 60 and not rows[i].endswith(".") else ""
    return f"{rows[i]}{': ' if after else ''}{after}"[:260]


# ---------- tools ----------
def _host(url):
    return (urlparse(url).hostname or "").removeprefix("www.")


def go_to(where):
    """A web address as it is, everything else as a search."""
    w = str(where).strip()
    url = w if re.match(r"https?://", w, re.I) else f"https://{w}" if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", w) else f"https://www.google.com/search?q={quote_plus(w)}"
    d = LINK.ask("tab_visit", 12.0, url=url)
    return bool(d.get("ok")), f"opened {(d.get('tab') or {}).get('title') or _host(url)}" if d.get("ok") else f"refused: {d.get('why')}"


@tool("web_results", "lists the results, videos or articles on the web page, numbered", "search results links headlines what came up", group="web")
def web_results(**_):
    r = _get("results")["results"]
    return bool(r), "; ".join(f"{i}. {x['title'][:80]}" for i, x in enumerate(r[:12], 1)) or "I see no results on this page"


def _same_thing(want, title):
    """Is the page that opened really the one that was clicked? None = its title says nothing about it."""
    words = lambda t: {w for w in re.findall(r"[^\W_]{3,}", str(t).lower())} - {"the", "and", "for", "with", "youtube", "video", "new", "how"}
    a, b = words(want), words(title)
    return None if len(a) < 2 or not b else len(a & b) >= min(2, len(a) * .4)


def _sight():
    """What the page looks like in short: (address, title, how much text). Another one means something opened."""
    i = LINK.ask("info", 2.0)
    return (i.get("url"), i.get("title"), i.get("words") or 0) if i.get("ok") else None


def _went(old, wait):
    end = time.monotonic() + wait
    while True:
        now = _sight()
        if now and old and (now[:2] != old[:2] or abs(now[2] - old[2]) > 80):
            return True
        if time.monotonic() > end:
            return False
        time.sleep(.12)


def _by_mouse(x):
    """Some pages only listen to a real mouse: click the middle of it, where it is on the screen."""
    hwnd = winctl.foreground_hwnd()
    area = page_area(hwnd) if BROWSER.search(winctl.foreground_title() or "") else None
    if not area or not x.get("r"):
        return False
    k = (area[2] - area[0]) / max(1, x["w"])
    l, t, r, b = x["r"]
    px, py = area[0] + (l + min(r - l, 900) * .5) * k, area[1] + (t + b) / 2 * k
    if not (area[0] < px < area[2] and area[1] < py < area[3]):
        return False
    uia._mouse_click(px, py)
    return True


def open_nth(n=1, kind="", about="", show=None):
    """Number n of what this page lists (or the one that fits these words): counts like a person reading, scrolls on until it's there, clicks it,
    and checks that the right one opened. A click that does nothing: its address is opened directly."""
    x = _get("nth", 24.0, n=int(n), kind=kind or None, about=about or None)
    x["title"] = str(x.get("name") or "")        # ("title" is always the name of the whole page)
    print("    (counted: " + " | ".join(f"{i}. {t}" for i, t in enumerate(x["before"], 1)) + (" …" if x["at"] > len(x["before"]) else "") + ")")
    if show:
        show(x)
    sight = _sight()
    before = (sight or ("",))[0] or ""
    d = LINK.ask("click", 9.0, el=x["el"])
    if kind in ("button", "box", "checkbox", "row", "tab"):
        if not d.get("ok"):
            raise ValueError(f"no: {d.get('why')}")
        if kind == "row" and sight and not _went(sight, 1.0):          # an e-mail, a chat, a file: a click opens it
            if not _by_mouse(x) or not _went(sight, 2.0):
                raise ValueError(f"no: clicked row {x['at']}, {x['title'][:60]}, but nothing opened")
        return f"clicked {kind} number {x['at']}" + (f": {x['title'][:60]}" if x["title"] else "")
    if not x["url"]:
        return f"opened {x['title'][:80] or f'{kind} number {n}'}" if d.get("ok") else f"refused: {d.get('why')}"
    vid = (parse_qs(urlparse(x["url"]).query).get("v") or [""])[0]
    end, now, title = time.monotonic() + (3.5 if d.get("ok") else .3), "", str(d.get("title") or "")
    while time.monotonic() < end:                # did it leave the list?
        i = LINK.ask("info", 2.0)
        now, title = i.get("url") or now, i.get("title") or title
        if i.get("private") or now and now != before and (not vid or vid in now):
            break
        time.sleep(.12)
    else:
        if now == before or not now:             # the click did nothing: straight to its address
            t = LINK.ask("tab_visit", 12.0, url=x["url"])
            if not t.get("ok"):
                raise ValueError(f"no: clicked {x['title'][:60]}, but nothing opened")
            title = (t.get("tab") or {}).get("title") or title
    if not vid and _same_thing(x["title"], title) is False:
        return f"opened number {x['at']}, {x['title'][:80]} (the page is called {title[:60]})"
    return f"opened {x['title'][:80]}"


@tool("web_open_result", "opens result, video, article, product or picture number n of the page, and scrolls down for it when needed; n -1 = the last", "click first second third seventh tenth link video headline item card that one play",
      '"n":2   ("kind":"video", "picture", "button", "row", "checkbox"… when they said so; "about":"words of its title" instead of n)', group="web")
def web_open_result(n=1, about="", kind="", **_):
    kind = re.sub(r"s$", "", str(kind or "").lower().strip())
    msg = open_nth(int(n or 1), {"photo": "picture", "image": "picture", "short": "short"}.get(kind, kind if kind in ("picture", "button", "row", "checkbox", "box", "tab", "video") else ""), str(about or ""))
    return not msg.startswith("refused"), msg


@tool("web_find", "finds words on the web page, jumps there and marks them", "search in this page where does it say talk about mention scroll to", '"text":"shipping"', group="web")
def web_find(text="", **_):
    arrived()
    d = LINK.ask("find", 8.0, text=str(text)[:200])
    if not d.get("ok"):
        if there := jump(str(text)):             # the page says it in other words ("returning" -> "You can return a kettle")
            return True, f"here: {there}"
        return False, f"no: {d.get('why', 'the page did not answer')}"
    if d.get("button"):
        FOUND.update(d["button"], at=time.monotonic())
    return True, f"found it {d['count']} time{'s' if d['count'] != 1 else ''}: {d['around'][:160]}"


FOUND = {"el": "", "name": "", "at": -1e9}       # the words that were found are written on a button or link


def press_found():
    """They wanted to see what's behind it, not only where it is."""
    if time.monotonic() - FOUND["at"] > 5:
        return ""
    FOUND["at"] = -1e9
    d = LINK.ask("click", 9.0, el=FOUND["el"])
    return f"clicked {FOUND['name'][:60]}" if d.get("ok") and (d.get("changed") or d.get("leaves") or d.get("open")) else ""


@tool("web_table_to_excel", "copies a table from the web page into Excel", "put this table in a spreadsheet export data copy table", '"n":1', group="web")
def web_table_to_excel(n=1, **_):
    t = _get("tables")["tables"]
    if not t:
        return False, "there is no table on this page"
    n = max(1, min(len(t), int(n)))
    rows = t[n - 1]["rows"]
    w = max(len(r) for r in rows)
    clean = lambda c: float(c.replace(",", "")) if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d{1,15}(?:\.\d+)?", c) else ("'" + c if re.match(r"[=+@]|-\D", c) else c)      # a page must never bring a formula
    import jobs
    ok, msg = jobs.excel_ready(True)
    if not ok:
        return False, msg
    ok, msg = system.excel("table", "A1", [[clean(c) for c in r] + [""] * (w - len(r)) for r in rows])
    return ok, f"put {len(rows)} rows into Excel" if ok else msg


@tool("web_read_aloud", "reads the article on the web page out loud", "listen to this page speak voice", group="web")
def web_read_aloud(**_):
    import tools
    t = _get("text")["text"].strip()
    if not t or not tools.SAY:
        return False, "there's nothing to read" if not t else "my voice is off"
    tools.SAY(t[:4000])
    return True, "reading the page"


@tool("web_save_text", "saves the text of the web page as a text file", "keep article offline download page note", '"as":"article","where":"Desktop"', group="web")
def web_save_text(name="", where="Desktop", **_):
    d = _get("text")
    if len(d["text"]) < 50:
        return False, "there's hardly any text on this page"
    folder = _need(where or "Desktop", "folder")
    p = system._free(folder / f"{winctl.safe_name(str(name) or d.get('title', ''), 'web page')[:60]}.txt")
    url = _get("info").get("url", "")
    p.write_text(f"{d.get('title', '')}\n{url}\n\n{d['text']}", encoding="utf-8")
    _made(p, f"saving {p.name}")
    return True, f"saved the page as {p.name} in {system.short(folder)}"


@tool("web_copy_link", "copies the address of this web page", "url share link", group="web")
def web_copy_link(**_):
    import tools
    url = _get("info").get("url", "")
    tools.set_clipboard(url)
    return bool(url), "the link is copied"


def _sec(v):
    """'1:30' or 90 or '2 minutes' -> seconds"""
    s = str(v)
    if m := re.fullmatch(r"(?:(\d+):)?(\d+):(\d+)", s):
        return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
    n = float(re.search(r"-?\d+(?:\.\d+)?", s)[0])
    return n * (60 if "min" in s else 1)


@tool("web_video", "controls the video or music on the web page: play, pause, jump, speed, volume, captions", "youtube skip ahead rewind forward seconds faster slower subtitles louder start over continue stop",
      '"act":"play|pause|mute|unmute|captions","by":30,"at":"1:30","speed":1.5,"volume":60', group="web")
def web_video(act=None, by=None, at=None, speed=None, volume=None, **_):
    d = _get("media", act=act, by=_sec(by) if by not in (None, "") else None, at=_sec(at) if at not in (None, "") else None, speed=float(speed) if speed else None, volume=volume)
    t = lambda s: f"{s // 60}:{s % 60:02d}"
    return True, f"{'playing' if d['playing'] else 'paused'} at {t(d['at'])} of {t(d['of'])}" + (f", speed {d['speed']:g}" if d["speed"] != 1 else "") + (", muted" if d["muted"] else "")


REELS = re.compile(r"youtube\.com/shorts\b|tiktok\.com|instagram\.com/reels?\b|facebook\.com/reels?\b", re.I)
SHORT = {"at": -1e9}                             # when the last short video was changed


def next_short(way="down", wait=1.6):
    """Pages with short videos go on one video at a time: the arrow key, and the address shows that it worked. "" = not such a page."""
    if not on():
        return ""
    info = LINK.ask("info", 1.5)
    url = info.get("url", "")
    if not REELS.search(url):
        return ""

    def moved(seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            time.sleep(.12)
            if LINK.ask("info", 1.0).get("url", url) != url:
                return True
        return False
    import fastpath
    w = next(((h, t) for h, t in winctl.list_windows() if info.get("title") and t.startswith(info["title"][:40])), None) or fastpath.match_window("chrome", app_only=True)
    if w:
        winctl.focus_window(w[0])
    winctl.press([way])
    ok = moved(wait)
    if not ok:                                   # the page didn't have the keyboard: the wheel over it does the same
        winctl.scroll(way, 3)
        ok = moved(wait)
    SHORT["at"] = time.monotonic()
    return f"{'next' if way == 'down' else 'previous'} video" if ok else "the page didn't go on to another video"


@tool("web_scroll", "scrolls the web page up, down, to the top or the end; on YouTube Shorts, TikTok and reels: the next or previous video", "go down further bottom next short skip this one reel previous", '"to":"down|up|top|bottom"', group="web")
def web_scroll(to="down", **_):
    if str(to) in ("down", "up") and (got := next_short(str(to))):
        return not got.startswith("the page didn't"), got
    d = _get("scroll", to=str(to))
    return True, f"scrolled {to}" if d.get("moved") else "the page can't go further"


@tool("web_zoom", "makes the text and pictures of this web page bigger or smaller", "zoom larger page text size percent", '"percent":125', group="web")
def web_zoom(percent=None, by=None, **_):
    d = _get("tab_zoom", percent=float(percent) if percent else None, by=float(by) if by else None if percent else 25)
    return True, f"this page is at {d['percent']}%"


@tool("fill_form", "fills several boxes of a form on the web page at once, sends nothing", "enter my name email address application sign up details fields", '"fields":[["First name","Ali"],["City","Denver"]]', group="web")
def fill_form(fields=None, **_):
    import fastpath
    pairs = [(str(f[0]), str(f[1])) for f in fields or [] if isinstance(f, list) and len(f) == 2][:30]
    if not pairs:
        return False, "say which boxes and what goes in"
    d = _get("elements")
    if d.get("private"):
        return False, f"I don't touch {d['private']}"
    done, lost = [], []
    norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
    for label, value in pairs:
        boxes = [e for e in d["els"] if e["kind"] in ("textbox", "number", "dropdown", "checkbox", "radio") and not e.get("pw")]
        if any(norm(label) == norm(e["name"]) for e in d["els"] if e.get("pw")):
            lost.append(f"{label} (private: fill it in yourself)")
            continue
        hit = next((e for e in boxes if norm(e["name"]) == norm(label)), None) or next((e for e in boxes if norm(label) in norm(e["name"])), None)
        if not hit:
            el, _s = fastpath.match_element(label, uia.UISnapshot([uia.El(i, e["kind"], e["name"], *e["r"], ref=e) for i, e in enumerate(boxes)], "", 0))
            hit = el.ref if el else None
        if not hit:
            lost.append(label)
            continue
        if hit["kind"] in ("checkbox", "radio"):
            want = value.lower() not in ("no", "off", "false", "")
            r = LINK.ask("click", el=hit["id"], frame=hit.get("frame")) if want != ("on" in hit.get("state", "").split()) else {"ok": True}
        else:
            r = LINK.ask("choose" if hit["kind"] == "dropdown" and "opts" in hit else "type", el=hit["id"], text=value, frame=hit.get("frame"))
        (done if r.get("ok") else lost).append(label)
    return bool(done), (f"filled in {', '.join(done)}" if done else "I couldn't fill in anything") + (f". Not found: {', '.join(lost)}" if lost else "") + ". Nothing was sent" * bool(done)


AI_CHAT = re.compile(r"(?:^|\.)(?:gemini\.google\.com|chatgpt\.com|claude\.ai|copilot\.microsoft\.com|perplexity\.ai|chat\.deepseek\.com|grok\.com|chat\.mistral\.ai|poe\.com)$", re.I)


@tool("chat_send", "says something to the AI chat on the web page (Gemini, ChatGPT, Claude…), waits for its answer and gives it to you", "conversation talk to gemini chatgpt reply answer ask it back and forth chat",
      '"text":"…"   one message; use it again for the next turn of the conversation', group="web")
def chat_send(text="", **_):
    """Only for AI chats, never for people. Sends one message and waits until the answer stops growing."""
    import difflib
    text = str(text).strip()[:4000]
    info = _get("info")
    if not AI_CHAT.search(urlparse(info.get("url", "")).hostname or ""):
        return False, "this isn't an AI chat, so I don't send anything here"
    if not text:
        return False, "say what to write"
    page = lambda: LINK.ask("text", 5.0).get("text", "")
    boxes = [e for e in _get("elements")["els"] if e["kind"] == "textbox" and not e.get("pw") and not re.search(r"search", e["name"], re.I)]
    if not boxes:
        return False, "I don't see the box to write in"
    box = max(boxes, key=lambda e: (bool(e.get("multi")), e["r"][1]))
    before = page()
    _get("type", el=box["id"], text=text, replace=True)
    time.sleep(.3)
    send = next((e for e in _get("elements")["els"] if e["kind"] == "button" and re.search(r"^(?:send|submit)\b|send (?:message|prompt)", e["name"], re.I) and "disabled" not in e.get("state", "")), None)
    if send:
        _get("click", 10.0, el=send["id"])
    else:
        _get("enter", 10.0, el=box["id"])
    last, still, end = "", 0, time.monotonic() + 60
    while time.monotonic() < end:
        time.sleep(1.0)
        now = page()
        still = still + 1 if now == last and len(now) > len(before) + len(text) * .5 else 0
        last = now
        if still >= 3:
            break
    old = {x.strip() for x in before.split("\n")}
    new = [x.strip() for x in last.split("\n") if x.strip() and x.strip() not in old and difflib.SequenceMatcher(None, x.strip().lower(), text.lower()).ratio() < .9]
    return bool(new), f'said "{text[:120]}". It answered: ' + " ".join(new)[:1500] if new else "I sent it, but I see no answer yet"


# ---------- tabs ----------
def _tabs(words=""):
    ts = _get("tab_list")["tabs"]
    w = [x for x in re.findall(r"\w+", str(words).lower()) if x not in ("tab", "tabs", "the", "my", "all", "every", "of", "page", "pages", "a", "one")]
    return ts, [t for t in ts if w and all(x in f"{t['title']} {t['host']}".lower() for x in w)]


@tool("tabs_list", "tells which tabs are open", "how many tabs what pages", group="web")
def tabs_list(**_):
    ts, _h = _tabs()
    return True, f"{len(ts)} tabs: " + ", ".join("(a private page)" if _private(t["title"]) else t["title"][:35] for t in ts[:15])


@tool("tab_go", "goes to an open tab by its name or site", "switch find that tab where is", '"tab":"youtube"', group="web")
def tab_go(tab="", **_):
    _ts, hit = _tabs(tab)
    if not hit:
        return False, f"no open tab called {tab}"
    _get("tab_go", to=hit[0]["id"])
    return True, f"switched to {hit[0]['title'][:60]}"


@tool("tabs_close", "closes tabs by name or site, all others, or tabs that are open twice", "too many tabs clean duplicates close every youtube tab", '"tab":"youtube"   or "others", "duplicates"', group="web")
def tabs_close(tab="", **_):
    ts, hit = _tabs(tab)
    here = next((t for t in ts if t["id"] == LINK.ask("info").get("tab")), None)
    w = str(tab).lower()
    if "other" in w:
        if not here:
            return False, "I can't tell which tab you're on"
        hit = [t for t in ts if t["window"] == here["window"] and t["id"] != here["id"] and not t["pinned"]]
    elif "dupl" in w or "twice" in w:
        seen, hit = set(), []
        for t in sorted(ts, key=lambda t: not t["active"]):
            k = (t["title"], t["host"])
            hit += [t] if k in seen else []
            seen.add(k)
    if not hit:
        return False, "no tab is open twice" if "dupl" in w else f"no open tab called {tab}"
    if len(hit) == len(ts):
        return False, "that would close every tab and Chrome with it"
    _get("tab_close", ids=[t["id"] for t in hit])
    return True, f"closed {len(hit)} tab{'s' if len(hit) > 1 else ''}. Ctrl Shift T brings them back"


@tool("tabs_mute", "mutes the tab that makes noise, or a tab by name", "sound playing silence which tab is noisy", '"tab":"","value":"on"', group="web")
def tabs_mute(tab="", value="on", **_):
    ts, hit = _tabs(tab)
    mute = str(value).lower() not in ("off", "false", "no")
    hit = hit or [t for t in ts if (t["sound"] if mute else t["muted"])]
    if not hit:
        return False, "no tab makes sound" if mute else "no tab is muted"
    _get("tab_mute", ids=[t["id"] for t in hit], on=mute)
    return True, f"{'muted' if mute else 'sound back for'} {', '.join(t['title'][:40] for t in hit[:3])}"


@tool("tabs_group", "puts tabs of one site or topic together in a named group", "organize sort tabs collect", '"tab":"youtube","as":"Videos"', group="web")
def tabs_group(tab="", name="", **_):
    _ts, hit = _tabs(tab)
    if not hit:
        return False, f"no open tab called {tab}"
    hit = [t for t in hit if t["window"] == hit[0]["window"]]
    _get("tab_group", ids=[t["id"] for t in hit], name=str(name) or str(tab).capitalize())
    return True, f"put {len(hit)} tabs in the group {name or tab}"


@tool("tab_pin", "pins this tab so it stays, or unpins it", "keep tab fixed", '"value":"on"', group="web")
def tab_pin(value="on", **_):
    pin = str(value).lower() not in ("off", "false", "no")
    _get("tab_pin", on=pin)
    return True, "pinned this tab" if pin else "unpinned this tab"


@tool("tab_copy", "opens the same page again in a second tab", "duplicate tab", group="web")
def tab_copy(**_):
    _get("tab_copy")
    return True, "opened the page a second time"


if __name__ == "__main__":
    print("In Chrome: open chrome://extensions, turn on Developer mode, press Load unpacked and choose this folder:\n  " + str(FOLDER))
