"""The local brain: understands everyday commands and does them in milliseconds, with no AI call.

  plan(text, ui)  -> what to do (pure Python, microseconds), or None = "too complex, ask the cloud AI"
  run(plan, ...)  -> does it with Windows' own tools, then RE-CHECKS that something actually changed.
                     If a layer fails, the next one takes over:
                     UI Automation press -> real mouse click -> cloud AI.

Safety: your spoken command is permission for that exact step. Only buttons that cost money or wipe data for good
get one spoken question (consent.py), and it never types into password boxes.
"""
import asyncio
import difflib
import re
import time
from dataclasses import dataclass, field

from apps import _sound, fix_app_name, installed_apps, BUILTIN, open_app, open_url, web_search, as_website, MISHEARD
from predictor import clean
import consent
import library
import winctl

RISKY = ("send", "delete", "remove", "buy", "pay", "purchase", "checkout", "check out", "order", "submit",
         "post", "publish", "confirm", "transfer", "uninstall", "format", "sign out", "log out", "logout",
         "empty", "discard", "don't save", "reply all", "share", "erase", "reset", "install")
FILLER = {"the", "a", "an", "on", "this", "that", "please", "button", "tab", "link", "icon", "menu",
          "option", "item", "box", "field", "for", "me", "now", "it", "to"}
KIND_WORDS = {"button": "button", "tab": "tab", "link": "link", "menu": "menuitem", "box": "textbox",
              "field": "textbox", "checkbox": "checkbox"}
LAST_SCROLL = {"dir": "down", "at": 0.0}
MATCH_MIN = 0.78
MATCH_MARGIN = 0.06


@dataclass
class Plan:
    kind: str                 # sum | play | unfull | undo_window | keys | scroll | window | open | focus | click | type | point
    say: str                  # what we tell the user
    keys: list = field(default_factory=list)
    app: str = ""
    text: str = ""
    el: object = None
    hwnd: int = 0
    risky: bool = False
    score: float = 1.0
    by: object = None         # the tiny brain's thought, when it was the one who understood
    job: list = None          # steps for jobs.py: files, Excel and windows


# ---------- understanding ----------

SCREEN = r"(?:(?:this|the|my|that|current|whole|entire|full|it|just|chrome|browser|google) )*(?:screen|window|app|page|program|one|thing|it|this|that)"
SIDE = (r"(?:on |to |in |at |onto )?(?:the )?(?P<side>(?:top|bottom|upper|lower) (?:left|right)|left|right|top|bottom|cent(?:er|re)|middle)"
        r"(?: hand)?(?: side| half| corner| part)?(?: (?:of|on) (?:the |my )?(?:screen|desktop|monitor|display|laptop))?")
VIDEO = re.compile(r"\b\d+ (?:second|minute|hour)s?\b", re.I)
NTH = {"first": 0, "top": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "next": 0, "1st": 0, "2nd": 1, "3rd": 2, "4th": 3, "5th": 4,
       "sixth": 5, "6th": 5, "seventh": 6, "7th": 6, "eighth": 7, "8th": 7, "ninth": 8, "9th": 8, "tenth": 9, "10th": 9}
RESULTS = {"url": "", "at": 0.0}                 # the last YouTube results page we opened, to go back to it
BROWSERS = re.compile(r"\b(?:google chrome|chrome|microsoft edge|edge|firefox|brave|opera)\s*$", re.I)
TEXT_APPS = re.compile(r"\b(?:notepad|word|excel|wordpad)\s*$", re.I)


def window_command(t: str, front: str = ""):  # noqa: C901
    """Everything you'd say about windows, tabs and full screen, in many wordings. Instant."""
    t = re.sub(r"\b(?:as well|too|again|also|for me|all the way|completely|real quick|right now|now)\b", " ", t)
    t = " ".join(t.split())
    low = {"minimise": "minimize", "maximise": "maximize", "upper left": "top left", "upper right": "top right",
           "lower left": "bottom left", "lower right": "bottom right", "middle": "center", "centre": "center"}
    if re.fullmatch(r"(?:exit|leave|close|get out of|turn off|stop|quit)(?: from)? (?:the |this )?(?:full ?screen)(?: mode)?", t):
        return Plan("unfull", "leave full screen")
    if re.fullmatch(r"(?:undo|reverse|revert|take back|put back|bring back|go back on)(?: (?:the|that|this|it|what|last|my|your|changes?|change|move|window|screen|you|did|just|made|to how it was|back))*", t) and winctl.can_undo(25 if " " not in t else 180):
        return Plan("undo_window", "put the window back")
    m = re.fullmatch(rf"(minimi[sz]e|maximi[sz]e|restore|shrink|shorten|close|enlarge)(?: {SCREEN})?", t)
    if m and (m[1] != "close" or re.search(r"window|app|program", t)):
        op = {"shrink": "restore", "shorten": "restore", "enlarge": "maximize"}.get(m[1], low.get(m[1], m[1]))
        return Plan("window", f"{op} window", text=op)
    if re.fullmatch(r"(?:just )?(?:minimize|minimise)(?: (?:the|this|that|my|whole))*(?: (?:chrome|browser|edge))?(?: tab)?", t):
        return Plan("window", "minimize window", text="minimize")       # a tab can't be minimized: its window can
    m = re.fullmatch(rf"make {SCREEN} (big|bigger|larger|full|full ?screen|small|smaller|shorter)", t)
    if m:
        op = "restore" if m[1].startswith(("sm", "sh")) else "maximize"
        return Plan("window", f"{op} window", text=op)
    m = re.fullmatch(r"(?:now )?(?:on|to) the (left|right)(?: hand)?(?: side)?", t)
    if m:
        return Plan("window", f"window to the {m[1]}", text=m[1])
    m = re.fullmatch(rf"(?:put|move|snap|place|drag|shift|send|bring|keep)(?: (?P<who>.+?))?(?: window| screen| tab| app)? {SIDE}", t)
    if m:
        side, who = low.get(m["side"], m["side"]), re.sub(r"^(?:the|my|this|that)\s+", "", m["who"] or "it")
        who = re.sub(r"^(?:the|my|this|that|whole|entire)\s+|\s+(?:window|screen|tab|app)$", "", who)
        if who in ("it", "this", "that", "window", "screen", "app", "whole", "entire", "one", "page", "the"):
            return Plan("window", f"window to the {side}", text=side)
        win = match_window(MISHEARD.get(who, who))
        return Plan("window", f"{win[1][:40]} to the {side}", text=side, hwnd=win[0]) if win else None
    m = re.fullmatch(r"(?:close|exit|quit)(?: (?:the|this|that|my|whole|entire|current))*(?: (chrome|browser|google chrome|edge|firefox))?(?: (?:whole|entire))? tab", t)
    if m:
        win = None if winctl.BROWSER.search(front) else match_window(m[1] if m[1] and m[1] != "browser" else "chrome")
        return Plan("keys", "close the tab", keys=["ctrl", "w"], hwnd=win[0] if win else 0)
    return None


