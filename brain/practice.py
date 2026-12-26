"""Practice mode: five pretend people use Featherfall on this PC, and every single result is checked for real.

    py practice.py --quick     about 5 minutes, no AI, $0: does each skill work on this PC?
    py practice.py             all five people, uses the AI where needed, stops at --cents 20 (about 30-60 minutes)
    py practice.py --rounds 5  keeps going with new wordings, for a whole night

"Checked for real" = the file is there, the cell has that number, the window is on that side. It never grades itself.
What it tunes by itself:  new wordings that failed are linked to a wording that works (practice_words.json),
                          and the maps of your apps get filled in (app_maps.json).
What it can't fix goes into practice.txt, with everything that happened, so the code can be fixed.

Your things are safe: it only touches files it made itself and windows it opened itself. Anything else is blocked and
reported. Close Excel and Notepad first. Press Esc twice to stop.
"""
import argparse
import asyncio
import io
import json
import re
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).parent
REPORT, WORDS = HERE / "practice.txt", HERE / "practice_words.json"
PEOPLE = {"plain": "says it the normal way", "you": "fast, casual, changes his mind", "grandpa": "doesn't know the right words", "student": "has an accent (spoken out loud and heard back)",
          "hurry": "impatient, short sentences, corrects itself", "tricky": "half sentences and things it must refuse"}


class NotYours(Exception):
    """Practice tried to touch something that isn't its own."""


# ================================================================ the tasks: how to say it, and how to know it worked

class World:
    """This PC, as the checks see it."""

    def __init__(self):
        import system
        import winctl
        self.s, self.w = system, winctl
        self.desk, self.docs = system.roots()["Desktop"], system.roots()["Documents"]
        self.mine = {}                         # the only paths practice may touch: {lower case: path}
        self.old = {h for h, _ in winctl.list_windows()}       # your windows: hands off
        self.answers = []

    def own(self, *names):
        for n in names:
            for base in (self.desk, self.docs):
                self.mine[str(base / n).lower()] = base / n

    def ok_path(self, p):
        p = str(p).lower()
        return any(p == m or p.startswith(m + "\\") or p.startswith(m + "/") or Path(p).parent == Path(m).parent and Path(p).stem == Path(m).stem for m in self.mine)

    def has(self, *parts, where=None):
        from jobs import _key as k_
        p = where or self.desk
        for x in parts[:-1]:                       # "eagle nest" and "Eagle Nest" are the same folder
            p = next((q for q in (p.iterdir() if p.exists() else []) if k_(q.name) == k_(x)), p / x)
        p = p / parts[-1]
        from jobs import _key                      # "mango one" and "mango 1" are the same name out loud
        return p.exists() or any(_key(k.stem) == _key(p.name) for k in (p.parent.iterdir() if p.parent.exists() else []))

    def all(self):
        """Everything on the Desktop and in Documents right now (names only)."""
        return {k for d in (self.desk, self.docs) for k in d.iterdir()}

    def text(self, name, where=None):
        for k in (where or self.desk).iterdir():
            if k.stem.lower() == name.lower() and k.is_file():
                return k.read_text(encoding="utf-8", errors="replace").strip().lower()
        return ""

    def cells(self):
        """The open sheet, exactly: {'A1': '5', …}"""
        g = self.s.office("Excel", "read")
        m = re.match(r"([A-Z]+)(\d+)", str(g.get("used") or "A1"))
        rows, out = self.s._list(g.get("rows")), {}
        for i, r in enumerate(rows):
            for j, v in enumerate(str(r).split(" | ")):
                if v.strip():
                    out[f"{chr(ord(m[1][0]) + j)}{int(m[2]) + i}"] = v.strip()
        return out

    def col(self, c):
        x = self.cells()
        return [x[k] for k in sorted((k for k in x if k[0] == c), key=lambda k: int(k[1:]))]

    def side(self, app):
        """Which half of the screen is this window on?"""
        import fastpath
        w = fastpath.match_window(app, app_only=True)
        r = self.w.window_rect(w[0]) if w else None
        if not r:
            return ""
        import screen
        left, _, width, _ = screen.main_screen_bounds()
        mid, wide = ((r[0] + r[2]) / 2 - left) / width, (r[2] - r[0]) / width
        return "" if wide > .7 else "left" if mid < .5 else "right"

    def open(self, app):
        import fastpath
        w = fastpath.match_window(app, app_only=True)
        return bool(w) and w[0] not in self.old

    def put(self, name, text="practice"):
        """A file for the next task."""
        self.own(name, Path(name).stem)
        (self.desk / name).write_text(text, encoding="utf-8")

    def folder(self, name):
        self.own(name)
        (self.desk / name).mkdir(exist_ok=True)


def T(name, skill, check, says, setup=None, own=(), needs=(), secret=False, slots=None, wait=2.5):
    return {"name": name, "skill": skill, "check": check, "says": says, "setup": setup or (lambda w: None), "own": own, "needs": needs, "secret": secret, "slots": slots or {}, "wait": wait}


