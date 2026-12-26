"""Ready-made lessons, 3D models, graphs and worked equations: instant, exact, no AI, $0.

find(text) -> {"title", "steps": [{"say", "svg" | "model"}]} or None (then the AI draws it).
Lessons the AI makes are saved in lessons_cache.json, so asking again is free too.
"""
import ast
import json
import math
import re
from fractions import Fraction
from pathlib import Path

W, O, B, G, Y, P, R = "#ffffff", "#ff6a2b", "#38bdf8", "#4ade80", "#facc15", "#c084fc", "#ff5a5f"
CSS = ("<style>.d{fill:none;stroke-width:5;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:2600;stroke-dashoffset:2600;"
       "animation:w 1.3s ease-out forwards}.s{fill:none;stroke-width:5;stroke-linecap:round;stroke-linejoin:round}"
       ".t{font-family:'Segoe UI',sans-serif;font-weight:600;font-size:28px}.f{opacity:0;animation:f .6s ease forwards}"
       "@keyframes w{to{stroke-dashoffset:0}}@keyframes f{to{opacity:1}}</style>")


def svg(*body, view="0 0 800 500"):
    return f"<svg viewBox='{view}' xmlns='http://www.w3.org/2000/svg'>{CSS}{''.join(body)}</svg>"


def ln(d, c=W, new=True, delay=0.0, extra=""):
    return f"<path class='{'d' if new else 's'}' d='{d}' stroke='{c}' style='animation-delay:{delay}s' {extra}/>"


