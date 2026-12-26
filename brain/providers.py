"""Chooses which AI answers each request, and switches instantly when one is busy.

Default when you have both keys (speed first, cheap where it doesn't matter):
  simple general questions        free open models on Groq (quick.py, only with a GROQ_API_KEY) -> Claude Haiku
  light     (quick requests)          Claude Haiku   -> Gemini flash-lite (free backup)
  reasoning (confusing requests)      Claude Haiku   -> Gemini  (FEATHERFALL_REASONING=sonnet for Sonnet)
  teach     (lessons, drawings)       Claude Haiku draws with the ready-made kit -> each step is checked ->
                                      Claude Sonnet takes over only from the step that failed -> Gemini
Sonnet costs about 20x more, so it's also limited to $0.20 a day (FEATHERFALL_DAILY to change; 0 = never use it).
FEATHERFALL_DRAW=sonnet always starts with Sonnet.
Set FEATHERFALL_PREFER=gemini to try free Gemini first for quick requests (saves money, more "busy" waits).
"""
import asyncio
import datetime
import json
import os
import re
import time
from pathlib import Path

LOG = Path(__file__).parent / "featherfall_errors.log"
SPEND = Path(__file__).parent / "spend.json"
STALL = float(os.environ.get("FEATHERFALL_STALL", "5"))      # seconds of complete silence = the connection or the model is stuck
LONGEST = 25.0                                            # seconds for the first finished step, even when it's still writing


def log_error(where, err):
    """Every AI failure, with full details, so problems can be diagnosed."""
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {where}: {type(err).__name__}: {err}\n"
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass

GEMINI_TIER = {"light": "light", "reasoning": "reasoning", "teach": "reasoning"}
# Confusing requests ("reasoning") use fast Haiku too: it's ~3x quicker than Sonnet and good enough to
# work out what you meant. Sonnet is kept for teaching and drawing. FEATHERFALL_REASONING=sonnet to change it.
CLAUDE_TIER = {"light": "light",
               "reasoning": "smart" if os.environ.get("FEATHERFALL_REASONING", "").lower() == "sonnet" else "light",
               "teach": "smart"}


