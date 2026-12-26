"""The 3D parts engine: hundreds of objects, made on this PC from small recipes. No AI, no downloads, $0.

A recipe is a line of parts, in a tiny language that the AI can write too (a third of the words that JSON needs):
    shape[|mirror] x,y,z size color [options] ; …
  shapes   s sphere  b box  r rounded box  c cylinder  k cone  d half ball  o ring (donut)  l tapered block  p capsule  g gem  y pyramid
           L x,y,z r,h/r,h/… color        turned on a wheel: bottles, bells, chess pieces
           E x,y,z x,y/x,y/… depth color   cut from a flat shape: gears, wings, stars
           T x,y,z/x,y,z/… width color     a pipe through these points: tails, handles, cables
           @name x,y,z scale [color]        another object from the catalogue
  mirror   |z both sides   |x front and back   |xz all four corners
           h ring with w=.05 thickness
  options  r=x,y,z turn in degrees   t=.5 narrower top   n=6 sides   a=.5 see-through   *8:.6 eight in a circle of radius .6
           metal glass glow matte   smooth   spin:y:3  bob:y:2:.1  orbit:y:1  pulse:y:3:.1   "a label"
  colors   one letter (R O Y G B V W K …), #rrggbb, or 1 and 2 = the object's own two colors ("a red bus")
Sizes: about 2 units. y is up, the front of cars and animals looks to +x. Add your own: one line in THINGS.
"""
import copy
import math
import re

C = {"R": "#ef4444", "O": "#ff7a2b", "Y": "#facc15", "G": "#22c55e", "B": "#38bdf8", "V": "#a855f7", "W": "#f8fafc", "K": "#1f2937", "E": "#94a3b8", "D": "#334155", "S": "#cbd5e1", "N": "#9a6238", "M": "#6b4022",
     "F": "#f2c9a1", "L": "#16a34a", "A": "#f5b942", "P": "#f9a8d4", "Q": "#bae6fd", "C": "#f1e4c8", "H": "#a8a29e", "I": "#b45309", "U": "#2f80ff"}
COLORS = {"red": C["R"], "orange": C["O"], "yellow": C["Y"], "green": C["G"], "blue": C["U"], "purple": C["V"], "pink": "#ff5fa2", "white": C["W"], "black": C["K"], "grey": C["E"], "gray": C["E"], "brown": C["N"], "gold": C["A"], "golden": C["A"],
          "silver": C["S"], "cyan": "#22d3ee", "turquoise": "#2dd4bf", "beige": C["C"], "navy": "#1e3a8a"}
SHAPE = {"s": "sphere", "b": "box", "r": "round", "c": "cylinder", "k": "cone", "d": "dome", "o": "torus", "l": "block", "p": "capsule", "g": "gem", "y": "pyramid", "h": "ring", "x": "diamond", "j": "dodeca", "q": "tetra",
         "L": "lathe", "E": "extrude", "T": "tube", "A": "arrow"}
LOOKS = ("metal", "glass", "glow", "matte")
MAX = 415


def _nums(t):
    return [float(v) for v in t.split(",")]


def build(recipe, c1=C["O"], c2=C["W"], depth=0):
    """A recipe -> parts for the 3D viewer. A bad line is skipped, never a crash: the AI writes these too."""
    out = []
    for line in re.split(r"[;\n]+", str(recipe)):
        try:
            out += _line(line.strip(), c1, c2, depth)
        except (ValueError, IndexError, KeyError, ZeroDivisionError):
            continue
        if len(out) > MAX:
            break
    return out[:MAX]


def _line(line, c1, c2, depth):  # noqa: C901
    if not line:
        return []
    label = re.search(r'"([^"]*)"', line)
    w = re.sub(r'"[^"]*"', "", line).split()
    head, mirror = (w[0].split("|") + [""])[:2]
    col = lambda t: c1 if t == "1" else c2 if t == "2" else C.get(t) or (t if re.fullmatch(r"#[0-9a-fA-F]{6}", t) else COLORS.get(t.lower(), c1))
    if head.startswith("@"):
        if depth > 3:
            return []
        at = _nums(w[1])
        got = move(make(head[1:].replace("_", " "), col(w[3]) if len(w) > 3 else None, depth=depth + 1)[0], *at, float(w[2]) if len(w) > 2 else 1)
        for p in got:
            p.pop("label", None)
        if label and got:
            got[0]["label"] = label[1][:40]
        return got
    kind = SHAPE.get(head) or (head if head in SHAPE.values() else None)
    if not kind:
        return []
    p = {"shape": kind}
    if kind == "tube":
        p.update(path=[(_nums(q) + [0, 0])[:3] for q in w[1].split("/")], width=float(w[2]), color=col(w[3]))
        rest = w[4:]
    elif kind == "arrow":
        a, b = (( _nums(q) + [0, 0])[:3] for q in w[1].split("/"))
        p.update({"from": a, "to": b, "width": float(w[2]), "color": col(w[3])})
        rest = w[4:]
    elif kind == "lathe":
        p.update(at=_nums(w[1]), profile=[_nums(q) for q in w[2].split("/")], color=col(w[3]))
        rest = w[4:]
    elif kind == "extrude":
        p.update(at=_nums(w[1]), outline=[_nums(q) for q in w[2].split("/")], depth=float(w[3]), color=col(w[4]))
        rest = w[5:]
    else:
        s = _nums(w[2])
        p.update(at=_nums(w[1]), size=s if len(s) == 3 else [s[0]] * 3 if len(s) == 1 else [s[0], s[1], s[0]], color=col(w[3]))
        rest = w[4:]
    circle = None
    for t in rest:
        k, _, v = t.partition("=")
        if t in LOOKS:
            p["look"] = t
            if t == "glass" and "opacity" not in p:
                p["opacity"] = .6
        elif t == "smooth":
            p["smooth"] = True
        elif t == "sharp":
            p["smooth"] = False
        elif t == "plain":
            p["edges"] = False
        elif k == "r":
            p["rot"] = _nums(v)
        elif k in ("t", "n", "a", "q", "v", "w"):
            p[{"t": "top", "n": "sides", "a": "opacity", "q": "radius", "v": "bevel", "w": "width"}[k]] = float(v)
        elif t[0] == "*":
            circle = [float(x) for x in t[1:].split(":")]
        elif ":" in t:
            m = t.split(":")
            if m[0] in ("spin", "bob", "orbit", "pulse"):
                p["motion"] = {"type": m[0], "axis": m[1] if len(m) > 1 and m[1] in "xyz" else "y", "speed": float(m[2]) if len(m) > 2 else 1, **({"size": float(m[3])} if len(m) > 3 else {})}
    if label:
        p["label"] = label[1][:40]
    out = [p]
    if circle:                                    # *8:.6 around the up axis, *8:.6:90 around the z axis (a wheel you look at)
        n, r, flat = int(circle[0]), circle[1], len(circle) > 2
        out = []
        for i in range(min(60, n)):
            a = 2 * math.pi * i / n
            q = copy.deepcopy(p)
            x, y, z = q["at"]
            q["at"] = [x + r * math.cos(a), y + r * math.sin(a), z] if flat else [x + r * math.cos(a), y, z + r * math.sin(a)]
            rot = q.get("rot", [0, 0, 0])
            q["rot"] = [rot[0], rot[1], rot[2] + math.degrees(a)] if flat else [rot[0], rot[1] - math.degrees(a), rot[2]]
            if i:
                q.pop("label", None)
            out.append(q)
    for axis in mirror:
        out += [_mirror(q, axis) for q in out]
    return out


def _mirror(p, axis):
    q, i = copy.deepcopy(p), "xyz".index(axis)
    for f in ("at", "from", "to"):
        if f in q:
            q[f][i] = -q[f][i]
    if "path" in q:
        for a in q["path"]:
            a[i] = -a[i]
    if "outline" in q and axis == "x" and abs((q.get("rot") or [0, 0, 0])[1]) < 45:
        q["outline"] = [[-a, b] for a, b in q["outline"]][::-1]
    if "rot" in q:
        q["rot"] = [v if k == i else -v for k, v in enumerate(q["rot"])]
    q.pop("label", None)
    return q


# ================================================================ builders with settings

def poly(n, r, turn=90.0, inner=None):
    """An n-sided shape, or a star when inner is given, as x,y/x,y/…"""
    m = n * (2 if inner else 1)
    return "/".join(f"{(inner if inner and i % 2 else r) * math.cos(math.radians(turn + 360 * i / m)):.3f},{(inner if inner and i % 2 else r) * math.sin(math.radians(turn + 360 * i / m)):.3f}" for i in range(m))


def wheels(xs, z=.72, y=-.2, r=.38, w=.26, go=0):
    s = f" spin:y:{-go}" if go else ""
    return "".join(f"c|z {x},{y},{z} {2 * r},{w},{2 * r} K r=90,0,0 matte{s};c|z {x},{y},{z} {1.15 * r},{w * 1.06},{1.15 * r} S r=90,0,0 metal{s};" + (
        "".join(f"b|z {x},{y},{z} {1.05 * r},{w * 1.12},{.16 * r} D r=90,{a},0 plain{s};" for a in (0, 90)) if go else "") for x in xs)


CARS = {"sedan": (3.6, .5, "-1.15,0/-.75,.58/.45,.58/1,0", .1, 1), "suv": (3.6, .62, "-1.7,0/-1.55,.7/.5,.7/1,0", .16, 1), "sports": (3.7, .36, "-1.2,0/-.55,.42/.2,.42/1.05,0", .04, 1), "van": (3.7, .6, "-1.8,0/-1.75,1/1.05,1/1.6,0", .15, 1), "pickup": (3.9, .55, "-.35,0/-.25,.68/.6,.68/1.05,0", .2, 1), "mini": (2.8, .5, "-1.1,0/-.85,.65/.3,.65/.75,0", .1, 1)}


def car(kind="sedan", go=0, light="", stripe="", sign="", **_):
    L, h, cab, y, _n = CARS[kind]
    p = [_nums(q) for q in cab.split("/")]
    glass = "/".join(f"{a * .86},{.1 + b * .72}" for a, b in p)
    top, fx, up = y + h / 2 + p[1][1], L / 2 - .7, y + h / 2 - .04
    out = f'r 0,{y},0 {L},{h},1.6 1 q=.35 "body";E 0,{up},0 {cab} 1.36 1 v=.08;E 0,{up},0 {glass} 1.44 Q a=.85 glass "windows";b {(p[1][0] + p[2][0]) / 2},{up + p[1][1] * .5},0 .08,{p[1][1] * .8},1.47 1 plain;'
    out += wheels((-fx, fx), .72, -.18, go=go) + f"s|z {L / 2 - .05},{y + .05},.5 .14,.2,.3 #fef9c3 glow;b|z {-L / 2 + .02},{y + .06},.52 .06,.14,.32 R glow plain;r {L / 2 - .02},{y - .2},0 .12,.14,1.5 E;r {-L / 2 + .02},{y - .2},0 .12,.14,1.5 E;"
    if kind == "pickup":
        out += f"b|z -1.15,{y + h / 2 + .12},.72 1.4,.3,.08 1;b -1.88,{y + h / 2 + .12},0 .08,.3,1.5 1;"
    if stripe:
        out += f"b 0,{y + .02},0 {L - .5},.13,1.64 {stripe} plain;"
    if light:
        out += f"r -.15,{top + .06},.22 .26,.16,.34 {light[0]} glow pulse:y:5:.12;r -.15,{top + .06},-.22 .26,.16,.34 {light[-1]} glow pulse:y:6:.12;"
    return out + (f"r -.15,{top + .1},0 .3,.22,.6 {sign} glow;" if sign else "")


def bus(floors=1, go=0, rail=False, **_):
    h = 1.15 * floors + .15
    out = f'r 0,{h / 2 - .2},0 4.4,{h},1.4 1 q=.12 "body";b 2.19,.42,0 .06,.6,1.15 Q plain;b 0,.02,0 4.42,.07,1.43 K plain;s|z 2.2,-.05,.48 .1,.18,.24 #fef9c3 glow;'
    out += "".join(f"r {-1.75 + .68 * i},{.45 + f * 1.1},0 .5,.5,1.44 Q q=.1 a=.9;" for f in range(floors) for i in range(6))
    return out + wheels((-1.6, -.9, .9, 1.6) if rail else (-1.4, 1.3), .62, -.28, .25 if rail else .34, .24, go)


def truck(load="box", go=0, **_):
    body = {"box": "r -.75,.72,0 3,1.55,1.5 2 q=.04;", "tank": "p -.75,.55,0 2.2,3,2.2 2 r=0,0,90 metal;", "dump": "E -.7,.05,0 -1.5,0/-1.7,.85/1.45,.85/1.2,0 1.4 2;", "ladder": "r -.75,.35,0 3,.85,1.45 1 q=.05;b -.75,.3,0 3.02,.1,1.48 W plain;b|z -.75,.95,.3 3.1,.08,.08 S;"
            + "".join(f"b {-2.1 + i * .3},.95,0 .06,.06,.6 S plain;" for i in range(10)) + "r 1.45,1.16,0 .3,.16,.9 U glow pulse:y:5:.12;"}[load]
    return "r 1.45,.45,0 1,1.25,1.4 1 q=.15;b 1.93,.72,0 .06,.5,1.2 Q plain;r 1.45,.72,0 .55,.42,1.43 Q q=.1;b -.4,-.12,0 3.6,.16,1 D;s|z 1.97,.02,.48 .1,.2,.24 #fef9c3 glow;" + body + wheels((1.4, -.9, -1.65), .62, -.3, .36, .26, go)


def train(steam=True, cars=2, go=0, **_):
    out = ("c 1,.35,0 .95,1.9,.95 1 r=0,0,90;c 1.98,.35,0 .8,.08,.8 K r=0,0,90;r -.2,.62,0 1,1.45,1.25 1 q=.08;r -.2,1.42,0 1.25,.12,1.45 K q=.3;r -.2,.95,0 .5,.5,1.28 Q q=.15;L 1.6,.75,0 .14,0/.14,.4/.24,.6/.2,.62 K;d .9,.8,0 .35,.25,.35 A metal;l 2.05,-.3,0 .4,.3,1 R t=.5;b .6,-.22,0 2.9,.14,1 D;"
           + "".join(f"s {1.45 - i * .32},{1.65 + i * .28},0 {.3 + i * .14} S a={.75 - i * .15} bob:y:{2 + i}:.08;" for i in range(4))) if steam else (
        "r .7,.45,0 2.9,1.3,1.25 1 q=.3;r 1.95,.72,0 .5,.45,1.1 Q q=.3;b .7,.15,0 2.86,.12,1.28 U plain;b .7,-.24,0 2.6,.12,1 D;" + "".join(f"r {-.35 + i * .6},.7,0 .42,.4,1.28 Q q=.2;" for i in range(4)))
    out += wheels((1.5, .8, .1, -.4), .5, -.35, .26, .12, go)
    for n in range(cars):
        x = -1.9 - n * 1.85
        out += f"r {x},.42,0 1.6,1,1.15 {'OBYV'[n % 4] if steam else 1} q=.12;b {x + .92},-.2,0 .4,.06,.1 D;" + "".join(f"r {x - .5 + i * .5},.6,0 .34,.34,1.18 Q q=.2;" for i in range(3)) + wheels((x - .5, x + .5), .48, -.35, .24, .12, go)
    return out


def jet(kind="airliner", **_):
    L, r, wing, wc = {"airliner": (4.2, .36, ".5,0/-.35,2.5/-.75,2.5/-.45,0", "1"), "fighter": (3.8, .28, ".9,0/-.75,1.35/-1.1,1.35/-1,0", "2"), "glider": (3.2, .2, ".25,0/.05,3.2/-.12,3.2/-.2,0", "1"), "small": (3.0, .34, ".35,0/.2,2.1/-.25,2.1/-.3,0", "1")}[kind]
    h = L / 2
    out = f'L 0,0,0 .02,{-h}/{r * .45},{-h + .1}/{r},{-h + 1.2}/{r},{h - .75}/{r * .6},{h - .2}/0,{h} 1 r=0,0,-90 "body";E|z 0,{r * .9 if kind == "small" else -.05},0 {wing} .07 {wc} r=90,0,0 v=.02 "wing";E|z 0,.08,0 {-h + .75},0/{-h + .3},.85/{-h + .05},.85/{-h + .1},0 .05 2 r=90,0,0 v=.01;E 0,0,0 {-h + .85},.1/{-h + .25},1/{-h - .02},1/{-h + .1},.05 .06 2 v=.01 "tail";'
    out += f's {h - (.5 if kind == "airliner" else .8)},{r * .7},0 {.4 if kind == "airliner" else .75},.34,.36 #0c4a6e;'
    if kind == "airliner":
        out += 'c|z .15,-.32,.95 .3,.65,.3 E r=0,0,90 "engine";c|z .49,-.32,.95 .25,.03,.25 K r=0,0,90;' + "".join(f"s|z {1.15 - i * .24},.1,.35 .1,.13,.05 #0c4a6e;" for i in range(11))
    if kind == "small":
        out += f"b {h + .05},0,0 .04,1.4,.13 K spin:x:9;s {h + .02},0,0 .18 R;c|z .4,-.6,.4 .32,.1,.32 K r=90,0,0;"
    if kind == "fighter":
        out += f"k|z {-h - .25},0,.12 .22,.6,.22 O r=0,0,90 glow pulse:y:7:.2;"
    return out


def beast(belly="", body=1.0, fat=1.0, legs=1.0, neck=.35, head=1.0, snout=.5, ears="round", tail="long", horns="", hump=0, mane="", marks="", mark="K", trunk=False, foot="", nose="K", thin=1.0, **_):  # noqa: C901
    """Every four-legged animal: change the numbers and a mouse becomes a giraffe."""
    b, f = belly or "1", foot or "1"
    L, H, F = 1.5 * body, .72 * fat, .78 * legs
    y = F + H * .42 - .75
    o = [f'p 0,{y},0 {H * 1.75},{L * 1.12},{H * 1.6} 1 r=0,0,90 "body"', f"s -.02,{y - H * .18},0 {L * .78},{H * .78},{H * .74} {b}"]
    a = math.radians(58 if neck > .5 else 42)
    sx, sy = L * .42, y + H * .2
    hx, hy = sx + math.cos(a) * (neck + .22), sy + math.sin(a) * (neck + .3)
    o.append(f"T {sx - .12},{sy - .15}/{(sx + hx) / 2},{(sy + hy) / 2}/{hx},{hy} {.15 * min(1.3, fat) * (1 if neck < .9 else .8) * max(.75, head * .9)} 1")
    h = .5 * head
    ex, ey, mx = hx - h * .08, hy + .06 + h * .42, hx + .05
    o += [f'r {mx},{hy + .06},0 {h * 1.05},{h * .95},{h * .92} 1 q=.46 "head"', f"p {mx + h * (.3 + snout * .28)},{hy - .03},0 {h * 1.15},{h * (.7 + snout * .62)},{h * 1.15} {b} r=0,0,86", f"s {mx + h * (.63 + snout * .58)},{hy + .03},0 {h * .24},{h * .2},{h * .28} {nose}",
          f"s|z {mx + h * .36},{hy + .06 + h * .2},{h * .36} {h * .19} W", f"s|z {mx + h * .43},{hy + .06 + h * .2},{h * .39} {h * .11} K"]
    o += {"point": [f"k|z {ex},{ey + h * .16},{h * .28} {h * .3},{h * .46},{h * .16} 1 r=12,0,0"], "round": [f"s|z {ex},{ey + h * .06},{h * .38} {h * .14},{h * .34},{h * .34} 1"], "floppy": [f"s|z {ex},{ey - h * .3},{h * .5} {h * .3},{h * .62},{h * .13} {mark if mark != 'K' else 1} r=10,0,0"],
          "long": [f"s|z {ex - h * .1},{ey + h * .55},{h * .22} {h * .2},{h * 1.35},{h * .26} 1 r=8,0,12", f"s|z {ex - h * .03},{ey + h * .55},{h * .22} {h * .12},{h * 1.05},{h * .16} P r=8,0,12"], "big": [f'E|z {ex - h * .1},{ey - h * .3},{h * .42} 0,.35/.35,.75/.95,.7/1.15,.1/.9,-.5/.35,-.55/0,-.2 .06 1 r=0,-65,0 smooth "ear"']}.get(ears, [])
    o += {"short": [f"T|z {ex},{ey},{h * .25}/{ex + .02},{ey + h * .22},{h * .5}/{ex + .1},{ey + h * .48},{h * .5} {h * .07} C"], "curl": [f"T|z {ex},{ey},{h * .3}/{ex - h * .4},{ey + h * .3},{h * .55}/{ex - h * .6},{ey - h * .1},{h * .7}/{ex - h * .15},{ey - h * .4},{h * .72}/{ex + h * .1},{ey - h * .1},{h * .74} {h * .11} H"],
          "antlers": [f"T|z {ex},{ey},{h * .2}/{ex - h * .2},{ey + h * .7},{h * .6}/{ex + h * .05},{ey + h * 1.5},{h * .85} {h * .06} N", f"T|z {ex - h * .18},{ey + h * .7},{h * .6}/{ex + h * .3},{ey + h * 1.05},{h * .65} {h * .05} N", f"T|z {ex - h * .1},{ey + h * 1.05},{h * .7}/{ex - h * .5},{ey + h * 1.4},{h * .95} {h * .045} N"],
          "nose": [f'k {hx + h * (.55 + snout * .5)},{hy + h * .5},0 {h * .3},{h * .85},{h * .3} C r=0,0,-18 "horn"', f"k {hx + h * (.3 + snout * .3)},{hy + h * .55},0 {h * .22},{h * .4},{h * .22} C r=0,0,-10"], "knobs": [f"T|z {ex},{ey - .02},{h * .22}/{ex - .03},{ey + h * .4},{h * .26} {h * .06} 1", f"s|z {ex - .03},{ey + h * .44},{h * .26} {h * .2} M"],
          "one": [f'k {ex + h * .3},{ey + h * .5},0 {h * .2},{h},{h * .2} A r=0,0,-24 metal "horn"'], "tusks": [f'T|z {hx + h * .4},{hy - h * .25},{h * .32}/{hx + h * .95},{hy - h * .5},{h * .38}/{hx + h * 1.35},{hy - h * .25},{h * .36} {h * .07} W "tusk"']}.get(horns, [])
    if trunk:
        o.append(f'T {hx + h * .5},{hy - .02}/{hx + h * 1.15},{hy - h * .35}/{hx + h * 1.2},{hy - h * 1.35}/{hx + h * 1.55},{hy - h * 1.75} {h * .2} 1 "trunk"')
    if mane == "lion":
        o.append(f's {hx - h * .22},{hy + .03},0 {h * .85},{h * 1.95},{h * 1.95} M matte "mane"')
    elif mane:
        o += [f"s {sx - .16 + (hx - sx) * i / 5},{sy + .19 + (hy - sy) * i / 5},0 .24,.32,.1 {mane}" for i in range(6)]
    o += [f"s {-.32 + n * .62 if hump > 1 else -.05},{y + H * .5},0 .62,.72,.5 1" for n in range(hump)]
    g = .11 * max(.8, min(1.7, fat)) * thin
    o += [f"p|xz {L * .36},{y - H * .2 - F / 2 + .08},{H * .27} {g * 4},{F * 1.02},{g * 4} 1", f"s|xz {L * .36 + .02},{y - H * .2 - F + .1},{H * .27} {g * 2.7},{g * 1.5},{g * 2.2} {f}"]
    t = -L * .55
    o += {"long": [f"T {t + .1},{y + .12}/{t - .3},{y + .2}/{t - .45},{y + .62}/{t - .3},{y + .95} {.05 * max(.9, fat)} 1"], "thin": [f"T {t + .08},{y + .15}/{t - .18},{y + .05}/{t - .24},{y - .45} .03 1", f"s {t - .24},{y - .5},0 .13,.22,.13 {mark}"], "bushy": [f"s {t - .3},{y + .12},0 .85,.32,.32 1 r=0,0,-28", f"s {t - .62},{y - .06},0 .28,.24,.24 {belly or 'W'}"],
          "puff": [f"s {t - .02},{y + .12},0 .26 {belly or 'W'}"], "curl": [f"T {t + .05},{y + .1}/{t - .1},{y + .2},.08/{t - .2},{y + .1}/{t - .13},{y + .02},-.08/{t - .28},{y + .12} .03 1"], "horse": [f"T {t + .1},{y + .2}/{t - .2},{y + .15}/{t - .32},{y - .5} .1 {mane or mark}"]}.get(tail, [])
    if marks == "stripes":
        o += [f"o {x * L},{y},0 {H * .87},{H * .95},.26 {mark} r=0,90,0" for x in (-.38, -.23, -.08, .09, .26)]
    elif marks == "spots":
        o += [f"s|z {(-.5 + .13 * i) * L},{y + H * .3 * math.sin(i * 2.4)},{H * .4 * (1 - .2 * abs(math.sin(i * 2.4)))} .17,.17,.06 {mark}" for i in range(8)]
    elif marks == "patches":
        o += [f"s {x * L},{y + d * H},{z * H * .37} .42,.4,.12 {mark}" for x, d, z in ((-.3, .15, 1), (.18, -.08, 1), (-.12, .2, -1), (.3, .1, -1))]
    elif marks == "wool":
        o += [f"s {(-.45 + .15 * i) * L},{y + H * .32 * math.sin(k)},{H * .36 * math.cos(k)} .44 1 matte" for i in range(7) for k in (0, 1.05, 2.1, 3.14, 4.2, 5.2)]
    elif marks == "spikes":
        o += [f"k {(-.42 + .13 * i) * L},{y + H * .44 * math.sin(k)},{H * .42 * math.cos(k)} .09,.42,.09 {mark} r={90 - math.degrees(k)},0,0" for i in range(7) for k in (.35, .9, 1.57, 2.25, 2.8)]
    return ";".join(o)


