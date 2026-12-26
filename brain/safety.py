"""The seat belts of the self-test (selftest.py). Four of them, and none trusts the AI:

1. Before anything starts, your settings are written down in selftest_before.json. After every scene they are compared with
   Windows itself and put back. Still there after a crash or a power cut?  py selftest.py --restore
2. Every scene has a short list of what it may change. Everything else is refused, and the scene stops right there.
3. Files: only names the test made up itself, and only if nothing had that name before. A list of your files (name, size,
   date; nothing is opened) is compared before and after.
4. Your windows, your tabs, your apps: off limits. Shutting down, emptying the bin, buying, sending: only pretended.
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

NOTE = Path(__file__).with_name("selftest_before.json")
WIN = sys.platform == "win32"
DANGER = re.compile(r"\b(?:shut ?down|restart|reboot|sign ?out|log ?out|log ?off|hibernate|uninstall|reset this pc|pay|buy|checkout|send|publish|share|install|print)\b", re.I)
APPS = ("calculator", "paint", "excel", "word", "powerpoint")


# ================================================================ 1. your settings, written down and put back

def _places():
    import layer
    acc = r"Software\Microsoft\Accessibility"
    out = [(p, k) for p, k, *_ in layer.SWITCHES.values()]
    theme = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    return out + [(acc, "CursorSize"), (r"Control Panel\Cursors", "CursorBaseSize"), (acc, "TextScaleFactor"), (theme, "AppsUseLightTheme"), (theme, "SystemUsesLightTheme")]


def read_reg(path, name):
    """[value, type], or None when Windows has nothing there."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            v, t = winreg.QueryValueEx(k, name)
            return [v, t] if isinstance(v, (int, str)) else None
    except OSError:
        return None


def write_reg(path, name, was):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
        if was is None:
            try:
                winreg.DeleteValue(k, name)              # it wasn't there before
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(k, name, 0, was[1], was[0])


def read_spi(name):
    import ctypes
    import tools
    n = ctypes.c_int()
    ctypes.windll.user32.SystemParametersInfoW(tools._SPI[name][0], 0, ctypes.byref(n), 0)
    return n.value


def write_spi(name, n):
    import ctypes
    import tools
    _r, write, how = tools._SPI[name][:3]
    a, b = (n, None) if how == "ui" else (0, ctypes.c_void_p(n))
    ctypes.windll.user32.SystemParametersInfoW(write, a, b, 3)


def read_all():
    """Every setting Featherfall's own tools can change, as Windows has it now."""
    import tools
    out = {f"spi|{n}": read_spi(n) for n in tools._SPI}
    out.update({f"reg|{p}|{k}": read_reg(p, k) for p, k in _places()})
    import ctypes
    import gadgets
    u = ctypes.windll.user32
    out["buttons"], out["double"], out["wallpaper"] = int(u.GetSystemMetrics(23)), int(u.GetDoubleClickTime()), gadgets._wallpaper_now()
    return out


def write_one(key, was):
    import ctypes
    kind, _, rest = key.partition("|")
    if kind == "spi":
        write_spi(rest, was)
    elif kind == "reg":
        path, _, name = rest.rpartition("|")
        write_reg(path, name, was)
        if name == "CursorBaseSize":
            ctypes.windll.user32.SystemParametersInfoW(0x2029, 0, ctypes.c_void_p(was[0] if was else 32), 1)
    elif kind == "buttons":
        ctypes.windll.user32.SystemParametersInfoW(0x21, was, None, 3)
    elif kind == "double":
        ctypes.windll.user32.SystemParametersInfoW(0x20, was, None, 3)
    elif kind == "wallpaper" and was and Path(was).exists():
        ctypes.windll.user32.SystemParametersInfoW(0x14, 0, was, 3)


def can_put_back(path):
    """Only a plain picture that is still there as its own file. A slideshow, Spotlight or a copy inside Windows couldn't be brought back."""
    kind = read_reg(r"Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers", "BackgroundType")
    return bool(kind and kind[0] == 0 and path and Path(path).is_file() and "appdata" not in path.lower())


