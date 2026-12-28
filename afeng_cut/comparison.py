"""Build a portable local A/B review without copying or re-encoding either file."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from urllib.parse import quote

from . import export
from .common import ASSETS, FPS, frames, read_json, require, write_new


def audio_ranges(path):
    with (path / "edit.csv").open(encoding="utf-8", newline="") as f:
        return [row for row in csv.DictReader(f) if row["track"] in ("voice", "outro")]


def timeline(a, b):
    """Align chapters even if a revision inserted a new cut between two existing ones."""
    require(
        a["frames"] == b["frames"] and a["fps"] == b["fps"] == FPS,
        "Versions differ in length / 两版帧数不同",
    )
    require(a["audio_sha256"] == b["audio_sha256"], "Audio differs / 两版音轨不同")
    require(
        a["sidecars"].get("subtitles.srt") == b["sidecars"].get("subtitles.srt"),
        "Captions differ / 两版字幕不同",
    )
    rows = []
    i = j = 0
    cursor = 0
    while cursor < a["frames"]:
        require(i < len(a["chapters"]) and j < len(b["chapters"]), "Incomplete chapter list")
        x = a["chapters"][i]
        y = b["chapters"][j]
        stop = min(x["stop"], y["stop"])
        require(max(x["at"], y["at"]) == cursor < stop <= a["frames"], "Invalid chapter timing")
        rows.append(
            {
                "at": cursor,
                "stop": stop,
                "title": x["title"],
                "a": x["layout"],
                "b": y["layout"],
                "changed": x["layout"] != y["layout"],
            }
        )
        i += int(stop == x["stop"])
        j += int(stop == y["stop"])
        cursor = stop
    return rows


def create(first, second, out, at=None):
    out = Path(out).absolute()
    require(
        out.suffix.lower() == ".html" and not out.exists() and not out.is_symlink(),
        "Choose a new .html path / 请选择一个新的 HTML 文件",
    )
    dirs = [Path(p).resolve() for p in (first, second)]
    require(dirs[0] != dirs[1], "Choose two different versions / 请选择两个版本")
    reports = []
    for p in dirs:
        actual = export.check_bundle(p)
        report = read_json(p / "qa.json")
        require(actual["audio_sha256"] == report["audio_sha256"], "Audio digest mismatch")
        reports.append(report)
    require(audio_ranges(dirs[0]) == audio_ranges(dirs[1]), "Voice ranges differ / 原声剪点不同")
    rows = timeline(*reports)
    default = next((r for r in rows if r["changed"]), rows[0])
    start = frames(at) if at is not None else (default["at"] + default["stop"]) // 2
    require(0 <= start < reports[0]["frames"], "Start frame is out of range")
    # Only paths relative to the HTML page are stored. Quote reserved URL characters.
    urls = [
        quote(Path(os.path.relpath(p, out.parent.resolve())).as_posix(), safe="/") for p in dirs
    ]
    payload = {
        "rows": rows,
        "folders": urls,
        "frames": reports[0]["frames"],
        "fps": FPS,
        "title": reports[0]["project"]["title"],
        "start": start,
        "captions": reports[0]["project"]["captions"],
        "studio": all(not item["project"]["source_audio"] for item in reports),
    }
    data = (
        json.dumps(payload, ensure_ascii=True)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    page = (ASSETS / "compare.html").read_text(encoding="utf-8")
    write_new(out, page.replace("/*AFENG_VERSIONS*/", data))
    return {
        "page": str(out),
        "at": start,
        "compared_frames": reports[0]["frames"],
        "visual_ranges": [[r["at"], r["stop"]] for r in rows if r["changed"]],
    }
