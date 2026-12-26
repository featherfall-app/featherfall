"""The drawing kit: the AI names a ready-made part ("use":"car", "graph":"x^2-4", "write":[...]) and this draws it.
Few words from the AI = fast and nearly free, and the result is always clean. It also checks the AI's drawings and
algebra before you see them; a bad one is rejected and the stronger model takes over (providers.py)."""
import copy
import math
import re
import xml.etree.ElementTree as ET

import library
import objects
from library import B, G, O, P, R, W, Y, part


class Struggle(Exception):
    """The AI's step isn't good enough to show."""


# ---------- 3D parts library ----------
def _ring(n, r, fn):
    return [fn(r * math.cos(6.2832 * i / n), r * math.sin(6.2832 * i / n), 360 * i / n) for i in range(n)]


EXTRA = {
    "person": lambda: [part("sphere", (0, 1.05, 0), (.5,) * 3, "#f2c9a1"), part("capsule", (0, .3, 0), (1.1, 1, .8), B), *[part("capsule", (x, .3, 0), (.32, .9, .32), "#f2c9a1", rot=(0, 0, r)) for x, r in ((-.42, -14), (.42, 14))], *[part("capsule", (x, -.6, 0), (.4, 1, .4), "#475569") for x in (-.15, .15)]],
    "battery": lambda: [part("cylinder", (0, -.15, 0), (.9, 1.5, .9), "#1f2937"), part("cylinder", (0, .7, 0), (.9, .3, .9), "#f5b942"), part("cylinder", (0, .92, 0), (.35, .16, .35), "#e2e8f0")],
    "bulb": lambda: [part("sphere", (0, .35, 0), (1.3,) * 3, Y, opacity=.45, motion={"type": "pulse", "speed": 1.5, "size": .04}), part("torus", (0, .3, 0), (.6, .5, .3), O), part("cylinder", (0, -.55, 0), (.6, .6, .6), "#94a3b8"), part("cylinder", (0, -.92, 0), (.3, .14, .3), "#334155")],
    "magnet": lambda: [part("box", (-.5, 0, 0), (1, .5, .5), R, label="N"), part("box", (.5, 0, 0), (1, .5, .5), B, label="S")],
    "gear": lambda: [part("cylinder", rot=(90, 0, 0), size=(1.5, .35, 1.5), color="#94a3b8"), *_ring(10, .82, lambda x, y, a: part("box", (x, y, 0), (.3, .26, .35), "#94a3b8", rot=(0, 0, a))), part("cylinder", rot=(90, 0, 0), size=(.4, .4, .4), color="#1f2937")],
    "table": lambda: [part("box", (0, .5, 0), (2, .12, 1.2), "#9a6238"), *[part("box", (x, -.1, z), (.12, 1.15, .12), "#7c4a24") for x in (-.88, .88) for z in (-.48, .48)]],
    "computer": lambda: [part("box", (0, .3, 0), (1.9, 1.15, .1), "#1f2937"), part("box", (0, .3, .06), (1.75, 1, .02), B), part("box", (0, -.4, 0), (.2, .3, .1), "#64748b"), part("box", (0, -.58, .1), (.8, .06, .5), "#64748b"), part("box", (0, -.6, .75), (1.5, .07, .5), "#94a3b8")],
    "eye": lambda: [part("sphere", size=(1.8,) * 3, color="#f8fafc", opacity=.5), part("sphere", (.68, 0, 0), (.5, .85, .85), B), part("sphere", (.86, 0, 0), (.16, .4, .4), "#111827", label="pupil"), part("sphere", (.45, 0, 0), (.35, .75, .75), "#e0f2fe", opacity=.6, label="lens"), part("cylinder", (-1.05, -.05, 0), (.25, .6, .25), O, rot=(0, 0, 90), label="optic nerve")],
    "helicopter": lambda: [
        part("sphere", (.35, 0, 0), (1.9, 1.35, 1.3), R), part("sphere", (.85, .08, 0), (1.15, 1.0, 1.12), "#38bdf8", opacity=.6),
        part("cone", (-1.35, .16, 0), (.5, 2.0, .5), R, rot=(0, 0, 90)), part("box", (-2.25, .48, 0), (.4, .75, .08), R), part("box", (-1.95, .16, 0), (.35, .07, .95), "#e2e8f0"),
        part("cylinder", (.3, .85, 0), (.16, .45, .16), "#94a3b8"), part("cylinder", (.3, 1.08, 0), (.34, .12, .34), "#475569"),
        *[part("box", (.3, 1.12, 0), (4.3, .04, .24), "#1f2937", rot=(0, a, 0), motion={"type": "spin", "axis": "y", "speed": 11}) for a in (0, 90)],
        *[part("box", (-2.3, .55, .12), (.95, .12, .04), "#1f2937", rot=(0, 0, a), motion={"type": "spin", "axis": "z", "speed": 12}) for a in (0, 90)],
        *[part("cylinder", (.3, -1.0, z), (.1, 2.3, .1), "#64748b", rot=(0, 0, 90)) for z in (-.6, .6)],
        *[part("cylinder", (x, -.72, z), (.07, .65, .07), "#64748b", rot=(14 if z < 0 else -14, 0, 0)) for x in (-.15, .75) for z in (-.5, .5)]],
    "volcano": lambda: [part("cone", (0, -.2, 0), (2.4, 1.6, 2.4), "#7c4a24"), part("cylinder", (0, .5, 0), (.45, .3, .45), R), *_ring(5, .3, lambda x, z, a: part("sphere", (x, .95, z), (.2,) * 3, O, motion={"type": "bob", "axis": "y", "speed": 1 + a / 400, "size": .3}))],
}