def bird(belly="W", legs=.35, neck=.12, beak="O", long=.3, tail="fan", wings="folded", head=1.0, body=1.0, crest="", fat=1.0, feet="O", fan="", **_):
    y, h = legs, .5 * head
    hx, hy = .52 * body + neck * .25, y + .42 * fat + neck
    o = f's 0,{y},0 {1.25 * body},{.85 * fat},{.8 * fat} 1 r=0,0,18 "body";s .16,{y - .08},0 {.95 * body},{.68 * fat},{.7 * fat} {belly} r=0,0,20;s {hx},{hy},0 {h} 1 "head";k {hx + h * .45 + long * .42},{hy - .03},0 {h * .34},{long},{h * .26} {beak} r=0,0,-90 "beak";s|z {hx + h * .28},{hy + h * .12},{h * .36} {h * .2} W;s|z {hx + h * .35},{hy + h * .13},{h * .4} {h * .12} K;'
    if neck > .3:
        o += f"T {.42 * body},{y + .15}/{.62 * body},{y + neck * .45}/{hx - .06},{hy - .1} .09 1;"
    if crest:
        o += "".join(f"s {hx - .1 + i * .1},{hy + h * .5},0 .13,.2,.07 {crest};" for i in range(3))
    o += f'E|z 0,{y + .18},0 .35,0/.2,1.5/-.15,1.7/-.45,1.1/-.5,0 .06 1 r=90,0,0 smooth "wing";' if wings == "open" else f's|z -.12,{y + .04},{.38 * fat} {.95 * body},.5,.14 1 r=0,0,22 "wing";'
    o += f"T|z 0,{y - .3 * fat},.16/.02,{y - .4 * fat - legs},.16 .035 {feet};" + "".join(f"T|z .02,{y - .4 * fat - legs},.16/.24,{y - .43 * fat - legs},{.16 + d} .025 {feet};" for d in (-.12, 0, .12))
    if tail == "peacock":
        for i, a in enumerate(range(-75, 76, 15)):
            s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
            o += f"T -.4,{y + .1}/-.45,{y + .1 + .8 * c},{.8 * s}/-.5,{y + .1 + 1.5 * c},{1.5 * s} .05 {fan or ('G' if i % 2 else '#0d9488')};s -.48,{y + .1 + 1.45 * c},{1.45 * s} .06,.42,.42 {fan or 'G'};s -.44,{y + .1 + 1.5 * c},{1.5 * s} .06,.18,.18 {'C' if fan else 'U'};"
        return o
    return o + (f"E {-.45 * body},{y - .15},0 0,.08/-1.3,.12/-1.4,0/-1.3,-.12/0,-.08 .05 1 r=90,0,12;" if tail == "long" else f"E {-.5 * body},{y - .1},0 0,.1/-.62,.26/-.7,0/-.62,-.22/0,-.1 .1 1 r=90,0,0;")


def fish(long=1.0, tall=1.0, kind="fish", belly="1", **_):
    L, w = 1.9 * long, min(1.3, tall)
    flat = kind in ("whale", "dolphin")
    o = f's 0,0,0 {L},{.95 * tall},{.62 * w} 1 "body";s .06,{-.12 * tall},0 {L * .85},{.7 * tall},{.56 * w} {belly};E {-L * .43},.05,0 0,0/-.55,.5/-.42,0/-.55,-.5 .07 1 {"r=90,0,0" if flat else ""} bob:{"y" if flat else "z"}:2:.05 "tail";E {-.02 * L},{.38 * tall},0 .28,0/-.22,{.62 if kind == "shark" else .42}/-.32,0 .06 1 "fin";E|z {.15 * L},{-.18 * tall},.22 .2,0/-.35,-.42/-.18,0 .05 1 r=-25,0,0;s|z {L * .33},{.1 * tall},{.2 * w} .15 W;s|z {L * .355},{.1 * tall},{.225 * w} .09 K;'
    if kind == "dolphin":
        o += f"p {L * .53},-.08,0 .32,.55,.32 1 r=0,0,90;"
    if kind == "shark":
        o += "".join(f"k|z {L * .3 + i * .07},{-.22 * tall},.13 .05,.1,.05 W r=180,0,0;b|z {L * .15 - i * .08},.02,.28 .02,.2,.02 D plain;" for i in range(4))
    if kind == "whale":
        o += f"T {L * .15},{.45 * tall}/{L * .15},{.8 * tall}/{L * .15 + .3},{1.05 * tall} .05 B a=.8;T {L * .15},{.45 * tall}/{L * .15},{.8 * tall}/{L * .15 - .3},{1.05 * tall} .05 B a=.8;"
    if kind == "clown":
        o += "".join(f"s {x},0,0 .16,{.93 * tall * k},{.61 * k} W;" for x, k in ((.42, .95), (-.1, 1.03), (-.6, .72)))
    return o


HATS = {"chef": "c 0,1.66,0 .5,.26,.5 W;s 0,1.9,0 .34 W *5:.16", "police": "c 0,1.66,0 .58,.16,.58 #1e3a8a t=1.15;c .2,1.58,0 .4,.04,.5 K;s .3,1.66,0 .1 A", "hard": "d 0,1.54,0 .66,.34,.66 Y;c .06,1.54,0 .8,.04,.74 Y", "fire": "d 0,1.54,0 .66,.36,.66 R;c -.05,1.54,0 .9,.04,.78 R;b .3,1.68,0 .04,.2,.16 A",
        "wizard": "k -.02,2.02,0 .55,1.05,.55 V;c 0,1.54,0 .95,.04,.95 V;x .16,1.8,.1 .1 Y glow", "crown": "c 0,1.63,0 .52,.2,.52 A metal;k 0,1.8,0 .12,.22,.12 A metal *6:.24", "pirate": "E 0,1.56,0 -.55,0/-.3,.3/0,.22/.3,.3/.55,0 .4 K r=0,90,0;s .24,1.7,0 .06,.14,.14 W", "cowboy": "c 0,1.7,0 .46,.34,.46 N t=.85;s 0,1.56,0 1.15,.09,.85 N",
        "santa": "k -.08,1.9,0 .52,.75,.52 R r=0,0,14;o 0,1.56,0 .78,.78,.78 W r=90,0,0;s -.18,2.28,0 .18 W", "grad": "c 0,1.6,0 .5,.18,.5 K;b 0,1.72,0 .85,.05,.85 K r=0,45,0;T 0,1.75,0/.35,1.72,.3/.36,1.45,.32 .02 A", "cap": "d 0,1.5,0 .6,.34,.6 R;r .36,1.52,0 .36,.05,.4 R q=.4", "top": "c 0,1.82,0 .46,.55,.46 K;c 0,1.55,0 .78,.04,.78 K;c 0,1.62,0 .48,.1,.48 R",
        "helmet": "s 0,1.38,0 .92,.95,.92 W a=.35 glass;o 0,1.02,0 .95,.95,1.2 E r=90,0,0;r -.34,.62,0 .3,.75,.62 W q=.2;b .22,.62,0 .06,.2,.3 B plain", "ninja": "s -.02,1.38,0 .58,.62,.58 K;b .24,1.4,0 .06,.12,.36 F plain;s|z .27,1.4,.09 .06 K", "nurse": "r .02,1.62,0 .3,.16,.44 W q=.2;b .19,1.63,0 .02,.1,.03 R plain;b .19,1.63,0 .02,.03,.1 R plain", "viking": "d 0,1.5,0 .62,.36,.62 S metal;T|z 0,1.6,.3/.05,1.78,.52/.08,2.05,.5 .06 C"}


def person(shirt="1", pants="D", hair="M", skin="F", hat="", long=False, dress=False, prop="", beard="", cape="", suit=False, **_):
    pants = "1" if suit else pants
    o = f's 0,1.35,0 .52,.58,.52 {skin} "head";c 0,1.03,0 .18,.2,.18 {skin};r 0,.58,0 .42,.85,.72 {shirt} q=.42 "body";s|z .235,1.4,.1 .07,.09,.07 K;s .27,1.31,0 .08 {skin};T .24,1.21,-.08/.265,1.18,0/.24,1.21,.08 .009 #7c2d12;T|z 0,.88,.36/.02,.5,.5/.16,.16,.48 .095 {shirt} "arm";s|z .16,.12,.48 .2 {skin};'
    if hair:
        o += f"s -.05,1.43,0 .56,.54,.57 {hair};" + (f"r -.17,1.1,0 .26,.75,.54 {hair} q=.45;" if long else "")
    if beard:
        o += f"s .14,1.14,0 .34,{.6 if beard == 'W' else .36},.38 {beard};"
    o += (f"L 0,0,0 .24,.5/.34,.1/.62,-.55/.6,-.58 {shirt};T|z 0,-.5,.14/0,-.78,.14 .07 {skin};r|z .06,-.84,.14 .32,.12,.17 R q=.4;" if dress else f'T|z 0,.22,.17/.02,-.25,.18/0,-.72,.18 .125 {pants} "leg";r|z .08,-.82,.18 .42,.18,.2 K q=.4;')
    if cape:
        o += f"E -.28,0,0 -.32,.9/.32,.9/.55,-.6/-.55,-.6 .05 {cape} r=0,90,0;"
    return o + HATS.get(hat, "") + (f";@{prop} .32,.2,.55 .3" if prop else "")


def house(floors=1, roof="R", door="N", flat=False, wide=2.3, smoke=True, **_):
    h = 1.05 * floors
    o = f'b 0,{h / 2},0 {wide},{h},1.9 1 "walls";b 0,.35,.96 .42,.7,.06 {door} "door";s .13,.34,1 .06 A;' + (f"b 0,{h + .06},0 {wide + .2},.14,2.1 {roof};" if flat else f'E 0,{h},0 -1.15,0/0,.95/1.15,0 {wide + .3} {roof} r=0,90,0 "roof";')
    for f in range(floors):
        for x in (-.75, .75) + ((0,) if f else ()):
            o += f"b {x},{.6 + f * 1.05},.96 .42,.42,.05 Q;b {x},{.6 + f * 1.05},.985 .42,.03,.03 W plain;b {x},{.6 + f * 1.05},.985 .03,.42,.03 W plain;"
    if smoke and not flat:
        o += f"b .6,{h + .75},-.35 .26,.75,.26 I;" + "".join(f"s .6,{h + 1.3 + i * .25},-.35 {.2 + i * .08} S a={.6 - i * .15} bob:y:{1.5 + i * .4}:.06;" for i in range(3))
    return o


def gear(x=0, y=0, r=1.0, teeth=12, color="1", speed=0, deep=.45, **_):
    pts = "/".join(f"{k * r * math.cos(a):.3f},{k * r * math.sin(a):.3f}" for i in range(int(teeth)) for f, k in ((-.28, .82), (-.2, 1), (.2, 1), (.28, .82)) for a in (2 * math.pi * (i + f) / teeth,))
    return f"E {x},{y},0 {pts} {deep * r} {color} v=.03 metal{f' spin:z:{speed}' if speed else ''};c {x},{y},0 {.75 * r},{deep * r * 1.15},{.75 * r} S r=90,0,0 metal;c {x},{y},0 {.35 * r},{deep * r * 1.3},{.35 * r} D r=90,0,0;"


def flower(petals=8, size=.55, mid=.38, middle="Y", **_):
    r = mid / 2 + size * .5
    return f"T 0,-1.5/.05,-.5/0,.6 .05 L;s .38,-.55,0 .8,.06,.3 L r=0,0,26;s -.36,-.85,0 .8,.06,.3 L r=0,0,-26;s 0,.75,0 {size * 1.15},{size * (.62 if petals < 10 else .34)},.1 1 *{petals}:{r}:1;s 0,.75,.05 {mid},{mid},.25 {middle} matte"


PLANET = {"mercury": "#a8a29e", "venus": "#e9c46a", "earth": "#2f80ff", "mars": "#c2410c", "jupiter": "#d6a77a", "saturn": "#e9d8a6", "uranus": "#99f6e4", "neptune": "#1d4ed8", "pluto": "#c4a484", "moon": "#d1d5db"}


def planet(name="earth", **_):
    o = f"s 0,0,0 2 {PLANET[name]} matte;"
    if name == "earth":
        o += "".join(f"s {.93 * x},{.93 * y},{.93 * z} {s},{s * .8},{s * .8} {c} matte;" for x, y, z, s, c in ((.5, .5, .7, .55, "G"), (.65, -.2, .74, .4, "G"), (-.6, .3, .74, .6, "G"), (-.35, -.55, .76, .4, "G"), (.2, .75, -.63, .6, "G"), (-.75, -.1, -.65, .55, "G"), (.8, .1, -.6, .45, "G"), (0, .99, .08, .5, "W"), (0, -.99, .08, .55, "W")))
    if name in ("jupiter", "saturn"):
        o += "".join(f"c 0,{y},0 {2.02 * math.sqrt(1 - y * y)},.1,{2.02 * math.sqrt(1 - y * y)} {k};" for y, k in ((-.55, "#b98a5e"), (-.2, "#c89a6a"), (.15, "#a8744a"), (.5, "#c89a6a")))
    if name == "jupiter":
        o += "s .45,-.3,.84 .5,.28,.14 #b91c1c;"
    if name == "saturn":
        o += "o 0,0,0 4.4,4.4,.08 #cbb68b r=78,0,12;o 0,0,0 5.1,5.1,.08 #e9d8a6 r=78,0,12;"
    if name in ("moon", "mercury", "mars", "pluto"):
        o += "".join(f"s {.96 * x},{.96 * y},{.96 * z} {s} {'#9a3412' if name == 'mars' else 'H'} matte;" for x, y, z, s in ((.3, .4, .866, .22), (-.45, .1, .887, .17), (.1, -.5, .86, .2), (.7, -.1, .707, .15), (-.6, -.5, .62, .16), (-.2, .75, .63, .14)))
    return o


ELEMENTS = {n: i + 1 for i, n in enumerate("hydrogen helium lithium beryllium boron carbon nitrogen oxygen fluorine neon sodium magnesium aluminum silicon phosphorus sulfur chlorine argon potassium calcium".split())}
ELEMENTS.update(aluminium=13, iron=26, copper=29, silver=47, gold=79)
SHELLS = {26: (2, 8, 14, 2), 29: (2, 8, 18, 1), 47: (2, 8, 18, 18, 1), 79: (2, 8, 18, 32, 18, 1)}


def atom(element="carbon", **_):
    """The right number of protons and electrons, in the right shells."""
    z = ELEMENTS[element]
    shells, left = list(SHELLS.get(z, ())), z
    for cap in () if shells else (2, 8, 8, 2):
        if left > 0:
            shells.append(min(cap, left))
            left -= cap
    n = 2 * min(z, 12) if z > 1 else 1
    o = ""
    for i in range(n):
        v = 1 - 2 * (i + .5) / n if n > 1 else 0
        q = .26 * math.sqrt(1 - v * v) if n > 1 else 0
        o += f's {q * math.cos(i * 2.4)},{.26 * v},{q * math.sin(i * 2.4)} .24 {"RE"[i % 2]}' + (f' "{z} proton{"s" if z > 1 else ""}";' if not i else ";")
    for k, m in enumerate(shells):
        r, show = .75 + k * .4, min(m, 18)
        o += f"h 0,0,0 {2 * r},1,1 #64748b r=90,0,0;"
        for i in range(show):
            last = k == len(shells) - 1 and i == show - 1
            o += f's {r * math.cos(6.283 * i / show)},0,{r * math.sin(6.283 * i / show)} .15 B glow orbit:y:{1.5 / (k + 1)}' + (f' "{z} electron{"s" if z > 1 else ""}";' if last else ";")
    return o


ATOMS = {"H": ("W", .55, "hydrogen"), "C": ("#374151", .85, "carbon"), "O": ("R", .82, "oxygen"), "N": ("U", .82, "nitrogen"), "Cl": ("G", .95, "chlorine"), "Na": ("V", 1.0, "sodium")}
_hex = [i * math.pi / 3 for i in range(6)]
MOLECULES = {"water": ("O 0,0,0 H .78,-.6,0 H -.78,-.6,0", "0-1 0-2"), "carbon dioxide": ("C 0,0,0 O 1.2,0,0 O -1.2,0,0", "0=1 0=2"), "methane": ("C 0,0,0 H .65,.65,.65 H -.65,-.65,.65 H -.65,.65,-.65 H .65,-.65,-.65", "0-1 0-2 0-3 0-4"), "ammonia": ("N 0,.25,0 H .95,-.2,0 H -.48,-.2,.82 H -.48,-.2,-.82", "0-1 0-2 0-3"),
             "oxygen": ("O .6,0,0 O -.6,0,0", "0=1"), "nitrogen": ("N .6,0,0 N -.6,0,0", "0#1"), "hydrogen": ("H .45,0,0 H -.45,0,0", "0-1"), "ozone": ("O 0,.3,0 O 1.05,-.3,0 O -1.05,-.3,0", "0=1 0-2"), "hydrochloric acid": ("Cl -.35,0,0 H .85,0,0", "0-1"),
             "ethanol": ("C -1,0,0 C .2,.35,0 O 1.15,-.35,0 H 1.95,0,0 H -1.1,-.6,.75 H -1.1,-.6,-.75 H -1.85,.6,0 H .3,1,.75 H .3,1,-.75", "0-1 1-2 2-3 0-4 0-5 0-6 1-7 1-8"),
             "benzene": (" ".join(f"C {1.1 * math.cos(a):.2f},{1.1 * math.sin(a):.2f},0" for a in _hex) + " " + " ".join(f"H {2 * math.cos(a):.2f},{2 * math.sin(a):.2f},0" for a in _hex), " ".join(f"{i}{'=' if i % 2 else '-'}{(i + 1) % 6} {i}-{i + 6}" for i in range(6))),
             "salt": (" ".join(f"{('Na', 'Cl')[(x + y + z) % 2]} {x - 1},{y - 1},{z - 1}" for x in range(3) for y in range(3) for z in range(3)), "")}
FORMULA = {"h2o": "water", "co2": "carbon dioxide", "ch4": "methane", "nh3": "ammonia", "o2": "oxygen", "n2": "nitrogen", "h2": "hydrogen", "o3": "ozone", "nacl": "salt", "sodium chloride": "salt", "hcl": "hydrochloric acid", "alcohol": "ethanol"}


def molecule(name="water", **_):
    atoms, bonds = MOLECULES[name]
    w = atoms.split()
    at, seen, o = [(w[i], _nums(w[i + 1])) for i in range(0, len(w), 2)], set(), ""
    for b in bonds.split():
        i, k, j = re.match(r"(\d+)([-=#])(\d+)", b).groups()
        n, p, q = {"-": 1, "=": 2, "#": 3}[k], at[int(i)][1], at[int(j)][1]
        for d in range(n):
            u = (d - (n - 1) / 2) * .16
            o += f"T {p[0]},{p[1] + u},{p[2]}/{q[0]},{q[1] + u},{q[2]} .06 S;"
    for e, p in at:
        c, s, full = ATOMS[e]
        o += f"s {p[0]},{p[1]},{p[2]} {s * (.62 if name == 'salt' else .9 if len(at) > 7 else 1)} {c}" + ("" if e in seen else f' "{full}"') + ";"
        seen.add(e)
    return o


def prism(n=6, tall=1.7, **_):
    return f"E 0,0,0 {poly(int(max(3, min(12, n))), 1.0)} {tall} 1 v=0" + (" r=90,0,0" if n > 4 else "")


# ================================================================ the catalogue: name -> (builder or recipe, color, second color, settings)

BUILD = {"car": car, "bus": bus, "truck": truck, "train": train, "jet": jet, "beast": beast, "bird": bird, "fish": fish, "person": person, "house": house, "gear": gear, "flower": flower, "planet": planet, "atom": atom, "molecule": molecule, "prism": prism}
THINGS = {}


def add(kind, table):
    """'dog, puppy: N | belly=C ears=floppy' : names, main color [second color], settings."""
    for line in table.strip().splitlines():
        names, _, rest = line.strip().partition(":")
        colors, _, settings = rest.partition("|")
        c = (colors.split() + ["O", "W"])[:2] if colors.split() else ["O", "W"]
        if len(colors.split()) == 1:
            c = [colors.split()[0], "W"]
        k = {}
        for s in settings.split():
            a, _, v = s.partition("=")
            k[a] = float(v) if re.fullmatch(r"-?[\d.]+", v) else True if v in ("", "yes") else False if v == "no" else v
        for i in ("floors", "cars", "hump", "teeth", "petals", "n"):
            if i in k:
                k[i] = int(k[i])
        for n in names.split(","):
            THINGS[n.strip()] = (kind, C.get(c[0], c[0]), C.get(c[1], c[1]), k)


def recipe(table):
    """'chair: N M = recipe'"""
    for line in table.strip().splitlines():
        head, _, body = line.strip().partition(" = ")
        names, _, colors = head.partition(":")
        c = (colors.split() + ["O", "W"][len(colors.split()):])[:2]
        for n in names.split(","):
            THINGS[n.strip()] = (body, C.get(c[0], c[0]), C.get(c[1], c[1]), {})


