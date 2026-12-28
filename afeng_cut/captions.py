"""Parse bilingual SRT and conform source-time cues to an ordered edit list."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .common import clock, frames, label, require


@dataclass(frozen=True)
class Cue:
    start: int
    stop: int
    lines: tuple[str, ...]
    source_id: int

    def clean(self):
        return tuple(line.replace("**", "") for line in self.lines)


def parse(text):
    text = text.lstrip("\ufeff").replace("\r\n", "\n").strip()
    require(text, "Empty SRT / 字幕为空")
    result = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", text), 1):
        lines = [line.strip() for line in block.splitlines()]
        if lines[0].isdigit():
            lines.pop(0)
        require(len(lines) in (2, 3), f"SRT #{i} needs one or two lines / 每条限一或两行")
        pair = lines[0].replace(",", ".").split("-->")
        require(len(pair) == 2, f"Bad SRT timestamp #{i}")
        a, b = map(frames, pair)
        require(
            a < b and (not result or result[-1].stop <= a),
            f"SRT #{i} overlap or empty after rounding / 字幕重叠或不足一帧",
        )
        for line in lines[1:]:
            label(line.replace("**", ""), f"SRT #{i}", 180)
            require(
                line.count("**") in (0, 2) and "****" not in line,
                f"SRT #{i} use at most one **emphasis** per line / 每行只可强调一处",
            )
        result.append(Cue(a, b, tuple(lines[1:]), i))
    return result


def conform(cues, cuts, basis):
    """Only map what remains visible. Do not invent text for deleted speech."""
    require(basis in ("source", "output"), "srt_basis must be source or output")
    if basis == "output":
        require(
            not cues or cues[-1].stop <= sum(b - a for a, b in cuts),
            "SRT extends beyond body / 字幕越过正文末尾，检查 srt_basis",
        )
        return cues, []
    out = []
    clipped = set()
    offset = 0
    for a, b in cuts:
        for cue in cues:
            if cue.start >= b:
                break
            left, right = max(cue.start, a), min(cue.stop, b)
            if left >= right:
                continue
            if left != cue.start or right != cue.stop:
                clipped.add(cue.source_id)
            new = replace(cue, start=left - a + offset, stop=right - a + offset)
            if out and out[-1].stop == new.start and out[-1].source_id == new.source_id:
                out[-1] = replace(out[-1], stop=new.stop)
            else:
                out.append(new)
        offset += b - a
    return out, sorted(clipped)


def serialize(cues):
    return "".join(
        f"{i}\n{clock(c.start)} --> {clock(c.stop)}\n" + "\n".join(c.clean()) + "\n\n"
        for i, c in enumerate(cues, 1)
    )
