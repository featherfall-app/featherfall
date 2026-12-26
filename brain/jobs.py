"""Files, Excel and windows, understood and done right here: no AI, no waiting, $0. Several in one breath too:
  "make a folder called taxes, move budget into it and open it"
  "put chrome on the left and notepad on the right"
  "open excel, make a table with name, age and city, write sam, 20 and dallas and save it as people on my desktop"

  parse(text) -> [Step, …]  only when EVERY word is understood. Otherwise None, and the AI plans it.
  run(steps)  -> (ok, what happened)  each step reads its own result back before the next one starts.

"it", "that file", "the folder" mean the last thing we worked with. When two files fit what you said, it asks which one
instead of guessing. Everything can be undone with "undo that".
"""
import re
import time
from pathlib import Path
from dataclasses import dataclass, field

import library
import system
import winctl

LAST = {"path": None, "at": 0.0, "cells": "", "windows": []}       # what "it" means
ASK = {"options": [], "step": None, "rest": [], "at": 0.0}          # a question we asked, waiting for your answer


@dataclass
class Step:
    do: str
    say: str
    a: dict = field(default_factory=dict)


class Which(Exception):
    """More than one fits: ask."""


# ================================================================ words

PLACE = r"(?:desktop|documents?|downloads?|pictures?|photos|music|videos?)"
ROOT = {"document": "Documents", "documents": "Documents", "download": "Downloads", "downloads": "Downloads", "picture": "Pictures", "pictures": "Pictures", "photos": "Pictures",
        "music": "Music", "video": "Videos", "videos": "Videos", "desktop": "Desktop"}
IN = rf"(?: (?:on|in|to|from|inside|into|onto|at)(?: (?:the|my))? (?P<w>{PLACE})(?: folder)?)?"
KINDS = {"pdf": (".pdf",), "excel": (".xlsx", ".xls", ".csv", ".xlsm"), "spreadsheet": (".xlsx", ".xls", ".csv"), "word": (".docx", ".doc"), "text": (".txt", ".md"), "powerpoint": (".pptx", ".ppt"), "presentation": (".pptx", ".ppt"),
         "picture": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic"), "photo": (".png", ".jpg", ".jpeg", ".heic", ".webp"), "image": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"), "video": (".mp4", ".mov", ".mkv", ".avi"),
         "song": (".mp3", ".wav", ".m4a", ".flac"), "zip": (".zip", ".rar", ".7z")}
KIND = r"(?:pdf|excel|spreadsheet|word|text|powerpoint|presentation|picture|photo|image|video|song|zip)"
IT = r"(?:it|that|this|that one|this one|(?:that|this|the)(?: new| same)? (?:file|folder|document|note|one))"
FILEVERB = (r"click|press|drop|open|make|create|add|start|rename|call|name|delete|remove|trash|move|put|copy|duplicate|close|save|write|type|enter|fill|sort|bold|highlight|color|colour|sum|add up|total|format|clear|select|go|switch|"
            r"minimi[sz]e|maximi[sz]e|restore|snap|split|swap|bring|show|insert|erase|get rid|tile|arrange|undo|calculate|set|turn")
CUT = re.compile(rf"(?:\s*,\s*|\s+)(?:(?:and then|then|and|after that|next|finally|also|now)\s+)+(?:(?:please|also|now|just)\s+)*(?=(?:{FILEVERB})\b)|\s*,\s*(?=(?:{FILEVERB})\b)")


# What the ears often make of it. Each one only where nothing else makes sense, so a real word is never changed.
EARS = [(r"^(?:at|had|ad|and|out|bet) a (?=(?:new )?(?:row|column) (?:with|for|called|above|below|before|after)\b)", "add a "), (r"^(?:add|end|at|had) (?:of|off|op) (?=(?:column|row|the numbers)\b)", "add up "),
        (r"^(?:fleet|elite|the lead|dilute|delay|the late|tilt) (?=(?:row|column) \S+$)", "delete "),
        (rf"^(?:these|paste|police|piece|plays|pleas|peace|place) (?=(?:{FILEVERB}) \w)", ""), (r"\b(?:with|in|using) (?:pink|pain|pained|paints|point)$", "in paint"), (r"^(?:oben|boven|bob and|opened|hope and|oh pen) (?=\w+ \w)", "open "),
        (r"\b(new folder called [\w ]+?)'s (?=\w)", r"\1 as "), (r"^(?:post|pud|but) (?=.+ on the (?:left|right)\b)", "put "), (r"^(?:plus|clothes|closed|cloth) (?=(?:the )?(?:calculator|chrome|notepad|word|excel|paint|spotify|window|app)\b)", "close ")]


def _tidy(text):
    """Lower case, without the small talk around it."""
    t = " " + re.sub(r"[.!?]+(?=\s|$)", " ", str(text).lower()) + " "
    t = t.replace("\u2019", "'")
    t = re.sub(r"\b(?:uh+|um+|hmm+|er|featherfall|feather fall|please|real quick|for me|right now|kindly)\b", " ", t)
    t = " ".join(t.split())
    for _ in range(3):
        t = re.sub(r"^(?:(?:hey|ok|okay|so|now|then|and|also|just|alright|well)\b[, ]*|(?:can|could|would|will) you (?:also |just |now )?|i (?:want|need|would like) (?:you )?to |i'd like (?:you )?to |go ahead and |let's |you (?:need|have) to |(?:yo|yeah|yep|dude|bro|man)\b[, ]*|(?:no|wait|no wait|wait no|actually)[, ]+(?=(?:call|name|rename|undo|bring|put|move|make|open|wait|no|delete|close|i)\b))", "", t)
    for wrong, right in EARS:
        t = re.sub(wrong, right, t)
    t = re.sub(r"\b(\w[\w-]*) dot (txt|pdf|docx?|xlsx?|csv|png|jpe?g|pptx?|zip|mp4|mp3|md)\b", r"\1.\2", t)
    t = re.sub(r"\b((?:file|folder|note|document|sheet)s?) with (?:the )?name(?: of)? (?=\w)", r"\1 called ", t)
    t = re.sub(r"^just ", "", t)
    t = re.sub(r"^(open|close|clear) (.+) up$", r"\1 \2", t)
    t = re.sub(r"\b(open|close|clear) (it|that|this|them) up\b", r"\1 \2", t)
    if "," not in t:                               # said in one breath, no pauses heard: "called eagle nest move eagle egg into it"
        t = re.sub(r"(?<= )(?<!\band )(?<!\bthen )(?<!\bto )(?=(?:add a (?:new )?row (?:with|for) |(?:move|put|drop) (?:\w+ ){1,4}(?:into|in|inside) (?:it|there|that folder)\b|save (?:it|this) (?:as|in|on|to) |rename it to |write (?:\w+ ){1,6}in (?:it|there)\b))", ", ", t).lstrip(", ")
    t = re.sub(r"\binside of\b", "inside", t)
    t = re.sub(r"^(?:take|grab|get) (?P<a>.+?) and (?:put|move|drop|throw|stick) it (?P<b>(?:in|into|inside|on|onto|to) .+)$", r"move \g<a> \g<b>", t)
    t = re.sub(r"^(?:make|create) (?:a |another )?copy of (?P<a>.+?) (?P<b>(?:in|into|on|to) .+)$", r"copy \g<a> \g<b>", t)
    t = re.sub(r"^(?:make|create) (?:a |another )?(?:copy|duplicate) of (?P<a>.+)$", r"duplicate \g<a>", t)
    t = re.sub(r" in (?:the |this |my )?excel (?:workbook|sheet|file|spreadsheet)(?: (?:named|called|titled))?(?: ?(?:book|sheet)? ?\w+)?(?: in front of (?:me|you))?$", "", t) if re.match(r"(?:make|create|add|write|put|enter|insert|sort)\b", t) else t
    t = re.sub(r"^add (?:a |an )?(?:rovit|rowit|rowet|robit|robert|rowe|roe with|row it|row of|rower) (?=\w+ \S+)", "add a row with ", t)
    t = re.sub(r"^(?:in|inside) (?:the |my )?(?P<p>.+?)(?: folder)?,? (?P<m>(?:make|create|add) .*?\b(?:folder|file)) (?P<n>(?:called|named) .+)$", r"\g<m> in \g<p> folder \g<n>", t)
    t = re.sub(r"\b(folder|file|note|sheet|workbook|spreadsheet)((?: (?:in|on|inside) (?:the |my )?\w+)?),? (?:and )?(?:call|name) it ", r"\1\2 called ", t)
    if re.match(r"(?:make|create|add)\b", t):          # "a folder called red and another called blue"
        t = re.sub(r",? and (?=(?:a|another|one)(?: \w+)? (?:folder|file) )", " and make ", t)
        t = re.sub(r",? and (?:another|one)(?: one)? (?=(?:called|named) )", " and make a folder ", t)
    return t.strip(" ,")


def _own(name, raw):
    """The name with the capitals you gave it, if any."""
    m = list(re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", raw or "", re.I))
    return (m[-1][0] if m else name).strip(" .,\"'")


def _key(s):
    return re.sub(r"[^a-z0-9]+", "", library.digits(re.sub(r"[_\-.]+", " ", str(s).lower())))


# ================================================================ which file do you mean?

COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6}
POINT = re.compile(r"(?:(?:the|this|that) )?(?:(?:file|folder|one|thing|icon|document|picture|photo|image|pdf|video) )?(?:that |which )?(?:(?:i'm|i am|im) (?:pointing (?:at|to|on)|hovering(?: over| on)?|on)|(?:is |that's )?(?:under|below|where) (?:my |the )?(?:mouse|cursor|pointer)(?: is)?|i (?:selected|have selected|clicked|highlighted|point at|point to)|(?:is )?selected)(?: (?:right )?(?:now|here))?")
THIS = re.compile(r"(?:this|that)(?: (?:one|file|folder|document|picture|photo|image|pdf|video|icon|thing))?(?: (?:here|right here))?")


def candidates(name, kind="", where="", folder=None):
    """Best matches first. Looks where you said, else on the Desktop, Documents and Downloads, else everywhere."""
    want, exts = _key(name), KINDS.get(kind, ())
    if not want:
        return []

    def ok(p):
        return (folder is None or p.is_dir() == folder) and (not exts or p.suffix.lower() in exts)

    def grade(p):
        full, stem = _key(p.name), _key(p.stem if not p.is_dir() else p.name)
        return 3 if want in (full, stem) else 2 if stem.startswith(want) and len(want) >= 4 else 0
    rs = system.roots()
    looks = [where] if where else ["Desktop", "Documents", "Downloads"]
    near = []
    for r in looks:
        if r in rs:
            try:
                near += [p for p in rs[r].iterdir() if not p.name.startswith((".", "~$")) and ok(p) and grade(p)]
            except OSError:
                pass
    if not any(grade(p) == 3 for p in near):
        near += [p for p in (system.find(name, 12) if len(want) > 3 else []) if p not in near and ok(p) and (not where or rs.get(where) in p.parents)]
    words = set(re.findall(r"[a-z0-9]+", name.lower()))
    near = [p for p in near if grade(p) or words <= set(re.findall(r"[a-z0-9]+", p.name.lower()))]
    best = max((grade(p) for p in near), default=0)
    return [p for p in near if grade(p) == best]


def locate(ref, sure=False):
    """{"name","kind","where","folder"} or "it" -> the path. Raises Which when it must ask, LookupError when it isn't there."""
    if ref in ("it", "point", "this"):
        last = LAST["path"] if LAST["path"] is not None and LAST["path"].exists() else None
        if ref == "it" and last and time.monotonic() - LAST["at"] < 120:
            return last
        p, how = system.pointed()                  # "this file": the one under your mouse, or the one you selected
        if p and not system.mine(p):
            raise LookupError(f"{p.name} is outside your own folders, so I leave it alone")
        if p and sure and ref != "point" and last and last != p:
            raise Which([p, last])                 # deleting, and it could be either one: ask
        if p:
            return p
        if last and ref != "point":
            return last
        raise LookupError("I don't see a file under your mouse. Point at it, or say its name")
    if ref.get("inside"):
        base = locate(ref["inside"])
        hit = [p for p in base.iterdir() if _key(p.stem) == _key(ref["name"]) or _key(p.name) == _key(ref["name"])] if base.is_dir() else []
    else:
        hit = candidates(ref["name"], ref.get("kind", ""), ref.get("where", ""), ref.get("folder"))
    if len(hit) == 1:
        if sure and _key(ref["name"]) not in (_key(hit[0].stem), _key(hit[0].name)):
            raise Which(hit)                     # "budget" but the file is "budget 2026 final": ask before it's gone
        return hit[0]
    if hit:
        raise Which(hit[:5])
    near = _sounds_like(ref)
    if near and sure:
        raise Which([near])
    if near:
        print(f"    (heard '{ref['name']}', and there is '{near.name}')")
        return near
    raise LookupError(f"I can't find {'a folder' if ref.get('folder') else 'a file'} called {ref['name']}" + (f" in {ref['where']}" if ref.get("where") else ""))