def tx(x, y, s, c=W, new=True, delay=0.0, size=28, anchor="middle"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    return (f"<text class='t{' f' if new else ''}' x='{x}' y='{y}' fill='{c}' text-anchor='{anchor}' "
            f"style='animation-delay:{delay}s;font-size:{size}px'>{s}</text>")


def area(d, c, new=True, delay=0.0):
    return f"<g{' class=\"f\"' if new else ''} style='animation-delay:{delay}s'><path d='{d}' fill='{c}' fill-opacity='.3'/></g>"


def st(say, *body, **model):
    return {"say": say, "model": model} if model else {"say": say, "svg": svg(*body)}


def part(shape, at=(0, 0, 0), size=(1, 1, 1), color=O, rot=None, label=None, opacity=None, motion=None):
    p = {"shape": shape, "at": [round(v, 3) for v in at], "size": list(size), "color": color}
    for k, v in (("rot", rot), ("label", label), ("opacity", opacity), ("motion", motion)):
        if v is not None:
            p[k] = list(v) if k == "rot" else v
    return p


def arrow(a, b, c, label=None, w=0.06):
    p = {"shape": "arrow", "from": list(a), "to": list(b), "color": c, "width": w}
    if label:
        p["label"] = label
    return p


def lesson(title, *steps):
    return {"title": title, "steps": list(steps)}


# ---------------------------------------------------------------- maths

def pythagoras():
    tri = "M330 330 L450 330 L330 240 Z"
    a2, b2, c2 = "M330 330 H450 V450 H330 Z", "M330 330 V240 H240 V330 Z", "M330 240 L450 330 L540 210 L420 120 Z"
    out = lesson("Pythagorean theorem",
        st("A right triangle has one square corner. The long side across from it is c.",
           ln(tri), ln("M330 312 H348 V330", O, delay=.9), tx(390, 362, "a = 4", B, delay=.7), tx(292, 292, "b = 3", G, delay=.9),
           tx(425, 272, "c", Y, delay=1.1)),
        st("Build a square on each short side: sixteen little squares, and nine.",
           ln(tri, new=False), area(a2, B), ln(a2, B), area(b2, G, delay=.5), ln(b2, G, delay=.5),
           tx(390, 400, "16", B, delay=.8), tx(285, 295, "9", G, delay=1.1)),
        st("Together they exactly fill the square on the long side: twenty five. So c is five.",
           ln(tri, new=False), area(a2, B, False), area(b2, G, False), ln(a2, B, False), ln(b2, G, False), area(c2, Y), ln(c2, Y),
           tx(390, 400, "16", B, False), tx(285, 295, "9", G, False), tx(436, 235, "25", Y, delay=.9),
           tx(390, 80, "a² + b² = c²", W, delay=1.3, size=38)))
    for s in out["steps"]:
        s["svg"] = s["svg"].replace("0 0 800 500", "110 35 560 430")
    return out


def sine():
    wave = "M" + " L".join(f"{330 + i * 4} {250 - 100 * math.sin(i / 100 * 2 * math.pi):.1f}" for i in range(101))
    spin = "<animateTransform attributeName='transform' type='rotate' from='0 180 250' to='-360 180 250' dur='5s' repeatCount='indefinite'/>"
    dot = f"<circle r='9' fill='{Y}'><animateMotion dur='5s' repeatCount='indefinite' path='{wave}'/></circle>"
    return lesson("Sine from a circle",
        st("Picture a dot walking around a circle with radius one.",
           ln("M280 250 A100 100 0 1 0 80 250 A100 100 0 1 0 280 250"), f"<g>{spin}<path class='s' d='M180 250 H280' stroke='{O}'/><circle cx='280' cy='250' r='9' fill='{Y}'/></g>"),
        st("Its height, drawn over time, is the sine wave. Cosine is the same for left and right.",
           ln("M280 250 A100 100 0 1 0 80 250 A100 100 0 1 0 280 250", new=False), f"<g>{spin}<path class='s' d='M180 250 H280' stroke='{O}'/><circle cx='280' cy='250' r='9' fill='{Y}'/></g>",
           ln("M320 250 H750", "#94a3b8"), ln(wave, B, delay=.4), dot, tx(535, 110, "height = sin(angle)", B, delay=.8)))


def angles():
    return lesson("Angles in a triangle",
        st("Any triangle has three corners.", ln("M180 380 H620 L340 130 Z"), tx(222, 368, "A", O, delay=.8), tx(560, 368, "B", B, delay=1), tx(345, 185, "C", G, delay=1.2)),
        st("Draw a line through the top, parallel to the bottom. The same angles A and B appear up there.",
           ln("M180 380 H620 L340 130 Z", new=False), ln("M140 130 H660", Y), tx(222, 368, "A", O, False), tx(560, 368, "B", B, False), tx(345, 185, "C", G, False),
           tx(285, 162, "A", O, delay=1), tx(408, 160, "B", B, delay=1.3)),
        st("A, C and B now make one straight line. So they always add up to 180 degrees.",
           ln("M180 380 H620 L340 130 Z", new=False), ln("M140 130 H660", Y, False), tx(285, 162, "A", O, False), tx(345, 185, "C", G, False), tx(408, 160, "B", B, False),
           tx(400, 70, "A + B + C = 180°", W, delay=.4, size=42)))


def derivative():
    f = lambda x: 390 - 0.0016 * (x - 170) ** 2
    curve = "M" + " L".join(f"{x} {f(x):.1f}" for x in range(170, 621, 10))
    def tan(x, half=110):
        m = -0.0032 * (x - 170)
        return f"M{x - half} {f(x) - m * half:.1f} L{x + half} {f(x) + m * half:.1f}"
    xs = [230, 350, 470, 560, 470, 350, 230]
    mv = f"<animate attributeName='d' dur='7s' repeatCount='indefinite' values='{';'.join(tan(x) for x in xs)}'/>"
    dot = "".join(f"<animate attributeName='{k}' dur='7s' repeatCount='indefinite' values='{';'.join(v)}'/>"
                  for k, v in (("cx", [str(x) for x in xs]), ("cy", [f"{f(x):.1f}" for x in xs])))
    axes = "M130 420 H680 M150 440 V60"
    return lesson("The derivative",
        st("Here's a curve. How steep is it? That changes from place to place.", ln(axes, "#94a3b8"), ln(curve, B, delay=.4)),
        st("Touch it with a straight line at one point. The steepness of that line is the derivative there.",
           ln(axes, "#94a3b8", False), ln(curve, B, False), f"<path class='s' stroke='{O}' d='{tan(230)}'>{mv}</path><circle r='9' fill='{Y}' cx='230' cy='{f(230):.0f}'>{dot}</circle>",
           tx(330, 100, "slope = derivative", O, delay=.5)),
        st("For x squared, the slope at any x is two x. Flat at zero, steeper as you go.",
           ln(axes, "#94a3b8", False), ln(curve, B, False), f"<path class='s' stroke='{O}' d='{tan(230)}'>{mv}</path>",
           tx(330, 100, "y = x²", B, size=38), tx(330, 155, "y′ = 2x", O, delay=.6, size=38)))


def integral():
    f = lambda x: 390 - 0.0011 * (x - 170) ** 2
    curve = "M" + " L".join(f"{x} {f(x):.1f}" for x in range(170, 631, 10))
    def bars(n, c, delay):
        w = 420 / n
        return "".join(area(f"M{170 + i * w:.1f} 400 V{f(170 + (i + .5) * w):.1f} h{w:.1f} V400 Z", c, True, delay + i * .8 / n) +
                       f"<path class='s f' style='stroke-width:2;animation-delay:{delay + i * .8 / n:.2f}s' d='M{170 + i * w:.1f} 400 V{f(170 + (i + .5) * w):.1f} h{w:.1f} V400' stroke='{c}'/>" for i in range(n))
    axes = ln("M140 400 H680 M155 420 V70", "#94a3b8", False)
    return lesson("The integral",
        st("How much area is under this curve?", axes, ln(curve, B)),
        st("Fill it with bars. The area of a bar is easy: width times height.", axes, ln(curve, B, False), bars(6, O, .1)),
        st("Thinner bars fit better. Infinitely thin bars give the exact area: that's the integral.", axes, ln(curve, B, False), bars(30, G, .1), tx(330, 110, "∫ f(x) dx = area", G, delay=1, size=36)))


def slope():
    ax = ln("M120 420 H700 M140 440 V60", "#94a3b8", False)
    return lesson("Slope of a line",
        st("Slope tells you how steep a line is.", ax, ln("M160 390 L660 140", B)),
        st("Pick two points. Go across: that's the run. Go up: that's the rise.", ax, ln("M160 390 L660 140", B, False), ln("M260 340 H500", O), ln("M500 340 V220", G, delay=.7), tx(380, 375, "run = 4", O, delay=.8), tx(570, 290, "rise = 2", G, delay=1.2)),
        st("Slope is rise divided by run. Here, two over four: one half.", ax, ln("M160 390 L660 140", B, False), ln("M260 340 H500 V220", O, False), tx(372, 100, "slope = rise ÷ run = ½", Y, size=36)))


def fraction_lesson():
    def bar(y, n, k, c, d=0):
        w = 480 / n
        return "".join((area(f"M{160 + i * w} {y} h{w} v70 h-{w} Z", c, True, d + i * .12) if i < k else "") + ln(f"M{160 + i * w} {y} h{w} v70 h-{w} Z", c, True, d) for i in range(n))
    return lesson("Fractions",
        st("Cut a bar into two equal parts and take one. That's one half.", bar(120, 2, 1, B), tx(400, 100, "1/2", B, delay=.6, size=36)),
        st("Cut the same bar into four and take two. It's the same amount: two quarters equal one half.", bar(120, 2, 1, B), bar(290, 4, 2, O, .4), tx(400, 100, "1/2", B, False, size=36), tx(400, 270, "2/4", O, delay=.8, size=36)),
        st("To add fractions, cut them into same-size pieces first. Half plus a quarter is three quarters.", bar(200, 4, 3, G), tx(400, 150, "1/2 + 1/4 = 2/4 + 1/4 = 3/4", W, size=38)))


def eigen():
    grid = "".join(f"<path d='M{100 + i * 60} 70 V430{f" M100 {70 + i * 60} H700" if i < 7 else ""}' class='s' style='stroke-width:1' stroke='#64748b'/>" for i in range(11))
    def v(x, y, c, new=True, d=0):
        X, Y_ = 400 + x * 60, 250 - y * 60
        a = math.atan2(Y_ - 250, X - 400)
        h = " ".join(f"M{X:.0f} {Y_:.0f} L{X - 20 * math.cos(a + s):.0f} {Y_ - 20 * math.sin(a + s):.0f}" for s in (.45, -.45))
        return ln(f"M400 250 L{X:.0f} {Y_:.0f} {h}", c, new, d)
    return lesson("Eigenvectors and eigenvalues",
        st("A matrix moves arrows. This one turns the arrow one, zero into two, one.", grid, v(1, 0, "#94a3b8"), v(2, 1, O, d=.8), tx(610, 100, "[2 1; 1 2]", W, size=32)),
        st("But the arrow one, one becomes three, three. Same direction, just three times longer.", grid, v(3, 3, O, d=.6), v(1, 1, Y), tx(560, 190, "× 3", O, delay=1, size=40)),
        st("An arrow that keeps its direction is an eigenvector. How much it stretches is its eigenvalue.", grid, v(3, 3, O, False), v(1, 1, Y, False), tx(570, 390, "A v = λ v", W, size=44), tx(570, 435, "λ = 3", O, delay=.6, size=34)))


def projectile():
    path = "M120 400 Q400 -60 680 400"
    ball = f"<circle r='12' fill='{Y}'><animateMotion dur='2.6s' repeatCount='indefinite' path='{path}'/></circle>"
    return lesson("Projectile motion",
        st("Throw a ball. It flies in a curve called a parabola.", ln("M80 412 H720", "#94a3b8"), ln(path, B), ball),
        st("Sideways, its speed never changes. Up and down, gravity pulls it at 9.8 metres per second, every second.",
           ln("M80 412 H720", "#94a3b8", False), ln(path, B, False), ball, ln("M120 400 L220 400 M205 388 L220 400 L205 412", G), ln("M400 170 V250 M388 235 L400 250 L412 235", R, delay=.5), tx(270, 385, "steady", G, delay=.6, size=24), tx(470, 225, "gravity", R, delay=.9, size=24)),
        st("With no air, 45 degrees throws it the farthest.", ln("M80 412 H720", "#94a3b8", False), ln("M120 400 Q400 -60 680 400", Y), ln("M120 400 Q255 -240 390 400", "#94a3b8", delay=.3), ln("M120 400 Q370 245 620 400", "#94a3b8", delay=.5), tx(560, 170, "45°", Y, delay=.9, size=36)))


def neural():
    L = [(170, [140, 250, 360]), (400, [90, 197, 303, 410]), (630, [190, 310])]
    wires = "".join(f"<path class='s' style='stroke-width:1.5' stroke='#94a3b8' d='M{L[i][0]} {a} L{L[i + 1][0]} {b}'/>" for i in (0, 1) for a in L[i][1] for b in L[i + 1][1])
    nodes = "".join(f"<circle cx='{x}' cy='{y}' r='24' fill='{c}'/>" for (x, ys), c in zip(L, (B, O, G)) for y in ys)
    sig = "".join(f"<circle r='6' fill='{Y}'><animateMotion dur='1.8s' begin='{k * .3:.1f}s' repeatCount='indefinite' path='M170 {a} L400 {L[1][1][(k + 1) % 4]} L630 {L[2][1][k % 2]}'/></circle>" for k, a in enumerate(L[0][1]))
    return lesson("Neural network",
        st("A neural network is layers of small calculators, wired together.", wires, nodes, tx(170, 470, "input", B, size=24), tx(400, 470, "hidden", O, size=24), tx(630, 470, "answer", G, size=24)),
        st("Numbers flow through. Every wire multiplies by a weight, and every circle adds up what arrives.", wires, nodes, sig),
        st("Learning means nudging those weights, again and again, until the answers come out right.", wires, nodes, sig, tx(400, 45, "wrong? → adjust weights → repeat", Y, size=28)))


# ---------------------------------------------------------------- 3D

def solar():
    data = [("Mercury", 1.5, .16, "#a8a29e", 2.0), ("Venus", 2.0, .26, "#eab676", 1.5), ("Earth", 2.7, .28, "#3b82f6", 1.2), ("Mars", 3.3, .2, "#e2583e", 1.0),
            ("Jupiter", 4.4, .72, "#d6a573", .55), ("Saturn", 5.7, .6, "#e8d49a", .4), ("Uranus", 6.8, .42, "#9be3e8", .28), ("Neptune", 7.7, .4, "#4169e1", .22)]
    ps = [part("sphere", size=(1.7,) * 3, color="#ffb627", label="Sun", motion={"type": "spin", "speed": .3})]
    for i, (n, r, s, c, v) in enumerate(data):
        a = i * 2.2
        ps.append(part("ring", size=(2 * r, 2 * r, 1), color="#475569", rot=(90, 0, 0)))
        ps.append(part("sphere", (r * math.cos(a), 0, r * math.sin(a)), (s,) * 3, c, label=n, motion={"type": "orbit", "speed": v}))
    return lesson("Solar system", st("Eight planets circle the Sun. The closer they are, the faster they go. Sizes aren't to scale.", parts=ps, spin=False))


def atom():
    ps = []
    for i in range(12):
        t, p = math.acos(1 - 2 * (i + .5) / 12), math.pi * (1 + 5 ** .5) * i
        ps.append(part("sphere", (.42 * math.sin(t) * math.cos(p), .42 * math.cos(t), .42 * math.sin(t) * math.sin(p)), (.44,) * 3, R if i % 2 else "#cbd5e1", label={1: "proton", 4: "neutron"}.get(i)))
    for n, r, v in ((2, 1.5, 1.8), (4, 2.6, 1.1)):
        ps.append(part("ring", size=(2 * r, 2 * r, 1), color="#94a3b8", rot=(90, 0, 0)))
        ps += [part("sphere", (r * math.cos(6.283 * i / n), 0, r * math.sin(6.283 * i / n)), (.2,) * 3, B, label="electron" if n == 4 and i == 0 else None, motion={"type": "orbit", "speed": v}) for i in range(n)]
    return lesson("Carbon atom", st("A carbon atom: six protons and six neutrons in the middle, six electrons around them. It's a simplified picture.", parts=ps, spin=False))


def water():
    a = math.radians(104.5 / 2)
    h = [(1.25 * math.sin(a) * s, -1.25 * math.cos(a), 0) for s in (-1, 1)]
    return lesson("Water molecule", st("Water: one oxygen holding two hydrogens, bent at about 104 degrees.",
        parts=[part("sphere", size=(1.3,) * 3, color=R, label="O"), *[part("sphere", p, (.8,) * 3, "#f1f5f9", label="H") for p in h], *[{"shape": "line", "from": [0, 0, 0], "to": list(p), "color": "#cbd5e1", "width": .12} for p in h]]))


def dna():
    ps = []
    for i in range(16):
        a, y = i * .6, (i - 7.5) * .36
        p, q = (math.cos(a), y, math.sin(a)), (-math.cos(a), y, -math.sin(a))
        c1, c2 = ((O, B), (G, Y))[i % 2]
        m = (0, y, 0)
        ps += [part("sphere", p, (.34,) * 3, "#e2e8f0"), part("sphere", q, (.34,) * 3, "#94a3b8"),
               {"shape": "line", "from": list(p), "to": list(m), "color": c1, "width": .07, **({"label": "A–T pair" if i == 6 else "C–G pair"} if i in (6, 9) else {})},
               {"shape": "line", "from": list(m), "to": list(q), "color": c2, "width": .07}]
    return lesson("DNA", st("DNA is a twisted ladder. Each rung is a pair: A goes with T, and C goes with G.", parts=ps))


def cell():
    return lesson("Animal cell", st("An animal cell. The nucleus keeps the DNA, and the mitochondria release energy.",
        parts=[part("sphere", size=(4.4, 3.6, 4.4), color="#7dd3fc", opacity=.2, label="membrane"), part("sphere", (-.3, .1, 0), (1.5,) * 3, P, label="nucleus"), part("sphere", (-.2, .2, .5), (.55,) * 3, "#7c3aed"),
               *[part("capsule", p, (.7, .75, .7), O, rot=r, label="mitochondrion" if i == 0 else None) for i, (p, r) in enumerate((((1.3, .5, .3), (0, 0, 60)), ((.7, -1, .8), (40, 0, 80)), ((-1.3, -.8, -.6), (0, 30, 40)), ((.4, 1.1, -.9), (70, 0, 20))))],
               *[part("box", (1, -.2 + .16 * i, -.8), (.9, .06, .5), Y, label="Golgi" if i == 3 else None) for i in range(4)],
               *[part("sphere", (1.6 * math.cos(i * 1.7), .9 * math.sin(i * 2.3), 1.4 * math.sin(i * 1.7)), (.12,) * 3, G, label="ribosome" if i == 2 else None) for i in range(9)]]))


def plane():
    ps = [part("capsule", size=(1.5, 4.2, 1.5), rot=(0, 0, 90), color="#e8edf5"), part("box", (.2, 0, 0), (1.05, .1, 5.6), O, label="wing"), part("box", (-1.75, .15, 0), (.6, .08, 2), O), part("box", (-1.75, .62, 0), (.6, .95, .08), B, label="tail"),
          part("sphere", (.75, .34, 0), (.95, .5, .5), B, opacity=.75), part("cone", (2.2, 0, 0), (.34, .34, .34), "#64748b", rot=(0, 0, -90)), part("box", (2.12, 0, 0), (.05, 1.8, .16), Y, label="propeller", motion={"type": "spin", "axis": "x", "speed": 4})]
    return lesson("Airplane", st("Here's an airplane. Drag it to look around.", parts=ps),
                  st("Four forces act on it. The wings push air down, which lifts the plane up.", parts=ps + [arrow((.2, .3, 0), (.2, 1.9, 0), G, "lift"), arrow((0, -.3, 0), (0, -1.8, 0), R, "weight"), arrow((2.4, 0, 0), (3.7, 0, 0), Y, "thrust"), arrow((-2.2, 0, 0), (-3.4, 0, 0), P, "drag")]))


def engine():
    c = lambda y: {"type": "bob", "axis": "y", "speed": 1.5, "size": .5}
    ps = [part("cylinder", (0, 1.4, 0), (1.7, 2.6, 1.7), "#94a3b8", opacity=.22, label="cylinder"), part("cylinder", (0, 1.1, 0), (1.55, .55, 1.55), "#e2e8f0", label="piston", motion=c(1)),
          part("box", (0, .1, 0), (.22, 1.7, .22), O, label="rod", motion=c(1)), part("cylinder", (0, -1.4, 0), (1.7, .22, 1.7), B, rot=(90, 0, 0), label="crankshaft", motion={"type": "spin", "axis": "z", "speed": 1.5}),
          part("box", (0, 2.95, 0), (.18, .5, .18), Y, label="spark plug")]
    return lesson("Car engine", st("Fuel burns in the cylinder and pushes the piston down.", parts=ps, spin=False), st("The rod turns that up and down into spinning, which drives the wheels. Intake, compression, power, exhaust, repeat.", parts=ps, spin=False))


def vectors():
    ax = [arrow((-.2, 0, 0), (3.6, 0, 0), "#94a3b8", "x", .025), arrow((0, -.2, 0), (0, 3.2, 0), "#94a3b8", "y", .025), arrow((0, 0, -.2), (0, 0, 2.6), "#94a3b8", "z", .025)]
    a, b, s = (2, .6, .4), (.7, 1.8, 1.1), (2.7, 2.4, 1.5)
    return lesson("Vectors", st("A vector is an arrow: it has a length and a direction. This is v: two right, one up.", parts=ax + [arrow((0, 0, 0), (2, 1, 0), O, "v (2, 1, 0)")]),
        st("To add two vectors, put one at the end of the other.", parts=ax + [arrow((0, 0, 0), a, O, "a"), arrow(a, s, B, "b")]),
        st("The arrow from start to finish is the sum, a plus b.", parts=ax + [arrow((0, 0, 0), a, O, "a"), arrow(a, s, B, "b"), arrow((0, 0, 0), s, G, "a + b", .08)]))


def earth_moon():
    return lesson("Earth and Moon", st("The Moon circles Earth in about 27 days, while Earth spins once a day.",
        parts=[part("sphere", size=(1.8,) * 3, color="#2f80ff", label="Earth", motion={"type": "spin", "speed": 1}), part("sphere", (.3, .3, .72), (.7, .6, .35), "#22a35a"), part("sphere", (2.9, .3, 0), (.5,) * 3, "#cbd5e1", label="Moon", motion={"type": "orbit", "speed": .6})], spin=False))


def simple(name):
    m = {
        "rocket": [part("cylinder", size=(.9, 2.6, .9), color="#e8edf5"), part("cone", (0, 1.8, 0), (.9, 1, .9), R), *[part("box", (.6 * math.cos(a), -1.1, .6 * math.sin(a)), (.5, .8, .08), B, rot=(0, -math.degrees(a), 0)) for a in (0, 2.094, 4.189)], part("cone", (0, -1.75, 0), (.6, 1, .6), O, rot=(180, 0, 0), motion={"type": "pulse", "speed": 6, "size": .25}), part("sphere", (0, .5, .42), (.4, .4, .15), B)],
        "car": [part("box", (0, 0, 0), (3.4, .6, 1.5), R), part("box", (-.2, .55, 0), (1.8, .6, 1.3), "#38bdf8", opacity=.7), *[part("cylinder", (x, -.35, z), (.75, .3, .75), "#1f2937", rot=(90, 0, 0)) for x in (-1.1, 1.1) for z in (-.75, .75)], part("sphere", (1.7, .05, .45), (.15, .22, .3), Y), part("sphere", (1.7, .05, -.45), (.15, .22, .3), Y)],
        "house": [part("box", size=(2.2, 1.5, 2), color="#f1e4c8"), part("pyramid", (0, 1.25, 0), (2.7, 1, 2.5), R), part("box", (0, -.35, 1.01), (.5, .8, .05), "#9a6238"), *[part("box", (x, .15, 1.01), (.45, .45, .05), B) for x in (-.7, .7)], part("box", (.7, 1.5, .3), (.3, .8, .3), "#b45309")],
        "tree": [part("cylinder", (0, -1, 0), (.4, 1.6, .4), "#9a6238"), *[part("cone", (0, y, 0), (s, 1.2, s), c) for y, s, c in ((0, 2.2, "#15803d"), (.7, 1.7, "#16a34a"), (1.35, 1.1, "#22c55e"))]],
        "robot": [part("box", size=(1.3, 1.5, .9), color="#94a3b8"), part("box", (0, 1.2, 0), (.95, .75, .8), "#cbd5e1"), *[part("sphere", (x, 1.28, .42), (.2,) * 3, B) for x in (-.22, .22)], *[part("capsule", (x, .05, 0), (.55, 1.1, .55), O) for x in (-.92, .92)], *[part("capsule", (x, -1.3, 0), (.6, 1, .6), "#64748b") for x in (-.35, .35)], part("sphere", (0, 1.8, 0), (.2,) * 3, R, motion={"type": "pulse", "speed": 3}), part("box", (0, .15, .46), (.6, .4, .05), G)],
        "snowman": [*[part("sphere", (0, y, 0), (s,) * 3, "#f8fafc") for y, s in ((-1, 1.8), (.25, 1.3), (1.25, .9))], part("cone", (0, 1.25, .6), (.15, .5, .15), O, rot=(90, 0, 0)), *[part("sphere", (x, 1.4, .4), (.11,) * 3, "#111827") for x in (-.16, .16)], part("cylinder", (0, 1.7, 0), (1, .08, 1), "#111827"), part("cylinder", (0, 1.98, 0), (.65, .5, .65), "#111827")],
    }[name]
    return lesson(name.title(), st("", parts=m))


TOPICS = [
    (r"pythag\w*(?: theorem)?|a squared plus b squared", pythagoras), (r"sine?(?: wave| function)?|cosine|unit circle|trigonometry", sine),
    (r"(?:angles? (?:in|of) a triangle|triangle angles?|(?:sum of )?angles? .*triangle)", angles), (r"derivatives?|differentiation", derivative),
    (r"integrals?|integration|area under (?:a|the) curve", integral), (r"slopes?|gradient of a line|rise over run", slope), (r"fractions?", fraction_lesson),
    (r"eigen ?(?:values?|vectors?)(?: and eigen ?(?:values?|vectors?))?", eigen), (r"projectile(?: motion)?|parabola of a ball", projectile),
    (r"neural net(?:work)?s?", neural), (r"solar system|planets", solar), (r"(?:carbon )?atoms?|atomic structure", atom), (r"water molecules?|h2o|h 2 o", water),
    (r"dna|double helix", dna), (r"(?:animal )?cells?|cell structure", cell), (r"(?:model )?(?:air|aero)?planes?|how (?:do |does )?(?:a |an )?(?:air)?planes? fly", plane),
    (r"(?:car |combustion |petrol |gas )?engines?|pistons?", engine), (r"vectors?(?: addition)?", vectors), (r"(?:the )?earth(?: and (?:the )?moon)?|moon", earth_moon),
] + [(rf"{n}s?", (lambda n=n: simple(n))) for n in ("rocket", "car", "house", "tree", "robot", "snowman")]
LEAD = re.compile(r"\b(teach|explain|show|draw|sketch|make|create|build|design|invent|give|see|generate|render|visuali[sz]e|animate|learn|understand|lesson|how|what)\b")
FILLER = set("""teach explain show draw sketch make create visualize visualise animate learn understand lesson about how what is are does do did a an the
me my i to of on in it work works working fly flies please just using with 3d three d dimension dimensions dimensional model animation animated diagram
picture image images drawing main really actual screen here by way real simple quick quickly basics basic concept idea and that can move around rotate structure looks look like some full
course theorem function motion you us let's want would wanna for so also again""".split())


def find(text: str):
    """A ready-made lesson, a graph or a worked equation for exactly this request."""
    made = graph(text) or solve(text)
    if made:
        return made
    if not LEAD.search(text):
        return None
    import objects
    drawn = objects.request(text)              # "three red cars", "a cat on a table": made here in a millisecond
    if drawn:
        return lesson(drawn["title"], {"say": "", "model": {"parts": drawn["parts"], "quiet": objects.quiet(drawn["title"], text)}})
    lead = [m for m in re.finditer(r"\b(teach|explain|show|draw|sketch|visuali[sz]e|animate)\b", text)]
    if lead and len(text[:lead[-1].start()].split()) <= 10 and len(text[lead[-1].end():].split()) >= 1:
        text = text[lead[-1].start():]          # "oh that's nice, can you explain how vectors work"
    for pat, fn in TOPICS:
        m = re.search(rf"\b(?:{pat})\b", text)
        if m:
            left = [w for w in re.findall(r"[a-z0-9']+", text[:m.start()] + " " + text[m.end():]) if w not in FILLER]
            if not left:                       # "explain how the solar system formed" is a different question
                made = fn()
                if len(made["steps"]) == 1 and not made["steps"][0].get("say") and re.search(r"\b(?:explain|teach|how|why|works?)\b", text):
                    return None                # they want it explained: a silent picture isn't enough
                return made
    return None


# ---------------------------------------------------------------- graphs and equations: computed, so always right

NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUM.update({w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())})
FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt, "exp": math.exp, "log": math.log, "abs": abs}