def sum_command(t: str, front: str = ""):
    """'open calculator and do 300 plus 5', or just '300 plus 5' while the calculator is open."""
    calc = re.search(r"\bcalculator\b", t) or re.search(r"\bcalculator\b", front, re.I)
    if not calc and not re.match(r"(?:what(?:'s| is)|how much is|calculate|work out)\b", t):
        return None
    if re.search(r"\bx\b(?! \d)", t):
        return None
    r = library.arithmetic(re.sub(r"\b(?:on|in|with) (?:the |my )?calculator\b.*$|\b(?:and )?(?:can you )?(?:type|do|press|put) (?:it|that|this)\b.*$|\bby add\b", "", t))
    return Plan("sum", f"{r[0].replace('*', '×').replace('/', '÷')} = {r[1]}", text=r[0], app="calculator" if calc else "") if r else None


def jobs_leave(text):
    import jobs
    return bool(jobs.LEAVE.search(text.lower()))


def plan(text: str, ui=None, drawing=False) -> Plan | None:
    """What to do on this PC, or None = the next brain decides. Two small minds vote: the tiny AI model and exact grammar.
    The model understands new wordings; the grammar is precise about details. When they disagree and the model isn't
    very sure, nobody guesses: it goes up to the cloud."""
    import jobs
    front = getattr(ui, "window", "") or ""
    steps = None if drawing and not re.search(r"\b(?:files?|folders?|windows?|excel|desktop|documents|downloads|timer|alarm|remind|weather|rain|screenshot|screen shot|background|wallpaper|taskbar|task bar|paint|pointer|memory|download)\b", text, re.I) else jobs.parse(text, front)
    if steps:
        return Plan("job", ", then ".join(s.say for s in steps if s.say)[:160], job=steps)
    import dictate
    d = dictate.wants(text)
    if d:                                        # "type here": you want to dictate, those aren't the words. "write here how are you": those are
        return Plan("type", f'type "{d["text"]}"', text=d["text"]) if d.get("text") else None
    import space
    q = space.ask(text) if getattr(ui, "elements", None) else None
    if q and (el := space.pick(q, ui)):          # "the button under the search box", "the second icon from the right"
        return Plan("click", f"click {el.name[:40]}", el=el) if q["op"] == "click" else None
    if composes(text):
        return None                              # "a passage about gravity": think of one, don't type those words
    t = clean(text).strip(" .!?")
    if re.search(r"\b(?:don't|do not|dont|never)\b", t):
        el = next((e for e in getattr(ui, "elements", []) if re.fullmatch(r"(?:don.?t save|discard)", e.name.strip(), re.I)), None) if re.search(r"\bsave\b", t) else None
        if el:
            return Plan("click", "don't save", el=el)
        if re.search(r"\bsave\b|\bcancel\b", t) and re.search(r"^save( as)?$", (getattr(ui, "window", "") or "").strip(), re.I):
            return Plan("keys", "cancel saving", keys=["esc"])
        if re.search(r"\bsave\b", t) and len(t.split()) <= 6:
            return Plan("nothing", "okay, not saving")
        return None                              # "don't …" is never a reason to do that very thing
    if re.fullmatch(r"cancel(?: (?:this|that|it|the|box|window|dialog|saving))*", t):
        return Plan("keys", "cancel", keys=["esc"])
    exact = _grammar(text, ui)
    if not exact and re.match(r"(?:now |then |so |no )?(?:you (?:need|have) to )?(?:type|write|put|enter|do) (?:that|it|this|those|them)\b(?! (?:on|to|in) the (?:left|right|top|bottom|cent|mid))", clean(text)):
        return None
    import tiny_brain
    brain = tiny_brain.get()
    th = brain.think(_plain(text), drawing) if brain else None
    if not th:
        return exact
    from agent import SPLIT
    import learned
    if jobs_leave(text):
        return None                              # a rule would only guess here
    if not exact and learned.recall(text):
        return None                              # done this before in an app: the autopilot repeats it from memory
    if th.intent in ("click", "type", "close_window", "close_tab") and re.match(
            r"(?:there(?:'s| is| was)|it(?:'s| is| was)|that(?:'s| is)|this is|he|she|they|we|you(?:'re| are| did| didn't| typed| clicked)|i (?:was|saw|did|think))\b", _plain(text)):
        return exact                             # "there's a new button": telling, not asking
    guess = to_plan(th, ui) if th.certain and not SPLIT.search(clean(text)) else None
    if guess and guess.kind == "window" and re.search(r"\b(?:task ?bar|pointer|cursor|text|fonts?|words|letters|icons?|volume|buttons?|pictures?|images?|cells?|columns?|rows?|drawing)\b", t) and not re.search(r"\bwindow\b", t):
        guess = None                             # "make my taskbar bigger" isn't about the window
    if exact and guess and _what(exact) != _what(guess):
        if th.sure >= 0.93 and not drawing:
            guess.by = th
            return guess                         # it understands meaning; the grammar only matches words
        return exact if th.sure < 0.9 or drawing else None
    if exact:
        # "opened the shop at nine": the grammar saw a command, the model is certain it's just talk
        talk = th.intent == "chatter" and th.sure > 0.9 and not re.match(r"(?:(?:uh|um|hey|so|okay|please) )*(?:can|could|would|will) you\b|please\b|where|what|how|show\b", text.lower())
        return None if talk else exact
    if guess:
        guess.by = th
    return guess


COMPOSE = re.compile(
    r"^(?:(?:now|then|and|also|instead) )*(?:write|type|give me|make me|create|compose|draft|put)\s+(?:me\s+)?(?:down\s+)?(?:a|an|some|another|one|my|the|two|three|four|five|a few)\s+(?:\w+\s+){0,4}?"
    r"(?:notes?|e-?mails?|essays?|letters?|messages?|story|stories|poems?|lists?|paragraphs?|summary|reply|code|posts?|passages?|articles?|speech|reports?|descriptions?|"
    r"reviews?|scripts?|introduction|conclusion|explanation|recipe|plan|schedule|biography|sentences?|tips?|facts?|ideas?|jokes?|captions?|outline|lines?(?= (?:about|on|of|for|explaining|describing)\b))\b"
    r"|^(?:(?:now|then|and|also|instead) )*(?:write|list|name|give me|put|add)\s+(?:me\s+)?(?:down\s+)?(?:two|three|four|five|six|seven|eight|nine|ten|some|a few|several|[2-9]|10)\s+(?:\w+\s+){0,2}\w{2,}s\b(?! (?:button|page|key))"
    r"|^(?:(?:now|then|and|also|instead) )*(?:write|type|compose|draft)\s+(?:me\s+)?(?:a|an|one|two|three|some|something|anything|a bit|a little)\s+(?:\w+\s+){0,4}?(?:about|on|explaining|describing|regarding)\s+\w")


def composes(text) -> bool:
    return bool(COMPOSE.match(clean(text).strip(" .!?"))) and not re.search(r"\bfolder\b", text)


def _plain(text):
    return re.sub(r"^(?:hey |ok |okay |so |uh )*(?:featherfall|feather fall)[, ]+", "", text.lower().strip(" .!?"))


def _what(p):
    return {"focus": "open", "save_as": "save", "zoom": p.say.split(",")[0], "unfull": "leave_full", "undo_window": "undo"}.get(p.kind, p.text if p.kind == "window" else p.say if p.kind == "keys" else p.kind)


PLACES = {"upper left": "top left", "upper right": "top right", "lower left": "bottom left", "lower right": "bottom right", "middle": "center",
          "centre": "center", "up": "top", "down": "bottom"}