def _sounds_like(ref):
    """'outer box' when there is an 'otter box': the ears were close. Only one clear winner counts."""
    import difflib
    from apps import _sound
    want, rs = _sound(_key(ref["name"])), system.roots()
    if ref.get("inside") or len(want) < 5:
        return None
    hits = []
    for r in [ref["where"]] if ref.get("where") else ["Desktop", "Documents", "Downloads"]:
        for p in rs[r].iterdir() if r in rs else []:
            if p.name.startswith((".", "~$")) or ref.get("folder") is not None and p.is_dir() != ref["folder"]:
                continue
            hits.append((difflib.SequenceMatcher(None, want, _sound(_key(p.name if p.is_dir() else p.stem))).ratio(), p))
    hits.sort(key=lambda h: -h[0])
    return hits[0][1] if hits and hits[0][0] >= .85 and (len(hits) == 1 or hits[0][0] - hits[1][0] >= .06) else None


def refer(phrase):
    """'my budget file on the desktop' -> what to look for. None if it's not about a file."""
    t = phrase.strip()
    if POINT.fullmatch(t) or re.fullmatch(r"(?:the |my )?(?:selected|highlighted) (?:file|folder|one|document|picture|item)", t):
        return "point"
    two = re.fullmatch(rf"(?:the |my )?(?P<a>.+?)(?P<k> file| folder)? (?:in|inside|from) (?:the |my )?(?P<b>(?!{PLACE}\b).+?) folder{IN}", t)
    if two:
        return {"name": two["a"], "inside": {"name": two["b"], "folder": True, "where": ROOT.get(two["w"] or "", "")}, "where": "", "folder": True if two["k"] == " folder" else None}
    if THIS.fullmatch(t):
        return "this"
    if re.fullmatch(IT, t):
        return "it"
    m = re.fullmatch(rf"(?:the |my |a |that |this )?(?P<a>(?:{KIND} )?(?:file|folder|document|note) (?:called |named )?)?(?P<n>.+?)(?P<b>(?: {KIND})?(?: (?:file|folder|document|note))?)?(?: that(?:'s| is))?{IN}", t)
    if not m or not m["n"]:
        return None
    words = f"{m['a'] or ''} {m['b'] or ''}"
    name = re.sub(r"^(?:called|named) ", "", m["n"])
    inside = re.fullmatch(r"(.+?) (?:in|from|inside) (?:the |my )?(.+?)(?: folder)?", name)
    if inside:
        return {"name": inside[1], "inside": {"name": inside[2], "folder": True}, "where": ""}
    kind = next((k for k in KINDS if re.search(rf"\b{k}\b", words)), "")
    folder = True if "folder" in words else False if re.search(r"file|document|note", words) or kind else None
    return {"name": name, "kind": kind, "where": ROOT.get(m["w"] or "", ""), "folder": folder}


# ================================================================ files

BAD_NAME = re.compile(r"\b(?:about|explaining|summary|summarizing|list of|with \d+|steps|website|account|video|song|playlist|channel|email|event|reminder|alarm)\b")


def _files(t, raw, made):
    """One request about files or folders -> [Step] or None. made = names that earlier steps in this sentence create."""
    named = r"(?:,? (?:called|named|and (?:call|name) it|and name it|with the name|name it|call it))"
    # a new folder
    m = re.fullmatch(rf"(?:make|create|add)(?: (?:me|a|an|another|new|one))* (?P<k>folder|file) (?:in|inside|into) (?:the |my )?(?!{PLACE}\b)(?P<p>.+?)(?: folder)?{named} (?P<n>.+)", t)
    if m and len(m["n"].split()) <= 6:
        return [Step("new_" + m["k"], f"{m['k']} {m['n']}", {"name": _own(m["n"], raw), "where": "", "text": "", "inside": "it" if m["p"] in ("it", "that", "there", "that folder") else {"name": m["p"], "folder": True}})]
    m = re.fullmatch(rf"(?:make|create|add|start|new)(?: (?:me|a|an|another|new|one|the))* folder{IN.replace('?P<w>', '?P<w0>')}{named}? (?P<n>.+?)(?: (?:in|inside|into) (?:the |my |that |this )?(?P<p>(?!{PLACE}\b).+?) folder| (?:in|inside|into) (?P<it>it|that|there|that folder))?{IN}", t)
    if m and len(m["n"].split()) <= 6 and not re.match(r"(?:on|in|for|and|with) ", m["n"]):
        many = [n.strip() for n in re.split(r",\s*(?:and )?|\s+and\s+", m["n"])] if re.search(r"\bfolders\b", t) else [m["n"]]
        where = ROOT.get(m["w"] or m["w0"] or "", "")
        inside = "it" if m["it"] else {"name": m["p"], "folder": True} if m["p"] else None
        return [Step("new_folder", f"folder {n}", {"name": _own(n, raw), "where": where, "inside": inside}) for n in many]
    m = re.fullmatch(rf"(?:make|create|add)(?: (?:me|new|a|\d|two|three|four|five|couple|few|of|some))* folders{IN.replace('?P<w>', '?P<w0>')}{named}? (?P<n>.+?){IN}", t) or re.fullmatch(rf"(?P<w0>)folders{named}? (?P<n>.+?, .+?){IN}", t)
    if m:
        said = next((COUNT[c] for c in COUNT if re.search(rf"\b{c}\b", t[:m.start("n")])), 0)
        many = _words(m["n"], said) or [n.strip() for n in re.split(r",\s*(?:and )?|\s+and\s+", m["n"]) if n.strip()]
        if said and len(many) != said:
            return None                            # it said three and heard two names: don't make a mess
        if len(many) > 1:
            return [Step("new_folder", f"folder {n}", {"name": _own(n, raw), "where": ROOT.get(m["w"] or m["w0"] or "", ""), "inside": None}) for n in many]
    # a new text file
    t = re.sub(r"^((?:make|create|add|start|new) .*?\b(?:file|note)) (called .+?) with (?!the (?:text|words))(.+?) in(?:side)?(?: it| there)?$", r"\1 \2 saying \3", t)
    m = re.fullmatch(rf"(?:make|create|add|start|new)(?: (?:me|a|an|another|new|empty|blank|the))*(?P<k> (?:text|txt|notepad))? (?:file|note|document)(?P<x>{IN.replace('?P<w>', '?P<w0>')}){named} (?P<n>.+?)(?: (?:in|inside|into) (?:the |my )?(?P<p>(?!{PLACE}\b).+?) folder| (?:in|inside|into) (?P<it>it|that|there|that folder))?{IN}"
                     rf"(?: (?:that says|saying|with the (?:text|words)|containing|and (?:write|type|put)) (?P<say>.+?)(?: in(?:side)?(?: it)?)?)?", t)
    if m and len(m["n"].split()) <= 6 and not BAD_NAME.search(m["n"]) and not re.search(r"\.(?:docx?|xlsx?|pptx?|pdf)$", m["n"]) and not (m["say"] and re.match(r"(?:a|an|some|the|about|\d+|\w+ (?:tips|ideas|facts|reasons)) ", m["say"])):
        return [Step("new_file", f"file {m['n']}", {"name": _own(m["n"], raw), "where": ROOT.get(m["w"] or m["w0"] or "", ""), "text": _own(m["say"], raw) if m["say"] else "", "inside": "it" if m["it"] else {"name": m["p"], "folder": True} if m["p"] else None})]
    if re.fullmatch(rf"(?:delete|remove|trash|erase|move|rename|get rid of|throw away) (?:all (?:of )?|everything (?:on|in) )?(?:the |my |this )?{PLACE}(?: folder)?(?: to .+)?", t):
        return [Step("say", f"I won't do that to your whole {re.search(PLACE, t)[0]} folder")]
    # rename
    m = re.fullmatch(r"(?:the )?(?:file |folder )?(?P<a>.+?) (?:should|must|needs to) be (?:called|named) (?P<b>.+)", t)
    if m and candidates(re.sub(r"^(?:the )?(?:file |folder )?", "", m["a"])):
        return [Step("rename", f"rename to {m['b']}", {"ref": _known(m["a"], made), "name": _own(m["b"], raw)})]
    m = re.fullmatch(r"(?:call|name) (?P<x>.+)", t)
    if m and (at := POINT.match(m["x"] + " ")) and at.end() < len(m["x"]):       # "call the file i'm pointing at robin"
        return [Step("rename", f"rename to {m['x'][at.end():].strip()}", {"ref": "point", "name": _own(m["x"][at.end():].strip(), raw)})]
    if m and not re.match(IT, m["x"]):               # "call goat draft goat final": the first part is a file that exists
        w = m["x"].split()
        for i in range(1, len(w)):
            if any(_key(p.stem) == _key(" ".join(w[:i])) for p in candidates(" ".join(w[:i]))):
                return [Step("rename", f"rename to {' '.join(w[i:])}", {"ref": refer(" ".join(w[:i])), "name": _own(" ".join(w[i:]), raw)})]
    m = re.fullmatch(r"(?:rename|change the name of|change) (?P<a>.+?)(?:'s name)? (?:to|as|into) (?P<b>.+)", t) or re.fullmatch(rf"(?:call|name) (?P<a>{IT}) (?P<b>.+)", t) or re.fullmatch(r"rename (?P<a>it|that|this) (?P<b>.+)", t)
    if m and re.match(r"(?:call|name) ", t) and not made and (LAST["path"] is None or time.monotonic() - LAST["at"] > 90):
        return None                            # "call it a day"
    if m and (t.startswith("rename") or "name" in t.split(" to ")[0] or re.fullmatch(IT, m["a"])) and not t.startswith("change it") and len(m["b"].split()) <= 7:
        return [Step("rename", f"rename to {m['b']}", {"ref": _known(m["a"], made), "name": _own(m["b"], raw)})] if _known(m["a"], made) else None
    # delete: always the Recycle Bin
    m = re.fullmatch(r"(?:delete|remove|trash|throw (?:away|out)|get rid of|recycle|put) (?P<a>.+?)(?P<bin> (?:in|to|into) the (?:trash|recycle bin|bin))?", t)
    if m and (not t.startswith("put") or m["bin"]):
        many = _many(m["a"])
        if many:
            return [Step("delete_all", f"delete {m['a']}", many)]
        parts = _split_names(m["a"])
        refs = [_known(p, made) for p in parts]
        if all(r and (isinstance(r, str) or r.get("folder") is not None or r.get("where") or re.search(r"\.\w{2,4}$", r["name"]) or (hits := candidates(r["name"])) and len(hits) >= 1) for r in refs) and not re.search(r"\b(?:row|column|cell|tab|window|slide|drawing|line|word|text|everything|sentence|paragraph)s?\b", m["a"]):
            if refs in (["it"], ["this"]) and not re.search(r"file|folder|document", m["a"]) and (LAST["path"] is None or time.monotonic() - LAST["at"] > 90) and not made:
                return None                    # "delete that" long after the last file: probably about something on the screen
            return [Step("delete", f"delete {p}", {"ref": r}) for p, r in zip(parts, refs)]
        return None
    # move, copy
    t = re.sub(r"^(?P<a>[\w .]+?) (?:goes|belongs|should go|has to go) (?=(?:in|into|inside|to|on) )", r"move \g<a> ", t)
    m = re.fullmatch(r"(?P<v>move|put|copy|drag|transfer|send|place|duplicate|throw|stick|drop|toss|shove|stuff) (?P<a>.+?)(?: (?:to|into|in|inside|onto|on) (?P<b>.+))?", t)
    late = re.fullmatch(rf"(?P<v>move|put|copy|transfer|send) (?P<a>.+ (?:on|in|from) (?:the |my )?{PLACE}(?: folder)?) (?:to|into) (?P<b>.+)", t)
    m = late or m                              # "all the pdfs on my desktop / to documents"
    if m and (m["b"] or m["v"] in ("copy", "duplicate")):
        a, b = m["a"], re.sub(r"^(?:the|my) ", "", m["b"] or "")
        dest = None
        if re.fullmatch(rf"{PLACE}(?: folder)?", b):
            dest = {"root": ROOT[b.split()[0]]}
        elif re.fullmatch(r"(?:it|there|that|this|that folder|this folder|the folder|the new folder|the new one)", b):
            dest = "it"
        elif re.fullmatch(r"(?:a )?new folder (?:called|named) .+", b):
            dest = {"new": _own(re.sub(r"^(?:a )?new folder (?:called|named) ", "", b), raw)}
        elif re.search(r" folder\b", b) or any(_key(b) == _key(n) for n in made) or candidates(b, folder=True):
            r = refer(b if "folder" in b else b + " folder")
            dest = r
        if m["v"] == "duplicate" and not m["b"]:
            dest = {"same": True}
        if dest is None:
            return None
        verb = "copy" if m["v"] in ("copy", "duplicate") else "move"
        many = _many(a)
        if many:
            return [Step("move_all", f"{verb} {a}", {**many, "to": dest, "verb": verb})]
        parts = _split_names(a)
        refs = [_known(p, made) for p in parts]
        sure = lambda r: r and (isinstance(r, str) or r.get("folder") is not None or r.get("where") or any(_key(r["name"]) == _key(n) for n in made) or candidates(r["name"]))
        if not all(sure(r) for r in refs):
            return None                        # not a file here: maybe a window, or something in an app
        if refs in (["it"], ["this"]) and not re.search(r"file|folder|document|picture|photo|pdf", a) and (LAST["path"] is None or time.monotonic() - LAST["at"] > 120):
            return None
        return [Step(verb, f"{verb} {p}", {"ref": r, "to": dest}) for p, r in zip(parts, refs)]
    m = re.fullmatch(rf"(?:what(?:'s| is| files are| do i have)?|list|show me(?: what(?:'s| is))?|tell me what(?:'s| is))(?: (?:all|everything|the|my|files?|there|is|that's|and|folders?))* (?:in|on|inside)(?: (?:the|my))? (?P<a>{PLACE}|.+? folder)(?: folder)?", t)
    if m:
        w = m["a"].split()[0]
        return [Step("list", "looking", {"root": ROOT[w]} if w in ROOT and len(m["a"].split()) == 1 else {"ref": refer(m["a"])})]
    # find it and show me where it is
    m = re.fullmatch(r"(?:find|where is|where's|where did i put|locate|look for|search for) (?P<a>.+?)(?: (?:for me|on my (?:computer|pc|laptop)))?", t)
    if m and re.search(rf"\b(?:file|folder|document|{KIND[3:-1]})\b|\.\w{{2,4}}$", m["a"]):
        r = refer(m["a"])
        if isinstance(r, dict) and not re.search(r"^(?:on|me|a|an|some) |\b(?:about|online|google|youtube|internet|web)\b", r["name"]):
            return [Step("find", f"find {r['name']}", {"ref": r})]
    # save what's open, into any folder of yours
    m = re.fullmatch(r"save(?: (?:it|this|that|my work|(?:the|this|my) (?:file|document|sheet|workbook|note|page|work)))?(?: (?:as|called|named) (?P<n>.+?))?(?: (?:in|into|inside|to|on|under) (?P<d>.+?))?(?: (?:as|called|named|and (?:call|name) it) (?P<n2>.+))?", t)
    if m and m["d"] and not re.fullmatch(rf"(?:the |my )?{PLACE}(?: folder)?", m["d"]):
        d, name = m["d"], m["n2"] or m["n"] or ""
        if re.fullmatch(r"(?:a |the )?new folder", d) and " as " in name:      # "in a new folder called finals as physics"
            f, name = name.split(" as ", 1)
            d = "new folder called " + f
        new = re.fullmatch(rf"(?:a |the )?new folder(?: (?:called|named) (?P<x>.+?))?{IN}", d)
        if new and new["x"]:
            to = {"new": _own(new["x"], raw), "where": ROOT.get(new["w"] or "", "Desktop")}
        elif new:
            return None
        else:
            r = _known(d if "folder" in d else d + " folder", made)
            if not r or isinstance(r, dict) and not (r.get("made") or r.get("inside") or "folder" in d or candidates(r["name"], folder=True, where=r.get("where", ""))):
                return None
            to = r
        return [Step("save_in", f"save it{' as ' + name if name else ''} in {d}", {"name": _own(name, raw) if name else "", "to": to})]
    # open, close
    m = re.fullmatch(r"(?:open up|open|show me|pull up|bring up) (?P<a>.+)", t)
    if m:
        a = m["a"]
        # "open notes with word", "open this file in chrome"
        w = re.fullmatch(r"(?P<f>.+?) (?:with|in|using|inside) (?:the |my )?(?P<p>[a-z ]+?)(?: (?:app|program|instead))?", a)
        if w and w["p"] not in ROOT and not re.search(r"\b(?:folder|window|tab|mode)\b", w["p"]):
            import apps
            f = _known(w["f"], made)
            if f and apps.program(w["p"]) and (isinstance(f, str) or f.get("made") or candidates(f["name"], f.get("kind", ""), f.get("where", ""), f.get("folder"))):
                return [Step("open_with", f"open it in {w['p']}", {"ref": f, "app": w["p"]})]
        # "open budget next to notes", "open budget and notes side by side"
        w = re.fullmatch(r"(?P<x>.+?) (?:and|next to|beside|with) (?P<y>.+?)(?P<s> side by side| next to each other)?", a)
        if w and (w["s"] or re.search(r" (?:next to|beside) ", a)):
            two = [_known(w["x"], made), _known(w["y"], made)]
            if all(isinstance(f, dict) and candidates(f["name"], f.get("kind", ""), f.get("where", ""), f.get("folder")) for f in two):
                return [Step("open", f"open {f['name']}", {"ref": f}) for f in two] + [Step("files_beside", "side by side", {"names": [f["name"] for f in two]})]
        if POINT.fullmatch(a) or re.fullmatch(IT, a) and re.search(r"file|folder|document", a):
            return [Step("open", "open it", {"ref": _known(a, made)})]
        if re.fullmatch(IT, a) and (LAST["path"] or made):
            return [Step("open", "open it", {"ref": "it"})]
        if re.fullmatch(rf"(?:the |my )?(?:{PLACE}(?: folder)?)", a) and re.search(r"folder|downloads|documents|pictures", a):
            return [Step("open_root", f"open {a}", {"root": ROOT[re.search(PLACE, a)[0]]})]
        r = _known(a, made)
        if isinstance(r, dict) and not re.fullmatch(r"(?:first|second|third|last|latest|newest|new|recent)(?: .*)?", r["name"]) and (r.get("folder") is not None or r.get("where") or re.search(r"\.\w{2,4}$", r["name"]) or any(_key(r["name"]) == _key(n) for n in made)):
            return [Step("open", f"open {r['name']}", {"ref": r})] if any(_key(r["name"]) == _key(n) for n in made) or r.get("inside") or candidates(r["name"], r.get("kind", ""), r.get("where", ""), r.get("folder")) else None
        m = re.fullmatch(rf"(?:the |my )?(?:latest|newest|last|most recent)(?: (?P<k>{KIND}))?(?: (?:file|document|download|one))?{IN}", a)
        if m and (m["k"] or m["w"] or "download" in a):
            return [Step("open_latest", "open the newest one", {"kind": m["k"] or "", "where": ROOT.get(m["w"] or "", "Downloads")})]
        return None
    m = re.fullmatch(r"close (?P<a>.+)", t)
    if m and (re.fullmatch(r"(?:it|that|this)(?: (?:file|folder|document))", m["a"]) or (made and re.fullmatch(IT, m["a"])) or re.search(r"\b(?:file|folder|document)\b", m["a"])):
        r = _known(m["a"], made)
        return [Step("close_file", "close it", {"ref": r})] if r else None
    return None