def _numbers(t: str) -> str:
    """'three hundred and five' -> '305', 'two thousand' -> '2000'"""
    small = "|".join(NUM)
    def value(m):
        total = cur = 0
        for w in re.findall(r"[a-z]+|\d+", m[0]):
            if w == "hundred":
                cur = (cur or 1) * 100
            elif w in ("thousand", "million"):
                total, cur = total + (cur or 1) * (1000 if w == "thousand" else 10**6), 0
            elif w != "and":
                cur += int(w) if w.isdigit() else NUM[w]
        return str(total + cur)
    return re.sub(rf"\b(?:(?:{small}|\d+)[ -])*(?:hundred|thousand|million)\b(?:(?: and)?[ -](?:{small}|hundred|thousand)\b)*", value, t)


def digits(t: str) -> str:
    """'thirty' -> '30', 'forty five' -> '45', 'one hundred' -> '100'"""
    tens = "|".join(w for w, v in NUM.items() if v >= 20)
    ones = "|".join(w for w, v in NUM.items() if v < 20)
    t = _numbers(t)
    t = re.sub(rf"\b({tens})[ -]({ones})\b", lambda m: str(NUM[m[1]] + NUM[m[2]]), t)
    return re.sub(rf"\b({tens}|{ones})\b", lambda m: str(NUM[m[1]]), t)


