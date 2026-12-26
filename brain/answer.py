"""Turns Gemini's streamed commands into drawings, and runs the optimistic act-then-correct layer.

Optimistic layer (your idea):
  1. The fast model's pointing/drawing is shown at once, dashed = "tentative".
  2. The reasoning model double-checks in the background with the same screenshot.
  3. Agrees -> the drawing turns solid. Disagrees -> the pointer glides to the right spot: "Actually, it's here."
Only visual, undoable things are ever done optimistically. Clicking/typing waits (piece 4).
"""
import asyncio
import itertools
import math
import os
import re
import time

import consent
import uia
from llm import RateLimited

VERIFY = os.environ.get("FEATHERFALL_VERIFY", "1") != "0"
TARGET_OPS = {"point", "circle", "box"}
_ids = itertools.count(1)


ON_SCREEN = re.compile(r"\b(this|that|here|screen|app|button|window|tab|page|menu|excel|word|chrome|settings|"
                       r"how to|how do|how can|click|around|near|next to|under|in front)\b")
WHERE = re.compile(r"\b(?:on|in|to|across|over) (?:my |the |this )?(?:whole |entire )?screen(?: itself)?\b|\bon here\b")
SHAPES = re.compile(r"\b(circle|square|triangle|cube|sphere|line|arrow|shape|diagram|bigger|smaller|rotate|spin|red|blue|green|yellow|orange|purple|black|white|pink|colou?r|"
                    r"label|inside|animate|three d|3d|three dimensions?|corner|angles?|sides?|axis|graph|plot|curve|equals?|degrees|"
                    r"vectors?|slower|faster|add|bring back)\b")


MADE_UP = re.compile(r"\b(?:tell|give|write|make up|invent|sing|say)\b.{0,40}\b(?:story|stories|tale|joke|riddle|poem|rhyme|limerick|haiku|fun fact|facts?|tongue twister|quote)\b", re.I)


def needs_screen(text: str, tier: str) -> bool:
    """Lessons and drawings about general topics don't need to see your screen (faster, cheaper, private)."""
    if TUTOR.search(text):
        return True                    # it has to read your problem
    if MADE_UP.search(text) and not ON_SCREEN.search(WHERE.sub("", text)):
        return False                   # something it thinks up itself
    return not (tier == "teach" and re.search(r"\b(teach|explain|draw|sketch)\b", text) and not ON_SCREEN.search(WHERE.sub("", text)))


# Long, narrated answers (Sonnet + whiteboard) only when you ask for them
DETAIL = re.compile(r"\b(teach|lesson|course|explain|in detail|step by step|deeper|elaborate|walk me through|"
                    r"tell me more|full explanation|draw|sketch|diagram|graph|plot|animate|animation|visuali[sz]e|3d|three d|three dimensions?)\b")


TUTOR = re.compile(r"\b(i'?m stuck|i am stuck|stuck on|help me (?:solve|with (?:this|my) (?:problem|question|homework|math|maths|equation|"
                   r"exercise|assignment))|hint|check my (?:answer|work|working)|is (?:this|my answer|that) (?:right|correct)|practice (?:problem|question)s?|"
                   r"quiz me|test me|tutor|(?<!folder )(?<!called )(?<!named )homework(?! ?(?:\w+ )?(?:folders?|files?|documents?))|i don'?t (?:get|understand)|solve (?:this|it)|next problem|another (?:problem|question|one))\b")


def brief(text: str, words: int = 18) -> str:
    """What gets SPOKEN: one short sentence. The rest stays readable on screen."""
    first = re.split(r"(?<=[.!?])\s+", text.strip())[0]
    w = first.split()
    return first if len(w) <= words else " ".join(w[:words]).rstrip(",;:") + "."


ACTED = re.compile(r"\W*(opened|closed|clicked|double.?clicked|pressed|moved|minimi[sz]ed|maximi[sz]ed|restored|made|renamed|copied|switched|scrolled|put|set|changed|saved|typed|play(?:ed|ing)|paused|"
                   r"undid|added|sorted|zipped|unzipped|deleted|removed|wrote|replaced|started|stopped|turned|resized|jumped|went|went back|formatted|filled|brought|new sheet|side by side)\b", re.I)
QUESTION = re.compile(r"\b(?:what|what's|which|who|when|where|where's|why|how|tell me|read (?:it|this|that|out|me)|list (?:all|my|the)|how many)\b", re.I)