def _split_names(a):
    """'budget and notes' -> both, but 'salt and pepper' stays one when that file exists."""
    a = re.sub(r"^(?:both )?(?:the |my )?(files|folders) (?:called |named )?(?=.+(?:,| and ))", "", a)
    if not re.search(r",| and ", a) or candidates(re.sub(r"^(?:the|my) ", "", re.sub(rf"(?: (?:file|folder)s?)?(?: (?:on|in|from) (?:the |my )?{PLACE})?$", "", a))):
        return [a]
    end = re.search(rf"(?: (?:on|in|from) (?:the |my )?{PLACE})$", a)
    body = a[:end.start()] if end else a
    kind = re.search(r" (file|folder)s$", body)
    body = body[:kind.start()] if kind else body
    return [p.strip() + (f" {kind[1]}" if kind else "") + (end[0] if end else "") for p in re.split(r",\s*(?:and )?|\s+and\s+", re.sub(r"^both ", "", body)) if p.strip()]


def _many(a):
    """'all the screenshots in downloads' -> which ones."""
    m = re.fullmatch(rf"(?:all|every|each)(?: (?:of|the|my))* (?P<k>(?:{KIND}|screenshot|file|folder|empty folder)s?)(?P<x> (?:called|named|with|that (?:start|begin)s? with|that contains?|that have) (?P<n>.+?)(?: in (?:the |their )?name)?)?{IN}", a)
    if not m:
        return None
    k = m["k"].rstrip("s") if m["k"] not in ("excels",) else "excel"
    return {"kind": k, "name": m["n"] or "", "where": ROOT.get(m["w"] or "", "Desktop")}


def _known(phrase, made):
    r = refer(phrase)
    if isinstance(r, str) and made:
        return "it"                                # "make a file … and open that": the new one
    if isinstance(r, dict) and any(_key(r["name"]) == _key(n) for n in made):
        r = {**r, "made": True}
    return r


def _matching(q):
    d = system.roots().get(q["where"])
    exts, out = KINDS.get(q["kind"], ()), []
    for p in sorted(d.iterdir()) if d else []:
        if p.name.startswith((".", "~$")) or p.name.lower() == "desktop.ini" or p.suffix.lower() == ".lnk":
            continue
        folder = p.is_dir()
        if q["kind"] == "folder" and not folder or q["kind"] == "empty folder" and not (folder and not any(p.iterdir())) or q["kind"] == "file" and folder:
            continue
        if q["kind"] == "screenshot" and not re.match(r"screen ?shot|screenshot", p.stem, re.I) or exts and (folder or p.suffix.lower() not in exts):
            continue
        if q["name"] and _key(q["name"]) not in _key(p.stem):
            continue
        out.append(p)
    return out


# ================================================================ windows

SIDES = {"left": "left", "right": "right", "top": "top", "bottom": "bottom", "top left": "top left", "top right": "top right", "bottom left": "bottom left", "bottom right": "bottom right", "center": "center", "middle": "center",
         "upper left": "top left", "upper right": "top right", "lower left": "bottom left", "lower right": "bottom right"}
SIDE = r"(?:on |to |in |at )?(?:the )?(?P<s>(?:top|bottom|upper|lower) (?:left|right)|left|right|top|bottom|center|middle)(?: hand)?(?: side| half| corner)?(?: of the screen)?"


def _win(name):
    import fastpath
    n = re.sub(r"^(?:the|my|this|that) |(?: (?:window|app|program))$", "", name.strip())
    return fastpath.match_window(fastpath.MISHEARD.get(n, n), app_only=True) or fastpath.match_window(fastpath.MISHEARD.get(n, n)) if n else None


def _names(a):
    return [n.strip() for n in re.split(r",\s*(?:and )?|\s+and\s+|\s+with\s+|\s+next to\s+|\s+beside\s+", re.sub(r"^both ", "", a)) if n.strip()]


def _app(name, opened=()):
    """A window that's open, or an app we can open: {"hwnd"} or {"app"}. None if it's neither."""
    import fastpath
    w = _win(name)
    if w:
        return {"hwnd": w[0], "name": name}
    app = fastpath.resolve_app(name)
    return {"app": app, "name": name} if app else None


