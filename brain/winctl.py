"""Direct Windows control: keyboard shortcuts, media keys, windows (switch/minimize/maximize/close), scrolling.
All instant, no AI. Each function returns a short description of what it did."""
import ctypes
import sys
import re
import time

WIN = sys.platform == "win32"
# A browser is known by the END of its window title: "Ledger" and "Operations.xlsx - Excel" are none
BROWSER = re.compile(r"\b(?:chrome|chromium|edge|firefox|brave|opera|vivaldi)\W*$", re.I)

# spoken name -> keys (pynput Key names or single characters)
SHORTCUTS = {
    "copy": ["ctrl", "c"], "paste": ["ctrl", "v"], "cut": ["ctrl", "x"], "undo": ["ctrl", "z"],
    "redo": ["ctrl", "y"], "select all": ["ctrl", "a"], "save": ["ctrl", "s"], "find": ["ctrl", "f"],
    "new tab": ["ctrl", "t"], "close tab": ["ctrl", "w"], "reopen tab": ["ctrl", "shift", "t"],
    "next tab": ["ctrl", "tab"], "previous tab": ["ctrl", "shift", "tab"], "refresh": ["f5"], "reload": ["f5"],
    "go back": ["alt", "left"], "back": ["alt", "left"], "go forward": ["alt", "right"], "forward": ["alt", "right"],
    "new window": ["ctrl", "n"], "zoom in": ["ctrl", "="], "zoom out": ["ctrl", "-"], "print": ["ctrl", "p"],
    "press enter": ["enter"], "enter": ["enter"], "press escape": ["esc"], "escape": ["esc"],
    "press tab": ["tab"], "show desktop": ["cmd", "d"], "task view": ["cmd", "tab"],
    "switch window": ["alt", "tab"], "minimize everything": ["cmd", "d"], "minimize all": ["cmd", "d"],
    "minimize all windows": ["cmd", "d"], "full screen": ["f11"], "fullscreen": ["f11"], "next slide": ["right"],
    "start menu": ["cmd"], "file explorer": ["cmd", "e"], "delete word": ["ctrl", "backspace"], "screenshot": ["cmd", "shift", "s"], "address bar": ["ctrl", "l"], "lock": ["cmd", "l"],
    "volume up": ["media_volume_up"] * 3, "volume down": ["media_volume_down"] * 3, "mute": ["media_volume_mute"],
    "unmute": ["media_volume_mute"], "play": ["media_play_pause"], "pause": ["media_play_pause"],
    "next song": ["media_next"], "previous song": ["media_previous"],
}


def press(keys):
    if [str(k).lower() for k in keys] == ["ctrl", "w"]:
        CLOSED.update(at=time.monotonic(), title=foreground_title())
    from pynput.keyboard import Controller, Key
    kb = Controller()
    if keys and all(k.startswith("media_") for k in keys):
        for k in keys:                       # media keys: tap one after another
            kb.tap(getattr(Key, k))
        return "+".join(keys)
    resolved = [getattr(Key, k) if len(k) > 1 and hasattr(Key, k) else k for k in keys]
    for k in resolved:
        kb.press(k)
    for k in reversed(resolved):
        kb.release(k)
    return "+".join(keys)


def _clipboard():
    """Clipboard functions with 64-bit-safe types."""
    from ctypes import wintypes
    u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    u.OpenClipboard.argtypes, u.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
    u.GetClipboardData.argtypes, u.GetClipboardData.restype = [wintypes.UINT], ctypes.c_void_p
    u.SetClipboardData.argtypes, u.SetClipboardData.restype = [wintypes.UINT, ctypes.c_void_p], ctypes.c_void_p
    u.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    u.RegisterClipboardFormatW.argtypes, u.RegisterClipboardFormatW.restype = [wintypes.LPCWSTR], wintypes.UINT
    k.GlobalAlloc.argtypes, k.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], ctypes.c_void_p
    k.GlobalLock.argtypes, k.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    return u, k


