"""Free, very fast help from open models on Groq, for jobs that don't need your screen:

  plan()     whole tasks in your apps: Qwen thinks, then plans every step. This one does see the names of the buttons
             and the text on your screen (never private-looking windows, never a picture). Claude checks the result.
  answer()   simple general questions ("what is gravity")
  command()  Windows commands said in an unusual way ("get me something to listen to jazz with") -> one known command,
             which Featherfall then does itself. It can only pick from COMMANDS, so it can never delete, send, buy or type.

For answer() and command() only your words are sent: no screenshot, no window text, no conversation.
think() (mind.py) also gets the last few sentences, what was done, the last file's name and window titles (never private-looking ones).
Anything about your screen, your PC, earlier talk or today's news goes to Claude as before.
If Groq is unsure, slow, busy or out of free tokens, Claude answers instead, without you noticing.

Turn it on with a free key from console.groq.com:   setx GROQ_API_KEY "your-key"
Without that key nothing changes. FEATHERFALL_QUICK=0 switches it off. FEATHERFALL_GROQ_MODELS="a,b" picks the models.
"""
import asyncio
import json
import os
import re
import time

import httpx

API = os.environ.get("FEATHERFALL_GROQ_URL", "https://api.groq.com/openai/v1")
# Each model has its own free daily allowance, so the second one takes over when the first is used up.
MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
PATIENCE = float(os.environ.get("FEATHERFALL_QUICK_WAIT", "2.0"))      # seconds before Claude takes over

TASK_WAIT = float(os.environ.get("FEATHERFALL_TASK_WAIT", "3"))         # seconds a task may wait for free tokens
THINK = os.environ.get("FEATHERFALL_TASK_THINKING", "low")             # none, low, medium or high: more = more careful and slower


class NotNow(Exception):
    """The free model can't take this task right now: Claude does it."""


SYSTEM = ("You answer simple general-knowledge questions out loud for a voice assistant. "
          "Reply with the answer only: one or two short, plain sentences, under 40 words, the first one under 18 words. "
          "No markdown, no lists, no greeting. The words come from speech recognition, so allow for a misheard word. "
          "Reply with exactly PASS, and nothing else, if ANY of these is true: you don't know the answer (well-known facts, "
          "also about the human body, animals, history or science, are fine: just answer); "
          "the question is incomplete or depends on something said before; it is about the user's screen, computer, files or "
          "something personal; it asks you to do, open, draw or show something; it needs today's information; "
          "it needs a calculation or several steps of maths.")

ASKS = re.compile(r"^(?:(?:hey|okay|ok|so|um+|uh+|and|well|please|featherfall|can you|could you|just)[ ,]+)*"
                  r"(?:what|what's|whats|who|who's|when|why|how (?:many|much|long|far|big|old|tall|fast|does|do|did|is|are|was)|"
                  r"which|define|translate|tell me (?:about|what|who|why|how)|"
                  r"is|are|was|were|does|did)\b", re.I)
NEEDS_MORE = re.compile(
    r"\b(it|its|it's|this|that|that's|these|those|they|them|he|she|his|her|here|there|one|ones|"               # points at something
    r"i|i'm|my|mine|me an?|we|our|us|you|your|you're|featherfall|again|instead|else|earlier|before|last|next|previous|same|other|"
    r"screen|app|apps|button|window|windows|tab|page|menu|click|mouse|cursor|file|files|folder|desktop|laptop|computer|"
    r"excel|word|onenote|notepad|chrome|edge|settings|browser|video|song|music|volume|email|message|password|"
    r"today|tonight|tomorrow|yesterday|now|current|currently|latest|recent|news|weather|temperature outside|price|cost|stock|"
    r"score|the time|time is|date|still|president|prime minister|ceo|"                                                  # changes over time
    r"open|close|play|pause|draw|sketch|show|point|circle|write|type|make|create|remove|delete|move|search|google|"
    r"dose|dosage|medicine|pills?|suicide|kill|hurt)\b", re.I)                                                  # care needed: Claude
# Everything the free model may choose. Each one is harmless and easy to undo.
COMMANDS = re.compile(
    r"open (?!.*(?:powershell|terminal|command prompt|cmd|registry))[\w .+&'-]{2,40}|play [\w ,.&'-]{2,60}|search (?:youtube )?for [\w ,.&'+-]{2,80}|"
    r"make a folder called [\w -]{1,40} on (?:desktop|documents|downloads|pictures)|scroll (?:up|down)|take a screenshot|"
    r"(?:maximize|minimize) window|put the window on the (?:left|right)|show desktop|new tab|close tab|reopen tab|next tab|previous tab|"
    r"refresh|go back|go forward|volume up|volume down|mute|pause|next song|previous song|full screen|zoom in|zoom out")
