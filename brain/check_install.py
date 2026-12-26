"""Does everything work on this PC? It needs no microphone and no AI key, and costs nothing.

    py check_install.py           the window, the ears, the voice, the screen and the list of what this PC can do
    py check_install.py --all     also mouse, keyboard, dragging, boxes, the clipboard and a practice page. Please don't touch the mouse meanwhile

GitHub runs the second one on a clean Windows after every change, so a broken installer is found before anybody downloads it.
The result is also in check.txt. No picture is saved and nothing leaves this PC."""
import asyncio
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

WIN = sys.platform == "win32"
SAY = ("Open the notepad please", "Scroll down a little bit", "What is the weather going to be tomorrow")
results, written = [], []


def say(text):
    written.append(text)
    print(text, flush=True)


def line(ok, what, more=""):
    results.append(bool(ok))
    say(f"{'OK  ' if ok else 'FAIL'}  {what}" + (f"  ({more})" if more != "" else ""))
    return bool(ok)


async def part(name, work):
    """One part that breaks doesn't stop the others."""
    try:
        r = work()
        if asyncio.iscoroutine(r):
            await r
    except (Exception, SystemExit) as e:
        line(False, name, f"{type(e).__name__}: {str(e)[:300]}")


# ---------- what everybody needs ----------
async def window():
    from bus_client import Bus
    try:
        bus, mine = await Bus._join(), False
    except Exception:
        t = time.perf_counter()
        bus, mine = await Bus.connect(90), True
        line(True, "the drawing window opens", f"{time.perf_counter() - t:.1f} s")
    await bus.send("status", mode="listening", text="Listening…")
    end, rect = time.monotonic() + 20, None
    while time.monotonic() < end and not rect:
        try:
            ev = await asyncio.wait_for(bus.events.get(), 1)
            rect = ev.get("rect") if ev["event"] == "notch" else None
        except asyncio.TimeoutError:
            pass
    line(rect, "the notch is on the screen", rect or "nothing came back")
    await bus.send("status", mode="idle", text="Ready")
    if mine:
        await bus.send("quit")


def ears():
    import hearing
    import voice
    from stt import StreamingSTT

    class Mute(voice.Voice):                     # only makes the sound, doesn't play it
        def __init__(self):
            self._load()
    if not voice.available():
        return line(False, "the voice is there", "run Install.bat again")
    mouth = Mute()
    sounds = []
    for text in SAY:
        x = mouth.tts.generate(text, sid=0, speed=1.0)
        a = np.array(x.samples, dtype=np.float32)
        n = int(len(a) * 16000 / x.sample_rate)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
        a = np.concatenate([np.zeros(6400), a / max(1e-6, abs(a).max()) * .3, np.zeros(16000)])
        sounds.append((a + np.random.default_rng(1).normal(0, .002, len(a))).astype(np.float32))
    line(True, "the voice speaks")

    def right(heard):
        words = lambda t: re.findall(r"[a-z]+", t.lower())
        return sum(w in words(h) for text, h in zip(SAY, heard) for w in words(text)) / sum(len(words(t)) for t in SAY)

    def test(name, listen, least):
        t = time.perf_counter()
        heard = [listen(a) for a in sounds]
        ms = (time.perf_counter() - t) * 1000 / len(sounds)
        line(right(heard) >= least, f"{name} understands", f"{100 * right(heard):.0f} of 100 words, {ms:.0f} ms a sentence" + ("" if right(heard) >= least else f": {heard}"))
    live = StreamingSTT("fast")

    def stream(a):
        live.reset()
        for i in range(0, len(a), 800):
            live.feed(a[i:i + 800])
        return live.flush()
    test("the fast ear", stream, .6)
    if hearing.available():
        strong = hearing.Hearing()
        test(f"the strong ear ({'new' if hearing.folder().name == hearing.BEST else 'old'})", strong.read, .8)
    if hearing.small_available():
        test("the small ear", hearing.SmallEar().read, .6)


def sight():
    import screen
    import uia
    img, left, top = screen.picture()
    whole = screen.main_screen_bounds()
    line((img.width, img.height) == whole[2:], "it can see the screen", f"{img.width} x {img.height}")
    ui = uia.make_ui()
    if ui:
        snap = ui.snapshot(whole).result(timeout=30)
        line(not getattr(ui, "error", None), "Windows tells it what's in the window in front", getattr(ui, "error", None) or f"{len(snap.elements)} things in {snap.ms:.0f} ms")


