"""Knows which apps are on your PC, and snaps misheard names to the real one.
"open crone" -> "open chrome". The speech model guesses sounds; this checks them against reality."""
import difflib
import os
import re
import sys
import time
from functools import lru_cache
from pathlib import Path

COMMON = ["google chrome", "chrome", "microsoft edge", "edge", "firefox", "notepad", "calculator",
          "file explorer", "explorer", "settings", "task manager", "control panel", "paint", "photos",
          "word", "excel", "powerpoint", "outlook", "teams", "onenote", "spotify", "whatsapp", "discord",
          "zoom", "slack", "vs code", "visual studio code", "terminal", "command prompt", "powershell",
          "youtube", "gmail", "google", "camera", "clock", "calendar", "mail", "snipping tool", "claude"]

OPEN_WORDS = ("open", "launch", "start", "run")
# Words the speech model often hears instead of app names
MISHEARD = {"crown": "chrome", "clawed": "claude", "clod": "claude", "cloud app": "claude", "crow": "chrome", "krone": "chrome", "crone": "chrome", "rome": "chrome",
            "chrom": "chrome", "grown": "chrome", "google crown": "google chrome", "note pad": "notepad",
            "spot of fly": "spotify", "spot a fly": "spotify", "what's app": "whatsapp", "whats app": "whatsapp",
            "you tube": "youtube", "one note": "onenote", "power point": "powerpoint", "calculate": "calculator", "calcula": "calculator", "excel sheet": "excel"}


# Built-in Windows apps that don't need a Start Menu shortcut
BUILTIN = {"notepad": "notepad", "calculator": "calc", "paint": "mspaint", "settings": "ms-settings:",
           "file explorer": "explorer", "explorer": "explorer", "task manager": "taskmgr",
           "command prompt": "cmd", "powershell": "powershell", "terminal": "wt", "control panel": "control",
           "snipping tool": "snippingtool", "camera": "microsoft.windows.camera:", "clock": "ms-clock:",
           "wikipedia": "https://www.wikipedia.org", "amazon": "https://www.amazon.com", "github": "https://github.com",
           "chatgpt": "https://chatgpt.com", "reddit": "https://www.reddit.com", "linkedin": "https://www.linkedin.com",
           "netflix": "https://www.netflix.com", "google drive": "https://drive.google.com", "google docs": "https://docs.google.com",
           "google maps": "https://maps.google.com", "khan academy": "https://www.khanacademy.org",
           "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com"}
_PATHS = {}


@lru_cache(maxsize=1)
def installed_apps() -> list:
    names = set(COMMON)
    if sys.platform == "win32":
        roots = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
                 Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs"]
        for root in roots:
            if root.exists():
                for lnk in root.rglob("*.lnk"):
                    n = re.sub(r"[^a-z0-9 ]+", " ", lnk.stem.lower()).strip()
                    n = re.sub(r"\s+", " ", n)
                    if 2 < len(n) < 40 and not any(w in n for w in ("send to", "uninstall", "readme", "help", "website")):
                        names.add(n)
                        _PATHS.setdefault(n, str(lnk))
    return sorted(names)


def _sound(s: str) -> str:
    """Rough 'how it sounds' key, so spelling differences matter less."""
    s = s.lower()
    for a, b in (("ph", "f"), ("ch", "c"), ("ck", "c"), ("k", "c"), ("q", "c"), ("z", "s"), ("wh", "w"), ("oo", "u")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)   # double letters -> single


@lru_cache(maxsize=1)
def _app_sounds():
    return [(a, _sound(a).replace(" ", "")) for a in installed_apps()]


def fix_app_name(text: str, threshold: float = 0.72):
    """Returns (fixed_text, (heard, app)) or (text, None)."""
    for wrong, right in MISHEARD.items():
        text = re.sub(rf"\b{re.escape(wrong)}\b", right, text)
    text = re.sub(r"\bmicrosoft (?=(?:word|excel|powerpoint|outlook|onenote|paint|teams|edge)\b)", "", text)      # the maker's name matched the wrong app
    words = text.split()
    idx = next((i for i, w in enumerate(words) if w in OPEN_WORDS), None)
    if idx is None:
        return text, None
    while idx + 1 < len(words) and words[idx + 1] in ("the", "my", "a", "up"):
        idx += 1                             # "open the settings": match after "the"
    if idx == len(words) - 1:
        return text, None
    if re.search(r"\b(?:program(?:me)?|application|software|thing|tool|website|site)$", " ".join(words[idx + 1:idx + 5])):
        return text, None                    # "the spreadsheet program" describes an app, it isn't a misheard name
    apps = _app_sounds()
    best = (0.0, None, 0)
    for n in (3, 2, 1):                      # try "googol krone" as one span, then shorter
        span = words[idx + 1: idx + 1 + n]
        if len(span) < n or n > 1 and set(span) & {"no", "wait", "not", "and", "then", "or", "instead", "actually", "sorry"}:      # "open paid no way": the no isn't a part of a name
            continue
        heard = " ".join(span)
        h = _sound(heard).replace(" ", "")
        for app, key in apps:
            r = difflib.SequenceMatcher(None, h, key).ratio()
            r += 0.02 * n                    # prefer explaining more of what was heard
            if r > best[0]:
                best = (r, app, n)
    score, app, n = best
    heard = " ".join(words[idx + 1: idx + 1 + n])
    if app is None or score < threshold or heard == app:
        return text, None
    fixed = words[:idx + 1] + app.split() + words[idx + 1 + n:]
    return " ".join(fixed), (heard, app)


def hotwords_for_apps(limit: int = 150) -> list:
    """App names to boost in the speech model (letters only, as the model expects)."""
    out = []
    for a in installed_apps():
        if re.fullmatch(r"[a-z ]+", a) and len(a.split()) <= 3:
            out.append(a.upper())
    return out[:limit]


