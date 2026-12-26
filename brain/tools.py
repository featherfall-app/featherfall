"""Direct tools: things Windows can do through its own doors, without opening a menu or clicking.

Every tool here is a fixed function. An AI (or you) only picks its name and gives it values; it can never bring its own code.
Each one checks its own result, says honestly when it didn't work, and can be undone where Windows allows it.
risk "ask" = Featherfall asks you out loud first, whoever wanted it.
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import gadgets
import system
import winctl

WIN = sys.platform == "win32"
QUIET = 0x08000000                       # no black window


@dataclass
class Tool:
    name: str
    about: str                           # what it does, in plain words: this is what the search reads
    fn: object
    words: str = ""                      # other words people use for it
    args: str = ""                       # how an AI fills it in: '"path":"Desktop/x"'
    risk: str = "safe"                   # safe | ask
    group: str = ""

    def line(self):
        a = f",{self.args}" if self.args else ""
        return f'{{"op":"do","name":"{self.name}"{a}}}   {self.about}' + (" (asks the user first)" if self.risk == "ask" else "") + (". Write ONLY the parts they asked for, leave the others out" if self.name in PARTS else "")


PARTS = ("word_page", "word_format", "slides_look", "edit_picture")        # many small choices in one tool
ALL = {}


def asked_only(name, args, said):
    """The AI copied the whole example ("landscape", "columns":2 …) although you only wanted page numbers: the rest goes out again."""
    t = ALL.get(name)
    if name not in PARTS or not t:
        return args
    import meaning
    example, vec = json.loads("{" + t.args + "}"), meaning.vec
    words = [(meaning.stem(w), vec(w)) for w in meaning.tokens(said)]

    exact = any(meaning.stem(k) == s for k in args for s, _ in words)          # "page numbers": numbers was said, so "columns" isn't meant too

    def meant(k):
        v = vec(k)
        return any(meaning.stem(k) == s or not exact and v is not None and x is not None and float(v @ x) > .6 for s, x in words)
    keys = [k for k in args if k not in ("op", "path", "at", "n", "name")]
    copied = [k for k in keys if args[k] in ("", None) or k in example and args[k] == example[k] and not meant(k)]
    return {k: v for k, v in args.items() if k not in copied} if len(copied) > 1 and len(copied) < len(keys) else args


def tool(name, about, words="", args="", risk="safe", group=""):
    def keep(fn):
        ALL[name] = Tool(name, about, fn, words, args, risk, group)
        return fn
    return keep


def _run(*cmd, timeout=10):
    """A fixed Windows command. Never through a shell, so a value can't turn into a second command."""
    r = subprocess.run(list(cmd), capture_output=True, text=True, errors="ignore", timeout=timeout, creationflags=QUIET if WIN else 0)
    return r.returncode == 0, (r.stdout or r.stderr).strip()


def _on(v):
    return str(v).lower() not in ("off", "false", "0", "no", "none", "hide", "disable", "disabled")


def _num(v, lo, hi):
    return max(lo, min(hi, int(float(re.sub(r"[^\d.\-]", "", str(v)) or 0))))


def _need(path, kind="file"):
    """One of your own files, or a clear reason."""
    p = system.resolve(path)
    if not p:
        hits = system.find(path, 2)
        p = hits[0] if len(hits) == 1 or hits and hits[0].stem.lower() == str(path).lower() else None
    if not p:
        raise ValueError(f"I can't find {path} in your folders")
    if kind == "folder" and not p.is_dir():
        raise ValueError(f"{p.name} isn't a folder")
    if kind == "file" and p.is_dir():
        raise ValueError(f"{p.name} is a folder")
    return p


def _made(p, what):
    """Something new on the disk: remembered as "that file", and undo puts it in the Recycle Bin."""
    import jobs
    jobs._now(p, p if p.is_dir() else None)
    system._undoable(what, lambda: system.recycle(p))


def _size(n):
    for u in ("bytes", "KB", "MB", "GB"):
        if n < 1000 or u == "GB":
            return f"{n:.0f} {u}" if u == "bytes" or n >= 100 else f"{n:.1f} {u}"
        n /= 1000


def _keys(*k):
    winctl.press(list(k))


# ---------- windows and desktops ----------
def _key_tool(name, about, keys, words="", group="windows"):
    def go(**_):
        _keys(*keys)
        return True, about.split(" (")[0].rstrip(".")
    ALL[name] = Tool(name, about, go, words, "", "safe", group)


for _n, _a, _k, _w in (
    ("new_desktop", "opens a new empty virtual desktop", ("cmd", "ctrl", "d"), "second workspace extra desktop"),
    ("next_desktop", "goes to the next virtual desktop", ("cmd", "ctrl", "right"), "switch workspace other desktop"),
    ("previous_desktop", "goes back to the previous virtual desktop", ("cmd", "ctrl", "left"), "switch workspace"),
    ("close_desktop", "closes this virtual desktop, its windows move to the other one", ("cmd", "ctrl", "f4"), "remove workspace"),
    ("task_view", "shows all windows and desktops at once", ("cmd", "tab"), "overview everything open all my windows"),
    ("next_monitor", "moves this window to the other monitor", ("cmd", "shift", "right"), "second screen external display"),
    ("emoji_panel", "opens the emoji, symbols and gif panel", ("cmd", "."), "smiley faces emoticons special characters"),
    ("clipboard_history", "shows everything you copied before", ("cmd", "v"), "past copies earlier copied"),
    ("voice_typing", "opens Windows' own voice typing", ("cmd", "h"), "microsoft dictation"),
    ("live_captions", "turns live subtitles for all sound on or off", ("cmd", "ctrl", "l"), "subtitles deaf hearing captions video"),
    ("on_screen_keyboard", "shows or hides the on-screen keyboard", ("cmd", "ctrl", "o"), "virtual keyboard touch keys broken"),
    ("narrator", "turns the screen reader Narrator on or off", ("cmd", "ctrl", "enter"), "blind read the screen aloud voice"),
    ("magnifier", "zooms in on the whole screen with the magnifier", ("cmd", "="), "magnifying glass enlarge see closer"),
    ("magnifier_off", "closes the magnifier", ("cmd", "esc"), "stop zoom magnifying"),
    ("project_screen", "chooses what a second screen or projector shows", ("cmd", "p"), "duplicate extend mirror beamer tv hdmi"),
    ("cast", "connects to a wireless display or TV", ("cmd", "k"), "screen mirroring miracast television"),
    ("notifications", "opens the notifications and the calendar", ("cmd", "n"), "messages alerts missed"),
    ("quick_settings", "opens quick settings: wifi, bluetooth, sound, brightness", ("cmd", "a"), "control center"),
    ("widgets", "opens the widgets: news, weather, stocks", ("cmd", "w"), "news feed"),
    ("snap_layouts", "shows the window layouts to choose from", ("cmd", "z"), "arrange zones grid"),
    ("switch_language", "switches to the next keyboard language", ("cmd", "space"), "input language layout urdu arabic spanish"),
    ("fix_display", "restarts the graphics when the screen hangs or flickers", ("cmd", "ctrl", "shift", "b"), "black screen frozen glitch"),
):
    _key_tool(_n, _a, _k, _w)