def arithmetic(text: str):
    """'three hundred plus five' -> ('300+5', 305), or None if it isn't just a sum."""
    t = re.sub(r"^.*?(?=\b(?:\d|(?:" + "|".join(NUM) + r")\b|a hundred|square root|minus \d))", "", " " + _words_to_ops(text.lower()))
    t = re.sub(r"^\W*(?:(?:add|like|in|do|type|calculate|the|answer|of|is|what's|what|for me)\b\s*)+", " ", t)
    e = spoken_math(t)
    if not re.fullmatch(r"[\d+\-*/.()%]*(?:sqrt\([\d.]+\))?[\d+\-*/.()]*", e) or not re.search(r"\d.*[+\-*/].*\d|sqrt", e):
        return None
    f = compile_expr(e)
    try:
        v = f(0)
        return e, (int(v) if float(v).is_integer() else round(v, 6))
    except Exception:
        return None


def _words_to_ops(t):
    t = re.sub(r"\b(\d+(?:\.\d+)?|\w+) (?:percent|%) of (?=\S)", r"\1 / 100 * ", t)
    t = re.sub(r"\b(?:into|x|by)\b(?= (?:\d|" + "|".join(NUM) + r"))", "times", re.sub(r"\bmultipl(?:y|ied) by\b", "times", re.sub(r"\bdivided by\b", "over", t)))
    return re.sub(r"[?!]|\bequals?\b.*$|\bin (?:the |my )?calculator\b|\bplease\b", "", t).strip()