def _models():
    pick = lambda f, i=0: (lambda: f()["steps"][i]["model"]["parts"])
    out = {n: (lambda n=n: library.simple(n)["steps"][0]["model"]["parts"]) for n in ("rocket", "car", "house", "tree", "robot", "snowman")}
    out.update(plane=pick(library.plane), engine=pick(library.engine), atom=pick(library.atom), water=pick(library.water), dna=pick(library.dna), cell=pick(library.cell), solar_system=pick(library.solar), earth_moon=pick(library.earth_moon))
    return {**out, **EXTRA}


MODELS = _models()
library.TOPICS += [(rf"{n if n != 'bulb' else '(?:light ?)?bulb'}s?", (lambda n=n: library.lesson(n.title(), {"say": "", "model": {"parts": MODELS[n]()}}))) for n in EXTRA if n not in ("eye", "table", "computer")]


def flying_rocket():
    """A rocket with fire under it, rising and hovering, with bits of flame shooting down."""
    up = {"type": "bob", "axis": "y", "speed": 1.6, "size": .35}
    body = [{**p, "motion": dict(up)} for p in library.simple("rocket")["steps"][0]["model"]["parts"][:-2]] + [part("sphere", (0, .5, .42), (.4, .4, .15), B, motion=dict(up))]
    fire = [part("cone", (0, -1.95, 0), (.75, 1.3, .75), O, rot=(180, 0, 0), motion=dict(up)), part("cone", (0, -1.8, 0), (.42, .85, .42), Y, rot=(180, 0, 0), motion=dict(up))]
    sparks = [part("sphere", (x, y, z), (s,) * 3, c, opacity=.85, motion={"type": "bob", "axis": "y", "speed": v, "size": .55}) for x, y, z, s, c, v in (
        (.12, -2.9, .1, .26, O, 7), (-.18, -3.1, 0, .2, Y, 9), (.02, -3.4, -.12, .16, R, 11), (.22, -3.3, -.05, .13, Y, 8), (-.08, -2.75, .15, .22, R, 6))]
    return library.lesson("Rocket", {"say": "", "model": {"parts": body + fire + sparks}})


