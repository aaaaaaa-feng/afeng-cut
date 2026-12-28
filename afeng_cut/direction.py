"""Non-destructive, deterministic edits and opt-in style memory. No online model calls."""

from __future__ import annotations

import os
from bisect import bisect_right
from copy import deepcopy
from pathlib import Path
from statistics import median

from . import media, plan, stage
from .common import FPS, LAYOUTS, dump, frames, keys, label, number, read_json, require, write_new

DEFAULT = {
    "version": 1,
    "theme": "ivory",
    "full_percent": 20,
    "shot_seconds": 5.0,
    "cycle": ["circle", "split", "broll", "circle"],
    "transition_frames": 14,
}


def profile(data):
    keys(data, (*DEFAULT, "brand"), "profile")
    values = {**DEFAULT, **data}
    require(type(values["version"]) is int and values["version"] == 1, "Profile version must be 1")
    require(values["theme"] in ("ivory", "midnight"), "Profile requires a portable built-in theme")
    number(values["full_percent"], 0, 100, "full_percent")
    number(values["shot_seconds"], 2, 15, "shot_seconds")
    number(values["transition_frames"], 0, 40, "transition_frames")
    require(
        type(values["transition_frames"]) is int and values["transition_frames"] != 1,
        "transition_frames must be zero or 2..40",
    )
    cycle = values["cycle"]
    require(
        isinstance(cycle, list)
        and 1 <= len(cycle) <= 24
        and all(k in ("circle", "split", "broll", "wide") for k in cycle),
        "cycle must contain 1..24 supported panel layouts",
    )
    if "brand" in values:
        label(values["brand"], "profile.brand", 24)
    return values


def extract(path, keep_brand=False):
    """Copy only portable pacing and layout statistics. Never speech or file names."""
    project = plan.load(path)
    theme = read_json(path).get("theme", "ivory")
    require(
        theme in ("ivory", "midnight"),
        "Custom theme cannot be stored as an external file reference",
    )
    full = sum(s.stop - s.start for s in project.shots if s.layout == "full")
    cycle = [s.layout for s in project.shots if s.layout != "full"][:24]
    widths = [s.transition for s in project.shots if s.transition]
    cadence = median([(s.stop - s.start) / FPS for s in project.shots])
    result = {
        "version": 1,
        "theme": theme,
        "full_percent": round(100 * full / project.body, 2),
        "cycle": cycle or DEFAULT["cycle"],
        "shot_seconds": round(max(2, min(15, cadence)), 2),
        "transition_frames": min(40, round(median(widths))) if widths else 0,
    }
    if keep_brand:
        result["brand"] = project.brand
    return profile(result)


def remember(project, dest, confirmed=False, keep_brand=False):
    recipe = extract(project, keep_brand)
    if dest:
        require(confirmed, "Review the profile, then use --confirmed to save / 确认采用后再保存")
        write_new(dest, dump(recipe))
    return recipe


def relpath(path, root):
    return os.path.relpath(Path(path).resolve(), Path(root).resolve())


def relocate(spec, old, new):
    for k in ("source", "srt", "outro", "theme"):
        if k in spec and spec[k] not in (
            ("@studio",) if k == "source" else ("ivory", "midnight") if k == "theme" else ()
        ):
            spec[k] = relpath(old / spec[k], new)
    for s in spec["shots"]:
        if s.get("panel", {}).get("kind") == "media":
            p = s["panel"]
            p["path"] = relpath(old / p["path"], new)


def clean_transitions(rows, end):
    prev = None
    for i, s in enumerate(rows):
        if "transition" in s:
            length = (
                frames(rows[i + 1]["at"]) - frames(s["at"])
                if i + 1 < len(rows)
                else end - frames(s["at"])
            )
            if (
                prev == s["layout"]
                or not {prev, s["layout"]} <= {"full", "circle", "split"}
                or frames(s["transition"]) > length
            ):
                s.pop("transition")
        prev = s["layout"]


def slice_shot(row, at):
    new = deepcopy(row)
    delta = at - frames(row["at"])
    if delta:
        new.pop("transition", None)
        new["at"] = f"{at}f"
        p = new.get("panel", {})
        if p.get("kind") == "media" and Path(p["path"]).suffix.lower() in media.DEMUX:
            p["start"] = f"{frames(p.get('start', 0)) + delta}f"
    return new


def patch_layout(spec, total, at, until, layout, panel=None):
    """With --at alone, revise its whole shot. With --until, edit exactly [at,until)."""
    rows = spec["shots"]
    times = [frames(s["at"]) for s in rows] + [total]
    n = frames(at)
    require(0 <= n < total, "Outside body / 修改时间超出正文")
    index = bisect_right(times, n) - 1
    a, b = (times[index], times[index + 1]) if until is None else (n, frames(until))
    require(a < b <= total, "Invalid revision interval / 修改区间无效")
    require(layout in LAYOUTS, "Select a layout / 请选择景别")
    selected = slice_shot(rows[index], a)
    selected["layout"] = layout
    if layout == "full":
        require(panel is None, "Full layout hides its panel. Omit --panel.")
        selected.pop("panel", None)
    elif panel is not None:
        selected["panel"] = deepcopy(panel)
    else:
        require(
            "panel" in selected and b <= times[index + 1],
            "Supply --panel for a new panel / 请给出演示内容",
        )
    if a != times[index] or b != times[index + 1]:
        selected.pop("transition", None)
    result = [deepcopy(s) for s in rows if frames(s["at"]) < a]
    result.append(selected)
    if b not in times:
        result.append(slice_shot(rows[bisect_right(times, b) - 1], b))
    result.extend(deepcopy(s) for s in rows if frames(s["at"]) >= b)
    spec["shots"] = result
    clean_transitions(result, total)
    return a, b


