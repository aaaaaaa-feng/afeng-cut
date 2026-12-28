"""Timebase, file access and input invariants shared by authoring and rendering."""

from __future__ import annotations

import hashlib
import json
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

FPS = 30
RATE = 48000
SPF = RATE // FPS
ASSETS = Path(__file__).resolve().parent
SIZES = (360, 540, 720, 1080)
LAYOUTS = ("full", "circle", "split", "broll", "wide")


class CutError(ValueError):
    """An input or export error with a user-facing diagnostic."""


def require(ok, message):
    if not ok:
        raise CutError(message)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"Duplicate key / 重复字段 {k!r}")
        result[k] = v
    return result


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except json.JSONDecodeError as exc:
        raise CutError(
            f"{Path(path).name} line {exc.lineno} column {exc.colno} / JSON 格式有误"
        ) from exc


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def write_new(path, text):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(text)


def checksum(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def keys(obj, allowed, where):
    require(isinstance(obj, dict), f"{where} must be an object / 需要对象")
    extras = sorted(set(obj) - set(allowed))
    require(not extras, f"{where} unknown / 未知字段 {extras}")


def label(value, name, limit=90):
    require(
        isinstance(value, str)
        and value.strip()
        and len(value) <= limit
        and all(c.isprintable() or c == "\u3000" for c in value),
        f"{name} needs one line (1..{limit}) / 需为单行文字",
    )
    return value.strip()


def number(n, lo, hi, name):
    require(
        type(n) in (int, float) and math.isfinite(n) and lo <= n <= hi,
        f"{name} must be between {lo} and {hi}",
    )
    return n


def frames(value):
    """Seconds, MM:SS[.sss], HH:MM:SS[.sss], or exact frames like '75f'."""
    text = str(value).strip()
    if re.fullmatch(r"[0-9]+f", text):
        return int(text[:-1])
    parts = text.split(":")
    require(
        1 <= len(parts) <= 3
        and all(re.fullmatch("[0-9]+", part) for part in parts[:-1])
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", parts[-1]),
        f"Invalid time / 时间有误 {text!r}",
    )
    total = Decimal(0)
    try:
        for i, part in enumerate(parts):
            seconds = Decimal(part)
            require(i == 0 or seconds < 60, f"Invalid time / 时间有误 {text!r}")
            total = total * 60 + seconds
        return int((total * FPS).quantize(1, rounding=ROUND_HALF_UP))
    except InvalidOperation as exc:
        raise CutError(f"Invalid time {text!r}") from exc


def local(root, value, suffixes):
    require(
        isinstance(value, str) and value and "\x00" not in value and "://" not in value,
        "Supply a local file / 请指定本地文件",
    )
    path = (root / value).resolve()
    require(
        path.suffix.lower() in suffixes and path.is_file(),
        f"Missing or unsupported local file / 请检查本地文件 {value}",
    )
    return path


def clock(n):
    ms = (1000 * n + FPS // 2) // FPS
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