_MORE = r"(?: (?:with|where|that|which|is|are|has|having|you|can|see|the|its|an?|and|it|in|uh|like|really|accurate|of|on|my|this|manually|actually|fire|flames?|coming|out|from|downside|bottom|below|under|underneath|going|upwards?|up|flying|launching|taking|off|moving|rotors?|blades?|propellers?|spinning|rotating|turning|top|screen))*"
library.TOPICS.insert(0, (rf"rockets?(?=.*\b(?:fire|flames?|flying|launching|upwards?|taking off)\b){_MORE}", flying_rocket))
library.TOPICS.insert(0, (rf"helicopters?{_MORE}", lambda: library.lesson("Helicopter", {"say": "", "model": {"parts": MODELS["helicopter"]()}})))
library.TOPICS.append((r"(?:human )?eye(?:ball)?s?", lambda: library.lesson("The eye", {"say": "Light enters through the pupil, the lens focuses it, and the optic nerve carries the picture to your brain.", "model": {"parts": EXTRA["eye"]()}})))
MODEL_ALIAS = {"airplane": "plane", "aeroplane": "plane", "human": "person", "man": "person", "lightbulb": "bulb", "laptop": "computer", "earth": "earth_moon", "molecule": "water"}


for _n in ("rocket", "robot", "snowman", "helicopter", "engine", "dna", "cell", "eye", "solar_system"):
    if _n in MODELS and _n.replace("_", " ") not in objects.THINGS:
        objects.THINGS[_n.replace("_", " ")] = (MODELS[_n], O, W, {})


def _v(a, d=(0, 0, 0)):
    try:
        return [float(x) for x in a][:3] if isinstance(a, (list, tuple)) and len(a) >= 3 else list(d)
    except (TypeError, ValueError):
        return list(d)


def thing(p, at, scale):
    """Something from objects.py with settings: {"use":"car","color":"#2f80ff","count":3,"moving":true,"forces":{"push":5}}"""
    c = p.get("color")
    c = objects.COLORS.get(str(c).lower(), c) if c else None
    f = p.get("forces")
    try:
        n = max(1, min(12, int(p.get("count") or 1)))
    except (TypeError, ValueError):
        n = 1
    more = {k: v for k, v in p.items() if k in ("legs", "neck", "body", "fat", "head", "snout", "ears", "tail", "horns", "marks", "mane", "wings", "teeth", "n", "floors", "hat", "petals", "cars", "speed") and isinstance(v, (int, float, str))}
    parts, _ = objects.make(str(p["use"]), c if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) else None, n, bool(p.get("moving")),
                            {k: v for k, v in f.items() if isinstance(v, (int, float))} if isinstance(f, dict) else bool(f), **more)
    x0, x1, y0, y1 = objects.bounds(parts)
    k = scale * 2 / max(.01, x1 - x0, y1 - y0)
    parts = objects.move(parts, at[0] - (x0 + x1) / 2 * k, at[1] - (y0 + y1) / 2 * k, at[2], k)
    if scale < .8 or p.get("label"):
        for q in parts:
            q.pop("label", None)
    if p.get("label"):
        parts[0]["label"] = str(p["label"])[:40]
    m = p.get("motion")
    if isinstance(m, dict) and m.get("type") in ("orbit", "bob"):
        for q in parts:
            if "at" in q and "motion" not in q:
                q["motion"] = {**m, "around": [round(_v(m.get("around"))[i] + q["at"][i] - at[i], 3) for i in range(3)]}
    return parts


