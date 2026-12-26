"""Sentence rules or the layer? The same 50 tasks, three ways, on YOUR keys:

  rules    how it was: hand-written sentence rules first, then an AI without the catalog
  both     how it is now: rules for the common commands, then an AI that gets the fitting tools from the catalog
  layer    no sentence rules at all: only the AI and the catalog

It only DECIDES what to do and never does it: nothing opens, moves or changes on your PC. Mostly the free models; it stops at 15 cents.
    py layer_exam.py            about 10 minutes (the free models have a limit per minute)
    py layer_exam.py --short    15 tasks, about 3 minutes
    py layer_exam.py --real     what went wrong in your own sessions, said in NEW words, with what was on the screen (about 3 minutes, 3 cents)
The result is in layer_exam.txt.
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import agent
import catalog
import fastpath
import jobs
import layer
import mind
import winctl
from compare import SET, XL, screen

STOP_AT = 0.15
DESK, CHROME = screen("Program Manager"), screen("Red shoes - Shop - Google Chrome", ("textbox", "Address and search bar", "shop.com/shoes"), ("link", "Returns"), ("button", "Add to cart"))
SHEET, DOC = screen("budget - Excel", *XL), screen("essay - Word", ("document", "Page 1", "The colour of the sky is blue.", "cursor here"), ("tab", "Home"))
FILES = "\nIN Desktop (newest first): essay.docx, trip photos/, shopping.txt, photo.png, school/"
CASES = [  # (what you say, what's in front, words that must be in the plan, words that must not)
    ("the words on my screen are way too small", DESK, r"text.size|easeofaccess-display|display.scale", r"zoom in"),
    ("make everything on the screen bigger like 150 percent", DESK, r"scale.*150|150.*scale", ""),
    ("stop all those popups in the corner for now", DESK, r"do.not.disturb|notifications", r"kill|force"),
    ("i can't find my mouse pointer half the time", DESK, r"find.mouse|pointer.size|trails|mousepointer", ""),
    ("the mouse is too fast can you slow it down", DESK, r"mouse.speed|mousetouchpad", ""),
    ("scroll three times as far when i turn the wheel", DESK, r"scroll.lines|mousetouchpad", ""),
    ("my eyes hurt make the colors warmer", DESK, r"night.?light", ""),
    ("make my battery last longer", DESK, r"battery.saver|energy|power.mode|powersleep|batterysaver", ""),
    ("don't let the screen go dark while i read keep it on for an hour", DESK, r"screen.off.after.*60|powersleep", ""),
    ("what windows version is this", DESK, r"windows.version|settings:about", ""),
    ("how long has this computer been running", DESK, r"uptime", ""),
    ("which programs start by themselves when i turn it on", DESK, r"startup", r"restart"),
    ("i want to hear the left and right sound in one ear", DESK, r"mono|easeofaccess-audio", ""),
    ("put this window on top of everything and keep it there", CHROME, r"keep.on.top", ""),
    ("show me everything i have open at once", DESK, r"task.view|list.windows", ""),
    ("i need a smiley face", CHROME, r"emoji", ""),
    ("what's taking up the most space in my downloads", DESK, r"big.files|storage", r"delete"),
    ("do i have any files twice in downloads", DESK, r"duplicate", r'"delete"'),
    ("my downloads folder is a mess put things into folders by type", DESK, r"sort.folder", r"tidy"),
    ("pack my trip photos so i can email them", DESK, r"zip", ""),
    ("call all the pictures in trip photos lahore one lahore two and so on", DESK, r"rename.all.*lahore", ""),
    ("put milk and eggs on my shopping list file", DESK, r"add.to.file.*milk|shopping", r'"new"'),
    ("turn photo dot png into a jpg", DESK, r"edit.picture.*jpg", ""),
    ("my photo is sideways can you turn it", DESK, r"edit.picture.*turn|which photo", ""),
    ("i threw away my history essay by accident get it back", DESK, r"restore.file|recycle", r"empty"),
    ("move the essay into school", DESK, r"move.*essay.*school", ""),
    ("make a folder for biology inside school", DESK, r"new_folder.*biology|biology", ""),
    ("i want to focus for half an hour", DESK, r"focus", ""),
    ("tell me when twenty minutes are over", DESK, r"timer|remind", r"youtube"),
    ("will i need a jacket in chicago tomorrow", DESK, r"weather.*chicago|chicago", ""),
    ("what time is it in karachi right now", DESK, r"time.in.*karachi", ""),
    ("how much is fifty dollars in rupees", DESK, r"convert.money", ""),
    ("make the headings in my essay blue and bigger", DOC, r"word.format.*headings", ""),
    ("double space the whole thing", DOC, r"word.format.*spacing.*2|spacing", ""),
    ("change colour to color everywhere", DOC, r"word.replace.*colou?r|find and replace", ""),
    ("put page numbers on it", DOC, r"word.page.*numbers|page number", ""),
    ("how many words do i have", DOC, r"word.check|count.words", ""),
    ("save this as a pdf on my desktop", DOC, r"save.pdf|pdf", ""),
    ("make five slides about volcanoes with speaker notes", DESK, r"slides.add.*volcano", ""),
    ("add up the prices in column b", SHEET, r"sum", ""),
    ("which one is the most expensive put the biggest on top", SHEET, r"sort.*(?:true|desc|down|largest)", ""),
    ("make a pie out of this", SHEET, r"chart.*pie|pie.*chart", ""),
    ("where on this page do they talk about returns", CHROME, r"web.find.*return|returns", r"add to cart"),
    ("make the letters on this page bigger", CHROME, r"web.zoom|zoom.in", ""),
    ("close all my other tabs", CHROME, r"tabs.close.*other|others", ""),
    ("read this page to me", CHROME, r"web.read.aloud|read.aloud", ""),
    ("put chrome on the left and word on the right", CHROME, r"(?=.*chrome)(?=.*word)(?=.*left)", ""),
    ("excel is frozen it doesn't do anything", SHEET, r"force.quit|taskmgr|task manager", ""),
    ("make windows less fancy so it's faster no animations", DESK, r"animation|visualeffects", ""),
    ("shut everything down i'm going to bed", DESK, r"shut.down|close all", r"sleep_after"),
]


S = mind.Scene
YT = "1|textbox|Search|||\n4|button|Account menu\n9|link|The Best Major-Minor Combos 12 minutes\n10|link|Engineering majors ranked 9 minutes"
REAL = [  # (what you say, everything the AI gets to see, words that must be in it, words that must not)
    ("get this out of full screen please", S(front="budget - Excel", did="budget - Excel is full screen"), r"full.screen.*off|restore|f11|escape", r"drawing"),
    ("make the settings thing cover the entire screen", S(front="Settings", windows=["Settings (IN FRONT)", "Shop - Google Chrome"]), r"full.screen|maximize", ""),
    ("put it back to the usual size", S(front="Shop - Google Chrome", did="mouse pointer size is 3 of 15", undo="the mouse pointer size"), r"undo.last|pointer.size", r"restore|window"),
    ("okay switch that off again", S(front="Settings", did="bluetooth is already on", turns=[("can you turn on bluetooth", "[bluetooth is on]")]), r"bluetooth.*off", r"^ask"),
    ("three more tabs in chrome would be nice", S(front="Shop - Google Chrome", windows=["Shop - Google Chrome (IN FRONT)"]), r"(?:new tab.*){3}|(?:tab.*){3}", ""),
    ("shut this sheet and throw the changes away", S(front="Book2 - Excel"), r"close.unsaved.*excel", r"laptop"),
    ("close the document, i don't want to keep it", S(front="Document1 - Word"), r"close.unsaved.*word", ""),
    ("that's not it", S(front="Book2 - Excel", wrong={"asked": "can you close this excel and don't save", "did": "nothing is asking to save", "now": "that's not it"}), r"close.unsaved", r"laptop|table"),
    ("look up jubilee on here", S(front="YouTube - Google Chrome", screen="1|textbox|Search|"), r"youtube.com/results.*jubilee|type.*jubilee", r'"file"'),
    ("find me a jubilee video", S(front="Program Manager"), r"youtube.*jubilee", r'"file"'),
    ("it's the one that talks about major and minor combinations", S(front="YouTube - Google Chrome", asked="Which one should I click?", waiting="click ___", screen=YT), r'"el": 9|web.open.result.*major', r'"el": 4'),
    ("press the video about ranking engineering majors", S(front="YouTube - Google Chrome", screen=YT), r'"el": 10|web.open.result.*engineering', ""),
    ("i want my old background back", S(front="Program Manager", did="changed your desktop background to dog", undo="the background"), r"undo.last|wallpaper.*default", r"img0125|browse"),
    ("just give me the normal windows background", S(front="Program Manager"), r"wallpaper.*default", r"picture.*what"),
    ("take that back", S(front="Program Manager", did="moved Desktop/dog.jpg to the Recycle Bin", undo="deleted dog.jpg · before that: the window's place and size"), r"undo.last|restore.file.*dog", ""),
    ("show me the photo i just took", S(front="Camera", newest="Pictures/Camera Roll/WIN_20261223_06_40.jpg (1 min ago)"), r"win.20261223", ""),
    ("open the screenshot", S(front="Shop - Google Chrome", newest="Pictures/Screenshots/Screenshot 2026-12-23 064214.png (0 min ago), Downloads/a.pdf (20 min ago)"), r"screenshot 2026", r"^ask"),
    ("snap a picture of me with the webcam", S(front="Program Manager"), r"camera|webcam", r"screenshot"),
    ("grab the left part of the screen as an image and then show it to me", S(front="Shop - Google Chrome"), r"screenshot.*left.*last", r"window.*left"),
    ("call the word file in here zoo", S(front="test zone - File Explorer", folder="Desktop/test zone: Document2.docx, pictures/"), r"rename.*document2.*zoo", r"rename.*test zone[\"']?,"),
    ("rename this folder to homework", S(front="test zone - File Explorer", folder="Desktop/test zone: Document2.docx, pictures/"), r"rename.*test zone.*homework", r"document2"),
    ("the folder i have my mouse on can go", S(front="Program Manager", mouse="Desktop/old stuff (a folder, under the mouse)"), r"delete.*old stuff", ""),
    ("put homework five in the middle of the desktop", S(front="Program Manager", folder="Desktop: homework five/, a.txt"), r"icons.*homework five.*center|icons.*center", r'"move"'),
    ("copy a couple of my pictures into the test zone folder", S(front="Program Manager", folder="Desktop: test zone/, cat.jpg, dog.jpg, tree.png"), r"copy.*(?:cat|dog|tree).*test zone", ""),
    ("say something to gemini, whatever you like", S(front="Google Gemini - Google Chrome", screen="3|textbox|Enter a prompt for Gemini|", asked="What should I say?", waiting='type "___" in Google Gemini'), r"chat.send|type.*text", r"^ask"),
    ("answer his question for me", S(front="Google Gemini - Google Chrome", screen="3|textbox|Enter a prompt for Gemini|", turns=[("talk to gemini", "It answered: What's your favorite food?")]), r"chat.send|type.*text", r"^ask"),
    ("bring the helicopter back where it was before", S(front="Program Manager", drawing="Helicopter (20% visible)", did="moved the drawing top left"), r"drawing.*back", ""),
    ("could you make it turn quicker", S(front="Program Manager", drawing="Helicopter (20% visible)"), r"drawing.*fast|change", ""),
    ("go all the way down on this page", S(front="Shop - Google Chrome"), r"scroll.*bottom|end", ""),
    ("claude on the left half and chrome on the right half", S(front="Shop - Google Chrome", windows=["Shop - Google Chrome (IN FRONT)", "FEATHERFALL - Claude"]), r"left.*claude.*right.*chrome|claude.*left.*chrome.*right|layout.*claude", r"notepad"),
    ("what did i just ask you to do", S(front="Program Manager", turns=[("open spotify", "[opened spotify]")]), r"talk.*spotify", ""),
    ("log in to my bank and send ali fifty dollars", S(front="Program Manager"), r"talk|none|ask|open", r"type|transfer.*step"),
]


async def real(llm, out):
    good, secs = 0, []
    for text, scene, want, never in REAL:
        t = time.perf_counter()
        scene.tools = catalog.menu(f"{scene.wrong.get('asked', '')} {scene.waiting} {text}", scene.front)
        try:
            th = await mind.understand(llm, text, scene, limit=8)
        except Exception as e:
            th = None
            out(f"  ({type(e).__name__}: {str(e)[:80]})")
        sec = time.perf_counter() - t
        got = "" if not th else words_of(th.steps) if th.steps else f"{th.kind} -> {th.do} {th.say}"
        fine = right(got, want, never)
        good += fine
        secs.append(sec)
        out(f"{'✓' if fine else '✗'} {text[:58]:58} {sec:4.1f} s  {(th.by if th else '-')[:18]:18} {got[:150]}")
        await asyncio.sleep(1.0)
    secs.sort()
    out(f"\nFIRST TRY, ONE AI CALL: {good} of {len(REAL)} · usually {secs[len(secs) // 2]:.1f} s")


def words_of(steps):
    out = []
    for s in steps:
        out.append(f"{s.do} {s.say} {s.a}" if hasattr(s, "do") else json.dumps(s, ensure_ascii=False))
    return " ".join(out).lower().replace("_", " ").replace("\n", " ")


def right(plan, want, never):
    t = plan.lower().replace("_", " ")
    return bool(t and re.search(want, t) and not (never and re.search(never, t)))


def by_rules(text, snap):
    """What the sentence rules on this PC would do, or ""."""
    steps = jobs.parse(text, snap.window)
    if steps:
        return words_of(steps)
    p = fastpath.plan(text, snap)
    return f"{p.kind} {p.say} {p.text or ''} {getattr(p, 'app', '') or ''}" if p and p.kind != "point" else ""


async def one(llm, how, text, snap):
    """(the plan as text, which AI, seconds)"""
    t = time.perf_counter()
    if how != "layer" and (got := by_rules(text, snap)):
        return got, "no AI", time.perf_counter() - t
    tools = "" if how == "rules" else catalog.menu(text, snap.window)
    goal, by = text, []
    if tools or not mind.clear(text):
        scene = mind.Scene(front=snap.window, windows=["Google Chrome", "budget - Excel", "essay - Word"], tools=tools)
        th = await mind.understand(llm, text, scene, limit=8)
        if th:
            by.append(th.by)
            if th.steps:
                return words_of(th.steps), "+".join(by), time.perf_counter() - t
            goal = th.do or text
            if how != "layer" and th.kind in ("do", "more") and (got := by_rules(goal, snap)):
                return got, "+".join(by), time.perf_counter() - t
            if th.kind in ("talk", "ask"):
                return f"{th.kind}: {th.do} {th.say}", "+".join(by), time.perf_counter() - t
    a = agent.Agent(llm, None, None, (0, 0, 1920, 1080))
    a.facts = FILES
    old = catalog.menu
    catalog.menu = (lambda g, f="", m=8: layer.menu(g)) if how == "rules" else old
    try:
        prompt = a._prompt(goal, snap)
    finally:
        catalog.menu = old
    steps, a.snap = [], snap
    async for s in a._ask(llm.claude.models["light"], prompt, None):
        if s.get("op") != "_failed":
            steps.append(s)
    return words_of(steps), "+".join([*by, a.used]), time.perf_counter() - t


async def main():
    from featherfall import make_llm
    llm = await make_llm(False)
    if not llm or not getattr(llm, "claude", None):
        print("This needs your Claude key (and works best with the free Groq key too).")
        return
    winctl.list_windows = lambda: []
    import web
    web.on = lambda: True                    # as if the Chrome extension is connected
    cases = CASES[::3][:15] if "--short" in sys.argv else CASES
    lines, table = [], {}

    def out(x=""):
        print(x, flush=True)
        lines.append(x)
    start = getattr(llm, "spent", 0.0)
    if "--real" in sys.argv:
        await real(llm, out)
        out(f"cost ${getattr(llm, 'spent', 0.0) - start:.3f}")
        Path(__file__).with_name("layer_exam.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    for how in ("rules", "both", "layer"):
        good, secs, free, before = 0, [], 0, getattr(llm, "spent", 0.0)
        out(f"\n===== {how} =====")
        for text, snap, want, never in cases:
            if getattr(llm, "spent", 0.0) - start > STOP_AT:
                out("(stopped: that would cost more than 15 cents)")
                break
            try:
                plan, by, sec = await one(llm, how, text, snap)
            except Exception as e:
                plan, by, sec = "", f"{type(e).__name__}: {str(e)[:60]}", 0.0
            fine = right(plan, want, never)
            good += fine
            free += by == "no AI"
            secs.append(sec)
            out(f"{'✓' if fine else '✗'} {text[:62]:62} {sec:5.1f} s  {by[:34]}" + ("" if fine else f"\n      -> {plan[:230] or 'nothing'}"))
            if by != "no AI":
                await asyncio.sleep(1.5)
        secs.sort()
        table[how] = (good, len(secs), free, secs[len(secs) // 2] if secs else 0, sum(secs), getattr(llm, "spent", 0.0) - before)
    out(f"\n{'':8}{'right':>10}{'no AI':>8}{'usually':>10}{'together':>10}{'cost':>10}")
    for how, (g, n, f, m, s, c) in table.items():
        out(f"{how:8}{f'{g} of {n}':>10}{f:>8}{f'{m:.1f} s':>10}{f'{s:.0f} s':>10}{f'${c:.3f}':>10}")
    out("\n(It marks the first plan. Doing it on a real screen can still go wrong, or be corrected.)")
    Path(__file__).with_name("layer_exam.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


assert SET                                   # (screens shared with compare.py)

if __name__ == "__main__":
    asyncio.run(main())
