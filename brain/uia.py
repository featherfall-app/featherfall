"""Reads the real buttons, tabs, menus, links and text boxes on your screen straight from Windows
(UI Automation, the same system screen readers use), and can press them.

Speed: one cross-process call per window, with all properties fetched in bulk ("cache request"),
on a dedicated thread, started the moment the predictor places a hold, while you're still talking.

Everything here fails safe: if Windows UI reading doesn't work, Featherfall falls back to the screenshot alone.
"""
import concurrent.futures
import os
import re
import sys
import time
from dataclasses import dataclass, field

# Windows UI Automation ids (from UIAutomationClient.h)
P_BOUNDS, P_CONTROLTYPE, P_NAME, P_ENABLED, P_OFFSCREEN, P_PASSWORD = 30001, 30003, 30005, 30010, 30022, 30019
P_VALUE = 30045
P_RANGE, P_RANGE_MIN, P_RANGE_MAX = 30047, 30049, 30050
PAT_RANGE, PAT_TEXT = 10003, 10014
P_FOCUS, P_TOGGLE, P_SELECTED, P_EXPANDED, P_ACCEL, P_ACCESS = 30008, 30086, 30079, 30070, 30006, 30007      # what screen readers say aloud
PAT_INVOKE, PAT_VALUE, PAT_EXPAND, PAT_SELECTITEM, PAT_TOGGLE = 10000, 10002, 10005, 10010, 10015
TREE_SUBTREE = 7

KINDS = {  # control type -> (short name, priority: lower = more useful to point at)
    50000: ("button", 0), 50031: ("button", 0), 50019: ("tab", 0), 50011: ("menuitem", 0),
    50005: ("link", 0), 50004: ("textbox", 0), 50002: ("checkbox", 0), 50003: ("dropdown", 0),
    50013: ("radio", 1), 50015: ("slider", 0), 50016: ("number", 0), 50030: ("document", 1), 50007: ("listitem", 1), 50024: ("treeitem", 1),
    50029: ("item", 1), 50035: ("header", 1), 50009: ("menu", 1), 50010: ("menubar", 2), 50020: ("text", 2),
}
MAX_ELEMENTS = 180
MAX_TEXT = 50


@dataclass
class El:
    id: int
    kind: str
    name: str
    left: float
    top: float
    right: float
    bottom: float
    password: bool = False
    value: str = ""                                 # what's typed in a text box (never for passwords)
    ref: object = field(default=None, repr=False)   # the live Windows element, for clicking
    bar: bool = False                               # on the taskbar, not in the window in front
    state: str = ""                                 # "on", "selected", "disabled", "cursor here", "keys Ctrl+S" …

    @property
    def center(self):
        return ((self.left + self.right) / 2, (self.top + self.bottom) / 2)


@dataclass
class UISnapshot:
    elements: list
    window: str
    ms: float
    hwnd: int = 0
    readable: bool = True          # False: this app doesn't tell Windows about its buttons
    by_id: dict = field(default_factory=dict)

    def __post_init__(self):
        self.by_id = {e.id: e for e in self.elements}

    def get(self, el_id):
        try:
            return self.by_id.get(int(el_id))
        except (TypeError, ValueError):
            return None

    def describe(self, shot, goal="") -> str:
        """Compact list for the AI: id|type|name|[ymin,xmin,ymax,xmax] in the screenshot's 0-1000 space."""
        if not self.elements:
            return ""
        lines = [f'Window in front: "{self.window}". On-screen elements read from Windows (id|type|name|box):']
        for e in relevant(self, goal, 90) if goal else self.elements:
            y0 = round((e.top - shot.top) / shot.height * 1000)
            x0 = round((e.left - shot.left) / shot.width * 1000)
            y1 = round((e.bottom - shot.top) / shot.height * 1000)
            x1 = round((e.right - shot.left) / shot.width * 1000)
            name = e.name.replace("|", "/").replace("\n", " ")[:60]
            lines.append(f"{e.id}|{e.kind}|{name}|[{y0},{x0},{y1},{x1}]")
        return "\n".join(lines)


