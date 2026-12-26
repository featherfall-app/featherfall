"""Claude (Anthropic API), tuned for speed and cost.

- Picks the newest Haiku (fast, very cheap) and the newest Sonnet (smart) your key can use.
- Streams the answer; each command is drawn the moment it arrives.
- Prompt caching: the long instructions are marked cacheable, so repeats cost a fraction.
- Tracks cost per request (estimate) so you always know what Featherfall spends.
Override models with FEATHERFALL_CLAUDE_LIGHT / FEATHERFALL_CLAUDE_SMART.
"""
import base64
import json
import os
import re
import time

import httpx

from llm import SYSTEM, ObjectStream, RateLimited, _log_raw

API = os.environ.get("FEATHERFALL_CLAUDE_URL", "https://api.anthropic.com")
VERSION = "2023-06-01"
SENT = {"marks": set(), "to": {}}          # the pictures of this session: how many went to which model

# USD per million tokens (input, output). Estimates for the cost display; check the official pricing page.
PRICES = [("haiku", 0.10, 0.50), ("sonnet", 2.00, 10.00), ("opus", 4.00, 20.00)]


def price_for(model: str):
    for key, i, o in PRICES:
        if key in model:
            return i, o
    return 2.00, 10.00


# Newer Claude models "think" silently before every answer unless told not to: 1-3 s of waiting.
# Quick jobs switch it off; drawings think only a little. If a model refuses a setting, it's dropped and remembered.
PACE = {"off": [{"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}}, {"output_config": {"effort": "low"}}, {}],
        "low": [{"output_config": {"effort": "low"}}, {}],
        "normal": [{}]}


class Busy(Exception):
    pass


# Claude is good at pixels and bad at 0-1000 (its docs say so). Gemini is the other way round. So Claude gets the same instructions
# with pixels in them, and its answers are turned back into 0-1000 here: the rest of Featherfall only knows one kind.
PIXELS = [("Coordinates are normalized 0-1000 relative to the screenshot: points are [y, x], boxes are [ymin, xmin, ymax, xmax].",
           "Coordinates are pixels of the screenshot (its size is in the message): points are [x, y], boxes are [x1, y1, x2, y2] = left, top, right, bottom."),
          ('"box_2d":[ymin,xmin,ymax,xmax]', '"box_2d":[x1,y1,x2,y2]'), ("|[ymin,xmin,ymax,xmax]", "|[x1,y1,x2,y2]"), ('"from":[y,x],"to":[y,x]', '"from":[x,y],"to":[x,y]'),
          ('"points":[[y,x],[y,x],...]', '"points":[[x,y],[x,y],...]'), ('"at":[y,x]', '"at":[x,y]'), ('"box_2d":[955,5,995,40]', '"box_2d":[6,688,51,716]')]


def with_pixels(system):
    for a, b in PIXELS:
        system = system.replace(a, b)
    return system


def list_in_pixels(text, shot):
    """The list of buttons and the place of the mouse, from 0-1000 [y, x] to pixels [x, y]."""
    w, h = (shot.pw or 1280) / 1000, (shot.ph or 720) / 1000
    text = re.sub(r"(\||box_2d )\[(\d+), ?(\d+), ?(\d+), ?(\d+)\]", lambda m: f"{m[1]}[{round(int(m[3]) * w)},{round(int(m[2]) * h)},{round(int(m[5]) * w)},{round(int(m[4]) * h)}]", text)
    return re.sub(r"(MOUSE POINTER is at )\[(\d+), ?(\d+)\]", lambda m: f"{m[1]}[{round(int(m[3]) * w)}, {round(int(m[2]) * h)}]", text)


def from_pixels(cmd, shot):
    w, h = (shot.pw or 1280) / 1000, (shot.ph or 720) / 1000
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    pt = lambda p: [round(p[1] / h, 1), round(p[0] / w, 1)] if isinstance(p, list) and len(p) == 2 and all(map(num, p)) else p
    out = dict(cmd)
    b = cmd.get("box_2d")
    if isinstance(b, list) and len(b) == 4 and all(map(num, b)):
        out["box_2d"] = pt(b[:2]) + pt(b[2:])
    for k in ("from", "to", "at"):
        if k in cmd and isinstance(cmd[k], list):
            out[k] = pt(cmd[k])
    if isinstance(cmd.get("points"), list):
        out["points"] = [pt(p) for p in cmd["points"]]
    return out


class BadSetting(Exception):
    """This model doesn't accept that thinking/effort setting."""


class NoSuchTool(Exception):
    """This model doesn't know that kind of tool, or refuses that kind of picture."""


class Claude:
    def __init__(self, key: str | None = None):
        self.key = key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.key:
            raise RuntimeError("No ANTHROPIC_API_KEY found.")
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(45, connect=5),
                                      limits=httpx.Limits(keepalive_expiry=300), event_hooks={"request": [self._pictures]},
                                      headers={"x-api-key": self.key, "anthropic-version": VERSION})
        self.models = {}
        self.spent = 0.0          # estimated USD this session
        self.last_cost = 0.0
        self.tokens_in = self.tokens_cached = self.tokens_out = 0
        self.by_model = {}        # USD per model this session
        self.last_model = None
        self.pace_at = {}         # (model, pace) -> which PACE setting this model accepts
        self.cut_off = False      # the last answer ran out of room
        self.warm_at, self.least = {}, 0          # which instructions Claude got when (it keeps them for 5 minutes)

    async def _pictures(self, request):
        """Every picture that leaves this PC is written into the log, once. (Only that it went, never the picture.)"""
        try:
            body = request.content
            if b"image/jpeg" not in body:
                return
            model = re.search(rb'"model": ?"([^"]+)"', body)
            for m in re.finditer(rb'"data": ?"([A-Za-z0-9+/=]{200,})"', body):
                if (mark := hash(m[1])) not in SENT["marks"]:
                    SENT["marks"].add(mark)
                    name = model[1].decode() if model else "Claude"
                    SENT["to"][name] = SENT["to"].get(name, 0) + 1
                    print(f"    \U0001f4f7 picture {len(SENT['marks'])} went to {name}")
        except Exception:
            pass                                 # counting must never stop a request

    async def start(self):
        """Pick models and warm up the connection."""
        r = await self.http.get(f"{API}/v1/models", params={"limit": 100})
        if r.status_code in (401, 403):
            raise RuntimeError(f"Claude rejected the API key ({r.status_code}). Check ANTHROPIC_API_KEY.")
        r.raise_for_status()
        data = sorted(r.json().get("data", []), key=lambda m: m.get("created_at", ""), reverse=True)
        ids = [m["id"] for m in data]
        light = os.environ.get("FEATHERFALL_CLAUDE_LIGHT") or next((i for i in ids if "haiku" in i), None)
        smart = os.environ.get("FEATHERFALL_CLAUDE_SMART") or next((i for i in ids if "sonnet" in i), None)
        if not (light or smart):
            raise RuntimeError("No Claude Haiku or Sonnet model available for this key.")
        self.models = {"light": light or smart, "smart": smart or light}
        return self.models

    async def keep_warm(self):
        import asyncio
        while True:
            await asyncio.sleep(240)
            try:
                await self.http.get(f"{API}/v1/models", params={"limit": 1})
            except Exception:
                pass

    async def stream(self, model: str, request: str, shot, extra: str = "", ui_text: str = ""):
        """Yields command dicts as they arrive. Raises Busy / RateLimited so the router can switch providers."""
        see = bool(shot and shot.jpeg)       # lessons about general topics are sent without your screen
        user_text = f'The user said: "{request}"' + ("" if not see else f"\n(The screenshot is {shot.pw or 1280}x{shot.ph or 720} pixels.)")
        image = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": base64.b64encode(shot.jpeg).decode()}}] if see else []
        if ui_text:
            user_text += "\n\n" + (list_in_pixels(ui_text, shot) if shot else ui_text)
        body = {
            "model": model,
            "max_tokens": 8000 if "VISUAL MODE" in extra else 1500,
            "pace": os.environ.get("FEATHERFALL_DRAW_THINKING", "low") if "VISUAL MODE" in extra else "off",
            "stream": True,
            "system": [{"type": "text", "text": with_pixels(SYSTEM + extra), "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": image + [{"type": "text", "text": user_text}]}],
        }
        async for cmd in self._send(model, body, request):
            yield from_pixels(cmd, shot) if see else cmd

    async def ask(self, model: str, system: str, prompt: str, jpeg=None, pace="off"):
        """One autopilot decision: short, text only unless a screenshot is given."""
        self.warm_at[(model, hash(system))] = time.monotonic()
        content = [{"type": "text", "text": prompt}]
        if jpeg:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                           "data": base64.b64encode(jpeg).decode()}})
        body = {"model": model, "max_tokens": 3000, "stream": True, "pace": pace,
                "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                "messages": [{"role": "user", "content": content}]}
        async for cmd in self._send(model, body, "(autopilot step)"):
            yield cmd

    async def words(self, model, system, prompt, room=700) -> str:
        """One short reply in one piece (mind.py)."""
        self.warm_at[(model, hash(system))] = time.monotonic()
        for option in PACE["off"][min(self.pace_at.get((model, "off"), 0), 2):]:
            r = await self.http.post(f"{API}/v1/messages", json={
                "model": model, "max_tokens": room, **option, "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]})
            if r.status_code == 400 and re.search(r"thinking|effort|output_config", r.text):
                self.pace_at[(model, "off")] = self.pace_at.get((model, "off"), 0) + 1
                continue
            if r.status_code in (429, 500, 502, 503, 529):
                raise Busy(f"{model}: HTTP {r.status_code}")
            r.raise_for_status()
            d = r.json()
            self._count(model, d.get("usage", {}))
            return "".join(b.get("text", "") for b in d.get("content", []))
        return ""

    async def see(self, model, system, content, room=300) -> str:
        """One short answer about a picture (hands.py). content = blocks: pictures and text."""
        for option in PACE["off"][min(self.pace_at.get((model, "off"), 0), 2):]:
            for again in range(3):
                r = await self.http.post(f"{API}/v1/messages", json={"model": model, "max_tokens": room, **option, "messages": [{"role": "user", "content": content}],
                                                                     "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]})
                if r.status_code not in (429, 500, 502, 503, 529) or again == 2:
                    break
                import asyncio
                await asyncio.sleep(.5 * (again + 1))
            if r.status_code == 400 and re.search(r"thinking|effort|output_config", r.text):
                self.pace_at[(model, "off")] = self.pace_at.get((model, "off"), 0) + 1
                continue
            if r.status_code == 429:
                raise RateLimited(f"{model}: HTTP 429")
            if r.status_code in (500, 502, 503, 529):
                raise Busy(f"{model}: HTTP {r.status_code}")
            if r.status_code >= 400:
                raise RuntimeError(f"Claude error {r.status_code}: {r.text[:300]}")
            d = r.json()
            self._count(model, d.get("usage", {}))
            return "".join(b.get("text", "") for b in d.get("content", []))
        return ""

    def wake(self, *systems):
        """You said "Featherfall": while you talk, Claude gets its instructions ready again (it forgets them after 5 minutes).
        So the real request finds an open line and a prepared Claude. Costs about 0.05 cents, only after a break."""
        import asyncio
        model = self.models.get("light")
        for s in systems:
            if model and time.monotonic() - self.warm_at.get((model, hash(s)), -1e9) > 270:
                self.warm_at[(model, hash(s))] = time.monotonic()
                t = asyncio.ensure_future(self.warm(model, s))
                t.add_done_callback(lambda f: f.cancelled() or f.exception())            # no internet right now: the request itself will say so

    async def warm(self, model, system):
        """Puts the long instructions in Claude's memory before the first request needs them (no words come back, almost free)."""
        for option in PACE["off"][min(self.pace_at.get((model, "off"), 0), 2):]:
            least = self.least
            r = await self.http.post(f"{API}/v1/messages", json={"model": model, "max_tokens": least, **option, "messages": [{"role": "user", "content": "warm up"}],
                                                                 "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]})
            if r.status_code == 400 and re.search(r"thinking|effort|output_config", r.text):
                self.pace_at[(model, "off")] = self.pace_at.get((model, "off"), 0) + 1
                continue
            if r.status_code == 400 and "max_tokens" in r.text and not least:
                self.least = 1                   # this one wants to say at least one word
                return await self.warm(model, system)
            if r.status_code == 200:
                self._count(model, r.json().get("usage", {}))
            return r.status_code == 200
        return False

    async def act(self, model, system, messages, tools, room=1600, pace="off"):
        """One turn with tools (hands.py). Every finished block comes at once, so the mouse already moves while the rest is being written.
        The last one is {"type": "_end", "stop": why it stopped}."""
        body = {"model": model, "max_tokens": room, "stream": True, "messages": messages, "tools": tools,
                "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]}
        options = PACE.get(pace, PACE["normal"])
        while True:
            at = min(self.pace_at.get((model, pace), 0), len(options) - 1)
            try:
                async for block in self._turn(model, {**body, **options[at]}):
                    yield block
                return
            except BadSetting as e:
                if at + 1 >= len(options):
                    raise RuntimeError(f"Claude error 400: {e}") from None
                self.pace_at[(model, pace)] = at + 1

    async def _turn(self, model, body):
        usage, open_, stop, wrote = {}, {}, "", 0
        try:
            async with self.http.stream("POST", f"{API}/v1/messages", json=body) as r:
                if r.status_code != 200:
                    detail = (await r.aread()).decode(errors="replace")[:600]
                    if r.status_code == 429:
                        raise RateLimited(f"{model}: HTTP 429 {detail[:200]}")
                    if r.status_code in (500, 502, 503, 529):
                        raise Busy(f"{model}: HTTP {r.status_code} {detail[:200]}")
                    if r.status_code == 400 and "credit" in detail.lower():
                        raise RuntimeError("Your Claude credit balance is empty. Add credits in the Claude Console.")
                    if r.status_code == 400 and re.search(r"toolset|computer|transformations|oversized|tool_result|media_type", detail):
                        raise NoSuchTool(detail[:400])
                    if r.status_code == 400 and re.search(r"thinking|effort|output_config", detail):
                        raise BadSetting(detail[:300])
                    raise RuntimeError(f"Claude error {r.status_code}: {detail[:300]}")
                self.last_model = model
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except json.JSONDecodeError:
                        continue
                    kind, i = ev.get("type"), ev.get("index")
                    if kind == "message_start":
                        usage.update(ev.get("message", {}).get("usage", {}))
                    elif kind == "content_block_start":
                        open_[i] = {**ev.get("content_block", {}), "_json": ""}
                    elif kind == "content_block_delta" and i in open_:
                        d, b = ev.get("delta", {}), open_[i]
                        if d.get("type") == "text_delta":
                            b["text"] = b.get("text", "") + d.get("text", "")
                        elif d.get("type") == "input_json_delta":
                            b["_json"] += d.get("partial_json", "")
                        elif d.get("type") == "thinking_delta":
                            b["thinking"] = b.get("thinking", "") + d.get("thinking", "")
                        elif d.get("type") == "signature_delta":
                            b["signature"] = b.get("signature", "") + d.get("signature", "")
                        wrote += len(d.get("text", "") or d.get("partial_json", "") or d.get("thinking", ""))
                    elif kind == "content_block_stop" and i in open_:
                        b = open_.pop(i)
                        raw = b.pop("_json", "")
                        if b.get("type") == "tool_use":
                            try:
                                b["input"] = json.loads(raw) if raw.strip() else b.get("input") or {}
                            except ValueError:
                                b["input"], b["_broken"] = {}, True
                        yield b
                    elif kind == "message_delta":
                        usage.update(ev.get("usage", {}))
                        stop = ev.get("delta", {}).get("stop_reason") or stop
                    elif kind == "error":
                        err = ev.get("error", {})
                        raise (Busy if err.get("type") in ("overloaded_error", "api_error") else RuntimeError)(f"{model}: {json.dumps(err)[:300]}")
            yield {"type": "_end", "stop": stop}
        finally:                 # also when it's stopped halfway: those words are still billed
            if usage:
                usage["output_tokens"] = max(usage.get("output_tokens", 0), wrote // 3)
                self._count(model, usage)

    async def _send(self, model, body, request):
        pace = body.pop("pace", "normal")
        options = PACE.get(pace, PACE["normal"])
        while True:
            at = min(self.pace_at.get((model, pace), 0), len(options) - 1)
            try:
                async for cmd in self._send_once(model, {**body, **options[at]}, request):
                    yield cmd
                return
            except BadSetting as e:
                if at + 1 >= len(options):
                    raise RuntimeError(f"Claude error 400: {e}")
                self.pace_at[(model, pace)] = at + 1

    async def _send_once(self, model, body, request):
        objs, raw, usage = ObjectStream(), [], {}
        try:
            async for cmd in self._read(model, body, objs, raw, usage):
                yield cmd
        finally:                 # also when we stop early or are interrupted: those tokens are still billed
            if usage:
                # rough guess (~3 letters per token) when the final count never arrived
                usage["output_tokens"] = max(usage.get("output_tokens", 0), len("".join(raw)) // 3)
                self._count(model, usage)
        _log_raw(model, request, "".join(raw))

    async def _read(self, model, body, objs, raw, usage):
        async with self.http.stream("POST", f"{API}/v1/messages", json=body) as r:
            if r.status_code == 429:
                detail = (await r.aread()).decode(errors="replace")[:300]
                raise RateLimited(f"{model}: HTTP 429 {detail}")
            if r.status_code in (500, 502, 503, 529):
                detail = (await r.aread()).decode(errors="replace")[:300]
                raise Busy(f"{model}: HTTP {r.status_code} {detail}")
            if r.status_code == 400 and b"credit" in (detail := await r.aread()).lower():
                raise RuntimeError("Your Claude credit balance is empty. Add credits in the Claude Console.")
            if r.status_code == 400 and re.search(rb"thinking|effort|output_config", detail):
                raise BadSetting(detail.decode(errors="replace")[:300])
            if r.status_code >= 400:
                detail = (await r.aread()).decode(errors="replace")[:300]
                raise RuntimeError(f"Claude error {r.status_code}: {detail}")
            self.last_model, self.cut_off = model, False
            drawing, beat = "VISUAL MODE" in body["system"][0]["text"], 0.0
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                try:
                    ev = json.loads(line[5:])
                except json.JSONDecodeError:
                    continue
                kind = ev.get("type")
                if drawing and kind in ("content_block_start", "content_block_delta") and time.monotonic() - beat > 1:
                    beat = time.monotonic()
                    yield {"op": "alive"}        # still thinking or writing: not stuck
                if kind == "message_start":
                    usage.update(ev.get("message", {}).get("usage", {}))
                elif kind == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                    text = ev["delta"]["text"]
                    raw.append(text)
                    for cmd in objs.feed(text):
                        yield cmd
                    if drawing:
                        part = objs.growing()
                        if part:
                            yield part
                elif kind == "message_delta":
                    usage.update(ev.get("usage", {}))
                    self.cut_off = ev.get("delta", {}).get("stop_reason") == "max_tokens"
                elif kind == "error":
                    err = ev.get("error", {}).get("type", "")
                    if not raw and err in ("overloaded_error", "api_error"):
                        raise Busy(f"{model}: {json.dumps(ev.get('error', {}))[:300]}")
                    if not raw:
                        raise RuntimeError(f"{model}: {json.dumps(ev.get('error', {}))[:300]}")
                    break

    def _count(self, model, usage):
        pin, pout = price_for(model)
        fresh = usage.get("input_tokens", 0)
        cached = usage.get("cache_read_input_tokens", 0)
        written = usage.get("cache_creation_input_tokens", 0)
        out = usage.get("output_tokens", 0)
        cost = (fresh * pin + cached * pin * 0.1 + written * pin * 1.25 + out * pout) / 1e6
        self.last_cost = cost
        self.spent += cost
        self.tokens_in += fresh + cached + written
        self.tokens_cached += cached
        self.tokens_out += out
        tier = "sonnet" if "sonnet" in model else "haiku" if "haiku" in model else "other"
        self.by_model[tier] = self.by_model.get(tier, 0.0) + cost
