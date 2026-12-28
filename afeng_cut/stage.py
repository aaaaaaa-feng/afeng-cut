"""Compose the approved warm horizontal layout on one uninterrupted presenter clock."""

from __future__ import annotations

import math
from collections import Counter
from contextlib import closing
from functools import lru_cache

from PIL import Image, ImageDraw

from . import media, panels, studio
from .common import require
from .graphics import SIZE, R, WordWall, ease, fit, fit_size, font, lerp, place

# x, y, width, height, radius, source width on a 1920x1080 host
HOST = {
    "full": (0, 0, 1920, 1080, 0, 1920),
    "circle": (53, 702, 226, 226, 113, 778),
    "split": (83, 78, 566, 764, 36, 800),
}
PANELS = {
    "circle": (318, 78, 1392, 764),
    "split": (684, 78, 1120, 764),
    "broll": (264, 78, 1392, 764),
    "wide": (0, 0, 1920, 1080),
}


def intro_fraction(shot, j):
    if not shot.transition or j >= shot.transition - 1:
        return 1
    return ease(j / (shot.transition - 1))


def slide(im, host, shot, prev, q):
    end = HOST[shot.layout]
    start = HOST[prev.layout] if q < 1 else end
    x, y, w, h, r, cw = (lerp(a, b, q) for a, b in zip(start, end))
    xref, yref = shot.focus
    if q < 1:
        xref = prev.focus[0] * (1 - q) + xref * q
        yref = prev.focus[1] * (1 - q) + yref * q
    if w == 1920 and h == 1080:
        return host.copy()
    zoom = max(1, min(1920 / w, 1080 / h) * w / cw)
    face = fit(host, (w, h), (xref, yref), zoom)
    place(im, face, x, y, min(r, w // 2, h // 2), shadow=q == 1)
    if r >= h * 0.49:
        ImageDraw.Draw(im).rounded_rectangle(
            (x, y, x + w - 1, y + h - 1), min(r, w // 2, h // 2), outline="#FFFFFB", width=3
        )
    return im


@lru_cache(1)
def fade():
    a = Image.new("L", (1, 432))
    a.putdata([round(174 * (y / 431) ** 1.35) for y in range(432)])
    return a.resize((1920, 432), R.BILINEAR)


@lru_cache(72)
def caption_plate(lines, ink, secondary, accent, native):
    """Draw each shaped run once, then recolor its emphasis without changing kerning."""
    img = Image.new("RGBA", (1920, 182))
    sizes = []
    limits = (1296, 1300)
    for k, line in enumerate(lines):
        parts = line.split("**")
        word = "".join(parts)
        role = 2 if k and word.isascii() else (1 if k else 0)
        n = fit_size(word, (61, 41)[k], limits[k], (42, 29)[k], role)
        sizes.append(n)
        f = font(n, role)
        stroke = (4, 3)[k] if native else 0
        l, t, r, b = f.getbbox(word)
        x, y = (
            round(960 - (l + r) / 2),
            round(((63, 126)[k] if len(lines) > 1 else 92) - (t + b) / 2),
        )
        ImageDraw.Draw(img).text(
            (x, y),
            word,
            font=f,
            fill=ink if k == 0 else secondary,
            stroke_width=stroke,
            stroke_fill="#101621",
        )
        if len(parts) == 3:
            a = x + math.floor(f.getlength(parts[0]))
            z = x + math.ceil(f.getlength(parts[0] + parts[1]))
            mask = Image.new("L", img.size)
            ImageDraw.Draw(mask).text((x, y), word, fill=255, font=f)
            img.paste(accent, (a, 0, z, img.height), mask.crop((a, 0, z, img.height)))
    bounds = img.getbbox()
    require(
        bounds and bounds[0] >= 291 and 872 + bounds[3] <= 1042,
        "Caption outside safe area / 字幕超出安全区",
    )
    return img, tuple(sizes)


def plate(cue, theme, native):
    colors = (
        ("#FFFFFF", "#FFFFFF", theme["glow"])
        if native
        else (theme["ink"], theme["muted"], theme["accent"])
    )
    return caption_plate(cue.lines, *colors, native)


def preflight(plan):
    """Validate both contrast modes, including captions that cross transitions."""
    min_sizes = [None, None]
    for cue in plan.captions:
        for native in (True, False):
            _, sizes = plate(cue, plan.theme, native)
            for k, n in enumerate(sizes):
                min_sizes[k] = min(n, min_sizes[k] or n)
    for shot in plan.shots:
        if not shot.panel:
            continue
        size = PANELS[shot.layout][2:]
        if shot.panel["kind"] == "media":
            if shot.panel.get("credit"):
                fit_size(shot.panel["credit"], 26, 665, 17)
            continue
        with panels.player(shot, plan.theme, size) as make:
            make(0)
            make(shot.stop - shot.start - 1)
    fit_size(plan.brand, 94, 544, 28)
    return {
        "min_text_px_at_1080": min_sizes,
        "shots": len(plan.shots),
        "panels": dict(Counter(s.panel["kind"] for s in plan.shots if s.panel)),
    }


def frames_of_host(plan):
    for start, stop in plan.cuts:
        if plan.source:
            with media.video(plan.source, start, stop - start, SIZE, plan.crop, plan.flip) as read:
                for _ in range(stop - start):
                    yield read()
        else:
            for n in range(start, stop):
                yield studio.presenter(n)


def frame_stream(plan):
    """Retain the previous panel only when it is the backdrop of a return to full."""
    wall = None
    if any(s.layout not in ("full", "wide") for s in plan.shots):
        wall = WordWall(plan.theme, plan.brand)
    idx = 0
    last = None
    with closing(frames_of_host(plan)) as host_frames:
        for i, shot in enumerate(plan.shots):
            prev = plan.shots[i - 1] if i else shot
            size = PANELS.get(shot.layout, (0, 0, *SIZE))[2:]
            with panels.player(shot, plan.theme, size) as render:
                for j, n in enumerate(range(shot.start, shot.stop)):
                    host = next(host_frames, None)
                    require(host is not None, "Insufficient presenter footage")
                    q = intro_fraction(shot, j)
                    native = shot.layout in ("full", "wide")
                    if shot.layout == "full" and q == 1:
                        im = host.copy()
                    elif shot.layout == "wide":
                        im = render(j).copy()
                    else:
                        im = wall.frame(n)
                        mode = shot.layout if render else prev.layout
                        x, y, w, h = PANELS[mode]
                        if render:
                            last = render(j)
                        pic = last
                        if q < 1 and {shot.layout, prev.layout} == {"circle", "split"}:
                            old = PANELS[prev.layout]
                            x = lerp(old[0], x, q)
                            max_w = lerp(old[2], w, q)
                            if max_w < w:
                                nh = round(h * max_w / w)
                                pic = last.resize((max_w, nh), R.LANCZOS)
                                y += (h - nh) // 2
                            else:
                                x += (max_w - w) // 2
                        place(im, pic, x, y, 30, shadow=True)
                        if shot.layout in HOST:
                            im = slide(im, host, shot, prev, q)
                        if q < 1 and "full" in {prev.layout, shot.layout}:
                            native = q < 0.96 if prev.layout == "full" else q > 0.04
                    while idx < len(plan.captions) and plan.captions[idx].stop <= n:
                        idx += 1
                    if idx < len(plan.captions) and plan.captions[idx].start <= n:
                        if native:
                            im.paste("#081022", (0, 648, 1920, 1080), fade())
                        subtitle, _ = plate(plan.captions[idx], plan.theme, native)
                        im.paste(subtitle, (0, 872), subtitle)
                    yield im
        require(next(host_frames, None) is None, "Unconsumed presenter footage")
    if plan.outro:
        with media.video(plan.outro, 0, plan.tail.frames, SIZE, fit="contain") as read:
            for _ in range(plan.tail.frames):
                yield read()