def _windows(t):
    # "put chrome on the left and notepad on the right"
    both = re.fullmatch(rf"(?:put|move|snap|place|keep|have|open|show|bring) (.+)", t)
    if both:
        pass
    both = both or re.fullmatch(rf"(.+? (?:(?:on|to) )?(?:the )?(?:left|right|top|bottom)(?: side)?,? and .+? (?:left|right|top|bottom)(?: side)?)", t)
    if both:
        parts = [re.fullmatch(rf"(?:put |move |snap |place |open |keep )?(?P<w>.+?) {SIDE}", p.strip()) for p in re.split(r"\s*,\s*(?:and )?|\s+and\s+(?:then )?", both[1])]
        if len(parts) >= 2 and all(parts):
            who = [_app(p["w"]) for p in parts]
            if all(who):
                return [Step("layout", " and ".join(f"{p['w']} {SIDES[p['s']]}" for p in parts), {"windows": who, "areas": [SIDES[p["s"]] for p in parts]})]
    m = re.fullmatch(r"(?:split(?: the)? screen|split view|side by side|(?:put|show|open|arrange|have) (?P<x>.+?) side by side|(?:put|move|place|open|snap) (?P<z>(?!it |this |that |them ).+? (?:next to|beside) .+)|(?:split(?: the)? screen(?: with| between)?|tile|compare) (?P<y>.+))", t)
    m = m or re.fullmatch(r"(?:arrange|tile|organi[sz]e|line up)(?: (?:all|my|the|open))* windows", t)
    if m:
        g = m.groupdict() if m.groupdict() else {}
        a = g.get("x") or g.get("y") or g.get("z")
        if a and re.fullmatch(r"(?:them|these|both|the two|both of them|my windows|the windows|all (?:of )?(?:my |the )?(?:open )?windows|everything|(?:these|the|my) (?:two )?windows|two windows)", a):
            a = None
        who = [_app(n) for n in _names(a)] if a else []
        if a and (not all(who) or not 2 <= len(who) <= 4):
            return None
        return [Step("layout", "side by side", {"windows": who, "areas": [], "all": bool(re.search(r"\b(?:all|windows)\b", t) and not a and "side" not in t)})]
    if re.fullmatch(r"(?:swap|switch|flip|trade)(?: (?:the|these|those|both|two|them|my))*(?: (?:windows?|sides|places|around|screens))*", t) and re.search(r"swap|sides|places|around|flip", t):
        return [Step("swap", "swap the two windows")]
    m = re.fullmatch(r"(?P<v>minimi[sz]e|close|hide)(?: (?:everything|all(?: (?:the|my|of|other|windows|apps))*|every(?: other)? (?:window|app)|the (?:rest|others)|(?:(?:the|my|all) )*other (?:windows|apps)))+(?: (?:but|except(?: for)?|besides|other than|apart from) (?P<x>.+))?", t)
    if m:
        keep = [_win(n) for n in _names(m["x"])] if m["x"] and not re.fullmatch(r"(?:this|this one|it|the one in front|this window|the current one)", m["x"]) else []
        if not all(keep):
            return None
        if not m["x"] and not re.search(r"\bother|others|rest\b", t) and m["v"].startswith(("min", "hid")):
            return [Step("desktop", "show the desktop")]
        if not m["x"] and m["v"] == "close" and not re.search(r"\bother|others|rest\b", t):
            return [Step("others", "close all windows", {"op": "close", "keep": [], "none": True})]
        return [Step("others", f"{m['v']} the others", {"op": "close" if m["v"] == "close" else "minimize", "keep": [k[0] for k in keep]})]
    if re.fullmatch(r"(?:switch|go|take me|bring me|change|flip)(?: back)?(?: to)?(?: the)? (?:last|previous|other|back|window before)(?: (?:window|app|one|program))?|(?:switch|go) back|alt tab|switch windows?|(?:go to |switch to )?(?:the )?(?:previous|other|last) (?:window|app)", t):
        return [Step("previous", "switch back")]
    m = re.fullmatch(r"(?P<v>minimi[sz]e|maximi[sz]e|close|restore) (?P<a>.+)", t)
    if m and re.search(r",| and ", m["a"]) and "tab" not in m["a"].split():
        who = [_win(n) for n in _names(m["a"])]
        if len(who) >= 2 and all(who):
            op = m["v"].replace("ise", "ize")
            return [Step("window", f"{op} {w[1][:30]}", {"op": op, "hwnd": w[0]}) for w in who]
    m = re.fullmatch(r"(?:open|start|launch) (?P<a>.+)", t)
    if m and re.search(r",| and ", m["a"]):
        import fastpath
        names = _names(m["a"])
        if 2 <= len(names) <= 5 and all(fastpath.resolve_app(n) for n in names):
            return [Step("app", f"open {n}", {"app": fastpath.resolve_app(n), "name": n}) for n in names]
    if re.fullmatch(r"(?:what|which)(?: (?:windows|apps|programs))?(?: (?:do i have|are|is|have i got))? (?:open|running)(?: right now)?", t):
        return [Step("which_open", "looking")]
    return None


# ================================================================ Excel

COLOR = {"red": "#ff0000", "green": "#00b050", "blue": "#0070c0", "yellow": "#ffff00", "orange": "#ffc000", "purple": "#7030a0", "pink": "#ff99cc", "grey": "#bfbfbf", "gray": "#bfbfbf", "black": "#000000", "white": "#ffffff",
         "light blue": "#9dc3e6", "light green": "#a9d08e", "dark blue": "#1f4e79"}
