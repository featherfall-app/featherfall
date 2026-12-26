"""The Featherfall layer: Windows without the screen. One list of exact actions, for plain sentences and for every AI.

The AI only decides WHAT. Each action here goes through a door Windows already has (settings store, system calls, web services),
checks its own result, and most can be undone. An AI call only gets the few actions that fit the request (menu), so it stays
short and cheap. Not in this list? Then the autopilot reads the buttons on the screen, like before.

    py layer.py              the whole list
    py layer.py "sentence"   what a sentence would do, and which actions an AI would be offered (does nothing)
"""
import ctypes
import re
import subprocess
import sys

import gadgets
import system

WIN = sys.platform == "win32"
EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"

# name -> (key, value name, {choice: number}, how to say it)
SWITCHES = {
    "taskbar_icons": (EXPLORER, "TaskbarAl", {"left": 0, "center": 1}, "the taskbar icons are {}"),
    "file_extensions": (EXPLORER, "HideFileExt", {"on": 0, "off": 1}, "file endings like .txt are {}"),
    "hidden_files": (EXPLORER, "Hidden", {"on": 1, "off": 2}, "hidden files are {}"),
    "clock_seconds": (EXPLORER, "ShowSecondsInSystemClock", {"on": 1, "off": 0}, "seconds in the clock are {}"),
    "transparency": (r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", {"on": 1, "off": 0}, "see-through windows are {}"),
    "print_screen_key": (r"Control Panel\Keyboard", "PrintScreenKeyForSnippingEnabled", {"on": 1, "off": 0}, "the Print Screen key opening the snipping tool is {}"),
    "taskbar_search": (r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", {"off": 0, "icon": 1, "box": 2, "on": 2}, "search on the taskbar is {}"),
}


def _reg(path, name, value=None):
    """Reads or writes one number of your own settings (never of the whole PC)."""
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
        if value is not None:
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, int(value))
        try:
            return winreg.QueryValueEx(k, name)[0]
        except FileNotFoundError:
            return None


def _tell_windows(what="TraySettings"):
    done = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p(what), 2, 300, ctypes.byref(done))
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x1000, None, None)


def switch(name, value="on"):
    if not WIN:
        return False, "only on Windows"
    path, key, choices, say = SWITCHES[name]
    value = {"true": "on", "false": "off", "show": "on", "hide": "off", "shown": "on", "hidden": "off", "middle": "center", "centre": "center"}.get(str(value).lower(), str(value).lower())
    if value not in choices:
        return False, f"{name} can be: {', '.join(choices)}"
    old = _reg(path, key)
    ok = _reg(path, key, choices[value]) == choices[value]
    _tell_windows()
    if old is not None and old != choices[value]:
        def back():
            _reg(path, key, old)
            _tell_windows()
        system._undoable(name.replace("_", " "), back)
    return ok, say.format(value)


def pointer_size(value="bigger"):
    """1 (normal) to 15."""
    if not WIN:
        return False, "only on Windows"
    acc, cur = r"Software\Microsoft\Accessibility", r"Control Panel\Cursors"
    old = _reg(acc, "CursorSize") or 1
    v = str(value).lower()
    n = {"bigger": old + 2, "smaller": old - 2, "normal": 1, "default": 1, "biggest": 15}.get(v) or int(float(v))
    n = max(1, min(15, n))

    def put(k):
        _reg(acc, "CursorSize", k)
        _reg(cur, "CursorBaseSize", 32 + (k - 1) * 16)
        return ctypes.windll.user32.SystemParametersInfoW(0x2029, 0, ctypes.c_void_p(32 + (k - 1) * 16), 1)
    ok = put(n)
    if n != old:
        system._undoable("the mouse pointer size", lambda: put(old))
    return bool(ok), f"mouse pointer size is {n} of 15" + (" (normal)" if n == 1 else "")


def taskbar_hide(value="on"):
    """Hide the taskbar until the mouse touches the edge."""
    if not WIN:
        return False, "only on Windows"
    from ctypes import wintypes as w

    class BAR(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("hwnd", w.HWND), ("msg", w.UINT), ("edge", w.UINT), ("rc", w.RECT), ("lp", w.LPARAM)]
    call = ctypes.windll.shell32.SHAppBarMessage
    call.restype, call.argtypes = ctypes.c_size_t, [w.DWORD, ctypes.POINTER(BAR)]
    b = BAR()
    b.size, b.hwnd = ctypes.sizeof(BAR), ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
    on = str(value).lower() in ("on", "true", "1", "hide")
    b.lp = 1 if on else 2
    call(0x0A, ctypes.byref(b))
    now = bool(call(0x04, ctypes.byref(b)) & 1)
    if now == on:
        system._undoable("the taskbar", lambda: taskbar_hide("off" if on else "on"))
    return now == on, f"the taskbar {'hides by itself' if on else 'always shows'}"