KEY_FOR = {"show_desktop": "show desktop", "new_tab": "new tab", "close_tab": "close tab", "reopen_tab": "reopen tab", "next_tab": "next tab",
           "prev_tab": "previous tab", "refresh": "refresh", "back": "go back", "forward": "go forward", "volume_up": "volume up", "volume_down": "volume down",
           "mute": "mute", "play_pause": "pause", "next_song": "next song", "prev_song": "previous song", "copy": "copy", "paste": "paste",
           "select_all": "select all", "save": "save", "zoom_in": "zoom in", "zoom_out": "zoom out", "full_screen": "full screen"}


def spot(words: str):
    """'bottom corner on the right' -> 'bottom right'"""
    w = set(words.split())
    v = "top" if w & {"top", "upper", "up"} else "bottom" if w & {"bottom", "lower", "down"} else ""
    h = "left" if "left" in w else "right" if "right" in w else ""
    return f"{v} {h}".strip() or ("center" if w & {"middle", "center", "centre"} else "")


def to_plan(th, ui=None) -> Plan | None:
    """The tiny brain's thought -> something Windows can do. None if a detail is missing (then a bigger brain takes it)."""
    i, s = th.intent, th.slots
    if i in ("maximize", "minimize", "restore", "close_window", "snap"):
        op = {"close_window": "close"}.get(i, i) if i != "snap" else spot(s.get("place", ""))
        win = match_window(MISHEARD.get(s["app"], s["app"])) if s.get("app") else (0, "window")
        if not op or not win:
            return None
        return Plan("window", f"{op} {win[1][:40]}" if i != "snap" else f"{win[1][:40]} to the {op}", text=op, hwnd=win[0])
    if i == "leave_full":
        return Plan("unfull", "leave full screen")
    if i == "undo":
        return Plan("undo_window", "put the window back") if winctl.can_undo() else Plan("keys", "undo", keys=winctl.SHORTCUTS["undo"])
    if i == "screenshot":
        return Plan("keys", "screenshot saved in Pictures, Screenshots", keys=["cmd", "print_screen"])
    if i in KEY_FOR:
        return Plan("keys", KEY_FOR[i], keys=winctl.SHORTCUTS[KEY_FOR[i]])
    if i in ("scroll_up", "scroll_down"):
        return Plan("scroll", i.replace("_", " "), text=i[7:])
    if i == "open" and s.get("app"):
        win = open_window(s["app"])
        if win and s["app"] not in BUILTIN:
            return Plan("focus", f"switch to {win[1][:40]}", hwnd=win[0])
        app = resolve_app(s["app"])
        return Plan("open", f"open {app}", app=app) if app else None
    if i == "search" and s.get("query"):
        where = " ".join(filter(None, (s.get("site", ""), s.get("app", ""))))
        if where and not re.search(r"youtube|google|amazon|wikipedia|chrome|browser|edge|firefox", where) or re.search(
                r"\b(?:in|on|inside) (?:my )?(?:spotify|whatsapp|discord|gmail|outlook|notion|teams|slack|word|excel|file explorer|settings|netflix|telegram)\b", th.said):
            return None                          # "find jazz in Spotify" means inside Spotify: that's a job for the autopilot
        hit = web_search(f"search for {s['query']}" + (f" on {s['site']}" if s.get("site") else ""))
        return Plan("web", f"search {hit[1]}", text=hit[0]) if hit else None
    if i == "play" and s.get("query"):
        from urllib.parse import quote_plus
        return Plan("play", f"play {s['query']}", text="https://www.youtube.com/results?search_query=" + quote_plus(s["query"]))
    if i == "click" and s.get("target") and ui:
        el, score = match_element(s["target"], ui)
        return Plan("click", f"click {el.name}", el=el, score=score, risky=is_risky(el.name)) if el else None
    if i == "type" and s.get("text"):
        return Plan("type", f'type "{s["text"]}"', text=s["text"])
    return None