class WindowsUI:
    """All UI Automation work happens on one dedicated thread (Windows COM rules)."""

    def __init__(self):
        self.restart()

    def restart(self):
        """Fresh reader thread (used at start, and if an app's dialog ever blocks the old one)."""
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="uia",
                                                          initializer=self._init)
        self.ready = False
        self.error = None

    # ----- setup (runs on the UI thread) -----
    def _init(self):
        try:
            import comtypes
            import comtypes.client
            try:
                comtypes.CoInitialize()
            except OSError:
                pass
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as UIA
            self.UIA = UIA
            self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
            cache = self.uia.CreateCacheRequest()
            for pid in (P_BOUNDS, P_CONTROLTYPE, P_NAME, P_ENABLED, P_OFFSCREEN, P_PASSWORD, P_VALUE, P_FOCUS, P_TOGGLE, P_SELECTED, P_EXPANDED, P_ACCEL, P_ACCESS):
                cache.AddProperty(pid)
            self.cache = cache
            self.cond = self.uia.CreateAndCondition(self.uia.ControlViewCondition,
                                                    self.uia.CreatePropertyCondition(P_OFFSCREEN, False))
            # a sheet is thousands of cells: reading them all takes seconds, and Excel itself tells us what's in them anyway
            c = self.uia.CreatePropertyCondition
            self.no_cells = self.uia.CreateAndCondition(self.cond, self.uia.CreateNotCondition(self.uia.CreateOrCondition(c(P_CONTROLTYPE, 50029), c(P_CONTROLTYPE, 50035))))
            self.ready = True
        except Exception as e:  # missing comtypes, old Windows, etc.
            self.error = f"{type(e).__name__}: {e}"

    # ----- reading -----
    def snapshot(self, screen_bounds) -> concurrent.futures.Future:
        return self.pool.submit(self._snapshot, screen_bounds)

    def window(self, hwnd, screen_bounds) -> concurrent.futures.Future:
        """What's in another window than the one in front (for dragging something from one to the other)."""
        return self.pool.submit(self._snapshot, screen_bounds, hwnd)

    def _snapshot(self, screen_bounds, only=0):
        t = time.perf_counter()
        if not self.ready:
            return UISnapshot([], "", 0.0)
        import ctypes
        user32 = ctypes.windll.user32
        sl, st, sw, sh = screen_bounds
        roots, title = [], ""
        fg = only or user32.GetForegroundWindow()
        if fg:
            roots.append(fg)
        try:
            import winctl
            roots += [] if only else winctl.popups_of(fg)        # open menus, dropdowns, dialogs
        except Exception:
            pass
        tray = user32.FindWindowW("Shell_TrayWnd", None)
        if tray and tray != fg and not only:
            roots.append(tray)
        found, own = [], 0
        for hwnd in roots:
            try:
                root = self.uia.ElementFromHandle(hwnd)
                if hwnd == fg:
                    title = root.CurrentName or ""
                sheet = hwnd == fg and title.rstrip().endswith("Excel")
                arr = root.FindAllBuildCache(TREE_SUBTREE, self.no_cells if sheet else self.cond, self.cache)
            except Exception:
                continue
            for i in range(min(arr.Length, 4000)):
                try:
                    e = arr.GetElement(i)
                    kind = KINDS.get(e.CachedControlType)
                    if not kind:
                        continue
                    name = (e.CachedName or "").strip()
                    if not name and kind[0] not in ("textbox", "document"):
                        continue
                    r = e.CachedBoundingRectangle
                    if r.right - r.left < 4 or r.bottom - r.top < 4:
                        continue
                    if r.right < sl or r.bottom < st or r.left > sl + sw or r.top > st + sh:
                        continue   # not on the main screen
                    pw = bool(e.GetCachedPropertyValue(P_PASSWORD))
                    val = ""
                    if kind[0] in ("textbox", "dropdown", "document") and not pw:
                        val = str(e.GetCachedPropertyValue(P_VALUE) or "")
                        val = f"…{val[-280:]}" if len(val) > 280 else val
                    found.append((kind[1], kind[0], name or "(empty)", r.left, r.top, r.right, r.bottom, pw, val, e, hwnd == tray, _state(e, kind[0])))
                    own += hwnd != tray
                except Exception:
                    continue
        return UISnapshot(_pick(found), title, (time.perf_counter() - t) * 1000, fg or 0, own >= 3)

    def names_deep(self) -> concurrent.futures.Future:
        """Every switch, list and slider of the window in front, also out of sight (for checkup.py)."""
        def look():
            import ctypes
            out = []
            arr = self.uia.ElementFromHandle(ctypes.windll.user32.GetForegroundWindow()).FindAllBuildCache(TREE_SUBTREE, self.uia.ControlViewCondition, self.cache)
            for i in range(min(arr.Length, 4000)):
                try:
                    e = arr.GetElement(i)
                    kind = (KINDS.get(e.CachedControlType) or ("",))[0]
                    n, st = (e.CachedName or "").strip()[:80], _state(e, kind)
                    if n and "@" not in n and (kind in ("dropdown", "slider", "checkbox", "radio") or kind == "button" and not re.match(r"Vertical |Horizontal |Back$|Open Nav|\w+ Settings$", n)):
                        out.append(f"{kind}:{n}" + (f" [{st}]" if st else ""))
                except Exception:
                    continue
            return list(dict.fromkeys(out))
        return self.pool.submit(look)

    def find_deep(self, names, kinds, expand=False) -> concurrent.futures.Future:
        """One control of the window in front by its name, also when it's scrolled out of sight. expand = open the folded parts first."""
        return self.pool.submit(self._deep, names, kinds, expand)

    def _deep(self, names, kinds, expand):
        import ctypes
        flat = lambda s: re.sub(r"\W+", " ", (s or "").lower()).strip()
        want, hwnd = [flat(n) for n in names], ctypes.windll.user32.GetForegroundWindow()
        root = self.uia.ElementFromHandle(hwnd)
        if expand:
            arr = root.FindAllBuildCache(TREE_SUBTREE, self.uia.ControlViewCondition, self.cache)
            opened = 0
            for i in range(min(arr.Length, 3000)):
                e = arr.GetElement(i)
                try:
                    if e.CachedControlType not in (50000, 50026) or e.GetCachedPropertyValue(P_EXPANDED) != 0 or re.search(r"navigation|search|menu|profile|account", e.CachedName or "", re.I):
                        continue
                    p = e.GetCurrentPattern(PAT_EXPAND)
                    if p:
                        p.QueryInterface(self.UIA.IUIAutomationExpandCollapsePattern).Expand()
                        opened += 1
                except Exception:
                    continue
                if opened >= 12:
                    break
            if not opened:
                return None
            time.sleep(.5)
        arr = root.FindAllBuildCache(TREE_SUBTREE, self.uia.ControlViewCondition, self.cache)
        found = []
        for i in range(min(arr.Length, 4000)):
            e = arr.GetElement(i)
            try:
                kind = (KINDS.get(e.CachedControlType) or ("",))[0]
                n = flat(e.CachedName)
                if kind not in kinds or not n:
                    continue
                rank = min((0 if n == w else 1 if n.startswith(w) else 2 if w in n else 9) * 10 + k for k, w in enumerate(want))
                if rank < 30:
                    found.append((rank * 10 + kinds.index(kind), i, e, kind))
            except Exception:
                continue
        for _r, _i, e, kind in sorted(found, key=lambda f: f[:2]):
            state = _state(e, kind)
            if "switch" in kinds and not re.search(r"\b(?:on|off)\b", state):
                continue                         # the page's title has the same name as its switch: that's not it
            try:
                p = e.GetCurrentPattern(10017)
                if p:
                    p.QueryInterface(self.UIA.IUIAutomationScrollItemPattern).ScrollIntoView()
                    time.sleep(.1)
            except Exception:
                pass
            val = ""
            if kind == "dropdown":
                try:
                    p = e.GetCurrentPattern(10001).QueryInterface(self.UIA.IUIAutomationSelectionPattern).GetCurrentSelection()
                    val = p.GetElement(0).CurrentName if p.Length else ""
                except Exception:
                    pass
            r = e.CurrentBoundingRectangle
            return El(0, kind, (e.CachedName or "").strip(), r.left, r.top, r.right, r.bottom, value=val or "", ref=e, state=state)
        return None

    # ----- acting -----
    def act(self, el: El, action: str, text: str = "", force_mouse: bool = False) -> concurrent.futures.Future:
        return self.pool.submit(self._act, el, action, text, force_mouse)

    def focused_is_password(self) -> concurrent.futures.Future:
        def check():
            try:
                return bool(self.uia.GetFocusedElement().CurrentIsPassword)
            except Exception:
                return False
        return self.pool.submit(check)

    def focused(self) -> concurrent.futures.Future:
        """(kind, text) of the box with the cursor. ("", "") when Windows doesn't say. Never for passwords."""
        def look():
            try:
                e = self.uia.GetFocusedElement()
                if e.CurrentIsPassword:
                    return "password", ""
                kind = (KINDS.get(e.CurrentControlType) or ("",))[0]
                try:
                    p = e.GetCurrentPattern(PAT_TEXT)
                    if p:
                        return kind, p.QueryInterface(self.UIA.IUIAutomationTextPattern).DocumentRange.GetText(20000) or ""
                except Exception:
                    pass
                return kind, str(e.GetCurrentPropertyValue(P_VALUE) or "")
            except Exception:
                return "", ""
        return self.pool.submit(look)

    def page_text(self, most=30000) -> concurrent.futures.Future:
        """All the text of the page or document in front, also what's scrolled away. Read through Windows, no picture."""
        def look():
            import ctypes
            try:
                root = self.uia.ElementFromHandle(ctypes.windll.user32.GetForegroundWindow())
                docs = root.FindAll(TREE_SUBTREE, self.uia.CreatePropertyCondition(P_CONTROLTYPE, 50030))
                best = ""
                for i in range(min(docs.Length, 6)):
                    try:
                        p = docs.GetElement(i).GetCurrentPattern(PAT_TEXT)
                        t = p.QueryInterface(self.UIA.IUIAutomationTextPattern).DocumentRange.GetText(most) if p else ""
                    except Exception:
                        t = ""
                    best = t if len(t or "") > len(best) else best
                return best
            except Exception:
                return ""
        return self.pool.submit(look)

    def under(self, x, y) -> concurrent.futures.Future:
        """Exactly what is under the mouse, asked from Windows itself (works even when the page has thousands of buttons)."""
        def look():
            try:
                from ctypes import wintypes
                e = self.uia.ElementFromPoint(wintypes.POINT(int(x), int(y)))
                walk, group = self.uia.ControlViewWalker, ""
                for _ in range(5):               # an icon inside a button has no name of its own: go up until something has
                    if not e:                    # nothing there (empty desktop, or the edge of a window)
                        return None
                    name, kind = (e.CurrentName or "").strip(), KINDS.get(e.CurrentControlType)
                    if name and kind and kind[0] != "text" or name and e.CurrentControlType == 50020:
                        r = e.CurrentBoundingRectangle
                        try:
                            tip = (e.CurrentHelpText or "").strip()
                            up = walk.GetParentElement(e)
                            for _ in range(3):
                                if not up or group:
                                    break
                                n = (up.CurrentName or "").strip()
                                group = n if n and n != name and len(n) < 60 else ""
                                up = walk.GetParentElement(up)
                        except Exception:
                            tip = ""
                        if name in ("Featherfall overlay", "Featherfall"):
                            return None
                        return El(0, kind[0] if kind else "item", name[:120], r.left, r.top, r.right, r.bottom,
                                  value=" · ".join(filter(None, (tip[:160], f"in {group}" if group else ""))))
                    e = walk.GetParentElement(e)
            except Exception as err:
                print(f"  (Windows couldn't say what's under the mouse: {str(err)[:80]})")
            return None
        return self.pool.submit(look)

    def names_under(self, x, y) -> concurrent.futures.Future:
        """Every name from the thing under the mouse up to its window: one of them is the file's name."""
        def look():
            out = []
            try:
                from ctypes import wintypes
                e, walk = self.uia.ElementFromPoint(wintypes.POINT(int(x), int(y))), self.uia.ControlViewWalker
                for _ in range(6):
                    if not e:
                        break
                    out.append((e.CurrentName or "").strip())
                    try:
                        out.append(str(e.GetCurrentPropertyValue(P_VALUE) or "").strip())
                    except Exception:
                        pass
                    e = walk.GetParentElement(e)
            except Exception as err:
                print(f"  (couldn't read what's under the mouse: {str(err)[:80]})")
            return [n for n in out if n]
        return self.pool.submit(look)

    def _act(self, el, action, text, force_mouse=False):
        e = el.ref
        if e is not None:                        # it may have moved since we looked
            try:
                r = e.CurrentBoundingRectangle
                if r.right - r.left > 3 and r.bottom - r.top > 3:
                    el.left, el.top, el.right, el.bottom = r.left, r.top, r.right, r.bottom
            except Exception:
                pass
        if action in ("double_click", "right_click"):
            _mouse_click(*el.center, right=action == "right_click", count=2 if action == "double_click" else 1)
            return f"{action.replace('_', '-')}ed {el.name}"
        if action == "click" and force_mouse:
            _mouse_click(*el.center)
            return f"clicked {el.name}"
        if action == "click":
            for pid, iface, method in ((PAT_INVOKE, "IUIAutomationInvokePattern", "Invoke"),
                                       (PAT_SELECTITEM, "IUIAutomationSelectionItemPattern", "Select"),
                                       (PAT_TOGGLE, "IUIAutomationTogglePattern", "Toggle"),
                                       (PAT_EXPAND, "IUIAutomationExpandCollapsePattern", "Expand")):
                try:
                    p = e.GetCurrentPattern(pid)
                    if p:
                        getattr(p.QueryInterface(getattr(self.UIA, iface)), method)()
                        return f"pressed {el.name}"
                except Exception:
                    continue
            _mouse_click(*el.center)
            return f"clicked {el.name}"
        if action == "set":                      # a slider or a number box: straight to the value, no dragging
            value = float(text)
            try:
                p = e.GetCurrentPattern(PAT_RANGE)
                if p:
                    p = p.QueryInterface(self.UIA.IUIAutomationRangeValuePattern)
                    low, high = p.CurrentMinimum, p.CurrentMaximum
                    if not low <= value <= high:
                        return f"refused: {el.name} goes from {low:g} to {high:g}"
                    p.SetValue(value)
                    time.sleep(0.1)
                    return f"set {el.name} to {p.CurrentValue:g} (range {low:g} to {high:g})"
            except Exception:
                pass
            try:
                p = e.GetCurrentPattern(PAT_VALUE)
                if p:
                    p.QueryInterface(self.UIA.IUIAutomationValuePattern).SetValue(f"{value:g}")
                    return f"set {el.name} to {value:g}"
            except Exception:
                pass
            return f"refused: {el.name} can't be set directly"
        if action == "type":
            if el.password:
                return "refused: that's a password box, type it yourself"
            try:
                # Only for one-line boxes: SetValue REPLACES everything, which would wipe a document.
                p = e.GetCurrentPattern(PAT_VALUE) if el.kind == "textbox" else None
                if p:
                    p.QueryInterface(self.UIA.IUIAutomationValuePattern).SetValue(text)
                    return f"typed into {el.name}"
            except Exception:
                pass
            try:
                e.SetFocus()
            except Exception:
                _mouse_click(*el.center)
            import winctl
            time.sleep(0.05)
            winctl.type_text(text)
            if el.kind == "document" and len(text) >= 16:       # check that every letter arrived
                time.sleep(0.12)
                try:
                    now = str(e.GetCurrentPropertyValue(P_VALUE) or "")
                except Exception:
                    now = ""
                flat = lambda s: re.sub(r"\s+", "", s)
                if now and flat(text) not in flat(now):
                    winctl.press(["ctrl", "z"])
                    time.sleep(0.1)
                    winctl.type_slowly(text, 0.018)
                    return f"typed into {el.name} (second try, slowly)"
            return f"typed into {el.name}"
        return "unknown action"


