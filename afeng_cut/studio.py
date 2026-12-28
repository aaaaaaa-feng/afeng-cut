"""A small original, fully procedural studio cast for distributable tests. No recorded likeness."""

from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageFilter

from .graphics import SIZE, R, box, clamp, lerp, text

NAVY = "#132640"
BLUE = "#245CFF"
GOLD = "#FFB13D"
CREAM = "#FFF9E7"


def ellipse(im, coords, color, edge=None, width=1):
    ImageDraw.Draw(im).ellipse(
        tuple(round(n) for n in coords), fill=color, outline=edge, width=width
    )


@lru_cache(1)
def studio():
    im = Image.new("RGB", SIZE, "#ECEDDE")
    d = ImageDraw.Draw(im)
    for y in range(1080):
        p = y / 1080
        d.line((0, y, 1920, y), fill=(lerp(238, 255, p), lerp(242, 227, p), lerp(246, 182, p)))
    # Warm backlight from a rounded studio window.
    box(im, (-110, -95, 494, 764), "#A0B5C8", 250)
    box(im, (-135, -95, 468, 741), "#FFFCEE", 234)
    box(im, (-140, -95, 437, 715), "#A7D7FD", 230)
    ellipse(im, (85, 117, 353, 385), "#FFF7CE")
    for x, y, r, c in [
        (-30, 520, 305, "#719EDE"),
        (419, 581, 239, "#5186D9"),
        (192, 675, 240, "#1B50BD"),
    ]:
        ellipse(im, (x - r, y - r / 2, x + r, y + r / 2), c)
    for x in (27, 300):
        box(im, (x, 0, x + 18, 745), "#FFFCF3")
    box(im, (-30, 326, 437, 349), "#FFFCF3")
    box(im, (1180, 224, 1818, 718), "#1B3450", 39)
    box(im, (1192, 235, 1805, 689), "#0F1D32", 29)
    box(im, (1447, 718, 1551, 807), "#526884", 7)
    box(im, (1323, 791, 1672, 809), "#233752", 8)
    box(im, (1257, 306, 1329, 378), BLUE, 22)
    d.polygon([(1284, 325), (1284, 359), (1310, 342)], fill="white")
    text(im, "AFENG CUT", 1354, 342, 57, CREAM, 397, role=2)
    text(im, "16:9    /    STUDIO", 1255, 438, 28, "#ACBBD1", 470, role=2)
    for y, width, c, x in [
        (488, 213, "#347DFF", 1257),
        (488, 241, "#FDAB57", 1487),
        (586, 300, "#435979", 1257),
        (586, 158, "#6682A2", 1570),
    ]:
        box(im, (x, y, x + width, y + 46), c, 8)
    box(im, (-30, 801, 1990, 1080), "#C17F4E")
    box(im, (-30, 804, 1990, 941), "#EAB67A")
    box(im, (0, 939, 1920, 950), "#8C532E")
    box(im, (75, 751, 291, 806), NAVY, 16)
    box(im, (108, 702, 337, 753), GOLD, 13)
    box(im, (55, 656, 286, 703), BLUE, 15)
    for y, x in [(770, 138), (683, 192), (721, 225)]:
        box(im, (x, y, x + 62, y + 6), CREAM, 2)
    # A plant grown from quadratic leaf paths.
    for x, y, length, c in [
        (182, 554, 234, "#174D49"),
        (193, 524, 199, "#238777"),
        (210, 479, 223, "#419E88"),
        (205, 495, 137, "#56B19B"),
    ]:
        dx = (x - 196) / 18
        stem = (201, 607)
        pts = []
        for k in range(41):
            t = k / 40
            pts.append((201 + dx * length * t + sin(pi * t) * 48, 607 - length * t))
        for k in range(40, -1, -1):
            t = k / 40
            pts.append((201 + dx * length * t - sin(pi * t) * 48, 607 - length * t))
        d.polygon(pts, fill=c)
        d.line([stem, (201 + dx * length, 607 - length)], fill="#174D49", width=4)
    d.polygon([(113, 543), (285, 543), (265, 654), (138, 654)], fill="#DA684B")
    box(im, (103, 528, 295, 559), "#F08356", 11)
    return im.filter(ImageFilter.GaussianBlur(2.3))


@lru_cache(1)
def bust():
    im = Image.new("RGBA", (750, 415))
    box(im, (41, 20, 709, 554), "#253D65", 205)
    box(im, (55, 24, 691, 530), BLUE, 211)
    box(im, (101, 33, 646, 476), "#4F8CFF", 202)
    box(im, (140, 50, 611, 500), "#2767DE", 167)
    box(im, (207, 3, 543, 136), "#102640", 68)
    box(im, (239, 1, 511, 109), "#97BED7", 52)
    box(im, (254, 19, 501, 70), "#4A6182", 22)
    box(im, (280, 181, 473, 281), "#132947", 38)
    for j in range(4):
        box(im, (318 + j * 34, 218, 331 + j * 34, 240), GOLD if j == 3 else "#88FBE1", 6)
    return im