def spoken_math(t: str) -> str:
    """'x squared plus two x minus three' -> 'x**2+2*x-3'"""
    t = _numbers(" " + t.lower() + " ")
    t = re.sub(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ -](one|two|three|four|five|six|seven|eight|nine)\b", lambda m: str(NUM[m[1]] + NUM[m[2]]), t)
    t = re.sub(r"\b(" + "|".join(NUM) + r")\b", lambda m: str(NUM[m[1]]), t)
    for a, b in ((r"to the power (?:of )?", "**"), (r"to the (\d)(?:th|rd|nd)?(?: power)?", r"**\1"), (r"\bsquared\b|²", "**2"), (r"\bcubed\b|³", "**3"), (r"\bsquare root of\b", "sqrt "), (r"\bsine?(?: of)?\b", "sin "),
                 (r"\bcosine?(?: of)?\b|\bcos(?: of)?\b", "cos "), (r"\btangent(?: of)?\b|\btan(?: of)?\b", "tan "), (r"\babsolute value of\b", "abs "), (r"\bplus\b", "+"), (r"\bminus\b|\bnegative\b", "-"), (r"\btimes\b|\bmultiplied by\b", "*"),
                 (r"\bdivided by\b|\bover\b|÷", "/"), (r"\bequals?(?: to)?\b|\bis\b", "="), (r"\bpoint\b", "."), (r"\^", "**"), (r"\bx\b", "x"), (r"\bpi\b", "pi")):
        t = re.sub(a, b, t)
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"(sin|cos|tan|sqrt|abs|exp|log)(\d*\.?\d*\*?x(?:\*\*\d+)?|\d+\.?\d*|x)", r"\1(\2)", t)
    t = re.sub(r"(\d)(x|sin|cos|tan|sqrt|abs|pi|\()", r"\1*\2", t)
    return re.sub(r"(x|\))(\(|sin|cos|tan|sqrt|abs)", r"\1*\2", t)


