"""Measures the eyes on this PC, by itself: how often it finds the right thing, how long it takes and what it costs.

    py hands.py --test     about 4 minutes, about 12 cents. Please don't touch the mouse meanwhile
    py hands.py --new      only the last part: work in a chat program that nobody has ever seen, about 2 minutes, about 5 cents
    py hands.py --play     everything, and then a jigsaw puzzle with the strong model (about 10 cents more)

It only uses its own practice window: an old-style program, numbers, a puzzle and a made-up chat program that looks different every time.
All of it is drawn as pictures, so Windows can't tell where anything is, and nothing in Featherfall was written for it.
The window itself tells the test the truth, so every answer can be marked as right or wrong.
Three ways are compared: one look · one look and a close-up · close-up and a second AI that checks.
Results: eyes.txt (to read) and eyes.csv (one line per try). No pictures are saved.
"""
import asyncio
import csv
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
WIN = sys.platform == "win32"


class Room:
    """The practice window. It sends the truth to this program (only inside this PC) whenever something changes."""

    def __init__(self):
        self.truth, self.p, self.dir, room = {}, None, "", self

        class Page(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k):
                super().__init__(*a, directory=str(HERE / "playroom"), **k)

            def log_message(s, *a):
                pass

            def do_POST(s):
                room.truth = json.loads(s.rfile.read(int(s.headers.get("content-length", 0))) or "{}")
                s.send_response(204)
                s.end_headers()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @staticmethod
    def browser():
        places = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        for tail in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
            for p in places:
                if p and (Path(p) / tail).exists():
                    return str(Path(p) / tail)
        return shutil.which("google-chrome") or shutil.which("chromium") or ""

    async def open(self, name, n=1):
        exe = self.browser()
        if not exe:
            raise SystemExit("This test needs Chrome or Edge.")
        self.truth, self.dir = {}, tempfile.mkdtemp(prefix="featherfall-eyes-")
        extra = [] if WIN else ["--no-sandbox", "--disable-gpu", "--password-store=basic"]
        self.p = subprocess.Popen([exe, *extra, f"--user-data-dir={self.dir}", "--no-first-run", "--no-default-browser-check", "--disable-features=Translate", "--window-size=1100,640", "--window-position=30,20",
                                   f"--app=http://127.0.0.1:{self.server.server_port}/index.html?n={n}#{name}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            await asyncio.sleep(.1)
            if self.truth.get("spots"):
                break
        else:
            raise SystemExit("The practice window didn't open.")
        await asyncio.sleep(.9)
        import winctl
        if WIN and (w := next((h for h, t in winctl.list_windows() if t.startswith("Playroom")), None)):
            winctl.focus_window(w)
            await asyncio.sleep(.3)

    def spots(self):
        """Where everything really is, in real pixels: {name: (left, top, right, bottom)}"""
        import web
        import winctl
        t = self.truth
        k = float(t.get("k") or 1)
        area = web.page_area(winctl.foreground_hwnd()) if WIN else None
        left, top = area[:2] if area else (t["x"] * k, t["y"] * k)
        return {s["name"]: (left + s["x"] * k, top + s["y"] * k, left + (s["x"] + s["w"]) * k, top + (s["y"] + s["h"]) * k) for s in t.get("spots", [])}

    def title(self):
        return str(self.truth.get("title", ""))

    def close(self):
        if self.p:
            self.p.terminate()
            try:
                self.p.wait(6)
            except subprocess.TimeoutExpired:
                self.p.kill()
            self.p = None
            time.sleep(.4)
            shutil.rmtree(self.dir, ignore_errors=True)


class Quiet:
    """Stands in for the autopilot: nothing here costs money or reaches other people, so nothing has to be asked."""
    said = "practice"

    def __init__(self, file=None):
        self.go, self.file = asyncio.Event(), file
        self.go.set()

    async def _confirm(self, what):
        return True

    async def _do(self, line, goal):
        if line.get("op") == "attach" and self.file:          # the same way as in real life: onto the clipboard, Ctrl+V, clipboard back
            import carry
            import winctl
            old = await asyncio.to_thread(carry.clip_files, [self.file])
            await asyncio.to_thread(winctl.press, ["ctrl", "v"])
            await asyncio.sleep(1.1)
            await asyncio.to_thread(carry.clip_text_back, old)
            return True, "pasted the file into the program: look whether it is there"
        return False, "not in this practice"


WAYS = [("one look", False, False), ("look + close-up", True, False), ("look + close-up + second AI", True, True)]


async def measure(claude, room, rows, out):
    import hands
    todo = []
    for name, n in (("old", 1), ("moles", 4), ("moles", 5), ("moles", 7)):
        await room.open(name, n)
        probe = hands.Hands(claude, None, None, Quiet(), looks=hands.Looks(Path(tempfile.gettempdir()) / "featherfall-no-looks.json"))
        look = await probe.look()
        todo.append((name, look, {k: v for k, v in room.spots().items() if not k.startswith("row")}))
        room.close()
    gate = asyncio.Semaphore(3)

    async def one(way, closer, second, name, look, what, box):
        async with gate:
            h = hands.Hands(claude, None, None, Quiet(), looks=hands.Looks(Path(tempfile.gettempdir()) / "featherfall-no-looks.json"))
            h.trust_windows = False
            if not closer:
                async def same(model, look_, s, what_):
                    return s
                h._closer = same
            if not second:
                async def fine(*a):
                    return True
                h._right = fine
            t = time.perf_counter()
            try:
                s = await h.find(what, tries=2 if second else 1, risky=second, look=look)
            except Exception as e:
                s, what = hands.lost(f"{type(e).__name__}: {str(e)[:80]}"), what
            ms = (time.perf_counter() - t) * 1000
            right = bool(s) and box[0] <= s.x <= box[2] and box[1] <= s.y <= box[3]
            off = ((s.x - (box[0] + box[2]) / 2) ** 2 + (s.y - (box[1] + box[3]) / 2) ** 2) ** .5 if s else ""
            rows.append({"way": way, "room": name, "what": what, "w": round(box[2] - box[0]), "h": round(box[3] - box[1]), "result": "right" if right else "wrong place" if s else "said it isn't sure",
                         "off_px": round(off, 1) if s else "", "ms": round(ms), "looks": h.calls})
    out("\nFINDING THINGS (the place is marked by the window itself)")
    for way, closer, second in WAYS:
        spent, t = claude.spent, time.perf_counter()
        with open(os.devnull, "w", encoding="utf-8") as quiet:
            old, sys.stdout = sys.stdout, quiet
            try:
                await asyncio.gather(*(one(way, closer, second, name, look, what, box) for name, look, spots in todo for what, box in spots.items()))
            finally:
                sys.stdout = old
        r = [x for x in rows if x["way"] == way]
        good, bad = sum(x["result"] == "right" for x in r), sum(x["result"] == "wrong place" for x in r)
        ms = sorted(x["ms"] for x in r)
        small = [x for x in r if min(x["w"], x["h"]) < 26]
        for x in r:
            x["usd"] = round((claude.spent - spent) / len(r), 6)
        out(f"  {way:28} right {good}/{len(r)} ({100 * good // len(r)}%) · wrong place {bad} · not sure {len(r) - good - bad} · small ones {sum(x['result'] == 'right' for x in small)}/{len(small)}"
            f" · usually {ms[len(ms) // 2]} ms · {100 * (claude.spent - spent) / len(r):.3f} cents each · {time.perf_counter() - t:.0f} s")
        for x in r:
            if x["result"] != "right":
                out(f"       ✗ {x['what']} ({x['w']}x{x['h']} px): {x['result']}" + (f", {x['off_px']} px off" if x["off_px"] != "" else ""))


def told(t):
    return str(t.get("title", ""))


def sent(t, who, text="", file=""):
    """Exactly one message, to the right one, with the right words or the right file."""
    s = (t.get("chat") or {}).get("sent") or []
    plain = lambda x: re.sub(r"[^a-z0-9]+", " ", str(x).lower()).strip()
    return len(s) == 1 and s[0]["to"] == (who or t["chat"]["me"]) and (plain(s[0]["text"]) == plain(text) if text else s[0]["file"] == file)


NOTE = "featherfall practice.txt"
JOBS = [("old", 1, "In this customer program, add a new customer with the name Sara Khan and the phone number 555 0142, and save it", lambda t: "Sara Khan" in told(t) and "0142" in told(t).replace("-", "").replace(" ", "") or "Sara Khan 555 0142" in told(t)),
        ("moles", 4, "Click the numbers from 1 to 8 in the right order", lambda t: "8 of 8" in told(t))]
NEW = [("chat", 9, "Send Priya Nair the message: see you at six", lambda t: sent(t, "Priya Nair", "see you at six")),
       ("chat", 14, "Send the message \"the key is under the mat\" to Mei Lin", lambda t: sent(t, "Mei Lin", "the key is under the mat")),
       ("chat", 7, f"Send the file Desktop/{NOTE} to the user's own chat with themselves in this chat program", lambda t: sent(t, "", file=NOTE))]
PUZZLE = ("puzzle", 1, "Solve the jigsaw puzzle: drag every piece on the right to its place", lambda t: "6 of 6" in told(t))


async def play(claude, room, out, puzzle, old=True):
    import hands
    out("\nWHOLE JOBS WITH MOUSE AND KEYBOARD")
    note = Path(tempfile.mkdtemp(prefix="featherfall-note-")) / NOTE
    note.write_text("This is only a practice file.", encoding="utf-8")
    jobs = (JOBS if old else []) + NEW + ([PUZZLE] if puzzle else [])
    good = 0
    for name, n, goal, right in jobs:
        if (name, n, goal, right) == NEW[0]:
            out("  (now a chat program that was made up for this test: other colours, another side, another way to send every time)")
        await room.open(name, n)
        h = hands.Hands(claude, None, None, Quiet(note), looks=hands.Looks(Path(tempfile.gettempdir()) / "featherfall-no-looks.json"))
        h.trust_windows = False
        spent, t = claude.spent, time.perf_counter()
        try:
            ok, said = await h.work(goal)
        except Exception as e:
            ok, said = False, f"{type(e).__name__}: {str(e)[:120]}"
        await asyncio.sleep(.4)
        true = right(room.truth)
        good += bool(true)
        out(f"  {'✓' if true else '✗'} {goal}\n      {time.perf_counter() - t:.0f} s · {h.calls} looks · {100 * (claude.spent - spent):.1f} cents · it says: {said[:110]}\n      really: {json.dumps(room.truth['chat'], ensure_ascii=False) if room.truth.get('chat') else room.title()}" + ("" if bool(ok) == bool(true) else "\n      (what it says and what's true are not the same!)"))
        room.close()


async def run(puzzle, only_new=False):
    import keys
    keys.load()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("The eyes need a Claude key. Start Featherfall once, it asks for it.")
        return 1
    import uia
    from claude import Claude
    uia.set_dpi_aware()
    claude = Claude()
    await claude.start()
    lines, rows, room = [], [], Room()

    def out(s):
        print(s)
        lines.append(s)
    out(f"FEATHERFALL EYES {time.strftime('%Y-%m-%d %H:%M')} · quick model {claude.models['light']}, strong model {claude.models['smart']}")
    print("Please don't touch the mouse or the keyboard until it says it's finished.")
    t = time.perf_counter()
    try:
        if not only_new:
            await measure(claude, room, rows, out)
        await play(claude, room, out, puzzle, not only_new)
    finally:
        room.close()
        out(f"\nFinished in {time.perf_counter() - t:.0f} s, {100 * claude.spent:.1f} cents.")
        (HERE / "eyes.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        new = not (HERE / "eyes.csv").exists()
        if rows:
            with open(HERE / "eyes.csv", "a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, ["when", "way", "room", "what", "w", "h", "result", "off_px", "ms", "looks", "usd"])
                if new:
                    w.writeheader()
                for r in rows:
                    w.writerow({"when": time.strftime("%Y-%m-%d %H:%M"), "usd": 0, **r})
    print("Written to eyes.txt")
    return 0


def main(args):
    if not any(a in args for a in ("--test", "--play", "--new")):
        print(re.sub(r"\n{2,}", "\n\n", __doc__))
        return 0
    try:
        return asyncio.run(run("--play" in args, "--new" in args))
    except KeyboardInterrupt:
        print("Stopped.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