def place(name, at=(0, 0, 0), scale=1.0, label=None, color=None, motion=None):
    """A ready-made object, about 2 units big at scale 1, moved to `at`."""
    parts = copy.deepcopy(MODELS[name]())
    lo, hi = [9e9] * 3, [-9e9] * 3
    for p in parts:
        for q in ((p["from"], p["to"]) if "from" in p else (p["at"],)):
            for i in range(3):
                h = 0 if "from" in p else abs(p["size"][i]) / 2
                lo[i], hi[i] = min(lo[i], q[i] - h), max(hi[i], q[i] + h)
    k = scale * 2 / max(.01, *(hi[i] - lo[i] for i in range(3)))
    mv = lambda q: [round(q[i] * k + at[i], 3) for i in range(3)]
    for p in parts:
        if "from" in p:
            p["from"], p["to"], p["width"] = mv(p["from"]), mv(p["to"]), round(p.get("width", .05) * k, 3)
        else:
            p["at"], p["size"] = mv(p["at"]), [round(s * k, 3) for s in p["size"]]
            m = p.get("motion")
            if m:
                if m["type"] == "orbit":
                    m["around"] = mv(_v(m.get("around")))
                elif m["type"] == "bob":
                    m["size"] = round(m.get("size", .3) * k, 3)
        if scale < .8 or label:
            p.pop("label", None)               # small copies would be a mess of words
    if color and isinstance(color, str):
        max((p for p in parts if "size" in p), key=lambda p: p["size"][0] * p["size"][1] * p["size"][2])["color"] = color
    if motion and isinstance(motion, dict):
        for p in parts:
            if "at" in p and "motion" not in p and motion.get("type") in ("orbit", "bob"):
                p["motion"] = {**motion, "around": [round(_v(motion.get("around"))[i] + p["at"][i] - at[i], 3) for i in range(3)]}
    if label:
        next(p for p in parts)["label"] = str(label)[:40]
    return parts


def expand_model(m: dict) -> dict:
    out = []
    parts = m.get("parts")
    if not isinstance(parts, list):
        parts = [m] if m.get("use") or m.get("build") else []
    for p in parts:
        if not isinstance(p, dict):
            continue
        name = str(p.get("use") or (p.get("shape") if p.get("shape") in MODELS else "") or "").lower().replace(" ", "_")
        name = MODEL_ALIAS.get(name, name)
        if p.get("build"):                      # a whole object in the short language of objects.py
            asked = len([x for x in re.split(r"[;\n]+", str(p["build"])) if x.strip()])
            made = objects.build(p["build"], *(objects.COLORS.get(str(c).lower(), c) if c else d for c, d in ((p.get("color"), objects.C["O"]), (p.get("color2"), objects.C["W"]))))
            try:
                scale = max(.05, min(10, float(p.get("scale", 1))))
            except (TypeError, ValueError):
                scale = 1
            if asked >= 4 and len(made) < asked * .6:
                raise Struggle(f"only {len(made)} of {asked} parts were readable")        # the stronger model tries again
            out += objects.move(made, *_v(p.get("at")), scale)
            continue
        if p.get("use") and (old := objects.noun(str(p["use"]))) and not callable(objects.THINGS[old][0]):
            try:
                scale = max(.05, min(10, float(p.get("scale", 1))))
            except (TypeError, ValueError):
                scale = 1
            try:
                out += thing(p, _v(p.get("at")), scale)
                continue
            except Exception:
                pass                            # a setting that makes no sense: the plain one, below
        if name in MODELS:
            try:
                scale = max(.05, min(10, float(p.get("scale", 1))))
            except (TypeError, ValueError):
                scale = 1
            out += place(name, _v(p.get("at")), scale, p.get("label"), p.get("color"), p.get("motion"))
        elif p.get("shape"):
            out.append(p)
    if not out:
        raise Struggle("empty 3D model")
    return {**{k: v for k, v in m.items() if k in ("title", "spin")}, "parts": out[:objects.MAX]}


