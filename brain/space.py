"""The space map: where everything is, as a few words instead of a picture.

windows()  every window in stacking order: where it sits, how big, minimized, covered by what
spot()     "@80,5" = 80% from the left, 5% from the top. Added to every button the AI sees
pick()     "the button under the search box", "the second icon from the right", "the X next to chrome"

Costs a few letters per item and no screenshot. Works for the AI's plans and for plain sentences.
"""
import re

import winctl

NTH = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "last": -1, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
KIND = {"button": ("button",), "icon": ("button", "listitem", "item", "link"), "tab": ("tab",), "link": ("link",), "box": ("textbox", "dropdown", "number"), "text box": ("textbox", "document"), "field": ("textbox",),
        "checkbox": ("checkbox",), "menu": ("menuitem", "menu", "dropdown"), "slider": ("slider",), "item": ("listitem", "item", "treeitem"), "file": ("listitem", "item"), "folder": ("listitem", "treeitem"), "result": ("link",), "option": ("radio", "listitem", "menuitem"), "thing": ()}
REL = {"under": "below", "underneath": "below", "beneath": "below", "below": "below", "above": "above", "over": "above", "on top of": "above", "right of": "right", "to the right of": "right", "on the right of": "right",
       "left of": "left", "to the left of": "left", "on the left of": "left", "next to": "near", "beside": "near", "by": "near", "near": "near", "close to": "near", "after": "right", "before": "left"}


def place(l, t, r, b, area):
    """A rectangle in words: 'left half', 'whole screen', 'top right corner'."""
    x, y, w, h = area
    x0, y0, x1, y1 = (l - x) / w, (t - y) / h, (r - x) / w, (b - y) / h
    wide, tall = min(1, x1) - max(0, x0), min(1, y1) - max(0, y0)
    if wide > .9 and tall > .85:
        return "whole screen"
    side = "left" if x1 < .56 else "right" if x0 > .44 else "" if wide > .9 else "middle"
    up = "" if tall > .8 else "top" if y1 < .58 else "bottom" if y0 > .42 else "middle"
    name = " ".join(dict.fromkeys(v for v in (up, side) if v)) or "middle"
    return f"{name}, {round(wide * 100)}% wide {round(tall * 100)}% high"