FN = {"sum": "SUM", "total": "SUM", "average": "AVERAGE", "mean": "AVERAGE", "max": "MAX", "maximum": "MAX", "highest": "MAX", "biggest": "MAX", "min": "MIN", "minimum": "MIN", "lowest": "MIN", "smallest": "MIN", "count": "COUNT"}
C1 = r"[a-z]{1,2}\d{1,4}"
ORD = {"first": 1, "top": 1, "header": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def _cells(t):
    """'cell b 2 through b nine', 'the first row', 'column c', 'everything' -> 'B2:B9', '1:1', 'C:C', 'used'"""
    t = re.sub(r"^(?:the|my|all of|all) ", "", t.strip())
    t = re.sub(r"\b(?:the )?(?:cells?|range) ", "", t)
    t = re.sub(r"\b([a-z]) (\d{1,4})\b", r"\1\2", t)
    if re.fullmatch(C1, t):
        return t.upper()
    m = re.fullmatch(rf"({C1}) ?(?:to|through|thru|until|till|-|:|and) ?({C1})", t)
    if m:
        return f"{m[1]}:{m[2]}".upper()
    m = re.fullmatch(r"columns? ([a-z])(?: ?(?:to|through|and|-) ?([a-z]))?", t) or re.fullmatch(r"([a-z]) column()", t)
    if m:
        return f"{m[1]}:{m[2] or m[1]}".upper()
    m = re.fullmatch(r"rows? (\d+)(?: ?(?:to|through|and|-) ?(\d+))?", t)
    if m:
        return f"{m[1]}:{m[2] or m[1]}"
    m = re.fullmatch(r"(first|top|header|second|third|fourth|fifth) (row|line|column)s?", t)
    if m:
        n = ORD[m[1]]
        return f"{n}:{n}" if m[2] != "column" else f"{chr(64 + n)}:{chr(64 + n)}"
    if re.fullmatch(r"(?:headers?|titles|headings?)", t):
        return "1:1"
    if re.fullmatch(r"(?:everything|it all|whole (?:thing|sheet|table)|entire (?:thing|sheet|table)|(?:this |that )?(?:table|sheet|data|numbers)|whole page)", t):
        return "used"
    if re.fullmatch(r"(?:this|that|these|those|it|them|selection|selected|(?:this|that|these|selected|highlighted)(?: (?:ones|cells?|one|part))?)", t):
        return "selection"
    m = re.fullmatch(r"(.+?) (?:column|row)|column (?:called|named) (.+)", t)
    if m:
        return "head:" + (m[1] or m[2])            # looked up in the first row when it runs
    return ""


def _value(v):
    v = v.strip()
    if v.lower() in ("today", "today's date", "the date", "the date today", "todays date"):
        return time.strftime("%Y-%m-%d")
    n = library.digits(v)
    if re.fullmatch(r"-?\d[\d,]*(?:\.\d+)?", n):
        f = float(n.replace(",", ""))
        return int(f) if f.is_integer() else f
    return v


PAIRS = r"(?:first name|last name|full name|user name|phone number|email address|home address|street address|zip code|due date|start date|end date|birth date|date of birth|job title|unit price|total price|order number|serial number|credit card|post code)"


def _words(a, count=0):
    """A list said without pauses. 'name age and city' -> three, 'mango 1 mango 2 and mango 3' -> three. None = leave it."""
    if "," in a or " and " not in a:
        return None
    head, last = a.rsplit(" and ", 1)
    w, l = head.split(), last.split()
    if len(w) < 2:
        return None
    if len(l) > 1 and w.count(l[0]) >= 2:           # the same first word each time
        return [p.strip() for p in re.split(rf"(?<!^) (?={re.escape(l[0])}\b)", head)] + [last]
    if len(l) == 1 and (not count or count == len(w) + 1):
        return re.findall(rf"{PAIRS}|\S+", head) + [last]
    return None


def _items(a, raw):
    """'apples, oranges and bananas', '5 10 15', '1 to 20 by 0.5' -> the list"""
    a = re.sub(r"\b(\d+) and a half\b", r"\1.5", re.sub(r"\b(\w+) and a half\b", lambda k: library.digits(k[0]), a))
    n = library.digits(a)
    n = re.sub(r"\bwith (?:an? )?(?=(?:increments?|steps?|intervals?|jumps?) \d)", "with ", n)
    n = re.sub(r"\b(increments?|steps?|intervals?|jumps?) (?=\d)", r"\1 of ", n)
    m = re.fullmatch(r"(?:the )?(?:numbers? )?(?:from )?(-?\d+(?:\.\d+)?) (?:to|through|thru|until|up to) (-?\d+(?:\.\d+)?)(?: (?:in|with|by|with an?)?(?: ?(?:steps?|increments?|intervals?|jumps?) of| ?an? (?:step|increment|interval) of|)? ?(\d+(?:\.\d+)?)(?: (?:steps?|increments?|each(?: time)?))?)?", n)
    if m:
        a0, b0, s = float(m[1]), float(m[2]), abs(float(m[3] or 1)) or 1
        k = int(abs(b0 - a0) / s + 1e-9) + 1
        if k <= 400:
            v = [round(a0 + (s if b0 >= a0 else -s) * i, 6) for i in range(k)]
            return [int(x) if float(x).is_integer() else x for x in v]
        return None
    if re.match(r"-?\d+(?:\.\d+)? (?:to|through) -?\d", n):
        return None                                # some other way of counting: the AI works it out, never write these words
    if re.fullmatch(r"(?:-?\d+(?:\.\d+)?[ ,]*(?:and )?){2,}", n):
        return [_value(x) for x in re.findall(r"-?\d+(?:\.\d+)?", n)]
    if a in ("the days of the week", "days of the week", "the weekdays"):
        return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"] + ([] if "weekdays" in a else ["Saturday", "Sunday"])
    if re.fullmatch(r"(?:the |all (?:the )?)?months(?: of the year)?", a):
        return "January February March April May June July August September October November December".split()
    bits = [b.strip() for b in re.split(r",\s*(?:and\s+)?|\s+and\s+", a) if b.strip()]
    out = [_value(_own(b, raw)) for b in bits]
    return [x[:1].upper() + x[1:] if isinstance(x, str) and x.islower() else x for x in out]


VAGUE = re.compile(r"^(?:a|an|some|something|random|example|sample|my|your|about|any|more|other|things?|stuff|\d+ (?:random|different|sample|example|fake|names|items|people|products|\w+s))\b|\b(?:about|random|sample|example|fake|made up|realistic)\b")


def _excel(t, raw):
    """One request about the open sheet -> [Step] or None."""
    t = re.sub(r"\b(?:in|on|into|inside|within) (?:the |my |this )?(?:excel|sheet|spreadsheet|workbook)(?: (?:sheet|file))?\b", "", t)
    t = re.sub(r"\bpound sign\b", "#", " ".join(t.split()))
    t = re.sub(r"^(?:drop|throw|stick|pop|chuck|jot(?: down)?|whack) (?=.+ (?:in|into|down|across|at|on) )", "put ", t)
    t = re.sub(r"^(?:whip up|knock up|throw together|drop|lay out) (?=(?:a |an |the |me a )?table)", "make ", t)
    x = lambda do, say, **k: [Step("excel", say, {"do": do, **k})]
    STEP = r"(?:(?:in|with|by|at) (?:an? )?(?:steps?|increments?|intervals?|jumps?) of \S+|by \S+)"
    t = re.sub(rf"^(.*?\d) (in (?:the )?(?:column|row|cell) \S+) ({STEP})$", r"\1 \3 \2", t)
    if re.match(rf"\S+ (?:to|through) \S+(?: {STEP})? (?:in|down) (?:column|row)|(?:headers?|headings?|columns) \w+,|(?:new|another|next) row (?:with|for)|[a-z] ?\d+ (?:is|to|equals) ", t):
        t = ("make " if re.match(r"head|columns", t) else "add " if "row" in t.split()[1:2] else "write " if " to " in t and not re.match(r"[a-z] ?\d+ ", t) else "set ") + t
    t = re.sub(r"^in (?:the )?(?:box|cell|square) (\S+(?: \d+)?),? i (?:want|need|would like)(?: to (?:have|see|write))?(?: the (?:number|word|text))? (.+)$", r"in \1 write \2", t)
    t = re.sub(r"^fill (.+?) with (?!yellow|red|green|blue|orange|pink|purple|gr[ae]y)(.+)$", r"write \2 in \1", t)
    if re.fullmatch(r"(?:open|start|make|create|give me|new)?(?: (?:a|an|me|new|blank|empty|another|fresh))* (?:excel|workbook|spreadsheet|excel (?:file|sheet|workbook|spreadsheet))", " " + t if not t.startswith(("open", "start", "make", "create", "give", "new")) else t):
        return [Step("excel_open", "open Excel", {"new": bool(re.search(r"\b(?:new|blank|empty|sheet|spreadsheet|workbook|file)\b", t))})]
    m = re.fullmatch(r"(?:open|start|make|create)(?: (?:a|an|me|new|blank|empty|another))* (?:excel (?:file|sheet|workbook|spreadsheet)|spreadsheet|workbook)(?: (?:called|named)) (?P<n>.+?)" + IN, t)
    if m and len(m["n"].split()) <= 6 and not re.search(r"\bwith\b", m["n"]):
        return [Step("excel_open", "a new sheet", {"new": True}), Step("save_as", f"save as {m['n']}", {"name": _own(m["n"], raw), "where": m["w"] or "desktop"})]
    m = re.fullmatch(r"(?:add|make|create|insert)(?: (?:a|another|new|me))* (?:tab|sheet)(?: (?:called|named) (?P<n>.+))?", t)
    if m:
        return x("sheet", "new sheet", name=_own(m["n"], raw) if m["n"] else "")
    # a table with these headings
    m = re.fullmatch(r"(?:make|create|add|write|put|start|set up|build)(?: (?:a|an|me|the|new|some))* (?:table|columns?|headers?|headings?|titles?)(?: (?:with|for|called|named|of|as|that say))*(?: (?:the )?(?:columns?|headers?|headings?|titles?)(?: (?:called|named|for|of))?)? (?P<v>.+)", t)
    if m and not VAGUE.search(m["v"]) and not re.fullmatch(r"[a-z]", m["v"]):
        it = _items(", ".join(_words(m["v"]) or [m["v"]]), raw)
        if it and 2 <= len(it) <= 12 and all(len(str(i).split()) <= 4 for i in it):
            return x("table", "headings " + ", ".join(map(str, it)), at="A1", rows=[it])
    m = re.fullmatch(r"(?:add|make|create|insert)(?: (?:a|another|new|one))* column (?:called|named|for) (?P<v>.+)", t)
    if m and len(m["v"].split()) <= 4 and not re.search(r",| and ", m["v"]):
        v = _own(m["v"], raw)
        return x("write", f"column {m['v']}", at="1+", rows=[[v[:1].upper() + v[1:]]])
    # rows and columns: delete, insert
    m = re.fullmatch(r"(?:delete|remove|get rid of) (?:the |whole |entire )*(?P<a>rows? \d+(?: ?(?:to|through|and|-) ?\d+)?|columns? [a-z](?: ?(?:to|through|and|-) ?[a-z])?|(?:first|top|second|third|fourth|fifth) (?:row|column)|.+ column)", library.digits(t))
    if m and (at := _cells(m["a"])):
        return x("delete", f"delete {m['a']}", at=at)
    m = re.fullmatch(r"(?:insert|add|put)(?: (?:a|an|new|another|empty|blank))* (?P<k>row|column) (?P<s>above|below|before|after|under|to the left of|to the right of) (?:the )?(?:row |column )?(?P<n>\d+|[a-z]\b|first row|top row|header|first column)", library.digits(t))
    if m:
        n = {"first row": "1", "top row": "1", "header": "1", "first column": "a"}.get(m["n"], m["n"])
        after = m["s"] in ("below", "after", "under", "to the right of")
        if n.isdigit() == (m["k"] == "row"):
            n = str(int(n) + after) if n.isdigit() else chr(ord(n) + after)
            return x("insert", f"add a {m['k']}", at=f"{n}:{n}".upper())
    # clear
    m = re.fullmatch(r"(?:clear|empty|erase|delete|wipe|remove)(?: (?:everything|all|the (?:contents?|text|numbers|data)|what's|what is)(?: (?:in|from|of|on))?)? (?P<a>.+)", t) or re.fullmatch(r"(?:clear|empty|erase|delete|wipe|remove) (?P<a>everything|it all)", t)
    if m and (at := _cells(library.digits(m["a"]))) and not at.startswith("head:"):
        return x("clear", f"clear {m['a']}", at=at)
    if re.fullmatch(r"(?:press |hit )?(?:enter|return)", t):
        return [Step("nothing", "")]
    m = re.fullmatch(r"(?:type|write|enter) (?P<f>=\w+\([a-z0-9:, ]+\))", t)
    if m:
        return x("write", m["f"], at="cell", rows=[[m["f"].upper()]])
    # go to a cell
    m = re.fullmatch(r"(?:go to|select|jump to|click(?: on)?|highlight|move to) (?P<a>.+)", library.digits(t))
    if m and (at := _cells(m["a"])) and at not in ("selection",) and not at.startswith("head:"):
        return x("select", f"select {m['a']}", at=at)
    # sort
    m = re.fullmatch(r"(?:sort|order|arrange)(?: (?:it|this|everything|the (?:table|sheet|data|rows|list)|by|the|them|all))*(?: by)? (?P<c>(?:column )?[a-z]|(?:the )?\w+?(?: \w+)??)(?: column)?(?: (?P<d>(?:from |in |with |the )*(?:descending|highest|biggest|largest|high|z|most|newest|ascending|lowest|smallest|low|a|least|oldest|alphabetical(?:ly)?)(?: (?:order|first|to|low|lowest|high|highest|a|z|smallest|biggest|largest))*))?", t)
    alone = re.fullmatch(r"(?:sort|order) (?:the )?column (?P<c>[a-z])(?: (?P<d>.+))?", t)
    m = alone or m
    if m and ("by" in t.split() or alone):
        c = re.sub(r"^(?:the|column) ", "", m["c"])
        return x("sort", f"sort by {c}", at="used", by=c.upper() if len(c) == 1 else "head:" + c, desc=bool(m["d"] and re.match(r"(?:from |in |with |the )*(?:desc|high|big|larg|z|most|newest)", m["d"])))
    m = re.fullmatch(r"(?:what(?:'s| is)|tell me|how much is|calculate|show me) (?:the )?(?P<f>sum|total|average|mean|max|maximum|highest|biggest|min|minimum|lowest|smallest|count)(?: (?:of|for|in|the|numbers?|values?|all))*(?: (?P<a>.+))?", library.digits(t))
    if m:
        at = _cells(m["a"]) if m["a"] else "selection"
        if not at and len(m["a"].split()) <= 2:
            at = "head:" + m["a"]
        if at:
            return x("calc", f"{m['f']} of {m['a'] or 'those'}", at=at, fn=FN[m["f"]])
    # totals and averages
    m = re.fullmatch(r"(?:(?:put|write|add|get|give me|calculate|find|show(?: me)?|do|make)(?: (?:the|a|an|me))* )?(?P<f>sum|total|average|mean|max|maximum|highest|biggest|min|minimum|lowest|smallest|count)(?: up)?(?: (?:of|for|in|the|numbers?|values?|all|everything))*(?: (?P<a>.+?))?(?: (?:in|into|to|at) (?:cell )?(?P<c>[a-z] ?\d{1,4}))?", library.digits(re.sub(r"^add up", "sum", t)))
    if m and (m["a"] or m["f"] in ("sum", "total")):
        fn = FN[m["f"]]
        at = _cells(m["a"]) if m["a"] else "used"
        if not at and not m["c"] and len(m["a"].split()) <= 2:
            at = "head:" + m["a"]
        if at and m["c"] and ":" in at:
            return x("write", f"{m['f']} of {m['a']}", at=m["c"].replace(" ", "").upper(), rows=[[f"={fn}({at})"]])
        if at and not m["c"]:
            return x("sum", f"{m['f']} of {m['a'] or 'everything'}", at=at, fn=fn)
    # chart
    m = re.fullmatch(r"(?:make|create|draw|add|insert|give me|show me|turn (?:this|it|that) into|build)(?: (?:a|an|me))* (?P<k>bar|column|line|pie|scatter|area)?(?: )?(?:chart|graph)(?: (?:of|from|with|for|out of) (?P<a>.+))?", t)
    if m and (at := _cells(library.digits(m["a"])) if m["a"] else "used") and not at.startswith("head:"):
        return x("chart", f"{m['k'] or 'column'} chart", at=at, kind=m["k"] or "column")
    # looks
    how = {}
    m = re.fullmatch(r"(?:make|turn|set|format|show|change) (?P<a>.+?) (?:(?:to|as|in|into) )?(?:a |an )?(?P<h>(?:(?:bold|italic|centered|big|bigger|" + "|".join(sorted(COLOR, key=len, reverse=True)) + r"|money|dollars?|currency|percent(?:ages?)?|dates?|whole numbers?)(?: and |, | )?)+)", library.digits(t))
    if not m:
        m = re.fullmatch(r"(?P<h>bold|italici[sz]e|center|centre|underline|highlight|color|colour|fill|shade|outline|add borders to|put borders (?:on|around)) (?P<a>.+?)(?: (?:in |with |to )?(?P<c>" + "|".join(sorted(COLOR, key=len, reverse=True)) + r"))?", library.digits(t))
    if m and (at := _cells(m["a"])):
        h, c = m["h"], m.groupdict().get("c")
        if re.match(r"(?:highlight|color|colour|fill|shade)", h):
            how["fill"] = COLOR.get(c or "yellow")
        elif c:
            how["fill"] = COLOR[c]
        else:
            col = next((k for k in sorted(COLOR, key=len, reverse=True) if re.search(rf"\b{k}\b", h)), None)
            if col:
                how["fill"] = COLOR[col]
                if col in ("black", "blue", "dark blue", "purple"):
                    how["color"] = "#ffffff"
        if "bold" in h:
            how["bold"] = True
        if "italic" in h:
            how["italic"] = True
        if re.search(r"cent(?:er|re)", h):
            how["center"] = True
        if "big" in h:
            how["size"] = 14
        if "border" in h or "outline" in h:
            how["borders"] = True
        for w, f in (("money|dollar|currency", "money"), ("percent", "percent"), ("date", "date"), ("whole", "whole")):
            if re.search(w, h):
                how["number"] = f
        if how:
            return x("format", f"format {m['a']}", at=at, **how)
    # writing
    t = re.sub(r"^count (?:from )?(?=\S+ (?:to|up to) )", "write ", t)
    V = r"(?:write|put|type|enter|add|fill in|set|list|insert)"
    AT = r"(?:column [a-z]|row \d+|(?:cell )?[a-z] ?\d{1,4})"
    two = re.fullmatch(rf"{V} (.+? (?:in|into|down) {AT}(?:,? and |, |$)){{2,}}", library.digits(t) + "")
    if two:                                    # "rent and food in column a and 500 and 200 in column b": one job per place
        out = []
        for b in re.finditer(rf"(.+?) (in|into|down) ({AT})(?:,? and |, |$)", re.sub(rf"^{V} ", "", t)):
            got = _excel(f"write {b[1]} {b[2]} {b[3]}", raw)
            if not got:
                return None
            out += got
        return out
    P = r"(?:in|into|to|at|on|starting (?:at|in|from)|down|across|under|along)"
    m = re.fullmatch(rf"(?P<w>in|at) (?P<a>.+?),? {V} (?P<v>.+)", t)
    for cut in re.finditer(rf" (?={P} )", t) if not m and re.match(rf"{V} ", t) else []:       # "1 to 5 in column a": only "in column a" is a place
        if _cells(library.digits(re.sub(rf"^{P} (?:the )?", "", t[cut.end():]))):
            m = re.fullmatch(rf"{V} (?P<v>.+)(?P<w>)", t[:cut.start()])
            m = m and {"v": m["v"], "w": t[cut.end():], "a": None}
            break
    if m:
        d = m if isinstance(m, dict) else m.groupdict()
        where = d.get("a") or re.sub(r"^(?:in|into|to|at|on|starting (?:at|in|from)|down|across|under|along) (?:the )?", "", d["w"])
        at = _cells(library.digits(where))
        v = d["v"]
        if at and at not in ("used", "selection") and not VAGUE.search(v) and not at.startswith("head:"):
            if re.match(r"(?:the )?(?:formula|equals)\b", v) or COMPOSEY.search(v):
                return None
            many = _items(v, raw)
            if many is None:
                return None
            row = re.fullmatch(r"(\d+):\1", at)
            col = re.fullmatch(r"([A-Z]):\1", at)
            if row:
                return x("write", f"write {v}", at=f"A{row[1]}", rows=[many])
            if col:
                return x("write", f"write {v}", at=f"{col[1]}+", rows=[[i] for i in many])
            if ":" in at:
                a, b = at.split(":")
                n = _size(a, b)
                if len(many) == 1:
                    return x("write", f"fill {at}", at=a, rows=[[many[0]] * n[1]] * n[0]) if n[0] * n[1] <= 400 else None
                if n[1] == 1 and len(many) == n[0]:
                    return x("write", f"write {v}", at=a, rows=[[i] for i in many])
                return x("write", f"write {v}", at=a, rows=[many]) if n[0] == 1 and len(many) == n[1] else None
            if len(many) > 1 and re.match(r"(?:across|along)", d["w"] or ""):
                return x("write", f"write {v}", at=at, rows=[many])
            if len(many) > 1 and (re.match(r"(?:down|starting)", d["w"] or "") or all(isinstance(i, (int, float)) for i in many)):
                return x("write", f"write {v}", at=at, rows=[[i] for i in many])
            return x("write", f"write {v}", at=at, rows=[[_value(_own(v, raw))]])
    m = re.fullmatch(r"(?:set |make |change )?(?:cell )?(?P<a>[a-z] ?\d{1,4}) (?:to|equal to|=|equals) (?P<v>.+)", library.digits(t))
    if m and not VAGUE.search(m["v"]) and not re.search(r"\b(?:plus|minus|times|divided|sum)\b", m["v"]):
        return x("write", f"{m['a']} = {m['v']}", at=m["a"].replace(" ", "").upper(), rows=[[_value(_own(m["v"], raw))]])
    m = re.fullmatch(r"(?:add|write|put|type|enter)(?: (?:a|the|new|another))* (?:row|line)(?: (?:with|for|of|that says))? (?P<v>.+)|(?:add|write|put|type|enter) (?P<u>.+?) (?:in|on|to|as) (?:the |a )?(?:next|new|bottom|last|another) (?:row|line)", t)
    if m:
        v = m["v"] or m["u"]
        it = None if VAGUE.search(v) else _items(v, raw)
        if it and len(it) >= 2:
            return x("write", "add a row", at="next", rows=[it])
    m = re.fullmatch(r"(?:write|type|put|enter|list|add|fill in) (?P<v>(?:the )?(?:numbers? )?(?:from )?\S+ (?:to|through) .+|(?:the )?(?:days of the week|months(?: of the year)?|weekdays))", t)
    if m and (it := _items(m["v"], raw)) and len(it) > 2:
        return x("write", f"write {m['v']}", at="cell", rows=[[i] for i in it])
    return None


COMPOSEY = re.compile(r"\b(?:poem|story|paragraph|essay|sentence|summary|list of|tips|facts|ideas|names of|states|countries|cities|planets|presidents)\b")


def _size(a, b):
    n = lambda s: sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(re.match(r"[A-Z]+", s)[0])))
    r = lambda s: int(re.search(r"\d+", s)[0])
    return abs(r(b) - r(a)) + 1, abs(n(b) - n(a)) + 1


