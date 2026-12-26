"""What Featherfall knows about you: what you told it yourself, as short lines ("sister = Nora", "ali on whatsapp = Ali Raza"),
and your own e-mail address, which your mailbox shows in its title.
Kept in facts.json on this PC, never in the cloud. "Forget everything" erases it all, "forget my sister's name" one line.
Never kept: passwords, codes, card or ID numbers."""
import json
import re
import time
from pathlib import Path

FILE = Path(__file__).with_name("facts.json")
SECRET = re.compile(r"pass(?:word|code|phrase)|\bpin\b|\bcvv\b|card number|social security|\bssn\b|\biban\b|account number|routing|passport|licen[sc]e number|\bapi\b|\btoken\b|secret|\d(?:[ -]?\d){8,}", re.I)
MAILBOX = re.compile(r"[-–—] ([\w.+-]+@[\w-]+(?:\.[\w-]+)+) [-–—] (?:[\w .'&]{1,50} )?(?:Gmail|Outlook|Mail|Yahoo|Proton)\b", re.I)
MOST = 120


def _key(k):
    k = " ".join(re.findall(r"[^\W_]+(?:'[a-z]+)?", str(k).lower()))
    k = re.sub(r"^(?:my|the|user'?s?|his|her)\s+", "", k)
    return re.sub(r"\s+(?:is|name|called)$|'s(?: name)?$", "", k)[:50]


class Me:
    def __init__(self, path=FILE):
        self.path, self.facts = path, {}
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
            self.facts = {str(k): v for k, v in d.items() if isinstance(v, dict) and v.get("is")}
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self):
        if self.path:
            try:
                Path(self.path).write_text(json.dumps(self.facts, ensure_ascii=False, indent=0), encoding="utf-8")
            except OSError:
                pass

    def add(self, key, value):
        """True when it's kept. An empty value forgets it."""
        k, v = _key(key), " ".join(str(value or "").split())[:120]
        if not k:
            return False
        if not v:
            gone = self.facts.pop(k, None)
            self._save()
            return bool(gone)
        if SECRET.search(f"{k} {v}"):
            return False
        self.facts[k] = {"is": v, "at": int(time.time())}
        while len(self.facts) > MOST:
            self.facts.pop(min(self.facts, key=lambda x: self.facts[x].get("at", 0)))
        self._save()
        return True

    def forget(self):
        self.facts.clear()
        if self.path:
            Path(self.path).unlink(missing_ok=True)

    def lines(self, text="", most=14):
        """The facts for the AI: what has to do with these words first, then the newest."""
        want = {w for w in re.findall(r"[a-z]{3,}", text.lower())}
        score = lambda k: (len(want & set(re.findall(r"[a-z]{3,}", f"{k} {self.facts[k]['is']}".lower()))), self.facts[k].get("at", 0))
        return " · ".join(f"{k} = {self.facts[k]['is']}" for k in sorted(self.facts, key=score, reverse=True)[:most])

    def address(self, wait=0.0):
        """Your own e-mail address, or "". What you said yourself counts first. Otherwise the open mailbox shows it in its
        window title: "Inbox (3) - you@gmail.com - Gmail - Google Chrome"."""
        import winctl
        told = [f for k in ("email", "email address", "e mail", "e mail address", "mail", "mail address") if "@" in (f := self.facts.get(k) or {"is": ""})["is"]]
        if mine := next((f["is"] for f in told if not f.get("seen")), ""):
            return mine
        end = time.monotonic() + wait
        while True:
            for _, title in winctl.list_windows():
                if m := MAILBOX.search(title):
                    if self.facts.get("email", {}).get("is") != m[1] and self.add("email", m[1]):
                        self.facts["email"]["seen"] = True          # only seen, not said: another mailbox may replace it
                        self._save()
                    return m[1]
            if told or time.monotonic() > end:
                return told[0]["is"] if told else ""
            time.sleep(.2)

    # ----- people -----
    @staticmethod
    def _app(app):
        return " ".join(re.findall(r"[a-z]+", re.split(r"\s[-–—]\s", str(app))[-1].lower()))[:24]

    def person(self, who, app=""):
        """'my sister' -> 'Nora', 'ali' on WhatsApp -> 'Ali Raza' (you said which one last time)."""
        w = _key(who)
        for k in (f"{w} on {self._app(app)}", w):
            if k in self.facts:
                v = self.facts[k]["is"]
                again = self.facts.get(f"{_key(v)} on {self._app(app)}")
                return again["is"] if again else v
        return ""

    def met(self, who, real, app=""):
        if _key(who) and _key(who) != _key(real):
            self.add(f"{_key(who)} on {self._app(app)}", real)


ME = Me()