def catalog_():
    import catalog
    if WIN:
        catalog.learn_pc()
        catalog.know_apps()
    n = len(catalog.entries())
    line(n > (600 if WIN else 400), "it knows what this PC can do", f"{n} things")
    hit = catalog.search("make the text bigger")
    line(hit, "and finds them", hit[0][1].name if hit else "")


def key_store():
    import keys
    keys.APP, name = "FeatherfallCheck", "GROQ_API_KEY"
    try:
        saved = keys.save(name, "not-a-real-key-äß-123")
        line(saved and keys.read(name) == "not-a-real-key-äß-123", "Windows' password store keeps a key")
    finally:
        keys.forget(name)
    line(keys.read(name) == "", "and forgets it again")


# ---------- the parts that touch the mouse, the keyboard and other windows ----------
PLAY = r'''
import sys, tkinter as tk
from tkinter import messagebox
try:
    import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(2)      # count in real pixels, like the mouse does
except Exception:
    pass
r = tk.Tk(); r.title("Featherfall practice"); r.geometry("700x420+80+90"); r.attributes("-topmost", True)
c = tk.Canvas(r, width=700, height=300, bg="white"); c.pack()
e = tk.Entry(r, name="box", font=("Segoe UI", 14)); e.pack(fill="x")
seen = []
def note(*a): seen.append(" ".join(str(x) for x in a)); open(sys.argv[1], "a", encoding="utf-8").write(seen[-1] + "\n")
for b, n in ((1, "left"), (3, "right")):
    c.bind(f"<ButtonPress-{b}>", lambda ev, n=n: note("down", n, ev.x_root, ev.y_root))
    c.bind(f"<ButtonRelease-{b}>", lambda ev, n=n: note("up", n, ev.x_root, ev.y_root))
    c.bind(f"<B{b}-Motion>", lambda ev, n=n: note("drag", n, ev.x_root, ev.y_root))
c.bind("<Double-Button-1>", lambda ev: note("double"))
c.bind("<MouseWheel>", lambda ev: note("wheel", ev.delta))
e.bind("<KeyRelease>", lambda ev: note("typed", e.get()))
def ask(): note("box answered", messagebox.askokcancel("Featherfall practice", "Is this alright?", parent=r))
r.bind("<F9>", lambda ev: ask())
r.after(400, lambda: (r.focus_force(), note("ready", c.winfo_rootx(), c.winfo_rooty(), e.winfo_rootx(), e.winfo_rooty(), e.winfo_width(), e.winfo_height())))
r.after(90000, r.destroy); r.mainloop()
'''