@tool("full_screen", "makes a window fill the whole screen, or leaves full screen", "whole screen no borders big entire", '"window":"","value":"on"', group="windows")
def full_screen(value="on", window="", **_):
    """Not every app has a real full screen. Checked here, and then the biggest it can be."""
    h, name = _pick_window(window)
    winctl.focus_window(h)
    if not _on(value):
        winctl.leave_full_screen()
        return True, f"{name} is a normal window again"
    if winctl.covers_screen(h):
        return True, f"{name} is full screen already"
    if not re.match(r"settings$", name, re.I):           # (F11 does nothing there)
        winctl.press(["f11"])
        for _i in range(8):
            time.sleep(.1)
            if winctl.covers_screen(h):
                return True, f"{name} is full screen"
    winctl.window_op("maximize", h)
    return True, f"{name} has no real full screen, so I made it as big as it goes"


def _undos(within=600):
    """[(time, what, function)] of everything that can be taken back, newest last: files, settings, windows."""
    now = time.monotonic()
    out = [(t, w, "system") for t, w, _f in system.UNDO if now - t < within]
    if winctl._UNDO and now - winctl._UNDO[-1][0] < 180:
        out.append((winctl._UNDO[-1][0], "the window's place and size", "window"))
    if winctl.SHOWN["desktop"] and now - winctl.SHOWN["desktop"] < 180:
        out.append((winctl.SHOWN["desktop"], "minimizing everything", "window"))
    if now - winctl.CLOSED["at"] < 180 and winctl.CLOSED["title"]:
        out.append((winctl.CLOSED["at"], f"closing {winctl.CLOSED['title'][:60]}", "closed"))
    return sorted(out, key=lambda x: x[0])


def what_undo(within=600):
    return " · before that: ".join(w for _t, w, _k in reversed(_undos(within)[-3:]))


def _reopen():
    """The browser can bring back what was closed. Other programs can't, and then something older must not be undone instead."""
    import fastpath
    title = winctl.CLOSED["title"]
    app = re.split(r" [-\u2013\u2014] ", title)[-1].strip()
    winctl.CLOSED["at"] = -1e9
    if not fastpath.BROWSERS.search(title):
        return False, f"{app[:40]} is closed and can't be taken back. Say open {app[:40]} to start it again"
    w = fastpath.match_window(app, app_only=True)
    if w:
        winctl.focus_window(w[0])
    else:
        from apps import open_app
        before = winctl.foreground_title()
        open_app(app)
        winctl.wait_for_foreground_change(before, 5.0)
        time.sleep(.6)
    winctl.press(["ctrl", "shift", "t"])
    return True, f"opened {title[:60]} again"


@tool("repeat", "does something again and again: every so many seconds, a number of times, or until you say stop", "keep doing do that ten times automatically loop every seconds times over and over auto scroll continuously",
      '"steps":[{"op":"do","name":"web_scroll","to":"down"}],"every":8,"times":0', group="windows")
def repeat(**_):
    return False, "only as a running task"       # agent.py does it: it can be stopped and paused there


@tool("close_others", "closes all open windows except the ones you want to keep; programs still ask to save", "close everything all windows except but only keep leave", '"keep":["Excel"]', group="windows")
def close_others(keep=None, **_):
    from agent import TERMINAL
    keep = [str(k) for k in (keep if isinstance(keep, list) else [keep]) if str(k or "").strip()]
    words = [{w for w in re.findall(r"[a-z0-9]+", k.lower()) if len(w) > 2 and w not in ("the", "app", "window", "windows")} for k in keep]
    stays = lambda t: any(w & set(re.findall(r"[a-z0-9]+", t.lower())) for w in words)
    open_ = winctl.list_windows()
    if keep and not any(stays(t) for _h, t in open_):
        return False, f"I closed nothing: {', '.join(keep)[:60]} isn't open"
    gone = [(h, t) for h, t in open_ if not stays(t) and not TERMINAL.search(t) and "featherfall" not in t.lower()]
    for h, _t in gone:
        winctl.window_op("close", h)
        time.sleep(.15)
    end = time.monotonic() + 2
    while time.monotonic() < end and (left := [t for h, t in winctl.list_windows() if h in {g for g, _ in gone}]):
        time.sleep(.2)
    ask = f". Still open, maybe asking to save: {', '.join(t[-30:] for t in left)}" if gone and left else ""
    return True, f"closed {len(gone)} window{'s' if len(gone) != 1 else ''}{', kept ' + ', '.join(keep)[:60] if keep else ''}{ask}"


@tool("undo_last", "takes back the last thing Featherfall did: a file, a setting, the background, a window", "undo reverse put it back how it was before take back", '"what":""', group="windows")
def undo_last(what="", **_):
    """The newest one, or the newest whose name fits ("the background")."""
    us = _undos()
    want = set(re.findall(r"[a-z]{4,}", str(what).lower())) - {"last", "change", "that", "this"}
    hit = [u for u in us if want & set(re.findall(r"[a-z]{4,}", u[1].lower()))] if want else []
    if not us:
        return False, "there's nothing I can take back right now"
    t, w, kind = (hit or us)[-1]
    if kind == "window":
        return True, winctl.undo_window()
    if kind == "closed":
        return _reopen()
    i = next(i for i, u in enumerate(system.UNDO) if u[0] == t and u[1] == w)
    _t, w, back = system.UNDO.pop(i)
    try:
        back()
    except Exception as e:
        return False, f"I couldn't take back {w}: {str(e)[:90] or type(e).__name__}"
    return True, f"undid {w}"