# ---------- 2D symbols: <use href='#sun' x='..' y='..' width='100' height='100' stroke='#facc15'/> ----------
SYM = {
    "person": "<circle cx='50' cy='22' r='15'/><path d='M50 37 V68 M22 50 H78 M50 68 L30 96 M50 68 L70 96'/>",
    "sun": "<circle cx='50' cy='50' r='20'/><path d='M50 8 V20 M50 80 V92 M8 50 H20 M80 50 H92 M20 20 L29 29 M71 71 L80 80 M20 80 L29 71 M71 29 L80 20'/>",
    "cloud": "<path d='M25 72 H76 A17 17 0 0 0 76 38 A25 25 0 0 0 30 36 A18 18 0 0 0 25 72 Z'/>",
    "tree": "<path d='M50 94 V60 M50 62 A24 24 0 1 1 51 62'/><path d='M50 74 L64 62'/>",
    "house": "<path d='M14 50 L50 16 L86 50 M24 42 V88 H76 V42 M42 88 V62 H58 V88'/>",
    "car": "<path d='M8 66 V52 L26 48 L38 32 H66 L78 48 L92 52 V66 Z'/><circle cx='28' cy='68' r='9'/><circle cx='72' cy='68' r='9'/>",
    "battery": "<path d='M10 34 H82 V66 H10 Z M82 44 H90 V56 H82 M24 50 H36 M30 44 V56 M58 50 H70'/>",
    "bulb": "<path d='M38 70 Q38 60 30 52 A25 25 0 1 1 70 52 Q62 60 62 70 Z M40 80 H60 M44 90 H56'/>",
    "resistor": "<path d='M4 50 H22 L28 34 L40 66 L52 34 L64 66 L74 34 L80 50 H96'/>",
    "switch": "<path d='M4 60 H30 M70 60 H96 M30 60 L66 34'/><circle cx='30' cy='60' r='4'/><circle cx='70' cy='60' r='4'/>",
    "computer": "<path d='M12 18 H88 V68 H12 Z M50 68 V82 M32 84 H68'/>",
    "phone": "<path d='M32 8 H68 V92 H32 Z M46 82 H54'/>",
    "server": "<path d='M20 12 H80 V36 H20 Z M20 40 H80 V64 H20 Z M20 68 H80 V92 H20 Z M30 24 H36 M30 52 H36 M30 80 H36'/>",
    "database": "<path d='M20 22 A30 11 0 0 0 80 22 A30 11 0 0 0 20 22 V78 A30 11 0 0 0 80 78 V22 M20 50 A30 11 0 0 0 80 50'/>",
    "globe": "<circle cx='50' cy='50' r='38'/><path d='M12 50 H88 M50 12 Q22 50 50 88 Q78 50 50 12'/>",
    "gear": "<circle cx='50' cy='50' r='12'/><circle cx='50' cy='50' r='27'/><path d='M50 23 V12 M50 77 V88 M23 50 H12 M77 50 H88 M31 31 L23 23 M69 69 L77 77 M31 69 L23 77 M69 31 L77 23'/>",
    "flask": "<path d='M40 10 H60 M43 10 V38 L18 84 Q16 90 24 90 H76 Q84 90 82 84 L57 38 V10 M29 66 H71'/>",
    "book": "<path d='M50 24 Q30 12 10 20 V80 Q30 72 50 84 Q70 72 90 80 V20 Q70 12 50 24 V84'/>",
    "clock": "<circle cx='50' cy='50' r='38'/><path d='M50 26 V50 L66 60'/>",
    "lock": "<path d='M24 46 H76 V88 H24 Z M34 46 V32 A16 16 0 0 1 66 32 V46 M50 62 V72'/>",
    "coin": "<circle cx='50' cy='50' r='36'/><path d='M62 36 Q50 26 40 36 Q36 48 50 50 Q66 52 61 64 Q50 75 38 64 M50 24 V76'/>",
    "heart": "<path d='M50 86 L16 50 A20 20 0 0 1 50 26 A20 20 0 0 1 84 50 Z'/>",
    "drop": "<path d='M50 12 Q78 50 78 64 A28 28 0 0 1 22 64 Q22 50 50 12 Z'/>",
    "magnet": "<path d='M20 14 V52 A30 30 0 0 0 80 52 V14 H60 V52 A10 10 0 0 1 40 52 V14 Z M20 30 H40 M60 30 H80'/>",
    "eye": "<path d='M8 50 Q50 10 92 50 Q50 90 8 50 Z'/><circle cx='50' cy='50' r='15'/><circle cx='50' cy='50' r='5'/>",
    "arrow": "<path d='M8 50 H90 M72 34 L90 50 L72 66'/>",
}
STYLE = library.CSS.replace("</style>", "text{font-family:'Segoe UI',sans-serif;font-weight:600}text:not([font-size]){font-size:28px}text:not([fill]){fill:#fff}symbol{overflow:visible}</style>")