# ================================================================ understanding a whole sentence

def answer_which(t):
    """You answer "which one?": "the second one", "the one in downloads", "the pdf", "both"."""
    if not ASK["options"] or time.monotonic() - ASK["at"] > 45:
        return None
    o = ASK["options"]
    if re.fullmatch(r"(?:no|nope|none|none of them|never mind|nevermind|cancel|stop|forget it|neither)", t):
        return [Step("say", "Okay, I left them alone.")]
    if ASK["step"].do in ("delete_all", "move_all"):
        if re.fullmatch(r"(?:yes|yeah|yep|sure|ok|okay|do it|go ahead|yes please|please do|yes do it|all of them)", t):
            return [Step(ASK["step"].do, ASK["step"].say, {**ASK["step"].a, "sure": True})] + ASK["rest"]
        return None
    pick = o if len(o) == 1 and re.fullmatch(r"(?:yes|yeah|yep|sure|ok|okay|that one|that's it|yes that one|do it|go ahead|yes please|correct|right)", t) else None
    m = None if pick else re.fullmatch(r"(?:the |open |delete |use |take )*(first|second|third|fourth|fifth|last|1st|2nd|3rd|1|2|3|4|5|one|two|three)(?: (?:one|file|folder|option))?", t)
    if m:
        i = {"first": 0, "1st": 0, "1": 0, "one": 0, "second": 1, "2nd": 1, "2": 1, "two": 1, "third": 2, "3rd": 2, "3": 2, "three": 2, "fourth": 3, "4": 3, "fifth": 4, "5": 4, "last": -1}[m[1]]
        pick = [o[i]] if -1 <= i < len(o) else None
    elif not pick and re.fullmatch(r"(?:both|all|all of them|both of them|every one)", t):
        pick = o
    elif not pick:
        words = [w for w in re.findall(r"[a-z0-9]+", t) if w not in ("the", "one", "in", "on", "my", "from", "file", "a", "that", "s", "is", "it", "folder")]
        fits = [p for p in o if words and all(w.rstrip("s") in system.short(p).lower().replace("_", " ") or p.suffix.lower() in KINDS.get(w, ()) or w == "folder" and p.is_dir() for w in words)]
        if not fits and re.search(r"\bfolder\b", t):
            fits = [p for p in o if p.is_dir()]
        pick = fits if len(fits) == 1 else None
    if not pick:
        return None
    st, rest = ASK["step"], ASK["rest"]
    return [Step(st.do, st.say, {**st.a, "ref": {"path": p}}) for p in pick] + rest


_SEEN = {}
WORDS = None                               # wordings that practice.py linked to one that works


def _learned(t):
    """'throw notes in the box folder' -> 'move notes into the box folder', when practice taught us that."""
    global WORDS
    if WORDS is None:
        WORDS = []
        try:
            import json
            from pathlib import Path
            for a, b in json.loads(Path(__file__).with_name("practice_words.json").read_text(encoding="utf-8")).items():
                rx = re.sub(r"\\\{(\w)\\\}", r"(?P<\1>.+?)", re.escape(a).replace("\\ ", " "))
                WORDS.append((re.compile(rx), b))
        except (OSError, ValueError, re.error):
            pass
    for rx, b in WORDS:
        m = rx.fullmatch(t)
        if m and all(len(v.split()) <= 6 for v in m.groupdict().values()):
            return re.sub(r"\{(\w)\}", lambda k: m.groupdict().get(k[1], k[0]), b)
    return ""


UNDO = re.compile(r"(?:undo|reverse|revert|take (?:that|it) back|bring (?:it|that|them|those) back(?: up)?|(?:return|pull) (?:it|that|them) back(?: up)?|put (?:it|that|them) back|get (?:it|that|them) back|restore (?:it|that|them)|i want (?:it|that|them) back)(?: (?:that|it|this|the|last|thing|change|what you did|please|to how it was))*")


# Sentences where a rule used to do the wrong thing with full confidence. They go to the model that understands them.
LEAVE = re.compile(r"\bpdf\b.*\b(?:save|export|convert)\b|\b(?:save|export|convert|turn)\b.*\b(?:as|to|into) (?:a |an )?pdf\b|^(?:(?:can|could) you )?(?:please )?(?:add|sum|total) up\b.*\bin (?:column|row)\b"
                   r"|\btabs?\b.*\b(?:except|besides|but this|other than|apart from)\b|\b(?:all )?(?:my |the )?other tabs\b"
                   r"|\bfolder for .+ (?:inside|in) (?!(?:my |the )?(?:desktop|documents|downloads|pictures)\b)\w+")


def parse(text, front="", excel_open=None):
    """Asked many times while you're still talking: remember the answer for a moment."""
    k, now = (str(text), front, excel_open, ASK["at"], len(ASK["options"]), LAST["at"]), time.monotonic()
    if k in _SEEN and now - _SEEN[k][0] < 3:
        return _SEEN[k][1]
    if len(_SEEN) > 40:
        _SEEN.clear()
    if LEAVE.search(str(text).lower()):
        _SEEN[k] = (now, None)                    # a rule would only guess here: the AI and the catalog know better
        return None
    exact = by_address(text)
    if exact:
        return exact
    try:
        import hearing
        better = hearing.with_commas(str(text))    # with the commas you spoke
        got = _parse(better, front, excel_open) if better and better.lower() != str(text).lower() else None
        got = got or _parse(text, front, excel_open)
        if not got and (same := _learned(_tidy(text))):
            got = _parse(same, front, excel_open)
    except (Which, LookupError, OSError):
        got = None
    got = got or _missing(_tidy(text))
    _SEEN[k] = (now, got)
    return got


LOST = re.compile(r"(?:where(?:'s| is| did| are)|show me where|find)(?: (?:is|you|the|that|this|my|put|save|saved|store|last|new))*(?: (?:file|folder|it|picture|screenshot|document|photo|copy|one))+(?: (?:go|goes|went|is|saved|now|you (?:just )?(?:made|saved|took|created)))*")


def _last_file():
    """"Where is that file?": the one we just had, shown in its folder."""
    p = LAST.get("path")
    if not p or not p.exists() or time.monotonic() - LAST["at"] > 3600:
        return False, "I haven't made or opened a file in this session yet"
    system.reveal(p)
    return True, f"{p.name} is in {system.short(p.parent)}"


def _close_office(app, throw):
    """All windows of Excel or Word. Unsaved work is only thrown away after your yes."""
    wins = [(h, t) for h, t in winctl.list_windows() if re.search(rf"\b{app}\W*$", t, re.I)]
    if not wins:
        return False, f"{app.capitalize()} isn't open"
    if throw:
        PENDING.update(fn=lambda: _discard(app, wins), at=time.monotonic())
        return True, f"Close {len(wins)} {app.capitalize()} window{'s' if len(wins) > 1 else ''} without saving? Unsaved work is gone for good. Say yes or no."
    for h, _ in wins:
        winctl.window_op("close", h)
    return True, f"closed {len(wins)} {app.capitalize()} window{'s' if len(wins) > 1 else ''} (it may ask you to save)"


PENDING = {"fn": None, "at": 0.0}


def _discard(app, wins):
    ok, msg = system.discard_all(app)
    for h, t in winctl.list_windows():
        if re.search(rf"\b{app}\W*$", t, re.I) and h in {w[0] for w in wins}:
            winctl.window_op("close", h)
    return ok, msg