def _open_clipboard(u):
    for _ in range(20):                      # another app may be using it for a moment
        if u.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def _put(u, k, fmt, data: bytes):
    h = k.GlobalAlloc(0x0002, len(data))
    p = k.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    k.GlobalUnlock(h)
    u.SetClipboardData(fmt, h)


def paste_text(text) -> bool:
    """Insert text all at once, then give you your clipboard back. False = couldn't (caller types it instead)."""
    if not WIN:
        return False
    try:
        u, k = _clipboard()
        if not _open_clipboard(u):
            return False
        old = None
        try:
            if u.CountClipboardFormats() and not u.IsClipboardFormatAvailable(13):
                return False                 # you copied a picture or files: don't destroy that
            if u.IsClipboardFormatAvailable(13):
                p = k.GlobalLock(h := u.GetClipboardData(13))
                old = ctypes.wstring_at(p) if p else None
                k.GlobalUnlock(h)
            u.EmptyClipboard()
            _put(u, k, 13, (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le"))
            _put(u, k, u.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0")   # keep it out of Win+V history
        finally:
            u.CloseClipboard()
        press(["ctrl", "v"])
        time.sleep(0.25)
        if _open_clipboard(u):
            try:
                u.EmptyClipboard()
                if old is not None:
                    _put(u, k, 13, (old + "\0").encode("utf-16-le"))
            finally:
                u.CloseClipboard()
        return True
    except Exception as e:
        print(f"  (paste didn't work, typing instead: {str(e)[:80]})")
        return False


def type_slowly(text, gap=0.012):
    """Windows 11 Notepad drops letters when they come too fast, so leave a tiny gap."""
    from pynput.keyboard import Controller, Key
    kb = Controller()
    for ch in text:
        kb.tap(Key.enter) if ch == "\n" else kb.type(ch)
        time.sleep(gap)


def stroke(points):
    """One line with the left button held, through these screen points. Used in Paint only."""
    from pynput.mouse import Button, Controller
    m = Controller()
    m.position = tuple(int(v) for v in points[0])
    time.sleep(0.02)
    m.press(Button.left)
    try:
        time.sleep(0.015)
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 14))
            for i in range(1, n + 1):
                m.position = (int(x0 + (x1 - x0) * i / n), int(y0 + (y1 - y0) * i / n))
                time.sleep(0.004)
    finally:
        m.release(Button.left)
    time.sleep(0.015)


def backspace(n):
    """Take back what was just typed."""
    from pynput.keyboard import Controller, Key
    kb = Controller()
    for _ in range(min(int(n), 1500)):
        kb.press(Key.backspace)
        kb.release(Key.backspace)
        time.sleep(0.002)


def insert(text, calm=False):
    """Dictated text, in any app. calm = a document, where Enter is just a new line; elsewhere a new line is Shift+Enter, so a chat never sends."""
    for i, line in enumerate(text.split("\n")):
        if i:
            press(["enter"] if calm else ["shift", "enter"])
            time.sleep(0.03)
        if line and (len(line) < 40 or not paste_text(line)):
            type_slowly(line)


def type_text(text):
    if len(text) < 16 or not paste_text(text):
        type_slowly(text)
    return f'typed "{text[:40]}"'




def scroll(direction, amount=5):
    """Windows scrolls whatever is under the mouse. If yours is on the tabs or another window, aim at the page for a moment."""
    from pynput.mouse import Controller
    m, back = Controller(), None
    try:
        spot = scroll_spot(pointer(), window_rect(foreground_hwnd())) if WIN else None
        if spot:
            back, m.position = m.position, spot
            time.sleep(0.03)
    except Exception:
        back = None
    m.scroll(0, amount if direction == "up" else -amount)
    if back:
        time.sleep(0.06)
        m.position = back
    return f"scrolled {direction}"


def window_rect(h):
    from ctypes import wintypes
    r = wintypes.RECT()
    return (r.left, r.top, r.right, r.bottom) if h and _user32().GetWindowRect(wintypes.HWND(h), ctypes.byref(r)) else None


def scroll_spot(mouse, rect):
    """Where the mouse must be so the page scrolls, or None if it's already over the page."""
    if not mouse or not rect:
        return None
    l, t, r, b = rect
    w, h = r - l, b - t
    if w < 200 or h < 200:
        return None
    if l + 8 < mouse[0] < r - 8 and t + max(130, .14 * h) < mouse[1] < b - 30:
        return None
    return int(l + w * .5), int(t + h * .6)


# ---------- windows ----------

def _user32():
    return ctypes.windll.user32


def foreground_hwnd():
    return _user32().GetForegroundWindow() if WIN else 0


def popups_of(hwnd):
    """Menus, dropdowns and dialogs of the same app that float above its main window."""
    if not WIN or not hwnd:
        return []
    from ctypes import wintypes
    u = _user32()

    def pid(h):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(p))
        return p.value

    mine, out = pid(hwnd), []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        if h == hwnd:
            return False                 # windows come front to back: everything after this is behind
        if u.IsWindowVisible(wintypes.HWND(h)) and pid(h) == mine:
            out.append(h)
        return len(out) < 4

    u.EnumWindows(proto(cb), 0)
    return out