@tool("close_unsaved", "closes Excel, Word or PowerPoint without saving; unsaved work is gone", "don't save throw away discard close excel word sheet document no saving", '"app":"Excel","all":false', group="windows")
def close_unsaved(app="", all=False, **_):   # noqa: A002
    name = next((a for a in ("Excel", "Word", "PowerPoint") if a.lower() in str(app).lower()), "")
    if not name:
        return False, "say which: Excel, Word or PowerPoint"
    got = system.HELPER2.ask({"do": "close_unsaved", "app": name, "all": bool(all), "hwnd": system._inner_window(name)})
    if got.get("ok"):                            # Excel can stay behind as an empty window with nothing in it: that goes too
        end = time.monotonic() + 2.5
        while time.monotonic() < end and (left := [h for h, t in winctl.list_windows() if t.strip().lower() == name.lower()]):
            for h in left:
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)
            time.sleep(.4)
    return bool(got.get("ok")), f"closed {got.get('names') or name} without saving" if got.get("ok") else f"{name} didn't close it: {str(got.get('why'))[:80]}"


def _front():
    h, t = winctl.foreground_hwnd(), winctl.foreground_title()
    if not h or t in ("", "Program Manager"):
        raise ValueError("no window is in front")
    return h, re.split(r" [-–—] ", t)[-1][:40]


def _pick_window(title):
    if not str(title or "").strip():
        return _front()
    import fastpath
    w = fastpath.match_window(str(title))
    if not w:
        raise ValueError(f"no open window called {title}")
    return w[0], re.split(r" [-–—] ", w[1])[-1][:40]