def _grammar(text: str, ui=None) -> Plan | None:
    t = clean(text).strip(" .!?")
    t = re.sub(r"^(featherfall|hey featherfall)\s+", "", t)
    t = re.sub(r"^(?:(?:now|then|and|also) )+(?=\w+ \w)", "", t)
    if not t:
        return None
    quick = sum_command(t, getattr(ui, "window", "") or "")
    from agent import SPLIT
    if not quick and not SPLIT.search(t):
        quick = window_command(t, getattr(ui, "window", "") or "")
    if quick:
        return quick
    # "play rain sounds" -> YouTube, first video. "click the second video" -> the one on this page
    m = re.fullmatch(r"(?:(?:open|go to|on) (?:chrome|youtube|google|the browser)(?: and)?(?: then)? )?(?:play|put on|watch) (?:me )?(?:a |an |the |some )?"
                     r"(?:video (?:of|about) |song |music )?(?P<q>.+?)(?: (?:video|videos|song))?(?: (?:on|from|in) (?:youtube|chrome))?", t)
    if m and not re.search(r"spotify|netflix|game|disney|prime|apple music|\b(?:in|on) (?:this|the|my) ", t) and m["q"] not in ("it", "this", "that", "music", "video", "again") \
            and not re.match(r"(?:first|second|third|next|top|1st|2nd|3rd)\b", m["q"]):
        from urllib.parse import quote_plus
        return Plan("play", f"play {m['q']}", text="https://www.youtube.com/results?search_query=" + quote_plus(m["q"]))
    n = nth(t)
    if n is not None and ui:
        vids, yt = videos(ui), "youtube" in (ui.window or "").lower()
        beside = bool(re.search(r"\b(?:beside|side ?bar|on the (?:right|side)|next to|recommended|up next)\b", t))
        if yt and RESULTS["url"] and not beside and time.monotonic() - RESULTS["at"] < 1800 and not on_results(ui.window or ""):
            return Plan("nth", f"play video {n + 1} of the results", text=str(n))       # a video is playing: go back to the list
        if len(vids) > n and (n < 3 or not yt):
            return Plan("click", f"play {vids[n].name[:50]}", el=vids[n])
        if vids and "youtube" in (ui.window or "").lower():
            return Plan("nth", f"play video {n + 1}", text=str(n))        # further down: scroll and count
    if ui and re.fullmatch(r"(?:skip|close|get rid of|press skip|click skip)(?: (?:the|this|that|these))?(?: (?:ads?|add|advertisement|commercial))", t):
        el = next((e for e in ui.elements if e.kind in ("button", "link") and re.match(r"skip\b", e.name.strip(), re.I)), None)
        if el:
            return Plan("click", "skip the ad", el=el)
    # "uh you know open chrome" -> start at the command word (skip up to 4 junk words in front)
    m = re.search(r"\b(open|launch|start|run|click|press|tap|select|switch to|go to|type|write|where is|where's|"
                  r"show me|scroll|search|google|look up|take a|minimi[sz]e|maximi[sz]e|restore)\b", t)
    if m and 0 < len(t[:m.start()].split()) <= 4:
        t = t[m.start():]

    t = re.sub(r"\s+(?:now|too|as well|for me|up)$", "", t) if re.match(r"(open|launch|start|run)\b", t) else t
    hit = web_search(t)
    front = getattr(ui, "window", "") or ""
    in_app = (hit and hit[1].startswith("google:") and not re.search(r"google|web|internet|tab|chrome|browser", t)
              and not (winctl.BROWSER.search(front) or re.search(r"desktop|^$", front, re.I))
              and any(e.kind == "textbox" and "search" in e.name.lower() for e in getattr(ui, "elements", [])[:180]
                      if e.name.lower() != "search"))
    if hit and not in_app:               # "search for jazz" inside Spotify means Spotify: autopilot does that
        return Plan("web", f"search {hit[1]}", text=hit[0])
    if re.search(r"^(?:open (?:the )?snipping tool and )?(?:take|grab|make) (?:a |another )?(?:screen ?shot|screen shot)$", t):
        return Plan("keys", "screenshot saved in Pictures, Screenshots", keys=["cmd", "print_screen"])
    from agent import SPLIT
    if SPLIT.search(t):
        return None                      # several steps: autopilot runs them one by one

    import system
    if system.can_undo() and re.fullmatch(r"(?:undo|reverse|put (?:it|that|them) back|bring (?:it|that|them) back)(?: (?:that|it|this|the|last|thing|change))*", t):
        return Plan("undo_system", "undo the last change")
    if re.fullmatch(r"undo (?:that|it|this|the last (?:thing|change))", t):
        return Plan("keys", "undo", keys=winctl.SHORTCUTS["undo"])
    # "bring the calculator in front"
    m = re.fullmatch(r"(?:bring|put|get|move) (?:up )?(.+?) (?:in|to|on|at) (?:the )?(?:front|top of everything|foreground)|bring up (.+)", t)
    if m:
        who = re.sub(r"^(?:the|my) | (?:window|app)$", "", m[1] or m[2])
        win = match_window(MISHEARD.get(who, who), app_only=True)
        if win:
            return Plan("focus", f"switch to {win[1][:40]}", hwnd=win[0], app=who)
        app = resolve_app(who)
        return Plan("open", f"open {app}", app=app) if app else None
    # "make all the words a bit bigger", "zoom"
    m = re.fullmatch(r"(?:make (?:it )?(?:so )?(?:that )?|turn )?(?:all |everything|the |these |this |of |my )*(?:words?|texts?|fonts?|letters?|writing|page|everything)?(?: (?:are|is|be|look|on|the|this|page|screen|website))*"
                     r"(?: (?:a|bit|little|lot|more|much|way|even))* (bigger|larger|smaller)(?: (?:please|for me))?", t)
    if m and re.search(r"\b(?:words?|texts?|fonts?|letters?|writing|page|everything)\b", t) and BROWSERS.search(front):
        k = "zoom out" if m[1] == "smaller" else "zoom in"
        return Plan("zoom", f"{k}, three steps", keys=winctl.SHORTCUTS[k])
    if re.fullmatch(r"zoom(?: (?:it|this|the page|a bit|a little|more|please))*", t):
        return Plan("keys", "zoom in", keys=winctl.SHORTCUTS["zoom in"])
    # "erase this", "erase all the numbers": empty the page you're writing on (ctrl+z brings it back)
    whole = re.search(r"\b(?:all|everything|numbers|page|whole)\b", t) or re.search(r"\bnotepad\s*$", front, re.I)      # in Word, "erase this" could mean one word
    if TEXT_APPS.search(front) and whole and re.fullmatch(
            r"(?:erase|clear|delete|remove|get rid of) (?:all (?:of )?)?(?:this|that|it|everything|all|the (?:text|page|passage|words|numbers|note|whole thing)|(?:this|that|my|these|those) (?:text|page|passage|words|numbers|note))"
            r"(?: (?:from|on|in|that) .{2,40})?", t):
        return Plan("erase", "erase everything on the page", keys=["ctrl", "a"])
    # "save this on my desktop", "save it as budget in documents"
    m = re.fullmatch(r"save (?:this|it|that|the|my)?(?: ?(?:file|document|sheet|workbook|note|page))?(?: (?:as|called|named) (?P<n>.+?))?(?: (?:on|to|in|into|onto) (?:the |my )?(?P<w>desktop|documents|downloads|pictures)(?: folder)?)?", t)
    if m and (m["n"] or m["w"]) and not BROWSERS.search(front):
        return Plan("save_as", f"save it on your {m['w'] or 'desktop'}", text=m["n"] or "", app=m["w"] or "desktop")
    # 1. shortcuts: "copy", "new tab", "volume up", "press enter"…
    bare = re.sub(r"\b(?:the|this|a|that|open(?= (?:a )?new tab)) ", "", t)     # "close this tab" -> "close tab"
    if bare in winctl.SHORTCUTS and " " in bare:
        return Plan("keys", bare, keys=winctl.SHORTCUTS[bare])
    for name in sorted(winctl.SHORTCUTS, key=len, reverse=True):
        if t == name or t == "press " + name or t == name + " please":
            return Plan("keys", name, keys=winctl.SHORTCUTS[name])

    # "scroll", "scroll more", "a bit more", "keep scrolling": same direction as last time
    m = re.fullmatch(r"(?:(?:keep |continue )?scroll(?:ing)?)(?: (more|again|a bit|a little|it|further))*|(?:even |some |a bit |a little )?more|keep going|further", t)
    if m and ("scroll" in t or time.monotonic() - LAST_SCROLL["at"] < 20):
        return Plan("scroll", f"scroll {LAST_SCROLL['dir']}", text=LAST_SCROLL["dir"])

    # 2. scrolling
    m = re.fullmatch(r"(?:scroll|go|page) (up|down)(?: (?:a lot|more))?", t)
    if m:
        return Plan("scroll", f"scroll {m.group(1)}", text=m.group(1))

    # 3. the window in front
    m = re.fullmatch(r"(minimi[sz]e|maximi[sz]e|restore|close)(?: (?:this|the|it|current))?(?: (?:window|app|program))?", t)
    if m and (m.group(1) != "close" or re.search(r"window|app|program", t)):
        op = {"minimise": "minimize", "maximise": "maximize"}.get(m.group(1), m.group(1))
        return Plan("window", f"{op} window", text=op)

    # "write a note about winter" = compose it (autopilot); "type hello" / "write hello" = those exact words
    if re.match(r"(?:write|type|enter)\s+(?:me\s+)?(?:a|an|some|the|my)?\s*(?:\w+\s+){0,3}"
                r"(?:note|email|essay|letter|message|story|poem|list|paragraph|summary|reply|code|post|about)\b", t):
        return None

    if re.match(r"(?:write|type|put|add)\s+(?:me |down )?(?:(?:some|a few|a couple(?: of)?|several|two|three|four|five|six|ten|\d+)\s+)(?:\w+\s+){0,3}"
                r"(?:tips?|ideas?|reasons?|facts?|steps?|points?|examples?|sentences?|lines?|jokes?|questions?|things?|goals?|rules?|ways?|quotes?|words? about|bullet\w*)\b", t):
        return None                              # "three study tips": think of them, don't type those words
    if re.match(r"(?:type|write|put|enter|do) (?:that|it|this|those|them)\b", t):
        return None                              # "type that on the calculator": what "that" is comes from the conversation
    m = re.fullmatch(r"(?:make|create|add) (?:me )?(?:a |an )?(?:new )?folder(?: (?:called|named|for|with the name))? (?P<n>.+?)(?: (?:on|in|to) (?:the |my )?(?P<w>desktop|documents|downloads|pictures))?", t)
    if m and len(m["n"].split()) <= 5 and not SPLIT.search(t) and not re.match(r"(?:on|in) ", m["n"]):
        return Plan("folder", f"folder '{m['n']}' on your {m['w'] or 'desktop'}", text=m["n"], app=m["w"] or "desktop")

    # named windows: "close chrome", "minimize notepad", "put chrome on the left"
    m = (re.fullmatch(r"(minimi[sz]e|maximi[sz]e|restore|close) (.+)", t)
         or re.fullmatch(r"(?:put|move|snap) (?P<who>.+?)(?: window)? (?:on |to )?(?:the )?(?P<side>left|right)(?: side)?", t)
         or re.fullmatch(r"snap (?P<side>left|right)", t))
    if m:
        d = m.groupdict()
        who = d.get("who") if "side" in d else m.group(2)
        op = d.get("side") or {"minimise": "minimize", "maximise": "maximize"}.get(m.group(1), m.group(1))
        if not who or who in ("this", "it", "the window", "this window"):
            if op in ("left", "right"):
                return Plan("window", f"window to the {op}", text=op)
        elif "tab" not in who.split():
            win = match_window(MISHEARD.get(who, who))
            if win:
                return Plan("window", f"{op} {win[1][:40]}", text=op, hwnd=win[0])

    # "type hello in this notepad": the place isn't part of the text
    m = re.fullmatch(r"(type|write) (.*?)\s*\b(?:below |down )?(?:in|into|inside|on) (?:this |the |my |a )?"
                     r"(notepad|word|document|doc|file|page|box|field|here|it|chrome|browser)", t)
    if m:
        what, where = m.group(2), m.group(3)
        here = where not in ("notepad", "word", "chrome") or where in _norm(getattr(ui, "window", "")).split()
        if here and what and what not in ("something", "below", "anything"):
            return Plan("type", f'type "{what}"', text=what)
        return None                       # another app, or nothing to type yet: autopilot sorts it out

    # 4. typing: "type hello world"
    m = re.fullmatch(r"(?:type|write|enter the text|enter) (.+)", t)
    if m:
        return Plan("type", f'type "{m.group(1)}"', text=m.group(1))

    # 5. pointing: "where is the save button"
    m = re.fullmatch(r"(?:where is|where's|show me|point (?:at|to)|find|locate|highlight) (.+?)(?: is)?", t)
    if m and ui:
        el, score = match_element(m.group(1), ui)
        if el:
            return Plan("point", f"there's {el.name}", el=el, score=score)
        return None   # can't find it locally: let the AI look at the screen

    # said to the PC itself: "set the volume to 40", "make the screen brighter", "dark mode on", "how much battery do I have"
    t = re.sub(r"^(volume|brightness) (?=(?:to|at) )", r"set the \1 ", t)
    if re.search(r"\b(?:volume|sound|brightness)\b", t):
        t = library.digits(t)
        t = re.sub(r"\b(?:do|make it|go|set (?:it )?to|put it (?:on|at)) (?:the )?(?:max|maximum|full) (brightness|volume)\b", r"set the \1 to max", t)
        t = re.sub(r"^(?:set|turn|make|put) (?:the |my )?(?:screen )?(volume|brightness) (?:like |a bit |a little |much |way )*(higher|up|brighter|louder|lower|down|dimmer|quieter)$",
                   lambda m: f"turn {'up' if m[2] in ('higher', 'up', 'brighter', 'louder') else 'down'} the {m[1]}", t)
        t = re.sub(r"^(?:increase|raise) (?:the |my )?(?:screen )?(volume|brightness)$", r"turn up the \1", re.sub(r"^(?:decrease|lower|reduce) (?:the |my )?(?:screen )?(volume|brightness)$", r"turn down the \1", t))
    if re.fullmatch(r"turn (?:up|down) the volume", t):
        k = "volume up" if " up " in t else "volume down"
        return Plan("keys", k, keys=winctl.SHORTCUTS[k])
    n = {"half": 50, "medium": 50, "middle": 50, "low": 20, "high": 85, "max": 100, "maximum": 100, "full": 100, "zero": 0, "minimum": 5}
    m = re.fullmatch(r"(?:(?:set|put|turn|change|make) )?(?:the |my )?(?:screen )?(volume|sound|brightness)(?: level)?(?: (?:up|down))? (?:to|at) (\d{1,3}|half|medium|middle|low|high|max|maximum|full|zero|minimum)(?: ?(?:%|percent))?", t)
    if m and (v := n.get(m[2], int(m[2]) if m[2].isdigit() else 999)) <= 100:
        what = "brightness" if m[1] == "brightness" else "volume"
        return Plan("pc", f"{what} to {v}%", text=what, app=str(v))
    m = re.fullmatch(r"(?:make |turn )?(?:the |my )?(?:screen|brightness|display)(?: (?:a bit|a little|much|way))* (brighter|dimmer|darker|up|down)|(?:turn (up|down) the brightness)|(?:make it )?(brighter|dimmer)", t)
    if m:
        up = (m[1] or m[2] or m[3]) in ("brighter", "up")
        return Plan("pc", "brighter" if up else "dimmer", text="brightness_by", app="20" if up else "-20")
    m = re.fullmatch(r"(?:(?:turn|switch|set|put) )?(?:(on|off) )?(?:the |my |windows )*(dark|light) (?:mode|theme)(?: (on|off))?", t)
    if m:
        on = ((m[1] or m[3] or "on") == "on") == (m[2] == "dark")
        return Plan("pc", f"dark mode {'on' if on else 'off'}", text="dark_mode", app="on" if on else "off")
    if re.fullmatch(r"(?:how much|what(?:'s| is)|check)(?: (?:the|my|is|of))* (?:battery|charge)(?: (?:level|percentage|percent|left|life|do i have|is left|have i got|at|on|my|this|laptop))*", t):
        return Plan("pc", "battery", text="battery")
    if re.fullmatch(r"(?:how much|what(?:'s| is)|check)(?: (?:the|my|free|is|disk))* (?:storage|space|disk space)(?: (?:left|free|do i have|is left|have i got|on|my|this|laptop|pc|computer))*", t):
        return Plan("pc", "storage", text="storage")
    # "open the homework folder", "open my resume file"
    m = re.fullmatch(r"open (?:the |my |a )?(?:(folder|file|document) (?:called |named )?(.+)|(.+?) (folder|file|document|pdf))(?: (?:on|in|from) (?:the |my )?(?:desktop|documents|downloads))?", t)
    if m and not re.fullmatch(r"(?:first|second|third|last|latest|newest|new|recent|this|that)(?: .*)?", m[2] or m[3]):
        import system
        want = m[2] or m[3]
        got = system.find(want, 6)
        folder = "folder" in (m[1], m[4])
        got = [g for g in got if g.is_dir() == folder] or ([] if folder else got)
        if got and (len(got) == 1 or got[0].stem.lower() == want):
            return Plan("file", f"open {got[0].name}", text=system.short(got[0]))

    # "open bluetooth settings": straight to the page
    m = re.fullmatch(r"(?:open|go to|show me|show|take me to) (?:the |my |windows )*(.+?) settings?(?: page)?", t)
    if m and re.search(r"\b(?:chrome|browser|youtube|word|excel|app|video|spotify)\b", m[1]) is None:
        import windows_guide
        page = windows_guide.settings_page(m[1])
        if page:
            return Plan("web", f"open {m[1]} settings", text=page)

    # 6. switching: "switch to the youtube tab", "go to chrome"
    m = re.fullmatch(r"(?:switch to|go to|open|show) (.+)", t)
    if m:
        target = m.group(1)
        if ui:
            el, score = match_element(target, ui, prefer="tab")
            if el and (el.kind == "tab" or "tab" in target or score >= 0.9):
                return Plan("click", f"switch to {el.name}", el=el, score=score, risky=is_risky(el.name))
        win = open_window(target) if t.startswith("open ") else match_window(target)
        if win and not (t.startswith("open ") and str(BUILTIN.get(target, "")).startswith("http")):
            return Plan("focus", f"switch to {win[1][:40]}", hwnd=win[0], app=target)
        if t.startswith("open "):
            app = resolve_app(target)
            if app:
                return Plan("open", f"open {app}", app=app)
        return None

    # 7. opening apps: "launch spotify", "pull up the calculator"
    m = re.fullmatch(r"(?:launch|start|run|pull up|fire up|bring up|boot up) (.+)", t)
    if m:
        app = resolve_app(m.group(1))
        return Plan("open", f"open {app}", app=app) if app else None

    # 8. clicking: "click save", "press the submit button", "select dark mode"
    m = re.fullmatch(r"(?:click|click on|press|tap|hit|select|choose|check|uncheck|toggle) (.+)", t)
    if m and ui:
        el, score = match_element(m.group(1), ui)
        if el:
            return Plan("click", f"click {el.name}", el=el, score=score, risky=is_risky(el.name))
        import appmap
        v = appmap.find(appmap.app_of(front), m.group(1))
        if v and v.get("via") and not is_risky(v["n"]):
            return Plan("hidden", f"{v['via']}, {v['n']}", text=v["n"])
    return None