def dress_svg(svg: str) -> str:
    """Adds the shared style and the symbols it uses, then checks that it's a proper drawing."""
    from lesson import clean_svg
    s = clean_svg(svg)
    if not s:
        raise Struggle("no complete drawing")
    s = re.sub(r"&(?!#?\w+;)", "&amp;", s)
    s = re.sub(r"\bxlink:href", "href", s)
    s = re.sub(r"&(?:nbsp|middot|times|rarr|larr|pi|deg|theta|alpha|beta|minus|divide);", lambda m: {"nbsp": " ", "middot": "·", "times": "×", "rarr": "→", "larr": "←", "pi": "π", "deg": "°", "theta": "θ", "alpha": "α", "beta": "β", "minus": "−", "divide": "÷"}[m[0][1:-1]], s)
    names = {n for n in re.findall(r"href=[\"']#([\w-]+)[\"']", s) if n in SYM and f"id='{n}'" not in s and f'id="{n}"' not in s}
    # symbols need a size; and they draw as outlines in the colour of "stroke"
    def use(m):
        t = m[0]
        if re.search(rf"href=[\"']#(?:{'|'.join(names)})[\"']", t) if names else False:
            for k in ("width", "height"):
                if not re.search(rf"\s{k}=", t):
                    t = t.replace("<use", f"<use {k}='100'", 1)
            if " stroke=" not in t:
                t = t.replace("<use", "<use stroke='#ffffff'", 1)
        return t
    s = re.sub(r"<use\b[^>]*>", use, s)
    defs = "".join(f"<symbol id='{n}' viewBox='0 0 100 100'><g fill='none' stroke-width='5' stroke-linecap='round' stroke-linejoin='round'>{SYM[n]}</g></symbol>" for n in sorted(names))
    head = re.match(r"<svg[^>]*>", s)
    own = "<style" in s                        # it brought its own animation names: keep those
    s = s[:head.end()] + ("" if own and not defs else STYLE if not own else "") + (f"<defs>{defs}</defs>" if defs else "") + s[head.end():]
    if "viewBox" not in head[0]:
        s = s.replace("<svg", "<svg viewBox='0 0 800 500'", 1)
    try:
        root = ET.fromstring(s)
    except ET.ParseError as e:
        raise Struggle(f"broken drawing ({e})")
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    skip = {id(d) for x in root.iter() if tag(x) in ("defs", "symbol") for d in x.iter()}
    shapes = [e for e in root.iter() if id(e) not in skip and tag(e) in ("path", "line", "circle", "rect", "polygon", "polyline", "ellipse", "use", "text", "image")]
    if not shapes:
        raise Struggle("empty drawing")
    if any(tag(e) == "use" and (e.get("href") or "").lstrip("#") not in {x.get("id") for x in root.iter()} for e in shapes):
        raise Struggle("used a symbol that doesn't exist")
    boxes = []
    for e in shapes:
        if tag(e) == "text" and not e.get("transform"):
            t = "".join(e.itertext()).strip()
            try:
                x, y = float(e.get("x", 0)), float(e.get("y", 0))
                size = float(re.search(r"[\d.]+", e.get("font-size") or (re.search(r"font-size:\s*([\d.]+)", e.get("style") or "") or [0, "28"])[1])[0])
            except (TypeError, ValueError):
                continue
            wide = len(t) * size * .55
            x -= {"middle": wide / 2, "end": wide}.get(e.get("text-anchor"), 0)
            boxes.append((x, y - size * .75, x + wide, y + size * .15))
    hits = sum(1 for i, a in enumerate(boxes) for b in boxes[:i]
               if min(a[2], b[2]) - max(a[0], b[0]) > 12 and min(a[3], b[3]) - max(a[1], b[1]) > 8)
    if hits >= 2 and "<animate" not in s:
        raise Struggle("labels on top of each other")
    return s