def plain(text: str) -> str:
    """Nobody wants to hear or read a web address: "https://youtube.com/results?search…" -> "YouTube"."""
    def site(m):
        host = re.sub(r"^(?:https?://)?(?:www\.)?", "", m[0]).split("/")[0].split("?")[0]
        name = host.split(".")[-2] if host.count(".") else host
        return {"youtube": "YouTube", "github": "GitHub", "linkedin": "LinkedIn", "chatgpt": "ChatGPT"}.get(name, name.capitalize())
    text = re.sub(r"https?://\S+|\bwww\.\S+", site, text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)
    return re.sub(r"\s{2,}", " ", text).strip()


TALKING = re.compile(r"\b(?:explain|teach|show me how|solve|describe|talk|joke|story|say|speak|read|tell|answer|help me|understand|tutor|quiz|summari[sz]e|weather|forecast|temperature|mean|think|"
                     r"hello|hi|good (?:morning|evening|night)|thanks|thank you|remember)\b", re.I)


def wants_words(said: str) -> bool:
    """Is this a conversation (a question, "explain", "tell me", a chat)? Only then the voice is used. A task is just done, and written on the screen."""
    return bool(QUESTION.search(said) or TALKING.search(said))


def spoken(msg: str, said: str = "") -> str:
    """What's said out loud after doing something. A task: nothing. An answer you asked for, or something it needs from you: yes."""
    msg = plain(msg)
    ask = re.search(r"[^.!?]*\?", msg)
    if ask:                                      # hands-free: you must hear that it waits for you
        return brief(ask[0].strip(), 22)
    return brief(msg, 26) if QUESTION.search(said) or TALKING.search(said) and not ACTED.match(msg) else ""


def shown(msg: str, said: str = "") -> str:
    """The same on the screen: short after an action, complete after a question."""
    msg = plain(msg)
    msg = msg[:1].upper() + msg[1:]
    if QUESTION.search(said) or not ACTED.match(msg) or len(msg) <= 70 or "?" in msg:
        return msg
    return msg[:66].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"


def tier_for(route_tier: str, intent: str = "", text: str = "") -> str:
    from agent import MATH
    if TUTOR.search(text) or MATH.search(text):
        return "teach"
    if DETAIL.search(text) and not re.search(r"\b(explain|draw|circle)\b.*\b(this|that|button|screen|around)\b", text):
        return "teach"        # lessons, how-to guides and drawings get the smart model + whiteboard
    return "reasoning" if route_tier == "REASONING" else "light"