def compile_expr(s: str, names=("x",)):
    """A function of x from plain maths only (no names, calls or attributes beyond the list)."""
    try:
        tree = ast.parse(s, mode="eval")
    except (SyntaxError, ValueError):
        return None
    ok = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load, ast.Call, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd)
    for n in ast.walk(tree):
        if not isinstance(n, ok) or (isinstance(n, ast.Name) and n.id not in (*names, "pi", *FUNCS)) or \
                (isinstance(n, ast.Constant) and not (isinstance(n.value, (int, float)) and abs(n.value) < 1e6)) or \
                (isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in FUNCS)) or \
                (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow) and not (isinstance(n.right, ast.Constant) and abs(n.right.value) <= 8)):
            return None
    code = compile(tree, "<maths>", "eval")
    if len(names) > 1:
        return lambda *v: eval(code, {"__builtins__": {}}, {**FUNCS, "pi": math.pi, **dict(zip(names, v))})
    return lambda x: eval(code, {"__builtins__": {}}, {**FUNCS, "pi": math.pi, "x": x})


def pretty(s):
    s = re.sub(r"\*\*(\d)", lambda m: "⁰¹²³⁴⁵⁶⁷⁸"[int(m[1])], s).replace("*", "").replace("-", " − ").replace("+", " + ").replace("=", " = ")
    return re.sub(r"^ − ", "−", re.sub(r" = +− ", " = −", re.sub(r"\( − ", "(−", s)))


