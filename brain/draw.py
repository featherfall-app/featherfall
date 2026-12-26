"""Instant drawings: common shapes and 3D objects appear at once, with no AI. Also the voice controls for them."""
import math
import re

COLORS = {"red": "#ff3b30", "blue": "#2f80ff", "green": "#22c55e", "yellow": "#facc15", "orange": "#ff6a2b",
          "purple": "#a855f7", "pink": "#ff5fa2", "white": "#ffffff", "black": "#1b1d22", "cyan": "#22d3ee",
          "gold": "#f5b942", "grey": "#9ca3af", "gray": "#9ca3af", "brown": "#9a6238"}
SOLIDS = {"cube": "box", "box": "box", "sphere": "sphere", "ball": "sphere", "globe": "sphere", "pyramid": "pyramid",
          "cone": "cone", "cylinder": "cylinder", "donut": "torus", "doughnut": "torus", "torus": "torus", "ring": "torus",
          "diamond": "diamond", "gem": "gem", "crystal": "gem", "capsule": "capsule", "pill": "capsule"}
SHAPE_COLOR = {"box": "#ff6a2b", "sphere": "#2f80ff", "pyramid": "#f5b942", "cone": "#22c55e", "cylinder": "#a855f7",
               "torus": "#ff5fa2", "diamond": "#22d3ee", "gem": "#22d3ee", "capsule": "#ff3b30"}
THREE_D = re.compile(r"\b(3d|3-d|three d|three dimensions?|three dimensional|in 3 dimensions)\b")
FLAT = {"circle", "square", "triangle", "rectangle", "star", "heart", "line", "arrow", "oval", "hexagon", "pentagon",
        "figure eight", "figure 8", "infinity", "spiral", "wave", "diamond"}
FILL = re.compile(r"\b(a|an|the|me|some|please|simple|big|small|nice|real|on|my|screen|itself|here|now|just|that i can|"
                  r"move|around|rotate|turn|drag|and|with|mouse|object|shape|model|of|in|color|colored|coloured)\b")
STYLE = ("<style>.d{fill:none;stroke-width:7;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:2600;"
         "stroke-dashoffset:2600;animation:w 1s ease-out forwards}@keyframes w{to{stroke-dashoffset:0}}</style>")


def _poly(n, r=165, turn=-90, inner=None):
    pts = []
    for i in range(n * (2 if inner else 1)):
        rr = inner if inner and i % 2 else r
        a = math.radians(turn + i * 360 / (n * (2 if inner else 1)))
        pts.append(f"{400 + rr * math.cos(a):.0f} {250 + rr * math.sin(a):.0f}")
    return "M" + " L".join(pts) + " Z"


def _curve(f, n=90):
    return "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in (f(i / n) for i in range(n + 1)))


def _path(name):
    t2 = 2 * math.pi
    return {
        "circle": "M400 85 A165 165 0 1 1 399 85", "oval": "M400 130 A230 120 0 1 1 399 130",
        "square": "M250 100 H550 V400 H250 Z", "rectangle": "M190 130 H610 V370 H190 Z", "triangle": _poly(3),
        "hexagon": _poly(6), "pentagon": _poly(5), "star": _poly(5, inner=68), "diamond": _poly(4),
        "line": "M170 250 H630", "arrow": "M170 250 H630 M560 190 L630 250 L560 310",
        "heart": "M400 410 C180 270 230 90 330 105 C375 110 400 150 400 175 C400 150 425 110 470 105 C570 90 620 270 400 410 Z",
        "figure eight": _curve(lambda t: (400 + 100 * math.sin(2 * t2 * t), 250 + 180 * math.sin(t2 * t))),
        "infinity": _curve(lambda t: (400 + 210 * math.sin(t2 * t), 250 + 95 * math.sin(2 * t2 * t))),
        "spiral": _curve(lambda t: (400 + 175 * t * math.cos(4 * t2 * t), 250 + 175 * t * math.sin(4 * t2 * t)), 200),
        "wave": _curve(lambda t: (120 + 560 * t, 250 - 90 * math.sin(3 * t2 * t))),
    }[name]