@tool("keep_on_top", "keeps a window always on top of the others, or stops that", "pin float stay above always visible picture", '"window":"","value":"on"', group="windows")
def keep_on_top(value="on", window="", **_):
    h, name = _pick_window(window)
    on = _on(value)
    u = ctypes.windll.user32
    u.SetWindowPos(ctypes.c_void_p(h), ctypes.c_void_p(-1 if on else -2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    now = bool(u.GetWindowLongW(ctypes.c_void_p(h), -20) & 0x8)
    if now == on:
        system._undoable("keep on top", lambda: keep_on_top("off" if on else "on", window))
    return now == on, f"{name} {'stays on top of everything' if on else 'is a normal window again'}"


@tool("see_through", "makes a window see-through, 30 to 100 percent", "transparent opacity glass behind fade", '"window":"","percent":70', group="windows")
def see_through(percent=70, window="", **_):
    h, name = _pick_window(window)
    p, u, H = _num(percent, 30, 100), ctypes.windll.user32, ctypes.c_void_p(h)
    style = u.GetWindowLongW(H, -20)
    u.SetWindowLongW(H, -20, style | 0x80000)
    ok = bool(u.SetLayeredWindowAttributes(H, 0, round(p * 2.55), 2))
    if ok and p < 100:
        system._undoable("see-through window", lambda: see_through(100, window))
    return ok, f"{name} is {'solid again' if p == 100 else f'{p}% solid'}"


@tool("list_windows", "tells which windows are open", "what is open running programs right now", group="windows")
def list_windows(**_):
    names = list(dict.fromkeys(re.split(r" [-–—] ", t)[-1][:30] for _, t in winctl.list_windows() if t != "Program Manager"))
    return True, f"{len(names)} open: " + ", ".join(names[:12]) if names else "no windows are open"


@tool("quit_app", "closes all windows of one app, it may ask you to save", "exit shut every window of program", '"app":"Excel"', group="windows")
def quit_app(app="", **_):
    want = str(app).lower().strip()
    hit = [(h, t) for h, t in winctl.list_windows() if want and want in re.split(r" [-–—] ", t)[-1].lower()]
    if not hit:
        return False, f"{app or 'that app'} isn't open"
    for h, _t in hit:
        winctl.window_op("close", h)
    return True, f"closed {len(hit)} {app} window{'s' if len(hit) > 1 else ''}"


@tool("force_quit", "kills an app that hangs and doesn't answer; unsaved work in it is lost", "frozen stuck won't close not responding end task kill crash", '"app":"Excel"', "ask", "windows")
def force_quit(app="", **_):
    want = str(app).lower().strip()
    hit = next(((h, t) for h, t in winctl.list_windows() if want and want in re.split(r" [-–—] ", t)[-1].lower()), None)
    if not hit or re.search(r"featherfall", hit[1], re.I):
        return False, f"{app or 'that app'} isn't open"
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(hit[0]), ctypes.byref(pid))
    exe = _run("tasklist", "/FI", f"PID eq {pid.value}", "/FO", "CSV", "/NH")[1].split('","')[0].strip('"').lower()
    if not pid.value or exe in ("explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "svchost.exe", "python.exe", "py.exe", "electron.exe", ""):
        return False, f"I don't kill {exe or 'that'}: Windows needs it"
    ok, _out = _run("taskkill", "/PID", str(pid.value), "/F")
    return ok, f"{app} is stopped" if ok else f"Windows didn't let me stop {app}"


# ---------- mouse, keyboard, small Windows settings ----------
_SPI = {  # name: (read, write, how the value travels, choices or (low, high), how to say it, what it does, other words)
    "mouse_speed": (0x70, 0x71, "pv", (1, 20), "mouse speed is {} of 20", "how fast the mouse pointer moves, 1 to 20 (10 = normal)", "cursor slow fast sensitivity touchpad pointer speed"),
    "scroll_lines": (0x68, 0x69, "ui", (1, 30), "the wheel scrolls {} lines", "how far one turn of the mouse wheel scrolls, in lines (3 = normal)", "scrolling speed wheel slower faster"),
    "mouse_trails": (0x5E, 0x5D, "ui", {"on": 7, "off": 0}, "mouse trails are {}", "a trail behind the mouse pointer", "tail follow lose cursor"),
    "find_mouse": (0x101C, 0x101D, "pv", {"on": 1, "off": 0}, "circles around the mouse when you press Ctrl are {}", "shows circles around the mouse when you press Ctrl", "locate cursor lost where is my pointer"),
    "hide_mouse_typing": (0x1020, 0x1021, "pv", {"on": 1, "off": 0}, "hiding the mouse while you type is {}", "hides the mouse pointer while typing", "cursor in the way"),
    "animations": (0x1042, 0x1043, "pv", {"on": 1, "off": 0}, "Windows animations are {}", "the moving effects of windows and menus", "motion effects fade slide snappier faster windows flying moving jumping around dizzy"),
    "typing_cursor": (0x2006, 0x2007, "pv", (1, 20), "the typing cursor is {} pixels wide", "how thick the blinking text cursor is, 1 to 20", "caret blinking line thicker see where I type"),
    "key_repeat": (0x0A, 0x0B, "ui", (0, 31), "keys repeat at speed {} of 31", "how fast a held key repeats, 0 to 31", "keyboard speed holding letter"),
    "key_delay": (0x16, 0x17, "ui", (0, 3), "the wait before a held key repeats is {} of 3", "how long you hold a key before it repeats, 0 short to 3 long", "keyboard types double letters"),
    "window_snap": (0x82, 0x83, "ui", {"on": 1, "off": 0}, "snapping windows to the edges is {}", "windows that jump into place at the edge of the screen", "snapping dock sides annoying"),
}


def spi(name, value):
    read, write, how, may, say = _SPI[name][:5]
    u, now = ctypes.windll.user32, ctypes.c_int()

    def get():
        u.SystemParametersInfoW(read, 0, ctypes.byref(now), 0)
        return now.value

    def put(n):
        a, b = (n, None) if how == "ui" else (0, ctypes.c_void_p(n))
        return u.SystemParametersInfoW(write, a, b, 3)
    old = get()
    v = str(value).lower().strip()
    if isinstance(may, dict):
        n = may["on" if _on(v) else "off"]
        word = "on" if _on(v) else "off"
    else:
        lo, hi = may
        step = max(1, round((hi - lo) * .2))
        v = {"fast": "faster", "quick": "faster", "quicker": "faster", "slow": "slower", "big": "bigger", "small": "smaller", "large": "bigger", "larger": "bigger", "thick": "thicker", "thin": "thinner",
             "default": "normal", "max": "fastest", "maximum": "fastest", "min": "slowest", "minimum": "slowest", "up": "more", "down": "less"}.get(v, v)
        n = {"faster": old + step, "more": old + step, "bigger": old + step, "thicker": old + step, "slower": old - step, "less": old - step, "smaller": old - step, "thinner": old - step,
             "fastest": hi, "slowest": lo, "normal": {"mouse_speed": 10, "scroll_lines": 3, "typing_cursor": 1, "key_repeat": 31, "key_delay": 1}.get(name, lo)}.get(v)
        if n is None and not re.search(r"\d", v):          # a word it doesn't know was once taken for 0: the slowest mouse there is
            return False, f"'{v}' isn't a value: faster, slower, bigger, smaller, normal or a number"
        n = max(lo, min(hi, n)) if n is not None else _num(v, lo, hi)
        word = n
    put(n)
    ok = bool(get()) == bool(n) if isinstance(may, dict) else get() == n
    if ok and old != n:
        system._undoable(name.replace("_", " "), lambda: put(old))
    return ok, say.format(word) if ok else f"Windows didn't take that {name.replace('_', ' ')}"


for _n, _d in _SPI.items():
    _ex = "on" if isinstance(_d[3], dict) else "faster" if "speed" in _n or "repeat" in _n else _d[3][0] + 2
    ALL[_n] = Tool(_n, _d[5], (lambda value="on", _name=_n, **_: spi(_name, value)), _d[6], f'"value":"{_ex}"' if isinstance(_ex, str) else f'"value":{_ex}', group="settings")


@tool("left_handed", "swaps the left and right mouse button", "left hander buttons reversed switch click", '"value":"on"', group="settings")
def left_handed(value="on", **_):
    on, u = _on(value), ctypes.windll.user32
    u.SystemParametersInfoW(0x21, 1 if on else 0, None, 3)
    ok = bool(u.GetSystemMetrics(23)) == on
    if ok:
        system._undoable("mouse buttons", lambda: left_handed("off" if on else "on"))
    return ok, f"the mouse buttons are {'swapped' if on else 'normal'}"


@tool("double_click_speed", "how fast you must double click: slow, normal or fast", "double clicking too quick hard", '"value":"slow"', group="settings")
def double_click_speed(value="normal", **_):
    ms, u = {"slow": 850, "slower": 850, "normal": 500, "fast": 300, "faster": 300}.get(str(value).lower(), 500), ctypes.windll.user32
    old = u.GetDoubleClickTime()
    u.SystemParametersInfoW(0x20, ms, None, 3)
    ok = u.GetDoubleClickTime() == ms
    if ok:
        system._undoable("double click speed", lambda: u.SystemParametersInfoW(0x20, old, None, 3))
    return ok, f"double click speed is {value}"


@tool("desktop_icons", "shows or hides all icons on the desktop", "clean empty desktop icons disappeared gone missing", '"value":"off"', group="settings")
def desktop_icons(value="off", **_):
    u, on = ctypes.windll.user32, _on(value)
    u.FindWindowW.restype = u.FindWindowExW.restype = ctypes.c_void_p
    F = lambda p, c: u.FindWindowExW(ctypes.c_void_p(p), None, c, None)
    top = u.FindWindowW("Progman", None)
    view = F(top, "SHELLDLL_DefView")
    w = None
    while not view:
        w = u.FindWindowExW(None, ctypes.c_void_p(w), "WorkerW", None)
        if not w:
            return False, "I can't find the desktop"
        view = F(w, "SHELLDLL_DefView")
    icons = F(view, "SysListView32")
    if bool(u.IsWindowVisible(ctypes.c_void_p(icons))) != on:
        u.SendMessageW(ctypes.c_void_p(view), 0x0111, 0x7402, 0)          # the desktop's own "Show desktop icons"
        time.sleep(.2)
    ok = bool(u.IsWindowVisible(ctypes.c_void_p(icons))) == on
    if ok:
        system._undoable("desktop icons", lambda: desktop_icons("off" if on else "on"))
    return ok, f"the desktop icons are {'visible' if on else 'hidden'}"


# ---------- sound and media ----------
for _n, _a, _k, _w in (
    ("play_pause", "plays or pauses the music or video", "media_play_pause", "resume stop song spotify youtube continue"),
    ("next_song", "skips to the next song", "media_next", "skip track forward don't like this one"),
    ("previous_song", "goes back to the previous song", "media_previous", "last track again replay"),
    ("mute", "mutes the sound, or turns it back on", "media_volume_mute", "silence quiet unmute no sound"),
):
    ALL[_n] = Tool(_n, _a, (lambda _k=_k, _a=_a, **_: (winctl.press([_k]), (True, _a.split(",")[0]))[1]), _w, "", "safe", "sound")


# ---------- power ----------
@tool("sleep", "puts the PC to sleep", "nap standby suspend rest", group="power")
def sleep(**_):
    ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
    return True, "going to sleep"


@tool("shut_down", "turns the PC off in 10 seconds", "power off switch off computer turn off", risk="ask", group="power")
def shut_down(**_):
    ok, _o = _run("shutdown", "/s", "/t", "10")
    system._undoable("shutting down", lambda: _run("shutdown", "/a"))
    return ok, "turning off in 10 seconds. Say undo that to stop it"


@tool("restart", "restarts the PC in 10 seconds", "reboot start again computer", risk="ask", group="power")
def restart(**_):
    ok, _o = _run("shutdown", "/r", "/t", "10")
    system._undoable("restarting", lambda: _run("shutdown", "/a"))
    return ok, "restarting in 10 seconds. Say undo that to stop it"


@tool("sign_out", "signs you out of Windows; all apps close", "log off user account", risk="ask", group="power")
def sign_out(**_):
    return _run("shutdown", "/l")[0], "signing out"


@tool("screen_off_after", "after how many minutes the screen turns off by itself, 0 = never", "display timeout stay awake keep on dark goes black", '"minutes":15', group="power")
def screen_off_after(minutes=15, **_):
    n = _num(minutes, 0, 600)
    ok = all(_run("powercfg", "/change", f"monitor-timeout-{k}", str(n))[0] for k in ("ac", "dc"))
    return ok, "the screen never turns off by itself" if ok and not n else f"the screen turns off after {n} minutes" if ok else "Windows didn't take that"


@tool("sleep_after", "after how many minutes the PC goes to sleep by itself, 0 = never", "stay awake don't fall asleep standby timeout keep running", '"minutes":30', group="power")
def sleep_after(minutes=30, **_):
    n = _num(minutes, 0, 600)
    ok = all(_run("powercfg", "/change", f"standby-timeout-{k}", str(n))[0] for k in ("ac", "dc"))
    return ok, "the PC never sleeps by itself" if ok and not n else f"the PC sleeps after {n} minutes" if ok else "Windows didn't take that"


# ---------- files ----------
@tool("zip", "packs a file or folder into one zip file", "compress archive smaller send email attach bundle pack together", '"path":"Desktop/school"', group="files")
def zip_it(path="", **_):
    p = _need(path, "any")
    out = system._free(p.parent / f"{p.stem if p.is_file() else p.name}.zip")
    files = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
    if len(files) > 5000 or sum(f.stat().st_size for f in files) > 2_000_000_000:
        return False, f"{p.name} is too big to zip here"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name if p.is_file() else str(Path(p.name) / f.relative_to(p)))
    _made(out, f"zipping {p.name}")
    return True, f"packed {len(files)} file{'s' if len(files) != 1 else ''} into {out.name}, {_size(out.stat().st_size)}"


@tool("unzip", "unpacks a zip file into its own folder", "extract open archive uncompress", '"path":"Downloads/photos.zip"', group="files")
def unzip(path="", **_):
    p = _need(path if str(path).lower().endswith(".zip") else f"{path}.zip" if system.resolve(f"{path}.zip") else path)
    out = system._free(p.parent / p.stem)
    with zipfile.ZipFile(p) as z:
        infos = z.infolist()
        if sum(i.file_size for i in infos) > 4_000_000_000 or len(infos) > 20000:
            return False, f"{p.name} would become too big"
        base = out.resolve()
        for i in infos:                   # a bad zip may try to write outside its folder
            if base not in (out / i.filename).resolve().parents and (out / i.filename).resolve() != base:
                return False, f"{p.name} looks unsafe, I didn't unpack it"
        out.mkdir()
        z.extractall(out)
    _made(out, f"unpacking {p.name}")
    return True, f"unpacked {len(infos)} things into {out.name}"


def _walk(p, most=60000):
    n = 0
    for base, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__", "venv")]
        for f in files:
            n += 1
            if n > most:
                return
            q = Path(base) / f
            try:
                yield q, q.stat()
            except OSError:
                pass


def _places(where):
    w = str(where or "").strip()
    return [_need(w, "folder")] if w and w.lower() not in ("everywhere", "all", "my pc", "computer") else list(system.roots().values())


@tool("big_files", "finds your biggest files, to free up space", "largest storage full space hog taking room disk heavy", '"where":"Downloads"', group="files")
def big_files(where="", **_):
    top = sorted(((s.st_size, q) for r in _places(where) for q, s in _walk(r)), key=lambda x: -x[0])[:5]
    return (True, "biggest: " + ", ".join(f"{q.name} {_size(n)}" for n, q in top)) if top else (False, "no files there")


@tool("recent_files", "tells which files you changed last", "yesterday today working on last edited newest latest document", '"where":""', group="files")
def recent_files(where="", **_):
    top = sorted(((s.st_mtime, q) for r in _places(where) for q, s in _walk(r) if not q.name.startswith(("~$", ".")) and q.suffix.lower() not in (".lnk", ".ini", ".tmp", ".log", ".pyc")), key=lambda x: -x[0])[:6]
    return (True, "last changed: " + ", ".join(f"{q.name} ({time.strftime('%a %H:%M', time.localtime(t))})" for t, q in top)) if top else (False, "no files there")


@tool("duplicate_files", "finds files that are there twice, deletes nothing", "same copies double identical clean", '"where":"Downloads"', group="files")
def duplicate_files(where="Downloads", **_):
    import hashlib
    by = {}
    for r in _places(where):
        for q, s in _walk(r, 20000):
            if s.st_size > 1000:
                by.setdefault(s.st_size, []).append(q)
    groups, spent = [], 0
    for n, qs in sorted(by.items(), reverse=True):
        if len(qs) < 2 or spent > 3_000_000_000:
            continue
        same = {}
        for q in qs:
            h = hashlib.sha256()
            try:
                with open(q, "rb") as f:
                    while part := f.read(1 << 20):
                        h.update(part)
            except OSError:
                continue
            spent += n
            same.setdefault(h.digest(), []).append(q)
        groups += [(n, g) for g in same.values() if len(g) > 1]
    if not groups:
        return True, "no file is there twice"
    waste = sum(n * (len(g) - 1) for n, g in groups)
    return True, f"{len(groups)} files are there more than once, {_size(waste)} too much: " + ", ".join(g[0].name for _, g in groups[:5])


@tool("folder_size", "tells how big a folder is and how many files are in it", "how much space count number of files inside", '"path":"Downloads"', group="files")
def folder_size(path="Downloads", **_):
    p = _need(path, "any")
    if p.is_file():
        return True, f"{p.name} is {_size(p.stat().st_size)}"
    rows = [(s.st_size, q) for q, s in _walk(p)]
    top = max(rows, key=lambda r: r[0], default=None)
    return True, f"{p.name} has {len(rows)} files, together {_size(sum(r[0] for r in rows))}" + (f". The biggest is {Path(top[1]).name}, {_size(top[0])}" if len(rows) > 1 else "")


@tool("file_info", "tells when a file was made and changed and how big it is", "date properties details created modified size", '"path":"Documents/essay.docx"', group="files")
def file_info(path="", **_):
    p = _need(path, "any")
    if p.is_dir():                               # a folder's own size says nothing: what's in it does
        return True, f"{folder_size(path)[1]}. Made {time.strftime('%d %B %Y at %H:%M', time.localtime(p.stat().st_ctime))}, in {system.short(p.parent)}"
    s = p.stat()
    day = lambda t: time.strftime("%d %B %Y at %H:%M", time.localtime(t))
    return True, f"{p.name}: {_size(s.st_size)}, made {day(s.st_ctime)}, changed {day(s.st_mtime)}, in {system.short(p.parent)}"


KINDS = {"Pictures": "png jpg jpeg gif bmp webp heic svg tif tiff", "Documents": "doc docx pdf txt md rtf odt epub", "Sheets": "xls xlsx csv ods", "Slides": "ppt pptx odp",
         "Videos": "mp4 mov mkv avi webm wmv", "Music": "mp3 wav flac m4a ogg aac", "Archives": "zip rar 7z tar gz", "Installers": "exe msi msix"}


@tool("sort_folder", "sorts the files of a folder into subfolders by kind (Pictures, Documents, Videos…); can be undone", "organize tidy clean downloads messy group type categories", '"path":"Downloads"', group="files")
def sort_folder(path="Downloads", **_):
    p = _need(path, "folder")
    if p in (system.roots().get("Documents"), system.roots().get("Pictures")) and len(list(p.iterdir())) > 400:
        return False, f"{p.name} is very big: name one folder in it"
    moved = []
    for f in list(p.iterdir()):
        if not f.is_file() or f.name.startswith((".", "~$")) or f.name.lower() == "desktop.ini" or f.suffix.lower() in (".lnk", ".url", ".crdownload", ".part", ".tmp"):
            continue
        kind = next((k for k, v in KINDS.items() if f.suffix.lower().lstrip(".") in v.split()), "Other")
        (p / kind).mkdir(exist_ok=True)
        q = system._free(p / kind / f.name)
        try:
            f.rename(q)
            moved.append((f, q))
        except OSError:
            pass                          # open in a program right now

    def back():
        for a, b in moved:
            if b.exists() and not a.exists():
                b.rename(a)
        for k in (*KINDS, "Other"):
            try:
                (p / k).rmdir()           # only when it's empty
            except OSError:
                pass
    if moved:
        system._undoable(f"sorting {p.name}", back)
    return bool(moved), f"sorted {len(moved)} files in {p.name} into folders. Say undo that to put them back" if moved else f"nothing to sort in {p.name}"


@tool("rename_all", "gives all files of a folder one name with numbers: trip 1, trip 2, trip 3; can be undone", "batch many photos numbered series bulk", '"path":"Desktop/photos","as":"trip","kind":"pictures"', group="files")
def rename_all(path="", name="", kind="", **_):
    p, base = _need(path, "folder"), winctl.safe_name(str(name), "")
    if not base:
        return False, "it needs a name"
    want = next((v.split() for k, v in KINDS.items() if str(kind).lower()[:4] and k.lower().startswith(str(kind).lower()[:4])), None)
    files = sorted((f for f in p.iterdir() if f.is_file() and not f.name.startswith((".", "~$")) and f.name.lower() != "desktop.ini" and (not want or f.suffix.lower().lstrip(".") in want)), key=lambda f: f.stat().st_mtime)
    if not files or len(files) > 2000:
        return False, f"no files to rename in {p.name}" if not files else "that's too many files at once"
    wide, step, done = len(str(len(files))), [], []
    for i, f in enumerate(files, 1):      # first to a name nobody has, so "trip 2" never meets an old "trip 2"
        q = f.with_name(f"~featherfall {time.time_ns()} {i}{f.suffix}")
        f.rename(q)
        step.append((f, q))
    for i, (f, q) in enumerate(step, 1):
        z = system._free(p / f"{base} {i:0{wide}d}{f.suffix}")
        q.rename(z)
        done.append((f, z))

    def back():                           # also in two steps: old and new names may overlap
        tmp = []
        for a, b in done:
            if b.exists():
                q = b.with_name(f"~featherfall {time.time_ns()} {len(tmp)}{b.suffix}")
                b.rename(q)
                tmp.append((a, q))
        for a, q in tmp:
            q.rename(system._free(a))
    system._undoable(f"renaming {len(done)} files", back)
    return True, f"renamed {len(done)} files to {done[0][1].name} … {done[-1][1].name}"


@tool("add_to_file", "adds a line at the end of a text file, and keeps everything in it", "append note write into list txt", '"path":"Desktop/shopping.txt","text":"milk"', group="files")
def add_to_file(path="", text="", **_):
    try:
        p = _need(path)
    except Exception as e:
        if not str(path).strip() or isinstance(e, PermissionError) or system.resolve(path) is not None:
            raise
        ok, msg = system.file("new", path, "", str(text)[:4000] + "\n")       # there is no such file yet: then it starts with this line
        return ok, msg
    if p.suffix.lower() not in system.PLAIN:
        return False, f"{p.name} isn't a plain text file"
    old = p.read_text(encoding="utf-8")
    p.write_text(old + ("" if not old or old.endswith("\n") else "\n") + str(text)[:4000] + "\n", encoding="utf-8")
    system._undoable(f"the change in {p.name}", lambda: p.write_text(old, encoding="utf-8"))
    return True, f"added it to {p.name}"


@tool("count_words", "counts the words in a text file, or in what you selected", "how many words letters characters length essay", '"path":""', group="files")
def count_words(path="", **_):
    t = _need(path).read_text(encoding="utf-8", errors="ignore") if path else selected()
    return (True, f"{len(re.findall(r'\b[\w’\'-]+\b', t))} words, {len(t)} letters") if t.strip() else (False, "select some text first")


@tool("shortcut", "makes a desktop shortcut to a file or folder", "link icon quick access", '"path":"Documents/school"', group="files")
def shortcut(path="", **_):
    p = _need(path, "any")
    out = system._free(system.roots()["Desktop"] / f"{p.stem}.lnk")
    got = system.HELPER2.ask({"do": "shortcut", "to": str(p), "at": str(out)})
    if got.get("ok") and out.exists():
        _made(out, f"the shortcut to {p.name}")
        return True, f"put a shortcut to {p.name} on your Desktop"
    return False, "Windows didn't make the shortcut"


@tool("show_file", "opens the folder a file is in and marks the file", "where is that file show me where it is location find in folder", '"path":"Documents/essay.docx"', group="files")
def show_file(path="", **_):
    return system.reveal(_need(path, "any"))


@tool("copy_path", "copies the address of a file to the clipboard", "location full path where", '"path":"Documents/essay.docx"', group="files")
def copy_path(path="", **_):
    p = _need(path, "any")
    set_clipboard(str(p))
    return True, f"the address of {p.name} is copied"


@tool("empty_bin", "empties the Recycle Bin for good", "trash clear delete forever permanently", risk="ask", group="files")
def empty_bin(**_):
    r = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
    return r in (0, -2147418113), "the Recycle Bin is empty"


@tool("restore_file", "gets a deleted file back out of the Recycle Bin", "undelete recover deleted by accident bring back trash", '"file":"essay"', group="files")
def restore_file(file="", **_):
    name = file
    got = system.HELPER2.ask({"do": "bin", "name": str(name)[:80]})
    if not got.get("ok"):
        return False, f"{name} isn't in the Recycle Bin"
    p = Path(got["path"])
    return p.exists(), f"{p.name} is back in {system.short(p.parent)}" if p.exists() else f"Windows didn't bring {name} back"


@tool("edit_picture", "changes a picture into a new file: smaller, turned, or another type", "resize rotate convert jpg png shrink flip photo width compress image", '"path":"Desktop/photo.png","width":800,"turn":90,"type":"jpg"', group="files")
def edit_picture(path="", width=0, turn=0, type="", **_):   # noqa: A002
    p = _need(path)
    if p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"):
        return False, f"I can't change {p.suffix or 'that kind of'} pictures"
    kind = {"jpeg": "jpg"}.get(str(type).lower().strip("."), str(type).lower().strip(".")) or {"jpeg": "jpg"}.get(p.suffix.lower()[1:], p.suffix.lower()[1:])
    kind = kind if kind in ("jpg", "png", "bmp", "gif") else "png"
    out = system._free(p.with_name(f"{p.stem}{' ' + str(_num(width, 16, 8000)) if width else ''}{' turned' if turn else ''}.{kind}"))
    got = system.HELPER2.ask({"do": "picture", "path": str(p), "out": str(out), "width": _num(width, 16, 8000) if width else 0, "turn": int(round(float(turn or 0) / 90)) % 4, "kind": kind}, 30)
    if not got.get("ok") or not out.exists():
        return False, f"that didn't work: {got.get('why', 'no new picture')[:80]}"
    _made(out, f"making {out.name}")
    return True, f"made {out.name}, {got.get('w')} by {got.get('h')}, {_size(out.stat().st_size)}"


# ---------- clipboard and reading aloud ----------
SAY = None                               # set by the brain: SAY(text) speaks


def set_clipboard(text):
    u = ctypes.windll.user32
    if not winctl._open_clipboard(u):
        raise OSError("the clipboard is busy")
    try:
        u.EmptyClipboard()
        winctl._put(u, ctypes.windll.kernel32, 13, (text + "\0").encode("utf-16-le"))
    finally:
        u.CloseClipboard()


def clipboard():
    if not WIN:
        return ""
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = k.GlobalLock.restype = ctypes.c_void_p
    if not winctl._open_clipboard(u):
        return ""
    try:
        h = u.GetClipboardData(13)
        p = k.GlobalLock(ctypes.c_void_p(h)) if h else None
        t = ctypes.wstring_at(p) if p else ""
        if h:
            k.GlobalUnlock(ctypes.c_void_p(h))
        return t
    finally:
        u.CloseClipboard()


def selected():
    """The text you marked with the mouse. Copies it for a moment and puts your clipboard back."""
    import agent
    if agent.PRIVATE.search(winctl.foreground_title()):
        return ""
    old = clipboard()
    set_clipboard("")
    winctl.press(["ctrl", "c"])
    t = ""
    for _i in range(12):
        time.sleep(.04)
        if t := clipboard():
            break
    set_clipboard(old)
    return t


@tool("read_aloud", "reads the text you selected out loud", "speak voice listen say it to me read this", group="text")
def read_aloud(**_):
    t = selected().strip()
    if not t:
        return False, "select some text first, then ask again"
    if SAY:
        SAY(t[:3000])
    return bool(SAY), "reading it" if SAY else "my voice is off"


@tool("change_case", "changes the selected text to UPPER CASE, lower case, Title Case or Sentence case", "capital letters caps uppercase lowercase", '"to":"upper"', group="text")
def change_case(to="upper", **_):
    t = selected()
    if not t.strip():
        return False, "select some text first"
    k = str(to).lower()
    new = t.upper() if k.startswith("up") or "cap" in k and "all" in k else t.lower() if k.startswith("low") else re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), t.lower()) if k.startswith("sent") else t.title()
    ok = winctl.paste_text(new)
    return ok is not False, "changed the letters. Say undo that to go back"