def _state(e, kind):
    """What a screen reader would add after the name."""
    out = []

    def get(p):
        try:
            return e.GetCachedPropertyValue(p)
        except Exception:
            return None
    if get(P_ENABLED) is False:
        out.append("disabled")
    if kind in ("button", "checkbox", "menuitem", "listitem"):
        t = get(P_TOGGLE)
        if t in (0, 1) and not isinstance(t, bool):          # 2 = it isn't a switch
            out.append("on" if t else "off")
    if kind in ("tab", "listitem", "treeitem", "radio", "menuitem") and get(P_SELECTED) is True:
        out.append("selected")
    if kind in ("dropdown", "menuitem", "button", "treeitem") and get(P_EXPANDED) == 1:
        out.append("open")
    if get(P_FOCUS) is True:
        out.append("cursor here")
    keys = get(P_ACCEL)
    if isinstance(keys, str) and 1 < len(keys) < 20:
        out.append("keys " + keys)
    return ", ".join(out)


def _pick(found):
    """Most useful elements first, capped, then numbered in reading order (top-left to bottom-right)."""
    seen, picked, texts = set(), [], 0
    for pri, kind, name, l, t, r, b, pw, val, ref, *bar in sorted(found, key=lambda f: f[0]):
        key = (kind, name, round(l / 8), round(t / 8))
        if key in seen:
            continue
        if kind == "text":
            if texts >= MAX_TEXT:
                continue
            texts += 1
        seen.add(key)
        picked.append((kind, name, l, t, r, b, pw, val, ref, bool(bar and bar[0]), bar[1] if len(bar) > 1 else ""))
        if len(picked) >= MAX_ELEMENTS:
            break
    picked.sort(key=lambda p: (round(p[3] / 20), p[2]))
    return [El(i + 1, *p) for i, p in enumerate(picked)]


