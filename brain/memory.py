"""Memory, so Featherfall builds on what happened before: in this session, and in earlier ones.

Saved as text only in memory.json on this PC (never screenshots). Say "forget everything" to erase it.
"""
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

MAX_TURNS = 8
KEEP = 60
FILE = Path(__file__).with_name("memory.json")


@dataclass
class Memory:
    turns: list = field(default_factory=list)      # this session: [(user_text, featherfall_summary)]
    path: Path | None = None                       # None = don't save (tests)
    past: list = field(default_factory=list)       # earlier sessions: [{"t": time, "you": …, "me": …, "study": bool}]
    problem: str = ""                              # the exercise, with its answer worked out by kit.checked
    tutor_until: float = 0.0                       # while tutoring, what you say is part of the exercise

    @classmethod
    def load(cls, path=FILE):
        m = cls(path=path)
        try:
            m.past = [p for p in json.loads(path.read_text(encoding="utf-8")) if isinstance(p, dict)][-KEEP:]
        except Exception:
            pass
        return m

    def add(self, user: str, featherfall: str, study: bool = False):
        self.turns.append((user.strip()[:300], featherfall.strip()[:600]))
        del self.turns[:-MAX_TURNS]
        if self.path and featherfall:
            self.past.append({"t": int(time.time()), "you": user.strip()[:160], "me": featherfall.strip()[:260],
                              "study": bool(study), "now": True})
            del self.past[:-KEEP]
            try:
                keep = [{k: v for k, v in p.items() if k != "now"} for p in self.past]
                self.path.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

    def forget(self):
        self.turns.clear()
        self.past.clear()
        self.tutor_until = 0.0
        if self.path:
            self.path.unlink(missing_ok=True)

    # ----- tutoring -----
    def tutoring(self) -> bool:
        return time.monotonic() < self.tutor_until

    def keep_tutoring(self, minutes=5):
        self.tutor_until = time.monotonic() + minutes * 60

    def asked(self) -> str:
        """If Featherfall's last words were a question, the request it was about."""
        if self.turns and self.turns[-1][1].rstrip(" ]").endswith("?"):
            return self.turns[-1][0]
        return ""

    def describe(self, lesson=None, study=False) -> str:
        parts = []
        old = [p for p in self.past if not p.get("now") and (p.get("study") or not study)][-(10 if study else 5):]
        if old:
            parts.append("From earlier sessions (oldest first; only bring it up if it helps):")
            for p in old:
                days = int((time.time() - p.get("t", 0)) // 86400)
                parts.append(f"- {'today' if days < 1 else f'{days} day(s) ago'}: user said \"{p.get('you', '')}\"; "
                             f"Featherfall: {str(p.get('me', ''))[:160]}")
        if self.turns:
            parts.append("Conversation so far (oldest first):")
            for u, a in self.turns:
                parts.append(f"User: {u}\nFeatherfall: {a}")
        if lesson and lesson.active:
            steps = " | ".join(f"{i + 1}) {s['say'][:120]}" for i, s in enumerate(lesson.steps))
            parts.append(f'On screen now: "{lesson.title}". Steps so far: {steps}\n'
                         "To continue, extend or change it, reply with ONLY new step lines (no new lesson line).")
            now = lesson.steps[lesson.idx] if 0 <= lesson.idx < len(lesson.steps) else {}
            if now.get("src"):                 # the short form it was made from: far fewer words to send
                parts.append("Current drawing: " + json.dumps(now["src"], ensure_ascii=False, separators=(",", ":"))[:6000])
            elif now.get("model"):
                parts.append("3D model on screen now: " + json.dumps(now["model"], separators=(",", ":"))[:6000])
            elif now.get("svg"):
                parts.append("SVG on screen now: " + now["svg"][:6000])
        now = lesson.title if lesson and lesson.active and lesson.title else self.turns[-1][0] if self.turns else ""
        if now:
            parts.append(f'"it", "that", "this" without a name most likely means the newest topic: "{now[:100]}". Older topics are over.')
        return "\n".join(parts)


def summarize(cmds) -> str:
    """Short description of what Featherfall answered, for the memory."""
    bits = []
    for c in cmds:
        op = c.get("op")
        if op == "say":
            bits.append(str(c.get("text", "")))
        elif op == "lesson":
            bits.append(f'[drew/taught "{c.get("title", "")}"]')
        elif op == "step":
            bits.append(str(c.get("say", ""))[:170])
        elif op in ("point", "circle", "box"):
            bits.append(f"[{op} at {c.get('label') or c.get('el') or c.get('box_2d')}]")
        elif op in ("arrow", "path", "label"):
            bits.append(f"[drew {op}{': ' + str(c['text']) if op == 'label' and c.get('text') else ''}]")
        elif op in ("open", "click", "type"):
            bits.append(f"[{op} {c.get('app') or c.get('el') or ''}]")
    text = " ".join(b for b in bits if b)
    return text if len(text) <= 600 else text[:250] + " … " + text[-340:]     # keep the ending: it may be a question