@tool("clear_clipboard", "empties the clipboard", "forget copied text private", group="text")
def clear_clipboard(**_):
    set_clipboard("")
    return True, "the clipboard is empty"


@tool("paste_plain", "pastes the copied text without its colors and fonts", "without formatting plain text only match style", group="text")
def paste_plain(**_):
    t = clipboard()
    if not t:
        return False, "nothing is copied"
    return winctl.paste_text(t) is not False, "pasted as plain text"


# ---------- facts about this PC ----------
FACTS = {
    "windows_version": ("which version of Windows this is", "build update 11 10 edition kind type of windows on this computer home pro"),
    "pc_specs": ("processor, memory and graphics card of this PC", "cpu ram gpu hardware model computer specifications how fast what's inside"),
    "uptime": ("how long the PC has been running since the last restart", "last reboot on for"),
    "ip_address": ("the address of this PC on the network", "ip local network number"),
    "printers": ("which printers this PC has and which is the default", "print device"),
    "startup_apps": ("which apps start by themselves with Windows", "boot slow start automatic autostart launch at login"),
    "disks": ("all drives and how much room is left on each", "storage usb stick external hard drive free space"),
    "screen_size": ("how many pixels the screens have", "resolution monitor display dimensions"),
    "installed_programs": ("how many programs are installed and which are the newest", "software list added recently"),
    "wifi_networks": ("which Wi-Fi networks are near", "available connections around signal"),
    "bluetooth_devices": ("which Bluetooth devices are known to this PC", "paired headphones mouse connected"),
    "battery_health": ("how worn the battery is compared with new", "capacity condition old degraded"),
}