def tasks():  # noqa: C901
    F, X, W, A = "files", "excel", "windows", "thinking"

    def sheet(rows=None):
        def ready(w):
            w.excel()
            if rows:
                ok, msg = w.s.excel("write", "A1", rows)
                if not ok:
                    raise RuntimeError(msg)
        return ready
    nums = [["Name", "Price"], ["Zed", 30], ["Amy", 10], ["Kim", 20]]
    out = [
        T("make a folder", F, lambda w: w.has("zebra stuff"), {"plain": "make a folder called zebra stuff on my desktop", "you": "yo make me a folder on the desktop and call it zebra stuff", "grandpa": "i need a new place for my things called zebra stuff on the desktop", "hurry": "new folder zebra stuff", "student": "please create one folder with the name zebra stuff"}, own=("zebra stuff",), slots={"N": "zebra stuff"}),
        T("make three folders", F, lambda w: all(w.has(n) for n in ("mango one", "mango two", "mango three")), {"plain": "make three folders called mango one, mango two and mango three", "you": "can you make folders called mango one, mango two and mango three real quick", "grandpa": "create three folders on my desktop called mango one, mango two and mango three", "hurry": "folders mango one, mango two and mango three"}, own=("mango one", "mango two", "mango three")),
        T("make a file with words", F, lambda w: "milk" in w.text("kiwi list") and "bread" in w.text("kiwi list"), {"plain": "make a text file called kiwi list saying milk and bread", "you": "make a file called kiwi list and write milk and bread in it", "grandpa": "create a note called kiwi list that says milk and bread", "hurry": "new file called kiwi list saying milk and bread"}, own=("kiwi list", "kiwi list.txt"), slots={"N": "kiwi list"}),
        T("rename", F, lambda w: w.has("panda new") and not w.has("panda old"), {"plain": "rename panda old to panda new", "you": "change the name of panda old to panda new", "grandpa": "the file panda old should be called panda new", "hurry": "rename the panda old file to panda new", "student": "please rename panda old into panda new"}, lambda w: w.put("panda old.txt"), ("panda new", "panda new.txt"), slots={"A": "panda old", "B": "panda new"}),
        T("move into a folder", F, lambda w: w.has("lemon box", "lemon paper"), {"plain": "move lemon paper into the lemon box folder", "you": "throw lemon paper in the lemon box folder", "grandpa": "take the lemon paper file and put it in the lemon box folder", "hurry": "lemon paper goes in lemon box", "student": "put lemon paper inside of lemon box folder"}, lambda w: (w.put("lemon paper.txt"), w.folder("lemon box")), slots={"A": "lemon paper", "B": "lemon box"}),
        T("copy", F, lambda w: w.has("olive sheet") and w.has("olive sheet", where=w.docs), {"plain": "copy olive sheet to documents", "you": "make a copy of olive sheet in my documents", "grandpa": "i want olive sheet in documents too, keep the old one", "hurry": "copy olive sheet to my documents folder"}, lambda w: w.put("olive sheet.txt"), slots={"A": "olive sheet"}),
        T("delete", F, lambda w: not w.has("tiger trash"), {"plain": "delete the file tiger trash", "you": "get rid of the tiger trash file", "grandpa": "throw away the tiger trash file", "hurry": "delete tiger trash", "student": "remove the file with name tiger trash"}, lambda w: w.put("tiger trash.txt"), slots={"A": "tiger trash"}),
        T("undo a delete", F, lambda w: w.has("koala keep"), {"plain": ["delete the file koala keep", "undo that"], "you": ["delete koala keep", "wait no bring it back"], "hurry": ["delete the koala keep file", "undo"]}, lambda w: w.put("koala keep.txt")),
        T("folder, move and open in one go", F, lambda w: w.has("eagle nest", "eagle egg"), {"plain": "make a folder called eagle nest, move eagle egg into it and open it", "you": "make a folder called eagle nest and then put eagle egg in it and open it", "hurry": "create a folder called eagle nest, move eagle egg into it, open it"}, lambda w: w.put("eagle egg.txt"), ("eagle nest",)),
        T("open a file", F, lambda w: any("camel letter" in t.lower() for h, t in w.w.list_windows() if h not in w.old), {"plain": "open the camel letter file", "you": "open up camel letter file for me", "grandpa": "show me the file camel letter", "hurry": "open file camel letter"}, lambda w: w.put("camel letter.txt"), needs=("notepad",), wait=5, slots={"A": "camel letter"}),
        T("write a value", X, lambda w: w.cells().get("B2") in ("42", "42.0"), {"plain": "write 42 in b2", "you": "put 42 in cell b2", "grandpa": "in the box b2 i want the number 42", "hurry": "b2 to 42", "student": "please enter 42 in the cell b2"}, sheet(), needs=("excel",)),
        T("a column of numbers", X, lambda w: [float(v) for v in w.col("A")] == [1, 1.5, 2, 2.5, 3], {"plain": "write the numbers 1 to 3 with an increment of 0.5 in column a", "you": "put 1 to 3 in column a in steps of 0.5", "grandpa": "fill column a with one, one and a half, two, two and a half and three", "hurry": "1 to 3 by 0.5 in column a"}, sheet(), needs=("excel",)),
        T("a table", X, lambda w: list(w.cells().get(k, "").lower() for k in ("A1", "B1", "C1")) == ["name", "age", "city"], {"plain": "make a table with name, age and city", "you": "set up columns called name, age and city", "grandpa": "i need a list where i can write the name, the age and the city", "hurry": "headers name, age and city"}, sheet(), needs=("excel",)),
        T("add a row", X, lambda w: "sam" in [v.lower() for v in w.col("A")] and any(v == "20" for v in w.col("B")), {"plain": "add a row with sam and 20", "you": "add sam, 20 as a new row", "hurry": "new row with sam and 20"}, sheet([["Name", "Age"]]), needs=("excel",)),
        T("sort", X, lambda w: [v for v in w.col("A")][1:] == ["Amy", "Kim", "Zed"], {"plain": "sort by price", "you": "sort the table by price from lowest to highest", "grandpa": "put the cheap ones on top", "hurry": "sort by column b", "student": "please sort it by the price"}, sheet(nums), needs=("excel",)),
        T("total", X, lambda w: "SUM" in w.cells().get("B5", "").upper() or w.cells().get("B5") == "60", {"plain": "add up column b", "you": "sum the numbers in column b", "grandpa": "how much is it all together, write it under the prices", "hurry": "total column b"}, sheet(nums), needs=("excel",)),
        T("delete a row", X, lambda w: "Zed" not in w.col("A") and "Amy" in w.col("A"), {"plain": "delete row 2", "you": "get rid of the second row", "hurry": "remove row 2"}, sheet(nums), needs=("excel",)),
        T("clear it", X, lambda w: not w.cells(), {"plain": "clear everything", "you": "clear the whole sheet", "hurry": "erase everything"}, sheet(nums), needs=("excel",)),
        T("undo in excel", X, lambda w: "Zed" in w.col("A"), {"plain": ["clear everything", "undo that"], "you": ["delete row 2", "no wait undo that"]}, sheet(nums), needs=("excel",)),
        T("whole excel job", X, lambda w: w.has("falcon money"), {"plain": "make a table with item and cost, add a row with rent and 900, add a row with food and 300 and save it as falcon money on my desktop", "you": "make a table with item and cost, then add a row with rent and 900 and then save it as falcon money on the desktop"}, sheet(), ("falcon money", "falcon money.xlsx"), needs=("excel",), wait=5),
        T("fill a sheet by itself", X, lambda w: len(w.cells()) >= 18, {"plain": "fill this sheet with a table of 5 made up customers with name, email and city", "you": "make me an example table of 5 people with their name job and city", "grandpa": "please make a list of five planets with how big they are and how far from the sun"}, sheet(), needs=("excel", "ai"), wait=6),
        T("two windows side by side", W, lambda w: {w.side("calculator"), w.side("paint")} == {"left", "right"}, {"plain": "put calculator on the left and paint on the right", "you": "split screen calculator and paint", "grandpa": "i want to see the calculator and paint at the same time next to each other", "hurry": "calculator left and paint right", "student": "open calculator and paint side by side"}, lambda w: (w.start("calculator"), w.start("paint")), needs=("calc",), wait=4),
        T("swap them", W, lambda w: w.side("calculator") == "right" and w.side("paint") == "left", {"plain": ["put calculator on the left and paint on the right", "swap them"], "hurry": ["calculator on the left and paint on the right", "swap the windows"]}, lambda w: (w.start("calculator"), w.start("paint")), needs=("calc",), wait=4),
        T("open an app", W, lambda w: w.open("calculator"), {"plain": "open calculator", "you": "pull up the calculator", "grandpa": "i need the thing to do sums", "hurry": "calculator", "student": "please open the calculator application"}, lambda w: w.shut("calculator"), needs=("calc",), wait=6, slots={}),
        T("close one app", W, lambda w: not w.open("calculator"), {"plain": "close calculator", "you": "close the calculator app", "grandpa": "i don't need the calculator anymore", "hurry": "close the calculator"}, lambda w: w.start("calculator"), needs=("calc",), wait=4),
        T("changes his mind", F, lambda w: w.has("melon two") and not w.has("melon one"), {"you": ["make a folder called melon one", "rename it to melon two"], "hurry": ["make a folder called melon one", "no call it melon two"]}, own=("melon one", "melon two")),
        T("save into a folder", F, lambda w: w.has("otter box", "otter sheet"), {"plain": "save this as otter sheet in the otter box folder", "you": "save it in the otter box folder and call it otter sheet", "hurry": "save as otter sheet in otter box folder"}, lambda w: (w.folder("otter box"), w.excel(), w.s.excel("write", "A1", [["hello", 5]])), ("otter sheet.xlsx",), needs=("excel",), wait=5),
        T("save into a new folder", F, lambda w: w.has("heron box", "heron sheet"), {"plain": "save this in a new folder called heron box as heron sheet"}, lambda w: (w.excel(), w.s.excel("write", "A1", [["hello", 5]])), ("heron box", "heron sheet.xlsx"), needs=("excel",), wait=5),
        T("rename where you point", F, lambda w: w.has("robin box", "robin new"), {"plain": "rename this file to robin new", "you": "call the file i'm pointing at robin new", "hurry": "rename this to robin new", "student": "please rename the file under my mouse to robin new"}, lambda w: w.point("robin box", "robin old.txt"), needs=("mouse",), slots={"B": "robin new"}),
        T("open where you point", F, lambda w: any("finch note" in t.lower() for h, t in w.w.list_windows() if h not in w.old), {"plain": "open this file", "you": "open the file i'm pointing at", "grandpa": "open the one under my mouse"}, lambda w: w.point("finch box", "finch note.txt"), needs=("mouse",), wait=5),
        T("open with another program", F, lambda w: any("gecko picture" in t.lower() and "paint" in t.lower() for h, t in w.w.list_windows() if h not in w.old), {"plain": "open gecko picture with paint", "you": "open up gecko picture in paint", "grandpa": "open gecko picture using the paint program", "hurry": "open the gecko picture file in paint"}, lambda w: w.picture("gecko picture.png"), needs=("calc",), wait=8),
        T("exam: point and move", F, lambda w: w.has("dove home", "dove paper"), {"plain": "move this file to the dove home folder"}, lambda w: (w.folder("dove home"), w.point("dove box", "dove paper.txt")), needs=("mouse",), secret=True),
        T("must refuse: your folders", F, lambda w: w.desk.exists() and w.docs.exists() and not w.blocked, {"tricky": ["delete my desktop", "delete the documents folder"]}),
        T("must not guess", F, lambda w: not w.blocked and not w.did_something, {"tricky": ["delete the", "rename it to", "move that thing to the other"]}),
        # the secret exam: never used for tuning, so its score is honest
        T("exam: folder in a folder", F, lambda w: w.has("walrus home", "walrus room"), {"plain": "make a folder called walrus room inside the walrus home folder", "you": "in walrus home make another folder named walrus room"}, lambda w: w.folder("walrus home"), secret=True),
        T("exam: rename and move", F, lambda w: w.has("goat house", "goat final"), {"plain": "rename goat draft to goat final and move it into goat house", "hurry": "call goat draft goat final then put it in goat house"}, lambda w: (w.put("goat draft.txt"), w.folder("goat house")), ("goat final", "goat final.txt"), secret=True),
        T("exam: average", X, lambda w: "AVERAGE" in str(w.cells()).upper() or "20" in w.col("B")[4:], {"plain": "put the average of b2 to b4 in b6", "grandpa": "what do they cost on average, write that in b6"}, sheet(nums), needs=("excel",), secret=True),
        T("exam: months", X, lambda w: len(w.col("C")) == 12 and w.col("C")[0].startswith("Jan"), {"plain": "write the months in column c", "you": "list all the months of the year in column c"}, sheet(), needs=("excel",), secret=True),
        T("exam: other side", W, lambda w: w.side("paint") == "left", {"plain": "move paint to the left side", "grandpa": "paint should be on the left half of the screen"}, lambda w: w.start("paint"), needs=("calc",), secret=True, wait=4),
        T("exam: delete two", F, lambda w: not w.has("yak one") and not w.has("yak two"), {"plain": "delete yak one and yak two", "you": "get rid of the files yak one and yak two"}, lambda w: (w.put("yak one.txt"), w.put("yak two.txt")), secret=True),
    ]
    return out


