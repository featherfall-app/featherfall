"""Lessons and courses on a whiteboard: the AI draws animated SVG sketches step by step,
Featherfall narrates each step (offline voice) and moves on by itself, like a teacher at a board.

Say "next", "back", "repeat", "pause", "continue" or "close" at any time (no wake word needed during a lesson).
SVGs are shown as images, so any script inside them can never run: drawings only.
"""
import asyncio
import re
import time

COMMANDS = {
    "next": "next", "next step": "next", "go on": "next", "skip": "next",
    "back": "back", "go back": "back", "previous": "back", "previous step": "back",
    "repeat": "repeat", "say that again": "repeat", "again": "repeat",
    "pause": "pause", "wait": "pause", "hold on": "pause", "stop": "pause",
    "continue": "resume", "resume": "resume", "play": "resume", "keep going": "resume",
    "close": "close", "close lesson": "close", "end lesson": "close", "stop lesson": "close", "exit": "close",
}
MAX_SVG = 150_000


def clean_svg(svg: str) -> str | None:
    """Keep only a single <svg> drawing, without scripts, event handlers or outside links."""
    if not isinstance(svg, str):
        return None
    m = re.search(r"<svg[\s\S]*</svg>", svg)
    if not m:
        return None
    s = m.group(0)[:MAX_SVG]
    s = re.sub(r"<script[\s\S]*?</script>", "", s, flags=re.I)
    s = re.sub(r"<foreignObject[\s\S]*?</foreignObject>", "", s, flags=re.I)
    s = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", s, flags=re.I)
    s = re.sub(r"(href\s*=\s*)(\"|')(?!#)[^\"']*(\2)", r"\1\2#\3", s, flags=re.I)
    if "xmlns=" not in s[:200]:
        s = s.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return s