def instant(text: str):
    """'draw a red cube' -> ('model', {...}); 'draw a circle' -> ('svg', '<svg…>'); else None."""
    m = re.search(r"\b(?:draw|show|make|sketch|create|give)\b (.+)", text)
    if not m:
        return None
    three = bool(THREE_D.search(text)) or bool(re.search(r"\b(rotate|spin|move|drag)\b", text))
    rest = THREE_D.sub(" ", m.group(1)).replace("figure 8", "figure eight")
    color = next((c for w, c in COLORS.items() if re.search(rf"\b{w}\b", rest)), None)
    for w in COLORS:
        rest = re.sub(rf"\b{w}\b", " ", rest)
    name = " ".join(FILL.sub(" ", rest).split())
    if name.endswith("s") and name[:-1] in SOLIDS:
        name = name[:-1]
    if name in SOLIDS and (three or name not in FLAT):
        shape = SOLIDS[name]
        size = {"diamond": [1, 1.5, 1], "torus": [1.4, 1.4, 1.4]}.get(shape, [1, 1, 1])
        return "model", {"title": name, "parts": [{"shape": shape, "size": size, "color": color or SHAPE_COLOR[shape],
                                                   "rot": [70, 0, 0] if shape == "torus" else [0, 0, 0]}]}
    if name in FLAT and not three:
        return "svg", (f"<svg viewBox='0 0 800 500' xmlns='http://www.w3.org/2000/svg'>{STYLE}"
                       f"<path class='d' d='{_path(name)}' stroke='{color or '#ff6a2b'}'/></svg>")
    return None


SPOTS = {"top left": (.17, .2), "top right": (.83, .2), "bottom left": (.17, .72), "bottom right": (.83, .72),
         "top": (.5, .2), "bottom": (.5, .74), "left": (.17, .45), "right": (.83, .45), "center": (.5, .45)}
MOVE = re.compile(r"\b(move|put|place|shift|drag|bring|slide|send|keep|set|take)\b")


def from_thought(th):
    """The tiny brain's idea about the drawing on screen -> a control, or None."""
    i = th.intent
    if not (i.startswith("d_") and th.certain):
        return None
    if i == "d_move":
        import fastpath
        at = fastpath.spot(th.slots.get("place", ""))
        return {"action": "place", "fx": SPOTS[at][0], "fy": SPOTS[at][1], "spot": at} if at else None
    if i == "d_nudge":
        return nudge(f"a bit {th.slots.get('place', '')}")
    if i == "d_view":
        p = th.slots.get("place", "")
        return view(f"the {p} facing me" if "axis" in p else f"from the {p}")
    if i == "d_edit":
        return None                              # changing the drawing itself needs a bigger brain
    if i == "d_color":
        c = COLORS.get(th.slots.get("color", ""))
        return {"action": "color", "color": c} if c else None
    if i in ("d_faster", "d_slower"):
        return {"action": "speed", "by": 2.2 if i == "d_faster" else 0.45}
    return {"action": {"d_remove": "remove", "d_bigger": "bigger", "d_smaller": "smaller", "d_spin": "spin", "d_stop": "stop", "d_apart": "apart", "d_together": "together"}[i]}


