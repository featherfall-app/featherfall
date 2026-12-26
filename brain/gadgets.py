"""Things people ask a PC for all day, each done in one exact step instead of clicking through apps:
timers and reminders · wallpaper · a picture of part of the screen · weather · a photo from the web · which app eats the memory · drawing in Paint.

Every one returns (worked, what happened) and checks its own result. Used by plain sentences (parse) and by the AI's plans.
Weather comes from Open-Meteo, photos from Wikimedia Commons (free licences): only the place or the subject is sent, no key needed.
"""
import csv
import ctypes
import io
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import system

WIN = sys.platform == "win32"
AGENT = {"User-Agent": "Featherfall/1.0 (free open-source Windows assistant; personal use)"}
NOTIFY = None                # set by the brain: NOTIFY("Your 5 minute timer is done.")


def _get(url, limit=16_000_000, timeout=8):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise OSError("that file is too big")
    return data


# ---------- timers ----------
NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUM |= {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "a": 1, "an": 1, "half": .5, "couple": 2, "few": 3}
UNIT = {"s": 1, "sec": 1, "second": 1, "m": 60, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600}
TIMERS = []                  # [{"at": end time, "say": label, "job": Timer, "sec": length}]


def seconds(text):
    """'five minutes', '1 hour and 30 minutes', 'an hour and a half', '90 seconds' -> seconds, or 0."""
    t = re.sub(r"[-,]", " ", str(text).lower())
    total = 0.0
    t = re.sub(r"\bhalf an? hour\b", "30 minutes", t)
    t = re.sub(r"\b(an?|one|two|three|\d+) (hour|minute)s? and a half\b", lambda m: f"{(NUM.get(m[1]) or float(m[1] if m[1].isdigit() else 1)) + .5} {m[2]}s", t)
    word = "|".join(sorted(NUM, key=len, reverse=True))
    for m in re.finditer(rf"\b((?:(?:{word}|\d+(?:\.\d+)?)[ ]?)+)(?:of )?(seconds?|secs?|minutes?|mins?|hours?|hrs?|[smh])\b", t):
        n = 0.0
        for w in m[1].split():
            v = float(w) if re.match(r"\d", w) else NUM[w]
            n = v if n == 1 and w in ("couple", "few") else n + v
        total += n * UNIT[m[2] if len(m[2]) == 1 else m[2].rstrip("s")]
    return int(total)


def nice(sec):
    sec = int(round(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return " and ".join(f"{n} {w}{'s' if n != 1 else ''}" for n, w in ((h, "hour"), (m, "minute"), (s, "second")) if n) or "0 seconds"


SHOW = None                  # set by the brain: SHOW([(end time in ms, label)…]) draws the countdowns on the screen


def show_timers():
    """The countdown at the top of the screen, always visible while a timer runs."""
    if SHOW:
        SHOW([(round(t["at"] * 1000), t["label"] or f"{nice(t['sec'])} timer") for t in sorted(TIMERS, key=lambda t: t["at"])])
    return (True, time_left()[1]) if TIMERS else (False, "no timer is running. Say: set a timer for five minutes")


def _ring(t):
    if t in TIMERS:
        TIMERS.remove(t)
    show_timers()
    if WIN:
        try:
            import winsound
            for _ in range(3):
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)
        except Exception:
            pass
    if NOTIFY:
        NOTIFY(t["say"])


def set_timer(sec, label=""):
    if not 1 <= sec <= 24 * 3600:
        return False, "a timer can be 1 second to 24 hours"
    t = {"at": time.time() + sec, "sec": sec, "label": label, "say": f"Reminder: {label}." if label else f"Your {nice(sec)} timer is done."}
    t["job"] = threading.Timer(sec, _ring, [t])
    t["job"].daemon = True
    t["job"].start()
    TIMERS.append(t)
    show_timers()
    return True, f"I'll remind you in {nice(sec)}: {label}" if label else f"timer set for {nice(sec)}"


def alarm(hour, minute, half="", label=""):
    """Next time the clock shows this. Works while Featherfall is running."""
    now = time.localtime()
    hour = hour % 12 + 12 if half == "pm" else hour % 12 if half == "am" else hour
    at = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, hour, minute, 0, 0, 0, -1))
    while at <= time.time() + 1:
        at += 12 * 3600 if not half and hour < 13 else 24 * 3600
    ok, _ = set_timer(at - time.time(), label or "it's " + time.strftime("%I:%M %p", time.localtime(at)).lstrip("0"))
    return ok, f"alarm set for {time.strftime('%I:%M %p', time.localtime(at)).lstrip('0')}. Keep Featherfall open until then"