@lru_cache(1)
def shell():
    im = Image.new("RGBA", (830, 670))
    box(im, (61, 12, 769, 599), NAVY, 243)
    box(im, (78, 27, 752, 577), "#5A80B9", 242)
    box(im, (97, 41, 731, 591), NAVY, 232)
    box(im, (123, 66, 707, 561), "#A9C5CD", 196)
    for x in (21, 691):
        box(im, (x, 242, x + 118, 517), NAVY, 50)
        box(im, (x + 8, 250, x + 108, 498), "#E88236", 46)
        box(im, (x + 16, 254, x + 102, 465), GOLD, 42)
        box(im, (x + 35, 278, x + 82, 350), "#FFE2A2", 22)
    box(im, (94, 83, 736, 623), "#A1ADBA", 208)
    box(im, (100, 81, 731, 603), "#E1DED1", 201)
    box(im, (113, 79, 713, 572), CREAM, 199)
    box(im, (135, 90, 660, 463), "#FFFDF6", 164)
    box(im, (147, 190, 683, 521), "#AABBCD", 142)
    box(im, (147, 190, 683, 504), NAVY, 139)
    box(im, (165, 205, 665, 477), "#0A1A35", 130)
    d = ImageDraw.Draw(im)
    d.arc((188, 221, 439, 413), 192, 261, fill="#324A69", width=12)
    for j in range(3):
        box(im, (379 + j * 31, 545, 392 + j * 31, 557), "#859BA8", 6)
    return im


def presenter(frame):
    """Use the source frame index for blink/eye/arm timing, even after a trim."""
    t = frame / 30
    im = studio().copy()
    x = 817 + round(15 * sin(t * 1.72))
    y = 414 + round(10 * sin(t * 2.57) + 6 * sin(t * 4.17))
    d = ImageDraw.Draw(im)
    for i in range(59):
        h = 6 + round(11 * (0.5 + 0.5 * sin(i + t * 4)) + 8 * abs(sin(t * 1.4 + i * 0.31)))
        d.line((1260 + 8 * i, 559 - h, 1260 + 8 * i, 559 + h), fill="#81E1C9", width=4)
    k = round(1257 + 470 * ((t * 0.23) % 1))
    d.line((k, 475, k, 653), fill="#FFF8C5", width=4)
    d.polygon([(k - 8, 469), (k + 8, 469), (k, 483)], fill="#FFF8C5")
    body = bust()
    im.paste(body, (437, 667), body)
    head = shell().copy()
    blink = 1 - clamp((0.10 - abs((t + 0.66) % 3.35 - 0.1)) * 10)
    move = round(14 * sin(t * 1.8))
    for cx in (305 + move, 522 + move):
        height = round(7 + 44 * blink)
        box(head, (cx - 28, 332 - height, cx + 28, 332 + height), "#88FFE2", min(28, height))
        if blink > 0.8:
            ellipse(head, (cx - 14, 297, cx + 2, 313), "#ECFFFF")
    mouth = round(22 + 28 * abs(sin(7.5 * t) * cos(3.9 * t)))
    ImageDraw.Draw(head).arc(
        (365 + move, 391 - mouth, 462 + move, 393 + mouth), 12, 168, fill="#88FFE2", width=12
    )
    for cx in (227 + move, 604 + move):
        box(head, (cx - 22, 389, cx + 23, 401), "#FFAA70", 6)
    head = head.rotate(2.5 * sin(t * 1.81) - 1.2, resample=R.BICUBIC)
    im.paste(head, (x - 415, y - 340), head)
    # Boom and brushed microphone stay still while the speaker moves.
    d.line([(1730, 864), (1491, 1022), (1234, 766)], fill=NAVY, width=39, joint="curve")
    d.line([(1730, 856), (1491, 1012), (1234, 756)], fill="#476483", width=8, joint="curve")
    ellipse(im, (1657, 850, 1810, 881), NAVY)
    box(im, (1707, 807, 1756, 864), NAVY, 15)
    ellipse(im, (1196, 704, 1292, 800), NAVY)
    mic = Image.new("RGBA", (210, 340))
    box(mic, (20, 10, 190, 314), NAVY, 84)
    box(mic, (28, 17, 178, 250), "#416078", 78)
    box(mic, (35, 26, 154, 247), "#263E56", 55)
    for i in range(7):
        box(mic, (48, 73 + 21 * i, 161, 81 + 21 * i), "#10233D", 4)
    box(mic, (26, 222, 184, 238), GOLD, 7)
    ellipse(mic, (96, 263, 114, 281), "#88FFE2")
    mic = mic.rotate(23, resample=R.BICUBIC, expand=True)
    im.paste(mic, (1030, 530), mic)
    return im