def foreground_title():
    if not WIN:
        return ""
    u = _user32()
    h = u.GetForegroundWindow()
    n = u.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(h, buf, n + 1)
    return buf.value


def hidden(h):
    """Windows keeps closed Store apps (Calculator, Settings) around as invisible ghosts: "visible", but nothing on screen."""
    try:
        from ctypes import wintypes
        v = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(v), 4)       # DWMWA_CLOAKED
        return bool(v.value)
    except Exception:
        return False


def list_windows():
    """[(hwnd, title)] of visible top-level windows."""
    if not WIN:
        return []
    u = _user32()
    out = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        if u.IsWindowVisible(h) and not hidden(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, buf, n + 1)
                if buf.value not in ("Program Manager", "Featherfall overlay", "Featherfall"):
                    out.append((h, buf.value))
        return True

    u.EnumWindows(proto(cb), 0)
    return out


def focus_window(hwnd):
    u = _user32()
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)               # restore if minimized
    # Windows only lets the active app change focus; a quick Alt tap makes the request allowed.
    from pynput.keyboard import Controller, Key
    kb = Controller()
    kb.press(Key.alt)
    kb.release(Key.alt)
    u.SetForegroundWindow(hwnd)
    for again in (False, True):
        end = time.time() + 0.35
        while time.time() < end:
            if u.GetForegroundWindow() == hwnd:
                return True
            time.sleep(0.02)
        if not again:                       # Windows only blinked it in the taskbar: minimizing and restoring always works
            u.ShowWindow(hwnd, 6)
            u.ShowWindow(hwnd, 9)
            u.SetForegroundWindow(hwnd)
    return u.GetForegroundWindow() == hwnd


WINDOW_OPS = {"minimize": "minimized", "maximize": "maximized", "restore": "restored", "close": "closed",
              "left": "moved left", "right": "moved right", "focus": "switched to", "top": "moved up", "bottom": "moved down",
              "top left": "moved to the top left", "top right": "moved to the top right", "center": "centered",
              "bottom left": "moved to the bottom left", "bottom right": "moved to the bottom right"}
# part of the screen: x, y, width, height
AREAS = {"left": (0, 0, .5, 1), "right": (.5, 0, .5, 1), "top": (0, 0, 1, .5), "bottom": (0, .5, 1, .5), "center": (.15, .1, .7, .8),
         "top left": (0, 0, .5, .5), "top right": (.5, 0, .5, .5), "bottom left": (0, .5, .5, .5), "bottom right": (.5, .5, .5, .5)}
CLOSED = {"at": -1e9, "title": ""}      # the last window or tab that was closed: "undo that" is about this, not about something older
_UNDO = []      # [(time, hwnd, how the window was)] so "undo that" can put it back


