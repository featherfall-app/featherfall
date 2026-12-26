"""The few commands that never need an AI: short, complete, and only ever one meaning. "close this window", "scroll down".

Everything else goes straight to the AI, which knows what came before, what's on the screen and what this PC can do.
Why so few: on December 23, 29 of 59 failures were a rule that was sure about a sentence it had only half understood.
A rule may only act when the WHOLE sentence is in this list. One word more, and the AI decides.

And the list judges itself: each kind of command keeps its record on your PC (track_record.json). It only stays instant while it's right
at least 99 times out of 100. One "that was wrong" right after it weighs as much as 99 times it was fine; below that, the AI does
this kind of command. Complaints older than a month are forgotten, so it can earn its place back.

Without an AI key (or without internet) all the older rules work like before. FEATHERFALL_RULES=all brings them back for good.
"""
import json
import os
import re
import time
from pathlib import Path

AI_FIRST = os.environ.get("FEATHERFALL_RULES", "").lower() != "all"

LEAD = re.compile(r"^(?:(?:uh+|um+|ah+|oh|or|hey|okay|ok|well|yeah|yes|alright|so|now|then|and|also|please|just|like|featherfall|feather fall|(?:can|could|will|would) you|i want you to|i need you to|you can|i will|i'll|i) )+")
TAIL = re.compile(r"(?: (?:please|now|for me|thanks|thank you|again|okay|ok|alright|yeah|too|also|as well|though|then|real quick|quickly|right now|if you can|uh+|um+))+$")
# "no you did it wrong, reverse that": only the last part says what to do
WRONG = r"(?:(?:no|nope|wrong|oops|wait|not that|(?:that's|that is|that was|it's|this is) (?:wrong|not (?:it|right|what i (?:want|wanted|meant|said)))|you (?:did|got) (?:it|that|this) wrong|you messed (?:it|that|this )?up)[ ,]+)*"
THIS = r"(?:(?:this|the|that|my) )?(?:current )?(?:window|app|page|one)|this|that"
SIDE = r"(?:left|right|top|bottom|center|top left|top right|bottom left|bottom right)"

SURE = [re.compile(p) for p in (
    rf"(?:close|minimi[sz]e|maximi[sz]e|maximi[sz]es|restore) (?:{THIS})",
    r"close (?:this |the |that )?tab|(?:open )?(?:a )?new tab|(?:next|previous|last) tab|(?:go to|switch to) (?:the )?(?:next|previous) tab|reopen (?:the |that |closed )?tab|refresh(?: this page| the page)?|reload(?: this page| the page)?",
    rf"(?:move|put|snap) (?:this|the|this window|the window|it)(?: window)? (?:to|on) the {SIDE}(?: half| side)?",
    r"scroll (?:up|down)(?: a (?:bit|little|lot))?|(?:keep|continue) scrolling(?: (?:up|down))?|go (?:back|forward)|page (?:up|down)",
    r"copy(?: this| that)?|paste(?: it| this| that)?|cut(?: this| that)?|select all|redo(?: that| it)?|save(?: this| it)?|save this file",
    WRONG + r"(?:(?:undo|reverse|revert)(?: (?:this|that|it))?(?: change)?|(?:undo|reverse) (?:what you (?:just )?did|the last (?:thing|change|step|one)(?: you did)?)|(?:take|change|put|turn|set|switch) (?:this|that|it) back(?: (?:how|the way) it was(?: before)?| to (?:how|what) it was(?: before)?)?)",
    r"press (?:enter|escape|tab|space)|(?:hit|press) enter",
    r"(?:turn )?(?:the )?(?:volume|sound|brightness) (?:up|down)|turn (?:up|down) the (?:volume|sound|brightness)|(?:set |turn |put )?(?:the )?(?:volume|brightness) (?:to |at )?\d{1,3}(?: percent)?|louder|quieter",
    r"mute|unmute|(?:play|pause)(?: (?:the )?(?:music|song|video))?|(?:next|previous) song|skip (?:this )?song",
    r"show (?:me )?(?:the |my )?desktop|minimi[sz]e (?:everything|all|all windows|all the windows|all my windows)",
    r"(?:exit|leave|close|get out of) (?:the )?full ?screen|zoom (?:in|out)",
    r"how much battery(?: is left| do i have(?: left)?)?|battery|what time is it",
    r"what(?:'s| is) \d[\d.,]* (?:plus|minus|times|divided by|x|\+|-) \d[\d.,]*|\d[\d.,]* (?:plus|minus|times|divided by) \d[\d.,]*",
    r"(?:open|show)(?: me)? (?:my |the )?(?:downloads|documents|pictures|desktop|music|videos)(?: folder)?",
    r"(?:make|create) (?:a |a new |an? empty )?folder (?:on (?:my |the )?desktop )?(?:called|named) (?!.*\b(?:and|in|inside|with|for|then|next)\b)[\w'-]+(?: [\w'-]+){0,3}(?: on (?:my |the )?desktop)?",
    r"don't save|do not save|cancel(?: (?:it|this|that))?|stop",
)]
GADGETS = {"timer", "alarm", "time_left", "stop_timers", "show_timers", "screenshot"}


