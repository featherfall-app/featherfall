"""Grabs your screen fast. grab() = one small picture for the AI, picture() = the real pixels (hands.py).
Coordinates come back in real (physical) pixels, which the overlay converts for display scaling.
Private windows (passwords, banks, private browsing) are painted over before any picture leaves this file, also when they're
only partly visible beside another window."""
import io
import threading
import time
from dataclasses import dataclass

import mss
from PIL import Image, ImageDraw

MAX_WIDTH = 1280      # smaller image = fewer tokens = faster answer
JPEG_QUALITY = 70
NOTCH = None          # where Featherfall's own notch is (left, top, right, bottom): painted over, so the AI never reads or clicks itself
DARK = (24, 24, 27)


@dataclass
class Shot:
    jpeg: bytes
    left: int          # main screen position and size in physical pixels
    top: int
    width: int
    height: int
    ms: float          # how long the grab took
    pw: int = 0        # the size of the picture itself (Claude gives positions in its pixels)
    ph: int = 0

    def to_screen(self, y: float, x: float):
        """AI coordinates (0-1000, [y, x]) -> physical screen pixels (x, y)."""
        return (self.left + x / 1000 * self.width, self.top + y / 1000 * self.height)


_mine = threading.local()      # every thread has its own camera: on Windows it only works in the thread that made it


def _camera(new=False):
    now, old = time.monotonic(), getattr(_mine, "sct", None)
    if new or old is None or now - _mine.since > 60:        # a second screen may have been plugged in meanwhile
        _mine.sct, _mine.since = (getattr(mss, "MSS", None) or mss.mss)(), now
        try:
            if old:
                old.close()
        except Exception:
            pass
    return _mine.sct


def _monitors():
    return _camera().monitors


def _raw(area):
    """The pixels of one part of the screen. Windows sometimes refuses for a moment (another app takes over the screen): again, then another way."""
    for wait in (0, .05, .3):
        time.sleep(wait)
        try:
            raw = _camera(new=wait > 0).grab(area)
            return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        except Exception:
            pass
    from PIL import ImageGrab
    img = ImageGrab.grab().convert("RGB")
    l, t = area["left"], area["top"]
    return img.crop((l, t, l + area["width"], t + area["height"])) if (img.width, img.height) != (area["width"], area["height"]) else img


def _hide(img, left, top):
    """Paints over private windows (what stands in front of them stays) and Featherfall's own notch."""
    paint, spots = ImageDraw.Draw(img), []
    try:
        import winctl
        from agent import PRIVATE
        spots = [(bool(PRIVATE.search(t)), winctl.window_rect(h)) for h, t in winctl.list_windows() if not winctl.minimized(h)]
    except Exception:
        pass
    if any(p for p, _ in spots):
        whole, done = img.copy(), False
        for private, r in reversed(spots):           # from the back to the front
            if not r or r[2] - r[0] < 5:
                continue
            box = (max(0, r[0] - left), max(0, r[1] - top), min(img.width, r[2] - left), min(img.height, r[3] - top))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            if private:
                paint.rectangle(box, fill=DARK)
                done = True
            elif done:
                img.paste(whole.crop(box), box[:2])
    if NOTCH:
        paint.rectangle((NOTCH[0] - left, NOTCH[1] - top, NOTCH[2] - left, NOTCH[3] - top), fill=DARK)
    return img


def picture(at=None):
    """The real pixels of a whole screen: (picture, left, top). at = a point or a window: the screen it's on."""
    m = _monitors()
    pick = m[1]
    if at and len(m) > 2:
        x, y = ((at[0] + at[2]) / 2, (at[1] + at[3]) / 2) if len(at) == 4 else at
        pick = next((s for s in m[1:] if s["left"] <= x < s["left"] + s["width"] and s["top"] <= y < s["top"] + s["height"]), pick)
    return _hide(_raw(pick), pick["left"], pick["top"]), pick["left"], pick["top"]


def small(area, step=6):
    """A tiny grey copy of a part of the screen, only to see whether something moves: never sent anywhere."""
    import numpy as np
    l, t, r, b = (int(v) for v in area)
    img = _raw({"left": l, "top": t, "width": max(8, r - l), "height": max(8, b - t)})
    return np.asarray(img)[::step, ::step].astype(np.int16).mean(2)


def grab() -> Shot:
    """A small picture of the main screen for the AI."""
    t = time.perf_counter()
    img, left, top = picture()
    return _pack(img, left, top, img.width, img.height, t)


def _pack(img, left, top, w, h, t):
    if img.width > MAX_WIDTH:
        img = img.resize((MAX_WIDTH, round(img.height * MAX_WIDTH / img.width)), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=JPEG_QUALITY)
    return Shot(buf.getvalue(), left, top, w, h, (time.perf_counter() - t) * 1000, img.width, img.height)


def all_screens_bounds():
    """Every monitor together, so autopilot also works in windows on a second screen."""
    m = _monitors()[0]
    return (m["left"], m["top"], m["width"], m["height"])


def main_screen_bounds():
    """(left, top, width, height) of the main screen in physical pixels."""
    m = _monitors()[1]
    return (m["left"], m["top"], m["width"], m["height"])