def _missing(t):
    """"open the file blue penguin report" and there is none: say so, instead of asking an AI or opening something else."""
    m = re.fullmatch(r"(?:(?:can|could|will) you )?(?:please )?(?:open|find|show me|delete|rename) (?:the |my |a )?(?:file|document|spreadsheet|pdf)(?: (?:called|named))? (?P<n>(?!(?:i|that|which|we|you|from|with|on|in|and|to|menu|tab|explorer|manager)\b)[\w' -]{3,60})", t)
    if not m or CUT.search(t) or re.search(r"\b(?:and|then|on|in|to|with|from)\b", m["n"]) or system.find(m["n"], 1):
        return None
    name = m["n"].strip()
    return [Step("tool", f"looking for {name}", {"fn": lambda: (False, f"I can't find a file called {name}. I looked in Desktop, Documents, Downloads, Pictures, Music and Videos")})]


ADDRESS = re.compile(r"(?P<do>rename|move|copy|open|delete) (?:the )?(?:folder |file )?[\"']?(?P<p>(?:Desktop|Documents|Downloads|Pictures|Music|Videos)/.+?)[\"']?(?: (?:to|into|in) (?P<to>[^/]+?|(?:Desktop|Documents|Downloads|Pictures|Music|Videos)(?:/.+?)?))?", re.I)


def by_address(text):
    """"rename the folder Desktop/New folder to school work": written by the understanding part, with the full address. Nothing to guess."""
    m = ADDRESS.fullmatch(str(text).strip(" ."))
    if not m:
        return None
    p, do, to = system.resolve(m["p"]), m["do"].lower(), (m["to"] or "").strip(" \"'")
    if p is None or not p.exists() or do in ("rename", "move", "copy") and not to:
        return None
    if do in ("rename", "open", "delete"):
        return [Step(do, f"{do} {p.name}", {"ref": p, "name": to})]
    d = system.resolve(to)
    return [Step(do, f"{do} {p.name}", {"ref": p, "to": d})] if d is not None and d.is_dir() else None


def _parse(text, front="", excel_open=None):  # noqa: C901
    """The whole sentence as steps, or None when any part of it isn't completely clear."""
    raw = re.sub(r"\s+", " ", str(text)).strip()
    t = _tidy(raw)
    if not t or len(t) > 400:
        return None
    a = answer_which(t)
    if a:
        return a
    if LOST.fullmatch(t):
        return [Step("tool", "looking for your last file", {"fn": _last_file})]
    if re.search(r"\bthe copy\b", t) and re.match(r"(?:delete|remove|open|rename|trash)\b", t):
        p = LAST.get("path")
        if not (p and p.exists() and re.search(r"copy|\(\d+\)| \d+$", p.stem, re.I)):
            return [Step("tool", "looking for the copy", {"fn": lambda: (False, "I haven't made a copy yet, so I deleted nothing")})]
        t = t.replace("the copy", "it")
    if m := re.fullmatch(r"(?:open|make|create|start|give me)(?: me)? (?:a |an |another )?(?:new |blank |empty )+(?:excel )?(?:sheet|sh|spreadsheet|spread sheet|workbook|excel|excel sheet|excel file)", t):
        return [Step("excel_open", "a new sheet", {"new": True})]
    if m := re.fullmatch(r"(?:(?:don't save|close|turn off|shut|quit|exit)(?: (?:all|every|of|the|my|open))* (?P<a>excel|word)(?: (?:files?|sheets?|windows?|workbooks?|documents?|docs?))*(?: (?:and )?(?:without saving|don't save|and don't save(?: (?:them|it|anything))?))?)(?P<b>(?: like)?(?:,? (?:and |can you |then )*(?:close|don't save)(?: (?:all|of|them|it|anything))*)?)", t):
        if re.search(r"\bdon't save|without saving\b", t) or re.search(r"\b(?:all|every|files|sheets|windows|documents|docs|workbooks)\b", t):
            return [Step("tool", f"closing {m['a']}", {"fn": lambda: _close_office(m["a"], bool(re.search(r"don't save|without saving", t)))})]
    import layer
    tools = layer.parse(raw, LAST.get("path"))         # timers, weather, wallpaper, screenshots, settings…
    if tools:
        return [Step("tool", say, {"fn": fn}) for say, fn in tools]
    import desk
    icons = None if re.search(r"\b(?:don't|do not|why|how)\b", t) else desk.groups_of(t)
    if icons:
        return [Step("icons", "arranging your desktop icons", {"groups": icons})]
    if re.search(r"\b(?:to|the|an?|into|and|called|named|with|as|my|of|from|then)$", t) and not re.search(r"\b(?:called|named|columns?|by) a$|\bcolumn [a-z] (?:to|and) a$", t):
        return None                            # you weren't finished: "rename it to…"
    if system.can_undo(60) and re.fullmatch(r"(?:and|an|on) do that|(?:under|undue|undoing|undone|endo) (?:that|it)", raw.lower().strip(" .,!?")):
        t = "undo that"                        # right after a job, that's what it was
    if UNDO.fullmatch(t) and system.can_undo() and not winctl.can_undo(time.monotonic() - system.UNDO[-1][0]):
        return [Step("undo", "undo")]
    m = re.fullmatch(r"i (?:don't|do not) (?:need|want) (?:the |my |this )?(?P<a>.+?) (?:any ?more|any longer|now|open)", t)
    if m and (w := _win(m["a"])):
        return [Step("window", f"close {w[1][:30]}", {"op": "close", "hwnd": w[0]})]
    if re.search(r"\b(?:don't|do not|never|why|how (?:do|to|does|can)|what if|explain|teach|draw|animate|3d)\b", t) or re.match(r"(?:is|are|did|does|was|were|should|who|when)\b", t):
        return None
    in_excel = excel_open if excel_open is not None else bool(re.search(r"\bexcel\s*$", front, re.I))
    whole = _windows(t)
    if whole:
        return whole
    one = _files(t, raw, [])              # "salt and pepper": try it unsplit first
    if one and len(one) == 1 and not CUT.search(t):
        return one
    steps, made = [], []
    for part in [p.strip(" ,") for p in CUT.split(t) if p and p.strip(" ,")]:
        part = re.sub(r"^(?:then|and|also|now|next|finally)\s+", "", part)
        got = None
        if in_excel or re.search(r"\b(?:excel|spreadsheet|workbook)\b", part):
            got = _excel(part, raw)
            if got:
                in_excel = True
        if not got and part.startswith("save "):
            got = _files(part, raw, made)
        if not got and in_excel:
            m = re.fullmatch(r"save(?: (?:it|this|that|the (?:file|sheet|workbook)))?(?: (?:as|called|named|and (?:call|name) it) (?P<n>.+?))?" + IN, part)
            if m and (m["n"] or m["w"]):
                got = [Step("save_as", f"save as {m['n'] or 'it'}", {"name": _own(m["n"], raw) if m["n"] else "", "where": m["w"] or "desktop"})]
        if not got:
            got = _files(part, raw, made)
        if not got:
            got = _windows(part)
        if not got:
            got = _glue(part, steps, raw)
        if not got:
            return None
        for s in got:
            if s.do in ("new_folder", "new_file", "rename", "save_as") and s.a.get("name"):
                made.append(s.a["name"])
            if s.do in ("app",) and re.search("excel", s.a["name"]):
                in_excel = True
        steps += got
    if steps and steps[0].do == "save_in" and re.search(r"\b(?:chrome|edge|firefox|brave|opera)\s*$", front, re.I):
        return None                            # saving a web page is something else
    if not steps or len(steps) > 25 or len(steps) == 1 and (steps[0].do == "app" or steps[0].do == "excel_open" and not steps[0].a["new"]):
        return None                            # just "open notepad": the usual way
    for s, nxt in zip(steps, steps[1:]):
        if s.do == "excel_open" and nxt.do == "excel" and nxt.a["do"] in ("table", "write") and nxt.a.get("at") != "cell":
            s.a["new"] = True                  # "open excel and make a table": on a clean sheet, never over your work
    return steps


def _glue(part, steps, raw):
    """Small follow-ups that only make sense in a longer sentence: "close it", "save it", "put it on the right"."""
    m = re.fullmatch(r"(?:open|start|launch) (?P<a>.+)", part)
    if m:
        import fastpath
        app = fastpath.resolve_app(m["a"])
        return [Step("app", f"open {m['a']}", {"app": app, "name": m["a"]})] if app and not str(app).startswith("http") else None
    if not steps:
        return None
    if re.fullmatch(r"close (?:it|that|this|the (?:file|window|app)|excel|everything i opened)", part):
        return [Step("close_front", "close it")]
    if re.fullmatch(r"save(?: (?:it|that|this|the file))?", part):
        return [Step("save", "save it")]
    m = re.fullmatch(rf"(?:put|move|snap) (?:it|that|this|them) {SIDE}", part)
    if m:
        return [Step("window", f"to the {m['s']}", {"op": SIDES[m["s"]], "hwnd": 0})]
    m = re.fullmatch(r"(minimi[sz]e|maximi[sz]e) (?:it|that|this|the window)", part)
    if m:
        return [Step("window", f"{m[1]} it", {"op": m[1].replace("ise", "ize"), "hwnd": 0})]
    m = re.fullmatch(r"(?:write|type|put) (?P<v>.+?)(?: (?:in|inside|on) (?:it|there|the (?:file|note|page)))?", part)
    if m and steps[-1].do == "new_file" and not VAGUE.search(m["v"]) and not COMPOSEY.search(m["v"]):
        steps[-1].a["text"] = _own(m["v"], raw)
        return [Step("nothing", "")]
    return None


# ================================================================ doing

def _dest(to, src=None):
    """Where it goes, as 'Desktop/homework' for system.file."""
    if isinstance(to, Path):
        return system.short(to)
    if isinstance(to, dict) and to.get("root"):
        return to["root"]
    if isinstance(to, dict) and to.get("new"):
        return "Desktop/" + winctl.safe_name(to["new"])
    if isinstance(to, dict) and to.get("same"):
        return system.short(src.parent)
    if isinstance(to, str):
        if to in ("this", "point"):
            p, _ = system.pointed()
            if p is not None and p.is_dir() and system.mine(p):
                return system.short(p)
        p = LAST["folder"] if LAST.get("folder") is not None and LAST["folder"].exists() else LAST["path"]
        if p is None or not p.is_dir():
            raise LookupError("I'm not sure which folder you mean. Say its name.")
        return system.short(p)
    p = locate({**to, "folder": True})
    return system.short(p)


RECENT = []          # files and folders of this session, newest last: "the files we made"


def _now(path, folder=None):
    LAST.update(path=path, at=time.monotonic())
    if path is not None:
        RECENT[:] = [p for p in RECENT if p != path][-14:] + [path]
    if folder is not None:
        LAST["folder"] = folder


def _path(ref, sure=False):
    if isinstance(ref, Path):
        return ref
    return ref["path"] if isinstance(ref, dict) and ref.get("path") else locate(ref, sure)


def _saved_box():
    """An app asks "Save changes?" after we closed it."""
    return winctl._is_dialog(winctl.foreground_hwnd())


def excel_ready(new=False, wait=20.0):
    """Excel is open, in front, with a sheet that takes cells. Opens it when it isn't."""
    import fastpath
    t = time.monotonic()
    w = fastpath.match_window("excel", app_only=True)
    fresh = not w
    if not w:
        from apps import open_app
        msg = open_app("excel")
        if msg.startswith("couldn't"):
            return False, "I can't find Excel on this PC"
        while time.monotonic() - t < wait and not w:
            time.sleep(0.15)
            w = fastpath.match_window("excel", app_only=True)
        if not w:
            return False, "Excel didn't open in time"
    if winctl.foreground_hwnd() != w[0]:
        winctl.focus_window(w[0])
    if new or fresh:
        while True:
            got = system.office("Excel", "new")
            if got.get("ok") or time.monotonic() - t > wait or winctl.blocking(w[0]) or not fresh and time.monotonic() - t > 1.5 or time.monotonic() - t > 3 and winctl.save_boxes():
                break                                       # a message box in Excel: it does nothing until that is answered
            time.sleep(0.3)
        if not got.get("ok"):
            ok, msg = system.excel("new")
            return ok, msg
        w = fastpath.match_window(str(got.get("book", "excel"))) or w
        winctl.focus_window(w[0])
    return True, "Excel is ready"