COMMON_WORDS = set("the a an to of and or in on at for with my me i it is this that can you please then".split())


def relevant(snap, goal: str, limit: int = 80) -> list:
    """Context engineering: send the AI only what matters for this request. Fewer words = faster, cheaper and more accurate."""
    want = {w for w in re.findall(r"[a-z0-9]{2,}", goal.lower()) if w not in COMMON_WORDS}
    stems = {w[:5] for w in want}
    scored, texts = [], 0
    for e in snap.elements:
        words = re.findall(r"[a-z0-9]{2,}", e.name.lower())
        hit = sum(w in want or w[:5] in stems for w in words)
        s = 3 * min(hit, 3) + {"textbox": 4, "document": 5, "button": 2, "tab": 1.5, "menuitem": 2, "link": 1.2, "checkbox": 2, "dropdown": 2,
                               "radio": 2, "slider": 3, "number": 3, "listitem": 1.5, "treeitem": 1.5}.get(e.kind, 0.5)
        if e.bar:
            if not hit:
                continue                     # taskbar icons only when you mention them
            s -= 1
        if len(e.name) > 70:
            s -= 0.5
        scored.append((s, -e.id, e))
    scored.sort(reverse=True, key=lambda x: x[:2])
    out = []
    for s, _, e in scored:
        if e.kind == "text":
            texts += 1
            if texts > 18 and s < 3:
                continue
        out.append(e)
        if len(out) >= limit:
            break
    return sorted(out, key=lambda e: e.id)