class Answer:
    """One model call. Starts fetching immediately; drawing waits until render() is called."""

    def __init__(self, llm, tier: str, text: str, shot_task, ui_task=None, history: str = ""):
        self.llm, self.tier, self.text, self.shot_task, self.ui_task = llm, tier, text, shot_task, ui_task
        self.ui = None
        self.history = history                 # conversation so far (memory.py)
        self.finished = self.sent_screen = False
        import winctl
        self.mouse = winctl.pointer()          # where it was when you asked
        self.on = None
        try:
            if self.mouse and hasattr(uia.READER, "under"):
                self.on = uia.READER.under(*self.mouse)
        except Exception:
            pass
        self.cmds = []                         # everything the AI answered, for the memory
        self.q: asyncio.Queue = asyncio.Queue()
        self.t_start = time.perf_counter()
        self.task = asyncio.ensure_future(self._fetch())

    async def _fetch(self):
        try:
            free = getattr(self.llm, "simple_answer", None)
            said = await free(self.text, self.tier, self.history) if free else None
            if said:                           # simple general question: answered free, nothing on screen was sent
                self.cmds.append({"op": "say", "text": said})
                await self.q.put(self.cmds[-1])
                self.finished = True
                return
            shot = await self.shot_task
            if not needs_screen(self.text, self.tier):
                from dataclasses import replace
                shot, self.ui_task = replace(shot, jpeg=b""), None   # general topic: your screen isn't sent
            self.ui = await _ui_result(self.ui_task)
            from agent import PRIVATE
            if shot.jpeg and self.ui and PRIVATE.search(self.ui.window or ""):
                from dataclasses import replace
                print("  (private-looking window in front: your screen was NOT sent)")
                shot, self.ui = replace(shot, jpeg=b""), None
                self.history += ("\n\nThe window in front looks private, so you can't see the screen. If the request is "
                                 "about the screen, say that briefly.")
            ui_text = self.ui.describe(shot, self.text) if self.ui else ""
            if self.ui and self.mouse:
                x, y = self.mouse
                under = [e for e in self.ui.elements if e.left <= x <= e.right and e.top <= y <= e.bottom]
                under.sort(key=lambda e: (e.right - e.left) * (e.bottom - e.top))
                norm = lambda px, py: (round((py - shot.top) / shot.height * 1000), round((px - shot.left) / shot.width * 1000))
                exact = await _ui_result(self.on) if self.on else None
                if exact and (exact.right - exact.left) * (exact.bottom - exact.top) < .25 * shot.width * shot.height:
                    a, b = norm(exact.left, exact.top), norm(exact.right, exact.bottom)
                    what = (f'EXACTLY on: {exact.kind} "{exact.name}"' + (f" ({exact.value})" if exact.value else "")
                            + f', box_2d {[*a, *b]}. Windows itself says so: trust this over the picture, the list and what was said before')
                    print(f'  MOUSE is on: {exact.kind} "{exact.name[:60]}"')
                elif under:
                    what = f'on: {under[0].kind} "{under[0].name[:60]}" (el {under[0].id})'
                else:
                    what = "on nothing in the list: look at the picture there"
                ui_text += (f"\n\nThe user's MOUSE POINTER is at {list(norm(x, y))}, {what}. "
                            '"this", "this button", "here", "what does this do" mean the thing under the mouse. '
                            "It moves: ignore what it was on in earlier questions. The glowing blue pointer in the picture is yours, not the user's.")
            if self.history:
                ui_text = self.history + ("\n\n" + ui_text if ui_text else "")
            self.sent_screen = bool(shot.jpeg)
            async for cmd in self.llm.stream(self.tier, self.text, shot, ui_text=ui_text):
                if cmd.get("op") != "growing":
                    self.cmds.append(cmd)
                await self.q.put(cmd)
            self.finished = True
        except asyncio.CancelledError:
            raise
        except RateLimited:
            await self.q.put({"op": "say", "text": "Gemini's free-tier limit was hit. Wait about a minute and try again."})
        except Exception as e:  # network, key, etc.
            msg = str(e)
            if "busy" not in msg:
                msg = "Couldn't reach the AI: " + msg[:160]
            await self.q.put({"op": "say", "text": msg})
        finally:
            await self.q.put(None)

    def cancel(self):
        self.task.cancel()

    async def render(self, bus, tentative: bool, on_first=None, voice=None, on_lesson=None):
        """Draws commands as they arrive. Returns (first_target, drawn_ids, shot, actions)."""
        try:
            shot = await self.shot_task
        except Exception:
            shot = None   # the error message is already queued by _fetch
        rid = next(_ids)
        says = 0
        first_target, ids, n, answered, actions = None, [], 0, False, []
        while True:
            cmd = await self.q.get()
            if cmd is None:
                break
            if cmd.get("op") == "model3d":              # tolerate a bare model
                cmd = {"op": "step", "say": cmd.get("say", ""), "model": cmd}
            if cmd.get("op") in ("lesson", "step", "close_lesson", "growing"):
                n += 1
                if on_first and n == 1:
                    on_first()
                if on_lesson:
                    await on_lesson(cmd)
                continue
            if cmd.get("op") in ACTION_OPS:
                act = resolve_action(cmd, self.ui, self.text)
                if act:
                    actions.append(act)
                    ops = action_preview(act, f"r{rid}-{n}")
                else:
                    ops = []
            else:
                ops = to_overlay(cmd, shot, f"r{rid}-{n}", tentative, self.ui) if shot or cmd.get("op") == "say" else []
            n += 1
            if not ops:
                continue
            if on_first and n == 1:
                on_first()
            for op in ops:
                if op["op"] == "answer":
                    op["append"] = answered
                    answered = True
                    if self.tier == "teach":
                        if voice:
                            voice.say(op["text"])
                    elif says >= 2:
                        continue                # quick answers: two short lines at most
                    else:
                        if voice and not says:
                            voice.say(brief(op["text"]))
                        says += 1
                if op["op"] == "answer":
                    print(f"  SAYS: {op['text'][:160]}")
                await bus.send(**op)
                if op.get("id"):
                    ids.append(op["id"])
            exact = bool(self.ui and self.ui.get(cmd.get("el")))
            if first_target is None and cmd.get("op") in TARGET_OPS and ops and not exact:
                first_target = _center(cmd, shot, self.ui)   # only estimated positions need the double-check
        if on_lesson:
            await on_lesson({"op": "_end"})
        return first_target, ids, shot, actions


