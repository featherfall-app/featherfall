"""The catalog: everything Featherfall can do on this PC in one list, found by meaning.

What's in it: Featherfall's direct tools, files, Excel, Word, PowerPoint, windows, web pages, Windows settings, every task of the
Control Panel and every installed app (read from this PC once a week).
You or an AI describe what's wanted in any words -> the few entries that fit, in a few milliseconds, on this PC, for $0.
So an AI never needs the whole list (slow, expensive, confusing) and never has to guess what exists.

    py catalog.py                          how many entries there are
    py catalog.py "make the words bigger"  what fits (does nothing)
    py catalog.py --index                  read this PC's apps and Control Panel again
"""
import difflib
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import consent
import layer
import meaning
import office  # noqa: F401  (adds Word and PowerPoint)
import pages
import system
import tools
import winctl

INDEX = Path(__file__).with_name("pc_index.json")
PAGES = {p["name"]: p for p in pages.load()}
SPOTS = {}                               # every other setting of this Windows, from its own list: which page it's on

# Featherfall's older actions, described for the search
ABOUT = {
    "timer": ("starts a countdown timer, or reminds you of something in some minutes", "countdown remind reminder minutes alert tell me when egg"),
    "alarm": ("rings at a clock time", "wake me up morning clock at seven"),
    "stop_timers": ("stops all timers and alarms", "cancel countdown end ringing"),
    "time_left": ("tells how long the timer still runs", "remaining how much longer"),
    "weather": ("weather now or in the next days for any city", "rain snow temperature forecast umbrella jacket cold hot sunny outside"),
    "screenshot": ("takes a picture of the screen or a part of it and saves it", "capture snip print screen half top left picture of my screen"),
    "picture": ("finds a free photo of something on the web and saves it as a file", "image download photo pic of animal place"),
    "wallpaper": ("changes the desktop background picture", "background desktop picture image change something else boring default normal original back"),
    "top_apps": ("tells which programs use the most memory", "slow laggy ram heavy what is slowing down computer"),
    "sketch": ("draws something in Paint with the mouse", "paint drawing house in the paint app"),
    "pointer_size": ("makes the mouse pointer bigger or smaller", "cursor arrow size can't see mouse"),
    "taskbar_hide": ("hides the taskbar until the mouse touches the edge, or shows it", "auto hide bar at the bottom disappear"),
    "taskbar_size": ("tells honestly that Windows 11 can't resize only the taskbar", "taskbar bigger tiny"),
    "lock": ("locks the PC", "lock screen leaving away"),
    "tidy": ("keeps the window in front and puts all others away", "mess clutter too many windows clean up my screen declutter"),
    "focus": ("one window and a break timer, to concentrate", "concentrate study distracted pomodoro work mode"),
    "show_timers": ("shows the countdown on the screen", "see timer window display"),
    "wifi": ("tells which Wi-Fi this PC is on and how strong it is", "internet network name signal connected online"),
    "taskbar_icons": ("puts the taskbar icons left or in the middle", "start button position center corner like windows 10"),
    "file_extensions": ("shows or hides file endings like .txt", "file type ending name extension"),
    "hidden_files": ("shows or hides hidden files", "invisible files folders"),
    "clock_seconds": ("shows seconds in the taskbar clock", "time clock exact"),
    "transparency": ("see-through effect of windows and taskbar on or off", "glass blur effects"),
    "print_screen_key": ("the Print Screen key opens the snipping tool, or not", "prtsc screenshot key button keyboard"),
    "taskbar_search": ("the search box on the taskbar: off, icon or box", "remove search bar bottom"),
}
# Exact actions with their own words: (name, what it does, other words, how an AI writes it)
OPS = [
    ("open file", "opens one of your files", "show document picture pdf video", '{"op":"file","do":"open","path":"Documents/budget.xlsx"}'),
    ("find file", "looks for a file by its name", "where is search lost locate", '{"op":"file","do":"find","path":"budget"}'),
    ("list folder", "tells what is in a folder", "what files are in show contents", '{"op":"file","do":"list","path":"Downloads"}'),
    ("new folder", "makes a folder", "create directory called folder inside another subfolder", '{"op":"file","do":"new_folder","path":"Desktop/school"}'),
    ("new text file", "makes a text file with words in it", "create note txt save this list", '{"op":"file","do":"new","path":"Desktop/ideas.txt","text":"…"}'),
    ("rename file", "gives a file or folder another name", "call it name change", '{"op":"file","do":"rename","path":"Desktop/a.txt","to":"b.txt"}'),
    ("move file", "moves a file or folder to another folder", "put into transfer inside document essay picture", '{"op":"file","do":"move","path":"Desktop/a.txt","to":"Documents/school"}'),
    ("copy file", "copies a file or folder", "duplicate second one", '{"op":"file","do":"copy","path":"Desktop/a.txt","to":"Documents"}'),
    ("delete file", "puts a file or folder in the Recycle Bin", "remove trash throw away get rid of", '{"op":"file","do":"delete","path":"Desktop/a.txt"}'),
    ("excel table", "makes a whole table with headings, borders and formulas in Excel", "spreadsheet budget list sheet data columns rows tracker", '{"op":"excel","do":"table","at":"A1","rows":[["Item","Cost"],["Rent",1200],["Total","=SUM(B2:B2)"]]}'),
    ("excel write", "writes values or formulas into cells", "enter number cell add row fill", '{"op":"excel","do":"write","at":"A1","rows":[["Rent",1200]]}   "at":"next" = first empty row'),
    ("excel sort", "sorts the sheet by a column", "order highest lowest cheapest first alphabet", '{"op":"excel","do":"sort","by":"B","desc":true}'),
    ("excel total", "adds up, averages, or finds the highest or lowest of a column", "sum average total mean maximum minimum all together add last column numbers", '{"op":"excel","do":"sum","at":"B:B","fn":"SUM"}   fn: SUM, AVERAGE, MAX, MIN'),
    ("excel chart", "makes a chart from the sheet", "graph pie bar line plot diagram", '{"op":"excel","do":"chart","kind":"column|pie|bar|line"}   without "at" it uses the whole table. also scatter; "name" = its title, only when they said one'),
    ("excel look", "colors, bold, money or date format in Excel", "format highlight dollars percent color cells", '{"op":"excel","do":"format","at":"B:B","bold":true,"fill":"#ffff00","number":"money"}'),
    ("excel clear", "empties cells", "delete erase contents", '{"op":"excel","do":"clear","at":"A1:C9"}'),
    ("excel rows", "deletes or inserts whole rows or columns", "remove line column add", '{"op":"excel","do":"delete","at":"3:3"}   or "insert"'),
    ("excel sheet", "adds a new sheet to the workbook, or makes a new workbook", "tab new blank excel", '{"op":"excel","do":"sheet","name":"2027"}   do "new" = a blank workbook'),
    ("volume", "sets how loud the sound is, 0 to 100", "louder quieter sound turn up down too loud", '{"op":"pc","do":"volume","value":40}'),
    ("brightness", "sets how bright the screen is, 0 to 100", "darker brighter dim screen light too dark", '{"op":"pc","do":"brightness","value":60}'),
    ("dark mode", "dark or light colors in Windows and apps", "black theme night white light mode", '{"op":"pc","do":"dark_mode","value":"on"}'),
    ("battery", "tells how full the battery is", "charge percent left power", '{"op":"pc","do":"battery"}'),
    ("free space", "tells how much room is left on the disk", "storage full gigabytes", '{"op":"pc","do":"storage"}'),
    ("side by side", "puts two to four windows next to each other", "split screen both at once compare next to corner top left bottom right arrange four", '{"op":"layout","windows":["chrome","notepad"],"areas":["left","right"]}'),
    ("arrange icons", "sorts the icons on the desktop: folders left, the rest right, in a shape, or puts one folder or file at a place", "desktop icons order rearrange tidy circle put folder in the center of my desktop", '{"op":"icons","groups":[{"what":"folders","where":"left"},{"what":"rest","where":"right"}]}'),
    ("window", "minimizes, maximizes, closes, moves or brings forward a window", "smaller hide full screen half bring front switch to", '{"op":"window","action":"left","title":"Chrome"}   action: focus, minimize, maximize, restore, close, left, right, top left, …'),
    ("save as", "saves the open document into a folder under a name", "save it keep file", '{"op":"save_as","name":"budget","where":"Documents"}'),
    ("open app", "opens an app or a website", "start launch run go to", '{"op":"open","app":"notepad"}'),
    ("attach file", "puts one of your files into the chat, e-mail or upload page that is open", "send share upload drop document photo picture video whatsapp gmail outlook telegram discord to somebody", '{"op":"attach","path":"Desktop/report.pdf","app":"whatsapp"}   sends nothing yet: then {"op":"key","name":"enter"} only if they said send'),
    ("open chat", "opens the chat with a person or group in a messaging app", "message write text to friend mom contact whatsapp telegram discord slack teams conversation", '{"op":"person","who":"Ali","app":"whatsapp"}'),
    ("drag and drop", "grabs one thing with the mouse and drops it on another, also between two windows", "pull put onto move over hold", '{"op":"drag","what":"report.pdf","to":"Homework"}'),
    ("play a game or solve a puzzle", "plays or solves what is on the screen by looking and using the mouse, like a person", "chess sudoku puzzle jigsaw cards 2048 crossword level win move pieces draw with the mouse", '{"op":"look_and_do","goal":"…what to reach, with every detail"}   for everything only a picture shows'),
    ("new notepad", "writes something in Notepad", "note write down text jot", '{"op":"open","app":"notepad"} then {"op":"type","text":"…"}'),
]


