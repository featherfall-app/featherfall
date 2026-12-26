"""Your desktop icons: "put all folders on the left and the rest on the right", "tidy up my desktop". Undo puts every icon back.

Uses the way Windows supports for this (IFolderView, as explained by Raymond Chen on Microsoft's The Old New Thing), not
the old list trick that stopped working in 2018. It runs in its own small process: whatever happens there, Featherfall keeps going.
Icons are only moved on the screen. No file is renamed, moved or deleted.

    py desk.py        shows your icons and where they are (changes nothing)
"""
import ctypes
import json
import re
import subprocess
import sys
from pathlib import Path

WIN = sys.platform == "win32"
KINDS = {"apps": (".lnk", ".url", ".exe", ".appref-ms"), "pictures": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".heic"),
         "documents": (".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".md", ".rtf", ".odt", ".one"),
         "videos": (".mp4", ".mov", ".mkv", ".avi", ".webm"), "music": (".mp3", ".wav", ".flac", ".m4a"), "zips": (".zip", ".rar", ".7z")}
SAY = {"shortcuts": "apps", "programs": "apps", "games": "apps", "app": "apps", "photos": "pictures", "images": "pictures", "docs": "documents", "movies": "videos", "songs": "music",
       "folder": "folders", "file": "files", "others": "rest", "other": "rest", "everything else": "rest", "all": "everything", "icons": "everything"}
SHAPES = {"staircase": "stairs", "stairs": "stairs", "stair": "stairs", "steps": "stairs", "diagonal": "stairs", "circle": "circle", "ring": "circle", "square": "square", "box": "square", "triangle": "triangle", "pyramid": "triangle",
          "heart": "heart", "smiley": "smiley", "smiley face": "smiley", "x": "x", "cross": "x", "row": "row", "line": "row", "column": "column"}
FIGURES = {  # points in a 100 x 100 square
    "circle": [(50, 0), (100, 50), (50, 100), (0, 50)], "square": [(0, 0), (100, 0), (100, 100), (0, 100)], "triangle": [(50, 0), (100, 100), (0, 100)],
    "heart": [(50, 100), (5, 45), (5, 15), (28, 0), (50, 20), (72, 0), (95, 15), (95, 45)], "x": None, "smiley": None}
LAST = {"groups": None}
SPOTS = ("top left", "top right", "bottom left", "bottom right", "left", "right", "top", "bottom", "center")


# ---------- where every icon goes (plain arithmetic, tested without Windows) ----------
def kind(icon) -> str:
    if icon["folder"]:
        return "folders"
    if icon["system"]:
        return "system"
    ext = Path(icon["path"]).suffix.lower()
    return next((k for k, v in KINDS.items() if ext in v), "other files")


def belongs(icon, what: str) -> bool:
    what = SAY.get(what, what)
    k = kind(icon)
    if what == "everything":
        return True
    if what == "files":
        return k not in ("folders", "system", "apps")
    return k == what or icon["name"].lower() == what.lower() or Path(icon["name"]).stem.lower() == what.lower()


def _outline(points, n, closed=True):
    """n spots, evenly spread along these corners."""
    import math
    pts = list(points) + ([points[0]] if closed else [])
    legs = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    out, total = [], sum(legs)
    for k in range(n):
        d = total * k / (n if closed else max(1, n - 1))
        for (a, b), leg in zip(zip(pts, pts[1:]), legs):
            if d <= leg + 1e-9:
                out.append((a[0] + (b[0] - a[0]) * d / leg, a[1] + (b[1] - a[1]) * d / leg))
                break
            d -= leg
    return out