def grow_host(spec, project, percent):
    """Prefer extending an adjacent reveal. No media or pure B-roll is silently discarded."""
    number(percent, 0, 100, "percent")
    old = sum(s.stop - s.start for s in project.shots if s.layout == "full")
    remaining = round(project.body * percent / 100) - old
    require(remaining > 0, "Choose a larger share or change a specific shot / 该比例未增加真人")
    changes = []
    options = []
    for i, s in enumerate(project.shots):
        if s.layout not in ("circle", "split") or s.panel["kind"] == "media":
            continue
        next_full = i + 1 < len(project.shots) and project.shots[i + 1].layout == "full"
        prev_full = i > 0 and project.shots[i - 1].layout == "full"
        options.append((not (prev_full or next_full), -(s.stop - s.start), i, next_full, prev_full))
    for _, _, i, tail, head in sorted(options):
        s = project.shots[i]
        room = s.stop - s.start - max(30, s.transition + 15)
        take = min(room, remaining)
        if take <= 0 or (take < 18 and not (head or tail)):
            continue
        a = s.stop - take if tail else s.start
        b = a + take
        patch_layout(spec, project.body, f"{a}f", f"{b}f", "full")
        changes.append([a, b])
        remaining -= take
        if not remaining:
            break
    require(not remaining, "Not enough explanatory shots / 需保留演示或实拍，请按镜头修改")
    return sorted(changes)


def revise(
    path,
    target,
    *,
    at=None,
    until=None,
    layout=None,
    panel_file=None,
    percent=None,
    theme=None,
    brand=None,
    focus=None,
):
    """Write an independent JSON version. The renderer never modifies its input plan."""
    import tempfile

    path = Path(path).resolve()
    target = Path(target).absolute()
    project = plan.load(path)
    doc = read_json(path)
    before = deepcopy(doc)
    changes = []
    require(not (at is not None and percent is not None), "Choose --at or --full-percent")
    require((at is None) == (layout is None), "Use --at together with --layout")
    if at is not None:
        data = read_json(panel_file) if panel_file is not None else None
        if isinstance(data, dict) and data.get("kind") == "media" and "path" in data:
            data["path"] = relpath(Path(panel_file).resolve().parent / data["path"], path.parent)
        changes.append(list(patch_layout(doc, project.body, at, until, layout, data)))
    else:
        require(until is None and panel_file is None, "--until or --panel needs --at")
    if percent is not None:
        changes = grow_host(doc, project, percent)
    if theme is not None:
        doc["theme"] = theme if theme in ("ivory", "midnight") else relpath(theme, path.parent)
    if brand is not None:
        doc["brand"] = brand
    if focus is not None:
        doc["focus"] = list(focus)
    require(before != doc, "No effective changes / 分镜没有变化")
    relocate(doc, path.parent, target.parent)
    require(target.suffix.lower() == ".json", "Output must be JSON")
    target.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(
        prefix=".check-",
        suffix=".json",
        dir=target.parent,
        mode="w",
        encoding="utf-8",
        delete=False,
    ) as tmp:
        tmp.write(dump(doc))
    try:
        after = plan.load(Path(tmp.name))
        stage.preflight(after)
        require(
            (
                project.source,
                project.cuts,
                project.captions,
                project.outro,
                project.total,
                project.gain,
            )
            == (after.source, after.cuts, after.captions, after.outro, after.total, after.gain),
            "Timeline changed unexpectedly",
        )
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    write_new(target, dump(doc))
    return {
        "intervals_frames": changes,
        "clock_locked": True,
        "before": project.summary(),
        "after": after.summary(),
    }


def read_notes(folder, path):
    """Parse review comments as data only. Never execute their text."""
    from .common import checksum

    folder = Path(folder)
    doc = read_json(path)
    keys(doc, ("sha256", "fps", "notes"), "notes")
    qa = read_json(folder / "qa.json")
    require(
        doc.get("sha256") == qa["sha256"] == checksum(folder / "movie.mp4")
        and doc.get("fps") == FPS,
        "Review refers to another version / 意见与视频版本不匹配",
    )
    require(isinstance(doc.get("notes"), list), "Invalid notes")
    out = []
    for item in doc["notes"]:
        keys(item, ("frame", "note"), "review note")
        at = item.get("frame")
        require(type(at) is int and 0 <= at < qa["frames"], "Invalid note time / 意见时间出界")
        chapter = next(c for c in qa["chapters"] if c["at"] <= at < c["stop"])
        out.append({"frame": at, "chapter": chapter, "note": label(item.get("note"), "note", 360)})
    return out
