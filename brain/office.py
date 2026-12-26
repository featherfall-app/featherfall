"""Word and PowerPoint through their own doors: exact, no clicking, one undo step per action.
Text is always ADDED or named exactly; nothing you wrote is ever replaced unless you ask for that."""
import re
import time

import system
import winctl
from tools import _need, _num, tool

KIND = {"title", "subtitle", "h1", "h2", "h3", "text", "bullet", "number", "quote"}
SAY = {"heading": "h1", "heading 1": "h1", "heading 2": "h2", "heading 3": "h3", "paragraph": "text", "p": "text", "list": "bullet", "bullets": "bullet", "numbered": "number", "body": "text"}


def _ask(do, **k):
    try:
        h = system._inner_window({"w": "Word", "p": "PowerPoint", "x": "Excel"}[do[0]])
    except Exception:
        h = 0
    got = system.HELPER2.ask({"do": do, "hwnd": h, **{a: b for a, b in k.items() if b is not None}}, 25)
    return got, "" if got.get("ok") else str(got.get("why") or "it didn't answer")[:140]


def ready(app):
    """The program is open and answers. Opens it when needed. ("" = fine, else what's wrong)"""
    from apps import open_app
    do = "w_count" if app == "word" else "p_read"
    got, why = _ask(do)
    if not why:
        return ""
    if "not open" not in why:
        return why
    said = open_app(app, True)
    if said.startswith("couldn't"):
        return said
    end = time.monotonic() + 15
    while time.monotonic() < end:
        time.sleep(.4)
        got, why = _ask(do)
        if not why:
            return ""
    return f"{app.capitalize()} didn't answer: {why}"


def _front(app):
    import fastpath
    w = fastpath.match_window(app, app_only=True)
    if w:
        winctl.focus_window(w[0])


def _hidden():
    import agent
    return bool(agent.PRIVATE.search(winctl.foreground_title()))


def _undo_word(what):
    system._undoable(what, lambda: _ask("w_undo", n=1))


def _undo_slides(what):
    system._undoable(what, lambda: _ask("p_undo"))