async def correct(bus, llm, text: str, shot, first_target, tentative_ids, ui=None, log=print):
    """Background double-check by the reasoning model (optimistic layer, step 2-3)."""
    t = time.perf_counter()
    try:
        async for cmd in llm.stream("reasoning", text, shot,
                                    extra="\n\nReturn ONLY ONE line: the single point/box/circle for what the user wants.",
                                    ui_text=ui.describe(shot) if ui else ""):
            if cmd.get("op") not in TARGET_OPS:
                continue
            better = _center(cmd, shot, ui)
            if better is None:
                return
            dist = math.dist(better, first_target)
            ms = (time.perf_counter() - t) * 1000
            if dist <= 0.04 * shot.width:
                await bus.send("solid", ids=tentative_ids)
                log(f"  CHECK ✓ reasoning model agrees ({dist:.0f} px off) after {ms:.0f} ms -> solid")
            else:
                for i in tentative_ids:
                    await bus.send("erase", id=i)
                cid = f"fix{next(_ids)}"
                for op in to_overlay(cmd, shot, cid, False, ui):
                    if op["op"] != "answer":
                        await bus.send(**op)
                await bus.send("answer", text="Actually, it's here.", append=True)
                log(f"  CHECK ✗ corrected by {dist:.0f} px after {ms:.0f} ms")
            return
    except asyncio.CancelledError:
        raise
    except Exception as e:
        log(f"  (double-check skipped: {str(e)[:120]})")
        await bus.send("solid", ids=tentative_ids)


# ---------- actions: never done optimistically; only risky ones ask first (consent.py) ----------

ACTION_OPS = {"open", "click", "type", "do", "drawing", "scroll"}
CLAIM = re.compile(r"\b(?:(?:i(?:'ve| have|'m|'ll| will)? |got it,? |done,? |okay,? |sure,? )*(?:(?:just )?(?:moved|removed|deleted|erased|scrolled|typed|clicked|closed|opened|rotated|turned|moving|removing|scrolling|typing|"
                   r"clicking|closing|nudging|rotating|turning|erasing|deleting)))\b", re.I)


def empty_claim(cmds) -> bool:
    """It said it did something, but sent no command that does anything."""
    ops = {c.get("op") for c in cmds}
    return not ops & (ACTION_OPS | {"clear", "step", "lesson", "close_lesson"}) and any(
        c.get("op") == "say" and CLAIM.match(str(c.get("text", "")).strip()) for c in cmds)
SECRET_WORDS = ("password", "passcode", "pin", "card number", "cvv", "ssn", "security code")


def resolve_action(cmd, ui, goal=""):
    op = cmd.get("op")
    if op == "do":
        task = str(cmd.get("task", "")).strip()[:300]
        return {"op": "do", "task": task, "confirm": False, "say": ""} if task else None
    if op == "scroll":
        return {"op": "do", "task": f"scroll {'up' if cmd.get('dir') == 'up' else 'down'}", "confirm": False, "say": ""}
    if op == "drawing":
        return {"op": "drawing", "cmd": cmd, "confirm": False, "say": ""}
    if op == "open":
        app = str(cmd.get("app", "")).strip()
        return {"op": "open", "app": app, "confirm": False, "say": f"Opening {app}…"} if app else None
    el = ui.get(cmd.get("el")) if ui else None
    if not el:
        return None
    if op == "click":
        ask = consent.needs_yes(el.name, goal)
        return {"op": "click", "el": el, "confirm": ask,
                "say": f"Should I click \"{el.name}\"? Say yes or no." if ask else f"Clicking {el.name}"}
    if op == "type":
        text = str(cmd.get("text", ""))[:500]
        if el.password or any(w in el.name.lower() for w in SECRET_WORDS):
            return {"op": "refuse", "el": el, "confirm": False,
                    "say": "That looks like a password or payment box, so please type that yourself."}
        return {"op": "type", "el": el, "text": text, "confirm": False, "say": f"Typing in {el.name}"}
    return None