def figure(name, n, cols, rows):
    """The places of n icons that together look like this shape."""
    import math
    if name == "stairs":
        w = min(cols, rows)
        return [((k + (k // w) * 2) % cols, k % w) for k in range(n)]
    if name == "row":
        return [((cols - min(n, cols)) // 2 + k % cols, rows // 2 + k // cols) for k in range(n)]
    if name == "column":
        return [(cols // 2 + k // rows, k % rows) for k in range(n)]
    if name == "circle":
        pts = [(50 + 50 * math.sin(2 * math.pi * k / n), 50 - 50 * math.cos(2 * math.pi * k / n)) for k in range(n)]
    elif name == "x":
        pts = [(100 * k / max(1, (n + 1) // 2 - 1), 100 * k / max(1, (n + 1) // 2 - 1)) for k in range((n + 1) // 2)] + [(100 * (k + .5) / max(1, n // 2), 100 - 100 * (k + .5) / max(1, n // 2)) for k in range(n // 2)]
    elif name == "smiley":
        mouth = max(3, n - 2)
        pts = [(25, 10), (75, 10)] + [(100 * k / (mouth - 1), 55 + 45 * math.sin(math.pi * k / (mouth - 1))) for k in range(mouth)]
    else:
        pts = _outline(FIGURES[name], n)
    size = min(rows - 1, max(3, round((n * .5) ** 1)), rows - 1)
    c0 = (cols - 1) / 2
    r0 = (rows - 1 - size) / 2
    return [(min(cols - 1, max(0, round(c0 + (x - 50) / 100 * size * 1.15))), min(rows - 1, max(0, round(r0 + y / 100 * size)))) for x, y in pts]


def layout(icons, groups, area, step):
    """[{"what": "folders", "where": "left"}, …] -> {icon number: (x, y)}. Never two icons on one spot; icons nobody mentioned stay."""
    left, top, right, bottom = area
    dx, dy = max(60, step[0]), max(60, step[1])
    cols, rows = max(1, int((right - left) // dx)), max(1, int((bottom - top) // dy))
    jobs, taken = [], set()
    if groups and all(SAY.get(g["what"], g["what"]) == "rest" for g in groups):          # "the other icons on the right": the others than the folders
        taken |= {i["i"] for i in icons if kind(i) == "folders"}
    for g in groups:
        rest = SAY.get(g["what"], g["what"]) == "rest"
        mine = [i for i in icons if i["i"] not in taken and (rest or belongs(i, g["what"]))]
        mine.sort(key=lambda i: (not i["system"], list(["folders", "apps", *KINDS, "other files", "system"]).index(kind(i)) if rest or g["what"] == "everything" else 0, i["name"].lower()))
        taken |= {i["i"] for i in mine}
        jobs.append((g["where"], mine))
    used = {(round((i["x"] - left) / dx), round((i["y"] - top) / dy)) for i in icons if i["i"] not in taken}
    out = {}
    for where, mine in jobs:
        n = len(mine)
        L, R, C, W = range(cols), range(cols - 1, -1, -1), range(rows), range(rows - 1, -1, -1)
        if isinstance(where, list):                                   # any shape an AI thinks of: [[x, y], …] in percent of the screen
            order = [(min(cols - 1, int(x / 100 * cols)), min(rows - 1, int(y / 100 * rows))) for x, y in where]
        elif where in SHAPES.values():
            order = figure(where, n, cols, rows)
            near = lambda s: sorted(((c, r) for c in L for r in C), key=lambda q: (q[0] - s[0]) ** 2 + (q[1] - s[1]) ** 2)      # two on one spot: the closest free one
            for icon, s in zip(mine, order):
                spot = next(q for q in near(s) if q not in used) if len(used) < cols * rows else None
                if spot:
                    used.add(spot)
                    out[icon["i"]] = (int(left + spot[0] * dx), int(top + spot[1] * dy))
            continue
        elif where in ("top", "bottom"):
            order = [(c, r) for r in (C if where == "top" else W) for c in L]
        elif where == "center":
            w = max(1, min(cols, round((n * dy / dx) ** .5 + .49)))
            h = -(-n // w)
            c0, r0 = max(0, (cols - w) // 2), max(0, (rows - h) // 2)
            order = [(c, r) for r in range(r0, min(rows, r0 + h)) for c in range(c0, min(cols, c0 + w))]
        else:
            order = [(c, r) for c in (R if "right" in where else L) for r in (W if "bottom" in where else C)]
        order += [(c, r) for c in L for r in C]                       # full? the next free place
        for icon in mine:
            spot = next((s for s in order if s not in used), None)
            if spot is None:
                break
            used.add(spot)
            out[icon["i"]] = (int(left + spot[0] * dx), int(top + spot[1] * dy))
    return out


# ---------- what you said ----------
FORM = re.compile(r"(?:arrange|put|place|organi[sz]e|line up|move|rearrange|make|set|lay out|sort) (?:(?:all|my|the|of|every|desktop) )*(?P<w>folders?|icons?|files?|apps?|shortcuts|everything|desktop)(?: icons| files)?(?: (?:on|of) (?:my|the) desktop)?"
                  r"(?: (?:so|that|they|it|looks?|like|in|into|as|to|form|shape|the|of|a|an|shaped|resembles?|make|would))+ (?P<s>smiley face|" + "|".join(k for k in SHAPES if " " not in k) + r")(?: shape| formation| pattern)?")
WHAT = r"(?:(?:all|both|every|each|of|the|my|like|other|remaining) )*(?P<w%d>folders?|files?|apps?|shortcuts|programs|games|pictures|photos|images|documents|docs|videos|zips|icons|everything(?: else)?|others?|rest|stuff|items|things)(?: (?:icons?|files?|one by one|in a line|in order))*"
ONTO = r"(?:(?:lined up |sorted |stacked |all )?(?:on|to|at|in|down|along|onto)(?: to)? )?(?:the |my )?(?P<p%d>(?:top |bottom |upper |lower )?(?:left|right|top|bottom|center|centre|middle))(?:[ -]?(?:hand )?(?:side|corner|edge))?(?: of (?:the|my) (?:screen|desktop))?"
PAIR = re.compile(WHAT % 1 + " " + ONTO % 1 + r"(?:,? (?:and|with|then) (?:put |move |have )?" + WHAT % 2 + " " + ONTO % 2 + ")?")
DESK = re.compile(r"\b(?:desktop|desk top|deskstop|icons?)\b")
TIDY = re.compile(r"(?:tidy(?: up)?|clean(?: up)?|organi[sz]e|sort(?: out)?|arrange|rearrange|reorder|line up|order)(?: (?:all|my|the|of|this))* (?:desktop|desktop icons|icons(?: on (?:my|the) desktop)?|desktop layout)(?: (?:layout|up|a bit|please|for me|nicely|properly))*")


def groups_of(text: str):
    """'rearrange my desktop with all the folders on the left' -> the groups, or None when it isn't about the icons."""
    t = " ".join(re.sub(r"[^\w' -]+", " ", text.lower()).split())
    t = re.sub(r"\b(?:um+|uh+|like|please|just)\b ?", "", t).strip()
    t = re.sub(r"^(?:(?:can|could|will|would) you |you |now |so |okay |i want you to |yeah )+", "", t)
    if TIDY.fullmatch(t):
        return [{"what": "folders", "where": "left"}, {"what": "rest", "where": "right"}]
    t = re.sub(r" (?:arrange|put|line up|sort) (?:them|it)(?: up)?$| of$", "", t)
    mine = re.match(r"(?:(?:put|move|bring|arrange|line up|place) )(?:all (?:of )?(?:the |my )?|every )?(?:folders|icons|files|shortcuts)\b", t) and " all " in f" {t} "
    m = FORM.fullmatch(t)
    if m and (DESK.search(t) or m["w"].startswith(("icon", "folder"))):
        w = m["w"].rstrip("s") + "s"
        return [{"what": {"desktops": "everything", "everythings": "everything", "icons": "everything"}.get(w, SAY.get(w, w)), "where": SHAPES[m["s"]]}]
    t = re.sub(r"\b(icons|items|stuff|things|files) on (?:the|my) desktop (?=(?:which|that|who|not|except|other than)\b)", r"\1 ", t).replace("  ", " ")
    t = re.sub(r"\b(?:all )?(?:the )?(?:other )?(?:icons|items|stuff|things|files|everything|ones) (?:which|that|who)?(?: are| is|'re)? ?(?:not|aren't|isn't|except|other than) (?:(?:the|a|for) )*folders?\b", "the rest", t)
    t = re.sub(r"\bon the desktop (?=and\b)", "", t) if "desktop" in t else t
    mine = mine or re.match(r"(?:put|move|bring) (?:the rest|(?:all )?the other (?:icons|stuff|items|things))\b", t)
    if not (DESK.search(t) or mine) or re.search(r"\b(?:create|make a|new|save|delete|remove|open|close|rename|called|copy|window|excel|sheet)\b", t):
        return None
    m = next((m for m in PAIR.finditer(t)), None)
    if not m:
        return None
    left = re.sub(r"\b(?:can|you|put|move|place|bring|arrange|rearrange|organi[sz]e|sort|reorder|line|up|all|of|my|the|on|to|desktop|screen|side|icons?|with|so|that|and|then|have|like|a|an|them|it|please|now|also|are|is)\b", " ", t[:m.start()] + " " + t[m.end():])
    if left.split():
        return None                              # there's more in that sentence than I understood: don't do half of it
    fix = {"upper": "top", "lower": "bottom", "centre": "center", "middle": "center"}
    out = []
    for i in (1, 2):
        if m[f"w{i}"]:
            w = m[f"w{i}"]
            w = "rest" if w in ("everything else", "other", "others", "rest", "stuff", "things") or re.search(rf"\b(?:other|remaining) {w}", m[0]) else SAY.get(w, w)
            out.append({"what": w, "where": " ".join(fix.get(x, x) for x in m[f"p{i}"].split())})
    return out


# ---------- Windows ----------
def _guid(s):
    import uuid
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)


def _call(obj, slot, *args, types=()):
    """Method number `slot` of a COM object."""
    table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    hr = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])(obj, *args)
    if hr < 0:
        raise OSError(f"Windows said {hr & 0xffffffff:#x} (step {slot})")
    return hr


class _Desk:
    """The desktop's own folder view."""

    def __init__(self):
        from ctypes import wintypes as w
        self.w, P, U = w, ctypes.c_void_p, ctypes.c_uint
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        ole = ctypes.windll.ole32
        ole.CoInitializeEx(None, 2)

        class VARIANT(ctypes.Structure):
            _fields_ = [("vt", ctypes.c_ushort), ("r", ctypes.c_ushort * 3), ("val", ctypes.c_longlong), ("more", ctypes.c_longlong)]
        shells, disp, prov, browser, view = P(), P(), P(), P(), P()
        hr = ole.CoCreateInstance(_guid("9BA05972-F6A8-11CF-A442-00A0C90A8F39"), None, 0x17, _guid("85CB6900-4D95-11CF-960C-0080C7F4EE85"), ctypes.byref(shells))
        if hr < 0 or not shells:
            raise OSError("Explorer isn't answering")
        loc, empty, hwnd = VARIANT(vt=3, val=0), VARIANT(), ctypes.c_long()
        _call(shells, 15, ctypes.byref(loc), ctypes.byref(empty), 8, ctypes.byref(hwnd), 1, ctypes.byref(disp), types=(P, P, ctypes.c_int, P, ctypes.c_int, P))
        _call(disp, 0, _guid("6d5140c1-7436-11ce-8034-00aa006009fa"), ctypes.byref(prov), types=(P, P))
        _call(prov, 3, _guid("4C96BE40-915C-11CF-99D3-00AA004AE837"), _guid("000214E2-0000-0000-C000-000000000046"), ctypes.byref(browser), types=(P, P, P))
        _call(browser, 15, ctypes.byref(view), types=(P,))
        self.view, self.folder = P(), P()
        _call(view, 0, _guid("1af3a467-214f-4298-908e-06b03e0b39f9"), ctypes.byref(self.view), types=(P, P))
        _call(self.view, 5, _guid("000214E6-0000-0000-C000-000000000046"), ctypes.byref(self.folder), types=(P, P))
        self.P, self.U = P, U

    def _name(self, pidl, how):
        buf, out = ctypes.create_string_buffer(560), ctypes.create_unicode_buffer(520)
        try:
            _call(self.folder, 11, pidl, how, buf, types=(self.P, self.U, self.P))
            ctypes.windll.shlwapi.StrRetToBufW(buf, self.P(pidl.value), out, 520)
        except OSError:
            pass
        return out.value

    def icons(self):
        n, P, out = ctypes.c_int(), self.P, []
        _call(self.view, 7, 2, ctypes.byref(n), types=(self.U, P))
        for i in range(n.value):
            pidl, pt = P(), self.w.POINT()
            _call(self.view, 6, i, ctypes.byref(pidl), types=(ctypes.c_int, P))
            _call(self.view, 11, pidl, ctypes.byref(pt), types=(P, P))
            path = self._name(pidl, 0x8000)
            out.append({"i": i, "name": self._name(pidl, 0), "path": path, "x": pt.x, "y": pt.y, "system": path.startswith("::"),
                        "folder": not path.startswith("::") and Path(path).is_dir(), "pidl": pidl})
        return out

    def step(self):
        pt = self.w.POINT()
        _call(self.view, 12, ctypes.byref(pt), types=(self.P,))
        return pt.x, pt.y

    def area(self):
        u, r = ctypes.windll.user32, self.w.RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
        x0, y0 = u.GetSystemMetrics(76), u.GetSystemMetrics(77)          # with two screens, the left one may start below zero
        return r.left - x0, r.top - y0, r.right - x0, r.bottom - y0

    def free(self):
        """"Auto arrange icons" would put everything straight back: switch it off. Returns whether it was on."""
        flags = self.U()
        _call(self.view, 25, ctypes.byref(flags), types=(self.P,))
        if flags.value & 1:
            _call(self.view, 24, 1, 0, types=(self.U, self.U))
        return bool(flags.value & 1)

    def put(self, icons, spots):
        """spots: {icon number: (x, y)}"""
        mine = [i for i in icons if i["i"] in spots]
        ids, pts = (self.P * len(mine))(*[i["pidl"].value for i in mine]), (self.w.POINT * len(mine))(*[self.w.POINT(*spots[i["i"]]) for i in mine])
        _call(self.view, 16, len(mine), ids, pts, 0x80, types=(self.U, self.P, self.P, self.U))


def _worker(order):
    d = _Desk()
    icons = d.icons()
    plain = [{k: v for k, v in i.items() if k != "pidl"} for i in icons]
    if order.get("do") == "list":
        return {"icons": plain, "area": d.area(), "step": d.step()}
    if "back" in order:                                                   # {path: [x, y]}
        spots = {i["i"]: tuple(order["back"][i["path"] or i["name"]]) for i in icons if (i["path"] or i["name"]) in order["back"]}
    else:
        spots = layout(plain, order["groups"], d.area(), d.step())
    if not spots:
        return {"moved": 0, "count": 0}
    auto = d.free()
    d.put(icons, spots)
    import time
    time.sleep(.25)
    now, step = {i["i"]: (i["x"], i["y"]) for i in d.icons()}, d.step()
    right = sum(abs(now[i][0] - x) <= step[0] and abs(now[i][1] - y) <= step[1] for i, (x, y) in spots.items())       # "align to grid" may shift it a little
    return {"moved": right, "count": len(spots), "auto": auto, "before": {i["path"] or i["name"]: [i["x"], i["y"]] for i in plain}}


def _run(order, wait=15):
    if not WIN:
        raise OSError("only on Windows")
    p = subprocess.run([sys.executable, str(Path(__file__)), "--worker"], input=json.dumps(order), capture_output=True, text=True, encoding="utf-8",
                       timeout=wait, creationflags=0x08000000)
    last = (p.stdout or "").strip().splitlines()[-1:] or [""]
    if not last[0].startswith("{"):
        raise OSError((p.stderr or "it stopped halfway").strip().splitlines()[-1][:140])
    got = json.loads(last[0])
    if got.get("error"):
        raise OSError(got["error"])
    return got


def arrange(groups):
    """(worked, what happened). Checks afterwards that the icons really are where they should be."""
    def where(w):
        if isinstance(w, list):
            pts = [(max(0, min(99, float(p[0]))), max(0, min(99, float(p[1])))) for p in w[:300] if isinstance(p, list) and len(p) == 2]
            return pts or ""
        return SHAPES.get(str(w).lower(), str(w).lower())
    good = [{"what": str(g.get("what", "everything")).lower()[:60], "where": where(g.get("where", ""))} for g in groups[:8] if isinstance(g, dict)]
    if not good or any(not isinstance(g["where"], list) and g["where"] not in SPOTS and g["where"] not in SHAPES.values() for g in good):
        return False, f"say where: {', '.join(SPOTS)}, or a shape: {', '.join(sorted(set(SHAPES.values())))}"
    try:
        got = _run({"groups": good})
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        return False, f"couldn't move the icons: {str(e)[:140]}"
    if not got["count"]:
        return False, "there are no icons like that on your desktop"
    import system
    system._undoable("the desktop icons", lambda: _run({"back": got["before"]}))
    said = " and ".join(f"{ {'rest': 'everything else'}.get(SAY.get(g['what'], g['what']), g['what'])} {'in your shape' if isinstance(g['where'], list) else 'like ' + g['where'] if g['where'] in SHAPES.values() else 'on the ' + g['where']}" for g in good)
    if got["moved"] < got["count"] * .8:
        return False, f"only {got['moved']} of {got['count']} icons stayed where I put them"
    return True, f"put {said}"


if __name__ == "__main__":
    if "--worker" in sys.argv:
        try:
            print(json.dumps(_worker(json.loads(sys.stdin.read()))))
        except Exception as e:
            print(json.dumps({"error": f"{type(e).__name__}: {str(e)[:200]}"}))
    else:
        got = _run({"do": "list"})
        for i in got["icons"]:
            print(f"{i['x']:5} {i['y']:5}  {kind(i):11} {i['name']}")
        print(f"{len(got['icons'])} icons · screen {got['area']} · one place is {got['step']}")