class _Placement(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint), ("flags", ctypes.c_uint), ("show", ctypes.c_uint), ("pts", ctypes.c_long * 4),
                ("rect", ctypes.c_long * 4)]


def _remember(h):
    from ctypes import wintypes
    p = _Placement()
    p.length = ctypes.sizeof(p)
    if _user32().GetWindowPlacement(wintypes.HWND(h), ctypes.byref(p)):
        _UNDO.append((time.monotonic(), h, p))
        del _UNDO[:-10]


def can_undo(seconds=180):
    return bool(_UNDO) and time.monotonic() - _UNDO[-1][0] < seconds or bool(SHOWN["desktop"]) and time.monotonic() - SHOWN["desktop"] < seconds


SHOWN = {"desktop": 0.0}


def undo_window():
    from ctypes import wintypes
    if SHOWN["desktop"] and (not _UNDO or SHOWN["desktop"] > _UNDO[-1][0]):        # everything was minimized: the same keys bring it all back
        SHOWN["desktop"] = 0.0
        press(SHORTCUTS["show desktop"])
        return "brought all windows back"
    _, h, p = _UNDO.pop()
    _user32().SetWindowPlacement(wintypes.HWND(h), ctypes.byref(p))
    focus_window(h)
    return "put the window back"


def covers_screen(h=None):
    """Is the window in front in real full screen (no taskbar)?"""
    from ctypes import wintypes
    u = _user32()
    r = wintypes.RECT()
    u.GetWindowRect(wintypes.HWND(h or u.GetForegroundWindow()), ctypes.byref(r))
    return r.left <= 0 and r.top <= 0 and r.right >= u.GetSystemMetrics(0) and r.bottom >= u.GetSystemMetrics(1) and not u.IsZoomed(
        wintypes.HWND(h or u.GetForegroundWindow()))


def leave_full_screen():
    if covers_screen():
        press(["esc"])                       # videos
        time.sleep(0.45)
        if covers_screen():
            press(["f11"])                   # browsers
        return "left full screen"
    return window_op("restore")


def minimized(h):
    return bool(_user32().IsIconic(h)) if WIN else False


def _border(h):
    """How much wider the window is than what you see: (left, top, right, bottom)."""
    from ctypes import wintypes
    seen, full = wintypes.RECT(), wintypes.RECT()
    try:
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 9, ctypes.byref(seen), ctypes.sizeof(seen)) == 0 and _user32().GetWindowRect(wintypes.HWND(h), ctypes.byref(full)):
            b = (seen.left - full.left, seen.top - full.top, full.right - seen.right, full.bottom - seen.bottom)
            if all(-1 <= v <= 40 for v in b):
                return b
    except Exception:
        pass
    return 7, 0, 7, 7


def fit(h, area):
    """Put the window there and look whether it really is there (some apps have a smallest size)."""
    window_op(area, h)
    if not WIN:
        return True
    from ctypes import wintypes
    w = wintypes.RECT()
    _user32().SystemParametersInfoW(0x0030, 0, ctypes.byref(w), 0)
    ax, ay, _, _ = AREAS[area]
    r = window_rect(h)
    return bool(r) and abs(r[0] - (w.left + (w.right - w.left) * ax)) < 60 and abs(r[1] - (w.top + (w.bottom - w.top) * ay)) < 60