def taskbar_size(value=""):
    return False, "Windows 11 can't make only the taskbar bigger. Display scale makes everything bigger, the taskbar too"


def tidy(value=""):
    """The window in front stays, everything else goes to the taskbar. "undo that" brings all of it back."""
    import winctl
    keep = winctl.foreground_title()
    n, back = winctl.tidy_up()
    if not n:
        return True, "your screen is tidy already"
    system._undoable("tidying the screen", back)
    return True, f"put {n} window{'s' if n != 1 else ''} away and kept {re.split(r' [-–] ', keep)[0][:40] or 'the desktop'}. Say undo that to bring them back"


def focus(minutes=25):
    """"I need to focus": one window, and a timer that tells you when to take a break."""
    ok, msg = tidy()
    gadgets.set_timer(int(float(minutes) * 60), "time for a break")
    return True, f"focus time: only this window, and I'll tell you to take a break in {int(float(minutes))} minutes"


def lock(value=""):
    return (bool(ctypes.windll.user32.LockWorkStation()), "locked") if WIN else (False, "only on Windows")


def wifi(value=""):
    if not WIN:
        return False, "only on Windows"
    out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, errors="ignore", timeout=8, creationflags=0x08000000).stdout
    name, sig = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M), re.search(r"(\d+)%", out)
    if name:
        return True, f"you're on {name[1].strip()}" + (f", signal {sig[1]}%" if sig else "")
    got = system.HELPER2.ask({"do": "fact", "name": "network"}, 10)          # with Location off, Windows hides the name there, but not here
    return bool(got.get("ok")), got.get("say") or "Windows didn't say"


