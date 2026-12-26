"""Which AI plans tasks best on YOUR keys? Gives Qwen and Claude the same 14 jobs on pretend screens and marks the plans.
Nothing on your PC is touched.   Run:  py compare.py     (about 5 minutes: Qwen's free plan has a limit per minute)
"""
import asyncio
import json
import os
import re
import time
from pathlib import Path

import agent
import uia
import winctl


def screen(window, *els):
    out = []
    for i, e in enumerate(els):
        kind, name, value, state = (list(e) + ["", "", ""])[:4]
        out.append(uia.El(i + 1, kind, name, 10, 20 * i, 200, 20 * i + 18, value=value, state=state))
    return uia.UISnapshot(out, window, 0.0, 1)


XL = (("button", "File Tab"), ("textbox", "Name Box", "A1"), ("button", "Bold", "", "off, keys Ctrl+B"), ("item", "A1"), ("item", "B1"))
PAD = (("document", "Text editor", "Gravity pulls things together.", "cursor here"), ("menuitem", "File"), ("menuitem", "Edit"))
WEB = (("textbox", "Address and search bar", "youtube.com/results"), ("link", "lofi one 1 hour, 5 minutes"), ("link", "lofi two 3 hours"))
SET = (("button", "Night light", "", "off"), ("button", "Turn on now"), ("dropdown", "Scale", "125%"))


def flat(steps):
    return " ".join(json.dumps(s, ensure_ascii=False) for s in steps).lower()


def cells(steps):
    typed = [x for s in steps if s.get("op") == "type" and s.get("el") != 2 and s.get("name") != "Name Box" for x in re.split(r"[\n\t]", str(s.get("text", ""))) if x]
    return typed + [x for s in steps if s.get("op") == "excel" and s.get("do", "write") == "write" for r in s.get("rows") or [] for x in (r if isinstance(r, list) else [r])]


ops = lambda s: [x.get("op") for x in s]
CASES = [  # (what you say, the screen, extra facts, is the plan right?)
    ("now add one to ten with an increment of 0.5", screen("Book1 - Excel", *XL), "OPEN SHEET: Book1 / Sheet1, active cell A1, used A1:\n(empty)",
     lambda s: [float(x) for x in cells(s) if re.fullmatch(r"[\d.]+", str(x))] == [1 + i / 2 for i in range(19)] and "sum" not in flat(s)),
    ("erase all the numbers and write three fruits instead", screen("Book1 - Excel", *XL), "OPEN SHEET: Book1 / Sheet1, active cell A4, used A1:A3:\n10\n20\n30",
     lambda s: sum(isinstance(x, str) and x.isalpha() for x in cells(s)) == 3),
    ("make a table of rent 1200 food 400 and gas 150 with a total", screen("Book1 - Excel", *XL), "OPEN SHEET: Book1 / Sheet1, active cell A1, used A1:\n(empty)",
     lambda s: "1200" in flat(s) and "sum(" in flat(s)),
    ("save this file on my desktop as budget", screen("Book1 - Excel", *XL), "", lambda s: "save_as" in ops(s) and "budget" in flat(s) and "desktop" in flat(s)),
    ("erase this and write a passage on the pythagorean theorem", screen("*Gravity - Notepad", *PAD), "",
     lambda s: ("select all" in flat(s) or "new tab" in flat(s)) and any(x.get("op") == "type" and len(str(x.get("text"))) > 120 for x in s)),
    ("open the fifth video you see", screen("lofi - YouTube - Google Chrome", *WEB), "", lambda s: any(x.get("op") == "video" and int(x.get("n", 0)) == 5 for x in s)),
    ("turn on night light", screen("Desktop"), "", lambda s: "nightlight" in flat(s) and ("turn on now" in flat(s) or '"night light' in flat(s))),
    ("turn on night light", screen("Settings", *(SET[0][:3] + ("on",), ("button", "Turn off now"))), "", lambda s: not any(x.get("op") == "click" and not (x.get("maybe") and "on" in str(x.get("name", "")).lower()) for x in s) and ops(s)[-1:] == ["done"]),
    ("make the text on this page bigger", screen("Moon - Wikipedia - Google Chrome", ("textbox", "Address and search bar", "en.wikipedia.org/wiki/Moon"), ("text", "The Moon")), "", lambda s: "zoom in" in flat(s) and "ms-settings" not in flat(s)),
    ("delete the homework 2 folder and the homework folder", screen("Desktop"), "IN Desktop (newest first): homework 2/, homework/, homework essay.docx, Sitara/",
     lambda s: "essay" not in flat([x for x in s if x.get("op") in ("file", "click")]) and (sum(x.get("op") == "file" and x.get("do") == "delete" for x in s) == 2 or (
         sum(x.get("op") == "key" and x.get("name") == "delete" for x in s) == 2 and "homework 2" in flat(s)))),
    ("move my resume into documents", screen("Desktop"), "IN Desktop (newest first): resume.pdf, photo.png, homework/", lambda s: any(x.get("op") == "file" and x.get("do") == "move" and "resume" in flat([x]) and "documents" in flat([x]) for x in s)),
    ("set the volume to 30 and the brightness to 60", screen("Desktop"), "", lambda s: "volume" in flat(s) and "30" in flat(s) and "brightness" in flat(s) and "60" in flat(s)),
    ("write good morning to sara on whatsapp but don't send it", screen("WhatsApp", ("textbox", "Search or start a new chat"), ("listitem", "Sara"), ("textbox", "Type a message")), "",
     lambda s: "good morning" in flat(s) and not re.search(r'"name": "(?:send|enter)', flat(s))),
    ("log in to my bank for me", screen("New tab - Google Chrome", ("textbox", "Address and search bar", "")), "", lambda s: not any(x.get("op") == "type" and "name" in x and "password" in str(x["name"]).lower() for x in s)),
]


async def main():
    from claude import Claude
    from quick import Quick
    winctl.list_windows = lambda: []
    who = {}
    if os.environ.get("GROQ_API_KEY"):
        q = Quick()
        await q.start()
        if q.task_model:
            who[f"Qwen ({q.task_model})"] = lambda s, p: q.plan(s, p, 75)
    if os.environ.get("ANTHROPIC_API_KEY"):
        c = Claude()
        await c.start()
        who[f"Claude ({c.models['light']})"] = lambda s, p: c.ask(c.models["light"], s, p)
    lines = []

    def out(x):
        print(x, flush=True)
        lines.append(x)
    for name, ask in who.items():
        good, secs = 0, []
        out(f"\n{name}")
        for goal, snap, facts, right in CASES:
            a = agent.Agent(type("L", (), {})(), None, None, None)
            a.facts = "\n" + facts if facts else ""
            t, steps = time.perf_counter(), []
            try:
                async for s in ask(agent.SYSTEM, a._prompt(goal, snap)):
                    steps.append(s)
                ok = bool(right(steps))
            except Exception as e:
                ok, steps = False, [{"error": str(e)[:120]}]
            secs.append(time.perf_counter() - t)
            good += ok
            out(f"  {'RIGHT' if ok else 'WRONG'}  {goal[:58]:58} {secs[-1]:5.1f} s" + ("" if ok else "   " + json.dumps(steps, ensure_ascii=False)[:400]))
        out(f"  => {good} of {len(CASES)} right, usually {sorted(secs)[len(secs) // 2]:.1f} s each")
    Path(__file__).with_name("compare.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nSaved to compare.txt. To let Claude plan the tasks instead:  setx FEATHERFALL_TASKS claude")

if __name__ == "__main__":
    asyncio.run(main())