def _mouse_click(x, y, right=False, count=1):
    from pynput.mouse import Button, Controller
    m = Controller()
    m.position = (int(x), int(y))
    time.sleep(0.03)
    m.click(Button.right if right else Button.left, count)


def _mouse_drag(a, b, steps=24):
    """Press at a, glide to b, let go: erasing, drawing, selecting, moving."""
    from pynput.mouse import Button, Controller
    m = Controller()
    m.position = (int(a[0]), int(a[1]))
    time.sleep(0.05)
    m.press(Button.left)
    for i in range(1, steps + 1):
        m.position = (int(a[0] + (b[0] - a[0]) * i / steps), int(a[1] + (b[1] - a[1]) * i / steps))
        time.sleep(0.008)
    m.release(Button.left)


class FakeUI:
    """A pretend Windows screen, for testing on machines without Windows."""

    def __init__(self):
        self.ready, self.error, self.done = True, None, []

    def snapshot(self, screen_bounds):
        sl, st, sw, sh = screen_bounds
        els = [El(1, "tab", "YouTube", sl + 0.05 * sw, st + 0.01 * sh, sl + 0.18 * sw, st + 0.05 * sh),
               El(2, "button", "Save", sl + 0.70 * sw, st + 0.10 * sh, sl + 0.76 * sw, st + 0.15 * sh),
               El(3, "textbox", "Search", sl + 0.30 * sw, st + 0.10 * sh, sl + 0.60 * sw, st + 0.15 * sh),
               El(4, "button", "Start", sl + 0.005 * sw, st + 0.955 * sh, sl + 0.03 * sw, st + 0.995 * sh)]
        f = concurrent.futures.Future()
        f.set_result(UISnapshot(els, "Test window", 1.0))
        return f

    def act(self, el, action, text="", force_mouse=False):
        self.done.append((action, el.name, text, force_mouse))
        f = concurrent.futures.Future()
        f.set_result(f"(test) {action} {el.name}")
        return f

    def focused_is_password(self):
        f = concurrent.futures.Future()
        f.set_result(False)
        return f


READER = None        # the reader in use, for whoever needs to ask "what's under the mouse?"


def make_ui():
    global READER
    if os.environ.get("FEATHERFALL_FAKE_UI"):
        READER = FakeUI()
    elif sys.platform == "win32":
        READER = WindowsUI()
    return READER


def set_dpi_aware():
    """So Windows reports real pixel positions (matches the screenshot and the overlay)."""
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