def graph(text):
    m = re.search(r"\b(?:graph|plot|draw|sketch|show)\b(?: me)?(?: the)?(?: (?:graph|function|curve|plot|line)(?: of| for)?)? (.+)", text)
    if not m:
        return None
    body = re.sub(r"\b(?:on|in) (?:my |the )?screen\b|\bplease\b|^for me |^and (?=\S)", "", m[1]).strip()
    # what the microphone makes of "x squared"
    body = re.sub(r"\b(?:excavate|ex ?squared?|eggs squared?|x squad|x square|excuse|access squared?)\b", "x squared", body)
    three = re.search(r"\bin (?:3d|three d|3 dimensions|three dimensions?)\b", body)
    if three or re.search(r"\by\b (?:squared|cubed|plus|minus)|(?:plus|minus|times) y\b", body):
        e = re.sub(r"\bin (?:3d|three d|3 dimensions|three dimensions?)\b", "", body).strip()
        e = re.sub(r"^\s*(?:z|f of x y)\s*(?:=|equals?)\s*", "", e)
        e = _rhs(e) if "y" not in re.sub(r"^\s*y (?:=|equals?)", "", e) else spoken_math(e).replace("*y", "*y")
        s = surface(e)
        return s and {**lesson(pretty("z=" + s["expr"]), {"say": "", "model": s["model"]}), "src": {"surface": s["expr"].replace("**", "^")}}
    bits = [b for b in re.split(r"\band\b|,", body) if b.strip()]
    made = len(bits) <= 3 and plot(bits)
    return made and {**lesson(" and ".join(pretty("y=" + _rhs(b)) for b in bits), {"say": "", "svg": made}), "src": {"graph": [_rhs(b).replace("**", "^") for b in bits]}} or None


def surface(expr):
    """Exact 3D surface. A function of x alone is spun around its axis: x -> distance from the middle."""
    e = spoken_math(str(expr).replace("z", "y") if "z" in str(expr) and "y" not in str(expr) else str(expr))
    e = re.sub(r"(\d|\))y", r"\1*y", e)
    if "y" not in e:
        e = re.sub(r"\bx\*\*2\b", "(R2)", e)
        e = re.sub(r"\bx\b", "sqrt(R2)", e).replace("(R2)", "(x**2+y**2)")
    f = compile_expr(e, ("x", "y"))
    if not f:
        return None
    lim, n, rows, flat = (6.283 if re.search(r"sin|cos", e) else 3), 40, [], []
    for i in range(n + 1):
        row = []
        for j in range(n + 1):
            try:
                v = float(f(-lim + 2 * lim * j / n, -lim + 2 * lim * i / n))
                row.append(v if math.isfinite(v) else None)
            except Exception:
                row.append(None)
        rows.append(row)
        flat += [v for v in row if v is not None]
    if len(flat) < n * n / 2:
        return None
    flat.sort()
    lo, hi = flat[int(len(flat) * .02)], flat[int(len(flat) * .98)]
    k, mid = 2.6 / max(hi - lo, 1e-6), (hi + lo) / 2
    k = min(k, 2.2)
    grid = [[round((max(lo, min(hi, v if v is not None else mid)) - mid) * k, 3) for v in r] for r in rows]
    base = round((max(lo, min(hi, 0)) - mid) * k, 3)
    ax = lambda a, b, l: {"shape": "arrow", "from": a, "to": b, "color": "#cbd5e1", "width": .025, "label": l}
    return {"expr": e, "model": {"parts": [{"shape": "surface", "grid": grid, "size": [4, 1, 4], "at": [0, 0, 0], "color": O, "opacity": .92},
            ax([-2.4, base, 0], [2.6, base, 0], "x"), ax([0, base, -2.4], [0, base, 2.6], "y"), ax([0, -1.7, 0], [0, 1.9, 0], "z")]}}


def _rhs(b):
    return spoken_math(re.sub(r"^\s*(?:y|f of x|f x|f\(x\))\s*(?:=|equals?)\s*", "", b.strip()))