add("car", """car, sedan: R
suv: U | kind=suv
jeep: #4d7c0f | kind=suv
sports car: R | kind=sports
race car: U | kind=sports stripe=W
taxi, cab: Y | sign=W stripe=K
police car, cop car: W | stripe=K light=RU
van: W | kind=van
ambulance: W | kind=van stripe=R light=RU
pickup, pickup truck: R | kind=pickup
mini car: Y | kind=mini""")
add("bus", """bus: U
school bus: Y
double decker bus, double decker: R | floors=2
tram: G | rail
subway, metro: S | rail""")
add("truck", """truck, lorry: R W
fire truck, fire engine: R | load=ladder
tanker: U S | load=tank
dump truck: Y O | load=dump
garbage truck: G L | load=dump""")
add("train", """train, steam train: G
locomotive: G | cars=0
bullet train, high speed train: W | steam=no""")
add("jet", """airplane, airliner: W B
fighter jet, jet: E D | kind=fighter
glider: W B | kind=glider
propeller plane, small plane: R W | kind=small""")
add("beast", """dog: #c08a4e | belly=C ears=floppy mark=M
puppy: #d9a05b | belly=W ears=floppy mark=N body=.8 legs=.7 head=1.2
cat: #f59e0b | belly=W ears=point snout=.12 body=.85 fat=.82 legs=.8 nose=P thin=.8
kitten: E | belly=W ears=point snout=.1 body=.65 fat=.75 legs=.6 head=1.15 nose=P
horse: N | body=1.15 legs=1.55 neck=.75 snout=.9 ears=point tail=horse mane=K foot=K head=.95
pony: C | body=.95 neck=.5 snout=.8 ears=point tail=horse mane=N
unicorn: W | body=1.15 legs=1.5 neck=.75 snout=.85 ears=point tail=horse mane=P horns=one foot=A
donkey: E | belly=W legs=1.2 neck=.55 snout=.85 ears=long tail=thin mane=D
zebra: W | marks=stripes body=1.1 legs=1.45 neck=.65 snout=.8 ears=point tail=thin mane=K
cow: W | marks=patches body=1.15 fat=1.25 legs=.95 neck=.3 snout=.7 tail=thin horns=short nose=P
bull: M | body=1.2 fat=1.35 legs=.95 neck=.3 snout=.65 tail=thin horns=short
buffalo, bison: #3f2412 | body=1.2 fat=1.45 legs=.85 neck=.15 snout=.6 tail=thin horns=short hump=1
pig: P | fat=1.3 legs=.55 neck=.08 snout=.45 ears=point tail=curl nose=#f472b6
sheep, lamb: W | marks=wool legs=.65 neck=.15 tail=puff foot=K
goat: W | legs=.95 neck=.4 snout=.6 horns=curl tail=puff
deer: #b9783f | belly=C legs=1.35 neck=.65 snout=.6 horns=antlers tail=puff ears=point thin=.75
reindeer: M | belly=C legs=1.3 neck=.6 snout=.6 horns=antlers tail=puff nose=R
moose: M | body=1.2 fat=1.2 legs=1.5 neck=.4 snout=.9 horns=antlers tail=puff
lion: #d9a441 | body=1.1 legs=.95 neck=.2 snout=.4 mane=lion head=1.15
lioness: #d9a441 | body=1.1 legs=.95 neck=.2 snout=.4
tiger: O | belly=W marks=stripes body=1.15 legs=.9 neck=.2 snout=.38 head=1.1
leopard, jaguar: Y | belly=W marks=spots body=1.1 legs=.9 neck=.2 snout=.35
cheetah: #eab308 | belly=W marks=spots body=1.1 fat=.8 legs=1.2 neck=.25 snout=.3 head=.85 thin=.8
panther: K | body=1.15 legs=.9 neck=.2 snout=.38 nose=E
elephant: E | body=1.3 fat=1.75 legs=1.1 neck=.05 snout=.1 ears=big trunk horns=tusks tail=thin head=1.5 thin=1.2
mammoth: M | body=1.3 fat=1.85 legs=1.1 neck=.05 snout=.1 ears=round trunk horns=tusks tail=thin head=1.5 thin=1.2 hump=1
giraffe: #eab308 | marks=patches mark=#a16207 legs=2.1 neck=2 snout=.7 horns=knobs tail=thin head=.8 thin=.85
camel: #d9a05b | hump=2 legs=1.5 neck=.85 snout=.75 tail=thin
llama, alpaca: C | legs=1.2 neck=1.05 snout=.45 ears=point tail=puff fat=1.1
rhino, rhinoceros: E | body=1.3 fat=1.6 legs=.75 neck=.1 snout=.8 horns=nose tail=thin head=1.2 ears=point
hippo, hippopotamus: #9d7f95 | body=1.3 fat=1.75 legs=.5 neck=.02 snout=.9 tail=puff head=1.4
bear, grizzly: #6b4423 | body=1.1 fat=1.45 legs=.75 neck=.1 snout=.45 tail=puff head=1.3
polar bear: W | body=1.15 fat=1.4 legs=.8 neck=.2 snout=.5 tail=puff head=1.15
panda: W | fat=1.45 legs=.65 neck=.05 snout=.3 tail=puff head=1.35 foot=K marks=patches
fox: #ea580c | belly=W ears=point tail=bushy snout=.55 body=.9 fat=.8 legs=.85 foot=K thin=.75
wolf, coyote: E | belly=W ears=point tail=bushy snout=.6 legs=1.05 neck=.3
rabbit, bunny, hare: C | belly=W ears=long tail=puff body=.7 fat=1.05 legs=.45 snout=.1 nose=P neck=.1
mouse: E | belly=W tail=long body=.65 fat=.8 legs=.35 snout=.55 nose=P neck=.05
rat: #6b7280 | tail=long body=.8 fat=.75 legs=.38 snout=.7 nose=P neck=.05
hamster, guinea pig: #d9a05b | belly=W body=.6 fat=1.2 legs=.25 snout=.15 tail=puff neck=.02 nose=P
squirrel, chipmunk: I | belly=C ears=point tail=bushy body=.65 fat=.85 legs=.45 snout=.3
hedgehog, porcupine: C | marks=spikes mark=M body=.75 fat=1.2 legs=.28 snout=.6 tail=no neck=.02
raccoon: E | belly=W ears=point tail=bushy body=.8 legs=.6 snout=.4
skunk: K | tail=bushy body=.8 legs=.55 snout=.4 nose=E""")
add("bird", """bird: B
parrot: R | belly=Y beak=K tail=long
eagle: M | belly=N wings=open beak=Y
hawk, falcon: M | belly=C wings=open beak=Y
crow, raven: K | belly=K beak=K feet=K
pigeon: E | belly=S
dove: W | wings=open
duck: Y | belly=Y legs=.2 long=.35
chicken, hen: W | crest=R fat=1.2 beak=Y feet=Y
rooster: I | belly=R crest=R tail=peacock beak=Y fan=#7f1d1d
turkey: M | belly=N tail=peacock fat=1.3 fan=#8b4513
peacock: #1d4ed8 | belly=#1d4ed8 tail=peacock neck=.5 crest=#1d4ed8
owl: N | belly=C head=1.5 long=.15 fat=1.2 legs=.15
flamingo: #f472b6 | belly=P legs=1.3 neck=.9 feet=#f472b6 beak=K body=.85
swan: W | neck=.95 legs=.1 body=1.2
ostrich: K | legs=1.4 neck=1.1 feet=F fat=1.2 head=.75
goose: W | neck=.6 legs=.3
chick: Y | belly=Y head=1.2 body=.8 legs=.18 long=.15
seagull: S | wings=open beak=Y""")
add("fish", """fish, goldfish: O | belly=Y
clownfish: O | kind=clown
shark: #64748b | belly=W long=1.5 kind=shark
whale: #1d4ed8 | belly=S long=1.35 tall=1.5 kind=whale
dolphin: #64748b | belly=W long=1.3 tall=.8 kind=dolphin
tuna: #475569 | belly=S long=1.3
salmon: #fb7185 | belly=S long=1.3""")
add("person", """person, human, man, guy: U
boy, kid, child: Y | hat=cap
woman, lady: V | long dress
girl: #ff5fa2 | long dress
astronaut, spaceman: W | suit hat=helmet hair=no
chef, cook: W | hat=chef
doctor: W | prop=syringe
nurse: W | hat=nurse long
police officer, policeman, cop: #1e3a8a | suit hat=police
firefighter, fireman: I | suit hat=fire
builder, construction worker: O | hat=hard prop=hammer
engineer: B | hat=hard
farmer: R | pants=#1e3a8a hat=cowboy
cowboy: N | hat=cowboy
wizard: V | suit hat=wizard beard=W hair=W
king: R | suit hat=crown cape=R beard=M
queen: V | dress hat=crown long
princess: P | dress hat=crown long hair=A
prince: #1e3a8a | hat=crown cape=R
pirate: R | hat=pirate beard=K prop=sword
ninja: K | suit hat=ninja hair=no prop=sword
superhero: U | suit cape=R
knight, viking: S | suit hat=viking prop=sword
santa, santa claus: R | suit hat=santa beard=W hair=W
student: B | hat=grad
graduate: K | suit hat=grad
teacher: G | prop=ruler
scientist: W | prop=flask
painter, artist: W | prop=paintbrush
magician: K | suit hat=top cape=R""")
add("house", """house, home: C
cottage: W | roof=#a16207
apartment, apartment building: I | floors=4 flat roof=E
school: #fbbf24 | floors=2 flat wide=3
shop, store: W | flat
hospital: W | floors=3 flat wide=2.8
hotel: #fde68a | floors=5 flat roof=V
hut: N | roof=#a16207 smoke=no
cabin: N | roof=M
mansion: W | floors=2 wide=3.4 roof=D
barn: R | roof=D door=W smoke=no""")
add("flower", """flower: P | petals=7
daisy: W | petals=12 size=.5
sunflower: Y | petals=16 mid=.62 middle=M""")
add("gear", "gear, cog: S")
add("prism", """triangular prism, prism: O | n=3
pentagonal prism: O | n=5
hexagonal prism, hexagon: O | n=6
octagonal prism: O | n=8""")
for _n in PLANET:
    THINGS[_n] = ("planet", PLANET[_n], C["W"], {"name": _n})
THINGS["globe"] = THINGS["planet"] = THINGS["earth"]
for _n in ELEMENTS:
    THINGS[_n + " atom"] = ("atom", C["O"], C["W"], {"element": _n})
for _n in list(MOLECULES) + list(FORMULA):
    THINGS[_n + " molecule"] = ("molecule", C["O"], C["W"], {"name": FORMULA.get(_n, _n)})
for _n in ("carbon dioxide", "methane", "ammonia", "benzene", "ethanol", "ozone", "co2", "h2o", "nacl"):
    THINGS[_n] = THINGS[_n + " molecule"]
THINGS["salt crystal"] = THINGS["salt molecule"]

STAR = poly(5, 1.3, 90, .55)
GEARS = gear(-.75, 0, .9, 12, "R", .8) + gear(.82, .3, .72, 10, "B", -.96) + gear(.32, -1.12, .55, 8, "Y", 1.2)
_k = "".join(f"b {-.68 + (i % 11) * .136},-.55,{.6 + (i // 11) * .13} .1,.03,.1 E plain;" for i in range(33))
_spiral = "/".join(f"{-.15 + (.72 - .058 * i) * math.cos(i * .55):.2f},{.15 + (.72 - .058 * i) * math.sin(i * .55):.2f}" for i in range(12))
_seam = "/".join(f"{.9 * math.cos(t) * math.cos(.75 * math.sin(2 * t)):.2f},{.9 * math.sin(.75 * math.sin(2 * t)):.2f},{.9 * math.sin(t) * math.cos(.75 * math.sin(2 * t)):.2f}" for t in [i * .3142 for i in range(21)])
_coil = "/".join(f"{.5 * math.cos(i * .6):.2f},{-1.1 + i * .024:.2f},{.5 * math.sin(i * .6):.2f}" for i in range(92))
_helix = "/".join(f"{.8 * math.cos(i * .4):.2f},{-1.3 + i * .04:.2f},{.8 * math.sin(i * .4):.2f}" for i in range(66))
_ball = [(math.cos(i * 2.4) * math.sqrt(1 - v * v), v, math.sin(i * 2.4) * math.sqrt(1 - v * v)) for i in range(34) for v in (1 - 2 * (i + .5) / 34,)]
_soccer = [(0, 1, 0), (0, -1, 0)] + [(.894 * math.cos(o + 1.2566 * i), h, .894 * math.sin(o + 1.2566 * i)) for h, o in ((.447, 0), (-.447, .628)) for i in range(5)]
_dots = "".join(f"s {x},{y},{z} {','.join('.06' if a == n else '.28' for a in 'xyz')} 2;" for n, x, y, z in [("z", 0, 0, .79)] + [("x", .79, b * .42, a * .42) for a, b in ((-1, 1), (0, 0), (1, -1))] + [("y", a * .42, .79, b * .42) for a, b in ((-1, 1), (1, 1), (0, 0), (-1, -1), (1, -1))]
                + [("x", -.79, b * .42, a * .42) for a, b in ((-1, 1), (1, 1), (-1, -1), (1, -1))] + [("y", a * .42, -.79, b * .42) for a, b in ((-1, 1), (1, -1))] + [("z", a * .42, b * .42, -.79) for a, b in ((-1, 1), (1, 1), (-1, 0), (1, 0), (-1, -1), (1, -1))])
_books = "".join(f"b {-.76 + (i % 9) * .165:.2f},{-1 + (i // 9) * .63:.2f},0 .11,{.4 + (i * 7 % 4) * .035:.2f},.4 {'RUGYVOW'[i * 5 % 7]} plain;" for i in range(34))
_galaxy = "".join(f"s {r * math.cos(t):.2f},{.1 * math.sin(i * 7.3):.2f},{r * math.sin(t):.2f} {.07 + (i % 4) * .025:.3f} {'WBPY'[i % 4]} glow orbit:y:{.35 / (.5 + r):.2f};" for i in range(120) for r, t in ((.3 + i / 65, i / 65 * 4.2 + (i % 2) * math.pi + .3 * math.sin(i * 3.1)),))