class Lesson:
    def __init__(self, bus, voice=None):
        self.bus, self.voice = bus, voice
        self.title, self.steps, self.idx = "", [], -1
        self.paused, self.closed, self.finished_stream = False, False, False
        self._advance = None
        self.previewing = False                  # part of the next step is already on screen

    @property
    def active(self) -> bool:
        return not self.closed and bool(self.title or self.steps)

    async def start(self, title: str):
        self.title = str(title)[:80]
        await self.bus.send("board", title=self.title)

    async def add(self, step: dict):
        svg = clean_svg(step.get("svg", ""))
        say = str(step.get("say", ""))[:600]
        model = step.get("model") if isinstance(step.get("model"), dict) and step["model"].get("parts") else None
        focus = step.get("focus")
        if focus and not model:                  # "this is the rotor": same object, one part lit up
            base = next((s for s in reversed(self.steps) if s.get("model")), None)
            if base:
                model = {**base["model"], "focus": focus}
        if not (svg or say or model):
            return
        if say and not svg and not model and self.steps and self.steps[-1].get("model"):
            model, focus = {**self.steps[-1]["model"], "focus": []}, True      # only words: what's on the screen stays
        self.steps.append({"svg": svg, "say": say, "model": model, "src": step.get("src"), "focus": bool(focus)})
        if self.idx == -1 or (self._advance is None and self.idx == len(self.steps) - 2 and not self.paused):
            await self.show(len(self.steps) - 1)     # first step, or the board was waiting for this one

    async def growing(self, cmd: dict):
        """The next drawing is still being written: show what's there already, if the screen is free for it."""
        if self.closed or self.paused or not (self.idx == -1 or (self._advance is None and self.idx == len(self.steps) - 1)):
            return
        extra = {"model": {**cmd["model"], "spin": False}, "keep": self.previewing} if cmd.get("model") else {}
        self.previewing = True
        await self.bus.send("board_step", svg=cmd.get("svg") or "", say="", n=self.idx + 2, total=0, **extra)

    def extend(self):
        """New steps for what's already on screen: show them right away, even if it was paused or still talking."""
        self.finished_stream, self.paused = False, False
        if self._advance:
            self._advance.cancel()
        self._advance = None
        self.idx = len(self.steps) - 1

    async def done_streaming(self):
        self.finished_stream = True
        await self._update_counter()

    async def _update_counter(self):
        total = len(self.steps) if self.finished_stream else 0
        await self.bus.send("board_step", n=self.idx + 1, total=total, update_only=True)

    async def show(self, i: int):
        if self.closed or not (0 <= i < len(self.steps)):
            return
        self.idx = i
        step = self.steps[i]
        total = len(self.steps) if self.finished_stream else 0
        extra = {"model": step["model"], "keep": self.previewing or step.get("focus", False)} if step.get("model") else {}
        svg = step["svg"] or ""
        if self.previewing and svg:
            from kit import still
            svg = still(svg)                     # it's already drawn: don't make it start over
        self.previewing = False
        await self.bus.send("board_step", svg=svg, say=step["say"], n=i + 1, total=total, **extra)
        if self.voice:
            self.voice.stop()
            self.voice.say(step["say"])
        if self._advance:
            self._advance.cancel()
        self._advance = asyncio.ensure_future(self._auto_next(i))

    async def _auto_next(self, i):
        """Move on when the narration ends (plus a short pause to look at the drawing)."""
        try:
            if self.voice and not self.voice.error and not getattr(self.voice, "hush", False):
                await asyncio.sleep(0.3)
                while self.voice.speaking:
                    await asyncio.sleep(0.1)
            else:
                await asyncio.sleep(2.0 + len(self.steps[i]["say"]) * 0.06)   # reading time
            await asyncio.sleep(1.5)
            while self.paused:
                await asyncio.sleep(0.2)
            self._advance = None
            if self.closed or self.idx != i:
                return
            if i + 1 < len(self.steps):
                await self.show(i + 1)
            elif self.finished_stream:
                await self.bus.send("board_step", n=i + 1, total=len(self.steps), update_only=True,
                                    hint="")
        except asyncio.CancelledError:
            pass

    @property
    def model(self):
        """The 3D object on screen now, if any."""
        return self.steps[self.idx].get("model") if self.active and 0 <= self.idx < len(self.steps) else None

    def match_command(self, text: str):
        from predictor import clean
        t = clean(re.sub(r"[^a-z' ]", " ", text.lower())).strip()
        t = re.sub(r"^(featherfall|feather fall)\s+", "", t)
        if t in COMMANDS:
            return COMMANDS[t]
        words = t.split()
        if not words or len(words) > 10:
            return None
        if re.search(r"\b(tab|window|app|notepad|chrome|browser|file|page|video|word|excel|program)\b", t):
            return None                     # that's about Windows, not the lesson
        if re.search(r"\b(open|click|type|draw|teach|explain|what|why|how)\b", t):
            return None                     # that's a new request, not a lesson control
        # natural phrasing: "remove this screen", "close the board", "get rid of this", "hide it"
        if re.search(r"\b(close|remove|hide|dismiss|exit|quit|get rid|clear|end|done|finish|stop the lesson|go away)\b", t):
            return "close"
        if re.search(r"\b(pause|wait|hold on|stop)\b", t):
            return "pause"
        if re.search(r"\b(back|previous|before)\b", t):
            return "back"
        if re.search(r"\b(repeat|again)\b", t):
            return "repeat"
        if re.search(r"\b(next|skip|go on|move on)\b", t):
            return "next"
        if re.search(r"\b(continue|resume|keep going)\b", t):
            return "resume"
        return None

    async def command(self, cmd: str) -> str:
        if cmd == "next":
            self.paused = False
            if self.idx + 1 < len(self.steps):
                await self.show(self.idx + 1)
            return "next step"
        if cmd == "back":
            self.paused = False
            await self.show(max(0, self.idx - 1))
            return "previous step"
        if cmd == "repeat":
            self.paused = False
            await self.show(self.idx)
            return "repeating"
        if cmd == "pause":
            self.paused = True
            if self.voice:
                self.voice.stop()
            await self.bus.send("board_step", n=self.idx + 1, total=len(self.steps) if self.finished_stream else 0,
                                update_only=True, hint='Paused. Say "continue".')
            return "paused"
        if cmd == "resume":
            self.paused = False
            await self.show(self.idx)
            return "continuing"
        if cmd == "close":
            await self.close()
            return "lesson closed"
        return ""

    async def close(self):
        self.closed = True
        if self._advance:
            self._advance.cancel()
        if self.voice:
            self.voice.stop()
        await self.bus.send("board_close")
        await self.bus.send("model_close")