def _fact(name):
    if name == "ip_address":
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:         # asks Windows which way it would go out; sends nothing
            s.connect(("192.0.2.1", 9))
            return True, f"this PC is {s.getsockname()[0]} on your network"
    if name == "battery_health":
        import tempfile
        f = Path(tempfile.gettempdir()) / "featherfall_battery.xml"
        try:
            _run("powercfg", "/batteryreport", "/xml", "/output", str(f), timeout=20)
            t = f.read_text(encoding="utf-8", errors="ignore")
        finally:
            f.unlink(missing_ok=True)
        full, new = re.search(r"<FullChargeCapacity>(\d+)", t), re.search(r"<DesignCapacity>(\d+)", t)
        if not full or not new or not int(new[1]):
            return False, "this battery doesn't say how worn it is"
        return True, f"the battery still holds {100 * int(full[1]) / int(new[1]):.0f}% of what it held when new"
    if name == "wifi_networks":
        ok, out = _run("netsh", "wlan", "show", "networks", "mode=bssid")
        if not ok and re.search(r"location|privacy|elevat|administrator|denied", out, re.I):
            return False, "Windows only shows nearby Wi-Fi networks when Location is on. Say: turn on location"
        rows = re.findall(r"^SSID \d+ : (.+)$", out, re.M)
        return bool(rows), "near you: " + ", ".join(list(dict.fromkeys(r.strip() for r in rows if r.strip()))[:8]) if rows else "I see no Wi-Fi networks"
    got = system.HELPER2.ask({"do": "fact", "name": name}, 20)
    return bool(got.get("ok") and got.get("say")), str(got.get("say") or got.get("why") or "Windows didn't say")[:300]