# ---------- worked maths ----------
def nice(line: str) -> str:
    line = re.sub(r"\^\(?(-?\d+)\)?", lambda m: "".join("⁰¹²³⁴⁵⁶⁷⁸⁹"[int(c)] if c.isdigit() else "⁻" for c in m[1]), str(line).replace("**", "^"))
    line = re.sub(r"(?<=[\w)²³])\s*\*\s*(?=[\w(])", " × ", line)
    return re.sub(r"\bsqrt\(?(\w+)\)?", r"√\1", line).replace("-", "−")[:60]


def roots(line: str):
    """Solutions of a one-variable (x) linear or quadratic equation, or None if it isn't one."""
    s = str(line)
    for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹"):
        s = s.replace(c, f"^{i}")
    s = s.replace("−", "-").replace("×", "*").replace("·", "*")
    if re.search(r"[a-wyzA-WYZ?✗≈,√]", s.replace("X", "x")) or s.count("=") != 1:
        return None
    a, b = (library.spoken_math(p) for p in s.split("="))
    if "x" not in a + b or re.search(r"/\(?[^+-]*x", a + b):
        return None
    fa, fb = library.compile_expr(a), library.compile_expr(b)
    if not (fa and fb):
        return None
    try:
        g = lambda x: fa(x) - fb(x)
        c, q, l = g(0), (g(1) + g(-1)) / 2 - g(0), (g(1) - g(-1)) / 2
        if any(abs(q * x * x + l * x + c - g(x)) > 1e-6 for x in (2, 3, -4)) or abs(q) + abs(l) < 1e-9:
            return None
        if abs(q) < 1e-9:
            return [-c / l]
        D = l * l - 4 * q * c
        return [] if D < -1e-9 else sorted({round((-l + s * math.sqrt(max(D, 0))) / (2 * q), 9) for s in (-1, 1)})
    except Exception:
        return None


def changed(old: str, new: str) -> str:
    """The new line with the parts that weren't in the line above in green. "" when the whole line is new."""
    import difflib
    cut = lambda s: re.findall(r"\d+(?:\.\d+)?|[A-Za-z]+[⁰¹²³⁴⁵⁶⁷⁸⁹]*|\S", s)
    a, b = cut(old), cut(new)
    keep = [False] * len(b)
    for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(m.b, m.b + m.size):
            keep[k] = True
    if not b or all(keep) or sum(keep) < 2:
        return ""
    out, at, k = "", 0, 0
    while k < len(b):
        n = k
        while n < len(b) and keep[n] == keep[k]:
            n += 1
        start = at
        for w in b[k:n]:
            at = new.index(w, at) + len(w)
        piece = new[start:at].replace("&", "&amp;").replace("<", "&lt;")
        lead = piece[:len(piece) - len(piece.lstrip())]
        out += piece if keep[k] else f"{lead}<tspan fill='{G}' font-weight='800'>{piece.lstrip()}</tspan>"
        k = n
    return out


def write_svg(lines, wrong_ok=False) -> str:
    lines = [str(x) for x in (lines if isinstance(lines, list) else [lines]) if str(x).strip()][-6:]
    if not lines:
        raise Struggle("nothing written")
    first = None
    for x in lines:                            # every step must still have the same solution(s)
        r = None if wrong_ok else roots(x)          # "show me a wrong answer first"
        if r is None:
            continue
        if first is None:
            first = r
        elif any(all(abs(v - f) > 2e-3 * max(1, abs(f)) for f in first) for v in r) or (first and not r):
            raise Struggle(f"wrong algebra: {x}")
    marks = [""] * len(lines) if wrong_ok else [""] + [changed(nice(a), nice(b)) for a, b in zip(lines, lines[1:])]
    if len(lines) > 1 and re.fullmatch(r"[A-Za-z] = \S{1,12}(?: or .*)?", nice(lines[-1])):
        marks[-1] = ""                           # the answer itself: all of it lights up
    size = min(44, 1250 / max(len(nice(x)) for x in lines))
    top = 250 - 36 * (len(lines) - 1)
    out = []
    for i, x in enumerate(lines):
        last = i == len(lines) - 1
        t = library.tx(400, top + 74 * i, nice(x), Y if last and not marks[i] else W, last, size=round(size))
        if marks[i]:                             # light up exactly what's new in this line (green), so your eye goes there
            t = re.sub(r">[^<]*</text>$", lambda m: f">{marks[i]}</text>", t)
        out.append(t)
    return library.svg(*out)