def position(text: str):
    """'put the helicopter on the top right side' -> where it should go. "here" = your mouse, "next to X" = that thing."""
    t = re.sub(r"\binstead of .*$|\brather than .*$|\bnot (?:the|in|on) .*$", "", text)
    t = re.sub(r"\b(middle|centre)\b", "center", re.sub(r"\b(upper|up)[ -](?=left|right)", "top ", re.sub(r"\b(lower|down)[ -](?=left|right)", "bottom ", t)))
    t = re.sub(r"\b(left|right)(?: hand)?(?: side)? (top|bottom)\b", r"\2 \1", t)
    m = MOVE.search(t)
    says = re.search(r"\b(?:didn't|did not|doesn't|not) (?:move|put|place)", text)
    if not (m or says):
        return None
    after = t[m.start():] if m else t
    if re.search(r"\b(a bit|a little|slightly|little bit|more)\b", after) and (d := re.search(r"\b(left|right|up|down|higher|lower)\b", after)):
        k = {"left": (-.1, 0), "right": (.1, 0), "up": (0, -.1), "higher": (0, -.1), "down": (0, .1), "lower": (0, .1)}[d[1]]
        return {"action": "nudge", "dx": k[0], "dy": k[1]}
    if re.search(r"\b(?:over |to |right )?here\b|\b(?:where|to) (?:my |the )?(?:mouse|cursor|pointer)\b", after):
        return {"action": "place", "here": True}
    n = re.search(r"\b(next to|beside|near|by|over|onto|on top of|under|below|above) (?:the |my |this )?(.+)$", after)
    if n and not re.search(r"\b(left|right|center|top|bottom|side|corner)\b", n[2]):
        return {"action": "place", "near": n[2], "how": n[1]}
    spot = next((s for s in SPOTS if re.search(rf"\b{s.replace(' ', r'(?: (?:and|the))? ')}\b", after)), None)
    if spot is None and re.search(r"\bup\b", after):
        spot = "top"
    if spot is None and re.search(r"\bdown\b", after):
        spot = "bottom"
    if spot is None and re.search(r"\bcorner\b", after):
        spot = "top right"
    return {"action": "place", "fx": SPOTS[spot][0], "fy": SPOTS[spot][1], "spot": spot} if spot else None


def view(t):
    """'from the top', 'so the z axis faces me' -> which side to look at."""
    m = re.search(r"\b(?:the )?([xyz])[ -]?axis\b.*\b(?:fac(?:e|es|ing)|point(?:s|ing)?|towards?|at) ?(?:to |towards? |at )?(?:the |my )?(?:me|screen|us|front)?", t) or \
        re.search(r"\b(?:from|view from|look from|see) (?:the )?(top|above|bottom|below|front|back|behind|left|right|side)\b", t) or \
        re.search(r"^(top|front|side|back) view$", t)
    if not m:
        return None
    return {"action": "view", "side": {"z": "top", "x": "right", "y": "front", "above": "top", "below": "bottom", "behind": "back", "side": "right"}.get(m[1], m[1])}


def nudge(t):
    """'a bit on the upside', 'yeah a little bit up', 'more to the left' (after moving a drawing)."""
    if len(t.split()) > 8 or re.search(r"\b(scroll|page|window|volume|sound|turn)\b", t):
        return None
    d = re.search(r"\b(up ?side|upper|up|higher|down ?side|down|lower|left|right|top|bottom)\b", t)
    if not d or not re.search(r"\b(bit|little|slightly|more|further|touch)\b", t) or re.search(r"\bupside down\b", t):
        return None
    k = d[1].replace(" ", "")
    dx, dy = (-.09, 0) if k == "left" else (.09, 0) if k == "right" else (0, -.09) if k in ("upside", "upper", "up", "higher", "top") else (0, .09)
    return {"action": "nudge", "dx": dx, "dy": dy}


