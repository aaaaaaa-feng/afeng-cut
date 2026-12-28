"""Extensible visual vocabulary. Project data can select only registered templates."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageOps

from . import media
from .common import FPS, frames, keys, label, require
from .graphics import R, box, clamp, ease, fit, lerp, text


@dataclass(frozen=True)
class Template:
    validate: Callable
    paint: Callable


_registry = {}


def register(name, validate, paint):
    """Register trusted Python from the host application. JSON never imports code."""
    require(name not in _registry and name != "media", f"Template already registered: {name}")
    _registry[name] = Template(validate, paint)


def kinds():
    return [*sorted(_registry), "media"]


def prepare(row, root, length):
    require(isinstance(row, dict), "A non-full shot needs a panel / 该镜头需要演示内容")
    k = row.get("kind")
    require(isinstance(k, str) and k in kinds(), f"Unknown panel.kind {k!r} / 可选 {kinds()}")
    if k != "media":
        _registry[k].validate(row)
        return dict(row)
    keys(row, ("kind", "path", "start", "fit", "credit"), "panel.media")
    path = media_path(root, row.get("path"))
    start = frames(row.get("start", 0))
    if path.suffix.lower() in media.STILLS:
        require(not start, "Images cannot be seeked / 静态图不支持起点")
        with Image.open(path) as im:
            require(not getattr(im, "is_animated", False), "Use a video file for animations")
            im.verify()
    else:
        require(
            start + length <= media.info(path).frames, f"B-roll too short / 素材不够长 {path.name}"
        )
    fit_mode = row.get("fit", "contain")
    require(fit_mode in ("contain", "cover"), "panel.fit must be contain or cover")
    credit = label(row["credit"], "credit", 60) if "credit" in row else ""
    return {"kind": k, "path": path, "start": start, "fit": fit_mode, "credit": credit}


def media_path(root, value):
    from .common import local

    return local(root, value, set(media.DEMUX) | media.STILLS)


def surface(theme, size):
    return Image.new("RGB", size, theme["surface"])


def heading(im, theme, title, tag):
    w = im.width
    box(im, (66, 58, 82, 97), theme["accent"], 6)
    text(im, title, 101, 78, 32, theme["muted"], w - 460)
    text(im, tag, w - 178, 78, 24, theme["accent"], 268, center=True, role=2)
    box(im, (66, 131, w - 66, 133), theme["line"])


def fields(names):
    def check(item):
        keys(item, ("kind", *names), item["kind"])
        for field in names:
            label(item.get(field), field, 72)

    return check


def quote(s, th, size, t, duration):
    im = surface(th, size)
    w, h = size
    heading(im, th, s["kicker"], "KEY IDEA")
    rise = round(22 * (1 - ease(t / 0.36)))
    text(im, s["title"], w / 2, h * 0.43 + rise, 88, th["ink"], w - 135, center=True, minimum=39)
    text(
        im, s["accent"], w / 2, h * 0.64 + rise, 81, th["accent"], w - 140, center=True, minimum=38
    )
    x = int((w - 186) * ease((t - 0.08) / 0.64))
    if x:
        box(im, (93, h - 76, 93 + x, h - 70), th["accent"], 3)
    return im


register("quote", fields(("kicker", "title", "accent")), quote)


def check_steps(s):
    keys(s, ("kind", "title", "items"), "steps")
    label(s.get("title"), "title")
    items = s.get("items")
    require(isinstance(items, list) and 2 <= len(items) <= 4, "steps needs 2..4 items")
    for item in items:
        label(item, "step", 45)


def steps(s, th, size, t, duration):
    im = surface(th, size)
    w, h = size
    heading(im, th, s["title"], "STEPS")
    count = len(s["items"])
    pitch = (h - 222) / count
    for i, string in enumerate(s["items"]):
        y = round(176 + (i + 0.5) * pitch)
        q = ease((t - i * min(0.57, duration / (count + 1))) / 0.34)
        x = round(96 + (1 - q) * 16)
        if i < count - 1:
            box(im, (135, y + 44, 139, y + pitch - 44), th["line"], 2)
        box(im, (x, y - 41, x + 82, y + 41), th["accent"] if q > 0.33 else th["tint"], 41)
        text(
            im,
            str(i + 1),
            x + 41,
            y,
            41,
            th["surface"] if q > 0.33 else th["muted"],
            70,
            center=True,
            role=2,
        )
        text(
            im, string, x + 124, y, 50, th["ink"] if q > 0.33 else th["muted"], w - 385, minimum=30
        )
        if q > 0.6:
            tick = ImageDraw.Draw(im)
            tick.line(
                [(w - 151, y), (w - 135, y + 16), (w - 108, y - 19)],
                th["success"],
                width=7,
                joint="curve",
            )
    return im


register("steps", check_steps, steps)


def compare(s, th, size, t, duration):
    im = surface(th, size)
    w, h = size
    heading(im, th, s["title"], "A   /   B")
    for i, key in enumerate(("left", "right")):
        x = 68 + i * (w // 2 - 54)
        cw = w // 2 - 82
        p = ease((t - i * 0.25) / 0.5)
        y = round(194 + (1 - p) * 29)
        box(
            im,
            (x, y, x + cw, h - 78),
            th["tint"] if i else th["surface"],
            22,
            th["accent"] if i else th["line"],
            3,
        )
        text(
            im,
            "B" if i else "A",
            x + 44,
            y + 66,
            46,
            th["accent"] if i else th["muted"],
            72,
            role=2,
        )
        text(im, s[key], x + cw / 2, h * 0.55, 57, th["ink"], cw - 68, center=True, minimum=29)
        text(
            im,
            s[key + "_note"],
            x + cw / 2,
            h * 0.705,
            34,
            th["accent"] if i else th["muted"],
            cw - 68,
            center=True,
            minimum=23,
        )
    return im


register("compare", fields(("title", "left", "left_note", "right", "right_note")), compare)


def timeline(s, th, size, t, duration):
    """An explanatory diagram. It is expressly labeled, not a measured waveform."""
    im = surface(th, size)
    w, h = size
    heading(im, th, s["title"], "EDIT  /  示意")
    left, right = 90, w - 90
    a = left + (right - left) * 0.375
    b = left + (right - left) * 0.645
    q = clamp(t / max(0.1, duration))
    close = ease((q - 0.37) / 0.29)
    x0, y0 = left, h * 0.39
    x1, y1 = right, h * 0.64
    x0 += round((b - a) * close / 2)
    x1 -= round((b - a) * close / 2)
    a += round((b - a) * close / 2)
    b = x1 - (right - left) * 0.355
    for j in range(21):
        xx = round(left + (right - left) * j / 20)
        box(
            im,
            (xx, y0 - 49, xx + 2, y0 - 49 + (20 if j % 5 == 0 else 11)),
            th["muted"] if j % 5 == 0 else th["line"],
        )
    if b - a > 28:
        box(im, (a + 6, y0, b - 6, y1), th["tint"], 10)
        if b - a > 170:
            text(
                im,
                s["middle"],
                (a + b) / 2,
                (y0 + y1) / 2,
                32,
                th["muted"],
                max(160, round(b - a - 25)),
                center=True,
                minimum=19,
            )
    for j, (start, stop, fill, k) in enumerate(
        ((x0, a - 5, th["accent"], "first"), (b + 5, x1, th["success"], "last"))
    ):
        box(im, (start, y0, stop, y1), fill, 14)
        text(
            im,
            s[k],
            (start + stop) / 2,
            (y0 + y1) / 2,
            38,
            th["surface"],
            round(stop - start - 28),
            center=True,
            minimum=24,
        )
    head = lerp(x0, x1, clamp((q - 0.06) / 0.88))
    box(im, (head - 3, y0 - 31, head + 3, y1 + 24), "#F49A31", 2)
    ImageDraw.Draw(im).polygon(
        [(head - 12, y0 - 33), (head + 12, y0 - 33), (head, y0 - 20)], fill="#F49A31"
    )
    text(im, s["result"], w // 2, h * 0.818, 47, th["ink"], w - 164, center=True, minimum=34)
    return im


register("timeline", fields(("title", "first", "middle", "last", "result")), timeline)


def photo(path, size, mode):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGBA")
        bg = Image.new("RGB", im.size, "#101928")
        bg.paste(im, (0, 0), im)
    return (
        fit(bg, size)
        if mode == "cover"
        else ImageOps.pad(bg, size, method=R.LANCZOS, color="#101928")
    )


@contextmanager
def player(shot, theme, size, offset=0, count=None):
    s = shot.panel
    length = shot.stop - shot.start
    if not s:
        yield None
        return
    kind = s["kind"]
    if kind != "media":

        def make(frame):
            pic = _registry[kind].paint(s, theme, size, frame / FPS, length / FPS)
            require(pic.mode == "RGB" and pic.size == size, f"{kind} produced wrong size or mode")
            return pic

        yield make
        return

    def decorate(pic):
        if s["credit"]:
            box(pic, (33, 32, min(size[0] - 33, 752), 94), "#112337", 12)
            text(pic, s["credit"], 56, 63, 26, "white", min(size[0] - 110, 665), minimum=17)
        return pic

    path = Path(s["path"])
    if path.suffix.lower() in media.STILLS:
        pic = decorate(photo(path, size, s["fit"]))
        yield lambda frame: pic
    else:
        with media.video(path, s["start"] + offset, count or length, size, fit=s["fit"]) as read:
            yield lambda frame: decorate(read())