G = gadgets.DO
# name: (what runs, words in a request that make it useful, how an AI writes it)
ACTIONS = {
    "timer": (lambda minutes=0, seconds=0, label="", **_: gadgets.set_timer(int(float(minutes) * 60 + float(seconds)), label), r"timer|remind|minutes?|countdown", '{"op":"do","name":"timer","minutes":5,"label":""}   label = what to remind them of'),
    "alarm": (lambda time="", label="", **_: gadgets.alarm(int(time.split(":")[0]), int(time.split(":")[1]), "", label), r"alarm|wake me", '{"op":"do","name":"alarm","time":"07:30"}'),
    "stop_timers": (lambda **_: gadgets.stop_timers(), r"timers?|alarms?", '{"op":"do","name":"stop_timers"}'),
    "time_left": (lambda **_: gadgets.time_left(), r"timer|left", '{"op":"do","name":"time_left"}'),
    "weather": (lambda place="", day="today", **_: gadgets.weather(place, day), r"weather|rain|snow|temperature|forecast|cold|hot|umbrella|jacket", '{"op":"do","name":"weather","place":"Denver","day":"tomorrow"}'),
    "screenshot": (lambda area="full", **_: gadgets.screenshot(area), r"screen ?shots?|snip|capture", '{"op":"do","name":"screenshot","area":"top"}   area: full, top, bottom, left, right, top left, …, middle, window. Saves a file; never use the Snipping Tool'),
    "picture": (lambda what="", where="Desktop", **_: gadgets.picture(what, where), r"image|picture|photo|pic|wallpaper|background", '{"op":"do","name":"picture","what":"dog","where":"Desktop"}   finds a free photo on the web and saves the file'),
    "wallpaper": (lambda path="", **_: gadgets.wallpaper(path), r"wallpaper|background", '{"op":"do","name":"wallpaper","path":"Desktop/dog.jpg"}   "path":"default" = Windows\' own normal picture; without path = another one of Windows\' pictures'),
    "top_apps": (lambda **_: gadgets.top_apps(), r"memory|ram|slow|laggy|heavy", '{"op":"do","name":"top_apps"}   which programs use the most memory'),
    "sketch": (lambda what="", lines=None, **_: gadgets.sketch(what, lines), r"paint", '{"op":"do","name":"sketch","what":"dragon","lines":[[[10,80],[50,20],[90,80]],[[30,60],[40,60]]]}   draws in Paint with the mouse. lines = strokes of [x,y] points in a 100x100 square, y down; 15 to 60 strokes, recognizable. No lines needed for: '
               + ", ".join(gadgets.SKETCH)),
    "pointer_size": (lambda value="bigger", **_: pointer_size(value), r"pointer|cursor|mouse", '{"op":"do","name":"pointer_size","value":"bigger|smaller|normal"}   or a number, 1 = normal … 15'),
    "taskbar_hide": (lambda value="on", **_: taskbar_hide(value), r"task ?bar", '{"op":"do","name":"taskbar_hide","value":"on"}'),
    "taskbar_size": (lambda **_: taskbar_size(), r"task ?bar", '{"op":"do","name":"taskbar_size"}   (says honestly that Windows 11 can\'t)'),
    "lock": (lambda **_: lock(), r"\block\b", '{"op":"do","name":"lock"}'),
    "tidy": (lambda **_: tidy(), r"tidy|mess|clean up|clutter", '{"op":"do","name":"tidy"}   keeps the window in front, puts all others away (can be undone)'),
    "focus": (lambda minutes=25, **_: focus(minutes), r"focus|concentrate|distract", '{"op":"do","name":"focus","minutes":25}   only this window, plus a break timer'),
    "show_timers": (lambda **_: gadgets.show_timers(), r"timer|countdown", '{"op":"do","name":"show_timers"}   the countdown on the screen. Timers are Featherfall\'s own: never open the Clock app for them'),
    "wifi": (lambda **_: wifi(), r"wi-?fi|internet|network|online", '{"op":"do","name":"wifi"}   name and signal'),
}
WORDS = {"print_screen_key": r"print ?screen|prtsc", "taskbar_icons": r"task ?bar|start button", "file_extensions": r"extensions?|file endings?|\.\w+ ending", "hidden_files": r"hidden", "clock_seconds": r"clock|seconds", "transparency": r"transparen|see.?through", "taskbar_search": r"task ?bar|search (?:box|bar)"}
for _n, (_p, _k, _c, _s) in SWITCHES.items():
    ACTIONS[_n] = ((lambda value="on", _name=_n, **_: switch(_name, value)), WORDS[_n], f'{{"op":"do","name":"{_n}","value":"{next(iter(_c))}"}}   value: {", ".join(_c)}')


def menu(goal, most=7):
    """The few actions that fit this request, written the way an AI has to write them."""
    hits = [(len(re.findall(rf"\b(?:{w})", goal, re.I)), doc) for _, w, doc in ACTIONS.values() if re.search(rf"\b(?:{w})", goal, re.I)]
    return "\n".join(doc for _, doc in sorted(hits, key=lambda h: -h[0])[:most])


def do(cmd):
    """An AI's line -> done. Unknown names and odd values are refused, never guessed."""
    name = str(cmd.get("name", ""))
    if name not in ACTIONS:
        return False, f"there is no action called {name}"
    args = {k: v for k, v in cmd.items() if k not in ("op", "name") and isinstance(v, (str, int, float, list)) and re.fullmatch(r"[a-z]+", k)}
    try:
        return ACTIONS[name][0](**args)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
        return False, "no internet for that right now" if type(e).__name__ in ("URLError", "TimeoutError") else f"{name} didn't work: {str(e)[:90]}"