recipe(f"""
bicycle, bike: R = h|x 1.05,0,0 1.42,1.42,1 K w=.05 matte;c|x 1.05,0,0 .03,1.35,.03 S;c|x 1.05,0,0 .03,1.35,.03 S r=0,0,60;c|x 1.05,0,0 .03,1.35,.03 S r=0,0,120;T -1.05,0/-.15,-.05/-.42,.85/-1.05,0 .04 1 "frame";T -.15,-.05/.72,.8/-.36,.72 .045 1;T 1.05,0/.72,.8/.66,1.05 .04 S;T -.42,.85/-.47,1.02 .03 S;r -.47,1.07,0 .5,.1,.24 K q=.45 "seat";T .85,1.05,-.35/.62,1.08,-.2/.66,1.05,0/.62,1.08,.2/.85,1.05,.35 .035 K "handlebar";c -.15,-.05,0 .36,.05,.36 S r=90,0,0;T -.15,-.05,.06/-.02,-.38,.06 .025 D;b -.02,-.4,.16 .2,.05,.16 K "pedal"
motorcycle, motorbike, scooter: R = h|x 1.05,0,0 1.2,1.2,1 K w=.14 matte;c|x 1.05,0,0 .7,.2,.7 S r=90,0,0 metal;p .1,.72,0 .95,1.1,.8 1 r=0,0,82;r -.6,.78,0 .95,.16,.4 K q=.4;r 0,.12,0 .75,.6,.42 S q=.2 metal "engine";T 1.05,0/.72,.75/.6,1.1 .06 S;T .6,1.1,-.42/.62,1.14,0/.6,1.1,.42 .04 K;s .88,.85,0 .3 #fef9c3 glow;T 0,-.12,.25/-.7,-.15,.28/-1.35,0,.28 .07 S metal;T -1.05,0/-.35,.1 .07 D
boat, motorboat: R = E 0,0,0 -1.9,.35/-1.65,-.35/1.1,-.35/2.05,.4/1.7,.35 1.1 1 v=.18 "hull";b -.05,.3,0 3.3,.08,1.05 N;r -.4,.65,0 1.1,.6,.85 W q=.2;r -.05,.72,0 .5,.35,.88 Q q=.2
sailboat, yacht: U = E 0,0,0 -1.9,.35/-1.65,-.35/1.1,-.35/2.05,.4/1.7,.35 1.1 1 v=.18 "hull";b -.05,.3,0 3.3,.08,1.05 N;c .1,1.7,0 .09,2.8,.09 N "mast";E .02,.55,0 0,.1/0,2.35/-1.45,.1 .03 W v=0 "sail";E .16,.55,0 .05,.1/.05,2.1/1.3,.1 .03 W v=0;E .1,3.12,0 0,0/.4,-.12/0,-.24 .02 R v=0 bob:y:4:.02
ship, cruise ship: K = E 0,0,0 -1.9,.35/-1.65,-.35/1.1,-.35/2.05,.4/1.7,.35 1.1 1 v=.18 "hull";b -.05,.3,0 3.3,.08,1.05 N;r -.3,.65,0 2.2,.55,.9 W q=.1;r -.35,1.1,0 1.6,.42,.8 W q=.1;c -.9,1.62,0 .3,.7,.3 R;c -.35,1.62,0 .3,.7,.3 R;c .2,1.62,0 .3,.7,.3 R;s|z -1,.68,.46 .13,.13,.04 #0c4a6e;s|z -.6,.68,.46 .13,.13,.04 #0c4a6e;s|z -.2,.68,.46 .13,.13,.04 #0c4a6e;s|z .2,.68,.46 .13,.13,.04 #0c4a6e;s|z .6,.68,.46 .13,.13,.04 #0c4a6e
pirate ship: N = E 0,0,0 -1.9,.35/-1.65,-.35/1.1,-.35/2.05,.4/1.7,.35 1.1 1 v=.18;c|x .7,1.6,0 .1,2.6,.1 M;E|x .7,.95,.08 -.75,0/.75,0/.62,1.1/-.62,1.1 .04 W r=0,70,0 v=0;r -1.45,.65,0 .8,.6,1.05 M q=.08;E .7,2.55,0 0,0/.55,0/.55,.35/0,.35 .02 K v=0 bob:y:4:.02
submarine: Y = p 0,0,0 2.2,3.8,2.2 1 r=0,0,90;r .2,.72,0 .8,.6,.42 1 q=.4;T .3,.95/.3,1.45/.5,1.5 .05 E "periscope";c -.7,.1,.53 .3,.06,.3 Q r=90,0,0;c -.1,.1,.53 .3,.06,.3 Q r=90,0,0;c .5,.1,.53 .3,.06,.3 Q r=90,0,0;c 1.1,.1,.5 .3,.06,.3 Q r=90,0,0;b -1.95,0,0 .06,1,.16 A spin:x:4 "propeller";b -1.95,0,0 .06,1,.16 A r=90,0,0 spin:x:4;b -1.55,0,0 .4,.06,1.6 1;b -1.55,.3,0 .4,1,.06 1
ufo, spaceship, flying saucer: S G = L 0,0,0 0,-.28/.6,-.25/1.7,0/.75,.22/0,.26 1 metal;d 0,.2,0 1.2,.62,1.2 #86efac a=.65 glass;s 0,-.1,0 .17 Y glow pulse:y:4:.3 *10:1.35;s 0,.42,0 .3,.4,.3 2
satellite: A = b 0,0,0 .8,1,.8 1 metal;b|x 1.45,0,0 1.8,.85,.05 #1d4ed8 "solar panel";b|x 1.1,0,0 .02,.85,.07 S plain;b|x 1.8,0,0 .02,.85,.07 S plain;c 0,0,0 .06,1.2,.06 S r=0,0,90;L 0,.62,0 0,0/.25,.04/.5,.2 W "antenna";T 0,.62/0,1.05 .02 E;s 0,1.08,0 .1 R glow pulse:y:4:.4
mars rover, rover: W = r 0,.2,0 1.9,.4,1.1 1 q=.15;b -.35,.46,0 1.4,.06,1.3 #1d4ed8;T .7,.35,.2/.7,1.1,.2 .05 E;r .75,1.2,.2 .35,.22,.45 W;s .94,1.2,.08 .1 K;s .94,1.2,.32 .1 K;T .9,.2,-.3/1.4,.55,-.3/1.75,0,-.3 .05 E;c|xz .8,-.3,.68 .54,.28,.54 K r=90,0,0;c|z 0,-.3,.68 .54,.28,.54 K r=90,0,0
space station: W = p 0,0,0 1.1,3,1.1 1 r=0,0,90;p 0,0,0 .9,1.9,.9 S r=90,0,0;b|xz 1.6,0,1.35 .62,.04,1.7 #1d4ed8;b|xz .9,0,1.35 .62,.04,1.7 #1d4ed8;b|z 0,0,1.35 3.8,.06,.08 E
tractor: G = r .6,.45,0 1.6,.6,.75 1 q=.15;r -.5,.85,0 .9,1.2,1 Q q=.08 a=.7;r -.5,1.5,0 1.1,.12,1.2 1 q=.3;c|z -.65,.1,.72 1.36,.36,1.36 K r=90,0,0;c|z -.65,.1,.72 .8,.4,.8 Y r=90,0,0;c|z 1,-.2,.6 .72,.24,.72 K r=90,0,0;c|z 1,-.2,.6 .4,.28,.4 Y r=90,0,0;T .9,.75,.2/.9,1.35,.2 .05 K
excavator, digger: Y = r|z 0,-.35,.6 2.3,.5,.4 K q=.45;r -.2,.3,0 1.6,.65,1.15 1 q=.12;r .25,.95,-.25 .75,.85,.6 Q q=.08 a=.75;r .25,1.4,-.25 .85,.1,.7 1 q=.3;r -.85,.55,0 .5,.6,1.1 D q=.1;T .4,.5,.28/1,1.75,.28/1.7,1.95,.28 .11 1 "arm";T 1.7,1.95,.28/2.35,.75,.28 .09 1;T .7,.6,.28/1.15,1.6,.28 .05 S;E 2.25,.75,.28 0,0/.35,.05/.4,-.4/.05,-.55/-.15,-.25 .6 D "bucket"
bulldozer: Y = r|z 0,-.35,.6 2.3,.5,.4 K q=.45;r .15,.3,0 1.7,.6,.9 1 q=.1;r -.45,.95,0 .8,.8,.85 Q q=.08 a=.75;r -.45,1.4,0 .95,.1,1 1 q=.3;E 1.45,-.05,0 0,-.55/.22,-.45/.1,.1/.2,.5/0,.5/-.08,0 1.9 S metal "blade";b|z 1,-.2,.5 1,.12,.12 1
tank: #4d7c0f = r|z 0,-.35,.6 2.3,.5,.4 K q=.45;l 0,.05,0 2.2,.45,1.2 1 t=.85;c -.1,.5,0 1,.42,1 1 t=.8 "turret";c 1.05,.52,0 .14,1.7,.14 1 r=0,0,90;c 1.9,.52,0 .2 D r=0,0,90
crane: Y = b|xz .2,1.3,.2 .06,3.4,.06 1;{"".join(f"b|z 0,{-.2 + i * .42:.2f},.2 .5,.04,.04 1 r=0,0,{40 if i % 2 else -40} plain;" for i in range(8))}r .1,2.95,0 .5,.45,.5 W q=.1;b .9,3.25,0 3.4,.1,.3 1;b -1.1,3.1,0 .5,.45,.45 E "counterweight";T 2.1,3.2/2.1,1.7 .015 K;b 2.1,1.5,0 .5,.35,.5 N bob:y:.8:.12 "load";T 0,3.6/2.2,3.28 .015 K;T 0,3.6/-1.1,3.28 .015 K;c 0,3.4,0 .1,.5,.1 1;b 0,-.5,0 1.2,.2,1.2 H
balloon: R = s 0,.4,0 1.5,1.8,1.5 1;k 0,-.55,0 .22,.2,.22 1;T 0,-.6/.1,-1.1/-.08,-1.6/.05,-2 .012 W
hot air balloon: R Y = s 0,.9,0 2.4,2.6,2.4 1;s 0,.9,0 1.4,2.64,2.42 2;c 0,-.5,0 .7,.12,.7 2;r 0,-1.35,0 .6,.45,.6 N q=.1 "basket";T|xz .25,-1.15,.25/.32,-.5,.32 .015 C
penguin: K = s 0,0,0 1.05,1.6,1 1;s .16,-.06,0 .85,1.35,.8 W;s .02,.92,0 .68 1;k .46,.88,0 .16,.4,.16 O r=0,0,-90;s|z .25,1.02,.18 .15 W;s|z .31,1.02,.19 .08 K;s|z -.05,.08,.52 .42,1.05,.12 1 r=14,0,0;s|z .2,-.82,.24 .5,.13,.3 O
bat: #44403c = s 0,0,0 .7,.8,.6 1;s .1,.5,0 .5 1;k|z .02,.8,.14 .16,.32,.1 1;s|z .32,.55,.1 .09 R glow;E|z 0,.1,.2 .1,0/.25,1.6/-.1,1.35/-.2,.95/-.35,.8/-.4,.4/-.5,0 .04 1 r=70,0,0 v=.01
monkey, gorilla, chimpanzee, ape: M F = s 0,0,0 .95,1.1,.85 1;s .2,-.05,0 .7,.8,.6 2;s .05,.85,0 .8 1;s .22,.78,0 .6,.55,.6 2;s|z 0,.88,.42 .1,.3,.3 2;s|z .42,.95,.14 .12 K;T .5,.68,-.1/.52,.65,0/.5,.68,.1 .015 K;T|z 0,.35,.4/.1,-.1,.7/.35,-.5,.6 .11 1;s|z .38,-.55,.58 .2 2;T|z 0,-.4,.25/.35,-.7,.35/.1,-1,.35 .13 1;s|z .22,-1.02,.35 .4,.14,.2 2;T -.4,-.3/-.9,-.3/-1.1,.2/-.8,.5 .05 1
kangaroo: #b9783f C = s 0,0,0 1,1.25,.8 1 r=0,0,-20;s .15,-.05,0 .75,.95,.62 2 r=0,0,-20;T .3,.45/.5,.95 .16 1;s .6,1.1,0 .55,.45,.42 1;s|z .5,1.5,.12 .14,.5,.16 1;s|z .72,1.18,.17 .1 K;s .88,1.05,0 .1 K;T -.35,-.4/-.95,-.85/-1.7,-.9 .13 1;s|z -.1,-.45,.32 .75,.5,.3 1;r|z .15,-.95,.32 .85,.14,.2 1 q=.4;T|z .35,.25,.25/.6,.05,.28/.7,.15,.25 .06 1
octopus, squid: V = s 0,.55,0 1.15,1.35,1.1 1;s|z .42,.5,.24 .28 W;s|z .53,.5,.25 .14 K;{"".join(f"T {.3 * math.cos(a):.2f},.05,{.3 * math.sin(a):.2f}/{.7 * math.cos(a):.2f},-.3,{.7 * math.sin(a):.2f}/{1.05 * math.cos(a):.2f},-.62,{1.05 * math.sin(a):.2f}/{1.35 * math.cos(a):.2f},-.42,{1.35 * math.sin(a):.2f}/{1.45 * math.cos(a):.2f},-.2,{1.45 * math.sin(a):.2f} .11 1;" for a in [.2 + i * .785 for i in range(8)])}
jellyfish: P = d 0,.3,0 1.6,.95,1.6 1 a=.6 pulse:y:1.5:.05;s 0,.5,0 .7,.5,.7 V a=.6;{"".join(f"T {.55 * math.cos(a):.2f},.3,{.55 * math.sin(a):.2f}/{.63 * math.cos(a):.2f},-.2,{.5 * math.sin(a):.2f}/{.47 * math.cos(a):.2f},-.75,{.6 * math.sin(a):.2f}/{.6 * math.cos(a):.2f},-1.35,{.55 * math.sin(a):.2f} .03 1 a=.8 bob:y:{1 + a / 7:.2f}:.08;" for a in [i * .628 for i in range(10)])}
crab, lobster: R = s 0,0,0 1.1,.62,1.6 1;T|z .3,.2,.25/.4,.55,.25 .04 1;s|z .41,.6,.25 .17 K;T|z -.35,-.05,.7/-.45,.15,1.15/-.52,-.45,1.45 .06 1;T|z -.1,-.05,.7/-.13,.15,1.15/-.15,-.45,1.45 .06 1;T|z .15,-.05,.7/.2,.15,1.15/.22,-.45,1.45 .06 1;T|z .35,0,.65/.85,.1,.95/1.05,.15,.7 .09 1;E|z 1,.12,.62 0,.05/.3,.32/.72,.3/.38,.1/.7,-.05/.3,-.2 .16 1 smooth
starfish: O = E 0,0,0 {poly(5, 1.25, 90, .5)} .3 1 smooth v=.12;s 0,0,.17 .1,.1,.06 C *5:.35:1;s 0,0,.15 .1,.1,.06 C *10:.5:1
snail: N = T -1.1,-.55/0,-.52/.8,-.5/1.1,-.1/1.15,.1 .2 C;T|z 1.13,.15,.1/1.25,.55,.16 .035 C;s|z 1.25,.58,.16 .11 K;T {_spiral} .24 1 "shell"
snake, cobra: G = T {"/".join(f"{1.55 - i * .32:.2f},{-.45 + (.5 if i == 0 else .28 if i == 1 else 0):.2f},{.4 * math.sin(i * 1.15):.2f}" for i in range(11))} .13 1;s 1.68,.12,0 .5,.28,.36 1;s|z 1.78,.2,.12 .09 K;T 1.9,.08/2.12,.06 .015 R
worm, caterpillar: G = {"".join(f"s {-1.1 + i * .38:.2f},{.12 * (i % 2):.2f},0 .5 1;" for i in range(6))}s 1.15,.15,0 .58 1;s|z 1.38,.25,.13 .1 K;T|z 1.2,.4,.1/1.3,.7,.18 .02 K
ant: K = s -.65,.05,0 .85,.62,.6 1;s 0,0,0 .5,.36,.36 1;s .55,.06,0 .55,.48,.5 1;s|z .76,.14,.17 .1 W;T|z .2,-.12,.15/.3,.18,.62/.38,-.52,.85 .03 1;T|z 0,-.12,.15/0,.18,.62/-.04,-.52,.85 .03 1;T|z -.2,-.12,.15/-.32,.18,.62/-.46,-.52,.85 .03 1;T|z .75,.2,.1/1.05,.55,.28 .02 1
bee, wasp: Y = s -.2,0,0 1.3,.85,.85 1;c -.55,0,0 .72,.16,.72 K r=0,0,90;c -.2,0,0 .87,.16,.87 K r=0,0,90;c .15,0,0 .75,.16,.75 K r=0,0,90;s .62,.04,0 .55 K;k -.92,0,0 .1,.28,.1 K r=0,0,90;s|z -.05,.52,.42 .5,.04,.85 Q r=-22,0,0 a=.75 bob:y:10:.06;s|z .8,.12,.17 .12 W;T|z 0,-.35,.2/.1,-.7,.4 .03 K;T|z .75,.25,.1/1.05,.6,.2 .02 K
spider: K = s -.45,.1,0 1.1,.9,.95 1;s .35,.02,0 .62,.5,.55 1;s|z .62,.12,.13 .1 R glow;{"".join(f"T|z {.25 - i * .12:.2f},.05,.2/{.45 - i * .32:.2f},.75,.85/{.6 - i * .5:.2f},-.55,1.35 .035 1;" for i in range(4))}
butterfly, moth: O Y = p 0,0,0 .3,1.15,.3 K;s 0,.62,0 .22 K;T|x .04,.68/.22,1.05 .015 K;E|x 0,0,0 .05,.1/.55,.85/1.25,.95/1.2,.3/.35,-.02 .04 1 smooth v=.01;E|x 0,0,0 .05,0/.85,-.05/.95,-.55/.5,-.85/.1,-.3 .04 2 smooth v=.01;s|x .85,.6,0 .3,.3,.07 W;s|x .55,-.45,0 .22,.22,.07 1
ladybug, ladybird, beetle: R = d 0,-.15,0 1.5,.75,1.35 1;s 0,-.15,0 1.51,1.52,.03 K;s .72,.02,0 .5,.42,.6 K;s|z -.35,.36,.38 .24,.14,.24 K;s|z .15,.42,.36 .24,.14,.24 K;s|z .9,.1,.15 .1 W;T|z .3,-.1,.5/.4,-.35,.85 .03 K;T|z 0,-.1,.5/0,-.35,.9 .03 K;T|z -.3,-.1,.5/-.4,-.35,.85 .03 K
dragonfly: #0d9488 = T -1.5,0/.4,.02 .07 1;s .55,.05,0 .5,.4,.4 1;s .88,.08,0 .3,.3,.36 R;s|z .62,.22,.75 .32,.03,1.35 Q r=0,-8,0 a=.7 bob:y:9:.05;s|z .32,.22,.75 .32,.03,1.35 Q r=0,12,0 a=.7 bob:y:9:.05
mosquito, fly: D = T -.9,-.1/0,.1 .06 1;s .12,.15,0 .36 1;s .42,.05,0 .24 1;T .5,0/.95,-.35 .015 K;s|z 0,.32,.45 .22,.02,.9 Q a=.7 bob:y:11:.05;T|z .2,0,.1/.4,.3,.5/.6,-.5,.7 .02 K;T|z 0,0,.1/0,.3,.55/0,-.5,.8 .02 K;T|z -.2,0,.1/-.4,.3,.5/-.6,-.5,.7 .02 K
crocodile, alligator: L = p 0,0,0 .95,2.2,1.2 1 r=0,0,90;T -.95,0/-1.6,-.02,.12/-2.2,.02,-.05 .16 1;r 1.35,.02,0 1,.24,.42 1 q=.35;s|z 1,.2,.17 .2 1;s|z 1.07,.23,.19 .1 Y;T|xz .65,-.08,.35/.72,-.12,.72/.7,-.4,.8 .09 1;{"".join(f"k|z {1.05 + i * .13:.2f},-.1,.18 .05,.11,.05 W r=180,0,0;" for i in range(6))}{"".join(f"k|z {-1.4 + i * .3:.2f},.26,.12 .14,.16,.1 #166534;" for i in range(8))}
lizard, gecko, iguana: G = p 0,0,0 .8,1.7,.9 1 r=0,0,90;T -.8,0/-1.5,-.05,.2/-2.1,0,-.1 .1 1;r .95,.05,0 .6,.28,.4 1 q=.4;s|z 1.05,.18,.17 .12 Y;T|xz .5,-.05,.25/.6,-.1,.62/.65,-.32,.75 .06 1
turtle, tortoise: G = d 0,0,0 1.7,.75,1.5 1;c 0,.72,0 .42,.1,.42 #166534 n=6;c 0,.57,0 .42,.1,.42 #166534 n=6 *5:.48;c 0,0,0 1.78,.12,1.58 C;s 1.05,.12,0 .52,.42,.4 #86efac;s|z 1.2,.22,.13 .09 K;s|xz .6,-.18,.7 .5,.28,.32 #86efac r=0,-30,0;k -.98,-.04,0 .12,.3,.12 #86efac r=0,0,90
frog, toad: G #d9f99d = s 0,0,0 1.25,.85,1.05 1;s .12,-.12,0 1.05,.66,.9 2;s|z .38,.42,.28 .34 1;s|z .5,.46,.29 .2 W;s|z .58,.47,.3 .1 K;s|z -.35,-.18,.58 .75,.42,.3 1 r=0,0,24;s|z -.2,-.44,.7 .42,.09,.3 1;s|z .48,-.44,.42 .42,.09,.3 1
dinosaur, t rex, tyrannosaurus: L = s 0,.35,0 1.3,1.05,.85 1 r=0,0,28;T -.35,.15/-1.1,-.05/-1.95,.2 .26 1;k -2.12,.27,0 .46,.6,.46 1 r=0,0,78;T .42,.65/.72,1.1 .28 1;r 1.05,1.32,0 .95,.5,.52 1 q=.4;r 1.08,1.02,0 .8,.16,.44 1 r=0,0,-9 q=.4;k|z .85,1.09,.2 .06,.12,.06 W r=180,0,0;k|z 1.05,1.09,.2 .06,.12,.06 W r=180,0,0;k|z 1.25,1.09,.2 .06,.12,.06 W r=180,0,0;s|z .88,1.48,.25 .13 Y;s|z .92,1.48,.29 .07 K;s|z -.05,-.12,.32 .56,.92,.36 1;T|z -.02,-.45,.32/-.18,-.85,.32/-.02,-1.12,.32 .1 1;s|z .12,-1.17,.32 .5,.14,.28 1;T|z .52,.45,.32/.72,.22,.35/.88,.3,.35 .05 1
brachiosaurus, long neck dinosaur, diplodocus: #0d9488 = s 0,0,0 1.75,1.05,.95 1;T .6,.2/1.1,.85/1.3,1.75 .2 1;r 1.45,1.85,0 .55,.32,.32 1 q=.45;s|z 1.5,1.93,.14 .08 K;T -.65,.1/-1.4,-.15/-2.1,.1 .15 1;p|xz .5,-.62,.3 .62,.95,.62 1
triceratops: #65a30d = p 0,0,0 1.5,1.9,1.4 1 r=0,0,90;s 1.05,.3,0 .9,.75,.7 1;s .8,.55,0 .2,1.3,1.35 #4d7c0f;k 1.5,.5,0 .18,.4,.18 C r=0,0,-20;T|z 1.1,.6,.25/1.7,1.05,.32 .06 C;s|z 1.3,.4,.3 .1 K;T -.8,.05/-1.5,-.2/-1.9,-.1 .16 1;p|xz .5,-.65,.35 .6,.8,.6 1
dragon: R #7f1d1d = @dinosaur 0,0,0 1 R;E|z .1,.85,0 0,0/-.3,1.5/-.75,1.75/-.8,1/-1.05,.7/-.6,0 .05 2 r=62,0,0 v=.01 "wing";k 1.85,1.15,0 .3,.5,.3 Y r=0,0,90 glow pulse:y:6:.2;k 2.15,1.15,0 .5,.6,.5 O r=0,0,90 glow pulse:y:7:.2 "fire";k|z .72,1.7,.18 .12,.4,.12 C r=0,0,30
""")
recipe(f"""
skyscraper, building, office building: #60a5fa = b 0,1.4,0 1.1,3.6,1.1 1;b 0,3.35,0 .75,.4,.75 1;c 0,3.95,0 .06,.9,.06 S;{"".join(f"b 0,{-.2 + i * .3:.1f},0 1.13,.05,1.13 W plain;" for i in range(12))}b|xz .28,1.4,.56 .05,3.6,.03 W plain;b|xz .56,1.4,.28 .03,3.6,.05 W plain
castle, palace, fort: H = c|xz 1.2,.95,1 .72,1.9,.72 1;k|xz 1.2,2.25,1 .92,.75,.92 R;b|z 0,.6,1 2,1.2,.3 1;b|x 1.2,.6,0 .3,1.2,1.7 1;{"".join(f"b|z {-.75 + i * .3:.2f},1.28,1 .16,.18,.3 1;" for i in range(6))}b 0,1.1,0 .95,2.2,.85 1;E 0,2.2,0 -.68,0/0,.75/.68,0 .95 R;r 0,.42,1.12 .55,.85,.12 M q=.3 "gate";T 0,2.9/0,3.4 .02 K;E 0,3.4,0 0,0/.42,-.12/0,-.24 .02 Y v=0
lighthouse: R W = c 0,.25,0 1.05,.5,1.05 1 t=.9;c 0,.75,0 .95,.5,.95 2 t=.9;c 0,1.25,0 .85,.5,.85 1 t=.9;c 0,1.75,0 .75,.5,.75 2 t=.9;c 0,2.25,0 .65,.5,.65 1 t=.9;c 0,2.55,0 .85,.1,.85 K;c 0,2.82,0 .45 #fef08a glow "light";k 0,3.2,0 .62,.35,.62 1;k|x 1.15,2.82,0 .7,1.7,.5 Y r=0,0,90 a=.25 glow;c 0,-.08,0 1.9,.2,1.9 H t=.8
windmill: C = c 0,.75,0 1.4,2.1,1.4 1 t=.62 n=8;k 0,2.1,0 1.05,.65,1.05 R;c 0,1.75,.55 .12,.4,.12 D r=90,0,0;{"".join(f"E 0,1.75,.72 -.12,.1/.32,.15/.32,1.6/-.12,1.6 .04 W r=0,0,{a} spin:z:.5;" for a in (0, 90, 180, 270))}b 0,.05,.64 .4,.7,.08 N;b 0,1,.54 .26,.26,.08 Q
wind turbine, turbine: W = c 0,1.2,0 .22,3.4,.22 1 t=.55 "tower";r 0,2.95,0 .3,.28,.7 1 q=.4 "generator";{"".join(f"E 0,2.95,.42 -.07,0/.1,.15/.06,1.7/0,1.75 .04 1 r=0,0,{a} spin:z:.9;" for a in (0, 120, 240))}s 0,2.95,.42 .24 S
eiffel tower: #8b6b4a = T|xz .95,0,.95/.5,.9,.5/.22,1.9,.22/.05,3.6,.05 .055 1;b 0,.8,0 1.3,.12,1.3 1;b 0,1.75,0 .66,.1,.66 1;b 0,3.1,0 .25,.08,.25 1;c 0,3.85,0 .04,.6,.04 1;{"".join(f"T|z {-k},{y},{k}/{k * .8:.2f},{y + .4:.2f},{k * .8:.2f} .02 1;T|z {k},{y},{k}/{-k * .8:.2f},{y + .4:.2f},{k * .8:.2f} .02 1;T|x {k},{y},{-k}/{k * .8:.2f},{y + .4:.2f},{k * .8:.2f} .02 1;T|x {k},{y},{k}/{k * .8:.2f},{y + .4:.2f},{-k * .8:.2f} .02 1;" for y, k in ((.15, .85), (1, .42), (1.35, .33), (1.95, .2), (2.35, .16)))}
bridge, suspension bridge, golden gate bridge: R = b 0,0,0 5.2,.14,1.1 D;b 0,.08,0 5.2,.02,.06 Y plain;b|xz 1.3,.75,.58 .16,2.9,.16 1 "tower";b|x 1.3,2.05,0 .16,.14,1.2 1;T|z -2.6,.15,.58/-1.3,2.15,.58/0,.5,.58/1.3,2.15,.58/2.6,.15,.58 .035 1 "cable";{"".join(f"T|xz {x},.05,.58/{x},{max(.2, .5 + 1.65 * (x / 1.3) ** 2 if x < 1.3 else 2.15 - 2 * (x - 1.3) / 1.3):.2f},.58 .012 E;" for x in (.3, .6, .9, 1.8, 2.2))}
church, chapel: W = @barn 0,0,0 1 W;b 0,1.3,1 .75,2.6,.75 1;y 0,3.05,1 .95 D;b 0,3.75,1 .06,.5,.06 A;b 0,3.82,1 .28,.06,.06 A;b 0,.4,1.39 .4,.75,.05 N;r 0,1.9,1.38 .25,.5,.05 B q=.4
mosque, taj mahal: W #0d9488 = b 0,.5,0 2.2,1,1.8 1;c 0,1.1,0 1.25,.25,1.25 1;L 0,1.2,0 .72,0/.7,.35/.42,.75/.08,1/0,1.15 2 "dome";s 0,2.42,0 .12 A;c|x 1.35,1.35,.75 .24,2.7,.24 1 "minaret";c|x 1.35,2.2,.75 .4,.08,.4 A;k|x 1.35,2.95,.75 .28,.55,.28 2;E 0,0,.92 -.28,0/-.28,.5/0,.85/.28,.5/.28,0 .06 M
temple, parthenon, bank: C = b 0,.06,0 3.2,.1,2.2 1;b 0,.16,0 2.9,.1,1.95 1;b 0,.26,0 2.6,.1,1.7 1;{"".join(f"L|z {-1.05 + i * .42:.2f},.32,.72 .2,0/.16,.08/.145,.7/.125,1.3/.2,1.38 W;" for i in range(6))}b 0,1.8,0 2.6,.2,1.8 1;E 0,1.9,0 -1.4,0/0,.6/1.4,0 1.85 1
pyramids, egyptian pyramid: #e9c46a = y 0,.8,0 2.6,1.7,2.6 1;y -1.7,.35,.8 1.1,.75,1.1 1;c 0,-.08,0 5,.06,4 #f4d58d
factory: I = b 0,.5,0 2.8,1,1.6 1;E -.9,1,0 -.45,0/-.45,.5/.45,0 1.6 E;E .02,1,0 -.45,0/-.45,.5/.45,0 1.6 E;E .94,1,0 -.45,0/-.45,.5/.45,0 1.6 E;c -.9,1.6,-.4 .3,1.9,.3 H t=.8;c .1,1.6,-.4 .3,1.9,.3 H t=.8;s -.8,2.75,-.4 .35 E a=.6 bob:y:1.2:.08;s .2,2.8,-.4 .4 E a=.5 bob:y:1.4:.08;s .35,3.15,-.4 .55 E a=.35 bob:y:1:.08;b|x .5,.5,.82 .3,.35,.04 Q;b|x 1,.5,.82 .3,.35,.04 Q;b 0,.5,.82 .3,.35,.04 Q
tent: O = E 0,0,0 -1.2,0/0,1.5/1.2,0 2.2 1;E 0,0,1.12 -.42,0/0,1.05/.42,0 .04 K;T|xz 1.7,0,.9/.76,.95,.8 .015 W;c 0,-.03,0 4,.05,3.2 L
igloo: W = d 0,0,0 2.4,1.25,2.4 1;c 0,.15,1.2 .95,.8,.95 1 r=90,0,0;c 0,.15,1.6 .62,.06,.62 K r=90,0,0;h 0,.35,0 2.32,1,1 B r=90,0,0;h 0,.75,0 1.95,1,1 B r=90,0,0;c 0,-.05,0 4,.06,4 #e0f2fe
stadium: B = c 0,.02,0 2.6,.05,1.8 L;b 0,.06,0 .03,.01,1.2 W plain;o 0,.15,0 4.1,2.95,1 W r=90,0,0;o 0,.42,0 4.65,3.5,1 1 r=90,0,0;o 0,.69,0 5.2,4.05,1 W r=90,0,0;o 0,.96,0 5.75,4.6,1 1 r=90,0,0;T|xz 1.9,.5,1.2/2,1.9,1.26 .04 S;b|xz 2,1.95,1.26 .5,.3,.08 #fef9c3 glow
well: H = o 0,.1,0 1.55,1.55,1.2 1 r=90,0,0;o 0,.32,0 1.55,1.55,1.2 1 r=90,0,0;o 0,.54,0 1.55,1.55,1.2 1 r=90,0,0;c 0,.2,0 .95,.5,.95 B;b|x .65,1.05,0 .1,1.6,.1 N;E 0,1.85,0 -.7,0/0,.5/.7,0 1.7 R r=0,90,0;c 0,1.35,0 .1,1.3,.1 N r=0,0,90;T 0,1.35/0,.9 .02 C;c 0,.75,0 .28,.3,.28 M
bottle, wine bottle: G = L 0,0,0 0,-1.2/.42,-1.2/.45,-1.1/.45,.15/.38,.4/.15,.7/.14,1.1/.17,1.12/.17,1.2/0,1.2 1 glass;c 0,-.45,0 .92,.6,.92 C;c 0,1.22,0 .28,.14,.28 N
vase: U = L 0,0,0 0,-1/.4,-1/.62,-.3/.5,.3/.26,.65/.4,1/.36,1/.2,.65 1
wine glass, glass, goblet: Q = L 0,0,0 0,-1.1/.5,-1.08/.08,-1/.055,-.2/.1,-.1/.5,.35/.45,.95/.42,.95/.45,.35/.05,0 1 glass;L 0,0,0 0,0/.44,.35/.44,.5/0,.5 #991b1b
bowl: O = L 0,0,0 0,-.45/.35,-.45/.75,-.1/1,.4/.93,.4/.7,-.03/0,-.3 1
plate, dish: W = L 0,0,0 0,-.06/.65,-.06/1.15,.12/1.13,.16/.65,0/0,0 1
bell: A = L 0,0,0 0,.95/.18,.9/.4,.65/.48,0/.62,-.5/.9,-.75/.82,-.75/.52,-.45/.35,.5/0,.75 1 metal;s 0,-.72,0 .3 1 metal;o 0,1.02,0 .4,.4,.4 1
barrel: N = L 0,0,0 0,-.9/.58,-.9/.72,-.4/.75,0/.72,.4/.58,.9/0,.9 1;h 0,.55,0 1.36,2,2 D r=90,0,0;h 0,-.55,0 1.36,2,2 D r=90,0,0;c 0,.5,0 1.42,.1,1.42 D;c 0,-.5,0 1.42,.1,1.42 D
bucket: S = L 0,0,0 0,-.65/.48,-.65/.7,.6/.74,.6/.74,.66/.66,.66/.44,-.58/0,-.58 1 metal sharp;T -.72,.6/-.5,1.2/0,1.4/.5,1.2/.72,.6 .03 D
flask, beaker, erlenmeyer flask: Q G = L 0,0,0 0,-.85/.8,-.85/.84,-.75/.24,.35/.2,.85/.26,.9/.16,.9 1 glass sharp;L 0,0,0 0,-.8/.76,-.8/.5,-.2/0,-.2 2 a=.8 sharp;s .1,.1,0 .14 2 a=.7 bob:y:2:.1;s -.08,.4,0 .1 2 a=.7 bob:y:3:.1
jar: Q = L 0,0,0 0,-.8/.58,-.8/.62,-.7/.62,.4/.5,.6/.5,.8/0,.8 1 glass;c 0,.88,0 1.08,.2,1.08 R
hourglass: Q N = L 0,0,0 .55,-.9/.52,-.5/.08,0/.52,.5/.55,.9 1 glass;L 0,0,0 0,-.88/.5,-.88/.3,-.5/0,-.35 Y;L 0,0,0 .06,.05/.35,.35/0,.38 Y;c 0,.97,0 1.3,.14,1.3 2;c 0,-.97,0 1.3,.14,1.3 2;T|x .55,-.95,0/.55,.95,0 .04 2
spinning top: R Y = L 0,0,0 0,-.9/.05,-.85/.15,-.6/.85,0/.7,.2/.12,.35/.1,.8/0,.82 1 spin:y:4;c 0,.05,0 1.66,.1,1.66 2 spin:y:4
chess pawn, pawn, chess piece: C = L 0,0,0 0,-1/.55,-1/.55,-.85/.4,-.7/.2,-.4/.16,.15/.32,.22/.14,.32 1;s 0,.6,0 .68 1
chess queen: C = L 0,0,0 0,-1.3/.65,-1.3/.65,-1.1/.45,-.9/.2,-.4/.18,.5/.4,.6/.2,.72/.42,1.25/.3,1.15/.1,1.3 1;s 0,1.4,0 .24 1
chess king: C = L 0,0,0 0,-1.3/.65,-1.3/.65,-1.1/.45,-.9/.2,-.4/.18,.5/.4,.6/.2,.72/.4,1.2/.1,1.3 1;b 0,1.55,0 .1,.5,.1 1;b 0,1.6,0 .32,.1,.1 1
chess rook, rook: C = L 0,0,0 0,-1/.6,-1/.6,-.8/.35,-.6/.3,.4/.48,.55/.48,.9/.34,.9/.34,.7/0,.7 1 sharp
cup, mug: R M = L 0,0,0 0,-.75/.5,-.75/.6,.75/.54,.75/.45,-.67/0,-.67 1 sharp;c 0,.6,0 1.06,.04,1.06 2;T .55,.45/.98,.41/1,-.19/.53,-.34 .08 1 "handle";T -.2,.87/-.1,1.13/-.28,1.39/-.14,1.67 .03 W a=.5 bob:y:1.5:.07;T .15,.87/.25,1.13/.07,1.39/.21,1.67 .03 W a=.5 bob:y:1.3:.07
coffee, cup of coffee, coffee cup, tea, cup of tea, teacup: W M = @mug 0,0,0 1 W;L 0,-.78,0 0,0/.6,0/1.05,.15/1.03,.19/.6,.05 1
teapot, kettle: U = s 0,0,0 1.6,1.25,1.6 1;d 0,.5,0 .9,.25,.9 1;s 0,.8,0 .2 A;T .7,-.1/1.15,.15/1.35,.6 .12 1 "spout";T -.65,.35/-1.2,.4/-1.2,-.25/-.7,-.3 .07 1 "handle";c 0,-.6,0 .9,.12,.9 1
apple: R = L 0,0,0 0,-.68/.18,-.78/.6,-.6/.84,.05/.68,.6/.28,.74/.02,.55 1;T 0,.62/.05,.95 .035 M;s .24,.88,0 .42,.06,.2 G r=0,0,22
peach, plum: #fdba74 = L 0,0,0 0,-.68/.18,-.75/.6,-.6/.8,.05/.65,.6/.28,.7/.02,.55 1;T 0,.62/.05,.9 .035 M;s .24,.85,0 .42,.06,.2 G r=0,0,22
orange fruit, orange: O = s 0,0,0 1.4,1.3,1.4 1 matte;s 0,.64,0 .16,.06,.16 G
lemon, lime: Y = s 0,0,0 1.55,1.05,1.05 1;k .8,0,0 .3 1 r=0,0,-90;k -.8,0,0 .25 1 r=0,0,90
tomato: R = s 0,0,0 1.4,1.15,1.4 1;s 0,.56,0 .4,.05,.13 G *5:.16;T 0,.55/.05,.8 .035 G
pear, mango: #a3e635 = L 0,0,0 0,-.95/.5,-.88/.74,-.38/.5,.25/.3,.7/.12,.86/0,.86 1;T 0,.82/.08,1.18 .035 M;s .28,1.08,0 .42,.06,.2 G r=0,0,22
banana: Y = T -1.1,.35/-.6,-.2/.1,-.42/.8,-.15/1.15,.4 .22 1;s 1.13,.37,0 .4 1;s -1.12,.42,0 .36 M;T 1.13,.36/1.25,.72 .1 M
pumpkin, jack o lantern: O = s 0,0,0 .85,1.2,.85 1 *10:.42;T 0,.5/.03,.8/.18,.98 .09 G
watermelon: L #86efac = s 0,0,0 2.2,1.6,1.6 1;o -.6,0,0 1.36,1.36,.2 2 r=0,90,0;o 0,0,0 1.62,1.62,.2 2 r=0,90,0;o .6,0,0 1.36,1.36,.2 2 r=0,90,0
watermelon slice: R L = E 0,-.4,0 -1.2,.9/1.2,.9/.9,.2/.4,-.2/-.4,-.2/-.9,.2 .4 1;T -1.25,.9/-.95,.17/-.42,-.27/.42,-.27/.95,.17/1.25,.9 .12 2;s -.4,.5,.21 .1,.16,.04 K;s .1,.3,.21 .1,.16,.04 K;s .5,.6,.21 .1,.16,.04 K
strawberry: R = L 0,0,0 0,-1/.2,-.82/.62,-.05/.66,.3/.4,.56/0,.58 1;s 0,.25,0 .06,.09,.06 #fef08a *9:.65;s 0,-.08,0 .06,.09,.06 #fef08a *8:.61;s 0,-.42,0 .06,.09,.06 #fef08a *6:.43;s 0,-.7,0 .05,.08,.05 #fef08a *4:.27;s 0,.6,0 .5,.07,.2 G *6:.26;T 0,.6/.05,.9 .04 G
pineapple: #eab308 = s 0,-.2,0 1.2,1.75,1.2 1;x 0,-.75,0 .16 #a16207 *8:.44;x 0,-.45,0 .16 #a16207 *9:.56;x 0,-.15,0 .16 #a16207 *10:.6;x 0,.15,0 .16 #a16207 *9:.55;x 0,.42,0 .16 #a16207 *7:.42;E 0,.6,0 -.09,0/0,.95/.09,0 .03 G r=0,0,-22 *8:.1;E 0,.65,0 -.09,0/0,1.1/.09,0 .03 L r=0,30,0
grapes: V = s 0,.55,0 .4 1 *3:.25;s 0,.25,0 .4 1 *5:.38;s 0,-.05,0 .4 1 *4:.3;s 0,-.35,0 .4 1 *3:.2;s 0,-.65,0 .4 1;T 0,.6/.05,1.05 .04 M;s .35,.95,0 .6,.06,.42 G r=0,0,18
cherry, cherries: R = s -.45,-.45,0 .75 1;s .48,-.58,.1 .75 1;T -.45,-.1/-.2,.5/.15,.95 .03 G;T .48,-.22,.1/.4,.4/.15,.95 .03 G;s .45,.98,0 .62,.06,.3 G r=0,0,12
avocado: #3f6212 = L 0,0,0 0,-.95/.5,-.88/.72,-.38/.48,.3/.28,.75/0,.88 1;s 0,-.12,.5 1.05,1.45,.5 #d9f99d;s 0,-.3,.72 .6,.6,.4 N
egg: C = L 0,0,0 0,-1/.45,-.9/.76,-.25/.62,.45/.3,.9/0,1.02 1
carrot: O = L 0,0,0 0,-1.3/.08,-1.1/.3,.1/.36,.5/.2,.62/0,.6 1;T 0,.55/.15,.95/.4,1.35 .05 G;T 0,.55/-.12,.95,.1/-.35,1.3,.2 .05 G;T 0,.55/0,1,-.1/.05,1.4,-.3 .05 G
corn: Y = s 0,.1,0 .75,2.1,.75 1;{"".join(f"s 0,{y:.2f},0 .13 #fde047 *10:{.37 * math.sqrt(1 - ((y - .1) / 1.05) ** 2):.2f};" for y in [-.6 + .17 * j for j in range(9)])}E 0,-.1,.32 -.28,-1/-.32,-.2/0,.75/.32,-.2/.28,-1 .05 G smooth;E 0,-.1,-.32 -.28,-1/-.32,-.2/0,.75/.32,-.2/.28,-1 .05 G smooth
broccoli: L = c 0,-.55,0 .5,1,.5 #86efac t=.9;s 0,.15,0 .75 1 matte *7:.55;s 0,.4,0 .75 1 matte *4:.25;s 0,.72,0 .7 1 matte
mushroom, toadstool: R = L 0,0,0 0,-.9/.35,-.88/.3,-.3/.24,.1/0,.1 C;L 0,0,0 0,.85/.55,.68/.95,.2/1,0/.4,.06/0,.06 1;s 0,.84,0 .26,.1,.26 W;s 0,.55,0 .24,.14,.24 W *5:.62
eggplant: #581c87 = L 0,0,0 0,-1.1/.42,-1/.6,-.5/.42,.3/.28,.75/0,.85 1;s 0,.78,0 .4,.08,.16 G *5:.16;T 0,.8/.06,1.15 .06 G
chili, chili pepper, pepper: R = T -1,-.35/-.4,-.42/.3,-.12/.75,.35 .2 1;k -1.18,-.31,0 .36,.45,.36 1 r=0,0,80;s .82,.43,0 .4 G;T .85,.48/1.05,.85 .05 G
onion: #a21caf = L 0,0,0 0,-.75/.3,-.72/.8,-.1/.55,.4/.15,.7/.06,1.05/0,1.08 1
potato: #b08850 = s 0,0,0 1.9,1.2,1.25 1 r=0,0,8 matte;s .3,.2,.6 .1,.08,.05 M;s -.4,.1,.6 .1,.08,.05 M;s .1,-.3,.55 .1,.08,.05 M
burger, hamburger, cheeseburger: #d97706 = L 0,0,0 0,.22/.92,.2/1,.32/.9,.62/.5,.88/0,.95 1;s 0,.9,0 .1,.05,.07 C *6:.3;s 0,.76,0 .1,.05,.07 C *9:.65;E 0,.16,0 {poly(12, 1.12, 0, .98)} .1 G r=90,0,0 smooth;c 0,.04,0 1.9,.12,1.9 R;l 0,-.06,0 1.6,.06,1.6 Y r=0,20,0;c 0,-.22,0 1.95,.26,1.95 #5b3a1e;L 0,0,0 0,-.72/.85,-.72/.98,-.6/.98,-.4/0,-.36 1
pizza: #fde047 = c 0,0,0 2.4,.12,2.4 #d97706;h 0,.05,0 2.25,2.25,1 I w=.12 r=90,0,0;c 0,.08,0 2.15,.05,2.15 1;c 0,.12,0 .36,.05,.36 R;c 0,.12,0 .36,.05,.36 R *6:.74;s 0,.13,0 .22,.05,.12 G *5:.45
hot dog, hotdog: #b91c1c = p|z 0,-.05,.3 1,2.6,.9 #d97706 r=0,0,90;p 0,.22,0 .72,2.95,.72 1 r=0,0,90;T -1.1,.42,.1/-.88,.42,-.1/-.66,.42,.1/-.44,.42,-.1/-.22,.42,.1/0,.42,-.1/.22,.42,.1/.44,.42,-.1/.66,.42,.1/.88,.42,-.1/1.1,.42,.1 .05 Y
cake, birthday cake: P W = c 0,-.45,0 2.1,.7,2.1 1;c 0,.2,0 1.45,.6,1.45 2;s 0,-.1,0 .22 2 *16:1.02;s 0,.5,0 .17 1 *12:.7;c 0,.72,0 .08,.42,.08 B *5:.42;k 0,1.02,0 .1,.2,.1 O glow pulse:y:6:.25 *5:.42
cupcake, muffin: P B = c 0,-.5,0 1.25,.75,1.25 2 r=180,0,0 t=.75;s 0,-.02,0 1.4,.48,1.4 1;s 0,.26,0 1.02,.48,1.02 1;s 0,.54,0 .64,.48,.64 1;s 0,.82,0 .26 R
ice cream, ice cream cone: P C = k 0,-.55,0 .95,1.6,.95 #d97706 r=180,0,0;s 0,.4,0 1.05 1;s 0,.98,0 .9 2;s 0,1.48,0 .72 #5b3a1e;s 0,1.88,0 .22 R
donut, doughnut: P = o 0,0,0 2.2,2.2,2 #d9a05b r=90,0,0;o 0,.1,0 2.15,2.15,1.7 1 r=90,0,0;{"".join(f"p {.75 * math.cos(i * .9):.2f},{.32 - .05 * (i % 2):.2f},{.75 * math.sin(i * .9):.2f} .1,.18,.1 {'YGBWV'[i % 5]} r={i * 40},{i * 70},90;" for i in range(14))}
fried egg: W Y = E 0,0,0 -1.2,.1/-.7,.75/.1,.7/.9,.8/1.2,.1/.8,-.7/0,-.75/-.8,-.6 .1 1 r=-90,0,0 smooth;d .05,.04,0 .95,.4,.95 2
bread, loaf of bread, toast: #d97706 = E 0,0,0 -.7,-.6/.7,-.6/.7,.2/.85,.5/.5,.75/-.5,.75/-.85,.5/-.7,.2 2 1 r=0,90,0 v=.08;T -.6,.76,-.35/-.5,.84,0/-.6,.76,.35 .04 C;T 0,.76,-.35/.1,.84,0/0,.76,.35 .04 C;T .6,.76,-.35/.7,.84,0/.6,.76,.35 .04 C
cookie, biscuit: #d9a05b = c 0,0,0 1.8,.24,1.8 1;s 0,.12,0 .22,.14,.2 #3f2412;s 0,.12,0 .22,.14,.2 #3f2412 *6:.55
cheese: Y = E 0,0,0 -1.1,0/1.1,.75/1.1,-.75 .9 1 r=-90,0,0 v=.03;s .3,.45,0 .28 #ca8a04;s .8,.46,.3 .28 #ca8a04;s 1.1,.1,.2 .3 #ca8a04;s 1.1,-.15,-.3 .22 #ca8a04
sushi: W #fb923c = r 0,-.2,0 1.9,.6,.85 1 q=.45;r 0,.2,0 2.15,.3,.92 2 q=.45;b 0,0,0 .4,.82,.98 #14532d plain
fries, french fries: Y R = l 0,-.4,0 .85,1,.45 2 r=180,0,0 t=.75;{"".join(f"b {-.36 + (i % 7) * .12:.2f},{.3 + (i * 37 % 10) / 28:.2f},{-.13 + (i // 7) * .13:.2f} .09,.95,.09 1 r={(i * 13 % 9) - 4},0,{(i * 7 % 11) - 5} plain;" for i in range(21))}
taco: #eab308 = E|z 0,-.4,.22 -1.1,0/-.9,.6/-.4,.95/.4,.95/.9,.6/1.1,0 .06 1 r=16,0,0;s -.7,.5,0 .36 G;s -.42,.62,0 .36 R;s -.14,.68,0 .36 #5b3a1e;s .14,.68,0 .36 G;s .42,.62,0 .36 R;s .7,.5,0 .36 G
popcorn: R #fef3c7 = l 0,-.4,0 .9,1.3,.9 1 r=180,0,0 t=.75;b -.25,-.4,.39 .1,1.28,.06 W plain;b 0,-.4,.39 .1,1.28,.06 W plain;b .25,-.4,.39 .1,1.28,.06 W plain;s 0,.4,0 .32 2 *8:.32;s 0,.6,0 .32 2 *5:.18;s 0,.75,0 .3 2
candy, lollipop: #ff5fa2 = c 0,.6,0 1.4,.3,1.4 1 r=90,0,0;T .0,.6,.17/.2,.7,.17/0,.9,.17/-.3,.6,.17/0,.2,.17/.5,.6,.17 .05 W;c 0,-.7,0 .08,1.4,.08 W
tree, oak tree, autumn tree, cherry blossom, cherry tree: L = T 0,-1.3/.04,-.6/0,.1 .19 N "trunk";T 0,-.35/.45,.15,.1 .09 N;T 0,-.2/-.42,.25,-.1 .08 N;s 0,1,0 1.5,1.35,1.5 1 matte "leaves";s .65,.5,.2 1.1 1 matte;s -.65,.55,-.1 1.15 1 matte;s .1,.5,.6 1.05 1 matte;s -.05,.55,-.6 1.05 1 matte;s .35,1.2,-.3 .95 1 matte;s -.35,1.25,.25 .95 1 matte
apple tree: L = @tree 0,0,0 1;s .7,.4,.72 .2 R;s -.6,.8,.5 .2 R;s .2,1.3,.68 .2 R;s -.2,.3,1.08 .2 R;s 1.1,.7,.3 .2 R;s .6,1.1,.5 .2 R
pine tree, fir tree: #15803d = c 0,-1.05,0 .32,.7,.32 N;k 0,-.35,0 1.75,1,1.75 1 matte;k 0,.2,0 1.35,1,1.35 1 matte;k 0,.75,0 .95,1,.95 1 matte;k 0,1.3,0 .55,1,.55 1 matte
christmas tree: #15803d = @pine_tree 0,0,0 1;s 0,-.6,0 .17 R glow *6:.75;s 0,-.05,0 .17 Y glow *5:.56;s 0,.5,0 .17 B glow *4:.4;s 0,1.05,0 .14 V glow *3:.22;E 0,1.92,0 {poly(5, .3, 90, .13)} .1 Y glow pulse:y:3:.12;b .75,-1.25,.5 .5,.4,.5 R;b -.7,-1.27,.55 .4,.35,.4 B
palm tree, palm: L = T 0,-1.4/.12,-.5/.4,.5/.55,1.05 .12 N;s .55,1.2,0 1.35,.06,.36 1 r=0,0,-10 *8:.62;s .55,.92,0 .24 M *3:.16
cactus: G = p 0,.1,0 1.3,2.2,1.3 1;T .2,.1/.8,.15/.85,.85 .2 1;T -.2,-.2/-.75,-.15/-.8,.45 .18 1;s .85,.88,0 .4 1;s -.8,.48,0 .36 1;s 0,1.22,0 .28,.16,.28 P;c 0,-1.05,0 1.1,.55,1.1 I r=180,0,0 t=.75;k 0,.6,0 .03,.16,.03 W r=0,0,-90 *7:.36;k 0,.1,0 .03,.16,.03 W r=0,0,-90 *7:.36;k 0,-.35,0 .03,.16,.03 W r=0,0,-90 *7:.36
rose: R = T 0,-1.5/.05,-.5/0,.45 .05 G;s .38,-.45,0 .7,.06,.32 L r=0,0,26;s -.35,-.8,0 .7,.06,.32 L r=0,0,-26;s 0,.68,0 .22,.62,.6 1 *5:.32;s 0,.74,0 .2,.6,.45 1 *4:.18;s 0,.8,0 .3,.55,.3 1;s 0,.42,0 .4,.07,.15 G *5:.2
tulip: R = T 0,-1.5/.04,-.5/0,.4 .055 G;E .1,-1.45,0 0,0/.16,.5/.1,1.25/-.08,.5 .04 L r=0,0,-12 smooth;s 0,.75,0 .24,.95,.5 1 *6:.2
bush, shrub: L = s 0,.1,0 1.3,1.1,1.3 1 matte;s .6,-.1,.1 1 1 matte;s -.6,-.08,0 1.05 1 matte;s .1,-.1,.55 1 1 matte;s 0,-.1,-.5 1 1 matte
leaf: G = E 0,0,0 0,-1.2/.55,-.6/.72,.1/.45,.8/0,1.35/-.45,.8/-.72,.1/-.55,-.6 .06 1 smooth v=.02;T 0,-1.6,.04/0,1.2,.04 .025 #166534;T|x 0,-.7,.04/.42,-.35,.04 .015 #166534;T|x 0,-.2,.04/.45,.15,.04 .015 #166534;T|x 0,.3,.04/.35,.6,.04 .015 #166534
grass: G = {"".join(f"E {-.9 + (i % 10) * .2:.2f},-.5,{-.3 + (i // 10) * .3:.2f} -.05,0/0,{.9 + (i * 7 % 5) / 8:.2f}/.05,0 .02 {'GL1'[i % 3]} r=0,{i * 37 % 50 - 25},{(i * 13 % 20) - 10};" for i in range(30))}
plant, potted plant, house plant: L = c 0,-.85,0 1,.75,1 I r=180,0,0 t=.75;c 0,-.45,0 1.12,.14,1.12 I;c 0,-.4,0 .95,.08,.95 #3f2412;{"".join(f"T 0,-.4/{.2 * math.cos(a):.2f},.3,{.2 * math.sin(a):.2f}/{.75 * math.cos(a):.2f},.75,{.75 * math.sin(a):.2f} .035 G;" for a in [i * .898 for i in range(7)])}s 0,.75,0 .75,.07,.42 1 r=0,0,14 *7:.72
bamboo: #65a30d = {"".join(f"c {x},{-1.1 + i * .5:.1f},{z} .17,.47,.17 1;" for x, z, h in ((-.4, 0, 5), (0, .2, 6), (.4, -.1, 5)) for i in range(h))}s -.1,.9,0 .7,.04,.14 G r=0,0,24;s .3,1.3,.2 .7,.04,.14 G r=0,0,24;s .7,.8,-.1 .7,.04,.14 G r=0,0,24
""")
recipe(f"""
chair: N = r 0,0,0 1.1,.12,1.1 1 q=.4 "seat";b|xz .46,-.5,.46 .1,1,.1 1 "leg";b|z -.48,.62,.46 .1,1.2,.1 1;r -.48,.45,0 .07,.16,.95 1 q=.4;r -.48,.75,0 .07,.16,.95 1 q=.4;r -.48,1.05,0 .07,.16,.95 1 q=.4 "back"
stool: N = c 0,.4,0 .95,.14,.95 1;T|xz .28,.35,.28/.45,-.8,.45 .05 M;h 0,-.35,0 1.06,1.06,1 S w=.03 r=90,0,0
table, dining table: N = r 0,.5,0 2.6,.12,1.5 1 q=.3 "top";b|xz 1.15,-.1,.6 .12,1.1,.12 1 "leg"
desk: N = @table 0,0,0 1;b .85,.15,0 .7,.6,1.3 1;b .85,.32,.67 .6,.24,.04 C;b .85,.04,.67 .6,.24,.04 C;@laptop -.2,.82,0 .38
sofa, couch: U = r 0,-.15,0 2.7,.5,1.1 1 q=.25;r 0,.42,-.45 2.7,.95,.35 1 q=.4;r|x 1.35,.1,.05 .35,.75,1.15 1 q=.45;r|x .58,.18,.1 1.05,.25,.85 1 q=.45;b|xz 1.2,-.48,.42 .1,.2,.1 M
bed: B = r 0,-.1,0 2.8,.35,1.7 W q=.35;r .35,.08,0 2.1,.22,1.76 1 q=.45 "blanket";r -1.05,.18,0 .5,.22,1.1 W q=.48 "pillow";r -1.45,.3,0 .12,1.2,1.8 N q=.3;r 1.45,0,0 .1,.6,1.8 N q=.3;b 0,-.35,0 2.8,.2,1.65 M;b|xz 1.35,-.55,.75 .1,.35,.1 M
lamp: C = c 0,-1.15,0 .85,.1,.85 D;T 0,-1.1/0,.4 .05 A;L 0,.55,0 .32,.55/.62,-.25 1 glow;s 0,.45,0 .3 Y glow
bookshelf, bookcase, library: N = b|x .9,0,0 .08,2.6,.6 1;b 0,-1.26,0 1.8,.07,.6 1;b 0,-.63,0 1.8,.07,.6 1;b 0,0,0 1.8,.07,.6 1;b 0,.63,0 1.8,.07,.6 1;b 0,1.26,0 1.8,.07,.6 1;b 0,0,-.28 1.8,2.6,.04 M;{_books}
book: R = r 0,0,0 1.4,.35,1.9 1 q=.2;b .06,0,0 1.36,.27,1.82 C;b 0,.18,0 1.4,.03,1.9 1 plain;b 0,-.18,0 1.4,.03,1.9 1 plain
wardrobe, closet: N = b 0,0,0 1.8,2.5,.8 1;b 0,0,.41 .03,2.4,.03 K plain;s|x .13,0,.45 .1 A
door: N = b 0,0,0 1.2,2.4,.1 1;b 0,-.55,.06 .85,.85,.03 M;b 0,.55,.06 .85,.85,.03 M;s .45,0,.12 .16 A metal;b|x .67,.04,0 .12,2.6,.2 C;b 0,1.3,0 1.46,.14,.2 C
window: W = b 0,0,0 1.8,1.8,.05 Q a=.5 glass;b|x .9,0,0 .1,1.9,.16 1;b 0,0,0 .1,1.9,.16 1;b 0,.9,0 1.9,.1,.16 1;b 0,-.9,0 1.9,.1,.16 1;b 0,0,0 1.9,.1,.16 1;b 0,-1.02,.1 2.2,.1,.4 1
fan: B = c 0,-1.1,0 1,.1,1 W;T 0,-1.05/0,.2 .06 S;c 0,.35,-.1 .4,.35,.4 W r=90,0,0;E 0,.35,.2 0,.05/.35,.35/.3,.85/-.1,.8/-.12,.2 .05 1 smooth spin:z:6;E 0,.35,.2 0,.05/.35,.35/.3,.85/-.1,.8/-.12,.2 .05 1 smooth r=0,0,120 spin:z:6;E 0,.35,.2 0,.05/.35,.35/.3,.85/-.1,.8/-.12,.2 .05 1 smooth r=0,0,240 spin:z:6;h 0,.35,.2 2,1,1 S;h 0,.35,.3 1.4,1,1 S;s 0,.35,.27 .2 R
bathtub, bath: W = r 0,0,0 2.6,.8,1.2 1 q=.45;r 0,.36,0 2.3,.12,.95 B q=.45 a=.8;s -.6,.5,.1 .3 W a=.8 bob:y:2:.04;s -.3,.5,-.2 .24 W a=.8 bob:y:3:.04;s .2,.5,.15 .28 W a=.8 bob:y:2.5:.04;T 1.1,.4/1.1,.8/.85,.8 .05 S;s|xz .9,-.45,.4 .2 A
toilet: W = r -.55,.55,0 .4,.85,.95 1 q=.2;L .15,0,0 .32,-.6/.26,-.3/.52,.05/.55,.12/.4,.1 1;o .15,.15,0 1.45,1.35,.55 1 r=90,0,0;c .15,.05,0 .7,.04,.7 B;r -.55,1,0 .46,.08,1 1 q=.4;b -.33,.82,.35 .05,.05,.2 S
fridge, refrigerator: S = r 0,0,0 1.3,2.7,1.1 1 q=.08;b 0,.45,.56 1.28,.03,.02 K plain;c -.5,.9,.62 .06,.6,.06 D;c -.5,-.2,.62 .06,.9,.06 D
oven, stove, cooker: W = r 0,0,0 1.6,1.6,1.4 1 q=.05;b 0,-.15,.71 1.25,.75,.03 K;c 0,.33,.8 .06,1.2,.06 S r=0,0,90;c|x .17,.6,.74 .16,.1,.16 D r=90,0,0;c|x .5,.6,.74 .16,.1,.16 D r=90,0,0;h|xz .38,.82,.33 .5,.5,1 K w=.04 r=90,0,0;h .38,.84,.33 .5,.5,1 R w=.045 r=90,0,0 glow;c .38,.81,.33 .3,.03,.3 R glow
washing machine: W = r 0,0,0 1.6,1.8,1.4 1 q=.06;h 0,-.1,.72 1.02,1.02,1 S w=.07;c 0,-.1,.7 .95,.08,.95 B r=90,0,0 a=.7;s .2,-.1,.74 .3,.2,.1 R;s -.1,.07,.74 .3,.2,.1 Y;s -.1,-.27,.74 .3,.2,.1 G;c .5,.68,.72 .22,.08,.22 D r=90,0,0;b -.4,.68,.71 .55,.18,.03 S
candle: C = c 0,-.3,0 .7,1.6,.7 1;T 0,.5/0,.68 .025 K;L 0,.66,0 0,0/.14,.12/.1,.35/0,.6 O glow pulse:y:5:.12;L 0,.68,0 0,0/.08,.08/.05,.22/0,.34 Y glow;L 0,-1.15,0 0,0/.7,0/.8,.15/.76,.17 A metal
mirror: A = s 0,.2,0 1.5,2.1,.1 #dbeafe glass;h 0,.2,0 1.5,2.1,1 1 w=.08 metal
clock, wall clock: D = c 0,0,0 2,.2,2 1 r=90,0,0;c 0,0,.08 1.78,.1,1.78 W r=90,0,0;b 0,0,.15 .14,.05,.03 K plain *12:.74:1;b -.16,.14,.17 .07,.5,.03 K r=0,0,50 plain;b .2,.28,.19 .05,.72,.03 K r=0,0,-35 plain;s 0,0,.2 .12 R
swing: R = T|xz 1.1,-1.2,.7/1.1,1.2,0 .07 1;c 0,1.2,0 .12,2.3,.12 1 r=0,0,90;T|x .4,1.2,0/.4,-.5,.1 .02 E;r 0,-.52,.1 .95,.08,.4 N q=.4
hammer: N = c 0,-.35,0 .2,1.9,.2 1 "handle";r .08,.7,0 .75,.32,.32 S q=.2 metal;c .5,.7,0 .4,.14,.4 S r=0,0,90 metal;T|z -.25,.72,.08/-.6,.68,.1/-.78,.5,.1 .07 S metal "claw"
axe, hatchet: N = c 0,-.35,0 .2,1.9,.2 1;E 0,.55,0 -.15,.2/.35,.28/.75,.55/.85,0/.75,-.5/.35,-.2/-.15,-.15 .14 S v=.06 metal "blade"
shovel, spade: N = c 0,-.35,0 .2,1.9,.2 1;E 0,-1.6,0 -.35,.4/.35,.4/.38,-.25/0,-.75/-.38,-.25 .07 S metal;o 0,.75,0 .6,.5,.5 1
pickaxe: N = c 0,-.35,0 .2,1.9,.2 1;T -1,.4/-.45,.68/0,.76/.45,.68/1,.4 .11 S metal;k 1.12,.32,0 .22,.4,.22 S r=0,0,-122 metal;k -1.12,.32,0 .22,.4,.22 S r=0,0,122 metal
screwdriver: R = p 0,-.85,0 .55,1,.55 1;c 0,.25,0 .12,1.4,.12 S metal;l 0,1,0 .16,.18,.05 S t=.7 metal
wrench, spanner: S = r 0,-.1,0 .26,2,.12 1 q=.4 metal;E 0,1,0 -.42,-.2/-.45,.25/-.2,.52/-.16,.12/.16,.12/.2,.52/.45,.25/.42,-.2/0,-.42 .16 1 metal;o 0,-1.15,0 .85,.85,.9 1 metal
saw: N = E 0,0,0 -1.4,.1/{"/".join(f"{-1.4 + i * .1:.1f},{-.18 if i % 2 else -.28}" for i in range(24))}/.95,.38 .04 S v=0 metal;E .9,.05,0 0,-.3/.6,-.25/.72,.3/.5,.55/0,.45 .16 1 smooth
drill: Y = r 0,.35,0 1.2,.55,.5 1 q=.35;r -.3,-.35,0 .36,1.1,.42 K r=0,0,-8 q=.35;r -.35,-.95,0 .7,.3,.5 1 q=.2;c .75,.35,0 .3,.32,.3 D r=0,0,-90 t=.6;c 1.3,.35,0 .09,.9,.09 S r=0,0,90 metal;r -.02,-.02,0 .1,.26,.14 R
knife: K = E -.2,0,0 0,-.12/1.4,-.12/1.75,.1/1.3,.2/0,.2 .03 S v=.01 metal;r -.65,.03,0 1,.26,.16 1 q=.4
fork: S = T 0,-1.4/0,-.2/0,.15,.05 .06 1 metal;r 0,.3,.05 .48,.3,.06 1 q=.4 metal;T|x .19,.35,.05/.19,.9,.1/.19,1.15,.06 .035 1 metal;T|x .065,.35,.05/.065,.9,.1/.065,1.15,.06 .035 1 metal
spoon: S = T 0,-1.4/0,-.2/0,.4,.05 .06 1 metal;s 0,.8,.05 .62,.95,.14 1 metal;s 0,.82,.11 .46,.75,.08 E
scissors: R = E 0,0,.035 0,-.1/1.4,.02/0,.14 .06 S r=0,0,14 metal;E 0,0,-.035 0,-.1/1.4,.02/0,.14 .06 S r=0,0,-14 metal;o -.72,-.36,.03 .85,.7,.7 1;o -.72,.36,-.03 .85,.7,.7 1;T 0,.02,.035/-.42,-.2,.03 .07 1;T 0,.02,-.035/-.42,.2,-.03 .07 1;c 0,.02,0 .14,.2,.14 E r=90,0,0
pencil: Y = c 0,0,0 .34,2,.34 1 n=6;k 0,-1.22,0 .34,.45,.34 C r=180,0,0;k 0,-1.38,0 .12,.16,.12 K r=180,0,0;c 0,1.08,0 .35,.18,.35 S metal;c 0,1.26,0 .33,.22,.33 P
pen: U = c 0,.1,0 .28,1.9,.28 1;k 0,-1.02,0 .28,.4,.28 S r=180,0,0 metal;c 0,1.12,0 .2 S;r .17,.75,0 .06,.75,.1 S
paintbrush, brush: N U = c 0,-.3,0 .16,1.9,.16 1;c 0,.75,0 .2,.3,.2 A metal;L 0,.88,0 .1,0/.17,.2/.08,.5/0,.62 2
ruler: Y = b 0,0,0 2.8,.5,.06 1;{"".join(f"b {-1.35 + i * .135:.2f},{.16 if i % 5 else .11},.035 .015,{.16 if i % 5 else .26},.01 K plain;" for i in range(21))}
key: A = o -.85,0,0 1.2,1.2,.9 1 metal;c .3,0,0 .15,1.7,.15 1 r=0,0,90 metal;b 1.05,-.2,0 .13,.4,.1 1;b .8,-.2,0 .13,.3,.1 1;b .6,-.2,0 .13,.36,.1 1
lock, padlock: A = r 0,-.35,0 1.3,1.1,.5 1 q=.2 metal;T -.4,.1/-.4,.65/0,1/.4,.65/.4,.1 .1 S metal;s 0,-.28,.25 .22,.22,.08 K;l 0,-.5,.25 .14,.32,.06 K
umbrella: R = L 0,.7,0 0,.55/.6,.42/1.05,.1/1.25,-.15 1 n=8;T 0,1.3/0,-1.05/.12,-1.3/.34,-1.2 .045 D "handle"
sword: S = E 0,-.35,0 -.13,0/-.13,1.9/0,2.2/.13,1.9/.13,0 .07 1 v=.025 metal "blade";r 0,-.42,0 .95,.13,.16 A q=.4 metal;c 0,-.8,0 .16,.65,.16 M;s 0,-1.2,0 .24 A metal
shield: U = E 0,0,0 -.9,.8/0,1/.9,.8/.85,-.1/.45,-.85/0,-1.25/-.45,-.85/-.85,-.1 .14 1 v=.06;b 0,-.05,.1 .16,1.75,.06 A plain;b 0,.25,.1 1.55,.16,.06 A plain;s 0,.25,.12 .4,.4,.2 A metal
bow, bow and arrow: N = T -.2,1.3/.42,.7/.55,0/.42,-.7/-.2,-1.3 .07 1;T -.2,1.28/-.55,0/-.2,-1.28 .012 W;T -.55,0/1.1,0 .03 C;k 1.2,0,0 .14,.28,.14 S r=0,0,-90;E -.35,0,0 0,0/-.3,.13/-.12,0 .02 R;E -.35,0,0 0,0/-.12,0/-.3,-.13 .02 R
anchor: E = c 0,.1,0 .16,1.9,.16 1 metal;o 0,1.2,0 .6 1;c 0,.75,0 .14,1,.14 1 r=0,0,90;T -1,-.35/-.7,-.85/0,-1.05/.7,-.85/1,-.35 .1 1;k|x 1.03,-.22,0 .34,.45,.2 1
ladder: N = b|x .45,0,0 .1,3,.1 1;{"".join(f"c 0,{-1.2 + i * .4:.1f},0 .08,.9,.08 1 r=0,0,90;" for i in range(7))}
broom: N R = c 0,.45,0 .1,2.2,.1 1;r 0,-.7,0 .85,.2,.3 2 q=.4;{"".join(f"b {-.36 + i * .08:.2f},-1.08,0 .04,.6,.24 Y r=0,0,{(i - 4.5) * 1.8:.1f} plain;" for i in range(10))}
screw: S = c 0,.75,0 .8,.2,.8 1 metal;b 0,.86,0 .6,.03,.1 D plain;c 0,0,0 .26,1.4,.26 1 metal;k 0,-.88,0 .26,.4,.26 1 r=180,0,0;T {"/".join(f"{.18 * math.cos(i * .8):.2f},{.6 - i * .034:.2f},{.18 * math.sin(i * .8):.2f}" for i in range(42))} .035 E
bolt: S = c 0,.7,0 .95,.32,.95 1 n=6 metal;c 0,-.15,0 .4,1.4,.4 1 metal;{"".join(f"h 0,{.25 - i * .13:.2f},0 .42,1,1 D r=92,0,0;" for i in range(9))}
nut: S = c 0,0,0 1.9,.6,1.9 1 n=6 metal r=90,0,0;c 0,0,0 .95,.62,.95 K r=90,0,0
nail: S = c 0,.95,0 .5,.07,.5 1 metal;c 0,0,0 .16,1.9,.16 1 metal;k 0,-1.1,0 .16,.32,.16 1 r=180,0,0
spring, coil: S = T {_coil} .06 1 metal
gears, cogs, clockwork: S = {GEARS}
wheel, tire, tyre: K = c 0,0,0 2,.5,2 1 r=90,0,0 matte;c 0,0,0 1.25,.53,1.25 S r=90,0,0 metal;b 0,0,.27 .5,.12,.06 D plain *5:.34:1;s 0,0,.28 .25,.25,.1 R
laptop: S = r 0,-.55,.1 2.2,.1,1.45 1 q=.4 metal;b 0,-.49,0 1.9,.02,.7 K plain "keyboard";b 0,-.49,.58 .6,.02,.35 E plain;r 0,.2,-.72 2.2,1.5,.08 1 r=-12,0,0 q=.4;b 0,.2,-.67 2,1.28,.02 #0ea5e9 r=-12,0,0 glow plain "screen"
phone, smartphone, iphone, cell phone: K = r 0,0,0 1.1,2.2,.14 1 q=.45;r 0,0,.055 1,2.05,.05 #0ea5e9 q=.4 glow;{"".join(f"r {-.32 + (i % 4) * .215:.2f},{.65 - (i // 4) * .26:.2f},.085 .16,.16,.03 {'RGYVOWBP'[i % 8]} q=.35;" for i in range(12))}
tablet, ipad: S = r 0,0,0 1.7,2.3,.12 1 q=.45;b 0,0,.06 1.5,2.05,.02 #0ea5e9 glow plain
computer, monitor, desktop computer: K = r 0,.45,0 2.3,1.4,.1 1 q=.4;b 0,.45,.06 2.12,1.22,.02 #0ea5e9 glow plain "screen";b 0,-.4,-.05 .2,.4,.08 S;r 0,-.6,0 .9,.06,.5 S q=.4;r 0,-.6,.75 1.6,.08,.5 W q=.4 "keyboard";{_k}s 1.05,-.57,.75 .28,.16,.42 W "mouse"
tv, television: K = r 0,.2,0 2.9,1.7,.1 1 q=.4;b 0,.2,.06 2.7,1.5,.02 #1d4ed8 glow plain;b 0,-.75,0 .12,.3,.12 D;r 0,-.9,0 1.2,.06,.5 D q=.4
camera: K = r 0,0,0 2,1.25,.7 1 q=.2;r 0,.72,0 .7,.28,.5 1 q=.2;c 0,-.02,.55 .95,.5,.95 D r=90,0,0 "lens";c 0,-.02,.82 .75,.06,.75 #1e3a8a r=90,0,0;s .1,.08,.84 .16,.16,.05 W;c .7,.68,0 .22,.12,.22 R;b -.7,.38,.36 .35,.2,.03 #fef9c3 glow
headphones, headset: K = T -.95,-.1/-.85,.75/0,1.15/.85,.75/.95,-.1 .09 1;c|x .9,-.35,0 .85,.32,.85 1 r=0,0,90;c|x .7,-.35,0 .72,.16,.72 E r=0,0,90
microphone, mic: K = c 0,-.55,0 .42,1.7,.42 1 r=180,0,0 t=.7;c 0,.38,0 .5,.14,.5 A;s 0,.72,0 .8,.85,.8 E metal;h 0,.72,0 .82,1,1 S;h 0,.72,0 .82,1,1 S r=0,60,0;h 0,.72,0 .82,1,1 S r=0,120,0;h 0,.72,0 .82,1,1 S r=90,0,0
speaker: K = r 0,0,0 1.3,2.2,1 1 q=.12;c 0,-.4,.5 .95,.06,.95 E r=90,0,0;s 0,-.4,.5 .78,.78,.16 D pulse:y:6:.06;c 0,.62,.5 .55,.06,.55 E r=90,0,0;s 0,.62,.5 .45,.45,.12 D pulse:y:6:.06
game controller, controller, joystick: D = E 0,0,0 -1.2,-.7/-1.35,0/-1,.6/-.4,.55/.4,.55/1,.6/1.35,0/1.2,-.7/.8,-.6/.45,-.12/-.45,-.12/-.8,-.6 .36 1 smooth v=.12;c|x .4,.05,.28 .34,.22,.34 K r=90,0,0;b -.78,.28,.21 .38,.12,.1 E;b -.78,.28,.21 .12,.38,.1 E;c .94,.28,.22 .15,.1,.15 R r=90,0,0;c .62,.28,.22 .15,.1,.15 B r=90,0,0;c .78,.44,.22 .15,.1,.15 Y r=90,0,0;c .78,.12,.22 .15,.1,.15 G r=90,0,0
light bulb, lightbulb, bulb: #fef08a = L 0,0,0 0,1.15/.45,1/.7,.5/.55,-.05/.32,-.4/.3,-.6 1 glow a=.65 "glass";c 0,-.85,0 .62,.5,.62 S metal;h 0,-.75,0 .64,2,2 E r=92,0,0;h 0,-.95,0 .64,2,2 E r=92,0,0;s 0,-1.15,0 .3,.2,.3 K;T -.18,-.4/-.22,.3/-.1,.5/0,.3/.1,.5/.22,.3/.18,-.4 .03 O glow "filament"
battery: K = c 0,-.2,0 .95,1.5,.95 1;c 0,.72,0 .95,.34,.95 #d97706 metal;c 0,.96,0 .36,.16,.36 S metal "plus";b 0,.3,.48 .3,.07,.03 W plain;b 0,.3,.48 .07,.3,.03 W plain;b 0,-.65,.48 .3,.07,.03 W plain "minus"
chip, cpu, processor, microchip: K = r 0,0,0 1.7,.22,1.7 1 q=.2;b 0,.12,0 .85,.03,.85 E;{"".join(f"b|x .98,-.05,{-.7 + i * .2:.1f} .3,.05,.09 A plain;b|z {-.7 + i * .2:.1f},-.05,.98 .09,.05,.3 A plain;" for i in range(8))}
robot arm, robotic arm: O = c 0,-1.1,0 1.2,.3,1.2 D;c 0,-.8,0 .8,.4,.8 1;T 0,-.6/-.35,.55 .18 1;c -.35,.55,0 .5 D r=90,0,0 "joint";T -.35,.55/.85,.95 .14 1;c .85,.95,0 .38,.42,.38 D r=90,0,0;T .85,.95/1.2,.4 .1 1;T|z 1.2,.4,.05/1.18,.22,.25/1.25,-.05,.12 .05 S "gripper"
drone, quadcopter: W = r 0,0,0 .9,.26,.6 1 q=.4;T|xz 0,.02,0/.9,.1,.8 .06 K;c|xz .9,.17,.8 .2,.18,.2 D "motor";b|xz .9,.29,.8 1,.02,.1 E spin:y:12;b|xz .9,.29,.8 .1,.02,1 E spin:y:12;s .4,-.12,0 .26 K "camera";T|xz .3,-.1,.3/.35,-.45,.35 .03 E
solar panel: #1e3a8a = b 0,.3,0 2.6,.08,1.7 1 r=32,0,0;{"".join(f"b {-1.3 + i * .433:.2f},.3,0 .03,.1,1.72 S r=32,0,0 plain;" for i in range(7))}T|x .9,.3,-.3/.9,-.9,-.4 .05 E;T|x .9,.05,.5/.9,-.9,.55 .05 E
satellite dish: W = L 0,.3,0 0,0/.5,.1/1,.4/1.25,.75 1 r=52,0,0;T 0,.3/0,.95,.95 .03 E;s 0,.97,.98 .18 R;T 0,.25,-.05/0,-1,-.1 .1 E;c 0,-1.05,-.1 1,.1,1 D
microscope: W = r 0,-1.1,0 1.2,.18,.9 K q=.4;T -.45,-1/-.6,-.2/-.35,.6 .13 1;b 0,-.45,0 .9,.08,.7 D "stage";c .12,.45,0 .34,1.2,.34 1 r=0,0,14;c -.06,1.12,0 .26,.3,.26 K r=0,0,14 "eyepiece";c .28,-.2,0 .18,.3,.18 S r=0,0,14 "lens";c -.55,-.3,0 .4 E r=90,0,0 "focus knob"
telescope: #1e3a8a = c .1,.55,0 .5,1.9,.5 1 r=0,0,-58;c .98,1.1,0 .6,.3,.6 A r=0,0,-58;c -.82,-.02,0 .24,.5,.24 K r=0,0,-58;T 0,.35/.6,-1.2 .045 N;T 0,.35/-.3,-1.2,.52 .045 N;T 0,.35/-.3,-1.2,-.52 .045 N;s 0,.38,0 .24 D
magnifying glass, magnifier: D = h 0,.5,0 1.2,1.2,1 1 w=.09;s 0,.5,0 1.2,1.2,.12 Q a=.45 glass;p .55,-.65,0 .35,1.3,.35 N r=0,0,26
compass: A = c 0,0,0 2,.22,2 1 r=90,0,0 metal;c 0,0,.09 1.75,.08,1.75 W r=90,0,0;E 0,0,.18 0,.7/.13,0/-.13,0 .05 R r=0,0,-28 "north";E 0,0,.18 0,-.7/-.13,0/.13,0 .05 U r=0,0,-28;s 0,0,.22 .14 A;b 0,0,.15 .12,.05,.02 K plain *8:.76:1
scale, balance, scales of justice: A = c 0,-1.1,0 1,.12,1 1 metal;c 0,0,0 .1,2.2,.1 1 metal;c 0,.95,0 .08,2.3,.08 1 r=0,0,90 metal;T|x 1.1,.95/.75,.1 .012 E;T|x 1.1,.95/1.45,.1 .012 E;L 1.1,.05,0 0,-.15/.3,-.08/.45,.08 1;L -1.1,.05,0 0,-.15/.3,-.08/.45,.08 1
thermometer: W R = p 0,.2,0 .75,2.2,.75 1 a=.6 glass;s 0,-1,0 .6 2;c 0,-.25,0 .16,1.3,.16 2;{"".join(f"b .24,{-.5 + i * .22:.2f},.1 .14,.02,.02 K plain;" for i in range(8))}
syringe: Q = c 0,0,0 .5,1.5,.5 1 r=0,0,90 a=.5 glass;c .2,0,0 .44,.9,.44 B r=0,0,90 a=.8;c 1.35,0,0 .03,1.1,.03 S r=0,0,90;c -1,0,0 .12,.8,.12 W r=0,0,90;c -1.4,0,0 .5,.08,.5 W r=0,0,90;b -.75,0,0 .08,.85,.3 W
printer: W = r 0,0,0 2,.9,1.3 1 q=.12;b 0,.58,-.35 1.3,.7,.05 W r=-14,0,0;b 0,-.12,.8 1.3,.03,.6 W;b 0,.1,.66 1.45,.12,.03 K;b .65,.47,.35 .45,.03,.25 #0ea5e9 glow
flashlight, torch: K = c -.4,0,0 .42,1.6,.42 1 r=0,0,90;c .62,0,0 .75,.5,.75 1 r=0,0,90 t=.6;c .9,0,0 .68,.06,.68 #fef9c3 r=0,0,90 glow;k 1.75,0,0 1.6,1.7,1.6 Y r=0,0,90 a=.2 glow;r -.35,.22,0 .3,.1,.16 R
watch, wristwatch: A = c 0,0,0 1.1,.2,1.1 1 r=90,0,0 metal;c 0,0,.08 .95,.1,.95 W r=90,0,0;b 0,.14,.15 .05,.3,.02 K plain;b .12,.04,.16 .04,.38,.02 K r=0,0,-70 plain;r 0,.85,-.1 .5,.8,.08 M r=-15,0,0;r 0,-.85,-.1 .5,.8,.08 M r=15,0,0;c .6,0,0 .14,.12,.14 A r=0,0,90
radio: R = r 0,0,0 2.2,1.3,.6 1 q=.2;c -.55,-.05,.3 .9,.08,.9 K r=90,0,0;b .5,.25,.31 .85,.28,.03 #fef9c3 glow;c .25,-.25,.34 .3,.14,.3 W r=90,0,0;c .75,-.25,.34 .3,.14,.3 W r=90,0,0;T .9,.6/1.4,1.6 .025 S
calculator: D = r 0,0,0 1.4,2.1,.2 1 q=.3;b 0,.68,.11 1.15,.4,.02 #bbf7d0 glow;{"".join(f"r {-.42 + (i % 4) * .28:.2f},{.22 - (i // 4) * .3:.2f},.11 .22,.22,.06 {'O' if i % 4 == 3 else 'E'} q=.3;" for i in range(16))}
server, server rack: K = r 0,0,0 1.4,2.6,1.2 1 q=.05;{"".join(f"b 0,{-1.05 + i * .35:.2f},.61 1.25,.28,.03 D;s .3,{-1.05 + i * .35:.2f},.63 .05 G glow pulse:y:{3 + i}:.3;s .42,{-1.05 + i * .35:.2f},.63 .05 B glow pulse:y:{4 + i}:.3;" for i in range(7))}
guitar, acoustic guitar: #c2702a = E 0,0,0 -.55,-1.3/0,-1.42/.55,-1.3/.72,-.8/.48,-.3/.55,.1/.35,.42/0,.5/-.35,.42/-.55,.1/-.48,-.3/-.72,-.8 .3 1 smooth v=.04;c 0,-.15,.16 .4,.02,.4 K r=90,0,0;b 0,1.1,.16 .16,1.7,.08 M;b 0,2.1,.14 .26,.42,.08 M;r 0,-.85,.18 .5,.1,.06 K;{"".join(f"T {-.055 + i * .022:.3f},-.85,.23/{-.055 + i * .022:.3f},2.05,.21 .005 W;" for i in range(6))}s|x .18,1.98,.14 .09 S;s|x .18,2.11,.14 .09 S;s|x .18,2.24,.14 .09 S
electric guitar: R = E 0,0,0 -.6,-1.1/0,-1.2/.6,-1.1/.7,-.6/.4,-.2/.62,.35/.25,.1/-.25,.1/-.7,.45/-.42,-.2/-.7,-.6 .18 1 smooth v=.05;b 0,.95,.1 .15,1.9,.07 M;E 0,1.9,.1 -.12,0/.14,0/.3,.5/0,.42 .06 M;r 0,-.35,.12 .42,.12,.05 K;r 0,-.65,.12 .42,.12,.05 K;c .35,-.6,.12 .1,.08,.1 W r=90,0,0;c .35,-.8,.12 .1,.08,.1 W r=90,0,0
piano, keyboard instrument: K = b 0,.3,-.2 2.8,1.6,.7 1;b 0,-.05,.4 2.8,.16,.7 1;{"".join(f"b {-1.28 + i * .197:.2f},.06,.45 .185,.06,.55 W;" for i in range(14))}{"".join(f"b {-1.18 + i * .197:.2f},.11,.34 .1,.07,.33 K plain;" for i in range(13) if i % 7 not in (2, 6))}b|x 1.3,-.6,.6 .12,1,.12 1;b 0,.55,.18 .9,.5,.03 W
drum, drums: R = c 0,0,0 1.9,1.1,1.9 1;c 0,.55,0 2,.12,2 A metal;c 0,-.55,0 2,.12,2 A metal;c 0,.62,0 1.85,.04,1.85 W;T|x .4,.75,.2/1.05,1.3,.9 .04 N;s|x .4,.74,.18 .14 N
violin, cello: I = E 0,0,0 -.42,-1/0,-1.08/.42,-1/.52,-.65/.28,-.35/.42,.05/.2,.3/-.2,.3/-.42,.05/-.28,-.35/-.52,-.65 .2 1 smooth v=.05;b 0,.5,.14 .12,1.3,.06 K;s 0,1.3,.1 .2,.28,.18 M;T -.03,-.7,.2/-.03,1.15,.18 .005 W;T .03,-.7,.2/.03,1.15,.18 .005 W;T .9,-1.2,.1/1.1,1.2,.1 .03 M "bow";T .98,-1.18,.1/1.17,1.18,.1 .012 W
trumpet: A = T -1.5,.1/.4,.1/.9,.1/1,-.15/.8,-.35/-.6,-.35/-.8,-.12/-.6,.1 .06 1 metal;L .85,.1,0 .07,0/.1,.5/.25,.85/.55,1.05 1 r=0,0,-90 metal;c -.15,.02,0 .2,.75,.2 1;c .13,.02,0 .2,.75,.2 1;c .41,.02,0 .2,.75,.2 1;k -1.58,.1,0 .2 S r=0,0,-90
xylophone: R = b|z 0,-.12,.35 2.7,.1,.12 N;{"".join(f"r {-1.15 + i * .33:.2f},0,0 .27,.1,{1.5 - i * .11:.2f} {c} q=.4;" for i, c in enumerate("ROYGBUVP"))}T .2,.3,.3/1.1,.8,1.1 .03 N;s .2,.28,.28 .2 R
music note, musical note: K = s -.45,-.85,0 .62,.46,.3 1 r=0,0,22;s .6,-.65,0 .62,.46,.3 1 r=0,0,22;b -.18,.1,0 .09,1.8,.09 1;b .87,.3,0 .09,1.8,.09 1;b .345,1.08,0 1.14,.24,.09 1 r=0,0,11
soccer ball, football: W K = s 0,0,0 2 1;{"".join(f"s {x * .9:.2f},{y * .9:.2f},{z * .9:.2f} .5 2;" for x, y, z in _soccer)}
basketball: #ea7317 = s 0,0,0 2 1 matte;h 0,0,0 2.01,1,1 K;h 0,0,0 2.01,1,1 K r=0,90,0;h 0,0,0 2.01,1,1 K r=90,0,0
tennis ball: #bef264 = s 0,0,0 1.8 1 matte;T {_seam} .03 W
baseball: W = s 0,0,0 1.8 1;T {_seam} .03 R
american football, rugby ball: #7c2d12 = L 0,0,0 0,-1.35/.3,-1/.62,-.35/.62,.35/.3,1/0,1.35 1 r=0,0,90;b 0,.63,0 .8,.04,.06 W plain;b -.3,.64,0 .04,.05,.28 W plain;b -.1,.64,0 .04,.05,.28 W plain;b .1,.64,0 .04,.05,.28 W plain;b .3,.64,0 .04,.05,.28 W plain
bowling ball: #1e3a8a = s 0,0,0 1.9 1 metal;s|x .15,.76,.5 .2 K;s 0,.88,.25 .2 K
bowling pin: W R = L 0,0,0 0,-1.2/.25,-1.2/.42,-.55/.36,0/.15,.5/.23,.9/.16,1.12/0,1.18 1;c 0,.45,0 .36,.08,.36 2
tennis racket, racket: R = h 0,.7,0 1.12,1.42,1 1 w=.05;{"".join(f"b {-.45 + i * .15:.2f},.7,0 .012,1.35,.012 W plain;" for i in range(7))}{"".join(f"b 0,{.1 + i * .15:.2f},0 1.1,.012,.012 W plain;" for i in range(9))}c 0,-.75,0 .17,1.4,.17 K
baseball bat: #d9a05b = L 0,0,0 0,-1.4/.2,-1.38/.12,-1.25/.1,-.4/.24,.6/.26,1.25/.12,1.4/0,1.4 1
dumbbell: K = c 0,0,0 .18,1.4,.18 S r=0,0,90 metal;c|x .72,0,0 1.05,.28,1.05 1 r=0,0,90 n=6;c|x 1,0,0 .82,.28,.82 1 r=0,0,90 n=6
barbell: S = c 0,0,0 .1,4,.1 1 r=0,0,90 metal;c|x 1.4,0,0 1.5,.18,1.5 R r=0,0,90;c|x 1.6,0,0 1.2,.18,1.2 B r=0,0,90;c|x 1.78,0,0 .9,.18,.9 Y r=0,0,90
skateboard: V = r 0,.05,0 2.2,.09,.7 1 q=.45;r 1.2,.14,0 .4,.09,.68 1 r=0,0,22 q=.45;r -1.2,.14,0 .4,.09,.68 1 r=0,0,-22 q=.45;c|xz .7,-.16,.28 .26,.16,.26 W r=90,0,0;c|x .7,-.14,0 .08,.6,.08 S r=90,0,0
trophy: A = L 0,0,0 .28,-.2/.1,0/.1,.2/.55,.6/.7,1.3/.64,1.3/.5,.65/0,.35 1 metal;T|x .62,1.1/1.05,1.05/.9,.6/.5,.5 .05 1 metal;b 0,-.4,0 .85,.4,.85 M;b 0,-.68,0 1.05,.16,1.05 K;E 0,.95,.66 {poly(5, .22, 90, .1)} .05 W
medal, gold medal: A = E 0,0,0 -.5,1.6/-.1,1.6/.2,.5/0,.3 .04 R;E 0,0,.02 0,.3/-.2,.5/.1,1.6/.5,1.6 .04 B;c 0,-.3,.02 1.4,.14,1.4 1 r=90,0,0 metal;E 0,-.3,.1 {poly(5, .45, 90, .2)} .08 C
goal, soccer goal: W = c|x 1.5,0,.5 .1,1.7,.1 1;c 0,.85,.5 .1,3,.1 1 r=0,0,90;{"".join(f"T {-1.5 + i * .3:.1f},.85,.5/{-1.5 + i * .3:.1f},.2,-.3/{-1.5 + i * .3:.1f},-.85,-.6 .01 S;" for i in range(11))}T -1.5,.6,.2/1.5,.6,.2 .01 S;T -1.5,.2,-.3/1.5,.2,-.3 .01 S;T -1.5,-.3,-.47/1.5,-.3,-.47 .01 S
basketball hoop, hoop: O = b 0,1.2,0 1.5,1.05,.08 W a=.85;b 0,1.05,.05 .55,.4,.02 R a=.6;h 0,.8,.48 .76,.76,1 1 w=.03 r=90,0,0;c 0,-.3,-.2 .14,2.8,.14 E;{"".join(f"T {.38 * math.cos(a):.2f},.8,{.48 + .38 * math.sin(a):.2f}/{.2 * math.cos(a + .4):.2f},.3,{.48 + .2 * math.sin(a + .4):.2f} .01 W;" for a in [i * .63 for i in range(10)])}
dice, die: W K = r 0,0,0 1.6 1 q=.15;{_dots}
sun: Y = s 0,0,0 1.7 1 glow pulse:y:1.5:.03;k 0,0,0 .3,.5,.3 O r=0,0,-90 glow pulse:y:2:.15 *12:1.25:1
star: Y = E 0,0,0 {STAR} .35 1 v=.12 glow
cloud: W = s 0,.15,0 1.4,1.1,1.4 1 matte;s .75,0,.1 1.05,.85,1.05 1 matte;s -.75,-.02,0 1.1,.88,1.1 1 matte;s .3,.45,-.1 .95 1 matte;s -.35,.42,.1 .9 1 matte;s 1.2,-.15,0 .7 1 matte;s -1.2,-.18,0 .7 1 matte
rain, rain cloud: E = @cloud 0,.7,0 1 E;{"".join(f"p {-1 + (i % 8) * .29:.2f},{-.35 - (i * 37 % 10) / 10:.2f},{-.3 + (i % 3) * .3:.1f} .12,.3,.12 B bob:y:{4 + (i % 5) * .5}:.35;" for i in range(20))}
storm, thunderstorm: D = @cloud 0,.8,0 1 D;E 0,-.3,.1 .1,.6/-.35,-.15/0,-.1/-.2,-.9/.4,.1/.05,.08/.35,.6 .12 Y glow pulse:y:7:.12
lightning, lightning bolt: Y = E 0,0,0 .25,1.4/-.65,-.15/-.05,-.08/-.4,-1.4/.75,.3/.12,.22/.7,1.4 .25 1 v=.06 glow
rainbow: R = {"".join(f"T {'/'.join(f'{r * math.cos(math.pi * i / 14):.2f},{r * math.sin(math.pi * i / 14) - .6:.2f}' for i in range(15))} .075 {c};" for r, c in zip((1.75, 1.6, 1.45, 1.3, 1.15, 1.0), "ROYGUV"))}@cloud -1.4,-.65,.1 .45;@cloud 1.4,-.65,.1 .45
snowflake: Q = {"".join(f"c {.6 * math.cos(a):.2f},{.6 * math.sin(a):.2f},0 .09,1.2,.09 1 r=0,0,{math.degrees(a) - 90:.0f};" + "".join(f"c {k * math.cos(a) + .16 * math.cos(a + s):.2f},{k * math.sin(a) + .16 * math.sin(a + s):.2f},0 .07,.36,.07 1 r=0,0,{math.degrees(a + s) - 90:.0f};" for k in (.55, .88) for s in (-.9, .9)) for a in [i * math.pi / 3 for i in range(6)])}
water drop, raindrop, drop: B = L 0,0,0 0,-.9/.42,-.8/.7,-.3/.5,.3/.15,.95/0,1.25 1 glass a=.8
fire, flame: R = L 0,0,0 0,-1/.5,-.85/.68,-.35/.4,.4/0,1.4 1 glow a=.35 pulse:y:5:.07;L 0,0,0 0,-.9/.38,-.78/.48,-.35/.28,.2/0,.85 O glow a=.6 pulse:y:6:.09;L 0,0,0 0,-.8/.24,-.7/.3,-.4/.15,.05/0,.4 Y glow pulse:y:7:.12
campfire, bonfire: R = @fire 0,.25,0 .85;c 0,-.65,0 .24,1.7,.24 N r=0,0,82;c 0,-.65,0 .24,1.7,.24 N r=0,60,82;c 0,-.65,0 .24,1.7,.24 N r=0,120,82;s 0,-.75,0 .4,.28,.34 H *9:1.05
mountain, mountains, everest: #64748b = c 0,0,0 2.6,2.3,2.6 1 n=7 t=0;c 0,.8,0 .82,.72,.82 W n=7 t=0;c 1.3,-.35,.4 1.8,1.6,1.8 #475569 n=6 t=0;c 1.3,.24,.4 .52,.45,.52 W n=6 t=0;c -1.3,-.45,.3 1.7,1.4,1.7 #52637a n=6 t=0;c 0,-1.18,.1 5,.08,3.4 L
volcano: #57534e = L 0,0,0 1.7,-1/1.1,-.4/.6,.45/.42,.75/.3,.6 1 matte;c 0,.62,0 .68,.06,.68 O glow "lava";T .35,.72,.19/.65,.15,.36/1.05,-.5,.6 .08 O glow;T 0,.72,.4/-.1,.15,.75/-.1,-.5,1.2 .08 O glow;T -.4,.72,.05/-.75,.15,.1/-1.2,-.5,0 .08 O glow;s 0,1,0 .24 R glow bob:y:2:.35;s .1,1.2,.05 .22 O glow bob:y:2.5:.35;s -.1,1.35,0 .2 Y glow bob:y:3:.35;s 0,1.8,0 .6 E a=.5 bob:y:1:.08;s .15,2.15,0 .8 E a=.4 bob:y:1:.08 "ash"
island: #f4d58d = s 0,-.6,0 3,.8,2.4 1;c 0,-.72,0 4.4,.1,3.8 B a=.75;@palm_tree 0,.75,0 .75;s -.7,-.2,.5 .4,.28,.3 H
iceberg: #e0f2fe = c 0,.45,0 1.5,1.2,1.3 1 n=6 t=.25;c 0,-1,0 2.3,1.7,2 #7dd3fc r=180,0,0 n=7 t=.3 a=.85;c 0,-.15,0 4.2,.05,3.6 U a=.55
tornado, hurricane: E = {"".join(f"o {.12 * math.sin(i * .7):.2f},{-1.2 + i * .22:.2f},{.12 * math.cos(i * .7):.2f} {.35 + i * .22:.2f},{.35 + i * .22:.2f},.7 1 r=90,0,0 a=.75 bob:x:{3 + i * .15:.1f}:.09;" for i in range(12))}
wave, ocean wave, tsunami: U = E 0,0,0 -2,-.8/-2,-.3/-1.2,-.1/-.4,.5/.4,1/1.1,.85/1.25,.4/.85,.55/.45,.3/.7,-.25/2,-.35/2,-.8 1.6 1 a=.85;{"".join(f"s|z {.5 + i * .16:.2f},{.95 - abs(i - 2) * .06:.2f},.55 .24 W;s|z {.5 + i * .16:.2f},{.95 - abs(i - 2) * .06:.2f},.2 .24 W;" for i in range(5))}
crystal, crystals: V = c 0,.2,0 .7,2,.7 1 n=6 t=.25 a=.85;c .55,-.15,.1 .5,1.35,.5 1 r=8,0,-28 n=6 t=.25 a=.85;c -.55,-.2,0 .5,1.25,.5 1 r=0,0,30 n=6 t=.25 a=.85;c .15,-.3,.5 .42,1,.42 1 r=32,0,-6 n=6 t=.25 a=.85;s 0,-.95,0 1.7,.5,1.4 #57534e
diamond, gem, jewel: Q = c 0,.35,0 1.8,.45,1.8 1 n=8 t=.6 a=.85;c 0,-.45,0 1.8,1.15,1.8 1 r=180,0,0 n=8 t=0 a=.85
comet, meteor, asteroid: Q = s 1.2,.5,0 .75 1 glow;k .2,.12,0 .7,2.2,.7 B r=0,0,111 a=.35 glow;k .05,.06,0 .55,2.7,.55 W r=0,0,111 a=.35 glow
black hole: Y = s 0,0,0 1.2 #000000 matte;o 0,0,0 2.5,2.5,.12 1 r=76,0,10 glow;o 0,0,0 3.2,3.2,.12 O r=76,0,10 glow a=.85;o 0,0,0 3.9,3.9,.12 R r=76,0,10 glow a=.7;h 0,0,0 1.42,1,1 1 glow
galaxy, milky way: W = s 0,0,0 .6,.4,.6 #fef9c3 glow;{_galaxy}
human heart, heart organ: R = s -.32,.25,0 1.05,1.15,.95 #b91c1c r=0,0,24 pulse:y:3:.05 "right side";s .3,.15,.05 1.15,1.35,1 1 r=0,0,-20 pulse:y:3:.05 "left side";s .08,-.45,.05 .95,1.1,.82 1 r=0,0,-10 pulse:y:3:.05;T .05,.6/.05,1.2/-.35,1.4/-.7,1.1,-.1 .16 R "aorta";T -.55,.5,.05/-.6,1.3,.05 .14 #2563eb "vein";T .3,.65,.2/.35,1.05,.25/.8,1.15,.2 .13 #2563eb;T -.1,.4,.5/.1,-.1,.56/.05,-.55,.5 .035 Y
brain, human brain: P = s|z 0,.1,.32 1.75,1.25,.72 1;{"".join(f"T|z {'/'.join(f'{-.75 + i * .22:.2f},{.1 + .55 * math.sin(math.pi * (.12 + i * .11)) * k:.2f},{.34 + .33 * (1 - k * .6):.2f}' for i in range(8))} .085 #f472b6;" for k in (1.0, .7, .35, -.1, -.45))}s -.62,-.5,0 .7,.5,.85 1 "cerebellum";T -.1,-.45/-.2,-.85/-.22,-1.2 .15 C "brain stem"
lungs: #fb7185 = L .62,0,0 0,-.85/.42,-.8/.5,-.3/.38,.4/.15,.85/0,.9 1 r=0,0,6 pulse:y:1:.06 "lung";L -.62,0,0 0,-.85/.42,-.8/.5,-.3/.38,.4/.15,.85/0,.9 1 r=0,0,-6 pulse:y:1:.06;T|x 0,.7/.25,.4/.55,.15,.1 .07 C;T 0,1.5/0,.7 .11 C "windpipe"
tooth: W = s 0,.42,0 1.15,.85,1 1;s|xz .25,.72,.2 .5,.4,.45 1;L|xz .27,-.15,.16 0,-.9/.1,-.8/.22,0/.25,.4 C
bone: C = c 0,0,0 .4,1.8,.4 1 r=0,0,90;s|x .98,.2,0 .6,.55,.5 1;s|x .98,-.2,0 .6,.55,.5 1
skull: C = s -.05,.3,0 1.55,1.4,1.3 1;r .3,-.42,0 .85,.62,.85 1 q=.3;s|z .62,.22,.28 .3,.4,.4 K;k .72,-.12,0 .16,.26,.2 K;b|z .73,-.52,.06 .06,.2,.1 W;b|z .73,-.52,.18 .06,.2,.1 W;b|z .73,-.52,.3 .06,.2,.1 W
skeleton, human skeleton: C = @skull 0,1.5,0 .38;{"".join(f"c -.03,{.95 - i * .13:.2f},0 .16,.1,.16 1;" for i in range(9))}{"".join(f"T|z -.05,{.85 - i * .16:.2f},0/.05,{.82 - i * .16:.2f},.36/.26,{.75 - i * .16:.2f},.12 .03 1;" for i in range(5))}r 0,-.28,0 .22,.25,.55 1 q=.45;T|z 0,.92,.36/0,.45,.46/.12,0,.46 .045 1;s|z .13,-.06,.46 .15 1;T|z 0,-.35,.18/.02,-.85,.2/0,-1.35,.2 .055 1;r|z .1,-1.4,.2 .32,.08,.13 1
hand: F = r 0,-.35,0 1,1.05,.32 1 q=.45;T -.38,.1/-.43,.5/-.45,.72 .13 1;T -.13,.1/-.15,.5/-.15,.95 .13 1;T .13,.1/.15,.5/.15,.9 .13 1;T .38,.1/.43,.5/.45,.62 .13 1;s -.45,.74,0 .26 1;s -.15,.97,0 .26 1;s .15,.92,0 .26 1;s .45,.64,0 .26 1;s .89,.08,.06 .28 1;T .4,-.55/.75,-.25,.05/.88,.05,.06 .14 1
virus, coronavirus: #dc2626 = s 0,0,0 1.5 1 matte;{"".join(f"T {x * .74:.2f},{y * .74:.2f},{z * .74:.2f}/{x * 1.05:.2f},{y * 1.05:.2f},{z * 1.05:.2f} .035 #fca5a5;s {x * 1.09:.2f},{y * 1.09:.2f},{z * 1.09:.2f} .18 #f87171;" for x, y, z in _ball)}
bacteria, bacterium: G = p 0,0,0 1.6,1.8,1.6 1 r=0,0,90 a=.75;T -.4,0/-.1,.15,.1/.2,-.1,-.05/.45,.1 .05 V "DNA";T -.85,0/-1.4,.2/-1.9,-.1 .025 #86efac bob:y:3:.08 "flagellum";T -.85,.15,.15/-1.4,.35,.2/-1.9,.05,.18 .025 #86efac bob:y:4:.08;T -.85,-.15,-.12/-1.4,.05,-.17/-1.9,-.25,-.14 .025 #86efac bob:y:3.5:.08
neuron, nerve cell, brain cell: V = s -1.2,.1,0 .85,.75,.75 1 "cell body";s -1.15,.15,.3 .32 Y "nucleus";{"".join(f"T -1.2,.1/{-1.2 + .55 * math.cos(a):.2f},{.1 + .55 * math.sin(a):.2f},{.15 * math.cos(3 * a):.2f}/{-1.2 + .95 * math.cos(a + .2):.2f},{.1 + .95 * math.sin(a + .2):.2f},{.3 * math.sin(2 * a):.2f} .06 1;" for a in (1, 1.9, 2.7, 3.5, 4.3, 5.2))}T -.85,.08/0,0/1,.05 .07 1 "axon";p -.45,.03,0 .36,.34,.36 C r=0,0,90;p -.03,.03,0 .36,.34,.36 C r=0,0,90;p .39,.03,0 .36,.34,.36 C r=0,0,90;p .81,.03,0 .36,.34,.36 C r=0,0,90;T 1,.05/1.4,.4/1.65,.57 .045 1;T 1,.05/1.4,.05,.25/1.65,.05,.35 .045 1;T 1,.05/1.4,-.3/1.65,-.47 .045 1;s -.7,.05,.1 .2 Y glow bob:x:.8:.8 "signal"
pendulum: A = b 0,1.3,0 1.8,.1,.3 N;c|x .85,0,0 .08,2.6,.08 N;b 0,-1.3,0 2.1,.1,.8 N;T 0,1.25/.55,-.5 .015 W;s .6,-.65,0 .4 1 metal "bob";T -.62,-.62/0,-.82/.5,-.72 .01 R
newtons cradle: S = T|xz 1.2,-1,.5/1.2,.9,.5 .05 1 metal;c|z 0,.9,.5 .1,2.4,.1 1 r=0,0,90;b 0,-1.05,0 2.8,.12,1.3 K;{"".join(f"T|z {x},.9,.5/{x},-.35,0 .01 W;s {x},-.42,0 .4 1 metal;" for x in (-.6, -.2, .2, .6))}T|z 1,.9,.5/1.62,-.1,0 .01 W;s 1.65,-.18,0 .4 1 metal
ramp, inclined plane: N U = E 0,0,0 -1.6,-.8/1.6,-.8/1.6,.8 1.2 1;b .35,.42,0 .7,.6,.7 2 r=0,0,26.6 "block"
seesaw, lever: N = E 0,0,0 -.4,-.7/.4,-.7/0,0 .6 E "pivot";r 0,.05,0 3.4,.1,.6 1 r=0,0,8 q=.4;b 1.35,.5,0 .5 R;b -1.35,.2,0 .7,.7,.5 B
pulley: S = b 0,1.5,0 1.6,.12,.5 N;c 0,.85,0 1,.2,1 1 r=90,0,0 metal "wheel";T 0,1.45/0,.85 .04 D;T -.52,-.7/-.52,.85/0,1.36/.52,.85/.52,-.3 .025 C "rope";b -.52,-.95,0 .55 R "load";b .52,-.5,0 .4 B
horseshoe magnet: R = T -.6,-.9/-.6,.3/0,.95/.6,.3/.6,-.9 .24 1;c|x .6,-.95,0 .5 S metal;T -.6,-1.2/-.2,-1.5/.2,-1.5/.6,-1.2 .015 B;T -.6,-1.2/-.35,-1.75/.35,-1.75/.6,-1.2 .015 B "field"
electric circuit, circuit: O = T -1.4,-.8/1.4,-.8 .04 1;T -1.4,.8/1.4,.8 .04 1;T -1.4,-.8/-1.4,.8 .04 1;T 1.4,-.8/1.4,.8 .04 1;c 0,-.8,0 .45,1,.45 K r=0,0,90 "battery";c .58,-.8,0 .25,.2,.25 A r=0,0,90;@light_bulb 0,1.1,0 .5;s -.9,.8,0 .13 Y glow bob:x:1.5:.4;s .9,.8,0 .13 Y glow bob:x:1.5:.4;s 1.4,0,0 .13 Y glow bob:y:1.5:.5 "electrons";s -1.4,0,0 .13 Y glow bob:y:1.5:.5
dodecahedron: O = j 0,0,0 2 1
icosahedron: O = g 0,0,0 2 1
tetrahedron: O = q 0,0,0 2 1
octahedron: O = x 0,0,0 2 1
hemisphere: O = d 0,-.4,0 2,1,2 1;c 0,-.4,0 2,.02,2 1
helix, spiral: O = T {_helix} .08 1
pipe, tube, hollow cylinder: O = L 0,0,0 .9,-1/.9,1/.65,1/.65,-1/.9,-1 1 sharp
frustum: O = c 0,0,0 1.9,1.6,1.9 1 t=.5
gift, present, gift box: R A = b 0,0,0 1.5,1.2,1.5 1;b 0,.65,0 1.65,.25,1.65 1;b 0,.08,0 .25,1.4,1.67 2 plain;b 0,.08,0 1.67,1.4,.25 2 plain;T 0,.8/.5,1.2/.55,.85/0,.8 .07 2;T 0,.8/-.5,1.2/-.55,.85/0,.8 .07 2
money, coin, coins: A = c 0,-.45,0 1.5,.18,1.5 1 metal;c .05,-.24,0 1.5,.18,1.5 1 metal;c -.04,-.03,.03 1.5,.18,1.5 1 metal;c 0,.75,0 1.4,.16,1.4 1 r=90,0,0 metal;h 0,.75,.08 1.15,1.15,1 C w=.03;E 0,.75,.09 {poly(5, .4, 90, .17)} .04 C
treasure chest, treasure: N A = b 0,-.3,0 2,.8,1.2 1;c 0,.1,0 1.2,2,1.2 1 r=0,0,90;b|x .75,-.1,0 .15,1.3,1.24 2;r 0,-.05,.62 .3,.35,.1 2;s -.5,.65,.2 .3 A glow;s .3,.68,.1 .3 A glow
mailbox: U = r 0,.3,0 1.6,.9,.9 1 q=.4;b 0,-.8,0 .15,1.5,.15 N;b .3,.75,.47 .08,.5,.05 R;b .5,.95,.47 .4,.2,.05 R
traffic light: K = r 0,.3,0 .7,1.9,.6 1 q=.2;s 0,.9,.3 .45 R glow;s 0,.3,.3 .45 Y glow;s 0,-.3,.3 .45 G glow;c 0,-1.3,0 .16,1.4,.16 E
stop sign: R = c 0,.7,0 1.6,.12,1.6 1 r=90,22.5,0 n=8;c 0,.7,-.02 1.75,.1,1.75 W r=90,22.5,0 n=8;c 0,-.8,-.1 .12,2.2,.12 E
flag: R = c -.9,0,0 .08,2.8,.08 S;E -.85,.45,0 0,0/.6,.08/1.2,0/1.8,.08/1.8,.98/1.2,.9/.6,.98/0,.9 .04 1 smooth bob:z:3:.05;s -.9,1.45,0 .16 A
teddy bear, teddy: #b9783f = s 0,0,0 1.1,1.2,.9 1 matte;s .15,-.05,0 .9,.85,.7 C matte;s 0,.95,0 .95 1 matte;s|z 0,1.35,.38 .35 1 matte;s .4,.85,0 .45,.35,.42 C matte;s .6,.92,0 .13,.1,.14 K;s|z .42,1.08,.2 .11 K;s|z .15,.2,.6 .4,.75,.4 1 r=40,0,0 matte;s|z .4,-.55,.35 .75,.42,.42 1 matte
toy blocks, blocks: R = b -.6,-.4,0 .8 R;b .4,-.4,0 .8 B;b -.1,.4,0 .8 Y
rocket launch pad: E = @rocket 0,.3,0 1;b 0,-1.1,0 2.4,.2,2 E;b -1,.4,0 .2,3,.2 R
cube, box: O = b 0,0,0 1.8 1
sphere, ball: O = s 0,0,0 2 1
cylinder: O = c 0,0,0 1.4,2,1.4 1
cone: O = k 0,0,0 1.8,2,1.8 1
pyramid: O = y 0,0,0 1.8,1.8,1.8 1
torus: O = o 0,0,0 2.4 1
scenery, landscape, nature scenery: L = @mountain 0,.5,-2 1.3;c 0,-1.05,0 7,.1,5.5 1;@tree -2.1,.05,.6 .75;@pine_tree 2.3,-.15,.2 .7;@pine_tree -2.9,-.25,-.6 .6;@house 1,-1,1.1 .6;@sun -1.9,2.5,-2.2 .45;@cloud 1.6,2.5,-1.6 .5;@cloud -.3,2.9,-2 .4;s 0,-1.02,1.6 1.6,.06,.7 B;@flower -1,-.45,1.9 .35;@flower -.5,-.45,2.1 .35
farm: L = c 0,-.05,0 7,.1,5 1;@barn -1.8,0,-.8 .8;@tractor 1.6,.45,-.6 .7;@cow -.3,.45,1.1 .5;@sheep 1.2,.35,1.2 .45;@chicken -1.6,.25,1.4 .3;@tree 2.8,.95,-1.4 .7;@sun -2.6,3,-1.6 .4
city, city skyline: D = b 0,-.1,0 6,.1,4 1;@skyscraper -1.8,.3,-.6 .8 #60a5fa;@skyscraper 0,.35,-.9 1 #94a3b8;@skyscraper 1.7,.25,-.4 .7 #f59e0b;@apartment -.8,0,.4 .45;@apartment 1,0,.6 .4;@car -1,.1,1.4 .3 R;@taxi .6,.1,1.6 .3;@tree 2.3,.55,1.2 .4;@tree -2.4,.55,1.1 .4
beach: #f4d58d = b 0,-.1,.8 6,.1,2.6 1;b 0,-.12,-1.2 6,.08,2.2 B;@palm_tree -1.9,1.15,.7 .8;@umbrella .8,.75,1 .7;@sailboat 1,.1,-1.3 .5;@crab -.4,.15,1.4 .2;@sun 2.2,2.6,-1.8 .45;@starfish 1.8,0,1.5 .12
forest: L = c 0,-.05,0 6,.1,4.5 #166534;@pine_tree -1.8,1,-.8 .8;@pine_tree -.6,1.2,-1.2 .95;@pine_tree .7,1,-.7 .8;@pine_tree 1.9,1.1,-1 .85;@tree -1.2,.8,.6 .6;@tree 1.3,.8,.6 .6;@mushroom .1,.2,1.3 .22;@deer 0,.55,.4 .5;@bush 2.2,.2,.9 .35
snow globe: Q = s 0,.3,0 1.9 1 a=.35 glass;@pine_tree 0,.1,0 .45;c 0,-.65,0 1.6,.4,1.6 N t=.85;s 0,.5,0 .06 W *9:.6;s 0,.8,0 .06 W *6:.4
""")