def control(text: str):
    """Voice controls for a 3D object on screen -> {"action": …} or None."""
    t = text
    where = position(t)
    if where:
        return where
    v = view(t)
    if v:
        return v
    if re.search(r"\b(static|stationary|not (?:moving|rotating|spinning))\b|\bstop (?:it |the \w+ )?(?:from )?(?:rotating|spinning|moving|turning)", t):
        return {"action": "stop"}
    if re.search(r"\b(faster|quicker|speed (?:it |this )?up|(?:rotat\w+|spin\w*) (?:\w+ )?(?:fast|quick\w*))\b", t):
        much = re.search(r"\b(thousand|hundred|million|super|really|way|much|lot|very)\b", t)
        return {"action": "speed", "by": 5 if much else 2.2}
    if re.search(r"\b(slower|slow (?:it |this )?down|slowly)\b", t):
        return {"action": "speed", "by": 0.45}
    if re.search(r"\b(?:take|pull|split|break) (?:it|this|that|everything)? ?(?:apart|open|into (?:its )?(?:parts|pieces))\b|\bexplode\b|\bshow (?:me )?(?:all )?(?:the|its) (?:parts|pieces|inside)\b", t):
        return {"action": "apart"}
    if re.search(r"\b(?:put|join) (?:it|this|that|them|everything)? ?(?:back )?together\b|\bassemble\b", t):
        return {"action": "together"}
    if len(t.split()) > 9 or re.search(r"\b(?:didn't|don't|not)\b", t):
        return None
    if re.search(r"\b(stop|freeze|still|hold)\b", t):
        return {"action": "stop"}
    c = next((c for w, c in COLORS.items() if re.search(rf"\b{w}\b", t)), None)
    if c and re.search(r"\b(make|change|turn|color|colour|paint|it)\b", t) and not re.search(r"\b(the|a) \w+ (to|\w+)$", t):
        return {"action": "color", "color": c}
    if re.search(r"\bupside down\b", t):
        return {"action": "flip"}
    turn = re.search(r"\b(rotate|turn|spin|tilt|show me the)\b", t)
    d = re.search(r"\b(left|right|up|down|top|bottom|back)\b", t)
    if turn and d:
        return {"action": {"top": "down", "bottom": "up", "back": "flip"}.get(d.group(1), d.group(1))}
    if re.search(r"\b(flip|upside down)\b", t):
        return {"action": "flip"}
    if re.search(r"\b(rotate|spin|turn)\b", t) and not re.search(r"\b(on|off)\b", t):
        return {"action": "spin"}
    if re.search(r"\b(bigger|larger|zoom in|closer|enlarge)\b", t):
        return {"action": "bigger"}
    if re.search(r"\b(smaller|zoom out|shrink|farther)\b", t):
        return {"action": "smaller"}
    return None


THING = r"(?:doodles?|stuff|drawings?|diagrams?|shapes?|circle|square|triangle|star|heart|figure|eight|object|model|cube|animation|sketch|board|" \
        r"whiteboard|picture|image|display|overlay|lines?|arrows?|yourself|screen|everything|all|lesson|plane|airplane)"
CLEAR = re.compile(rf"\b(remove|clear|erase|hide|close|delete|get rid of|wipe|take away|dismiss|call)\b"
                   rf"(?=(?: [\w']+){{0,12}}$)(?:.*\b{THING}\b|(?: (?:this|that|it|these|them|of|up|off|please|now))*$)")


GONE = re.compile(r"\b(remove|clear|erase|hide|close|delete|get rid of|wipe|take away|dismiss|stop showing|lose)\b|\bgo away\b|\btake\b.*\b(?:off|away|down)\b"
                  r"|\b(?:don't|do not) (?:want|need) (?:to see )?(?:this|that|it|the)\b")


def wants_clear(text: str, drawn: bool, names=()) -> bool:
    """'remove this', 'close yourself', 'clear the screen'… wipes what Featherfall drew.
    names = words for what it drew lately, so "remove the helicopter" works whatever it was."""
    if names and GONE.search(text) and not re.search(r"\b(window|tab|app|file|folder|chrome|notepad|page|email|account|label|part)\b", text):
        said = {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text)}
        if said & {n.rstrip("s") for n in names}:
            return True
    if GONE.search(text) and re.search(r"\bthat you (?:made|drew|did|draw|make|created|put)\b|\byour (?:drawing|doodle|diagram|stuff)\b", text):
        return True
    if drawn and re.search(r"\b(?:don't|do not) (?:want|need) (?:to see )?(?:this|that|it)(?: anymore| any more| now| here)?$|^(?:just )?go away$|\bmake (?:it|this|that) (?:go away|disappear)\b", text):
        return True
    if re.search(r"\b(don't|do not|window|tab|app|file|folder|chrome|notepad|page|email|account)\b", text):
        return False
    m = CLEAR.search(text)
    if not m:
        return False
    named = bool(re.search(rf"\b{THING}\b", text[m.start():]))
    return drawn or (named and bool(re.search(r"\b(drawings?|yourself|board|whiteboard|overlay|screen)\b", text)))
