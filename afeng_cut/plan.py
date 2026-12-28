"""Project format v1. Half-open frame ranges, one host track and one independent shot list."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import captions, media
from .common import ASSETS, FPS, LAYOUTS, frames, keys, label, local, number, read_json, require

COLORS = (
    "paper",
    "pattern",
    "surface",
    "ink",
    "muted",
    "accent",
    "tint",
    "success",
    "line",
    "glow",
)


@dataclass(frozen=True)
class Shot:
    start: int
    stop: int
    layout: str
    title: str
    panel: dict
    transition: int
    focus: tuple[float, float]


@dataclass
class Plan:
    title: str
    source: Path | None
    info: media.Info
    cuts: list[tuple[int, int]]
    shots: list[Shot]
    theme: dict
    brand: str
    crop: tuple[float, float]
    flip: bool
    gain: float
    captions: list[captions.Cue]
    clipped: list[int]
    outro: Path | None
    tail: media.Info | None

    @property
    def body(self):
        return sum(b - a for a, b in self.cuts)

    @property
    def total(self):
        return self.body + (self.tail.frames if self.tail else 0)

    def summary(self):
        return {
            "title": self.title,
            "fps": FPS,
            "body_frames": self.body,
            "total_frames": self.total,
            "seconds": round(self.total / FPS, 6),
            "kept_ranges": len(self.cuts),
            "theme": self.theme["name"],
            "source_audio": self.info.audio,
            "source_av_offset_sec": self.info.offset,
            "captions": len(self.captions),
            "review_clipped_source_cues": self.clipped,
            "layouts_frames": {
                k: sum(s.stop - s.start for s in self.shots if s.layout == k) for k in LAYOUTS
            },
        }


def load_theme(name, root):
    if name in ("ivory", "midnight"):
        path = ASSETS / "presets" / (name + ".json")
    else:
        path = local(root, name, {".json"})
    theme = read_json(path)
    keys(theme, (*COLORS, "angle", "speed", "name"), "theme")
    label(theme.get("name"), "theme.name")
    for key in COLORS:
        require(
            isinstance(theme.get(key), str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", theme[key]),
            f"theme.{key} needs #RRGGBB",
        )
    number(theme.get("angle"), -60, 60, "theme.angle")
    number(theme.get("speed"), 0, 100, "theme.speed")
    return theme


def point(value, name):
    require(isinstance(value, (list, tuple)) and len(value) == 2, f"{name} needs [x,y]")
    return tuple(number(v, 0, 1, name) for v in value)


def cuts_for(raw, limit):
    require(isinstance(raw, list) and raw, "cuts needs at least one [in,out] pair")
    cuts = []
    for i, pair in enumerate(raw):
        require(isinstance(pair, list) and len(pair) == 2, f"cuts[{i}] needs [in,out]")
        a, b = map(frames, pair)
        require(0 <= a < b <= limit, f"cuts[{i}] invalid or outside source / 超出原片 {limit}f")
        cuts.append((a, b))
    return cuts


def shots_for(items, body, root, focus):
    from .panels import prepare

    require(isinstance(items, list) and items, "shots must have at least one shot")
    for i, row in enumerate(items):
        keys(row, ("at", "layout", "title", "panel", "transition", "focus"), f"shots[{i}]")
    marks = [frames(row.get("at")) for row in items] + [body]
    require(marks[0] == 0, "First shot must start at 0 / 首镜从 0 开始")
    result = []
    for i, row in enumerate(items):
        a, b = marks[i], marks[i + 1]
        require(a < b, f"shots[{i}] order or duration / 请按成片时间递增，末镜需早于正文结尾")
        mode = row.get("layout")
        require(mode in LAYOUTS, f"shots[{i}] layout must be one of {LAYOUTS}")
        transition = frames(row.get("transition", 0))
        if transition:
            require(
                i
                and 2 <= transition <= b - a
                and {result[-1].layout, mode} <= {"circle", "full", "split"}
                and result[-1].layout != mode,
                f"shots[{i}] transition needs two different host layouts and 2..{b - a} frames",
            )
        if mode == "full":
            require("panel" not in row, "Full presenter cannot have a panel")
            panel = {}
        else:
            panel = prepare(row.get("panel"), root, b - a)
        title = label(row.get("title", f"{i + 1:02d} · {mode}"), f"shots[{i}].title", 72)
        result.append(
            Shot(a, b, mode, title, panel, transition, point(row.get("focus", focus), "focus"))
        )
    return result


def load(path):
    path = Path(path).resolve()
    root = path.parent
    spec = read_json(path)
    keys(
        spec,
        (
            "version",
            "title",
            "source",
            "cuts",
            "shots",
            "theme",
            "brand",
            "focus",
            "crop",
            "flip",
            "gain_db",
            "srt",
            "srt_basis",
            "outro",
        ),
        "project",
    )
    require(
        type(spec.get("version")) is int and spec["version"] == 1,
        "Expected version 1 / 不会自动改写其他版本的工程",
    )
    title = label(spec.get("title"), "title")
    brand = label(spec.get("brand", "AFENG CUT"), "brand", 24)
    theme = load_theme(spec.get("theme", "ivory"), root)
    source = None
    if spec.get("source") == "@studio":
        meta = media.Info(60 * FPS, 1920, 1080, False)
        require(
            not spec.get("flip") and "crop" not in spec, "crop / flip apply to camera files only"
        )
    else:
        source = local(root, spec.get("source"), media.DEMUX)
        meta = media.info(source)
    cuts = cuts_for(spec.get("cuts", [[0, f"{meta.frames}f"]]), meta.frames)
    body = sum(b - a for a, b in cuts)
    focus = point(spec.get("focus", [0.5, 0.45]), "focus")
    shots = shots_for(spec.get("shots"), body, root, focus)
    crop = point(spec.get("crop", [0.5, 0.5]), "crop")
    flip = spec.get("flip", False)
    require(type(flip) is bool, "flip must be true or false")
    gain = number(spec.get("gain_db", 0), -36, 12, "gain_db")
    cues = []
    if "srt" in spec:
        file = local(root, spec["srt"], {".srt"})
        cues = captions.parse(file.read_text(encoding="utf-8-sig"))
    cues, clipped = captions.conform(cues, cuts, spec.get("srt_basis", "output"))
    require("srt" not in spec or cues, "No subtitles remain / 剪辑后无字幕，请检查字幕时间基准")
    outro = local(root, spec["outro"], media.DEMUX) if "outro" in spec else None
    tail = media.info(outro) if outro else None
    return Plan(
        title, source, meta, cuts, shots, theme, brand, crop, flip, gain, cues, clipped, outro, tail
    )