async def body():
    """A real click, a double click, a drag, the wheel, typing, a question box: a small window writes down what really arrived."""
    import hands
    import winctl
    if subprocess.run([sys.executable, "-c", "import tkinter"], capture_output=True).returncode:
        return say("--    this Python has no tkinter: mouse and keyboard are left out")
    folder = Path(tempfile.mkdtemp(prefix="featherfall-check-"))
    log = folder / "log.txt"
    (folder / "play.py").write_text(PLAY, encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(folder / "play.py"), str(log)])
    saw = lambda: log.read_text(encoding="utf-8").split("\n") if log.exists() else []

    async def until(test, seconds=4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for x in saw():
                if test(x):
                    return x
            await asyncio.sleep(.05)
        return ""
    try:
        ready = await until(lambda x: x.startswith("ready"), 20)
        if not line(ready, "the practice window opens"):
            return
        cx, cy, ex, ey, ew, eh = (int(v) for v in ready.split()[1:])
        me = next((h for h, t in winctl.list_windows() if t == "Featherfall practice"), 0) if WIN else 0
        if WIN:
            line(winctl.focus_window(me), "a window comes to the front")
        b, near = hands.Body(), lambda x, a: len(x.split()) >= 4 and abs(int(x.split()[-2]) - a[0]) <= 2 and abs(int(x.split()[-1]) - a[1]) <= 2
        at = (cx + 120, cy + 90)
        await asyncio.to_thread(b.click, *at)
        x = await until(lambda x: x.startswith("down left"))
        line(x and near(x, at), "a click lands where it should", x)
        await asyncio.sleep(.7)
        await asyncio.to_thread(b.click, *at, "left", 2)
        line(await until(lambda x: x == "double"), "a double click")
        await asyncio.to_thread(b.click, *at, "right")
        line(await until(lambda x: x.startswith("down right")), "a right click")
        to = (cx + 520, cy + 210)
        log.write_text("", encoding="utf-8")
        await asyncio.to_thread(b.carry, at, to)
        x = await until(lambda x: x.startswith("up left"))
        line(x and near(x, to) and sum(y.startswith("drag left") for y in saw()) >= 8, "grab, move and let go", f"{x}, {sum(y.startswith('drag left') for y in saw())} steps")
        await asyncio.to_thread(b.wheel, "down", 3, at)
        line(await until(lambda x: x.startswith("wheel -")) or not WIN, "the wheel")
        await asyncio.to_thread(b.click, ex + ew // 2, ey + eh // 2)
        await asyncio.to_thread(b.write, "Hello 123")
        line(await until(lambda x: x == "typed Hello 123"), "typing", (saw() + [""])[-2])
        if WIN:
            await asyncio.to_thread(b.write, ", Zoë: 3 × 4 = 12")
            line(await until(lambda x: x == "typed Hello 123, Zoë: 3 × 4 = 12"), "special letters", (saw() + [""])[-2])
            line(not winctl.blocking(me), "no box is in the way yet")
            await asyncio.to_thread(b.press, ["f9"])
            end = time.monotonic() + 4
            while time.monotonic() < end and not winctl.blocking(me):
                await asyncio.sleep(.05)
            box = winctl.blocking(me)
            line(box, "it notices a question box")
            line(await asyncio.to_thread(winctl.wait_closed, me, 1.0) == "asks", "and that the window waits for an answer")
            line(await asyncio.to_thread(winctl.dismiss, box), "and closes it with Esc")
            line(await until(lambda x: x.startswith("box answered")) == "box answered False", "which means Cancel, never OK", (saw() + [""])[-2])
            import carry
            f = folder / "a file for you.txt"
            f.write_text("hi", encoding="utf-8")
            old = await asyncio.to_thread(carry.clip_files, [f])
            line(clipboard_files() == [str(f)], "a file on the clipboard, like Ctrl+C in a folder", clipboard_files())
            await asyncio.to_thread(carry.clip_text_back, old)
            winctl._user32().PostMessageW(me, 0x0010, 0, 0)
            line(await asyncio.to_thread(winctl.wait_closed, me, 4.0) == "gone", "it sees that a window is really closed")
    finally:
        p.terminate()
        p.wait(5)
        import shutil
        shutil.rmtree(folder, ignore_errors=True)


def clipboard_files():
    import ctypes

    import winctl
    u, k = winctl._clipboard()
    s = ctypes.WinDLL("shell32")
    s.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint]
    if not winctl._open_clipboard(u):
        return ["(clipboard is busy)"]
    try:
        h, out = u.GetClipboardData(15), []
        for i in range(s.DragQueryFileW(h, 0xFFFFFFFF, None, 0) if h else 0):
            b = ctypes.create_unicode_buffer(600)
            s.DragQueryFileW(h, i, b, 600)
            out.append(b.value)
        return out
    finally:
        u.CloseClipboard()


async def page():
    """The practice page in a real browser: is everything exactly where the page says it is? Clicks the numbers in the right order."""
    import eyes_test
    import hands
    room = eyes_test.Room()
    if not room.browser():
        return say("--    no Chrome or Edge here: the practice page is left out")
    await room.open("moles", 4)
    try:
        spots, b = room.spots(), hands.Body()
        for i in range(1, 9):
            box = next((v for k, v in spots.items() if re.search(rf"\b{i}\b", k)), None)
            if not box:
                return line(False, "the practice page", f"no number {i} in {list(spots)[:9]}")
            await asyncio.to_thread(b.click, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            await asyncio.sleep(.25)
        end = time.monotonic() + 4
        while time.monotonic() < end and "8 of 8" not in room.title():
            await asyncio.sleep(.1)
        line("8 of 8" in room.title(), "it hits the right things on a web page", room.title())
    finally:
        room.close()


async def run(everything):
    import uia
    uia.set_dpi_aware()
    os.environ.setdefault("PYTHONUTF8", "1")
    say(f"Featherfall check · {time.strftime('%Y-%m-%d %H:%M')} · Python {sys.version.split()[0]} · {sys.platform}\n")
    if everything:
        print("Please don't touch the mouse or the keyboard until it's finished (about a minute).\n")
    for name, work in [("the drawing window", window), ("the ears", ears), ("the screen", sight), ("the list of this PC", catalog_), ("the keys", key_store)] + ([("mouse and keyboard", body), ("the practice page", page)] if everything else []):
        await part(name, work)
    bad = results.count(False)
    say(f"\n{'Everything works' if not bad else f'{bad} of {len(results)} do not work'} on this PC." + ("" if not bad else " Please copy this text into a new issue on GitHub."))
    Path(__file__).with_name("check.txt").write_text("\n".join(written) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    sys.exit(asyncio.run(run("--all" in sys.argv)))