def action_preview(act, oid):
    ops = []
    el = act.get("el")
    if el:
        cx, cy = el.center
        ops.append({"op": "point", "x": cx, "y": cy, "label": el.name[:60], "space": "physical"})
        ops.append({"op": "box", "x": el.left - 6, "y": el.top - 6, "w": el.right - el.left + 12,
                    "h": el.bottom - el.top + 12, "space": "physical", "id": oid, "tentative": True})
    if act["op"] != "open" and act["confirm"]:   # for apps, the result ("Opened chrome.") is enough
        ops.append({"op": "answer", "text": act["say"], "ttl": 15000})
    return ops


async def _ui_result(ui_task):
    if ui_task is None:
        return None
    try:
        return await asyncio.wrap_future(ui_task) if not asyncio.isfuture(ui_task) else await ui_task
    except asyncio.CancelledError:
        if asyncio.current_task() and asyncio.current_task().cancelling():
            raise                              # you stopped it
        return None                            # only the look at the buttons was dropped: answer without it
    except Exception:
        return None


# ---------- conversion: Gemini's 0-1000 coordinates -> overlay commands in screen pixels ----------

def _clamp(v):
    try:
        return max(0.0, min(1000.0, float(v)))
    except (TypeError, ValueError):
        return None


def _box(cmd, shot, ui=None):
    el = ui.get(cmd.get("el")) if ui and cmd.get("el") is not None else None
    if el:   # exact position straight from Windows
        return el.left, el.top, el.right, el.bottom
    b = cmd.get("box_2d")
    if not (isinstance(b, list) and len(b) == 4):
        return None
    ymin, xmin, ymax, xmax = (_clamp(v) for v in b)
    if None in (ymin, xmin, ymax, xmax):
        return None
    x0, y0 = shot.to_screen(min(ymin, ymax), min(xmin, xmax))
    x1, y1 = shot.to_screen(max(ymin, ymax), max(xmin, xmax))
    return x0, y0, x1, y1


def _center(cmd, shot, ui=None):
    b = _box(cmd, shot, ui)
    return None if b is None else ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _pt(p, shot):
    if not (isinstance(p, list) and len(p) == 2):
        return None
    y, x = _clamp(p[0]), _clamp(p[1])
    return None if None in (y, x) else shot.to_screen(y, x)


def to_overlay(cmd, shot, oid, tentative, ui=None):
    op = cmd.get("op")
    exact = bool(ui and ui.get(cmd.get("el")))
    base = {"space": "physical", "id": oid, "tentative": tentative and not exact, "ttl": 14000}      # pointing marks fade by themselves
    if op in ("point", "circle", "box"):
        b = _box(cmd, shot, ui)
        if b is None:
            return []
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if op == "point":
            return [{"op": "point", "x": cx, "y": cy, "label": str(cmd.get("label", ""))[:80], "space": "physical"}]
        if op == "circle":
            return [{**base, "op": "circle", "x": cx, "y": cy, "r": max(x1 - x0, y1 - y0) / 2 + 12}]
        return [{**base, "op": "box", "x": x0 - 6, "y": y0 - 6, "w": x1 - x0 + 12, "h": y1 - y0 + 12}]
    if op == "arrow":
        a, b = _pt(cmd.get("from"), shot), _pt(cmd.get("to"), shot)
        if not (a and b):
            return []
        return [{**base, "op": "arrow", "x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1]}]
    if op == "path":
        pts = [p for p in (_pt(p, shot) for p in (cmd.get("points") or [])[:60]) if p]
        return [{**base, "op": "path", "points": [[x, y] for x, y in pts]}] if len(pts) >= 2 else []
    if op == "clear":
        return [{"op": "clear"}]
    if op == "label":
        a = _pt(cmd.get("at"), shot)
        if not a or not cmd.get("text"):
            return []
        return [{**base, "op": "text", "x": a[0], "y": a[1], "text": str(cmd["text"])[:80]}]
    if op == "say":
        return [{"op": "answer", "text": str(cmd.get("text", ""))[:400], "ttl": 20000}]
    if op == "needs_action":
        return [{"op": "answer", "ttl": 20000, "text": str(cmd.get("text", ""))[:300]}]
    return []