def _do(s):  # noqa: C901
    a = s.a
    if s.do == "undo":
        return True, system.undo()
    if s.do in ("nothing", "say"):
        return True, s.say if s.do == "say" else ""
    if s.do == "new_folder":
        base = system.short(_path(a["inside"])) if a.get("inside") else a.get("where") or "Desktop"
        ok, msg = system.file("new_folder", f"{base}/{winctl.safe_name(a['name'])}")
        p = system.resolve(f"{base}/{winctl.safe_name(a['name'])}")
        _now(p, p)
        return ok, msg
    if s.do == "new_file":
        base = system.short(_path(a["inside"])) if a.get("inside") else a.get("where") or "Desktop"
        ok, msg = system.file("new", f"{base}/{winctl.safe_name(a['name'])}", text=a.get("text", ""))
        _now(system.resolve(msg[5:]) if ok else None)
        return ok, msg
    if s.do == "rename":
        p = _path(a["ref"])
        print(f"    (that's {system.short(p)})")
        ok, msg = system.file("rename", system.short(p), a["name"])
        if ok:
            q = next((k for k in p.parent.iterdir() if msg.endswith(f"to {k.name}")), None)
            _now(q, q if q and q.is_dir() else None)
        return ok, msg
    if s.do == "delete":
        p = _path(a["ref"], sure=True)
        ok, msg = system.file("delete", system.short(p))
        if ok:
            LAST["path"] = None
        return ok, msg
    if s.do in ("move", "copy"):
        p = _path(a["ref"])
        to = _dest(a["to"], p)
        ok, msg = system.file(s.do, system.short(p), to)
        if ok:
            d = system.resolve(to)
            kids = [k for k in d.iterdir() if k.stem.startswith(p.stem)]
            LAST["folder"] = d
            _now(max(kids, key=lambda k: k.stat().st_ctime) if kids else d)
        return ok, msg
    if s.do in ("delete_all", "move_all"):
        got = _matching(a)
        if not got:
            return False, f"there are no {a['kind']}s like that in {a['where']}"
        if len(got) > 5 and not a.get("sure"):
            raise Which(got)
        done = []
        to = _dest(a["to"], got[0]) if s.do == "move_all" else ""
        target = system.resolve(to) if to else None
        for p in got:
            if p == target:
                continue
            ok, msg = system.file(a["verb"] if s.do == "move_all" else "delete", system.short(p), to)
            if not ok:
                return False, f"{len(done)} done, then: {msg}"
            done.append(p.name)
        return True, f"{'moved' if s.do == 'move_all' else 'put'} {len(done)} {'to ' + to if to else 'in the Recycle Bin'}"
    if s.do in ("open", "open_latest", "open_root"):
        if s.do == "open_root":
            p = system.roots()[a["root"]]
        elif s.do == "open_latest":
            exts = KINDS.get(a["kind"], ())
            kids = [k for k in system.roots()[a["where"]].iterdir() if k.is_file() and k.name.lower() != "desktop.ini" and (not exts or k.suffix.lower() in exts) and k.suffix.lower() not in (".tmp", ".crdownload")]
            if not kids:
                return False, f"there's nothing like that in {a['where']}"
            p = max(kids, key=lambda k: k.stat().st_mtime)
        else:
            p = _path(a["ref"])
        before = winctl.foreground_title()
        ok, msg = system.file("open", system.short(p))
        if ok:
            _now(p, p if p.is_dir() else None)
            winctl.wait_for_foreground_change(before, 5.0)
        return ok, msg
    if s.do == "open_with":
        p = _path(a["ref"])
        ok, msg = system.open_with(p, a["app"])
        _now(p)
        return ok, msg
    if s.do == "files_beside":
        import fastpath
        hs = [w[0] for n in a["names"] if (w := fastpath.match_window(n))]
        if len(hs) < 2:
            return False, "they're open, but I can't find both windows"
        if hs[0] == hs[1]:
            return True, "they opened as two tabs of the same window"
        return winctl.fit(hs[0], "left") and winctl.fit(hs[1], "right"), "side by side"
    if s.do == "find":
        p = _path(a["ref"])
        _now(p, p if p.is_dir() else None)
        return system.reveal(p)
    if s.do == "save_in":
        to = a["to"]
        where = f"{to['where']}/{winctl.safe_name(to['new'])}" if isinstance(to, dict) and to.get("new") else _dest(to)
        msg = winctl.save_as(a["name"], where)
        if winctl.SAVED["path"]:
            _now(winctl.SAVED["path"])
        return msg.startswith("saved"), msg
    if s.do == "close_file":
        p = _path(a["ref"])
        import fastpath
        w = fastpath.match_window(p.stem)
        if not w:
            return False, f"{p.name} isn't open"
        return _close(w)
    if s.do == "close_front":
        return _close((winctl.foreground_hwnd(), winctl.foreground_title()))
    if s.do == "list":
        w = a.get("root") or system.short(_path(a["ref"]))
        return system.file("list", w)
    if s.do == "app":
        from apps import open_app
        import fastpath
        w = fastpath.open_window(a["name"])
        if w:
            return winctl.focus_window(w[0]) is not False, f"switched to {a['name']}"
        before = winctl.foreground_title()
        msg = open_app(a["app"])
        if msg.startswith("couldn't"):
            return False, msg
        winctl.wait_for_foreground_change(before, 8.0)
        return True, f"opened {a['name']}"
    # ----- windows
    if s.do == "tool":
        ok, msg = a["fn"]()
        return ok, msg[:1].upper() + msg[1:]
    if s.do == "icons":
        import desk
        ok, msg = desk.arrange(a["groups"])
        return ok, msg[:1].upper() + msg[1:]
    if s.do == "window":
        h = a.get("hwnd") or winctl.foreground_hwnd()
        if a["op"] == "close":
            return _close((h, next((t for w, t in winctl.list_windows() if w == h), "the window")))
        winctl.window_op(a["op"], h)
        return True, s.say
    if s.do == "layout":
        hs = [w["hwnd"] if w.get("hwnd") else _open_and_wait(w["app"], w["name"]) for w in a["windows"]]
        if not all(hs):
            return False, "one of them didn't open"
        if not hs:
            opened = [h for h, t in winctl.list_windows() if not winctl.minimized(h)]
            hs = opened[:4] if a.get("all") else opened[:2]
            if len(hs) < 2:
                return False, "there's only one window open"
        areas = a["areas"] or {2: ["left", "right"], 3: ["left", "top right", "bottom right"], 4: ["top left", "top right", "bottom left", "bottom right"]}[len(hs)]
        LAST["windows"] = list(zip(hs, areas))
        bad = [h for h, r in zip(hs, areas) if not winctl.fit(h, r)]
        return not bad, "side by side" if not a["areas"] else s.say if not bad else "one window didn't want to move"
    if s.do == "swap":
        now = [w for w in LAST["windows"] if any(w[0] == h for h, _ in winctl.list_windows())]
        if len(now) != 2:
            top = [h for h, t in winctl.list_windows() if not winctl.minimized(h)][:2]
            if len(top) < 2:
                return False, "there's only one window open"
            xs = [winctl.window_rect(h) or (0, 0, 0, 0) for h in top]
            now = [(top[0], "left" if xs[0][0] <= xs[1][0] else "right"), (top[1], "right" if xs[0][0] <= xs[1][0] else "left")]
        LAST["windows"] = [(now[0][0], now[1][1]), (now[1][0], now[0][1])]
        return all(winctl.fit(h, r) for h, r in LAST["windows"]), "swapped them"
    if s.do == "others":
        front = [] if a["keep"] or a.get("none") else [winctl.foreground_hwnd()]
        rest = [(h, t) for h, t in winctl.list_windows() if h not in a["keep"] + front and not re.search(r"powershell|command prompt|terminal|featherfall", t, re.I)]
        for h, t in rest:
            winctl.window_op(a["op"], h)
        return True, f"{'closed' if a['op'] == 'close' else 'minimized'} {len(rest)} window{'s' if len(rest) != 1 else ''}" + (" (one may ask you to save)" if a["op"] == "close" and rest else "")
    if s.do == "desktop":
        winctl.press(winctl.SHORTCUTS["show desktop"])
        winctl.SHOWN["desktop"] = time.monotonic()
        return True, "minimized everything"
    if s.do == "previous":
        ws = [h for h, t in winctl.list_windows() if not winctl.minimized(h)]
        now = winctl.foreground_hwnd()
        nxt = next((h for h in ws if h != now), None)
        if not nxt:
            return False, "there's no other window open"
        return winctl.focus_window(nxt) is not False, "switched back"
    if s.do == "which_open":
        ts = [re.split(r"\s[-–—]\s", t)[-1][:30] for _, t in winctl.list_windows()]
        return True, f"you have {len(ts)} open: " + ", ".join(dict.fromkeys(ts)) if ts else "nothing is open"
    # ----- Excel and saving
    if s.do == "excel_open":
        return excel_ready(a.get("new"))
    if s.do == "excel":
        k = dict(a)
        do, at = k.pop("do"), k.pop("at", None)
        import fastpath
        if not fastpath.match_window("excel", app_only=True) or not re.search(r"\bexcel\s*$", winctl.foreground_title(), re.I):
            ok, msg = excel_ready()
            if not ok:
                return ok, msg
        for n, v in (("at", at), ("by", k.get("by"))):
            if str(v or "").startswith("head:"):
                want, hs = v[5:].rstrip("s"), system.headers()
                c = next((c for h, c in hs.items() if h.rstrip("s") == want), None) or next((c for h, c in hs.items() if want in h), None)
                if not c:
                    return False, f"I don't see a column called {v[5:]}" + (f". There's {', '.join(hs)}" if hs else "")
                if n == "at":
                    at = f"{c}:{c}"
                else:
                    k.update(by=c, header=1)
        return system.excel(do, at, k.pop("rows", None), k.pop("to", None), **k)
    if s.do == "save_as":
        msg = winctl.save_as(a["name"], {"document": "documents", "download": "downloads", "picture": "pictures", "photos": "pictures"}.get(a["where"], a["where"]))
        ok = msg.startswith("saved")
        if ok and winctl.SAVED["path"]:
            _now(winctl.SAVED["path"])
        return ok, msg
    if s.do == "save":
        winctl.press(winctl.SHORTCUTS["save"])
        return True, "saved it"
    return False, f"unknown step {s.do}"


def _open_and_wait(app, name, wait=12.0):
    import fastpath
    from apps import open_app
    old = {h for h, _ in winctl.list_windows()}
    if open_app(app).startswith("couldn't"):
        return 0
    end = time.monotonic() + wait
    while time.monotonic() < end:
        new = [h for h, _ in winctl.list_windows() if h not in old]
        w = _win(name)
        if w or new:
            time.sleep(0.25)
            return (w or (new[0],))[0]
        time.sleep(0.1)
    return 0


def _close(w):
    winctl.window_op("close", w[0])
    end = time.monotonic() + 2.0
    while time.monotonic() < end:
        if not any(h == w[0] for h, _ in winctl.list_windows()):
            return True, f"closed {w[1][:40]}"
        if _saved_box():
            break
        time.sleep(0.05)
    return True, f"{w[1][:30]} is asking if you want to save: say save, or don't save"


def run(steps, tell=None):
    """Every step, in order. Stops at the first one that didn't work and says so honestly."""
    said = []
    ASK["options"] = []
    _SEEN.clear()
    for i, s in enumerate(steps):
        if tell and s.say:
            tell(s.say[:1].upper() + s.say[1:])
        try:
            ok, msg = _do(s)
        except Which as w:
            opts = w.args[0]
            ASK.update(options=opts, step=s, rest=steps[i + 1:], at=time.monotonic())
            done = ". ".join(said) + ". " if said else ""
            if s.do in ("delete_all", "move_all"):
                return True, f"{done}That's {len(opts)} {s.a['kind']}s: {', '.join(p.name for p in opts[:3])}… Should I? Say yes or no."
            if len(opts) == 1:
                return True, f"{done}I found {system.short(opts[0])}. That one? Say yes or no."
            return True, f"{done}There are {len(opts)}: " + ", ".join(f"{n}. {system.short(p)}" for n, p in enumerate(opts, 1)) + ". Which one?"
        except LookupError as e:
            ok, msg = False, str(e)
        except PermissionError:
            ok, msg = False, "Windows won't allow that while it's open. Close it first"
        except Exception as e:
            ok, msg = False, f"{s.say} didn't work: {str(e)[:80]}"
        if msg:
            said.append(msg)
        if not ok:
            break
    else:
        return True, ". ".join(m[:1].upper() + m[1:] for m in said) or "Done"
    return False, ". ".join(m[:1].upper() + m[1:] for m in said)