def window_op(op, hwnd=None):
    """Any window (default: the one in front): minimize, maximize, restore, close, left/right half, focus."""
    from ctypes import wintypes
    u = _user32()
    h = hwnd or u.GetForegroundWindow()
    if op not in ("focus", "close"):
        _remember(h)
    if op == "focus":
        focus_window(h)
    elif op == "close":
        n = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(wintypes.HWND(h), n, 200)
        CLOSED.update(at=time.monotonic(), title=n.value)
        u.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)      # WM_CLOSE: the app still asks to save if needed
    elif op in AREAS:
        area = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)       # the desktop without the taskbar
        fw, fh = area.right - area.left, area.bottom - area.top
        ax, ay, aw, ah = AREAS[op]
        if not hwnd or u.GetForegroundWindow() != h:
            focus_window(h)
        u.ShowWindow(wintypes.HWND(h), 9)
        want = (area.left + round(fw * ax), area.top + round(fh * ay), area.left + round(fw * (ax + aw)), area.top + round(fh * (ay + ah)))
        # Windows draws an invisible border around most windows: measure it, so two halves touch exactly
        for _ in range(2):
            b = _border(h)
            u.SetWindowPos(wintypes.HWND(h), None, want[0] - b[0], want[1] - b[1], want[2] - want[0] + b[0] + b[2], want[3] - want[1] + b[1] + b[3], 0x0004)
    else:
        u.ShowWindow(wintypes.HWND(h), {"minimize": 6, "maximize": 3, "restore": 9}[op])
    return f"{WINDOW_OPS[op]} window"


def place(where="desktop"):
    """The real folder on this PC. Finds the true Desktop even when OneDrive moved it."""
    from pathlib import Path
    base = Path.home() / {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads", "pictures": "Pictures"}[where]
    if WIN and where != "downloads":
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, {"desktop": 0x10, "documents": 0x05, "pictures": 0x27}[where], None, 0, buf) == 0 and buf.value:
            base = Path(buf.value)
    return base


def safe_name(name, other="New folder"):
    import re
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(name)).strip(" .")[:60] or other


SAVED = {"path": None}          # the last file save_as really saved


def window_at_class(h):
    """What kind of window is this? "CabinetWClass" = File Explorer."""
    if sys.platform != "win32" or not h:
        return ""
    b = ctypes.create_unicode_buffer(64)
    _user32().GetClassNameW(ctypes.c_void_p(h), b, 64)
    return b.value


def window_at(x, y):
    """The window under this point: (handle, kind). The desktop itself is "Progman" or "WorkerW", File Explorer is "CabinetWClass"."""
    if not WIN:
        return 0, ""
    from ctypes import wintypes
    u = _user32()
    u.WindowFromPoint.restype = u.GetAncestor.restype = wintypes.HWND
    h = u.GetAncestor(wintypes.HWND(u.WindowFromPoint(wintypes.POINT(int(x), int(y)))), 2)
    buf = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(wintypes.HWND(h), buf, 64)
    return h or 0, buf.value


def save_as(name="", where="desktop", wait=6.0):
    """Saves the file in front of you to a folder: opens the app's own Save As box, writes the full address, presses Enter,
    then looks in the folder to see if the file is really there."""
    import re
    title = foreground_title()
    if where in ("desktop", "documents", "downloads", "pictures"):
        base, spot = place(where), f"on your {where}"
    else:                                   # any folder of yours: "Documents/school/history"
        import system
        base = system.resolve(where, must=False)
        if not base:
            return f"couldn't save: {where} is outside your own folders"
        base.mkdir(parents=True, exist_ok=True)
        spot = f"in {system.short(base)}"
    SAVED["path"] = None
    name = re.sub(r"(?:\.(?:xlsx?|docx?|txt|pptx?|csv|pdf))+$", "", str(name).strip(), flags=re.I)         # the app adds its own ending
    if not name:
        name = re.sub(r"\s+[-–]\s+[^-–]*$", "", title).strip(" *")
        if name.lower() in ("save as", "save"):
            name = next((re.sub(r"\s+[-–]\s+[^-–]*$", "", t).strip(" *") for h, t in list_windows() if t != title), "My file")
        name = " ".join(re.sub(r"\.(?:txt|docx?|xlsx?|pptx?)$", "", name).split()[:5])
    name = safe_name(name, "My file")
    office = re.search(r"\b(excel|word|powerpoint)\b", title, re.I)
    taken = lambda n: any(p.stem.lower() == n.lower() for p in base.iterdir() if p.is_file())
    first, i = name, 2
    while taken(name):                      # never write over something you already have
        name, i = f"{first} {i}", i + 1
    if office and WIN:
        import system
        app = {"excel": "Excel", "word": "Word", "powerpoint": "PowerPoint"}[office[1].lower()]
        done = system.save_office(app, name, base)
        if done:
            SAVED["path"] = done
            return f"saved '{done.name}' {spot}"
        print(f"    ({app} didn't save it directly, using its Save As box)")
    before = foreground_hwnd()
    open_already = _is_dialog(before)       # you (or "save") opened the box already: just fill it in
    if not open_already:
        press(["f12"] if office else ["ctrl", "shift", "s"])
    if not open_already and not _wait_dialog(before, 4.0):
        return f"couldn't save: {title[:40]} didn't open its Save As box"
    time.sleep(0.35)
    press(["alt", "n"])                     # the "File name" box
    time.sleep(0.08)
    press(["ctrl", "a"])
    type_slowly(str(base / name), 0.006)
    time.sleep(0.1)
    press(["enter"])
    end = time.time() + wait
    while time.time() < end:
        if taken(name):
            SAVED["path"] = next((p for p in base.iterdir() if p.is_file() and p.stem.lower() == name.lower()), None)
            return f"saved '{name}' {spot}"
        time.sleep(0.15)
    return f"couldn't save: '{name}' isn't {spot}"