TO_COMMAND = """You turn what someone said to their Windows PC into ONE command from this list. Reply with the command only, in lower case.
open <app or website name> | play <song, artist or topic> | search for <words> | search youtube for <words> |
make a folder called <name> on <desktop/documents/downloads/pictures> | maximize window | minimize window |
put the window on the left | put the window on the right | show desktop | new tab | close tab | reopen tab | next tab | previous tab |
refresh | go back | go forward | scroll up | scroll down | volume up | volume down | mute | pause | next song | previous song |
full screen | zoom in | zoom out | take a screenshot
Reply with exactly PASS if no single command does ALL of what they asked, if you would have to see the screen, if they are only
talking and not asking, or if you are not sure. A wrong command is much worse than PASS.
Examples: "i need the thing for spreadsheets" -> open excel. "it's way too loud in here" -> volume down.
"turn on night light" -> PASS. "reply to sam" -> PASS. "open my homework file" -> PASS. "mute it and open word" -> PASS."""
NEEDS_EYES = re.compile(
    r"\b(click|tap|press|select|choose|button|link|icon|type|write|fill|enter|paste|reply|send|email|message|text|call|post|"
    r"delete|remove|erase|buy|order|pay|install|uninstall|download|upload|save|rename|move|copy|file|document|"
    r"sign|log|password|settings?|turn (?:on|off)|enable|disable|and|then|first|second|third|fourth|fifth|draw|drawing|cube)\b", re.I)


def blind_task(text: str) -> bool:
    """One Windows command that can be understood without seeing the screen."""
    return 2 <= len(text.split()) <= 16 and not NEEDS_EYES.search(text)


UNSURE = re.compile(r"\bPASS\b|\b(?:i'?m not sure|i don'?t (?:know|have)|i can(?:'t|not)|as an ai|unclear)\b", re.I)


def simple(text: str, tier: str, history: str = "") -> bool:
    """A general question that makes sense on its own, so no screen and no earlier talk is needed."""
    words = text.split()
    return (tier != "teach" and (3 if words[:1] != ["define"] else 2) <= len(words) <= 25 and bool(ASKS.search(text.strip())) and not NEEDS_MORE.search(text)
            and "[TUTOR]" not in history and "On screen now:" not in history)      # a lesson is up: probably about that


def tidy(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"[*_`#]+", "", text)).strip()