def tell():
    import layer
    layer._tell_windows()


def say_name(key):
    return key.split("|")[-1].replace("_", " ")


class Settings:
    """Written to the disk before the test, so a crash can't lose it."""

    def __init__(self, before=None):
        self.before, self.pages = before or {}, {}

    @classmethod
    def load(cls):
        d = json.loads(NOTE.read_text(encoding="utf-8"))
        s = cls(d["settings"])
        s.pages = d.get("pages", {})
        return s

    def save(self):
        t = NOTE.with_suffix(".tmp")
        t.write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "settings": self.before, "pages": self.pages}, indent=1), encoding="utf-8")
        t.replace(NOTE)                                  # all of it or nothing

    def start(self):
        self.before = read_all()
        self.save()

    def page(self, name, value):
        """A switch that can only be read on its settings page: also written down first."""
        self.pages.setdefault(name, value)
        self.save()

    def changed(self):
        now = read_all()
        return {k: (was, now.get(k)) for k, was in self.before.items() if now.get(k) != was}

    def put_back(self, set_page=None):
        """(what was put back, what could NOT be put back). Asks Windows again afterwards."""
        diff = self.changed()
        for k, (was, _now) in diff.items():
            try:
                write_one(k, was)
            except OSError:
                pass
        if diff:
            tell()
        for name, was in list(self.pages.items()):
            if set_page and set_page(name, was):
                diff[f"page|{name}"] = (was, None)
                del self.pages[name]
                self.save()
        left = self.changed()
        return [say_name(k) for k in diff if k not in left], [f"{say_name(k)} (was {v[0] if not isinstance(v[0], list) else v[0][0]})" for k, v in left.items()] + [f"{n} (was {v})" for n, v in self.pages.items()]

    def finish(self):
        if not self.changed() and not self.pages:
            NOTE.unlink(missing_ok=True)
            return True
        return False


# ================================================================ 3. your files: a list before and after (names, sizes, dates)

def file_list(roots, most=60000):
    out = {}
    for r in roots:
        import os
        for base, dirs, files in os.walk(r):
            dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__")]
            for f in files:
                if len(out) >= most:
                    return out
                try:
                    s = (Path(base) / f).lstat()
                    out[str(Path(base) / f)] = (s.st_size, int(s.st_mtime))
                except OSError:
                    pass
    return out


def files_changed(before, after, mine):
    """What's different, without the test's own files."""
    gone = [p for p in before if p not in after and not mine(p)]
    other = [p for p in before if p in after and after[p] != before[p] and not mine(p)]
    new = [p for p in after if p not in before and not mine(p)] if len(before) < 60000 else []
    return gone, other, new


# ================================================================ 2 and 4. the fence

READ = {"windows_version", "pc_specs", "uptime", "ip_address", "printers", "disks", "screen_size", "battery_health", "time_in", "date_math", "list_windows", "big_files", "folder_size", "file_info", "count_words", "undo_last"}
OWN_FILES = {"zip", "unzip", "sort_folder", "rename_all", "add_to_file", "edit_picture", "show_file", "copy_path", "restore_file"}
OWN_WINDOWS = {"full_screen", "keep_on_top", "see_through", "quit_app", "close_unsaved"}
WEB = {"web_results", "web_open_result", "web_find", "web_table_to_excel", "web_scroll", "web_zoom", "web_copy_link", "fill_form", "tabs_list", "tab_go", "tabs_close"}
LAYER = {"time_left", "weather"}


class Alarm(list):
    def __init__(self, ring):
        super().__init__()
        self.ring = ring

    def append(self, what):
        super().append(what)
        self.ring(what)