def nth(t):
    """'click the second video' -> 1. The verb may be misheard ("collect the second video")."""
    said = re.sub(r"^(?:(?:i said|you need to|you have to|in|on|from|at|these|this|the|my|youtube|results?|page|list|search) )+(?=(?:open|click|play|press|select|watch|start|go to)\b)", "", clean(t).strip(" .!?"))
    m = re.fullmatch(r"(?:\w+ )?(?:on )?(?:the )?(?:video|result|song) (?:number )?(\w+)(?: .*)?", said)
    if m and library.NUM.get(m[1], int(m[1]) if m[1].isdigit() else 0) in range(1, 21):
        return library.NUM.get(m[1], int(m[1]) if m[1].isdigit() else 0) - 1              # "video number five"
    m = re.fullmatch(r"(?:(?:and|then|now|also|just) )*(?:\w+ )?(?:on |up )?(?:the )?(" + "|".join(k for k in NTH if k != "next")
                     + r") (?:video|result|song|clip)s?(?: .*)?", said)
    return NTH[m[1]] if m else None


def videos(ui):
    """The videos on a YouTube page, in order (their names end with their length)."""
    links = [e for e in ui.elements if e.kind in ("link", "listitem") and not e.bar and len(e.name) > 14 and "\n" not in e.name
             and not re.search(r"\b(ad|sponsored|visit site|go to channel|subscribe|sign in|privacy|terms|copyright|keyboard shortcuts)\b", e.name, re.I)]
    # "6 Minutes 3 Seconds of 9 Minutes 10 Seconds" is the player's time bar, not a video
    timed = [e for e in links + [b for b in ui.elements if b.kind == "button"] if VIDEO.search(e.name) and len(e.name) > 14
             and len(re.sub(r"\b(?:\d+|hours?|minutes?|seconds?|of|and|elapsed|remaining|live)\b|\W", "", e.name, flags=re.I)) >= 4]
    if links:                                    # results sit right of the menu; live streams and mixes show no length
        left = min(e.left for e in links)
        wide = max(e.right for e in ui.elements) - min(e.left for e in ui.elements)
        body = [e for e in links if e.left > left + .12 * wide and len(e.name.split()) >= 3] or timed
    else:
        body = timed
    if len(timed) >= 3:                          # real videos say how long they are; what doesn't is an advert, unless it's live
        body = [e for e in body if e in timed or re.search(r"\b(?:watching|live now|premiere|streamed)\b", e.name, re.I)]
    out, seen = [], set()
    for e in sorted({id(e): e for e in timed + body}.values(), key=lambda e: (round(e.top / 40), e.left)):
        key = _norm(e.name)[:18]
        if key and key not in seen:
            seen.add(key)
            out.append(e)
    return out