def as_website(name: str):
    """'openai.com', 'open ai dot com', 'youtube.com/watch' -> https URL, else None."""
    n = (name or "").lower().strip()
    n = re.sub(r"\s+dot\s+", ".", n)
    n = re.sub(r"^(https?://)?(www\.)?", "", n)
    n = n.replace(" ", "") if re.search(r"\.[a-z]{2,}(/|$)", n.replace(" ", "")) else n
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?", n):
        return "https://" + n
    return None


def web_search(text: str):
    """'open youtube and search for rain sounds' -> (url, what). Instant, no AI. None if it isn't a plain search."""
    from urllib.parse import quote_plus
    t = re.sub(r"\b(?:new )?(?:chrome|browser|google chrome)?\s*(?:new )?tab\b", "tab", text)
    t = re.sub(r"\bfor me$|\bplease$", "", t).strip()
    t = re.sub(r"^search (youtube|google|amazon|wikipedia) for (.+)$", r"search \2 on \1", t)
    m = (re.fullmatch(r"(?:(?:open|go to|on|in|switch to)\s+(?:a |the |up )?(?P<a>youtube|google|chrome|tab|browser|amazon|wikipedia)"
                      r"\s+(?:and then|and|then)?\s*)?(?:search|look up|google|look|find)(?: up)?(?: for)? (?P<q>.+?)"
                      r"(?: (?:on|in|from) (?P<b>youtube|google|chrome|amazon|wikipedia|the web|the internet))?", t))
    if not m:
        return None
    q, first = m.group("q").strip(), t.split()[0]
    q = re.sub(r"^(?:for|a video (?:of|about)|videos? (?:of|about)|like)\s+", "", q)
    where = m.group("b") or m.group("a")
    if not where and first not in ("google", "search"):
        return None                       # "find the save button" is about the screen
    if not where and re.match(r"(?:the|this|my|in|here)\b", q) or q in ("it", "this", "that", "a video", "something"):
        return None
    if re.search(r"(?:,| and| then) (?:then |and )?(?:download|put|add|note|compare|enter|list|save|set|make|find|tell|give|fill|create)\b", q):
        return None                       # "… and put them in a table": much more than a search
    if re.search(r" (?:and then|then) ", q):
        return None                       # "… and then click the second one": more steps
    if re.search(r" (?:and|then) (?:open|click|play|send|write|type|copy|save)\b", q):
        return None                       # more steps after the search: autopilot
    base = {"youtube": "https://www.youtube.com/results?search_query=", "amazon": "https://www.amazon.com/s?k=",
            "wikipedia": "https://en.wikipedia.org/w/index.php?search="}.get(where, "https://www.google.com/search?q=")
    return base + quote_plus(q), f"{where if where in ('youtube', 'amazon', 'wikipedia') else 'google'}: {q}"


def has_app(name: str) -> bool:
    """Really installed on this PC (not just a name we know)."""
    installed_apps()
    return name in _PATHS or name in BUILTIN or any(name in n.split() or n.endswith(name) for n in _PATHS)


def open_url(url: str) -> str:
    if sys.platform == "win32":
        os.startfile(url)
    return "opened"


def program(name: str):
    """The program itself (for "open this file with X"), or "". Never a shell: those would run the file instead of showing it."""
    installed_apps()
    name = MISHEARD.get(name.lower().strip(), name.lower().strip())
    p = _PATHS.get(name) or BUILTIN.get(name) or next((p for n, p in _PATHS.items() if name in n.split() or n.endswith(name)), "")
    return "" if ":" in p.replace(":\\", "") or re.search(r"\b(?:cmd|powershell|pwsh|wt|terminal|bash|python|wscript|control|taskmgr|explorer)\b", f"{name} {Path(p).stem}".lower()) else p


def _blank(exe, switch):
    """Word and PowerPoint start on a page of templates where nothing can be typed: their own switch opens an empty document."""
    try:
        import subprocess
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
            path = winreg.QueryValueEx(k, "")[0].strip('"')
        subprocess.Popen([path, switch])
        return True
    except OSError:
        return False


EARLY = {"name": "", "at": 0.0}          # an app that already started while you were still talking (live.py)


def open_app(name: str, blank=False) -> str:
    """Opens an app by name (Start Menu shortcut, built-in app, or website). Returns what happened."""
    name = (name or "").lower().strip()
    if name and name == EARLY["name"] and time.monotonic() - EARLY["at"] < 6:
        EARLY["name"] = ""
        return f"opened {name}"
    if not name:
        return "no app name"
    name = re.sub(r"^(?:microsoft|ms|the) (?=(?:word|excel|powerpoint|outlook|onenote|paint|teams|edge|store)\b)", "", name) if name != "microsoft store" else name
    office = {"word": ("winword.exe", "/w"), "powerpoint": ("powerpnt.exe", "/B")}.get(name)
    if blank and office and sys.platform == "win32" and _blank(*office):
        return f"opened {name} with an empty document"
    url = as_website(name)
    if url:
        if sys.platform == "win32":
            os.startfile(url)          # opens in your default browser
        return f"opened {url}"
    installed_apps()
    fixed, hit = fix_app_name("open " + name)
    target = hit[1] if hit else name
    path = _PATHS.get(target) or BUILTIN.get(target)
    if not path:   # e.g. "chrome" -> "google chrome"
        path = next((p for n, p in _PATHS.items() if target in n.split() or n.endswith(target)), None)
    if not path:
        return f"couldn't find an app called {name}"
    if sys.platform == "win32":
        os.startfile(path)
    return f"opened {target}"