def blocks_of(blocks, text=""):
    """[["h1","Goals"],["bullet","…"]] or plain text with # headings and - bullets -> clean blocks."""
    out = []
    if isinstance(blocks, str):
        text, blocks = blocks, None
    for b in blocks or []:
        k, t = (b[0], b[1]) if isinstance(b, list) and len(b) >= 2 else (b.get("k") or b.get("kind") or b.get("type") or "text", b.get("t") or b.get("text") or "") if isinstance(b, dict) else ("text", b)
        k = SAY.get(str(k).lower(), str(k).lower())
        for one in t if isinstance(t, list) else [t]:
            out += [{"k": k if k in KIND else "text", "t": x.strip()} for x in str(one).split("\n") if x.strip()]
    for line in str(text or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        for pat, k in ((r"### ?(.+)", "h3"), (r"## ?(.+)", "h2"), (r"# ?(.+)", "h1"), (r"[-*•] +(.+)", "bullet"), (r"\d{1,2}[.)] +(.+)", "number")):
            if m := re.fullmatch(pat, line):
                out.append({"k": k, "t": m[1].replace("**", "")})
                break
        else:
            out.append({"k": "text", "t": line.replace("**", "")})
    return out[:400]


# ---------- Word ----------
@tool("word_write", "writes text into Word with headings, bullets and numbers, at the end of the document", "document essay letter report plan notes paragraph write in word",
      '"new":true,"blocks":[["title","…"],["h1","…"],["text","…"],["bullet","…"],["number","…"]]   only "new":true = a new empty document', group="word")
def word_write(blocks=None, text="", new=False, **_):
    todo = blocks_of(blocks, text)
    if not todo and not new:
        return False, "there's nothing to write"
    if why := ready("word"):
        return False, why
    count, _w = _ask("w_count")
    if new and count.get("words"):               # an open empty document is as good as a new one
        _got, why = _ask("w_new")
        if why:
            return False, why
    if not todo:
        _front("word")
        return True, "a new empty document is open in Word"
    got, why = _ask("w_write", blocks=todo)
    if why:
        return False, why
    _undo_word("what I wrote in Word")
    _front("word")
    ok = int(got.get("grew") or 0) >= sum(len(b["t"]) for b in todo) * .9
    return ok, f"wrote {sum(len(b['t'].split()) for b in todo)} words in {got.get('name', 'Word')}" if ok else "Word took only a part of the text"


@tool("word_replace", "replaces a word or phrase everywhere in the Word document", "change find swap correct spelling name", '"find":"colour","with":"color"', group="word")
def word_replace(find="", with_="", **k):
    a, b = str(find)[:250], str(k.get("with", with_))[:250]
    if not a:
        return False, "replace what?"
    got, why = _ask("w_replace", find=a.replace("^", "^^"), **{"with": b.replace("^", "^^")})
    if why:
        return False, why
    _undo_word(f"replacing {a}")
    return True, f"replaced {got.get('n')} times"


@tool("word_format", "changes how text in the Word document looks: bold, size, font, color, alignment, line spacing, highlight, heading style",
      "bigger smaller center justify underline italic double spaced font text style", '"at":"headings","bold":true,"size":14,"color":"#1f4e79","align":"center","spacing":2', group="word")
def word_format(at="selection", **k):
    how = {n: bool(k[n]) for n in ("bold", "italic", "underline", "highlight") if n in k}
    if k.get("size"):
        how["size"] = _num(k["size"], 6, 96)
    if k.get("spacing"):
        how["spacing"] = max(1.0, min(3.0, float(k["spacing"])))
    if _hex(k.get("color")):
        how["color"] = _hex(k["color"])
    if re.fullmatch(r"[A-Za-z][\w \-]{1,40}", str(k.get("font") or "")):
        how["font"] = k["font"]
    if k.get("align") in ("left", "center", "right", "justify"):
        how["align"] = k["align"]
    if (s := SAY.get(str(k.get("style")).lower(), str(k.get("style")).lower())) in KIND:
        how["style"] = s
    if not how:
        return False, "say what should change: bold, size, color, font, align, spacing"
    got, why = _ask("w_format", at=_at(at), **how)
    if why:
        return False, why
    _undo_word("the new look in Word")
    return True, f"changed {', '.join(how)} in {at if at not in ('', 'all') else 'the whole document'}"


@tool("word_table", "adds a table with headings to the Word document", "grid rows columns", '"rows":[["Day","Task"],["Monday","Read"]]', group="word")
def word_table(rows=None, **_):
    rows = [r if isinstance(r, list) else [r] for r in rows or []][:200]
    if not rows:
        return False, "the table needs rows"
    w = max(len(r) for r in rows)
    if why := ready("word"):
        return False, why
    _got, why = _ask("w_table", rows=[{"c": [str(c) for c in r] + [""] * (w - len(r))} for r in rows])
    if why:
        return False, why
    _undo_word("the table")
    _front("word")
    return True, f"added a table with {len(rows)} rows"


@tool("word_picture", "puts a picture file into the Word document", "image photo insert", '"path":"Desktop/cat.jpg"', group="word")
def word_picture(path="", **_):
    p = _need(path)
    if why := ready("word") or _ask("w_picture", path=str(p))[1]:
        return False, why
    _undo_word("the picture")
    return True, f"put {p.name} into the document"


@tool("word_page", "page setup in Word: page numbers, header text, landscape, margins in cm, columns, a new page, a table of contents",
      "layout portrait sideways footer break contents number pages", '"numbers":true,"header":"","landscape":false,"margins":2.5,"columns":2,"newpage":true,"contents":true', group="word")
def word_page(**k):
    how = {n: True for n in ("numbers", "newpage", "contents") if k.get(n)}
    if "landscape" in k:
        how["landscape"] = bool(k["landscape"])
    if k.get("header"):
        how["header"] = str(k["header"])[:200]
    if k.get("margins"):
        how["margins"] = max(.5, min(8.0, float(k["margins"])))
    if k.get("columns"):
        how["columns"] = _num(k["columns"], 1, 4)
    if not how:
        return False, "say what: page numbers, header, landscape, margins, columns, new page or contents"
    _got, why = _ask("w_page", **how)
    if why:
        return False, why
    _undo_word("the page setup")
    return True, "done in Word: " + ", ".join(how)


@tool("word_read", "reads the open Word document", "what does it say text summary check content", group="word")
def word_read(**_):
    if _hidden():
        return False, "that document looks private, so I don't read it"
    got, why = _ask("w_read")
    return (False, why) if why else (True, "\n".join(str(r) for r in system._list(got.get("rows"))) or "the document is empty")


@tool("word_check", "counts words and pages in Word and finds spelling mistakes", "how many words long typos misspelled proofread", group="word")
def word_check(**_):
    got, why = _ask("w_count")
    if why:
        return False, why
    sp, _w = _ask("w_spell")
    bad = [str(x) for x in system._list(sp.get("words"))]
    return True, f"{got.get('words')} words on {got.get('pages')} pages" + (f", {sp.get('count')} spelling mistakes: {', '.join(bad[:8])}" if bad else ", no spelling mistakes")


@tool("save_pdf", "saves the open Word document, Excel sheet or slides as a PDF", "export convert to pdf print send", '"app":"word","as":"essay","where":"Desktop"', group="word")
def save_pdf(app="", name="", where="Desktop", **_):
    app = str(app).lower() or next((a for a in ("word", "excel", "powerpoint") if re.search(rf"\b{a}\W*$", winctl.foreground_title(), re.I)), "")
    if app not in ("word", "excel", "powerpoint"):
        return False, "open the document, sheet or slides first"
    folder = _need(where or "Desktop", "folder")
    base = winctl.safe_name(re.sub(r"\.pdf$", "", str(name) or re.split(r" [-–—] ", winctl.foreground_title())[0], flags=re.I), "document")
    p = system._free(folder / f"{base}.pdf")
    _got, why = _ask({"word": "w_pdf", "excel": "x_pdf", "powerpoint": "p_pdf"}[app], path=str(p))
    if why or not p.exists():
        return False, why or "no PDF was made"
    from tools import _made
    _made(p, f"saving {p.name}")
    return True, f"saved {p.name} in {system.short(p.parent)}"


# ---------- PowerPoint ----------
def slides_of(slides):
    out = []
    for s in slides or []:
        if isinstance(s, list):
            s = {"title": s[0] if s else "", "points": s[1] if len(s) > 1 and isinstance(s[1], list) else s[1:]}
        if isinstance(s, str):
            s = {"title": s}
        if isinstance(s, dict):
            pts = s.get("points") or s.get("text") or []
            out.append({"title": str(s.get("title") or "")[:200], "points": [str(p)[:400] for p in (pts if isinstance(pts, list) else str(pts).split("\n")) if str(p).strip()][:12], "notes": str(s.get("notes") or "")[:3000] or None})
    return out[:40]


@tool("slides_add", "makes PowerPoint slides with titles, points and speaker notes; the first slide of a new deck is the title page", "presentation deck powerpoint create talk pitch",
      '"new":true,"slides":[{"title":"…","points":["…","…"],"notes":""}]', group="powerpoint")
def slides_add(slides=None, new=False, **_):
    todo = slides_of(slides)
    if not todo:
        return False, "there are no slides to add"
    if why := ready("powerpoint"):
        return False, why
    now, _w = _ask("p_read")
    if new and any(str(r).partition("|")[2].strip() for r in system._list(now.get("rows"))) and (why := _ask("p_new")[1]):
        return False, why
    got, why = _ask("p_add", slides=todo)
    if why:
        return False, why
    _undo_slides("the new slides")
    _front("powerpoint")
    return got.get("added") == len(todo), f"added {got.get('added')} slides, now {got.get('count')}"


@tool("slide_change", "changes the title, points or notes of one slide; n 0 = the slide you see, 1 = the first, -1 = the last", "edit rewrite text of slide", '"n":2,"title":"…","points":["…"],"notes":""', group="powerpoint")
def slide_change(n=0, **k):
    one = slides_of([{**k}])[0]
    how = {a: b for a, b in (("title", one["title"] or None), ("points", one["points"] or None), ("notes", one["notes"])) if b}
    if not how:
        return False, "say what the slide should say"
    got, why = _ask("p_set", n=int(n), **how)
    if why:
        return False, why
    _undo_slides("the slide text")
    return True, f"changed {', '.join(how)} of slide {got.get('n')}"


PLACES = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split())} | {w: i + 1 for i, w in enumerate("one two three four five six seven eight nine ten".split())}


