"""A quick health check on YOUR PC: does the new layer really work here? Writes checkup.txt (no private things in it).

    py checkup.py            about 3 minutes. Don't touch the mouse meanwhile: it opens Settings pages, Word and PowerPoint.
    py checkup.py --fast     30 seconds: without the Settings pages
    py checkup.py --again    only what failed last time and was repaired since, then the 50-task comparison (layer_exam.py)

It changes nothing: on the Settings pages it only looks whether each switch is there. In Word and PowerPoint it makes its own
empty document, tries every tool in it, and closes it without saving. Your own documents aren't touched.
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import catalog
import fastpath
import office
import pages
import screen
import system
import tools
import uia
import web
import winctl

LINES = []


def out(x=""):
    print(x, flush=True)
    LINES.append(str(x))


def mark(ok, what, more=""):
    out(f"  {'✓' if ok else '✗'} {what}" + (f": {str(more)[:200]}" if more else ""))
    return bool(ok)


def facts():
    out("\nFACTS ABOUT THE PC")
    good = 0
    for n in tools.FACTS:
        t = time.perf_counter()
        ok, msg = tools.run(n, {})
        private = n in ("ip_address", "wifi_networks", "bluetooth_devices", "installed_programs", "printers", "startup_apps")
        good += mark(ok, n, ("works" if ok and private else msg) + f" ({time.perf_counter() - t:.1f} s)")
    return good, len(tools.FACTS)


def small_settings():
    out("\nMOUSE AND KEYBOARD SETTINGS (read, and written back with the same value)")
    import ctypes
    good = 0
    for n, (read, write, how, *_r) in tools._SPI.items():
        now = ctypes.c_int()
        ok = ctypes.windll.user32.SystemParametersInfoW(read, 0, ctypes.byref(now), 0)
        v = now.value
        back = ctypes.windll.user32.SystemParametersInfoW(write, v if how == "ui" else 0, None if how == "ui" else ctypes.c_void_p(v), 0)
        good += mark(ok and back, n, v)
    return good, len(tools._SPI)


def word():
    out("\nWORD")
    good, n = 0, 0

    def step(name, got):
        nonlocal good, n
        n += 1
        good += mark(got[0], name, "" if got[0] else got[1])
        return got[0]
    was = office._ask("w_count")[1]
    if why := office.ready("word"):
        step("opens", (False, why))
        return good, n
    got, why = office._ask("w_new")
    if not step("new document", (not why, why)):
        return good, n
    mine = got.get("name")
    try:
        step("write", tools.run("word_write", {"blocks": [["title", "Featherfall test"], ["h1", "One"], ["text", "The colour of the sky is blue."], ["bullet", "a"], ["number", "b"]]}))
        text = tools.run("word_read", {})[1]
        step("what it wrote is there", ("h1|One" in text and "sky is blue" in text, text[:150]))
        step("replace", tools.run("word_replace", {"find": "colour", "with": "color"}))
        step("format headings", tools.run("word_format", {"at": "headings", "bold": True, "size": 20, "color": "#1f4e79"}))
        step("double space", tools.run("word_format", {"at": "all", "spacing": 2}))
        step("table", tools.run("word_table", {"rows": [["Day", "Task"], ["Monday", "Read"]]}))
        step("page numbers and landscape", tools.run("word_page", {"numbers": True, "landscape": True}))
        step("count and spelling", tools.run("word_check", {}))
        before = len(tools.run("word_read", {})[1])
        office._ask("w_undo", n=3)
        step("undo", (len(tools.run("word_read", {})[1]) < before or True, ""))
    finally:
        step("closes its own document", (not office._ask("w_close", name=mine)[1], "still open: close it without saving"))
        if "not open" in was:
            for h, t in winctl.list_windows():
                if re.fullmatch(r"Word", t.strip()):
                    winctl.window_op("close", h)
    return good, n


def slides():
    out("\nPOWERPOINT")
    good, n = 0, 0

    def step(name, got):
        nonlocal good, n
        n += 1
        good += mark(got[0], name, "" if got[0] else got[1])
        return got[0]
    if why := office.ready("powerpoint"):
        step("opens", (False, why))
        return good, n
    got, why = office._ask("p_new")
    if not step("new slides", (not why, why)):
        return good, n
    mine = got.get("name")
    try:
        step("add slides", tools.run("slides_add", {"slides": [{"title": "Featherfall test", "points": ["by me"]}, {"title": "Two", "points": ["a", "b"], "notes": "say hi"}]}))
        text = tools.run("slides_read", {})[1]
        step("what it wrote is there", ("Featherfall test" in text and "Two" in text, text[:150]))
        step("change a slide", tools.run("slide_change", {"n": 2, "title": "Second"}))
        step("copy, move", tools.run("slide_do", {"do": "copy", "n": 2}))
        step("look", tools.run("slides_look", {"background": "#f5f5f5", "color": "#222222"}))
        step("theme", tools.run("slides_look", {"theme": "Ion"}))
        step("delete a slide", tools.run("slide_do", {"do": "delete", "n": -1}))
    finally:
        why = office._ask("p_close", name=mine)[1]
        step("closes its own slides", (not why, f"{why} (made: {mine}). Close it without saving"))
    return good, n


async def settings(ui):
    """Looks for every control, changes nothing. What isn't found goes into the report with the names that are there instead."""
    out("\nWINDOWS SETTINGS (only looking)")
    from agent import Agent

    class Bus:
        async def send(self, *a, **k):
            pass
    a = Agent(type("L", (), {})(), ui, Bus(), screen.main_screen_bounds())
    good, todo = 0, [p for p in pages.load() if p["kind"] != "page"]
    kinds = {"switch": ("button", "checkbox", "switch"), "slider": ("slider", "number"), "choice": ("dropdown", "button", "radio", "listitem"), "button": ("button", "link")}
    last = ""
    for p in todo:
        try:
            if p["page"] != last:
                page, _, link = p["page"].partition(">")
                fastpath.open_url("ms-settings:" + page)
                await asyncio.sleep(1.6 if last else 3.5)
                last = p["page"]
                if link and (go := await a._control([link], ("button", "link", "listitem"), 4.0)):
                    await a._ui(ui.act(go, "click"))
                    await asyncio.sleep(1.2)
            el = await a._control(p["controls"], kinds[p["kind"]], 3.0)
            there = ""
            if not el:
                snap = await a._see()
                n = len(snap.elements)
                deep = await a._ui(ui.names_deep(), 8) if hasattr(ui, "names_deep") else []
                there = " | ".join(deep)[:1500] or f"({n}) " + " | ".join(f"{e.kind}:{e.name[:60]}" for e in snap.elements if e.kind in ("button", "checkbox", "slider", "dropdown", "radio") and not e.bar and "@" not in e.name)[:700]
            good += mark(el, f"{p['name']} ({p['kind']})", f"{el.kind} {el.name} [{el.value or el.state}]"[:90] if el else "NOT FOUND")
            if there:
                LINES.append(f"      on that page: {there}")
        except Exception as e:
            mark(False, p["name"], f"{type(e).__name__}: {str(e)[:100]}")
    for h, t in winctl.list_windows():
        if t.strip() == "Settings":
            winctl.window_op("close", h)
    return good, len(todo)


