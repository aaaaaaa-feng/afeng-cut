"""Add one trusted template and render the adjacent example using the same engine."""

import math
from pathlib import Path

from afeng_cut import cli, panels
from afeng_cut.graphics import box, ease, text


def breath(data, theme, size, t, duration):
    # A synthetic rhythm illustration. No measured or recorded speech is used.
    w, h = size
    image = panels.surface(theme, size)
    panels.heading(image, theme, data["title"], "RHYTHM")
    x0, x1, y = 92, w - 92, round(0.51 * h)
    q = t / duration
    for i in range(85):
        k = i / 84
        x = round(x0 + k * (x1 - x0))
        loud = (
            0.05
            if 0.43 < k < 0.58
            else abs(math.sin(k * 24)) * (0.45 + 0.5 * abs(math.cos(k * 93)))
        )
        length = 3 + int(h * 0.19 * loud * ease(t * 2.8 - k * 0.45))
        color = theme["accent"] if k < q else theme["line"]
        box(image, (x - 3, y - length, x + 3, y + length), color, 3)
    mid = round(x0 + q * (x1 - x0))
    box(image, (mid - 2, y - 161, mid + 2, y + 161), theme["success"], 2)
    text(image, data["caption"], w // 2, h * 0.82, 50, theme["ink"], w - 154, center=True)
    return image


def main():
    panels.register("breath", panels.fields(("title", "caption")), breath)
    import sys

    here = Path(__file__).resolve().parent
    return cli.main(["render", str(here / "beat.json"), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