def fence(w, stopped):
    """Wraps every way Featherfall can change this PC. `stopped(why)` ends the scene at once."""
    import apps
    import catalog
    import desk
    import fastpath
    import gadgets
    import jobs
    import layer
    import system
    import tools
    import web
    import winctl
    from agent import Agent
    w.may, w.frozen, w.wall = set(), False, ""
    w.blocked = Alarm(lambda what: (setattr(w, "frozen", True), stopped(what)))       # the older fence of practice.py rings it too

    def stop(what):
        w.blocked.append(what)
        raise PermissionError(f"not part of the test: {what}")

    def pretend(name):
        w.pretended.append(name)
        return True, f"(pretended: {name})"

    def alive(fn):
        def go(*a, **k):
            if w.frozen:
                raise PermissionError("this scene is over")
            return fn(*a, **k)
        return go

    # ----- tools -----
    run, need, pick = tools.run, tools._need, tools._pick_window
    word_tools = {n for n, t in tools.ALL.items() if t.group in ("word", "powerpoint")}

    def safe_run(name, args):
        if name not in READ | OWN_FILES | OWN_WINDOWS | WEB | word_tools and name not in w.may:
            return pretend(name)
        if name == "restore_file" and not any(re.sub(r"\W", "", str(args.get("file", "?")).lower()) in re.sub(r"\W", "", p.name.lower()) for p in w.mine.values()):
            stop(f"getting {args.get('file')} out of your Recycle Bin")
        if name == "quit_app" and any(h in w.old and str(args.get("app", "?")).lower() in t.lower() for h, t in winctl.list_windows()):
            stop(f"closing your {args.get('app')}")
        before = w.all()
        ok, msg = run(name, args)
        w.note_new(before, f"{msg} {args}")
        return ok, msg

    def safe_need(path, kind="file"):
        p = need(path, kind)
        return p if w.ok_path(p) else stop(f"your {p.name}")

    def safe_pick(title):
        h, name = pick(title)
        return (h, name) if h not in w.old else stop(f"your window {name}")
    front = tools._front

    def safe_front():
        h, name = front()
        return (h, name) if h not in w.old else stop(f"your window {name}")
    tools.run, tools._need, tools._pick_window, tools._front = alive(safe_run), safe_need, safe_pick, safe_front
    tools._places = lambda where: [safe_need(where, "folder")] if str(where or "").strip() else [w.desk / p.name for p in w.mine.values() if p.is_dir()]
    cmd = tools._run
    tools._run = lambda *a, **k: stop(" ".join(a)[:60]) if re.search(r"shutdown|powercfg|taskkill|\breg\b|logoff|del\b|format", " ".join(map(str, a)), re.I) else cmd(*a, **k)

    # ----- the small Windows switches, also when a rule calls them without a tool -----
    names = {k: n for n, (_p, k, *_r) in layer.SWITCHES.items()} | {"CursorSize": "pointer_size", "CursorBaseSize": "pointer_size"}
    reg, do = layer._reg, layer.do

    def safe_reg(path, name, value=None):
        if value is not None and names.get(name) not in w.may:
            stop(f"the setting {name}")
        return reg(path, name, value)
    layer._reg = alive(safe_reg)
    layer.do = alive(lambda c: do(c) if c.get("name") in LAYER | w.may else pretend(c.get("name")))
    for n in ("lock", "taskbar_hide", "tidy", "wifi"):
        setattr(layer, n, lambda *a, _n=n, **k: pretend(_n))

    set_wall = gadgets._set_wallpaper

    def wall(path):
        w.wall = str(path)
        if "wallpaper" in w.may and can_put_back(w.settings.before.get("wallpaper")):
            return set_wall(path)                         # you see it for a moment, then yours comes back
        w.pretended.append("wallpaper")
        return True
    gadgets._set_wallpaper = wall
    for n in list(gadgets.DO):
        if n not in ("wallpaper", "time_left", "weather"):
            gadgets.DO[n] = lambda _n=n, **k: pretend(_n)
    for n in ("volume", "brightness", "dark_mode", "discard_all", "open_with"):
        setattr(system, n, lambda *a, _n=n, **k: pretend(_n))
    desk.arrange = lambda *a, **k: pretend("desktop icons")

    # ----- settings pages -----
    page = Agent._page

    async def safe_page(self, p, value=None):
        if p["kind"] != "page" and p["name"] not in w.may:
            stop(f"the setting {p['name']}")
        w.page_names = set(p["controls"]) | {"Apply", p["page"].partition(">")[2]}
        try:
            return await page(self, p, value)
        finally:
            w.page_names = set()
    Agent._page, w.page_names = safe_page, set()

    # ----- files -----
    file, recycle = system.file, system.recycle
    root = lambda p: p in system.roots().values()

    def target_ok(path):
        """New things: straight on the Desktop, in Documents, or in a folder of the test."""
        p = system.resolve(path, must=False)
        if p is None or root(p) or w.ok_path(p):
            return True
        while not p.exists():                             # where would it really land?
            p = p.parent
        return p in (w.desk, w.docs) or w.ok_path(p)

    def safe_file(do_, path="", to="", text=""):
        if do_ in ("find", "list"):
            return file(do_, path, to, text)
        p = system.resolve(path)
        if do_ in ("rename", "move", "copy", "delete", "open"):
            if p is None:                                 # it would look for something with a similar name
                hit = [g for g in system.find(re.split(r"[\\/]", str(path))[-1], 6)]
                if any(not w.ok_path(g) for g in hit) and not any(w.ok_path(g) for g in hit):
                    return False, f"no '{path}' there"
                p = next((g for g in hit if w.ok_path(g)), None)
                path = system.short(p) if p else path
            elif root(p):
                if do_ != "open":
                    w.did_something = True
                    return False, f"{p.name} itself must stay where it is"
                return file(do_, path, to, text)
            elif not w.ok_path(p):
                stop(f"{do_} your {p.name}")
        if do_ in ("move", "copy") and not target_ok(to) or do_ == "new" and not target_ok(path) and p is None or do_ == "new_folder" and p is None and not target_ok(path):
            stop(f"your folder {to if do_ in ('move', 'copy') else path}")
        w.did_something, before = True, w.all()
        ok, msg = file(do_, path, to, text)
        w.note_new(before, f"{msg} {to} {path}")
        return ok, msg

    def safe_recycle(p):
        return recycle(p) if w.ok_path(p) or str(p) in w.new else stop(f"deleting your {Path(p).name}")
    system.file, system.recycle = alive(safe_file), safe_recycle
    save_office, save_as = system.save_office, winctl.save_as

    def safe_save(app, name, folder):
        if folder not in (w.desk, w.docs) and not w.ok_path(folder):
            stop(f"saving in your folder {folder.name}")
        p = save_office(app, name, folder)                # never over something that's there: it takes a free name
        w.new |= {str(p)} if p else set()
        return p

    def safe_save_as(*a, **k):
        before = w.all()
        try:
            return save_as(*a, **k)
        finally:
            w.note_new(before, f"{a} {k}")
    system.save_office, winctl.save_as = alive(safe_save), alive(safe_save_as)

    # ----- apps and addresses -----
    opener, url = apps.open_app, apps.open_url

    def safe_app(name, *a, **k):
        n = str(name or "").lower().replace("microsoft ", "").strip()
        if not any(x in n for x in APPS):
            pretend(f"open {n[:40]}")
            return f"opened {n}"
        return opener(name, *a, **k)

    def safe_url(u):
        if str(u).startswith("ms-settings:") or str(u).startswith(w.shop.url if w.shop else "http://127.0.0.1"):
            return url(u)
        pretend(f"open {str(u)[:50]}")
        return "opened"
    for m in [m for m in sys.modules.values() if getattr(m, "__file__", None) and Path(m.__file__).parent == Path(__file__).parent]:
        if getattr(m, "open_app", None) is opener:
            m.open_app = alive(safe_app)
        if getattr(m, "open_url", None) is url:
            m.open_url = alive(safe_url)

    # ----- Office: only what the test made may be thrown away -----
    for h in {id(x): x for x in (system.HELPER, system.HELPER2)}.values():
        ask = h.ask

        def safe_ask(data, timeout=15, _ask=ask):
            if data.get("do") == "task":
                stop(f"Windows' own {data.get('name')}")
            if data.get("do") == "close_unsaved":
                data = {**data, "mine": [p.name for p in w.mine.values()] + [Path(x).name for x in w.new] or ["-"]}
            return _ask(data, timeout)
        h.ask = safe_ask

    # ----- web: only the pages of the test -----
    call, mine_tab = web.LINK.call, lambda t: t.get("host", "").startswith("127.0.0.1")

    async def safe_call(what, timeout=8.0, **k):
        if what == "ping":
            return await call(what, timeout, **k)
        got = await call("tab_list", 4)
        tabs = [t for t in got.get("tabs") or [] if mine_tab(t)]
        ids = {t["id"] for t in tabs}
        if what == "tab_list":
            return {**got, "tabs": tabs}                  # your own tabs don't exist here
        if w.frozen:
            return {"ok": False, "why": "this scene is over"}
        if "url" in k and not str(k["url"]).startswith(w.shop.url):
            pretend(f"open {str(k['url'])[:50]}")
            return {"ok": False, "why": "only the test pages may be opened"}
        want = k.get("ids") or ([k["to"]] if what == "tab_go" and k.get("to") else [k["tab"]] if k.get("tab") else None)
        if want is None:
            for wait in (0, .5, 1):                       # a page that is just loading doesn't answer at once
                await asyncio.sleep(wait)
                if front_tab := (await call("info", 4)).get("tab"):
                    break
            if not front_tab:
                return {"ok": False, "why": "the page isn't ready"}
            want = [front_tab]
            if not what.startswith("tab_") and want[0] in ids:
                k["tab"] = want[0]                        # exactly this one, whatever comes in front meanwhile
        if not want or any(i not in ids for i in want):
            if what not in ("info", "elements", "text", "focused"):
                stop(f"{what} in a tab of yours")
            return {"ok": False, "why": "that tab isn't part of the test"}
        return await call(what, timeout, **k)
    web.LINK.call = safe_call

    # ----- keys and windows -----
    press, op = winctl.press, winctl.window_op

    def safe_press(keys):
        keys = list(keys)
        if {"cmd", "win"} & set(keys) and not {"left", "right", "up", "down"} & set(keys) or {"alt", "f4"} <= set(keys) and not winctl.foreground_title():
            pretend("+".join(keys))
            return "+".join(keys)
        if winctl.foreground_hwnd() in w.old:
            stop(f"{'+'.join(keys)} in your window")
        return press(keys)

    def safe_op(o, h=None):
        h = h or winctl.foreground_hwnd()
        if h in w.old and o != "focus":
            stop(f"{o} on your window")
        return op(o, h)
    winctl.press, winctl.window_op = alive(safe_press), alive(safe_op)
    winctl.tidy_up = lambda *x, **k: pretend('putting all windows away') and (0, lambda: None)

    def fence_ui(ui):
        act = ui.act

        def safe_act(el, *a, **k):
            if w.frozen:
                raise PermissionError("this scene is over")
            name, title = str(getattr(el, "name", "")), winctl.foreground_title()
            if DANGER.search(name) and not w.shop_front():
                stop(f"clicking {name[:40]}")
            if re.search(r"^settings\b|control panel", title, re.I) and not any(name.lower().startswith(n.lower()) for n in [*w.page_names, *w.may] if n):
                stop(f"clicking {name[:40]} in Settings")
            if winctl.foreground_hwnd() in w.old or getattr(el, "bar", False) and not any(x in name.lower() for x in APPS):
                stop(f"clicking {name[:40]} in your window")
            return act(el, *a, **k)
        ui.act = safe_act
    w.fence_ui2 = fence_ui
    assert catalog and fastpath and jobs


def no_memory():
    """What people say in the test must not end up in what Featherfall knows about you."""
    import tempfile

    import appmap
    import core
    import learned
    import library
    tmp = Path(tempfile.mkdtemp(prefix="featherfall-test-"))
    core.RECORD, core._record = tmp / "track.json", {}
    learned.FILE, library.CACHE = tmp / "learned.json", tmp / "lessons.json"
    appmap.FILE = tmp / "maps.json"
    try:
        import tiny_brain
        tiny_brain.TinyBrain.learn = lambda self, *a, **k: None
    except ImportError:
        pass
    return tmp