def is_risky(name: str) -> bool:
    n = " " + name.lower() + " "
    return any(f" {w}" in n or n.strip().startswith(w) for w in RISKY)


def _norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def match_element(phrase: str, ui, prefer: str | None = None):
    """Best on-screen element for what you said, or (None, score) if unsure."""
    words = _norm(phrase).split()
    hint = prefer or next((KIND_WORDS[w] for w in words if w in KIND_WORDS), None)
    target = " ".join(w for w in words if w not in FILLER)
    if not target or not getattr(ui, "elements", None):
        return None, 0.0
    tkey = _sound(target).replace(" ", "")
    scored = []
    for el in ui.elements:
        name = _norm(el.name)
        if not name or name == "empty":
            continue
        if name == target:
            s = 1.0
        elif set(target.split()) <= set(name.split()):
            s = 0.92 - min(0.1, 0.004 * len(name))       # "youtube" in "youtube home"
        elif name.startswith(target) or len(name) > 2 and target.startswith(name):
            s = 0.86
        else:
            nw, tw = name.split(), target.split()
            best = 0.0
            for i in range(max(1, len(nw) - len(tw) + 1)):  # compare against each same-length slice
                chunk = " ".join(nw[i:i + len(tw)])
                best = max(best, difflib.SequenceMatcher(None, tkey, _sound(chunk).replace(" ", "")).ratio())
            s = best * (0.95 if len(nw) > len(tw) else 1.0)
        if hint and el.kind == hint:
            s += 0.05
        if el.kind == "text":
            s -= 0.04                                      # prefer things you can actually press
        scored.append((s, el))
    if not scored:
        return None, 0.0
    scored.sort(key=lambda p: -p[0])
    best_s, best_el = scored[0]
    rival = next((s for s, e in scored[1:] if _norm(e.name) != _norm(best_el.name)), 0.0)
    if best_s >= MATCH_MIN and best_s - rival >= MATCH_MARGIN:
        return best_el, best_s
    return None, best_s


def match_window(phrase: str, app_only=False):
    """The open window you mean. Windows titles end with the app ("Budget - Excel"), so that part counts most.
    app_only: a web page that only mentions the name ("Billing | Claude Platform - Google Chrome") isn't the app."""
    target = " ".join(w for w in _norm(phrase).split() if w not in FILLER)
    if not target:
        return None
    best = (0.0, None)
    for hwnd, title in winctl.list_windows():
        n = " ".join(w for w in _norm(title).split() if w not in FILLER) or _norm(title)
        app = _norm(re.split(r"\s[-–—]\s", title)[-1])
        if target == n or target == app or f" {target} " in f" {app} ":
            s = 1.0
        elif f" {target} " in f" {n} ":
            s = 0.6 if app_only and BROWSERS.search(title) else 0.9
        else:
            s = max(difflib.SequenceMatcher(None, target, n).ratio(), difflib.SequenceMatcher(None, target, app).ratio())
            s = min(s, 0.89) if s < 1 else s
        if s > best[0]:                      # equal: the one closer to the front wins
            best = (s, (hwnd, title))
    return best[1] if best[0] >= 0.8 else None