# ---------- plain sentences ----------
def parse(text, last=None):
    """[(what to say, function)] when a whole sentence is plainly one of these, else None. Costs nothing."""
    got = gadgets.parse(text, last)
    if got:
        return [(gadgets.NAMES[a], lambda a=a, h=h: gadgets.run(a, h)) for a, h in got]
    t = " ".join(re.sub(r"[^\w' -]+", " ", text.lower()).split())
    t = re.sub(r"\b(?:uh+|um+|like|please) ?", "", t).strip()
    t = re.sub(r"^" + gadgets.START, "", t)
    f = lambda p: re.fullmatch(p, t)
    bar = r"(?:(?:the|my|windows|windows') )*task ?bar"
    size = r"(?:a (?:bit|big|little|lot) )?(?P<v>bigger|larger|smaller|tiny|huge|normal|big|small)"
    if m := f(rf"(?:(?:make|turn|set|change|get|increase|decrease|increase the size of|put) )?(?:(?:the|my|a|m|moice|moist) )*(?:mouse )?(?:pointer|cursor|mouse pointer)(?: size)?(?: (?:to|back to|back|the|be|is|should be))* (?:{size})(?: size)?(?: (?:it was before|again|size|please))*"):
        v = {"larger": "bigger", "big": "bigger", "huge": "biggest", "tiny": "normal", "small": "normal"}.get(m["v"], m["v"])
        return [("changing the mouse pointer", lambda: _safe(pointer_size, v))]
    if f(rf"(?:(?:make|increase the size of|get) )?{bar}(?: size)?(?: (?:is|to be|should be|be))?(?: too)? {size}(?: .*(?:size|bigger|larger))?") or f(rf"(?:increase|change) the size of {bar}|{bar} is (?:too |so |very )?(?:tiny|small)(?: .*)?"):
        return [("checking the taskbar", taskbar_size)]
    if m := f(rf"(?:move|put|set|align) (?:{bar}(?: icons| buttons)?|the start button)(?: (?:to|on|in|at))? (?:the )?(?P<v>left|center|centre|middle)(?: side)?"):
        return [("moving the taskbar icons", lambda: _safe(switch, "taskbar_icons", m["v"]))]
    if m := f(rf"(?P<v>hide|show|unhide|auto ?hide) {bar}(?: (?:automatically|again|by itself|when i don't use it))*"):
        return [("changing the taskbar", lambda: _safe(taskbar_hide, "off" if m["v"] in ("show", "unhide") else "on"))]
    if m := f(r"(?P<v>show|hide|turn on|turn off|display)(?: me)? (?:the |all )?(?P<w>file (?:name )?extensions?|hidden files(?: and folders)?|seconds (?:in|on) the clock|transparency(?: effects)?)"):
        name = {"f": "file_extensions", "h": "hidden_files", "s": "clock_seconds", "t": "transparency"}[m["w"][0]]
        return [("changing that setting", lambda: _safe(switch, name, "off" if m["v"] in ("hide", "turn off") else "on"))]
    if f(r"(?:my |the |this )?(?:screen|desktop|windows) (?:is|are|looks) (?:such |so |really |all )?(?:a mess|messy|cluttered|full)|(?:tidy|clean|clear)(?: up)? (?:my |the |this )?(?:screen|windows)(?: up)?|(?:yes )?tidy (?:it |this |everything )?up|too many (?:windows|things)(?: are)?(?: open)?"):
        return [("tidying your screen", lambda: _safe(tidy))]
    if m := f(rf"(?:i (?:need|want|have) to |help me (?:to )?|let me )(?:focus|concentrate)(?: (?:now|better|on this|for (?P<d>{gadgets.DUR})))?|(?:start )?focus(?: mode| time)?(?: for (?P<e>{gadgets.DUR}))?"):
        return [("focus time", lambda: _safe(focus, max(1, gadgets.seconds(m["d"] or m["e"] or "25 minutes") // 60)))]
    if f(r"(?:i(?: would|'d)? (?:need|want|like) )(?:to do (?:the |some |my )?(?:sums|maths?|calculations?)|(?:the |a |that |some )?(?:thing|things|app|tool|program)s? (?:to do|for|that does) (?:the |some )?(?:sums|maths?|calculations?|calculating))"):
        from apps import open_app
        return [("opening the calculator", lambda: (not (r := open_app("calculator")).startswith("couldn't"), "opened the calculator"))]
    if f(r"(?:what|which) (?:wi-?fi|wifi|network) (?:am i (?:on|using|connected to)|is this)|am i (?:online|connected(?: to (?:the internet|wi-?fi|wifi))?)"):
        return [("checking the Wi-Fi", lambda: _safe(wifi))]
    if f(r"lock (?:the |my |this )?(?:computer|pc|laptop|screen)"):
        return [("locking the PC", lambda: _safe(lock))]
    return None


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        return False, f"that didn't work: {str(e)[:90]}"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        s = " ".join(sys.argv[1:])
        p = parse(s)
        print("Done here, no AI:", ", then ".join(x for x, _ in p) if p else "no")
        print("\nOffered to an AI:\n" + (menu(s) or "(nothing special: files, Excel, windows, buttons)"))
    else:
        print("\n".join(d for _, _, d in ACTIONS.values()))