for _n, (_a, _w) in FACTS.items():
    ALL[_n] = Tool(_n, f"tells {_a}", (lambda _n=_n, **_: _fact(_n)), _w, "", "safe", "facts")


@tool("time_in", "tells what time it is in another city", "clock timezone hour abroad now country difference", '"place":"Karachi"', group="facts")
def time_in(place="", **_):
    from urllib.parse import quote
    hit = (json.loads(gadgets._get(f"https://geocoding-api.open-meteo.com/v1/search?count=1&name={quote(str(place)[:60])}")).get("results") or [None])[0]
    if not hit:
        return False, f"I don't know a place called {place}"
    now = json.loads(gadgets._get(f"https://api.open-meteo.com/v1/forecast?latitude={hit['latitude']}&longitude={hit['longitude']}&current=temperature_2m&timezone=auto"))
    t = time.gmtime(time.time() + int(now["utc_offset_seconds"]))
    return True, f"it's {time.strftime('%H:%M on %A', t)} in {hit['name']}"


@tool("convert_money", "converts money between currencies with today's rate", "dollars euros rupees exchange currency how much is", '"amount":100,"from":"USD","to":"PKR"', group="facts")
def convert_money(amount=1, to="EUR", **k):
    a, b = str(k.get("from") or "USD").upper()[:3], str(to).upper()[:3]
    if not re.fullmatch(r"[A-Z]{3}", a) or not re.fullmatch(r"[A-Z]{3}", b):
        return False, "say the currencies, like dollars to euros"
    d = json.loads(gadgets._get(f"https://open.er-api.com/v6/latest/{a}"))
    r = (d.get("rates") or {}).get(b)
    n = float(re.sub(r"[^\d.]", "", str(amount)) or 1)
    return (True, f"{n:,.2f} {a} is {n * r:,.2f} {b}") if r else (False, f"I have no rate for {a} to {b}")