def _cover(a, b):
    """How much of a is hidden behind b."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    size = (a[2] - a[0]) * (a[3] - a[1])
    return w * h / size if w > 0 and h > 0 and size else 0


def windows(area, hide=lambda t: False, most=9, found=None):
    """One line per window, front to back."""
    rows, seen = [], []
    for h, title in (winctl.list_windows() if found is None else found)[:most + 6]:
        name = "(private window)" if hide(title) else title[:55]
        if winctl.minimized(h):
            rows.append(f"- {name}: minimized")
            continue
        box = winctl.window_rect(h)
        if not box or box[2] - box[0] < 40:
            continue
        by = [n for n, b in seen if _cover(box, b) > .6]
        x, y, w, hh = area
        screen = "" if x - 20 <= (box[0] + box[2]) / 2 <= x + w + 20 and y - 20 <= (box[1] + box[3]) / 2 <= y + hh + 20 else ", on another screen"
        rows.append(f"- {name}: {place(*box, area) if not screen else 'open'}{screen}" + (" (IN FRONT)" if not seen else f" (behind {by[0][:30]})" if by else " (visible)"))
        seen.append((name, box))
    return "\n".join(rows[:most])


def spot(e, area):
    x, y, w, h = area
    cx, cy = e.center
    return f"@{round((cx - x) / w * 100)},{round((cy - y) / h * 100)}"


# ---------- finding by position ----------
def _named(elements, words):
    from fastpath import _norm
    want = set(_norm(words).split()) - {"the", "a", "button", "box", "icon", "my", "field", "bar", "link"} or set(_norm(words).split())
    best = [(len(want & set(_norm(f"{e.name} {e.kind}").split())) / len(want), -len(e.name), e) for e in elements]
    best = [b for b in best if b[0] >= .99] or [b for b in best if b[0] >= .6]
    return max(best, key=lambda b: b[:2])[2] if best else None


def beside(elements, anchor, rel, kinds=()):
    """The closest thing on that side of the anchor, in line with it."""
    ax, ay = anchor.center
    out = []
    for e in elements:
        if e is anchor or kinds and e.kind not in kinds or not kinds and e.kind == "text" or "disabled" in e.state:
            continue
        x, y = e.center
        dx, dy = x - ax, y - ay
        gap_x = max(e.left - anchor.right, anchor.left - e.right, 0)
        gap_y = max(e.top - anchor.bottom, anchor.top - e.bottom, 0)
        ok = {"below": dy > 0 and gap_y >= 0 and e.top >= ay, "above": dy < 0 and e.bottom <= ay, "right": dx > 0 and e.left >= ax, "left": dx < 0 and e.right <= ax, "near": True}[rel]
        if ok:
            out.append((gap_x * 3 + gap_y if rel in ("below", "above") else gap_x + gap_y * 3 if rel in ("left", "right") else gap_x + gap_y, abs(dx) + abs(dy), e))
    return min(out, key=lambda k: k[:2])[2] if out else None


def count(elements, n, side, kinds=(), where=""):
    """The n-th from the left / right / top / bottom, in the row (or column) most of them stand in."""
    pool = [e for e in elements if (not kinds or e.kind in kinds) and e.kind != "text" and e.name]
    if where and pool:
        ys, xs = sorted(e.center[1] for e in elements), sorted(e.center[0] for e in elements)
        lo, hi, le, ri = ys[0], ys[-1], xs[0], xs[-1]
        test = {"top": lambda e: e.center[1] < lo + (hi - lo) * .3, "bottom": lambda e: e.center[1] > lo + (hi - lo) * .7, "left": lambda e: e.center[0] < le + (ri - le) * .4, "right": lambda e: e.center[0] > le + (ri - le) * .6}.get(where)
        pool = [e for e in pool if test(e)] if test else pool
    if not pool:
        return None
    across = side in ("left", "right")
    lines = {}
    for e in pool:
        c = e.center[1] if across else e.center[0]
        k = next((k for k in lines if abs(k - c) < 14), None)
        lines.setdefault(c if k is None else k, []).append(e)
    row = max(lines.values(), key=len)
    row.sort(key=lambda e: e.center[0] if across else e.center[1], reverse=side in ("right", "bottom"))
    i = n - 1 if n > 0 else len(row) + n
    return row[i] if 0 <= i < len(row) else None


SAY = re.compile(r"(?P<do>(?:double |right )?click|press|tap|open|select|choose|hit)(?: on)? (?:the |that )?(?P<what>.+)")


def ask(text):
    """'click the button under the search box' -> {"op", "kinds", "rel", "of"} or {"op", "kinds", "n", "side", "where"}. None when it's not about position."""
    t = " ".join(re.sub(r"[^\w' -]+", " ", text.lower()).split())
    t = re.sub(r"^(?:(?:can|could|will) you |please |now |just |uh |um |then |and )+", "", t)
    m = SAY.fullmatch(t)
    if not m:
        return None
    op = {"double click": "double_click", "right click": "right_click"}.get(m["do"], "click")
    kinds = "|".join(sorted(KIND, key=len, reverse=True))
    nth = "|".join(NTH)
    a = re.fullmatch(rf"(?P<k>{kinds})(?: (?:that's|that is|which is|right|just|directly))* (?P<r>{'|'.join(sorted(REL, key=len, reverse=True))}) (?:the |that )?(?P<of>.+)", m["what"])
    if a:
        return {"op": op, "kinds": KIND[a["k"]], "rel": REL[a["r"]], "of": a["of"]}
    a = re.fullmatch(rf"(?P<n>{nth}) (?P<k>{kinds})(?: (?:on|at|in) the (?P<w>top|bottom|left|right)(?: side)?)? from (?:the )?(?P<s>left|right|top|bottom)(?: (?:on|at|in) the (?P<w2>top|bottom|left|right)(?: side)?)?", m["what"])
    if a:
        return {"op": op, "kinds": KIND[a["k"]], "n": NTH[a["n"]], "side": a["s"], "where": a["w"] or a["w2"] or ""}
    return None


def pick(q, snap):
    els = [e for e in snap.elements if not e.bar] if "taskbar" not in q.get("of", "") else snap.elements
    if "rel" in q:
        a = _named(els, q["of"])
        return beside(els, a, q["rel"], q["kinds"]) if a else None
    return count(els, q["n"], q["side"], q["kinds"], q["where"])