def fresh_note():
    """Notepad brings back old tabs: writing must start on an empty one, never in somebody's text."""
    t = foreground_title()
    if t and "notepad" in t.lower() and not t.lower().startswith(("untitled", "*untitled")):
        press(["ctrl", "n"])
        time.sleep(0.5)
        return True
    return False


def tidy_up(keep=None):
    """Everything out of the way except the window in front. Returns (how many, a way back)."""
    front = keep or foreground_hwnd()
    gone = [h for h, t in list_windows() if h != front and not minimized(h) and t not in ("Program Manager",) and not re.search(r"featherfall overlay", t, re.I)]
    for h in gone:
        _user32().ShowWindow(ctypes.c_void_p(h), 6)

    def back():
        for h in reversed(gone):
            _user32().ShowWindow(ctypes.c_void_p(h), 9)
        focus_window(front)
    return len(gone), back


SIDES = {"left": "right", "right": "left"}


def sides_said(said, steps):
    """"Calculator left and paint right" was once done the wrong way round, and then remembered. When you name two windows and
    two sides, your words decide. Changes the steps, says True if they were wrong."""
    low = said.lower()
    if re.search(r"\b(?:swap|switch|from|instead|not|other way|no)\b", low):
        return False
    names = {}                                   # title in the step -> the word you used for it
    for s in steps:
        for t in ([s.get("title")] if s.get("op") == "window" else s.get("windows") if isinstance(s.get("windows"), list) else []):
            w = next((x for x in re.findall(r"[a-z]{4,}", str(t).lower()) if re.search(rf"\b{x}\b", low) and x not in ("left", "right", "window")), "")
            if w:
                names[str(t)] = w
    sides = [(m.start(), m[0]) for m in re.finditer(r"\b(?:left|right)\b", low)]
    spots = sorted((re.search(rf"\b{w}\b", low).start(), t) for t, w in names.items())
    if len(set(names.values())) != 2 or len(spots) != 2 or sorted(x for _, x in sides) != ["left", "right"]:
        return False
    first = sides if sides[0][0] < spots[0][0] < sides[1][0] or spots[0][0] < sides[0][0] < spots[1][0] else None
    if not first:
        return False                             # "paint and calculator, left and right": not clear enough to overrule anyone
    want, wrong = {t: side for (_, t), (_, side) in zip(spots, first)}, False
    for s in steps:
        if s.get("op") == "window" and s.get("action") in SIDES and want.get(str(s.get("title"))) == SIDES[s["action"]]:
            s["action"], wrong = SIDES[s["action"]], True
        areas = s.get("areas")
        if isinstance(s.get("windows"), list) and isinstance(areas, list) and len(areas) == len(s["windows"]):
            for i, t in enumerate(s["windows"]):
                if areas[i] in SIDES and want.get(str(t)) == SIDES[areas[i]]:
                    areas[i], wrong = SIDES[areas[i]], True
    return wrong