class Quick:
    def __init__(self, key: str | None = None):
        self.key = key or os.environ.get("GROQ_API_KEY", "")
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(10, connect=3), limits=httpx.Limits(keepalive_expiry=300),
                                      headers={"Authorization": f"Bearer {self.key}"})
        self.models, self.rest = [], {}        # rest: model -> when its free allowance is back
        self.plain = set()                     # models that refused the "think less" setting
        self.answers = self.passed = self.tokens = 0
        self.last_model, self.why = None, ""
        self.planned_by = ""
        self.task_try = 0                      # which thinking setting the task model accepts

    async def start(self):
        r = await self.http.get(f"{API}/models")
        if r.status_code in (401, 403):
            raise RuntimeError(f"Groq rejected the API key ({r.status_code}). Check GROQ_API_KEY.")
        r.raise_for_status()
        have = {m.get("id") for m in r.json().get("data", [])}
        wanted = [m.strip() for m in os.environ.get("FEATHERFALL_GROQ_MODELS", "").split(",") if m.strip()] or MODELS
        self.models = [m for m in wanted if m in have]
        if not self.models:
            raise RuntimeError("none of the free Groq models Featherfall knows are available")
        return self.models

    async def keep_warm(self):
        while True:
            await asyncio.sleep(240)
            try:
                await self.http.get(f"{API}/models")
            except Exception:
                pass

    async def command(self, text: str) -> str | None:
        """The one known command this means, or None: then Claude's autopilot takes over."""
        said = (await self.answer(text, TO_COMMAND) or "").lower().strip(" .\"'")
        return said if COMMANDS.fullmatch(said) else None

    async def answer(self, text: str, system: str = SYSTEM) -> str | None:
        """The answer, or None: then Claude should do it."""
        try:
            said = await asyncio.wait_for(self._answer(text, system), PATIENCE)
        except TimeoutError:
            said, why = None, f"no answer in {PATIENCE:.0f} s"
        except Exception as e:
            said, why = None, f"{type(e).__name__}: {str(e)[:120]}"
        else:
            why = self.why or "out of free tokens"
        if said:
            self.answers += 1
            return said
        self.passed += 1
        print(f"  (free model passed: {why} -> Claude answers)")
        return None

    # ---------- whole tasks: slower, but it thinks before it acts ----------
    @property
    def task_model(self):
        """The free model that plans tasks in your apps, or None. FEATHERFALL_TASKS=claude gives that job back to Claude."""
        want = os.environ.get("FEATHERFALL_TASKS", "qwen").lower()
        return next((m for m in self.models if want in m), None)

    def room(self) -> bool:
        """Is there free allowance left right now?"""
        return any(self.rest.get(m, 0) <= time.monotonic() for m in self.models)

    async def think(self, system, prompt, room=900) -> str:
        """One short, careful reply (mind.py). Raises NotNow when no free model has room."""
        for model in self.models:
            if self.rest.get(model, 0) > time.monotonic():
                continue
            r = await self._post(model, prompt, system, room)
            if r.status_code == 429:
                self._pause(model, r)
                continue
            if r.status_code >= 400:
                raise NotNow(f"error {r.status_code}")
            d = r.json()
            self.tokens += (d.get("usage") or {}).get("total_tokens", 0)
            self.last_model = model
            return ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        raise NotNow("free models are resting")

    def _pause(self, model, r):
        try:
            wait = float(r.headers.get("retry-after", 20))
        except ValueError:
            wait = 20.0
        self.rest[model] = time.monotonic() + wait

    async def plan(self, system, prompt, wait=TASK_WAIT):
        """Yields the steps of a task as they arrive. Raises NotNow when Claude should do it instead."""
        from llm import ObjectStream
        model, t0 = self.task_model, time.monotonic()
        if (len(system) + len(prompt)) / 3.6 > 7300:
            raise NotNow("too long for the free models")
        spare = next((m for m in self.models if m != model), None)      # it has its own free allowance
        if spare and self.rest.get(model, 0) - t0 > wait and self.rest.get(spare, 0) <= t0:
            model = spare
        self.planned_by = model
        body = {"model": model, "temperature": 0.1, "max_completion_tokens": 2600, "stream": True,
                "stream_options": {"include_usage": True},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        extra = [{"reasoning_effort": THINK, "reasoning_format": "hidden"}, {"reasoning_effort": THINK}, {}]
        while True:
            pause = self.rest.get(model, 0) - time.monotonic()
            if pause > 0:                                  # the free plan has a limit per minute: a short wait is fine here
                if pause > wait - (time.monotonic() - t0):
                    raise NotNow(f"free limit, back in {pause:.0f} s")
                print(f"    (waiting {pause:.0f} s for free tokens)")
                await asyncio.sleep(pause + .1)
            objs, raw, got, problem = ObjectStream(), [], False, None
            async with self.http.stream("POST", f"{API}/chat/completions", json={**body, **extra[self.task_try]},
                                        timeout=httpx.Timeout(20, connect=3)) as r:
                if r.status_code == 429:
                    self._pause(model, r)
                    if spare and spare != model and self.rest.get(spare, 0) <= time.monotonic() and self.rest[model] - time.monotonic() > 1:
                        model = self.planned_by = body["model"] = spare
                    continue
                if r.status_code == 400 and self.task_try < len(extra) - 1:
                    self.task_try += 1                     # it doesn't accept that thinking setting
                    continue
                if r.status_code >= 400:
                    raise NotNow(f"error {r.status_code}: {(await r.aread()).decode(errors='replace')[:140]}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:") or line.strip() == "data: [DONE]":
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except json.JSONDecodeError:
                        continue
                    self.tokens += ((ev.get("usage") or (ev.get("x_groq") or {}).get("usage")) or {}).get("total_tokens", 0)
                    for ch in ev.get("choices") or []:
                        text = (ch.get("delta") or {}).get("content") or ""
                        raw.append(text)
                        if "<think>" in "".join(raw) and "</think>" not in "".join(raw):
                            continue                       # thinking out loud isn't a step
                        if "</think>" in text:
                            text = text.split("</think>")[-1]
                        for cmd in objs.feed(text):
                            got = True
                            yield cmd
                        if ch.get("finish_reason") == "length":
                            problem = "ran out of room"
            if not got:
                raise NotNow(problem or "no plan came back")
            return

    async def _answer(self, text, system):
        self.why = ""
        for model in self.models:
            if self.rest.get(model, 0) > time.monotonic():
                continue
            r = await self._post(model, text, system)
            if r.status_code == 429:                       # free allowance used up: skip it until it's back
                try:
                    wait = float(r.headers.get("retry-after", 30))
                except ValueError:
                    wait = 30.0
                self.rest[model] = time.monotonic() + wait
                print(f"  ({model}: free limit reached, back in {wait / 60:.0f} min)" if wait >= 60 else f"  ({model}: free limit, {wait:.0f} s)")
                continue
            if r.status_code in (404, 500, 502, 503):
                self.rest[model] = time.monotonic() + (86400 if r.status_code == 404 else 30)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"Groq error {r.status_code}: {r.text[:160]}")
            d = r.json()
            self.tokens += (d.get("usage") or {}).get("total_tokens", 0)
            choice = (d.get("choices") or [{}])[0]
            said = tidy((choice.get("message") or {}).get("content"))
            if not said or choice.get("finish_reason") == "length" or UNSURE.search(said) or len(said) > 400:
                self.why = f"{model.split('/')[-1]} said '{said[:40]}'" if said else f"{model.split('/')[-1]} ran out of room"
                if system is SYSTEM:
                    continue                 # the other free model may know it
                return None
            self.last_model = model
            return said
        return None

    async def _post(self, model, text, system, room=900):
        body = {"model": model, "temperature": 0.2, "max_completion_tokens": room,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]}
        if model not in self.plain:
            r = await self.http.post(f"{API}/chat/completions",
                                     json={**body, "reasoning_effort": "none" if "qwen" in model else "low"})
            if r.status_code != 400:
                return r
            self.plain.add(model)
        return await self.http.post(f"{API}/chat/completions", json=body)