@dataclass
class Entry:
    name: str
    about: str
    words: str
    line: str
    kind: str                            # tool | page | op | task | app | web
    risk: str = "safe"
    group: str = ""


_all, _ready = None, None


def entries():
    global _all
    if _all is None:
        import web                       # adds the web tools
        import win_map                   # keys, places, settings pages
        out = [Entry(t.name.replace("_", " "), t.about, t.words, t.line(), "web" if t.group == "web" else "tool", t.risk, t.group) for t in tools.ALL.values()]
        out += [Entry(n.replace("_", " "), ABOUT[n][0], ABOUT[n][1], doc, "tool") for n, (_f, _w, doc) in layer.ACTIONS.items() if n in ABOUT]
        out += [Entry(n, a, w, line, "op", "safe", n.split()[0] if n.startswith("excel") else "") for n, a, w, line in OPS]
        named = {e.name.lower() for e in out} | set(PAGES)
        out += [Entry(n, a, w, line, "op") for n, a, w, line in win_map.rows() if n not in named]
        out += [Entry(p["name"], p["about"] + (" (Windows setting)" if p["kind"] != "page" else " (opens the settings page)"), p["words"], page_line(p), "page", "safe", "settings") for p in PAGES.values()]
        have = {e.name.lower() for e in out}
        d = index()
        for row in d.get("tasks", []):
            n, _, k = row.partition("|")
            if n and n.lower() not in have:
                have.add(n.lower())
                k = " ".join(dict.fromkeys(w for w in re.split(r"[;\s]+", k.lower()) if len(w) > 3 and w not in NOISE))
                out.append(Entry(n, "opens this page of the Control Panel", k[:220], json.dumps({"op": "do", "name": n}, ensure_ascii=False) + "   ONLY opens this Control Panel page, changes nothing", "task"))
        for row in d.get("settings", []):
            page, n, k = (row.split("|") + ["", ""])[:3]
            if n and n.lower() not in have:
                have.add(n.lower())
                SPOTS[n.lower()] = {"name": n, "about": n, "words": k, "page": page, "controls": [n], "kind": "page", "values": ""}
                out.append(Entry(n, "Windows setting", " ".join(w for w in re.split(r"[;\s]+", k.lower()) if w not in NOISE)[:160], json.dumps({"op": "do", "name": n}, ensure_ascii=False) + "   ONLY opens the settings page where this is", "spot"))
        for row in d.get("apps", []):
            n = row.partition("|")[0]
            if n and not re.search(r"uninstall|readme|help|website|documentation|release notes|faqs?\b|manual", n, re.I):
                out.append(Entry(n, "an app on this PC", "", json.dumps({"op": "open", "app": n}, ensure_ascii=False), "app"))
        _all = out
    return _all