def save_boxes():
    """Windows that are asking something right now: [(handle, title)]. Office uses NUIDialog, older apps #32770."""
    if not WIN:
        return []
    u, out = _user32(), []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        if u.IsWindowVisible(h) and not hidden(h):
            buf = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(h, buf, 64)
            if buf.value in ("NUIDialog", "#32770"):
                t = ctypes.create_unicode_buffer(120)
                u.GetWindowTextW(h, t, 120)
                if not t.value.lower().startswith(("save as", "open")):
                    out.append((h, t.value))
        return True
    u.EnumWindows(proto(cb), 0)
    return out


def blocking(hwnd):
    """The box that blocks this window right now, in any app and of any kind, or None. Windows itself knows it: a window is switched off while its box waits."""
    if not WIN or not hwnd:
        return None
    from ctypes import wintypes
    u = _user32()
    if u.IsWindowEnabled(wintypes.HWND(hwnd)):
        return None
    u.GetWindow.restype = ctypes.c_void_p
    p = u.GetWindow(wintypes.HWND(hwnd), 6)                  # GW_ENABLEDPOPUP
    return p if p and p != hwnd and u.IsWindowVisible(wintypes.HWND(p)) else None


def dismiss(box, wait=1.0):
    """Esc on a box: OK for a plain message, Cancel for a question. Nothing is saved, lost or agreed to. True = it's gone."""
    if not WIN or not box:
        return False
    from ctypes import wintypes
    u = _user32()
    for how in ("esc", "close"):
        if how == "esc":
            if not focus_window(box):
                continue
            press(["esc"])
        else:
            u.PostMessageW(wintypes.HWND(box), 0x0010, 0, 0)
        end = time.time() + wait
        while time.time() < end:
            if not u.IsWindow(wintypes.HWND(box)) or not u.IsWindowVisible(wintypes.HWND(box)):
                return True
            time.sleep(.04)
    return False


def wait_closed(hwnd, seconds=3.0):
    """What became of a window that was told to close: "gone", "asks" (a box waits for an answer), or "open"."""
    if not WIN:
        return "gone"
    from ctypes import wintypes
    u, end = _user32(), time.time() + seconds
    h = wintypes.HWND(hwnd)
    while time.time() < end:
        if not u.IsWindow(h) or not u.IsWindowVisible(h) or hidden(hwnd):
            return "gone"
        if blocking(hwnd):
            time.sleep(.1)
            return "asks" if blocking(hwnd) else "gone" if not u.IsWindow(h) else "asks"
        time.sleep(.04)
    return "open"


def _is_dialog(h):
    if not WIN or not h:
        return False
    buf = ctypes.create_unicode_buffer(64)
    _user32().GetClassNameW(h, buf, 64)
    return buf.value == "#32770"


def _wait_dialog(before, timeout):
    """A file box (Windows calls it #32770) is now in front."""
    end = time.time() + timeout
    while time.time() < end:
        h = foreground_hwnd()
        if h and h != before and _is_dialog(h):
            return True
        time.sleep(0.05)
    return False


def make_folder(name, where="desktop"):
    """A real folder, made directly: instant."""
    name, base = safe_name(name), place(where)
    new = not (base / name).exists()
    (base / name).mkdir(parents=True, exist_ok=True)
    return f"made the folder '{name}' on your {where}" if new else f"'{name}' was already on your {where}"


def pointer():
    """Where your mouse is, in real pixels."""
    if not WIN:
        return None
    from ctypes import wintypes
    p = wintypes.POINT()
    return (p.x, p.y) if _user32().GetCursorPos(ctypes.byref(p)) else None


def wait_for_foreground_change(before, timeout=4.0):
    """Re-check: did a new window come to the front?"""
    end = time.time() + timeout
    while time.time() < end:
        now = foreground_title()
        if now and now != before:
            return now
        time.sleep(0.08)
    return None
