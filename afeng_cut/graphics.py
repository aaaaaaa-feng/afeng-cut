"""Vector primitives, type and the moving wordmark. Everything uses 1920x1080 stage units."""

from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .common import FPS, CutError, require

SIZE = (1920, 1080)
R = Image.Resampling


def clamp(q, lo=0, hi=1):
    return max(lo, min(q, hi))


def ease(q):
    q = clamp(q)
    return q * q * (3 - 2 * q)


def lerp(a, b, q):
    return round(a + (b - a) * q)


@lru_cache(1)
def font_paths():
    custom = os.environ.get("AFENG_FONT")
    if custom:
        path = Path(custom).expanduser()
        require(path.is_file(), "Check AFENG_FONT / 未找到指定字体")
        index = int(os.environ.get("AFENG_FONT_INDEX", "0"))
        return ((path, index),) * 3
    assets = sorted(
        Path("/System/Library/AssetsV2").glob(
            "com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"
        )
    )
    candidates = [
        ("/System/Library/Fonts/PingFang.ttc", 11, 7),
        *((str(f), 11, 7) for f in assets),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 1, 1),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2, 2),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2, 2),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0, 0),
        ("C:/Windows/Fonts/msyhbd.ttc", 0, 0),
        ("C:/Windows/Fonts/msyh.ttc", 0, 0),
    ]
    for name, bold, medium in candidates:
        path = Path(name)
        if not path.is_file():
            continue
        try:
            ImageFont.truetype(str(path), 20, index=bold)
        except OSError:
            continue
        latin = (path, bold)
        for en, i in [
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
            ("C:/Windows/Fonts/arialbd.ttf", 0),
        ]:
            if Path(en).is_file():
                latin = (Path(en), i)
                break
        return (path, bold), (path, medium), latin
    raise CutError("Install Noto Sans CJK or set AFENG_FONT / 需要中文字体，参阅 README")


@lru_cache(90)
def font(px, role=0):
    path, index = font_paths()[role]
    return ImageFont.truetype(str(path), int(px), index=index)


@lru_cache(400)
def fit_size(text, desired, width, minimum, role=0):
    size = desired
    while size >= minimum:
        f = font(size, role)
        start, _, end, _ = f.getbbox(text)
        if max(end - start, f.getlength(text)) <= width:
            return size
        size -= 1
    raise CutError(f"Text too long / 文字过长，请拆句 {text!r} (max {width}px at {minimum}px)")


@lru_cache(260)
def sprite(text, px, color, role, stroke, border):
    f = font(px, role)
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    img = Image.new("RGBA", (r - l + 4, b - t + 4))
    ImageDraw.Draw(img).text(
        (2 - l, 2 - t), text, font=f, fill=color, stroke_width=stroke, stroke_fill=border
    )
    return img


def text(
    im,
    word,
    x,
    y,
    px,
    fill,
    limit,
    *,
    minimum=None,
    center=False,
    role=0,
    stroke=0,
    border="#11191F",
):
    if role == 2 and not word.isascii():
        role = 0
    size = fit_size(word, px, limit, minimum or max(20, round(px * 0.65)), role)
    obj = sprite(word, size, fill, role, stroke, border)
    pos = (round(x - obj.width / 2) if center else round(x), round(y - obj.height / 2))
    im.paste(obj, pos, obj)
    return size


def box(im, xy, fill, r=0, outline=None, width=1):
    ImageDraw.Draw(im).rounded_rectangle(
        tuple(round(x) for x in xy), radius=round(r), fill=fill, outline=outline, width=width
    )


@lru_cache(18)
def alpha(w, h, r):
    s = 3 if w < 850 else 1
    mask = Image.new("L", (w * s, h * s))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * s - 1, h * s - 1), r * s, fill=255)
    return mask if s == 1 else mask.resize((w, h), R.LANCZOS)


@lru_cache(8)
def shade(w, h, r):
    mask = Image.new("L", (w + 88, h + 88))
    mask.paste(56, (44, 44, 44 + w, 44 + h), alpha(w, h, r))
    return mask.filter(ImageFilter.GaussianBlur(17))


def place(im, pic, x, y, r, shadow=True):
    w, h = pic.size
    if shadow:
        im.paste("#18273A", (x - 44, y - 32, x + w + 44, y + h + 56), shade(w, h, r))
    im.paste(pic, (x, y), alpha(w, h, r))


def fit(image, size, focus=(0.5, 0.5), zoom=1):
    """Follow one point on the source image without stretching a face."""
    outw, outh = size
    w, h = image.size
    scale = min(w / outw, h / outh) / zoom
    cw, ch = min(w, outw * scale), min(h, outh * scale)
    x = clamp(w * focus[0] - cw / 2, 0, w - cw)
    y = clamp(h * focus[1] - ch / 2, 0, h - ch)
    return image.resize(size, R.LANCZOS, box=(x, y, min(x + cw, w), min(y + ch, h)))


class WordWall:
    """Alternating solid/outline rows, inspired by Jinchenma Motion Kits. See NOTICE.md."""

    def __init__(self, theme, brand):
        self.theme = theme
        self.speed = theme["speed"]
        self.theta = math.radians(theme["angle"])
        px = fit_size(brand, 94, 544, 28)
        self.step = math.ceil(font(px).getlength(brand)) + 65
        self.period = 2 * self.step
        extra = self.period + 12
        side = round(math.hypot(1920 + extra, 1080 + extra)) + 120
        # Render once. Subsequent frames only crop a 16:9 area from this overscanned plate.
        raw = Image.new("RGB", (side, side), theme["paper"])
        draw = ImageDraw.Draw(raw)
        for row, y in enumerate(range(0, side + 104, 109)):
            for col, x in enumerate(range(-self.step, side + self.step, self.step)):
                hollow = (row + col) % 2
                draw.text(
                    (x + (row % 2) * 22, y),
                    brand,
                    font=font(px),
                    anchor="lm",
                    fill=theme["paper"] if hollow else theme["pattern"],
                    stroke_fill=theme["pattern"],
                    stroke_width=2 if hollow else 0,
                )
        self.base = raw.rotate(theme["angle"], resample=R.BICUBIC, fillcolor=theme["paper"])
        self.offset = (side // 2 - 960, side // 2 - 540)

    def frame(self, n, loop=None):
        d = self.period * (
            (n / loop if loop is not None else n * self.speed / FPS / self.period) % 1 - 0.5
        )
        x = round(self.offset[0] + math.cos(self.theta) * d)
        y = round(self.offset[1] - math.sin(self.theta) * d)
        return self.base.crop((x, y, x + 1920, y + 1080))