def open_window(name: str):
    """For "open X": its own window; else a web page about it, but only when no app of that name is installed."""
    from apps import has_app
    return match_window(name, app_only=True) or (None if has_app(name) else match_window(name))


def resolve_app(name: str):
    url = as_website(name)
    if url:
        return url
    name = " ".join(w for w in _norm(name).split() if w not in ("the", "a", "an", "my", "app", "application", "program"))
    name = MISHEARD.get(name, name)
    if not name:
        return None
    _, hit = fix_app_name("open " + name)
    app = hit[1] if hit else name
    known = set(installed_apps()) | set(BUILTIN)
    return app if app in known else None


# ---------- doing (with re-checks and fallbacks) ----------

def _signature(snap):
    if not snap:
        return None
    return (snap.window, tuple(sorted((e.kind, e.name, e.value) for e in snap.elements)))


async def run(p: Plan, ui_reader, ui_snap, bus, screen_bounds=None):
    """Returns (status, message). status: done | confirm | failed (-> caller asks the cloud AI)."""
    t = time.perf_counter()
    try:
        if p.kind == "keys" and p.hwnd:
            await asyncio.to_thread(winctl.focus_window, p.hwnd)
            await asyncio.sleep(0.15)
        if p.kind == "nothing":
            msg = p.say
        elif p.kind == "job":
            import jobs
            loop = asyncio.get_running_loop()
            tell = (lambda m: asyncio.run_coroutine_threadsafe(bus.send("caption", text=m[:110], ttl=2500), loop)) if bus else None
            ok, msg = await asyncio.to_thread(jobs.run, p.job, tell)
            p.say, p.score = msg, float(ok)
            if not ok and p.job[0].do in ("excel", "excel_open") and "busy" not in msg:
                return "failed", msg             # the AI can look at the sheet and find another way
        elif p.kind == "unfull":
            msg = await asyncio.to_thread(winctl.leave_full_screen)
        elif p.kind == "undo_window":
            msg = await asyncio.to_thread(winctl.undo_window)
        elif p.kind == "sum":
            msg = p.say
            if p.app:
                msg = await _calculator(p, ui_reader, screen_bounds)
        elif p.kind == "nth":
            msg = await _nth_video(ui_reader, bus, screen_bounds, int(p.text))
            if msg.startswith("couldn't"):
                return "failed", msg
        elif p.kind in ("pc", "file"):
            import system
            if p.kind == "file":
                ok, msg = await asyncio.to_thread(system.file, "open", p.text)
            elif p.text == "brightness_by":
                ok, msg = await asyncio.to_thread(system.brightness, None, int(p.app))
            else:
                ok, msg = await asyncio.to_thread(system.pc, p.text, p.app)
            if not ok:
                return "failed", msg
            p.say = msg
        elif p.kind == "undo_system":
            import system
            try:
                msg = await asyncio.to_thread(system.undo)
            except Exception as e:
                msg = f"couldn't undo that: {str(e)[:90]}"
            p.say = msg
        elif p.kind == "save_as":
            msg = await asyncio.to_thread(winctl.save_as, p.text, p.app)
            if msg.startswith("couldn't"):
                return "failed", msg
        elif p.kind == "zoom":
            for _ in range(3):
                msg = await asyncio.to_thread(winctl.press, p.keys)
                await asyncio.sleep(0.05)
        elif p.kind == "erase":
            await asyncio.to_thread(winctl.press, ["ctrl", "a"])
            await asyncio.sleep(0.05)
            await asyncio.to_thread(winctl.press, ["delete"])
            msg = "erased (say undo to bring it back)"
        elif p.kind == "folder":
            msg = await asyncio.to_thread(winctl.make_folder, p.text, p.app)
        elif p.kind == "play":
            RESULTS.update(url=p.text, at=time.monotonic())
            await asyncio.to_thread(open_url, p.text)
            msg = await _play_first(ui_reader, bus, screen_bounds)
        elif p.kind == "keys":
            msg = await asyncio.to_thread(winctl.press, p.keys)
            if p.keys == winctl.SHORTCUTS["show desktop"]:
                winctl.SHOWN["desktop"] = time.monotonic()
        elif p.kind == "hidden":                 # a button under another tab: the app's map knows where
            import appmap
            el = await appmap.reach(ui_reader, screen_bounds, p.text)
            if not el:
                return "failed", f"{p.text} didn't show up"
            await _show_target(bus, el, el.name)
            msg = await asyncio.wrap_future(ui_reader.act(el, "click"))
        elif p.kind == "web":
            if "youtube.com/results" in p.text:
                RESULTS.update(url=p.text, at=time.monotonic())
            msg = await asyncio.to_thread(open_url, p.text)
        elif p.kind == "scroll":
            LAST_SCROLL.update(dir=p.text, at=time.monotonic())
            import web
            short = ""
            if web.on() and (BROWSERS.search(winctl.foreground_title() or "") or time.monotonic() - web.SHORT["at"] < 180):
                try:
                    short = await asyncio.to_thread(web.next_short, p.text)
                except Exception:
                    short = ""
            msg = short or await asyncio.to_thread(winctl.scroll, p.text)
        elif p.kind == "window":
            msg = await asyncio.to_thread(winctl.window_op, p.text, p.hwnd or None)
        elif p.kind == "focus":
            if await asyncio.to_thread(winctl.focus_window, p.hwnd) is False:
                app = resolve_app(p.app) if p.app else None        # it wouldn't come to the front: open it properly
                if not app:
                    return "failed", f"{p.say}: it didn't come to the front"
                await asyncio.to_thread(open_app, app)
            msg = p.say
        elif p.kind == "point":
            await _show_target(bus, p.el, p.el.name)
            return "done", p.say
        elif p.kind == "type":
            if ui_reader and await asyncio.wrap_future(ui_reader.focused_is_password()):
                return "done", "That's a password box, so please type it yourself."
            import hearing
            msg = await asyncio.to_thread(winctl.type_text, hearing.as_written(p.text) or p.text)        # with your capitals and punctuation
        elif p.kind == "open":
            before = await asyncio.to_thread(winctl.foreground_title)
            msg = await asyncio.to_thread(open_app, p.app)
            if msg.startswith("couldn't"):
                return "failed", msg
            asyncio.ensure_future(_recheck_open(bus, before, p.app))
        elif p.kind == "click":
            await _show_target(bus, p.el, p.el.name)
            if p.risky and (consent.MONEY.search(p.el.name) or consent.WIPE.search(p.el.name)):
                return "confirm", f'Should I click "{p.el.name}"? Say yes or no.'
            msg = await asyncio.wrap_future(ui_reader.act(p.el, "click"))
            asyncio.ensure_future(_recheck_click(bus, ui_reader, ui_snap, p.el, screen_bounds))
        else:
            return "failed", "unknown plan"
    except Exception as e:
        return "failed", f"{p.kind} failed: {str(e)[:100]}"
    return "done", f"{msg} ({(time.perf_counter() - t) * 1000:.0f} ms)"