def stop_timers():
    n = len(TIMERS)
    for t in list(TIMERS):
        t["job"].cancel()
    TIMERS.clear()
    show_timers()
    return True, "timer stopped" if n == 1 else f"stopped {n} timers" if n else "no timer is running"


def time_left():
    if not TIMERS:
        return True, "no timer is running"
    return True, ". ".join(f"{nice(t['at'] - time.time())} left" + (f" until: {t['label']}" if t["label"] else "") for t in sorted(TIMERS, key=lambda t: t["at"]))


# ---------- wallpaper ----------
PICS = (".jpg", ".jpeg", ".png", ".bmp")


def wallpaper(path=""):
    """A picture of yours, or another one of Windows' own. "undo that" brings the old one back."""
    old = _wallpaper_now()
    if str(path).strip().lower() in ("default", "normal", "windows", "windows default", "original"):
        base = Path(os.environ.get("WINDIR", r"C:\Windows"), "Web", "Wallpaper", "Windows")
        path = next((str(base / n) for n in ("img0.jpg", "img19.jpg") if (base / n).is_file()), "")
        if not path:
            return False, "I can't find Windows' own default picture"
    if path:
        p = Path(path) if Path(path).is_absolute() else system.resolve(path)
        if p is None or not p.is_file() or p.suffix.lower() not in PICS:
            return False, "that isn't a picture I can use as background"
    else:
        own = [k for k in Path(os.environ.get("WINDIR", r"C:\Windows"), "Web", "Wallpaper").rglob("*") if k.suffix.lower() in PICS and str(k).lower() != old.lower()]
        if not own:
            return False, "I found no pictures from Windows"
        p = random.choice(own)
    if not _set_wallpaper(str(p)):
        return False, "Windows didn't accept that picture"
    if old and Path(old).is_file():
        system._undoable("the background", lambda: _set_wallpaper(old))
    return True, "changed your desktop background" + (f" to {p.stem}" if path else "")


def _wallpaper_now():
    if not WIN:
        return ""
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.user32.SystemParametersInfoW(0x73, 520, buf, 0)
    return buf.value


def _set_wallpaper(path):
    if not WIN:
        return False
    ok = ctypes.windll.user32.SystemParametersInfoW(0x14, 0, path, 3)
    return bool(ok) and _wallpaper_now().lower() == path.lower()


# ---------- part of the screen ----------
AREAS = {"full": (0, 0, 1, 1), "top": (0, 0, 1, .5), "bottom": (0, .5, 1, 1), "left": (0, 0, .5, 1), "right": (.5, 0, 1, 1), "top left": (0, 0, .5, .5),
         "top right": (.5, 0, 1, .5), "bottom left": (0, .5, .5, 1), "bottom right": (.5, .5, 1, 1), "middle": (.25, .25, .75, .75)}


def screenshot(area="full"):
    import mss
    import mss.tools
    area = {"half": "left", "center": "middle", "small": "middle", "whole": "full", "": "full"}.get(area, area)
    with mss.mss() as s:
        m = s.monitors[1]
        if area == "window":
            import winctl
            l, t, r, b = winctl.window_rect(winctl.foreground_hwnd())
            box = {"left": max(l, m["left"]), "top": max(t, m["top"])}
            box |= {"width": min(r, m["left"] + m["width"]) - box["left"], "height": min(b, m["top"] + m["height"]) - box["top"]}
        elif area in AREAS:
            x0, y0, x1, y1 = AREAS[area]
            box = {"left": int(m["left"] + x0 * m["width"]), "top": int(m["top"] + y0 * m["height"]), "width": int((x1 - x0) * m["width"]), "height": int((y1 - y0) * m["height"])}
        else:
            return False, f"I can take: {', '.join(AREAS)}, window"
        if box["width"] < 5 or box["height"] < 5:
            return False, "there is no window in front"
        raw = s.grab(box)
        folder = system.roots()["Pictures"] / "Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        p = system._free(folder / f"Screenshot {time.strftime('%Y-%m-%d %H%M%S')}.png")
        mss.tools.to_png(raw.rgb, raw.size, output=str(p))
    _last(p)
    what = {"full": "the whole screen", "window": "this window", "middle": "the middle of the screen"}.get(area, f"the {area} {'corner' if ' ' in area else 'half'} of the screen")
    return p.stat().st_size > 100, f"took a screenshot of {what}. It's in Pictures, Screenshots"