def _at(at):
    """Where in the document, also in other words: "whole document" -> all, "big titles" -> headings."""
    t = re.sub(r"[_\W]+", " ", str(at)).strip().lower()
    if re.fullmatch(r"(?:the |my |this )?(?:(?:whole|entire|full|complete) (?:document|text|thing|page|file|essay)|everything|document|all(?: of)?(?: the)?(?: text| document| paragraphs| lines)?)", t):
        return "all"
    if re.fullmatch(r"(?:the |my |all |every )*(?:big |main )?(?:headings?|titles?|headlines?)", t):
        return "headings"
    if re.fullmatch(r"(?:the |my |all )*(?:body|normal|paragraph)(?: text)?|(?:the |all )*paragraphs", t):
        return "body"
    if re.fullmatch(r"(?:the )?(?:selected|marked)(?: text| part| words)?|(?:the )?selection", t):
        return "selection"
    return str(at)[:200]


def _hex(c):
    """"blue", "#1f4e79" -> "#0000ff", "#1f4e79". "" when it's no color."""
    from PIL import ImageColor
    try:
        return "#%02x%02x%02x" % ImageColor.getrgb(str(c or "").strip().lower().replace(" ", ""))[:3]
    except ValueError:
        return ""


def place(said):
    """"the second slide", "slide 3", "the last one" -> 2, 3, -1. None when no place or more than one was said."""
    t, hits = said.lower(), []
    for m in re.finditer(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|final)(?:'s)? (?:slide|page|one)\b|\b(?:slide|page) (?:number )?(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\b", t):
        w = m[1] or m[2]
        hits.append(-1 if w in ("last", "final") else int(w) if w.isdigit() else PLACES[w])
    return hits[0] if len(set(hits)) == 1 else None


@tool("slide_do", "deletes, copies, moves or shows one slide; n 0 = the slide you see, 1 = the first, -1 = the last", "remove duplicate reorder go to jump slide", '"do":"delete|copy|move|goto","n":3,"to":1', group="powerpoint")
def slide_do(n=0, to=1, **k):
    do = {"delete": "p_delete", "remove": "p_delete", "copy": "p_copy", "duplicate": "p_copy", "move": "p_move", "goto": "p_goto", "show": "p_goto"}.get(str(k.get("do") or "").lower())
    if not do:
        return False, "say delete, copy, move or goto"
    got, why = _ask(do, n=int(n), to=int(to))
    if why:
        return False, why
    if do != "p_goto":
        _undo_slides("the change to the slides")
    named = f" ({str(got['title'])[:50]})" if str(got.get("title") or "").strip() else ""
    return True, {"p_delete": f"deleted slide {got.get('n')}{named}", "p_copy": f"copied slide {got.get('n')}", "p_move": f"moved slide {got.get('n')} to place {to}", "p_goto": f"slide {got.get('n')}"}[do]


@tool("slides_look", "changes how all slides look: theme, background color, text color, font, soft fades", "design style template beautiful pretty colors transition animation",
      '"theme":"Ion","background":"#ffffff","color":"#222222","font":"Calibri","fade":true', group="powerpoint")
def slides_look(**k):
    how = {n: _hex(k[n]) for n in ("background", "color") if _hex(k.get(n))}
    for n in ("theme", "font"):
        if re.fullmatch(r"[A-Za-z][\w \-]{1,40}", str(k.get(n) or "")):
            how[n] = k[n]
    if "fade" in k:
        how["fade"] = bool(k["fade"])
    if not how:
        return False, "say what: theme, background, color, font or fades"
    got, why = _ask("p_look", n=1, **how)
    if why:
        return False, why
    _undo_slides("the look of the slides")
    return True, "changed the " + ", ".join(how) + (f" ({got['theme']})" if got.get("theme") else "")


@tool("slide_picture", "puts a picture file on a slide; n 0 = the slide you see", "image photo insert", '"n":0,"path":"Desktop/cat.jpg"', group="powerpoint")
def slide_picture(path="", n=0, **_):
    p = _need(path)
    got, why = _ask("p_picture", n=int(n), path=str(p))
    if why:
        return False, why
    _undo_slides("the picture")
    return True, f"put {p.name} on slide {got.get('n')}"


@tool("slides_read", "reads the text of all slides", "what does the presentation say summary check", group="powerpoint")
def slides_read(**_):
    if _hidden():
        return False, "that looks private, so I don't read it"
    got, why = _ask("p_read")
    return (False, why) if why else (True, "\n".join(str(r) for r in system._list(got.get("rows"))) or "there are no slides")


@tool("slide_show", "starts the slide show, goes to the next or previous slide, or ends it", "present presentation full screen next slide back stop", '"way":"start|next|back|end"', group="powerpoint")
def slide_show(way="start", **_):
    w = str(way).lower()
    _got, why = _ask("p_show") if w == "start" else _ask("p_step", way=w)
    return not why, why or {"start": "the show is on", "end": "the show is over", "back": "one slide back"}.get(w, "next slide")