def plot(exprs):
    """An exact graph of up to three functions of x, as a drawing that sketches itself."""
    fs = []
    for b in exprs:
        e = _rhs(b)
        f = compile_expr(e) if e and "=" not in e else None
        if not f:
            return None
        fs.append((e, f))
    if not any("x" in e for e, _ in fs):
        return None
    trig = any(re.search(r"sin|cos|tan", e) for e, _ in fs)
    lim, meet = (2 * math.pi if trig else 5), []
    if len(fs) == 2 and not trig:                # where they cross is the point of drawing both: make sure it's in the picture
        gap = lambda x: fs[0][1](x) - fs[1][1](x)
        try:
            xs = [i / 10 for i in range(-200, 201)]
            for a, b in zip(xs, xs[1:]):
                p, q = gap(a), gap(b)
                if p == 0 or p * q < 0:
                    meet.append(a - p * (b - a) / (q - p) if p else a)
        except Exception:
            meet = []
        meet = meet[:4]
        far = max((abs(m) for m in meet), default=0)
        lim = 5 if far <= 4.8 else 10 if far <= 9.5 else 20
    curves, tops = [], []
    for e, f in fs:
        pts = []
        for i in range(401):
            x = -lim + 2 * lim * i / 400
            try:
                y = f(x)
                pts.append((x, y if isinstance(y, (int, float)) and math.isfinite(y) else None))
            except Exception:
                pts.append((x, None))
        ys = sorted(abs(y) for _, y in pts if y is not None)
        if len(ys) < 20:
            return None
        tops.append(max(1.0, min(ys[-1], 3 * ys[int(len(ys) * .8)] + 1)))
        curves.append(pts)
    top = max(tops)
    unit = next(u for u in (.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 1e4, 1e5, 1e9) if top / u <= 5)
    X, Yy = lambda x: 400 + x / lim * 330, lambda y: 250 - y / (unit * 5) * 205
    n = 4 if trig else 5
    grid = "".join(f"<path class='s' style='stroke-width:1' stroke='#64748b' d='M{X(lim * k / n):.0f} 45 V455 M70 {250 - 41 * k} H730'/>" for k in range(-n, n + 1))
    if trig:
        grid += "<path class='s' style='stroke-width:1' stroke='#64748b' d='M70 45 H730 M70 455 H730'/>"
    nums = "".join(tx(X(lim * k / n), 274, (["−2π", "−π", "", "π", "2π"][k // 2 + 2] if trig else f"{k * lim / 5:g}".replace("-", "−")), "#cbd5e1", False, size=17) for k in (range(-4, 5, 2) if trig else range(-5, 6)) if k)
    nums += "".join(tx(388, 256 - 41 * k, f"{unit * k:g}".replace("-", "−"), "#cbd5e1", False, size=17, anchor="end") for k in range(-4, 5, 2) if k)
    out = [grid, ln("M60 250 H740 M400 40 V460", W, False), nums]
    for i, ((e, _), pts) in enumerate(zip(fs, curves)):
        d, pen, c = "", False, (O, B, G)[i]
        for x, y in pts:
            if y is None or abs(y) > unit * 5.4:
                pen = False
                continue
            d += f"{'L' if pen else 'M'}{X(x):.1f} {Yy(y):.1f} "
            pen = True
        out.append(ln(d, c, delay=i * .5))
        if d.count("M") == 1 and len(fs) == 1:
            out.append(f"<circle r='9' fill='{Y}'><animateMotion dur='6s' repeatCount='indefinite' path='{d.strip()}'/></circle>")
        out.append(tx(735 - 215 * i, 32, pretty("y=" + e), c, delay=.6 + i * .5, size=28, anchor="end"))
    for m in meet:
        y = fs[0][1](m)
        if abs(m) <= lim and abs(y) <= unit * 5.2:
            spot = f"({round(m, 2):g}, {round(y, 2):g})".replace("-", "−")
            out.append(f"<circle class='f' style='animation-delay:1.4s' cx='{X(m):.1f}' cy='{Yy(y):.1f}' r='9' fill='{Y}'/>")
            out.append(tx(round(X(m) + (-16 if m > .4 * lim else 16)), round(Yy(y) - 16), spot, Y, delay=1.5, size=26, anchor="end" if m > .4 * lim else "start"))
    return svg(*out)


def _fr(v):
    v = Fraction(v).limit_denominator(1000)
    return str(v).replace("-", "−")


def solve(text):
    """'solve 3x plus 5 equals 20' -> worked steps. Only when a finished solution is wanted (not "help me", "I'm stuck")."""
    if re.search(r"\b(help|stuck|hint|check|guide)\b", text):
        return None
    m = re.search(r"\b(?:solve|find x (?:in|if|when)|what is x (?:if|when))\b(?: for x)?(?: in)?(?: this)?(?: equation)? ?(.+)", text)
    if not m:
        return None
    s = spoken_math(m[1])
    if s.count("=") != 1 or "x" not in s:
        return None
    a, b = s.split("=")
    fa, fb = compile_expr(a), compile_expr(b)
    if not (fa and fb) or re.search(r"sin|cos|tan|sqrt|exp|log|abs|/\(?.*x|pi", s):
        return None
    try:
        g = lambda x: Fraction(str(fa(x))) - Fraction(str(fb(x)))
        c, p1, m1 = g(0), g(1), g(-1)
        q, l = (p1 + m1) / 2 - c, (p1 - m1) / 2
        if any(abs(q * x * x + l * x + c - g(x)) > Fraction(1, 10**6) for x in (2, 3, -4)):
            return None                        # not linear or quadratic: the AI takes it
    except Exception:
        return None
    rows = [(pretty(s), "Here's the equation.")]
    if q == 0:
        if l == 0:
            return None
        m2 = re.fullmatch(r"(-?\d*\.?\d*)\*?x([+-]\d+\.?\d*)?", a)
        if m2 and "x" not in b:
            k = Fraction(m2[2] or 0)
            coef = {"": Fraction(1), "-": Fraction(-1)}.get(m2[1]) or Fraction(m2[1])
            right = Fraction(str(fb(0))) - k
            if k:
                rows.append((f"{'' if coef == 1 else '−' if coef == -1 else _fr(coef)}x = {_fr(right)}", f"{'Subtract' if k > 0 else 'Add'} {_fr(abs(k))} {'from' if k > 0 else 'to'} both sides."))
            if coef != 1:
                rows.append((f"x = {_fr(-c / l)}", f"Divide both sides by {_fr(coef)}."))
        else:
            rows.append((f"{'' if l == 1 else '−' if l == -1 else _fr(l)}x = {_fr(-c)}", "Bring every x to one side and the numbers to the other."))
            if l != 1:
                rows.append((f"x = {_fr(-c / l)}", f"Divide both sides by {_fr(l)}."))
    else:
        D = l * l - 4 * q * c
        std = f"{_fr(q) if abs(q) != 1 else '' if q == 1 else '−'}x²" + (f" {'+' if l > 0 else '−'} {_fr(abs(l)) if abs(l) != 1 else ''}x" if l else "") + (f" {'+' if c > 0 else '−'} {_fr(abs(c))}" if c else "") + " = 0"
        if std != rows[0][0]:
            rows.append((std, "Bring everything to one side."))
        rows.append((f"b² − 4ac = {_fr(D)}", "Work out the discriminant: b squared minus four a c."))
        if D < 0:
            rows.append(("no real solution", "It's negative, so no real number solves this."))
        else:
            r = math.isqrt(D.numerator * D.denominator)
            if r * r == D.numerator * D.denominator:
                r = Fraction(r, D.denominator)
                roots = sorted({(-l - r) / (2 * q), (-l + r) / (2 * q)})
                rows.append(("x = " + "  or  ".join(_fr(v) for v in roots), "The quadratic formula gives the answer." if len(roots) == 1 else "The quadratic formula gives two answers."))
            else:
                e = math.sqrt(D)
                rows.append((f"x ≈ {float((-l - Fraction(e)) / (2 * q)):.3f}  or  {float((-l + Fraction(e)) / (2 * q)):.3f}".replace("-", "−"), "The quadratic formula gives two answers."))
    top = 250 - 35 * (len(rows) - 1)
    return lesson("Solving " + rows[0][0], *[st(rows[i][1], *[tx(400, top + 78 * j, rows[j][0], (Y if j == len(rows) - 1 else W), j == i, size=44) for j in range(i + 1)]) for i in range(len(rows))])


# ---------------------------------------------------------------- lessons the AI made before

CACHE = Path(__file__).with_name("lessons_cache.json")


def _key(text):
    return " ".join(sorted(set(re.findall(r"[a-z0-9']+", text.lower())) - (FILLER - {"3d", "course"}) - {"uh", "um", "could"}))


def cached(text, path=None):
    try:
        return json.loads((path or CACHE).read_text(encoding="utf-8")).get(_key(text))
    except Exception:
        return None


def remember(text, title, steps, path=None):
    path, k = path or CACHE, _key(text)
    if not k or not steps:
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        data.pop(k, None)
        data[k] = {"title": title, "steps": steps}
        while len(data) > 150:
            data.pop(next(iter(data)))
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def forget(text, path=None):
    path = path or CACHE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.pop(_key(text), None):
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