def page_line(p):
    a = {"switch": ',"value":"on"', "choice": f',"value":"{p["values"].split(", ")[0]}"', "slider": f',"value":{p["values"].split("-")[0]}'}.get(p["kind"], "")
    a = ',"value":"on"' if p["name"] == "night light" else a
    more = f" Values: {p['values']}" if p["values"] else ""
    return f'{{"op":"do","name":"{p["name"]}"{a}}}   {p["about"]}.{more}' + (" Only opens the page" if p["kind"] == "page" else "")


# Windows gives nearly every Control Panel task these words: they say nothing
NOISE = set("best better easier easy enhance improvement make more most optimal optimise optimize adjust ajust alter change edit modify replace reset does doesn't cannot can't will won't with your control panel settings setting options option customise customize personalise personalize manage configure setup view show find".split())


# ---------- what this PC has ----------
def index():
    try:
        return json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def learn_pc(force=False):
    """Asks Windows for its Control Panel tasks and installed apps. About two seconds, once a week, in the background."""
    global _all, _ready
    d = index()
    if d and "settings" in d and not force and time.time() - d.get("at", 0) < 7 * 86400:
        return d
    new = {"at": time.time()}
    for what in ("tasks", "apps"):
        got = system.HELPER2.ask({"do": what}, 40)
        new[what] = [str(r) for r in system._list(got.get("rows"))] if got.get("ok") else d.get(what, [])
        if not got.get("ok"):
            print(f"  (catalog: Windows didn't list its {what}: {str(got.get('why'))[:80]})")
    try:
        new["settings"] = windows_settings()
    except Exception as e:                       # another Windows, another place: then without it
        print(f"  (catalog: no settings list: {type(e).__name__}: {str(e)[:60]})")
        new["settings"] = d.get("settings", [])
    if new["tasks"] or new["apps"]:
        try:
            INDEX.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        _all = _ready = None
    return new