RECORD = Path(__file__).with_name("track_record.json")
_record = None


def record():
    global _record
    if _record is None:
        try:
            _record = json.loads(RECORD.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _record = {}
    return _record


def note(kind, good):
    """What came of a command that was done here, without an AI."""
    if not kind:
        return
    r = record().setdefault(kind, {"ok": 0, "bad": 0})
    r["ok" if good else "bad"] = r.get("ok" if good else "bad", 0) + 1
    if not good:
        r["ok"] = max(0, r.get("ok", 0) - 1)     # it had been counted as fine a moment ago
        r["when"] = [*r.get("when", []), int(time.time())][-20:]
    try:
        RECORD.write_text(json.dumps(_record, indent=0), encoding="utf-8")
    except OSError:
        pass


def trusted(kind):
    """Right at least 99 times out of 100 in the last month? Else this kind is the AI's job."""
    r = record().get(kind) or {}
    bad = sum(time.time() - t < 30 * 86400 for t in r["when"]) if "when" in r else r.get("bad", 0) if r.get("bad", 0) > 1 else 0       # (records from before had no dates)
    return bad == 0 or r.get("ok", 0) >= 99 * bad


def bare(text):
    t = " ".join(re.sub(r"[^\w' .+%-]+", " ", str(text).lower()).split()).strip(" .")
    old = None
    while old != t:
        old = t
        t = TAIL.sub("", LEAD.sub("", t)).strip()
    return t


def _apps():
    import live
    if live._apps is None:
        live.early_open("open x")                # reads which apps this PC has
    return live._apps or set()


def sure(text, front=""):
    """May this sentence be done here, without asking the AI?"""
    if not AI_FIRST:
        return True
    k = kind_of(text)
    return bool(k) and trusted(k)


KINDS = ("window", "tab", "side", "scroll", "edit", "undo", "press", "level", "media", "desktop", "full screen and zoom", "battery and time", "sum", "folder", "new folder", "cancel")


def kind_of(text):
    """Which certain command is this? "" = none of them."""
    t = bare(text)
    if not t or len(t.split()) > 11:
        return ""
    for name, p in zip(KINDS, SURE, strict=True):
        if p.fullmatch(t):
            return name
    m = re.fullmatch(r"(open|launch|start|close|quit|minimi[sz]e|maximi[sz]e|switch to|go to) (?:the |my |this )?(.+?)(?: app)?", t)
    if m and len(m[2].split()) <= 3:
        import apps
        w = m[2]
        if w in _apps() or m[1] in ("open", "go to", "launch", "start") and str(apps.BUILTIN.get(w, "")).startswith("http"):
            return "app"
    if len(t.split()) <= 9 and re.search(r"\b(?:timer|alarm|countdown|screenshot|screen shot|time is left|remind me)\b", t) and " and " not in t:
        import gadgets
        got = gadgets.parse(t, None)
        return "timer and screenshot" if got and len(got) == 1 and got[0][0] in GADGETS else ""
    if re.match(r"(?:what's|what is|how's|how is|will|is|do|does) .*\b(?:weather|rain|snow|cold|hot|umbrella|jacket)\b|(?:make|turn|set) .*\b(?:pointer|cursor)\b|which app .*\bmemory\b|(?:lock|hide|show) (?:the |my )", t):
        import layer                             # these patterns read the whole sentence, and nobody ever complained about them
        got = layer.parse(t, None)
        return "weather, pointer, lock" if got and len(got) == 1 and "picture" not in got[0][0] and "background" not in got[0][0] else ""
    return ""


PLACE = r"(?:desktop|documents|downloads|pictures|music|videos)/[^\"]+"
EXACT = re.compile(rf"(?:rename|move|copy|delete) the (?:file|folder) {PLACE}(?: to .+)?|open the (?:file|folder) {PLACE}|move {PLACE} to the recycle bin", re.I)


def exact(text):
    """A finished sentence with a full address (the AI wrote it, or you answered its question): nothing left to misunderstand."""
    return bool(EXACT.fullmatch(str(text).strip(" .")))


# ---------- the drawing on the screen ----------
DRAW = [re.compile(p) for p in (
    r"(?:make (?:it|this|that) )?(?:bigger|smaller|larger|much bigger|much smaller)|(?:increase|decrease) (?:the |its )?size|zoom (?:in|out)",
    r"(?:make (?:it|this|that) )?(?:spin|rotate|turn)(?: (?:it|around|faster|slower|really fast|fast|slowly))*|(?:spin|rotate) (?:it|this|that)|(?:make (?:it|this|that) (?:go )?)?(?:faster|slower)",
    r"stop(?: (?:it|spinning|moving|rotating|that))?|make (?:it|this|that) (?:static|still|stop)|freeze(?: it)?",
    rf"(?:put|move|bring) (?:it|this|that|the (?:whole )?(?:thing|drawing|model)) (?:to|on|in|at) (?:the )?(?:{SIDE}|middle|corner)(?: (?:side|corner|of the screen))*",
    r"(?:take|pull) (?:it|this|that) apart|explode (?:it|this)|(?:put|bring) (?:it|this) (?:back )?together",
    r"next|next step|(?:go )?back a step|previous step|repeat (?:that|the) step|pause|resume|go on|continue",
)]
CLEAR = r"(?:close|clear|remove|erase|delete|hide|get rid of|wipe|dismiss|take away) (?:{what})|go away|(?:clear|clean) (?:the |my )?(?:screen|drawing|board)"


def drawing(text, names=()):
    """The same for the drawing that's up: only whole, plain sentences."""
    if not AI_FIRST:
        return True
    t = bare(text)
    return len(t.split()) <= 10 and any(p.fullmatch(t) for p in DRAW) or clears(text, names, True)


def clears(text, names=(), active=False):
    """"close all of this", "remove the helicopter": the drawing. "remove the full screen", "take a screenshot of the left side": not."""
    if not AI_FIRST:
        return True
    own = "|".join(sorted({re.escape(n.lower()) for n in names if len(n) > 2} | {re.escape(n.lower().rstrip("s")) for n in names if len(n) > 3}))
    what = r"(?:all (?:of )?)?(?:the |this |that |these |those |your |my )?(?:whole )?(?:3d )?(?:drawings?|models?|animation|circles?|arrows?|labels?|lesson|board" + (f"|{own}" if own else "") + ")"
    if active:
        what += r"|(?:all (?:of )?)?(?:this|that|it|these|them)|everything"
    t = re.sub(r"^too (?=close|clear)", "", bare(text))
    return bool(re.fullmatch(CLEAR.replace("{what}", what), t))