def _last(p):
    import jobs
    jobs._now(p, None)


# ---------- weather ----------
SKY = {0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers", 82: "heavy showers",
       85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail"}
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PLACE = {"last": ""}


def weather(place="", day="today"):
    place, day = (place or PLACE["last"]).strip(), (day or "today").lower()
    if not place:
        return False, "Which city?"
    hit = (json.loads(_get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=" + urllib.parse.quote(place))).get("results") or [None])[0]
    if not hit:
        return False, f"I don't know a place called {place}"
    PLACE["last"] = place
    us = hit.get("country_code") == "US"
    d = json.loads(_get(f"https://api.open-meteo.com/v1/forecast?latitude={hit['latitude']}&longitude={hit['longitude']}&timezone=auto&forecast_days=8&current=temperature_2m,weather_code"
                        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&temperature_unit={'fahrenheit' if us else 'celsius'}"))
    n = 0
    if day == "tomorrow":
        n = 1
    elif day in DAYS or day == "weekend":
        first = time.strptime(d["daily"]["time"][0], "%Y-%m-%d").tm_wday
        n = ((5 if day == "weekend" else DAYS.index(day)) - first) % 7
    x, unit = d["daily"], "°F" if us else "°C"
    rain = x["precipitation_probability_max"][n]
    now = f"it's {d['current']['temperature_2m']:.0f}{unit} now, " if n == 0 else ""
    when = {0: "today", 1: "tomorrow"}.get(n, "on " + time.strftime("%A", time.strptime(x["time"][n], "%Y-%m-%d")))
    return True, f"{hit['name']} {when}: {now}{SKY.get(x['weather_code'][n], 'mixed weather')}, high {x['temperature_2m_max'][n]:.0f}, low {x['temperature_2m_min'][n]:.0f}{unit}" + (f", {rain}% chance of rain or snow" if rain is not None else "")


# ---------- a photo from the web ----------
def _photo_places(what):
    """Where a free photo could come from, best first: the encyclopedia's own picture, its photo library, then all free photos."""
    q = urllib.parse.quote
    yield "Wikipedia", lambda: [((json.loads(_get("https://en.wikipedia.org/api/rest_v1/page/summary/" + q(what.strip().replace(" ", "_").capitalize(), safe=""))).get("originalimage") or {}).get("source"))]

    def commons():
        d = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrnamespace": 6, "gsrlimit": 15, "gsrsearch": f"{what} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|mime|size", "iiurlwidth": 1920})))
        if "error" in d:
            raise OSError(str(d["error"].get("info", "refused"))[:90])
        pages = (d.get("query") or {}).get("pages") or []
        pages = sorted(pages.values() if isinstance(pages, dict) else pages, key=lambda p: p.get("index", 99))
        return [i.get("thumburl") or i.get("url") for p in pages for i in (p.get("imageinfo") or [{}])[:1] if i.get("mime") in ("image/jpeg", "image/png") and i.get("width", 0) >= 600]
    yield "Wikimedia Commons", commons
    yield "Openverse", lambda: [r.get("url") for r in json.loads(_get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": what, "page_size": 8}))).get("results", []) if (r.get("width") or 800) >= 600]


def picture(what, where="Desktop"):
    """A free photo, saved as a real picture file."""
    what = re.sub(r"[^\w' -]+", " ", str(what)).strip()[:60]
    folder = system.resolve(where or "Desktop")
    if not what or folder is None or not folder.is_dir():
        return False, "say what the picture should show, and a folder that exists"
    lost = 0
    for source, urls in _photo_places(what):
        try:
            found = [u for u in urls() if u]
        except (OSError, ValueError) as e:
            print(f"    ({source}: {str(e)[:100]})")
            lost += isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError)
            continue
        for url in found[:4]:
            if urllib.parse.urlparse(url).scheme != "https":
                continue
            try:
                data = _get(url)
            except OSError as e:
                print(f"    ({source}: {str(e)[:100]})")
                continue
            ext = ".jpg" if data[:3] == b"\xff\xd8\xff" else ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ""
            if not ext or len(data) < 4000:
                continue
            out = system._free(folder / f"{what}{ext}")
            out.write_bytes(data)
            _last(out)
            system._undoable(f"saving {out.name}", lambda: system.recycle(out))
            return True, f"saved a picture of {what} as {out.name} in {system.short(folder)} (free photo from {source})"
        print(f"    ({source}: nothing usable, {len(found)} found)")
    return False, "I couldn't reach the internet for that" if lost >= 3 else f"I found no free picture of {what}"


# ---------- what's eating the memory ----------
SAY = {"chrome": "Chrome", "msedge": "Edge", "winword": "Word", "powerpnt": "PowerPoint", "msmpeng": "Windows Security", "dwm": "Windows itself (the desktop)", "electron": "Featherfall's drawing window",
       "code": "VS Code", "py": "Featherfall's brain", "python": "Featherfall's brain", "msedgewebview2": "small web windows inside apps", "svchost": "Windows services", "memory compression": "Windows memory compression"}


def top_apps(rows=None, n=3):
    if rows is None:
        if not WIN:
            return False, "only on Windows"
        rows = list(csv.reader(io.StringIO(subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="ignore", timeout=10, creationflags=0x08000000).stdout)))
    use = {}
    for r in rows:
        if len(r) >= 5 and (kb := re.sub(r"\D", "", r[4])):
            k = re.sub(r"\.exe$", "", r[0].lower())
            use[k] = use.get(k, 0) + int(kb) / 1024
    best = sorted(((v, k) for k, v in use.items() if k != "svchost"), reverse=True)[:n]
    if not best:
        return False, "Windows didn't list the programs"
    size = lambda mb: f"{mb / 1024:.1f} GB" if mb >= 1000 else f"{mb:.0f} MB"
    said = [f"{SAY.get(k, k[:1].upper() + k[1:])} with {size(v)}" for v, k in best]
    return True, f"{said[0]} uses the most memory" + (f", then {' and '.join(said[1:])}" if said[1:] else "")


# ---------- drawing in Paint, with the real mouse ----------
def _round(cx, cy, r, a=0, b=360, n=28, ry=None):
    import math
    return [[round(cx + r * math.cos(math.radians(a + (b - a) * i / n)), 1), round(cy + (ry or r) * math.sin(math.radians(a + (b - a) * i / n)), 1)] for i in range(n + 1)]


SKETCH = {  # lines in a 100 x 100 square, y goes down
    "house": [[[15, 95], [15, 45], [85, 45], [85, 95], [15, 95]], [[8, 47], [50, 10], [92, 47]], [[42, 95], [42, 66], [58, 66], [58, 95]], [[22, 55], [35, 55], [35, 68], [22, 68], [22, 55]], [[28.5, 55], [28.5, 68]], [[22, 61.5], [35, 61.5]],
              [[65, 55], [78, 55], [78, 68], [65, 68], [65, 55]], [[71.5, 55], [71.5, 68]], [[65, 61.5], [78, 61.5]], [[66, 24], [66, 10], [75, 10], [75, 32]], _round(55, 81, 1)],
    "tree": [[[44, 95], [46, 60]], [[56, 95], [54, 60]], [[40, 95], [60, 95]], _round(50, 38, 27), _round(34, 48, 12, 60, 250), _round(66, 48, 12, -70, 120)],
    "smiley": [_round(50, 50, 42), _round(35, 38, 5), _round(65, 38, 5), _round(50, 52, 25, 20, 160)],
    "sun": [_round(50, 50, 20)] + [[[round(50 + 27 * x, 1), round(50 + 27 * y, 1)], [round(50 + 42 * x, 1), round(50 + 42 * y, 1)]] for x, y in ((1, 0), (.7, .7), (0, 1), (-.7, .7), (-1, 0), (-.7, -.7), (0, -1), (.7, -.7))],
    "flower": [_round(50, 35, 8)] + [_round(50 + 17 * x, 35 + 17 * y, 9) for x, y in ((1, 0), (.5, .87), (-.5, .87), (-1, 0), (-.5, -.87), (.5, -.87))] + [[[50, 62], [50, 97]], _round(60, 78, 10, 180, 270, 10), _round(50, 78, 10, 270, 360, 10)],
    "car": [[[5, 72], [5, 55], [25, 52], [38, 34], [66, 34], [80, 52], [95, 57], [95, 72], [84, 72]], [[62, 72], [36, 72]], [[14, 72], [5, 72]], _round(25, 72, 10), _round(73, 72, 10), [[32, 52], [41, 39], [51, 39], [51, 52], [32, 52]], [[55, 52], [55, 39], [64, 39], [73, 52], [55, 52]]],
    "star": [[[50, 5], [61, 38], [96, 38], [68, 59], [79, 93], [50, 72], [21, 93], [32, 59], [4, 38], [39, 38], [50, 5]]],
    "heart": [[[50, 90], [12, 50], [8, 34], [14, 20], [28, 14], [42, 20], [50, 33], [58, 20], [72, 14], [86, 20], [92, 34], [88, 50], [50, 90]]],
    "cat": [_round(50, 55, 30), [[24, 40], [22, 12], [42, 27]], [[76, 40], [78, 12], [58, 27]], _round(39, 50, 4), _round(61, 50, 4), [[46, 61], [54, 61], [50, 66], [46, 61]], _round(45, 67, 5, 0, 150, 10), _round(55, 67, 5, 30, 180, 10),
            [[30, 62], [8, 57]], [[30, 66], [8, 68]], [[70, 62], [92, 57]], [[70, 66], [92, 68]]],
    "boat": [[[10, 70], [90, 70], [75, 90], [25, 90], [10, 70]], [[48, 70], [48, 10]], [[48, 12], [82, 60], [48, 60]], [[44, 20], [18, 60], [44, 60], [44, 20]], [[2, 96], [12, 92], [22, 96], [32, 92], [42, 96], [52, 92], [62, 96], [72, 92], [82, 96], [92, 92]]],
}
SKETCH |= {"face": SKETCH["smiley"], "smiley face": SKETCH["smiley"], "ship": SKETCH["boat"], "circle": [_round(50, 50, 40, n=48)], "square": [[[10, 10], [90, 10], [90, 90], [10, 90], [10, 10]]], "triangle": [[[50, 8], [94, 90], [6, 90], [50, 8]]]}


def lines_ok(lines):
    """What an AI wrote -> clean lines, or None."""
    out = []
    for l in lines if isinstance(lines, list) else []:
        try:
            pts = [[max(0.0, min(100.0, float(x))), max(0.0, min(100.0, float(y)))] for x, y in l]
        except (TypeError, ValueError):
            continue
        if len(pts) >= 2:
            out.append(pts[:200])
    return out[:120] or None


def sketch(what, lines=None):
    """Opens Paint and draws with the mouse, line by line. Stops the moment another window comes to the front."""
    import winctl
    lines = lines_ok(lines) or SKETCH.get(str(what).lower().strip())
    if not lines:
        return False, f"I need the lines for {what}"
    if not re.search(r"paint\W*$", winctl.foreground_title(), re.I):
        win = next((h for h, t in winctl.list_windows() if re.search(r"- paint\W*$", t, re.I)), None)
        if win:
            winctl.focus_window(win)
        else:
            from apps import open_app
            before = winctl.foreground_title()
            open_app("paint")
            winctl.wait_for_foreground_change(before, 8.0)
        time.sleep(1.0)
    if not re.search(r"paint\W*$", winctl.foreground_title(), re.I):
        return False, "Paint didn't come to the front"
    winctl.window_op("maximize", winctl.foreground_hwnd())
    time.sleep(.5)
    l, t, r, b = winctl.window_rect(winctl.foreground_hwnd())
    size = min((r - l) * .32, (b - t) * .46)                   # stays inside the white page, whatever its size
    x0, y0 = l + (r - l) * .5 - size / 2, t + (b - t) * .56 - size / 2
    for i, line in enumerate(lines):
        if not re.search(r"paint\W*$", winctl.foreground_title(), re.I):
            return False, f"another window came up, so I stopped after {i} lines"
        winctl.stroke([(x0 + x / 100 * size, y0 + y / 100 * size) for x, y in line])
    return True, f"drew {('a ' + what) if what else 'it'} in Paint"


# ---------- plain sentences ----------
DUR = r"(?:(?:\d+(?:\.\d+)?|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")[ -]?)+(?:of )?(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)(?: and a half)?(?:(?: and)? (?:(?:\d+|" + "|".join(NUM) + r")[ -]?)+(?:seconds?|minutes?|mins?))?"
START = r"(?:(?:can|could|will|would) you |you |please |now |just |okay |so |yes |i (?=take |make |set |change |hide |show |open )|i want you to |i need you to |and |then |no |i said |i meant )*"
BACK = r"(?:my |the |this )?(?:desktop |computer |screen |pc |windows )?(?:background|wallpaper)(?: (?:image|picture|photo))?(?: (?:of|on|for) (?:my |the )?(?:desktop|computer|screen|pc))?"
PIC = r"(?:image|picture|photo|pic)s?"


def parse(text, last=None):
    """A whole sentence -> [(what to do, its details)], or None when it isn't plainly about one of these."""
    t = " ".join(re.sub(r"[^\w':.%° -]+", " ", text.lower()).split()).strip(" .")
    t = re.sub(r"\b(?:uh+|um+|like|i guess|maybe) ", "", t + " ").strip()
    t = re.sub(r"^" + START, "", t)
    t = re.sub(r" (?:please|for me|now|thanks|thank you)$", "", t)
    t = re.sub(r" download (?:it|that|them) and ", " and download it and ", t) if " and download" not in t else t
    f = lambda p: re.fullmatch(p, t)
    if (m := f(rf"(?:(?:set|start|run|play|make|create|put|begin|add|give me|open)(?: up| on)? )?(?:a |an |the |my |another )?(?:timer|countdown)(?: (?:for|to|of|on|with))? (?P<d>{DUR})")) or (m := f(rf"(?:(?:set|start|run|make|create|begin|add|give me) )?(?:a |an |the |my |another )?(?P<d>{DUR}) (?:timer|countdown)")):
        return [("timer", {"sec": seconds(m["d"])})]
    if TIMERS and f(rf"(?:play|run|start|open|show|see|put|display|bring|pull|where is|where's|can i see)(?: me| up)?(?: (?:a|an|the|my|that|this|t|{DUR}))* (?:timer|countdown)s?(?: window| screen| app)?(?: (?:that is|that's|which is|is))?(?: (?:running|going|going on|on|up|to|in|the|my|main|screen|front|please|again|big|here))*"):
        return [("show_timers", {})]
    if (m := f(rf"(?:(?:set|start|run|play|make|create|begin|add|give me) )?(?:that |this )(?P<d>{DUR}) (?:timer|countdown)")):
        return [("timer", {"sec": seconds(m["d"])})]
    if (m := f(rf"remind me (?:in|after) (?P<d>{DUR}) (?:to|about|that) (?P<w>.+)")) or (m := f(rf"remind me (?:to|about|that) (?P<w>.+?) (?:in|after) (?P<d>{DUR})")):
        return [("timer", {"sec": seconds(m["d"]), "label": m["w"]})]
    if (m := f(r"(?:(?:set|make|create|start) )?(?:an |the |my )?alarm (?:for|at|to) (?P<h>\d{1,2}|" + "|".join(NUM) + r")(?:[:. ](?P<m>\d{2}))?(?: ?o'?clock)?(?: ?(?P<x>a\.?m\.?|p\.?m\.?))?(?: (?:today|tomorrow|in the morning|tonight))?")):
        h = int(m["h"]) if m["h"].isdigit() else int(NUM[m["h"]])
        if h < 24 and int(m["m"] or 0) < 60:
            half = (m["x"] or ("am" if "morning" in t else "pm" if "tonight" in t else "")).replace(".", "")
            return [("alarm", {"hour": h, "minute": int(m["m"] or 0), "half": half})]
    if f(r"(?:stop|cancel|delete|end|turn off|remove|clear) (?:the |my |all |this |that |of |every )*(?:timers?|alarms?|countdowns?|reminders?)"):
        return [("stop_timers", {})] if TIMERS else None              # (none of ours: maybe the one in the Clock app)
    if f(r"(?:how much|how long|what)(?: time)?(?:'s| is| does)?(?: there| it have| are)?(?: still)? left(?: on| in)?(?: the| my)?(?: timer)?|check the timer"):
        return [("time_left", {})] if TIMERS else None
    m = f(r"(?:what's|what is|how's|how is|tell me|check|show me|get)(?: me)? (?:the )?(?:weather|forecast|temperature)(?: (?:like|looking|look like|going to be))*(?: (?P<d1>today|tomorrow|tonight|right now|on \w+day|this weekend|\w+day))?(?: (?:in|for|at) (?P<p>[a-z .'-]+?))?(?: (?P<d2>today|tomorrow|tonight|right now|on \w+day|this weekend|\w+day))?") or \
        f(r"(?:will it|is it going to|does it) (?:rain|snow|be (?:hot|cold|sunny|warm))(?: (?P<d1>today|tomorrow|tonight|on \w+day|this weekend))?(?: in (?P<p>[a-z .'-]+?))?(?: (?P<d2>today|tomorrow|tonight|on \w+day|this weekend))?")
    if m:
        day = re.sub(r"^(?:on|this) ", "", m["d1"] or m["d2"] or "today")
        return [("weather", {"place": m["p"] or "", "day": {"tonight": "today", "right now": "today"}.get(day, day)})]
    if f(r"(?:which|what) (?:app|program|application|thing)s?(?: is| are|'s)? (?:using|taking|eating|consuming)(?: up)? (?:the )?(?:most|all)(?: of)?(?: the| my)? (?:memory|ram|space in memory)"):
        return [("top_apps", {})]
    # --- screenshots
    m = f(r"(?:take|make|grab|capture|get)(?: me)? (?:a |an |another |the )?(?:very |really )*(?P<s>small |tiny |full |half )?screen ?shots?(?: (?:of|from|on|with))?(?P<w>(?: (?:only|just|the|a|this|my|of|whole|entire|full|half|top|bottom|left|right|upper|lower|side|hand|corner|part|middle|center|screen|window|app))*)")
    if m:
        w = f"{m['s'] or ''} {m['w']}".replace("upper", "top").replace("lower", "bottom")
        side = " ".join(x for x in ("top", "bottom", "left", "right") if re.search(rf"\b{x}\b", w))
        area = side if side in AREAS else "window" if re.search(r"\b(?:window|app)\b", w) else "middle" if re.search(r"\b(?:middle|center|small|tiny)\b", w) and "half" not in w else "left" if "half" in w else "full"
        return [("screenshot", {"area": area})]
    # --- pictures and the background
    m = f(rf"(?:google|find|get|download|search(?: google| the web| online)?(?: for)?|look up|save)(?: me)? (?:(?:a|an|some|the|any|free|nice|good) )*(?:{PIC} (?:of|with|showing) (?P<a>.+?)|(?P<b>[a-z][a-z' -]+?) {PIC})(?:,? (?:and|then|and then) (?P<then>.+))?")
    if m:
        what = re.sub(r"^(?:a|an|some|the|my) ", "", (m["a"] or m["b"]).strip())
        then = m["then"] or ""
        where = next((r for r in ("documents", "downloads", "pictures") if re.search(rf"\b{r}\b", what + " " + then)), "desktop").capitalize()
        what = re.sub(r" (?:on|to|in|into|onto) (?:my |the )?(?:desktop|documents|downloads|pictures)(?: folder)?$", "", what)
        as_bg = bool(re.search(r"\b(?:background|wallpaper)\b", then))
        saves = t.startswith(("download", "save", "get")) or bool(re.search(r"\b(?:download|save|put|store|keep)\b", then)) or as_bg
        odd = re.sub(rf"\b(?:download|save|put|store|keep|set|use|make|it|that|this|them|on|to|in|into|onto|as|and|then|my|the|desktop|documents|downloads|pictures|folder|background|wallpaper|image|picture|photo|of)\b", "", then).split()
        if saves and not odd and not re.match(r"(?:it|that|this|these|those|my|your|our|his|her|the|a|an|old|new|last|latest|first|second|same|other|rid|all|every|more|profile|cover)\b", what) and len(what.split()) <= 6:
            return [("picture", {"what": what, "where": "Pictures" if as_bg and "desktop" not in then.replace("desktop background", "") else where})] + ([("wallpaper", {"path": "last"})] if as_bg else [])
    m = f(rf"(?:set|use|put|make) (?P<w>this|that|it|this {PIC}|that {PIC}|the {PIC}|the last {PIC}) (?:as |to |on )?(?:be )?(?:{BACK}|on (?:the|my) background)")
    if m:
        return [("wallpaper", {"path": "last"})] if last and Path(last).suffix.lower() in PICS else None
    if f(rf"(?:change|switch|set|update|give me|put|use|get)(?: me)? (?:(?:a|an|any|some|another|new|different|generic|random|other|nice|cool) )*{BACK}(?: (?:to|with) (?:(?:something|anything|any|a|an|another|some) ?)*(?:else|different|new|generic|random|other|nice|one|cool|image|picture|photo)*)?"):
        return [("wallpaper", {})]
    m = f(rf"(?:change|set|make|switch) {BACK} (?:to|into|as) (?:(?:a|an|some|the) )*(?:{PIC} (?:of|with) (?:a |an |the )?)?(?P<w>[a-z][a-z' -]{{2,40}}?)(?: {PIC})?")
    if m and not re.search(r"\b(?:color|colour|solid|slideshow|black|white|blue|red|green|gray|grey|this|that|it|file|folder)\b", m["w"]):
        return [("picture", {"what": m["w"], "where": "Pictures"}), ("wallpaper", {"path": "last"})]
    # --- Paint
    m = f(r"(?:open|start|go to|use) (?:up )?(?:the )?(?:ms |microsoft )?paint(?: app| application| program)?(?: and| and then| then|,)* (?:draw|sketch|paint|make)(?: me)? (?:a |an |the |some )?(?P<w>[a-z ]+?)(?: (?:in|on|with) (?:it|there|paint))?") or \
        f(r"(?:draw|sketch|paint|make)(?: me)? (?:a |an |the |some )?(?P<w>[a-z ]+?) (?:in|on|with|using) (?:the )?(?:ms |microsoft )?paint(?: app| application| program)?")
    if m and m["w"] in SKETCH:
        return [("sketch", {"what": m["w"]})]
    return None


DO = {"show_timers": show_timers, "timer": lambda sec, label="": set_timer(sec, label), "alarm": alarm, "stop_timers": stop_timers, "time_left": time_left, "weather": weather, "top_apps": top_apps,
      "screenshot": screenshot, "picture": picture, "wallpaper": wallpaper, "sketch": sketch}
NAMES = {"show_timers": "showing the timer", "timer": "setting a timer", "alarm": "setting an alarm", "stop_timers": "stopping the timer", "time_left": "checking the timer", "weather": "checking the weather", "top_apps": "checking the memory",
         "screenshot": "taking a screenshot", "picture": "getting a picture", "wallpaper": "changing the background", "sketch": "drawing in Paint"}


def run(what, how):
    try:
        if how.get("path") == "last":
            import jobs
            how = {**how, "path": str(jobs.LAST.get("path") or "")}
            if not how["path"]:
                return False, "which picture?"
        return DO[what](**how)
    except (OSError, ValueError, KeyError, TypeError) as e:
        why = "I couldn't reach the internet for that" if isinstance(e, (urllib.error.URLError, TimeoutError)) else f"that didn't work: {str(e)[:90]}"
        return False, why