def windows_settings():
    """Windows' own list of every setting (the one its search box uses), in plain words: ["page|name|other words"]."""
    import ctypes
    f = next(Path(r"C:\Windows\ImmersiveControlPanel\Settings").glob("AllSystemSettings*.xml"))
    raw = f.read_text(encoding="utf-8-sig", errors="ignore")
    load, buf, known, rows = ctypes.windll.shlwapi.SHLoadIndirectString, ctypes.create_unicode_buffer(2000), {}, {}

    def plain(x):
        if not x.startswith("@"):
            return x
        if x not in known:
            known[x] = buf.value if load(ctypes.c_wchar_p(x), buf, 2000, None) == 0 else ""
        return known[x]
    for part in re.findall(r"<SearchableContent.*?</SearchableContent>", raw, re.S):
        one = lambda tag: (re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", part, re.S) or ["", ""])[1].strip()
        page = re.search(r"SettingsPage(\w+)", one("SettingPaths") or one("PageID"))
        if page and page[1] in pages.URI and (d := plain(one("Description"))):
            d = re.sub(r"[|\s]+", " ", d).strip()[:90]
            rows.setdefault(d.lower(), f"{pages.URI[page[1]]}|{d}|{re.sub(r'[|]', ' ', plain(one('HighKeywords')))[:200]}")
    return list(rows.values())


def know_apps():
    """Store apps have no Start Menu file: teach Featherfall how to open them too."""
    import apps
    apps.installed_apps()
    for row in index().get("apps", []):
        n, _, where = row.partition("|")
        n = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", n.lower())).strip()
        if 2 < len(n) < 40 and "!" in where and re.fullmatch(r"[\w.\-!{}\\ ()]+", where) and not re.search(r"uninstall|readme|help", n):
            apps._PATHS.setdefault(n, "shell:AppsFolder\\" + where)


# ---------- finding ----------
W_NAME, W_WORDS, W_ABOUT = 1.0, .85, .7
OFF_TOPIC = {"word": r"\bword\b|document|essay|letter|page|heading|paragraph|text", "powerpoint": r"power ?point|slide|presentation|deck", "excel": r"excel|sheet|cell|column|row|table|chart|workbook"}


def _build():
    global _ready
    es = entries()
    vocab, spans, weights = {}, [], []
    for e in es:
        seen = {}
        for text, w in ((e.name, W_NAME), (e.words, W_WORDS), (e.about, W_ABOUT)):
            for t in meaning.tokens(text):
                s = meaning.stem(t)
                if s not in seen or seen[s][1] < w:
                    seen[s] = (t, w)
        ids = []
        for s, (t, w) in seen.items():
            ids.append((vocab.setdefault(s, (len(vocab), t))[0], w))
        spans.append(ids or [(vocab.setdefault("?", (len(vocab), "?"))[0], 0.0)])
    V = np.zeros((len(vocab), 64), np.float32)
    df = np.zeros(len(vocab), np.float32)
    for i, t in vocab.values():
        v = meaning.vec(t)
        if v is not None:
            V[i] = v
    for ids in spans:
        for i, _w in ids:
            df[i] += 1
    flat = np.array([i for ids in spans for i, _ in ids])
    fw = np.array([w for ids in spans for _, w in ids], np.float32)
    starts = np.cumsum([0] + [len(ids) for ids in spans[:-1]])
    names = [set(meaning.stem(t) for t in meaning.tokens(e.name)) for e in es]
    _ready = (es, vocab, V, np.log(1 + len(es) / (1 + df)), flat, fw, starts, names)
    return _ready


def search(text, most=8, front="", least=.24, web=None):
    """[(score, Entry)] best first."""
    es, vocab, V, idf, flat, fw, starts, names = _ready or _build()
    q = list(dict.fromkeys(meaning.tokens(text)))[:24]
    if not q:
        return []
    total, got, stems = 0.0, np.zeros(len(es), np.float32), set()
    top_idf = float(idf.max())
    for t in q:
        s = meaning.stem(t)
        stems.add(s)
        sim, v = np.zeros(len(vocab), np.float32), meaning.vec(t)
        if v is not None:
            c = V @ v
            sim = np.where(c > .5, (c - .5) * 1.3, 0).astype(np.float32)       # only near meanings count, and never as much as the word itself
        if s in vocab:
            sim[vocab[s][0]] = 1.0
        elif len(s) > 4 and v is None:           # a word nobody knows: probably misheard or a name
            for k in difflib.get_close_matches(s, vocab, 3, .8):
                sim[vocab[k][0]] = .8
        weight = float(idf[vocab[s][0]]) if s in vocab else top_idf * (.8 if v is not None else .55)
        if not sim.any():
            weight *= .3                         # a name ("Karachi") or a word no tool knows: it says nothing about which tool
        total += weight
        got += weight * np.maximum.reduceat(sim[flat] * fw, starts)
    score = got / total
    for i, n in enumerate(names):
        if n and n <= stems:
            score[i] += .12 + .05 * len(n)       # its whole name was said
    low, f = text.lower(), front.lower()
    for i, e in enumerate(es):
        if e.group in OFF_TOPIC and not re.search(OFF_TOPIC[e.group], low) and not re.search(rf"{e.group}\W*$", f):
            score[i] *= .6                       # Word's tools only when it's about Word
        elif e.group in OFF_TOPIC and re.search(rf"{e.group}\W*$", f):
            score[i] *= 1.15
        elif e.kind == "web":
            score[i] *= 0 if not web else 1.1 if winctl.BROWSER.search(f) else .8
        elif e.kind in ("task", "app"):
            score[i] *= .75 if e.kind == "task" else .85
        elif e.kind == "spot":
            score[i] *= .62                      # only when nothing better exists
    if web and (winctl.BROWSER.search(f) or re.search(r"\b(?:chrome|edge|brave|web ?(?:page|site)s?)\b", low)) and re.search(r"\b(?:excel|spreadsheet|sheet)\b", low):
        for i, e in enumerate(es):
            score[i] += .3 if e.name == "web table to excel" else 0          # from this page into Excel
    order = np.argsort(-score)[:most]
    return [(float(score[i]), es[i]) for i in order if score[i] >= least]


def shortlist(hits, most=8):
    """At most three entries that only open a page: the ones that really do something come first."""
    out, pages_only = [], 0
    for h in hits:
        if h[1].kind in ("task", "spot"):
            pages_only += 1
            if pages_only > 3:
                continue
        out.append(h)
    return out[:most]


def unnamed(text):
    """Names of your own files and folders say nothing about WHAT to do: "sort purple zone" has nothing to do with time zones."""
    low = text.lower()
    try:
        mine = [p.name if p.is_dir() else p.stem for r in list(system.roots().values())[:3] for p in r.iterdir()]
    except OSError:
        return text
    for n in sorted(mine, key=len, reverse=True):
        if len(n) > 4 and " " in n.strip():
            low = re.sub(rf"(?<!\w){re.escape(n.lower())}(?!\w)", " ", low)
    return " ".join(low.split())


EXAMPLES = None


def only_an_example(path, known):
    """The AI copied "budget" out of an example line instead of a name you said. (The name, or "")"""
    global EXAMPLES
    if EXAMPLES is None:
        EXAMPLES = {re.sub(r"\.\w+$", "", x.split("/")[-1]).lower() for e in entries() if e.kind == "tool" or '"op":"file"' in e.line for x in re.findall(r'"(?:path|to|file)":"([^"]+)"', e.line)} - {r.lower() for r in system.roots()} - {"…", "", "default", "last"}
    name = re.sub(r"\.\w{2,4}$", "", re.split(r"[\\/]", str(path))[-1]).lower().strip()
    return name if len(name) > 3 and name in EXAMPLES and name not in known.lower() else ""


def better(do, steps, shown, front=""):
    """You speak vaguely, the AI then says clearly what you want ("keep the calculator on top of all other windows").
    With those clear words the right tool is easy to find: "" or the tools it should have seen."""
    import web
    hits = search(unnamed(do), 8, front, web=web.on())
    if not hits or hits[0][0] < .8 or hits[0][1].line in shown or any(s.get("op") not in ("do", "click", "double_click", "open") for s in steps):
        return ""
    used = {str(s.get("name", "")).replace("_", " ").lower() for s in steps if s.get("op") == "do"}
    if used and max((sc for sc, e in hits if e.name in used), default=0) > hits[0][0] * .6:
        return ""
    return "\n".join(e.line for _, e in shortlist(hits, 8))


def menu(goal, front="", most=8):
    """The entries that fit, written the way an AI has to write them."""
    import web
    goal = goal.split("\n(You already tried")[0]
    hits = lambda t: shortlist(search(t, most + 8, front, web=web.on()), most)
    return "\n".join(e.line for _, e in hits(unnamed(goal)) or hits(goal))


# ---------- doing ----------
def entry(name):
    n = str(name).lower().replace("_", " ").strip()
    return next((e for e in entries() if e.kind != "app" and e.name.lower() == n), None)


def risky(cmd):
    """The question to ask first, or "". """
    e = entry(cmd.get("name", ""))
    return {"shut down": "turn the PC off", "restart": "restart the PC", "sign out": "sign you out and close all apps", "empty bin": "empty the Recycle Bin for good",
            "force quit": f"stop {cmd.get('app', 'that app')} by force and lose unsaved work in it"}.get(e.name, e.about) if e and e.risk == "ask" else ""


def page_of(cmd):
    """The settings page for this command, when that's what it is."""
    entries()
    n = str(cmd.get("name", "")).lower().strip()
    return PAGES.get(n.replace("_", " ")) or SPOTS.get(n)


def only_opens(cmd):
    """This tool shows the right page but changes nothing itself."""
    p = page_of(cmd)
    e = None if p else entry(cmd.get("name", ""))
    return bool(p and p["kind"] == "page" or e and e.kind == "task")


def do(cmd):
    """One command that needs no clicking -> (ok, what happened). Pages with a control are done by the autopilot (it can see)."""
    name = str(cmd.get("name", "")).strip()
    key = re.sub(r"[ -]+", "_", name.lower())
    args = {k: v for k, v in cmd.items() if k not in ("op", "name")} | ({"name": cmd["as"]} if "as" in cmd else {})
    if key in tools.ALL:
        return tools.run(key, args)
    if key in layer.ACTIONS:
        return layer.do({**cmd, "name": key})
    e = entry(name)
    if e and e.kind == "task":
        got = system.HELPER2.ask({"do": "task", "name": e.name})
        return bool(got.get("ok")), f"opened {e.name}" if got.get("ok") else f"Windows didn't open {e.name}"
    near = [x.name for _, x in search(name, 3) if x.kind in ("tool", "page")]
    return False, f"there is no action called {name}" + (f". There is: {', '.join(near)}" if near else "")


assert consent                            # (its rules are used by the autopilot for every click)


if __name__ == "__main__":
    if "--index" in sys.argv:
        d = learn_pc(True)
        print(f"{len(d.get('tasks', []))} Control Panel tasks, {len(d.get('apps', []))} apps")
    elif len(sys.argv) > 1:
        t = time.perf_counter()
        hits = search(" ".join(sys.argv[1:]), 8, web=True)
        ms = (time.perf_counter() - t) * 1000
        print("\n".join(f"{s:.2f}  {e.line[:150]}" for s, e in hits) or "nothing fits")
        print(f"({ms:.0f} ms, {len(entries())} entries)")
    else:
        from collections import Counter
        print(len(entries()), "things in the catalog:", dict(Counter(e.kind for e in entries())))