class Router:
    def __init__(self, claude=None, gemini=None, quick=None):
        self.claude, self.gemini, self.quick = claude, gemini, quick
        self.models, self.chains = {}, {}
        self.last_model, self.last_cost = None, 0.0
        self.on_busy = None

    @property
    def spent(self):
        return self.claude.spent if self.claude else 0.0

    async def start(self):
        notes = []
        for name in ("claude", "gemini", "quick"):
            p = getattr(self, name)
            if not p:
                continue
            try:
                await p.start()
            except Exception as e:
                notes.append(f"{name} off: {e}")
                setattr(self, name, None)
        if not (self.claude or self.gemini):
            raise RuntimeError("; ".join(notes) or "no AI keys")
        if self.gemini and self.claude:
            self.gemini.busy_retries = 1   # Claude takes over instead of waiting on Google
        prefer_gemini = os.environ.get("FEATHERFALL_PREFER", "").lower() == "gemini"
        for tier in ("light", "reasoning", "teach"):
            chain = []
            if self.claude:
                chain.append(("claude", self.claude.models[CLAUDE_TIER[tier]]))
            if self.gemini:
                g = ("gemini", self.gemini.models[GEMINI_TIER[tier]])
                if tier == "light" and prefer_gemini:
                    chain.insert(0, g)
                else:
                    chain.append(g)
            if tier == "teach" and self.claude and self.claude.models["light"] != self.claude.models["smart"]:
                chain.insert(1 if os.environ.get("FEATHERFALL_DRAW", "").lower() == "sonnet" else 0, ("claude", self.claude.models["light"]))
            self.chains[tier] = chain
            self.models[tier] = chain[0][1]
        for n in notes:
            print(f"({n})")
        return self.models

    async def keep_warm(self):
        await asyncio.gather(*(p.keep_warm() for p in (self.claude, self.gemini, self.quick) if p))

    async def simple_answer(self, text, tier, history=""):
        """Free answer to a simple general question, or None if Claude should do it. Nothing but the question is sent."""
        from quick import simple
        if not self.quick or not simple(text, tier, history):
            return None
        said = await self.quick.answer(text)
        if said:
            self.last_model, self.last_cost = self.quick.last_model, 0.0
        return said

    async def simple_command(self, text):
        """An unusual wording -> one known, harmless Windows command. Free; only your words are sent. None = autopilot."""
        return await self.quick.command(text) if self.quick else None

    async def stream(self, tier, request, shot, extra="", ui_text=""):
        tier = tier if tier in self.chains else "light"
        if tier == "teach":
            async for cmd in self._teach(request, shot, extra, ui_text):
                yield cmd
            return
        last_err = None
        for i, (provider, model) in enumerate(self.chains[tier]):
            started = False
            try:
                if provider == "claude":
                    gen = self.claude.stream(model, request, shot, extra, ui_text)
                else:
                    gen = self.gemini.stream(GEMINI_TIER[tier], request, shot, extra, ui_text, model=model)
                async for cmd in gen:
                    if not started:
                        started = True
                        self.last_model = getattr(self.claude if provider == "claude" else self.gemini,
                                                  "last_model", model)
                    yield cmd
                self.last_cost = self.claude.last_cost if provider == "claude" else 0.0
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if started:
                    raise
                last_err = e
                log_error(f"{provider}/{model}", e)
                print(f"  ({model} failed: {type(e).__name__}: {str(e)[:160]})")
                nxt = self.chains[tier][i + 1] if i + 1 < len(self.chains[tier]) else None
                if nxt:
                    print(f"  (switching to {nxt[1]})")
                    if self.on_busy:
                        await self.on_busy(nxt[1])
        raise last_err or RuntimeError("no model answered")

    # ---------- drawing: cheap model first, every step checked, stronger model only when it struggles ----------

    def _strong_today(self, add=0.0) -> float:
        """What the expensive model cost today (USD)."""
        day = datetime.date.today().isoformat()
        try:
            d = json.loads(SPEND.read_text())
        except Exception:
            d = {}
        used = (d.get("strong", 0.0) if d.get("day") == day else 0.0) + add
        if add:
            try:
                SPEND.write_text(json.dumps({"day": day, "strong": round(used, 5)}))
            except Exception:
                pass
        return used

    async def _teach(self, request, shot, extra, ui_text):
        from kit import Struggle, expand, growing
        from llm import TUTOR_EXTRA, visual_prompt
        extra += visual_prompt() + (TUTOR_EXTRA if "[TUTOR]" in ui_text else "")
        chain = list(self.chains["teach"])
        smart = self.claude.models["smart"] if self.claude else None
        if "[STRONG]" in ui_text:              # hard to check, or you didn't like the last one: start with the strong model
            chain.sort(key=lambda c: c[1] != smart)
        limit = float(os.environ.get("FEATHERFALL_DAILY", "0.20"))
        if smart and smart != self.claude.models["light"] and self._strong_today() >= limit:
            chain = [c for c in chain if c[1] != smart] or chain
        wrong_ok = bool(re.search(r"\b(wrong|mistake|incorrect|error|trick)\b", request))
        begun, said, answered, err, cost0, retried = False, [], False, None, self.spent, False
        for n, (provider, model) in enumerate(chain):
            src = self.claude if provider == "claude" else self.gemini
            note, before, t0 = ui_text, self.spent, time.monotonic()
            if said:
                note += ("\n\nThese steps are ALREADY on screen, continue right after them with the next step (no lesson line):\n"
                         + "\n".join(f"- {s}" for s in said))
            elif isinstance(err, Struggle):
                note += f"\n\n(A first attempt was rejected: {err}. Draw it carefully.)"
            gen = src.stream(model, request, shot, extra, note) if provider == "claude" else \
                src.stream("reasoning", request, shot, extra, note, model=model)
            try:
                try:
                    while True:
                        try:
                            cmd = await asyncio.wait_for(gen.__anext__(), STALL)
                        except StopAsyncIteration:
                            break
                        op = cmd.get("op")
                        if op == "alive":                # writing something big: fine, as long as it doesn't take forever
                            if not said and time.monotonic() - t0 > LONGEST:
                                raise Struggle(f"no finished step in {LONGEST:.0f} s")
                            continue
                        if op == "lesson":
                            if begun:
                                continue
                            begun = True
                        elif op == "growing":
                            cmd = growing(cmd)
                            if cmd:
                                yield cmd
                            continue
                        elif op in ("step", "model3d"):
                            cmd = expand({**cmd, "model": cmd} if op == "model3d" else cmd, wrong_ok)
                            said.append(cmd["say"] or "(drawing)")
                        elif op == "say" and said:
                            continue
                        else:
                            answered = True
                        self.last_model = getattr(src, "last_model", None) or model
                        yield cmd
                    if getattr(src, "cut_off", False) and len(said) < 3:
                        raise Struggle("ran out of room")
                    if not said and not answered:
                        raise Struggle("drew nothing")
                finally:
                    await gen.aclose()
                    if model == smart:
                        self._strong_today(self.spent - before)
                self.last_cost = self.spent - cost0
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                silent = isinstance(e, TimeoutError)
                err = Struggle(f"no answer for {STALL:.0f} s") if silent else e
                if silent and not retried and not said:              # the line was dead, not the model dumb: same cheap model once more
                    retried = True
                    chain.insert(n + 1, (provider, model))
                log_error(f"{provider}/{model}", err)
                nxt = chain[n + 1][1] if n + 1 < len(chain) else None
                print(f"  ({model} struggled: {str(err)[:140]}" + (f" -> {nxt} takes over at step {len(said) + 1})" if nxt else ")"))
                if nxt and self.on_busy and not isinstance(err, Struggle):
                    await self.on_busy(nxt)
        self.last_cost = self.spent - cost0
        if not said:
            raise RuntimeError(f"I couldn't draw that properly ({str(err)[:100]}). Try asking in a simpler way.")