def graph_svg(exprs) -> str:
    exprs = [str(e) for e in (exprs if isinstance(exprs, list) else [exprs])]
    if len(exprs) == 1 and exprs[0].count("=") == 1 and not re.match(r"\s*(?:y|f\s*\(?x\)?)\s*=", exprs[0]):
        exprs = exprs[0].split("=")              # "2x-4 = 10": draw both sides, the answer is where they cross
    got = library.plot(exprs[:3])
    if not got:
        raise Struggle(f"can't plot {exprs}")
    return got


def growing(cmd: dict):
    """A drawing the AI is still writing. None when there's nothing sensible to show yet."""
    try:
        if cmd.get("model"):
            return {"op": "growing", "model": expand_model(cmd["model"])}
        s = dress_svg(cmd["svg"])
        # shown again and again as it grows, so nothing may restart its drawing animation
        return {"op": "growing", "svg": still(s)}
    except Exception:
        return None


def still(svg: str) -> str:
    return svg.replace("</svg>", "<style>.d,.f{animation:none!important;stroke-dashoffset:0!important;opacity:1!important}</style></svg>", 1) \
        if svg.endswith("</svg>") else svg


def expand(step: dict, wrong_ok=False) -> dict:
    """The AI's short step -> a full drawing. Raises Struggle if it isn't good enough to show."""
    src = {k: step[k] for k in ("model", "graph", "surface", "focus", "write", "svg", "use") if step.get(k)}
    out = {"op": "step", "say": str(step.get("say", "")), "src": src}
    if step.get("use") and not step.get("model"):
        out["model"] = expand_model({"parts": [step]})
    elif isinstance(step.get("model"), dict):
        out["model"] = expand_model(step["model"])
    elif step.get("surface"):
        s = library.surface(step["surface"][0] if isinstance(step["surface"], list) else step["surface"])
        if not s:
            raise Struggle(f"can't draw the surface {step['surface']}")
        out["model"] = s["model"]
    elif step.get("focus"):
        out["focus"] = [str(f)[:40] for f in (step["focus"] if isinstance(step["focus"], list) else [step["focus"]])][:6]
    elif step.get("graph"):
        out["svg"] = graph_svg(step["graph"])
    elif step.get("write"):
        out["svg"] = write_svg(step["write"], wrong_ok)
    elif step.get("svg"):
        out["svg"] = dress_svg(step["svg"])
    elif not out["say"]:
        raise Struggle("empty step")
    return out


def checked(text: str) -> str:
    """The solution of an equation in what was said, worked out here, so the tutor can't get it wrong."""
    m = re.search(r"((?:\bminus |\bnegative )?(?:\d|x\b|\b(?:" + "|".join(library.NUM) + r")\b).*(?:=|\bequals?\b).*)", text)
    if not m:
        return ""
    eq = re.sub(r"\b(?:please|step by step|for me|and|i'?m|i am|how|help|can|could|what|where|but|because|should)\b.*$", "", m[1]).strip()
    s = library.spoken_math(eq)
    r = roots(s.replace("**", "^"))
    if r is None:
        return ""
    ans = " or ".join(f"x = {library._fr(v) if abs(v * 60 - round(v * 60)) < 1e-6 else round(v, 3)}" for v in r) or "no real solution"
    return f"{library.pretty(s)} has the solution {ans}"