for _names, _of, _c in (("plum", "peach", "#6b21a8"), ("lime", "lemon", "G"), ("mango", "pear", "#f59e0b"), ("autumn tree", "tree", "O"), ("cherry blossom,cherry tree", "tree", "P"), ("alligator", "crocodile", "#3f6212"), ("toad,tortoise", "", "#78716c"), ("gorilla", "monkey", "K"), ("wasp", "bee", "O"),
                       ("beetle", "ladybug", "#166534"), ("moth", "butterfly", "#a8a29e"), ("gecko", "lizard", "#a3e635"), ("cello", "violin", "#7c2d12"), ("tsunami", "wave", "#1e3a8a"), ("squid", "octopus", "#fb7185"), ("cobra", "snake", "#a16207"), ("asteroid", "", "H"), ("jewel", "diamond", "R"), ("fly", "mosquito", "K")):
    for _n in _names.split(","):
        THINGS[_n] = (THINGS[_n][0], C.get(_c, _c), *THINGS[_n][2:])
THINGS["asteroid"] = ("j 0,0,0 1.6,1.3,1.4 H matte;s .4,.3,.55 .3,.3,.12 E;s -.3,-.1,.62 .4,.4,.1 E;s .1,-.4,.5 .25,.25,.12 E", C["H"], C["W"], {})
IRREGULAR = {"mice": "mouse", "geese": "goose", "people": "person", "men": "man", "women": "woman", "children": "child", "wolves": "wolf", "leaves": "leaf", "knives": "knife", "teeth": "tooth", "butterflies": "butterfly", "puppies": "puppy", "strawberries": "strawberry", "candies": "candy", "cherries": "cherry",
             "berries": "berry", "ladies": "lady", "calves": "calf"}