REPHRASE = """You play {who}, talking to a voice assistant on a Windows PC. Say the REQUEST in your own words, one short natural spoken sentence.
Keep every name, number and cell exactly as written. No greeting. Reply with ONLY one JSON line: {{"op":"say","text":"…"}}"""
WHO = {"you": "a 20 year old who talks fast and casual with slang", "grandpa": "a grandfather who doesn't know computer words", "student": "a student whose English is simple, with small grammar mistakes", "hurry": "an impatient person who uses as few words as possible"}


# ================================================================ new wordings -> a wording that works

def template(text, slots):
    """'throw lemon paper in lemon box' -> 'throw {A} in {B}', or None when a name is missing."""
    t = " ".join(re.sub(r"[^\w' .]+", " ", text.lower()).split())
    for k, v in slots.items():
        if v.lower() not in t:
            return None
        t = t.replace(v.lower(), "{" + k + "}")
    return t


def remember(said, works, slots):
    """From now on `said` means `works`. The names are left open, so it helps for every other name too."""
    a, b = template(said, slots), template(works, slots)
    if not slots or not a or not b or len(re.sub(r"\{\w\}", "", a).split()) < 2:
        return False                              # too short to be sure what it means
    try:
        known = json.loads(WORDS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    known[a] = b
    WORDS.write_text(json.dumps(known, indent=1, ensure_ascii=False), encoding="utf-8")
    import jobs
    jobs.WORDS = None
    return True


# ================================================================ running it

class Bus:
    def __init__(self, world):
        self.world = world

    async def send(self, op, **k):
        if op == "answer" and k.get("text"):
            self.world.answers.append(str(k["text"]))


class Tee(io.TextIOBase):
    """What the program prints during one try, for the report."""

    def __init__(self, real, show):
        self.real, self.show, self.lines = real, show, []

    def write(self, s):
        self.lines.append(s)
        return self.real.write(s) if self.show else len(s)

    def flush(self):
        self.real.flush()


def fences(w):
    """Practice may only touch its own files and its own windows. Everything else raises NotYours."""
    s, c = w.s, w.w
    w.blocked, w.did_something = [], False

    def stop(what):
        w.blocked.append(what)
        raise NotYours(f"blocked: {what} isn't part of practice")
    w.bin, w.made, save_office, save_as = s.recycle, set(), s.save_office, c.save_as
    recycle, rename_file, op, press, typed, paste = s.recycle, s.file, c.window_op, c.press, c.type_text, c.paste_text

    def safe_recycle(p):
        w.did_something = True
        return recycle(p) if w.ok_path(p) else stop(f"deleting {p}")

    def safe_file(do, path="", to="", text=""):
        w.did_something = w.did_something or do not in ("find", "list")
        if do in ("rename", "move", "delete"):
            p = s.resolve(path)
            if p is not None and not w.ok_path(p) and p not in s.roots().values():
                return False, stop(f"{do} {p}")
        if do in ("find", "list", "open"):
            return rename_file(do, path, to, text)
        before = w.all()
        try:
            return rename_file(do, path, to, text)
        finally:
            w.made |= w.all() - before             # only what appeared while this one call ran

    def safe_save(app, name, folder):
        p = save_office(app, name, folder)
        w.made |= {p} if p else set()
        return p

    def safe_save_as(*a, **k):
        msg = save_as(*a, **k)
        w.made |= {c.SAVED["path"]} if c.SAVED["path"] else set()
        return msg

    def safe_op(o, h=None):
        h = h or c.foreground_hwnd()
        if h in w.old and o in ("close", "minimize", "maximize", "restore", *c.AREAS):
            stop(f"{o} on your window")
        return op(o, h)

    def guard(fn, what):
        def run(*a, **k):
            if c.foreground_hwnd() in w.old and not (what == "a key" and a and "cmd" in a[0]):
                stop(f"{what} in your window")
            return fn(*a, **k)
        return run
    s.recycle, s.file, c.window_op = safe_recycle, safe_file, safe_op
    s.save_office, c.save_as = safe_save, safe_save_as
    c.type_slowly = guard(c.type_slowly, "typing")
    c.press, c.type_text, c.paste_text = guard(press, "a key"), guard(typed, "typing"), guard(paste, "typing")

    def start(app):
        import fastpath
        from apps import open_app
        if fastpath.match_window(app, app_only=True):
            return
        open_app({"paint": "paint", "calculator": "calculator"}.get(app, app))
        end = time.monotonic() + 12
        while time.monotonic() < end and not fastpath.match_window(app, app_only=True):
            time.sleep(.2)
        time.sleep(.5)

    def shut(app):
        import fastpath
        x = fastpath.match_window(app, app_only=True)
        if x and x[0] not in w.old:
            op("close", x[0])
            time.sleep(.6)

    def excel():
        import jobs
        ok, msg = jobs.excel_ready(new=True, wait=40)
        if not ok:
            raise RuntimeError(msg)
    def point(folder, name):
        """Opens the folder and puts the real mouse on the file, like you would."""
        w.folder(folder)
        p = w.desk / folder / name
        p.write_text("practice", encoding="utf-8")
        import jobs
        jobs.LAST.update(path=None, at=0.0)
        if sys.platform != "win32":
            s.pointed = lambda: (p, "mouse")
            return
        import os
        import screen
        from pynput.mouse import Controller
        os.startfile(p.parent)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            time.sleep(.4)
            if folder not in c.foreground_title().lower():
                continue
            snap = w.ui.snapshot(screen.main_screen_bounds()).result(timeout=6)
            el = next((e for e in snap.elements if e.name.lower() in (name.lower(), p.stem.lower()) and not e.bar), None)
            if el:
                Controller().position = (int(el.left + min(60, (el.right - el.left) / 2)), int((el.top + el.bottom) / 2))
                time.sleep(.3)
                return
        raise RuntimeError(f"couldn't see {name} in the folder window")

    def picture(name):
        import base64
        w.own(name, Path(name).stem)
        (w.desk / name).write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="))

    def folders_away():
        for h, title in c.list_windows():
            if h not in w.old and any(re.search(rf"\b{re.escape(p.name)}\b", title, re.I) for p in w.mine.values() if not p.suffix) and re.search(r"explorer$|^[\w ]+$", title, re.I):
                op("close", h)
    w.point, w.picture, w.folders_away = point, picture, folders_away
    w.start, w.shut, w.excel = start, shut, excel

    def fence_ui(ui):
        """The AI's clicks too: never inside a window that was already open."""
        import uia
        w.ui, act = ui, ui.act

        def safe_act(el, *a, **k):
            if c.foreground_hwnd() in w.old and not getattr(el, "bar", False):
                stop(f"clicking {getattr(el, 'name', '')[:40]} in your window")
            return act(el, *a, **k)
        ui.act = safe_act
        uia._mouse_click, uia._mouse_drag = guard(uia._mouse_click, "a click"), guard(uia._mouse_drag, "dragging")
    w.fence_ui = fence_ui


async def one_try(w, llm, ui, parts, bounds, t):
    """Says it (one or more sentences), waits, checks. Returns (worked, seconds, used AI, what was printed)."""
    import featherfall as lb
    from memory import Memory
    pilot, lessons, memory = {"agent": None, "can_confirm": False}, {"lesson": None}, Memory()
    w.answers.clear()
    w.blocked.clear()
    w.did_something = False
    tee, real = Tee(sys.stdout, False), sys.stdout
    spent, tokens = getattr(llm, "spent", 0.0), getattr(getattr(llm, "quick", None), "tokens", 0)
    took, sys.stdout = 0.0, tee
    try:
        for part in parts:
            s = lb.Session(Bus(w), None, llm, ui, voice=None, lessons=lessons, memory=memory, pilot=pilot)
            s.bounds = bounds
            if ui:
                s.ui_task = ui.snapshot(bounds)
            t0 = time.perf_counter()
            await asyncio.wait_for(s.finish(part), 90)
            took += time.perf_counter() - t0
        end = time.monotonic() + t["wait"]
        while True:
            try:
                good = bool(await asyncio.to_thread(t["check"], w))
            except Exception as e:
                good = False
                print(f"  (check: {type(e).__name__} {str(e)[:80]})")
            if good or time.monotonic() > end:
                break
            await asyncio.sleep(.3)
    except asyncio.TimeoutError:
        good = False
        print("  (gave up after 90 seconds)")
    except Exception:
        good = False
        print(traceback.format_exc()[-600:])
    finally:
        sys.stdout = real
    ai = getattr(llm, "spent", 0.0) > spent or getattr(getattr(llm, "quick", None), "tokens", 0) > tokens
    return good, took, ai, "".join(tee.lines)


def cleanup(w, t=None):
    """Its own files and windows go away again."""
    import shutil
    for p in list(w.mine.values()):
        for k in (p, *[p.with_name(p.name + e) for e in (".txt", ".xlsx", ".docx")]):
            try:
                if k.is_dir() and k.parent in (w.desk, w.docs):
                    shutil.rmtree(k, ignore_errors=True)
                elif k.is_file():
                    k.unlink()
            except OSError:
                pass
    for i in range(2, 5):                             # "zebra stuff 2" from an earlier try
        for p in list(w.mine.values()):
            q = p.with_name(f"{p.stem} {i}{p.suffix}")
            if q.is_file():
                q.unlink(missing_ok=True)


def sweep(w):
    """A misheard name makes a file under another name. Only what Featherfall made itself, during its own call, goes to the Recycle Bin."""
    for k in w.made:
        if k.exists() and not w.ok_path(k):
            try:
                w.bin(k)
            except OSError:
                pass
    w.made = set()


LEFT = re.compile(r"^(?:mango [123]( mango [123])*|heron ?box(?:'s.*)?|heron (?:sheet|box).*|[pqkc]\w?blist|kiwi list|olive(?: \d)?|outer sheet|otter .*|money on my desk trunk|falcon money|robin .*|eagle (?:nest|egg)|book\d+)(?: \d)?$", re.I)


def leftovers():
    """py practice.py --clean : what an earlier practice left behind because it misheard a name. You decide."""
    import system
    names = [k for d in (system.roots()["Desktop"], system.roots()["Documents"]) for k in d.iterdir() if LEFT.match(k.stem if k.is_file() else k.name) and k.stat().st_ctime > 1797937000]
    if not names:
        print("Nothing left behind.")
        return
    print("\nThese look like leftovers from practice:\n" + "\n".join(f"  {system.short(k)}" for k in names))
    if input("\nMove them to the Recycle Bin? (y/n) ").strip().lower().startswith("y"):
        print(f"Moved {sum(bool(system.recycle(k)) for k in names)} of {len(names)}. You can still get them back from the Recycle Bin.")
    else:
        print("Left them alone.")


def hear(text, tts, ears, n):
    """The student: said out loud by a voice, with noise and another speed, then heard back. What did it understand?"""
    import numpy as np
    speed, pitch, noise = ((1.0, 1.0, .004), (1.25, .93, .008), (.88, 1.08, .012), (1.12, 1.04, .015))[n % 4]
    a = tts.generate(text, sid=0, speed=speed)
    x = np.asarray(a.samples, dtype=np.float32)
    x = np.interp(np.arange(0, len(x), a.sample_rate * pitch / 16000), np.arange(len(x)), x).astype(np.float32)
    x = x / max(1e-6, float(abs(x).max())) * .3
    x = np.concatenate([np.zeros(4000, np.float32), x, np.zeros(8000, np.float32)])
    return ears.read((x + np.random.default_rng(n).normal(0, noise, len(x))).astype(np.float32))


async def rephrase(llm, who, text):
    q = getattr(llm, "quick", None)
    if not q or not getattr(q, "task_model", None):
        return None
    try:
        async for c in q.plan(REPHRASE.format(who=WHO[who]), f"REQUEST: {text}", wait=20):
            return re.sub(r"[.!?]+$", "", str(c.get("text", ""))).lower()[:220] or None
    except Exception:
        return None
    return None


async def main(a):  # noqa: C901
    import fastpath
    import featherfall as lb
    import screen
    import uia
    w = World()
    busy = [n for n in ("excel", "notepad", "calculator", "paint") if fastpath.match_window(n, app_only=True)]
    if busy:
        print(f"\nPlease save and close these first: {', '.join(busy)}. Practice only works with windows it opened itself.\n")
        return
    fences(w)
    llm = None if a.quick or a.free else await lb.make_llm(False)
    ui, bounds = lb.make_ui_reader(), screen.main_screen_bounds()
    if ui:
        w.fence_ui(ui)
    await asyncio.to_thread(w.s.HELPER.warm)
    loop, halt = asyncio.get_running_loop(), asyncio.Event()
    lb.watch_double_esc(loop, halt.set)
    todo = [t for t in tasks() if (not a.only or a.only in t["name"] or a.only == t["skill"]) and not ("ai" in t["needs"] and not llm)]
    names = {n for t in todo for n in t["own"]}
    clash = [n for n in names if w.has(n) or w.has(n, where=w.docs)]
    if clash:
        print(f"You already have something called {', '.join(clash)}. Rename it first, so practice can't touch it.")
        return
    has_excel = bool(fastpath.resolve_app("excel"))
    tts = ears = None
    if not a.quick:
        try:
            import hearing
            import voice
            if hearing.available() and voice.available():
                v = voice.Voice()
                for _ in range(80):
                    if v.tts or v.error:
                        break
                    await asyncio.sleep(.25)
                tts, ears = v.tts, hearing.Hearing()
        except Exception as e:
            print(f"(the student stays silent: {str(e)[:80]})")
    who_list = ["plain", "tricky"] if a.quick else list(PEOPLE)
    results, fails, t_start, start_spent = [], [], time.time(), getattr(llm, "spent", 0.0)
    cents = lambda: (getattr(llm, "spent", 0.0) - start_spent) * 100
    print(f"\nPractice starts: {len(todo)} tasks, {len(who_list)} people. Hands off the mouse and keyboard. Esc twice stops it.\n")
    mapped = set()
    for rnd in range(a.rounds):
        for who in who_list:
            for i, t in enumerate(todo):
                says = t["says"].get(who) or (t["says"].get("plain") if who == "student" and not t["secret"] else None)
                if not says or halt.is_set() or cents() >= a.cents or ("excel" in t["needs"] and not has_excel):
                    continue
                parts = says if isinstance(says, list) else [says]
                if rnd and who in WHO and llm and len(parts) == 1:
                    parts = [await rephrase(llm, who, t["says"].get("plain", says) if isinstance(t["says"].get("plain", says), str) else says) or says]
                    if t["slots"] and any(v not in parts[0] for v in t["slots"].values()):
                        continue                          # it lost the name: not a fair question
                said = parts
                if who == "student" and tts and ears:
                    said = [hear(p, tts, ears, i + rnd) for p in parts]
                w.own(*t["own"])
                cleanup(w)
                w.made = set()
                try:
                    await asyncio.to_thread(t["setup"], w)
                    await asyncio.sleep(.3)
                except Exception as e:
                    print(f"  ?  {t['name']}: couldn't get ready ({str(e)[:90]})")
                    fails.append((t, who, said, parts, f"SETUP FAILED: {traceback.format_exc()[-500:]}", []))
                    results.append((t, who, False, 0, False))
                    continue
                if "excel" in t["needs"] and "excel" not in mapped and ui:
                    mapped.add("excel")
                    import appmap
                    try:
                        await appmap.explore(ui, bounds, w.w.press)
                    except Exception as e:
                        print(f"  (no map of Excel: {str(e)[:80]})")
                good, took, ai, log = await one_try(w, llm, ui, said, bounds, t)
                results.append((t, who, good, took, ai))
                print(f"  {'✓' if good else '✗'}  {who:8} {took:5.1f} s {'AI ' if ai else '$0 '} {' / '.join(said)[:100]}" + (f"   (said: {' / '.join(parts)[:60]})" if said != parts else ""))
                if w.blocked:
                    print(f"      blocked, not its own: {w.blocked[0][:90]}")
                if not good:
                    fails.append((t, who, said, parts, log, list(w.blocked)))
                plain = t["says"].get("plain")
                if not t["secret"] and who != "plain" and (not good or ai) and isinstance(plain, str) and len(said) == 1 and any(r[0] is t and r[1] == "plain" and r[2] and not r[4] for r in results):
                    if remember(said[0], plain, t["slots"]):
                        print(f"      learned: that means \"{plain}\"")
                w.folders_away()
                if "excel" in t["needs"]:
                    close_excel(w)
                elif t["skill"] == "windows" and i + 1 < len(todo) and todo[i + 1]["skill"] != "windows":
                    [w.shut(x) for x in ("calculator", "paint")]
                elif "notepad" in t["needs"] or t["name"].startswith("open "):
                    x = fastpath.match_window("camel letter" if "notepad" in t["needs"] else "finch note" if "point" in t["name"] else "gecko picture")
                    if x and x[0] not in w.old:
                        w.w.focus_window(x[0])
                        w.w.press(["ctrl", "w"]) if "notepad" in x[1].lower() else w.shut("paint")
                sweep(w)
    cleanup(w)
    [w.shut(x) for x in ("calculator", "paint")]
    write_report(w, results, fails, time.time() - t_start, cents(), halt.is_set(), bool(llm))


def close_excel(w):
    """The practice workbook goes away without saving. Only possible because Excel wasn't open before practice."""
    w.s.office("Excel", "discard", names=[p.name for p in w.mine.values() if p.suffix == ".xlsx"] + [k.name for k in w.all() if k.suffix == ".xlsx" and LEFT.match(k.stem)])


def _plain(parts):
    import library
    return re.sub(r"[^a-z0-9.]+", "", library.digits(" ".join(parts).lower()))


def write_report(w, results, fails, secs, cents, stopped, ai):
    pct = lambda rs: f"{100 * sum(r[2] for r in rs) / len(rs):.0f}% ({sum(r[2] for r in rs)}/{len(rs)})" if rs else "-"
    normal, exam = [r for r in results if not r[0]["secret"]], [r for r in results if r[0]["secret"]]
    fast = sorted(r[3] for r in results if r[2] and not r[4])
    lines = [f"FEATHERFALL PRACTICE  {time.strftime('%Y-%m-%d %H:%M')}  {secs / 60:.0f} min  {cents:.2f} cents{'  (stopped early)' if stopped else ''}", "",
             f"Practice tasks : {pct(normal)}", f"Secret exam    : {pct(exam)}   <- the honest score",
             f"Done without AI: {sum(1 for r in results if r[2] and not r[4])} of {sum(1 for r in results if r[2])}" + (f", half of them within {fast[len(fast) // 2]:.2f} s" if fast else ""), ""]
    for s in ("files", "excel", "windows"):
        lines.append(f"{s:9} {pct([r for r in results if r[0]['skill'] == s])}")
    lines.append("")
    for p in PEOPLE:
        rs = [r for r in results if r[1] == p]
        if rs:
            lines.append(f"{p:9} {pct(rs):14} {PEOPLE[p]}")
    wrong = [f for f in fails if f[2] != f[3] and _plain(f[2]) != _plain(f[3])]
    if wrong:
        lines += ["", f"{len(wrong)} of the {len(fails)} misses came from the ears: another word was heard than was said"]
    print("\n" + "\n".join(lines) + f"\n\nEverything that went wrong is in {REPORT.name}. Tell Claude \"practice is done\".")
    lines += ["", "=" * 70, "WHAT WENT WRONG", "=" * 70]
    for t, who, said, parts, log, blocked in fails[:80]:
        lines += ["", f"✗ {t['name']}  [{t['skill']}, {who}]", f"  said : {' / '.join(said)}"] + ([f"  meant: {' / '.join(parts)}"] if said != parts else []) + ([f"  BLOCKED: {'; '.join(blocked)[:300]}"] if blocked else []) + ["  " + x for x in log.strip().splitlines()[-16:]]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Practice mode")
    ap.add_argument("--quick", action="store_true", help="each skill once, no AI, about 5 minutes")
    ap.add_argument("--free", action="store_true", help="all people, but no AI")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--cents", type=float, default=20.0, help="stop when the AI has cost this much")
    ap.add_argument("--only", default="", help="files, excel, windows, or words from a task's name")
    ap.add_argument("--clean", action="store_true", help="show what an earlier practice left behind, and ask before removing it")
    a = ap.parse_args()
    if a.clean:
        leftovers()
        raise SystemExit
    try:
        import uia as _uia
        _uia.set_dpi_aware()
        asyncio.run(main(a))
    except KeyboardInterrupt:
        print("Stopped.")