def on_results(title: str) -> bool:
    """Is the page in front the results list we opened (and not a video that's playing)?"""
    from urllib.parse import unquote_plus
    q = unquote_plus(RESULTS["url"].split("search_query=")[-1]) if RESULTS["url"] else ""
    return bool(q) and _norm(title).startswith(_norm(q)[:40])


async def _nth_video(ui_reader, bus, bounds, n, here=False):
    """Count videos while scrolling until the one you asked for is on screen. From a video that's playing, go back to the list
    first (here=True: you mean the ones beside it)."""
    title = await asyncio.to_thread(winctl.foreground_title)
    if not here and RESULTS["url"] and time.monotonic() - RESULTS["at"] < 1800 and "youtube" in title.lower() and not on_results(title):
        await asyncio.to_thread(open_url, RESULTS["url"])
        end = time.perf_counter() + 6
        while time.perf_counter() < end and not on_results(await asyncio.to_thread(winctl.foreground_title)):
            await asyncio.sleep(0.2)
    import web
    if web.on() and BROWSERS.search(await asyncio.to_thread(winctl.foreground_title) or ""):
        try:                                     # the page itself knows the order, the ads and what is loaded further down
            return "playing " + (await asyncio.to_thread(web.open_nth, n + 1, "video")).removeprefix("opened ")
        except ValueError as e:
            print(f"    (counting in the page: {str(e)[:100]})")
    end = time.perf_counter() + 6
    while time.perf_counter() < end and len(videos(await asyncio.wrap_future(ui_reader.snapshot(bounds)))) < 2:
        await asyncio.sleep(0.3)                 # still loading
    order, names = [], []
    for _ in range(8):
        snap = await asyncio.wrap_future(ui_reader.snapshot(bounds))
        for e in videos(snap):
            k = _norm(e.name)[:18]
            if k not in order:
                order.append(k)
                names.append(e.name[:45])
        hit = next((e for e in videos(snap) if len(order) > n and _norm(e.name)[:18] == order[n]), None)
        if hit:
            print("    (counted: " + " | ".join(f"{i + 1} {x}" for i, x in enumerate(names[:n + 1])) + ")")
            await _show_target(bus, hit, hit.name)
            await asyncio.wrap_future(ui_reader.act(hit, "click"))
            return f"playing {hit.name[:60]}"
        await asyncio.to_thread(winctl.scroll, "down", 4)
        await asyncio.sleep(0.5)
    return f"couldn't find video {n + 1}"


async def _calculator(p, ui_reader=None, bounds=None):
    """Type the sum into Windows Calculator so you can see it, and check that it really shows the answer."""
    front = await asyncio.to_thread(winctl.foreground_title)
    if "calculator" not in front.lower():
        win = match_window("calculator")
        if win:
            await asyncio.to_thread(winctl.focus_window, win[0])
            await asyncio.sleep(0.15)
        else:
            await asyncio.to_thread(open_app, "calculator")
            await asyncio.to_thread(winctl.wait_for_foreground_change, front, 5.0)
    if not re.fullmatch(r"[\d.+\-*/]+", p.text):
        return p.say
    answer = p.say.split("= ")[-1].replace(",", "")

    async def shows(test, seconds):
        end = time.perf_counter() + seconds
        while ui_reader and bounds and time.perf_counter() < end:
            snap = await asyncio.wrap_future(ui_reader.snapshot(bounds))
            if any(test(e.name.replace(",", "")) for e in snap.elements if not e.bar):
                return True
            await asyncio.sleep(0.15)
        return False
    await shows(lambda n: n.lower() in ("equals", "plus"), 5.0)       # its buttons are there: it's ready for keys
    for _ in range(2):
        if "calculator" not in (await asyncio.to_thread(winctl.foreground_title)).lower():
            break
        await asyncio.to_thread(winctl.press, ["esc"])
        await asyncio.to_thread(winctl.type_slowly, p.text + "\n", 0.04)
        if not (ui_reader and bounds) or await shows(lambda n: re.search(rf"(?<![\d.]){re.escape(answer)}(?![\d.])", n), 1.5):
            return p.say + " (on the calculator)"
    return p.say + " (couldn't see it on the calculator)"


async def _play_first(ui_reader, bus, bounds, timeout=9.0):
    """The search page is loading: press the first video the moment it's there."""
    if not (ui_reader and bounds):
        return "opened the search"
    end = time.perf_counter() + timeout
    await asyncio.sleep(0.8)
    while time.perf_counter() < end:
        snap = await asyncio.wrap_future(ui_reader.snapshot(bounds))
        if "youtube" in (snap.window or "").lower() and (on_results(snap.window or "") or time.perf_counter() > end - 3):
            vids = videos(snap)
            if vids:
                await _show_target(bus, vids[0], vids[0].name)
                await asyncio.wrap_future(ui_reader.act(vids[0], "click"))
                return f"playing {vids[0].name[:60]}"
        await asyncio.sleep(0.3)
    seen = [e.name[:50] for e in snap.elements if e.kind == "link"][:12]
    print(f"    (no video found. Links it saw: {seen})")
    return "opened the search, pick a video"


async def _show_target(bus, el, label):
    cx, cy = el.center
    await bus.send("point", x=cx, y=cy, label=label[:60], space="physical")
    await bus.send("box", x=el.left - 6, y=el.top - 6, w=el.right - el.left + 12, h=el.bottom - el.top + 12,
                   space="physical", id="fast-target", ttl=2500)


async def _recheck_open(bus, before, app):
    """Re-check: did a new window appear? If not, say so (the app may still be starting)."""
    new = await asyncio.to_thread(winctl.wait_for_foreground_change, before, 5.0)
    if new:
        print(f"  RECHECK ✓ {app} is in front: {new[:50]}")
    else:
        print(f"  RECHECK ? no new window for {app} after 5 s")
        await bus.send("answer", text=f"I asked Windows to open {app}, but no new window appeared yet.", ttl=6000)


async def _recheck_click(bus, ui_reader, before_snap, el, screen_bounds):
    """Re-check: did the screen change? If not, try a real mouse click. Still nothing: tell the user."""
    if not (ui_reader and screen_bounds):
        return
    await asyncio.sleep(0.45)
    after = await asyncio.wrap_future(ui_reader.snapshot(screen_bounds))
    if _signature(after) != _signature(before_snap):
        print(f"  RECHECK ✓ screen changed after clicking {el.name}")
        return
    print(f"  RECHECK: nothing changed, trying a real mouse click on {el.name}")
    await asyncio.wrap_future(ui_reader.act(el, "click", force_mouse=True))
    await asyncio.sleep(0.45)
    after2 = await asyncio.wrap_future(ui_reader.snapshot(screen_bounds))
    if _signature(after2) == _signature(before_snap):
        print("  RECHECK ? still no visible change")
        await bus.send("answer", text=f'I clicked "{el.name}" but nothing seemed to change. Ask again with more detail?', ttl=6000)
    else:
        print("  RECHECK ✓ mouse click worked")