TAKEN = {"box", "ball", "landscape", "star", "wave", "drop", "tube", "library", "bow", "dish", "bank", "home", "store", "fly", "present", "spring", "scale", "balance", "watch", "money", "pipe", "bath", "cook", "rock", "guy", "glass", "orange", "bug", "well", "shop", "flag", "window", "mouse", "table", "key", "ruler", "book", "phone", "laptop", "computer", "calculator", "camera", "clock", "radio", "tv", "cell", "chart", "note", "speaker", "microphone", "keyboard instrument", "monitor", "tablet", "sheep dog", "coffee", "tea", "bed", "desk", "chair", "printer", "server", "school", "bridge", "pencil", "pen", "candy", "coin", "blocks", "ring", "lock"}


def noun(word):
    """The catalogue name for this word, plural or not. '' if it isn't there."""
    w = re.sub(r"'s?\b", "", word.lower().replace("-", " ").replace("_", " ")).strip()
    last = w.split()[-1] if w else ""
    for t in (w, IRREGULAR.get(w, ""), w[:-1] if w.endswith("s") else "", w[:-2] if w.endswith("es") else "", " ".join(w.split()[:-1] + [IRREGULAR[last]]) if last in IRREGULAR else ""):
        if t in THINGS:
            return t
    return ""