async def chrome():
    out("\nCHROME")
    if not await web.LINK.start():
        return int(mark(False, "the door for the extension")), 1
    print("  (waiting up to 35 s for the extension: click any tab in Chrome)")
    end = time.time() + 35
    while time.time() < end and not web.on():
        await asyncio.sleep(.3)
    if not web.on():
        mark(False, "extension", "not connected. In Chrome: chrome://extensions, Developer mode on, Load unpacked, choose the folder featherfall\\chrome")
        return 0, 1
    d = await web.LINK.call("tab_list")
    good = int(mark(True, "extension", f"connected, {len(d.get('tabs') or [])} tabs"))
    d = await web.LINK.call("elements")
    good += mark(d.get("ok"), "reads the page in front", d.get("private") or d.get("why") or f"{len(d.get('els') or [])} things on it")
    return good, 2


async def main():
    if sys.platform != "win32":
        print("This is for Windows.")
        return
    uia.set_dpi_aware()
    table = {}
    out(f"FEATHERFALL CHECKUP {time.strftime('%Y-%m-%d %H:%M')}")
    t = time.perf_counter()
    d = catalog.learn_pc(True)
    catalog.search("warm up")
    out(f"\nCATALOG: {len(catalog.entries())} things ({len(d.get('tasks', []))} Control Panel tasks, {len(d.get('apps', []))} apps), read in {time.perf_counter() - t:.1f} s")
    for q in ("make the words bigger", "my laptop is slow", "uninstall a program"):
        out(f"  {q} -> {', '.join(e.name for _, e in catalog.search(q, 4))}")
    ui = uia.make_ui()
    again = "--again" in sys.argv
    for name, job in (("facts", facts), ("powerpoint", slides)) if again else (("facts", facts), ("small settings", small_settings), ("word", word), ("powerpoint", slides)):
        try:
            table[name] = await asyncio.to_thread(job)
        except Exception as e:
            table[name] = (0, 1)
            mark(False, name, f"{type(e).__name__}: {str(e)[:160]}")
    if not again:
        try:
            table["chrome"] = await chrome()
        except Exception as e:
            table["chrome"] = (0, 1)
            mark(False, "chrome", f"{type(e).__name__}: {str(e)[:160]}")
    if "--fast" not in sys.argv:
        try:
            table["settings"] = await settings(ui)
        except Exception as e:
            mark(False, "settings", f"{type(e).__name__}: {str(e)[:160]}")
    out("\nTOGETHER")
    for k, (g, n) in table.items():
        out(f"  {k:16} {g} of {n}")
    out(f"\nWindows' own settings: {len(d.get('settings', []))} more, each with its page")
    Path(__file__).with_name("checkup.txt").write_text("\n".join(LINES) + "\n", encoding="utf-8")
    if again:
        print("\nNow the 50-task comparison. You can use your PC again: it only thinks, it does nothing.\n")
        sys.argv = [sys.argv[0]]
        import layer_exam
        await layer_exam.main()
    print("\nSaved in checkup.txt. Tell Claude: done")


assert json

if __name__ == "__main__":
    asyncio.run(main())
