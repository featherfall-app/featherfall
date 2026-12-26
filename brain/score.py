"""How good was Featherfall? Reads the last session.log and counts, per way of working and per AI model: right, wrong, time, cost.

    py score.py            the last session
    py score.py --all      every session so far (scores.csv)

A task counts as WRONG when Featherfall said it failed, when you complained right after it ("you did it wrong", "that's not it"),
or when you asked nearly the same thing again. So the real score is LOWER: a mistake you said nothing about is not seen (Dec 22: 82% here, 56% when checked by hand).
Say "good job" or "that was wrong" after a task and the score gets better. Everything stays on your PC.
"""
import csv
import difflib
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
FAILED = re.compile(r"\b(?:couldn't|could not|can't|cannot|didn't (?:open|work|answer|save|show)|no (?:open window|file|folder|free picture)|not found|isn't open|nothing called|I haven't)\b", re.I)
WAYS = ("no AI", "AI understands, PC does it", "autopilot", "talk, teach, draw", "AI picks the tool")


def requests(log: str):
    import corrections
    out, cur = [], None
    for line in log.splitlines():
        if line.startswith("YOU SAID: "):
            cur = {"said": line[10:].strip(), "lines": []}
            out.append(cur)
        elif cur is not None:
            cur["lines"].append(line)
    rows = []
    for n, r in enumerate(out):
        b = "\n".join(r["lines"])
        models = re.findall(r"AI call \d+: first step after \d+ ms \((.+?)\)", b)
        mind = re.search(r"UNDERSTOOD: .* · (\S+) (\d+) ms", b)
        auto = re.search(r"AUTOPILOT ([✓✗]) (.*) · ([\d.]+) s · \d+ AI calls? · cost ≈ \$([\d.]+)", b)
        talk = re.search(r"  done in (\d+) ms · model (\S+)(?:.*?cost ≈ \$([\d.]+))?", b)
        local = re.search(r"⚡ LOCAL (.*) · (\d+) ms · no AI", b)
        ms = int(mind[2]) if mind else 0
        tool = re.search(r"⚡ TOOLS ([✓✗]).*\((\d+) ms\)", b)
        if tool and not auto:
            way, ok, ms, cost = WAYS[4], tool[1] == "✓", ms + int(tool[2]), 0.0
        elif auto:
            way, ok, ms, cost = "autopilot", auto[1] == "✓", ms + float(auto[3]) * 1000, float(auto[4])
        elif local:
            way, ok, ms, cost = WAYS[1] if mind else WAYS[0], not FAILED.search(local[1]), ms + int(local[2]), 0.0
        elif talk:
            way, ok, ms, cost = WAYS[3], True, ms + int(talk[1]), float(talk[3] or 0)
        else:
            continue                                       # just talk, or a question back
        used = models or ([mind[1]] if mind else []) + ([talk[2]] if talk and not local else [])
        why = "" if ok else "it said so"
        for later in out[n + 1:n + 2]:
            t = later["said"].lower().strip(" .!?")
            if ok and corrections.complaint(t) or re.search(r"^(?:no )?(?:that|this) (?:was|is) (?:wrong|not right|not it)\b", t):
                ok, why = False, "you complained"
            elif ok and len(t.split()) > 2 and difflib.SequenceMatcher(None, t, r["said"].lower()).ratio() > .86:
                ok, why = False, "you had to say it again"
        rows.append({"said": r["said"][:80], "way": way, "models": "+".join(dict.fromkeys(re.sub(r"^claude-|-\d.*$|-120b|-27b", "", m) for m in used)), "ok": int(ok), "sec": round(ms / 1000, 2), "cost": cost, "why": why})
    return rows


def table(rows) -> str:
    def line(name, some):
        if not some:
            return ""
        good, secs = sum(int(r["ok"]) for r in some), [float(r["sec"]) for r in some]
        return f"  {name:30} {len(some):4}   {good:4}   {100 * good / len(some):3.0f}%   {statistics.median(secs):6.2f} s  {sum(secs):7.0f} s   ${sum(float(r['cost']) for r in some):.4f}\n"
    out = f"  {'':30} {'asked':>4}  right  score  usual time  all time   cost\n" + line("everything", rows)
    out += "".join(line(w, [r for r in rows if r["way"] == w]) for w in WAYS)
    names = sorted({m for r in rows for m in r["models"].split("+") if m})
    out += "".join(line(f"with {m}", [r for r in rows if m in r["models"].split("+")]) for m in names)
    return out


def save(rows):
    """Adds this session to scores.csv (numbers and models only, not what you said)."""
    f = HERE / "scores.csv"
    fresh, day = not f.exists(), time.strftime("%Y-%m-%d %H:%M")
    with open(f, "a", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        if fresh:
            w.writerow(["when", "way", "models", "ok", "sec", "cost"])
        w.writerows([day, r["way"], r["models"], r["ok"], r["sec"], r["cost"]] for r in rows)


def finish():
    """At the end of a session: the table, right in the window."""
    try:
        rows = requests((HERE / "session.log").read_text(encoding="utf-8", errors="ignore"))
        if len(rows) >= 3:
            print("\nTHIS SESSION (at best: mistakes you didn't mention aren't counted):\n" + table(rows))
            save(rows)
        import claude
        to = claude.SENT["to"]
        print("\nPictures of your screen that went to Claude: " + (f"{sum(to.values())} ({', '.join(f'{n} to {m}' for m, n in to.items())}). None was saved." if to else "none."))
    except Exception as e:
        print(f"(no score: {e})")


if __name__ == "__main__":
    if "--all" in sys.argv:
        f = HERE / "scores.csv"
        print(table(list(csv.DictReader(open(f, encoding="utf-8")))) if f.exists() else "no sessions scored yet")
    else:
        rows = requests((HERE / "session.log").read_text(encoding="utf-8", errors="ignore"))
        print(table(rows))
        for r in rows:
            if not r["ok"]:
                print(f"  ✗ {r['said']}   ({r['why']})")