def make(name, color=None, count=1, moving=False, force=None, depth=0, **settings):
    """('car', red, driving) -> (parts, title)."""
    key = noun(name)
    if not key:
        raise KeyError(name)
    kind, c1, c2, base = THINGS[key]
    k = {**base, **{a: b for a, b in settings.items() if b is not None}}
    if moving and kind in ("car", "bus", "truck", "train"):
        k["go"] = 3
    if callable(kind):                             # drawn by hand in kit.py: the rocket, the helicopter…
        parts = copy.deepcopy(kind())
        if color:
            max((p for p in parts if "size" in p), key=lambda p: p["size"][0] * p["size"][1] * p["size"][2])["color"] = color
    else:
        parts = build(BUILD[kind](**k) if kind in BUILD else kind, color or c1, c2, depth)
    if moving and kind not in ("car", "bus", "truck", "train"):
        fly = kind in ("jet", "bird", "fish") or key in ("butterfly", "bee", "dragonfly", "dragon", "drone", "comet", "balloon", "hot air balloon", "ufo", "spaceship", "satellite")
        m = {"type": "bob", "axis": "y", "speed": .9 if fly else 1.6, "size": .18 if fly else .1}
        parts = [{**p, "motion": p.get("motion") or dict(m)} for p in parts]
    elif moving:
        x0, x1, y0, _ = bounds(parts)
        parts += build(f"b 0,{y0 - .06},0 {(x1 - x0) * 1.7},.05,2.6 #475569;" + "".join(f"b {x0 * 1.4 + i * (x1 - x0) * .32},{y0 - .02},1.05 .5,.02,.1 W plain bob:x:2.5:.45;" for i in range(6)))
    if force:
        parts = [{a: b for a, b in p.items() if a != "label"} for p in parts]
        parts += forces(parts, force if isinstance(force, dict) else default_forces(kind, key))
    if count > 1:
        x0, x1, *_ = bounds(parts)
        n = max(2, min(12, count, MAX // max(1, len(parts))))
        row = math.ceil(math.sqrt(n * 1.6)) if n > 4 else n
        one, parts = parts, []
        for i in range(n):
            parts += move(one, ((i % row) - (min(row, n) - 1) / 2) * (x1 - x0) * 1.15, 0, -(i // row) * (x1 - x0) * 1.0)
        count = n
    title = (f"{count} " if count > 1 else "") + key.title() + ("s" if count > 1 and not key.endswith("s") else "")
    return parts, title


def move(parts, x=0, y=0, z=0, k=1.0):
    """The same parts, bigger or smaller, somewhere else."""
    out, d = copy.deepcopy(parts), (x, y, z)
    for q in out:
        for f in ("at", "from", "to"):
            if f in q:
                q[f] = [round(q[f][i] * k + d[i], 3) for i in range(3)]
        if "path" in q:
            q["path"] = [[round(a[i] * k + d[i], 3) for i in range(3)] for a in q["path"]]
        if "size" in q:
            q["size"] = [round(s * k, 3) for s in q["size"]]
        for f in ("width", "depth", "bevel"):
            if f in q:
                q[f] = round(q[f] * k, 4)
        for f in ("profile", "outline"):
            if f in q:
                q[f] = [[round(a * k, 4), round(b * k, 4)] for a, b in q[f]]
        m = q.get("motion")
        if m and m["type"] == "orbit":
            m["around"] = [round((m.get("around") or [0, 0, 0])[i] * k + d[i], 3) for i in range(3)]
        elif m and m["type"] == "bob":
            m["size"] = round(m.get("size", .3) * k, 3)
    return out


def _corners(p):
    """Points on the outside of a part, turned the way the part is turned."""
    if "path" in p or "from" in p:
        return p.get("path") or [p["from"], p["to"]]
    s = p.get("size", [1, 1, 1])
    if p["shape"] == "lathe":
        pts = [(x * r, h, z * r) for r, h in p["profile"] for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    elif p["shape"] == "extrude":
        pts = [(a, b, z) for a, b in p["outline"] for z in (-p["depth"] / 2, p["depth"] / 2)]
    else:
        if p["shape"] == "torus":
            s = [s[0], s[1], s[2] * .28]
        if p["shape"] == "ring":
            s = [s[0], s[0], .02]
        pts = [(i * s[0] / 2, j * s[1] / 2, k * s[2] / 2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    a, b, c = (math.radians(v) for v in (p.get("rot") or [0, 0, 0]))
    out = []
    for x, y, z in pts:                            # the same order as three.js: x, then y, then z
        x, y = x * math.cos(c) - y * math.sin(c), x * math.sin(c) + y * math.cos(c)
        x, z = x * math.cos(b) + z * math.sin(b), -x * math.sin(b) + z * math.cos(b)
        y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
        out.append((x + p["at"][0], y + p["at"][1], z + p["at"][2]))
    return out


def bounds(parts):
    pts = [q for p in parts for q in _corners(p)]
    return (min(q[0] for q in pts), max(q[0] for q in pts), min(q[1] for q in pts), max(q[1] for q in pts)) if pts else (-1, 1, -1, 1)


def fit(parts, size=2.0):
    """Scaled so its biggest side is `size`, standing on y = 0, centred."""
    x0, x1, y0, y1 = bounds(parts)
    k = size / max(.01, x1 - x0, y1 - y0)
    return move(parts, -(x0 + x1) / 2 * k, -y0 * k, 0, k)


def default_forces(kind, key):
    if kind in ("jet", "bird") or key in ("drone", "helicopter"):
        return {"push": 4, "drag": 3, "lift": 4, "weight": 4}
    if key == "rocket":
        return {"thrust": 6, "weight": 4}
    if kind in ("car", "bus", "truck", "train") or key in ("boat", "bicycle", "bike", "motorcycle", "sailboat", "ship"):
        return {"push": 5, "friction": 2.5, "drag": 1.5, "weight": 4, "normal": 4}
    return {"weight": 4, "normal": 4}


def forces(parts, f):
    """Arrows for the forces on something. The longer the arrow, the bigger the force."""
    x0, x1, y0, y1 = bounds(parts)
    big = max([1.0] + [abs(float(v)) for v in f.values()])
    u = max(x1 - x0, y1 - y0) / 3.2
    L = {n: u * (.5 + 1.3 * abs(float(v)) / big) for n, v in f.items() if float(v)}
    my, mx = (y0 + y1) / 2, (x0 + x1) / 2
    way = {"push": ((x1, my), (1, 0), "G"), "thrust": ((mx, y1), (0, 1), "G"), "friction": ((x0, y0 + .12), (-1, 0), "R"), "drag": ((x0, my + .25 * u), (-1, 0), "O"), "weight": ((mx, y0), (0, -1), "Y"), "normal": ((mx + .3 * u, y1), (0, 1), "B"), "lift": ((mx, y1), (0, 1), "B")}
    return [{"shape": "arrow", "from": [a[0], a[1], .3], "to": [a[0] + d[0] * L[n], a[1] + d[1] * L[n], .3], "color": C[c], "width": .05 * u, "label": {"drag": "air drag", "normal": "normal force"}.get(n, n)} for n, (a, d, c) in way.items() if n in L]


# ================================================================ "draw three red cars" and "a cat on a table", without any AI

COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "couple": 2, "few": 3, "several": 4, "bunch": 5, **{str(i): i for i in range(2, 13)}}
IGNORE = set("""labelled labeled labels label parts a an the me my please of in on for to it is are and with that this some just like really actual real accurate nice cool beautiful cute big small tiny large huge little 3d d model image picture drawing object shape here screen
now can you could i want see render version animated animation style looking looks kind which who one them out using very so detailed detail proper good simple single manually yourself uh um also again new another standing there dimensional dimension
its im look awesome great perfect type sort complete giant massive rotating spinning turning and it's slowly fast scene full whole realistic colorful featherfall hey okay ok ready then need would love super way more lot better maybe right""".split())
MOVES = re.compile(r"\b(?:moving|driving|flying|running|walking|going|swimming|rolling|floating|racing|travell?ing|jumping|dancing|in motion|on the road|in the sky|in the air)\b")
FORCE = re.compile(r"\b(?:(?:with|and|showing|show|its|the|all|of|map out|label|labell?ing|including) )*(?:forces?|free body diagram)(?: (?:acting|act|on it|on|it|that|which|are|labell?ed|shown|arrows?|involved|diagram|working|for|of))*\b")
JOIN = [(r"(?:(?:which is|that is|that's|sitting|standing|lying|sleeping|placed|resting) )*on(?: top of)?", "on"), (r"(?:(?:sitting|standing|parked) )?(?:next to|beside|by|near)", "beside"), (r"(?:(?:sitting|hiding|standing|sleeping) )?(?:under|underneath|below|beneath)", "under"),
        (r"(?:(?:standing|parked) )?in front of", "front"), (r"behind", "behind"), (r"(?:(?:flying|floating|hovering) )?(?:over|above)", "over"), (r"riding(?: on)?|driving", "on"), (r"and|with|plus", "beside")]
NOT_ART = re.compile(r"\b(?:how|why|explain|teach|works?|graph|plot|equation|solve|folder|file|website|screenshot|video|google|search|window|tab|app|document|sheet|table with|email|inside|looks like|shaped)\b")
VERB = re.compile(r"\b(?:draw|sketch|make|create|show(?= me (?:a|an|the|some|two|three|four|five)\b)|(?:can i |let me )?see(?= (?:a|an|the)\b)|give(?= me (?:a|an)\b)|design|invent|build|generate|render|(?:image|picture|drawing|model|animation|sketch)s? of)\b")
ART = re.compile(r"\b(?:draw|sketch|image|picture|drawing|model|animation|animate|render|3d|three d|with (?:all )?the forces)\b")


TEACHES = ("atom", "molecule")
SCIENCE = {"human heart", "heart organ", "brain", "human brain", "lungs", "neuron", "nerve cell", "brain cell", "bacteria", "pendulum", "pulley", "ramp", "inclined plane", "seesaw", "lever", "horseshoe magnet", "electric circuit", "circuit", "microscope", "light bulb", "battery", "robot arm", "wind turbine", "engine", "cell", "eye"}


def quiet(name, text=""):
    """Show the names of the parts right away? For science yes, for a picture of a cat no (they do appear when it's explained)."""
    n = noun(re.sub(r"^\d+ ", "", name))
    return not (n in SCIENCE or n.endswith(TEACHES) or re.search(r"\b(?:label|labels|labell?ed|parts|names?|forces?)\b", text))


def one(text):
    """'three red cars driving' -> (parts, title), or None when any word isn't understood."""
    t = re.sub(r"\b(?:in |as )?(?:3|three)[ -]?(?:d|dimensions?|dimensional)\b", " ", f" {text.lower().strip()} ")       # "in three d" is not three of them
    force = bool(FORCE.search(t))
    t = FORCE.sub(" ", t)
    moving = bool(MOVES.search(t))
    words = re.findall(r"[a-z0-9']+", MOVES.sub(" ", t))
    for size in range(min(4, len(words)), 0, -1):           # the longest name wins: "fire truck" before "truck"
        for i in range(len(words) - size + 1):
            name = " ".join(words[i:i + size])
            if not noun(name):
                continue
            rest = words[:i] + words[i + size:]
            if all(w in IGNORE or w in COLORS or w in COUNT for w in rest):
                n = next((COUNT[w] for w in rest if w in COUNT and not (w == "3" and "d" in rest)), 1)
                return make(name, next((COLORS[w] for w in rest if w in COLORS), None), n, moving, force)
    return None


BIG = {"tree": 3.0, "house": 3.4, "castle": 4.5, "skyscraper": 5, "mountain": 5, "bridge": 5, "table": 2.4, "car": 2.8, "elephant": 2.8, "bed": 2.6, "boat": 3, "ship": 3.6, "island": 4.5, "bus": 3.4, "truck": 3.3, "train": 4, "airplane": 3.2, "whale": 3.4, "giraffe": 3.2, "barn": 3.6, "palm tree": 3, "person": 2.2,
       "chair": 1.8, "sofa": 2.6, "desk": 2.4, "horse": 2.2, "sun": 1.6}
TOP = {"table": .97, "desk": .78, "chair": .5, "stool": .97, "bed": .5, "sofa": .42, "couch": .42, "horse": .72, "skateboard": .9, "bicycle": .62, "motorcycle": .7, "boat": .6}


def _blades(x, n, r, w, color, turn=30, label="", speed=3):
    """A ring of blades around the x axis: fans, compressors, turbines."""
    out = f'c {x},0,0 {r * .72:.2f},{w * .8:.2f},{r * .72:.2f} D r=0,0,90 spin:x:{speed};'
    for i in range(n):
        out += f'E {x},0,0 {-w / 2:.3f},{r * .3:.2f}/{w / 2:.3f},{r * .3:.2f}/{w * .62:.3f},{r:.2f}/{-w * .4:.3f},{r:.2f} .03 {color} r={i * 360 / n:.0f},{turn},0 metal spin:x:{speed}' + (f' "{label}"' if label and not i else "") + ";"
    return out


def jet_engine():
    """A turbofan cut open: fan, compressor, burning fuel, turbine, exhaust. Front = right."""
    out = _blades(1.0, 16, .9, .2, "S", 38, "fan")
    out += 'k 1.28,0,0 .5,.55,.5 W r=0,0,-90 spin:x:3;c -.05,0,0 .13,2.5,.13 E r=0,0,90 metal spin:x:3 "shaft";'
    for i, (x, r) in enumerate(((.58, .56), (.38, .51), (.18, .46), (0, .41))):
        out += _blades(x, 10, r, .11, "B", -30, "" if i else "compressor", 5)
    out += 'o -.36,0,0 1.15,1.15,1.15 O r=0,90,0 glow "combustion chamber";o -.36,0,0 .8,.8,.8 Y r=0,90,0 glow pulse:x:4:.05;'
    out += _blades(-.78, 12, .5, .11, "A", 34, "turbine", 5) + _blades(-1.0, 12, .55, .11, "A", 34, "", 5)
    out += 'L -1.45,0,0 .42,-.42/.5,0/.58,.4 E r=0,0,-90 a=.55 metal "exhaust";k -2.05,0,0 .72,1.1,.72 O r=0,0,90 a=.45 glow pulse:x:6:.08;'
    return out + 'L -.05,0,0 .72,-1.15/.92,-.4/1.02,.55/1.0,1.1/.93,1.22 S r=0,0,-90 a=.2 "outer casing"'


ADD_ONS = [  # "a car with solar wings": something added to any object, sized to fit it
    (re.compile(r" ?\b(?:with|that has|which has|and|plus) (?:a pair of |a |two |some |big |huge |large )*(solar |metal |gold(?:en)? |silver |white |black |red |blue )?wings\b"), "wings"),
    (re.compile(r" ?\b(?:with|that has|which has|and|plus) (?:a |two |some |big )*solar panels?(?: on (?:top|the roof|it|top of it))?\b"), "panel"),
    (re.compile(r" ?\b(?:with|that has|which has|and|plus) (?:a |two |some |big )*(?:propellers?|rotors?)(?: on (?:top|it))?\b"), "rotor"),
]


def add_on(parts, kind, look=""):
    """Wings, solar panels or a rotor that fit this object."""
    x0, x1, y0, y1 = bounds(parts)
    z = max([.2] + [abs(q[2]) for p in parts for q in _corners(p)])
    w, h, x, look = x1 - x0, y1 - y0, (x0 + x1) / 2, look.strip()
    c = {"metal": "S", "gold": "A", "golden": "A", "silver": "S", "black": "K", "red": "R", "blue": "U"}.get(look, "W")
    if kind == "wings" and look == "solar":
        long, deep, y = max(w * .62, 1.1), w * .36, y0 + h * .55
        out = f"b|z {x},{y},{z + long / 2 - .05} {deep:.2f},.05,{long:.2f} #1e3a8a metal \"solar wing\";b|z {x},{y - .04},{z + long / 2 - .05} {deep + .08:.2f},.04,{long + .08:.2f} S;"
        for i in range(1, 6):
            out += f"b|z {x},{y + .03},{z + long * i / 6 - .05:.3f} {deep:.2f},.012,.02 #93c5fd;"
        return parts + build(out + f"b|z {x},{y + .03},{z + long / 2 - .05} .02,.012,{long:.2f} #93c5fd")
    if kind == "wings":
        long, y = max(w * .65, 1.1), y0 + h * .55
        return parts + build(f'E|z {x},{y},{z} {w * .2:.2f},0/{-w * .1:.2f},{long:.2f}/{-w * .24:.2f},{long:.2f}/{-w * .2:.2f},0 .06 {c} r=90,0,0 "wing"')
    if kind == "panel":
        return parts + build(f'b {x},{y1 + .12},0 {w * .5:.2f},.05,{z * 1.5:.2f} #1e3a8a r=0,0,12 metal "solar panel";c {x},{y1 + .03},0 .08,.2,.08 S')
    return parts + build(f'c {x},{y1 + .15},0 .08,.35,.08 S metal;b {x},{y1 + .33},0 {w * .95:.2f},.03,.14 D spin:y:9 "rotor";b {x},{y1 + .33},0 .14,.03,{w * .95:.2f} D spin:y:9;s {x},{y1 + .35},0 .16 S')


def _more():
    THINGS["jet engine"] = THINGS["turbofan"] = THINGS["turbine engine"] = THINGS["airplane engine"] = THINGS["plane engine"] = THINGS["aircraft engine"] = (jet_engine(), C["S"], C["W"], {})
    fly = '@car 0,.35,0;E|z -.1,.62,.62 .45,0/.05,1.25/-.4,1.25/-.45,0 .06 W r=90,0,0 "wing";c|z -.32,.62,1.85 .34,.5,.34 D r=0,0,90 metal "thruster";k|z -.72,.62,1.85 .26,.5,.26 B r=0,0,90 a=.6 glow pulse:x:7:.12;E|z -1.15,.95,.35 0,0/-.35,.5/-.6,.5/-.45,0 .05 R "tail fin"'
    THINGS["flying car"] = THINGS["hover car"] = (fly, C["R"], C["W"], {})
    THINGS["electric motor"] = THINGS["motor"] = ('L 0,0,0 .8,-1/.86,-.95/.86,.95/.8,1 U r=0,0,-90 a=.28 "case";c 0,0,0 .14,3,.14 S r=0,0,90 metal spin:x:4 "shaft";c 0,0,0 .75,1.3,.75 E r=0,0,90 spin:x:4 "rotor";'
                                                  + "".join(f"r 0,0,0 1.2,.16,.2 #b45309 r={a},0,0 metal spin:x:4{' ' + chr(34) + 'copper coil' + chr(34) if not a else ''};" for a in ()) + "".join(f'r 0,{.42 * math.cos(math.radians(a)):.2f},{.42 * math.sin(math.radians(a)):.2f} 1.2,.14,.2 #b45309 r={a},0,0 metal{" " + chr(34) + "copper coil" + chr(34) if not a else ""};' for a in range(0, 360, 45))
                                                  + 'r 0,.72,0 1.4,.14,.7 R "magnet";r 0,-.72,0 1.4,.14,.7 B "magnet"', C["U"], C["S"], {})
    THINGS["piston"] = ('c 0,.5,0 .9,.6,.9 S metal bob:y:3:.35 "piston";h 0,.62,0 .92 D r=90,0,0 w=.04 bob:y:3:.35;h 0,.5,0 .92 D r=90,0,0 w=.04 bob:y:3:.35;r 0,-.35,0 .2,1.3,.16 E bob:y:3:.35 "connecting rod";c 0,-1.05,0 .5,.3,.5 D r=90,0,0 spin:z:3 "crankshaft";L 0,.75,0 .52,-.9/.52,.9 B a=.22 "cylinder"', C["S"], C["W"], {})


_more()


def request(text):
    """'draw a cat on a table next to a red lamp' -> {"title", "parts"}, or None: then the AI draws it."""
    t = " ".join(re.sub(r"[^\w' ]+", " ", str(text).lower()).split())
    hits = [m for m in VERB.finditer(t)]
    if not hits or NOT_ART.search(t) or len(t.split()) > 30:
        return None
    art = ART.search(t)
    t = re.sub(r"\b(.+?) (?:that has|which has|has|having|with) (an? .+?) (?:attached |mounted |strapped |sitting |standing |fixed )?on (?:the )?top(?: of (?:it|the \w+|that))?$", lambda m: f"{hits[-1][0]} {m[2]} on {VERB.split(m[1])[-1]}", t) if " on " in t and re.search(r"\bon (?:the )?top\b", t) else t
    hits = [m for m in VERB.finditer(t)] or hits
    for rx, kind in ADD_ONS:                       # "a car with solar wings"
        m = rx.search(t)
        if m and (base := request(rx.sub("", t, count=1))):
            look = (m[1] or "") if m.re.groups else ""
            return {"title": f"{base['title']} with {look}{ {'panel': 'solar panel'}.get(kind, kind)}", "parts": add_on(base["parts"], kind, look)[:MAX]}
    said = t[hits[-1 if len(hits) > 1 and hits[-1].end() < len(t) else 0].end():]
    said = re.sub(r"^(?: ?(?:me|us|a|an|the|image|picture|drawing|model|animation|3d|of|to|you|draw|make|create|generate|see|sketch|render|show|build)\b)+ ?", "", said)
    if not said:
        return None
    if not art and any(noun(w) in TAKEN for w in said.split()):
        return None                               # "make a table" is probably not a drawing: only when you say draw, picture, 3D…
    got = one(said)
    if got:
        return {"title": got[1], "parts": got[0]}
    pat, bits, joins, at = "|".join(f"(?P<j{i}>{a})" for i, (a, _) in enumerate(JOIN)), [], [], 0
    for j in re.finditer(rf"\s(?:{pat})\s", said):
        if j.start() >= at:
            bits.append(said[at:j.start()])
            joins.append(next(JOIN[i][1] for i in range(len(JOIN)) if j[f"j{i}"]))
            at = j.end()
    bits.append(said[at:])
    if not 2 <= len(bits) <= 4:
        return None
    got = [one(b) for b in bits]
    if not all(got):
        return None
    for parts, title in got:                      # a scene: the name of each thing, not of every part
        for p in parts:
            p.pop("label", None)
        parts[0]["label"] = title.lower()
    return {"title": " + ".join(g[1] for g in got), "parts": scene(got, joins)}



def scene(got, joins):
    """Puts things together the way you said it: on, under, next to, behind, over."""
    key = [noun(re.sub(r"^\d+ ", "", g[1])) for g in got]
    small = ("s 0", "L 0")
    size = [BIG.get(k) or (1.0 if str(THINGS[k][0]).startswith(small) or k in ("cup", "mug", "book", "laptop", "phone", "ball", "banana", "hammer", "burger", "pizza", "cake", "mouse", "bee", "ant", "butterfly") else 1.7) for k in key]
    placed = fit(got[0][0], size[0])
    prev, pk = placed, key[0]
    for g, k, s, how in zip(got[1:], key[1:], size[1:], joins):
        new = fit(g[0], s)
        a0, a1, b0, b1 = bounds(prev)
        n0, _, _, n1 = bounds(new)
        if how == "on":                           # the first one stands on the new one
            placed = move(placed, 0, n1 * TOP.get(k, 1.0) - b0 - (.04 if k in TOP else .1), 0)
        elif how == "under":
            k2 = max(1.0, (b1 + .3) / max(.1, n1)) if k in ("table", "desk", "tree", "bridge", "umbrella", "palm tree") else 1
            new = move(new, 0, 0 if k2 > 1 or k in ("table", "desk", "tree", "bridge", "umbrella", "palm tree") else b1 + .1, 0, k2)
        elif how == "over":
            placed = move(placed, 0, n1 + .5 - b0, 0)
        elif how in ("front", "behind"):
            new = move(new, .3, 0, -1.8 if how == "front" else 1.8)
        else:
            new = move(new, a1 - n0 + .35, 0, 0)
        placed, prev, pk = placed + new, new, k
    return placed[:MAX]


def catalogue():
    """One name per object, for the AI's list."""
    seen, out = set(), []
    for n, v in THINGS.items():
        k = (str(v[0])[:200], str(v[3]))
        if k not in seen and not n.endswith((" atom", " molecule")):
            seen.add(k)
            out.append(n)
    return out