@tool("date_math", "tells how many days until or since a date", "how long until countdown days left birthday exam christmas between", '"date":"2027-01-15"', group="facts")
def date_math(date="", **_):
    import datetime
    d = datetime.date.fromisoformat(str(date))
    n = (d - datetime.date.today()).days
    return True, f"{d.strftime('%A %d %B %Y')} is " + ("today" if n == 0 else f"in {n} day{'s' if n != 1 else ''}" if n > 0 else f"{-n} day{'s' if n != -1 else ''} ago")


def run(name, args):
    """Runs one tool. Unknown names and values of a strange kind are refused."""
    t = ALL.get(name)
    if not t:
        return False, f"there is no tool called {name}"
    args = {k: v for k, v in args.items() if re.fullmatch(r"[a-z_]{1,20}", k) and isinstance(v, (str, int, float, list, bool))}
    try:
        return t.fn(**args)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile) as e:
        if type(e).__name__ in ("URLError", "TimeoutError"):
            return False, "no internet for that right now"
        if not WIN and isinstance(e, AttributeError):
            return False, "only on Windows"
        if str(e).startswith("no: "):
            return False, str(e)[4:160]
        return False, str(e)[:120] if isinstance(e, ValueError) and "I can't find" in str(e) or "isn't" in str(e) or "is a folder" in str(e) or "no " in str(e)[:3] else f"{name.replace('_', ' ')} didn't work: {str(e)[:90]}"
