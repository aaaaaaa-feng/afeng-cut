"""Local review bundle. A failed render never replaces a prior edit."""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess as sp
import tempfile
from contextlib import closing, contextmanager
from io import StringIO
from pathlib import Path

from PIL import Image, ImageDraw

from . import __version__, captions, media, stage
from .common import ASSETS, FPS, RATE, SIZES, checksum, clock, dump, require, write_new
from .graphics import R, WordWall, font


@contextmanager
def new_folder(target):
    """Make the target visible only after success. Never reuse an output path."""
    target = Path(target).absolute()
    require(
        not target.exists() and not target.is_symlink(),
        f"Output exists / 输出已存在，请选择新版本 {target}",
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".afeng-", dir=target.parent) as path:
        temp = Path(path)
        yield temp
        require(not target.exists() and not target.is_symlink(), "Output appeared while rendering")
        # Each operation owns its own temp folder, even if two operations use the same parent.
        os.rename(temp, target)


def resolution(size):
    require(size in SIZES, f"Use one of {SIZES}")
    return size * 16 // 9, size


def verify(movie, count=None, size=None, with_audio=True):
    movie = Path(movie)
    data = media.probe(movie)
    videos = [s for s in data["streams"] if s["codec_type"] == "video"]
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    require(
        len(videos) == 1 and len(audio) == int(with_audio), "Track count mismatch / 音视频轨数异常"
    )
    v = videos[0]
    require(
        v["codec_name"] == "h264"
        and v["avg_frame_rate"] == "30/1"
        and v["pix_fmt"] == "yuv420p"
        and v["width"] * 9 == v["height"] * 16
        and v.get("color_space") == "bt709"
        and v.get("color_primaries") == "bt709"
        and v.get("color_transfer") == "bt709"
        and v.get("color_range") == "tv",
        "Video format mismatch / 画幅或编码异常",
    )
    require(size is None or v["height"] == size, "Resolution mismatch")
    total = int(v["nb_frames"])
    require(
        (count is None or total == count) and abs(float(v["duration"]) - total / FPS) < 0.001,
        "Frame count does not match the edit / 成片帧数不符",
    )
    require(abs(float(v["start_time"])) < 0.001, "Unexpected start time")
    af = []
    if with_audio:
        a = audio[0]
        require(
            a["codec_name"] == "aac" and int(a["sample_rate"]) == RATE and a["channels"] == 2,
            "Expected stereo 48 kHz AAC",
        )
        require(
            abs(float(a["duration"]) - total / FPS) < 0.023 and abs(float(a["start_time"])) < 0.001,
            "Audio drift / 声音起点或时长异常",
        )
        af = ["-map", "0:a:0", "-af", "ebur128=peak=true:framelog=verbose"]
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-xerror",
        "-nostats",
        "-v",
        "info",
        "-threads",
        "1",
        *media.infile(movie),
        "-filter_threads",
        "1",
        "-map",
        "0:v:0",
        "-vf",
        "blackdetect=d=0.1:pix_th=0.08,freezedetect=n=-55dB:d=1.5",
        "-fps_mode:v",
        "passthrough",
        *af,
        "-progress",
        "pipe:1",
        "-f",
        "null",
        "-",
    ]
    res = sp.run(cmd, capture_output=True, stdin=sp.DEVNULL, check=False)
    log = res.stderr.decode("utf-8", "replace")
    counted = re.findall(rb"frame=\s*(\d+)", res.stdout)
    require(
        not res.returncode and counted and int(counted[-1]) == total,
        "Incomplete decode / 全长解码失败\n" + log[-450:],
    )
    out = {
        "frames": total,
        "decoded": int(counted[-1]),
        "width": v["width"],
        "height": v["height"],
        "seconds": round(total / FPS, 6),
        "fps": FPS,
        "video": "H.264 / BT.709 / yuv420p",
        "audio": "AAC / 48000 / stereo" if audio else None,
        "bytes": movie.stat().st_size,
        "sha256": checksum(movie),
        "black_starts": re.findall(r"black_start:([.\d]+)", log),
        "freeze_starts": re.findall(r"freeze_start: ([.\d]+)", log),
    }
    if audio:
        out["audio_sha256"] = (
            media.invoke(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    *media.infile(movie),
                    "-map",
                    "0:a:0",
                    "-c",
                    "copy",
                    "-f",
                    "hash",
                    "-hash",
                    "sha256",
                    "pipe:1",
                ]
            )
            .decode()
            .strip()
            .split("=")[-1]
        )
        out["audio_duration_sec"] = float(a["duration"])
        for key, pattern in [("true_peak_db", r"Peak:\s+(\S+) dBFS"), ("lufs", r"I:\s+(\S+) LUFS")]:
            value = re.findall(pattern, log)
            out[key] = value[-1] if value else None
    return out


def build_edl(plan):
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "track",
            "order",
            "src_in_frame",
            "src_out_exclusive",
            "in_frame",
            "out_exclusive",
            "in_time",
            "out_time",
            "layout",
        ]
    )
    offset = 0
    for i, (start, stop) in enumerate(plan.cuts):
        end = offset + stop - start
        writer.writerow(
            ["voice", i + 1, start, stop, offset, end, clock(offset), clock(end), "source"]
        )
        offset = end
    for i, s in enumerate(plan.shots):
        writer.writerow(
            ["shot", i + 1, "", "", s.start, s.stop, clock(s.start), clock(s.stop), s.layout]
        )
    if plan.tail:
        writer.writerow(
            [
                "outro",
                1,
                0,
                plan.tail.frames,
                offset,
                plan.total,
                clock(offset),
                clock(plan.total),
                "wide",
            ]
        )
    return buf.getvalue()


def review(plan, out, report):
    chapters = [
        {
            "at": s.start,
            "stop": s.stop,
            "title": s.title,
            "layout": s.layout,
            "kind": s.panel.get("kind", "host"),
        }
        for s in plan.shots
    ]
    if plan.tail:
        chapters.append(
            {
                "at": plan.body,
                "stop": plan.total,
                "title": "片尾",
                "layout": "outro",
                "kind": "outro",
            }
        )
    payload = {
        "chapters": chapters,
        "sha256": report["sha256"],
        "fps": FPS,
        "title": plan.title,
        "frames": plan.total,
        "subtitles": len(plan.captions),
        "studio": plan.source is None,
    }
    # Free text is treated as data in the review DOM. No untrusted HTML or network calls.
    safe = (
        json.dumps(payload, ensure_ascii=True)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    page = (ASSETS / "review.html").read_text(encoding="utf-8")
    page = page.replace("/*AFENG_DATA*/", safe)
    write_new(out / "review.html", page)
    return chapters


def samples(movie, plan, out):
    indices = [
        s.start + min(s.stop - s.start - 1, max(s.transition, round((s.stop - s.start) * 0.65)))
        for s in plan.shots
    ]
    if plan.tail:
        indices.append(plan.body + plan.tail.frames // 2)
    if len(indices) > 12:
        indices = [indices[round(i * (len(indices) - 1) / 11)] for i in range(12)]
    ids = sorted(set(indices))
    expr = "+".join(f"eq(n\\,{n})" for n in ids)
    w, h = 512, 288
    data = media.invoke(
        [
            *media.FF,
            "-threads",
            "1",
            *media.infile(movie),
            "-an",
            "-vf",
            f"select={expr},scale={w}:{h},format=rgb24",
            "-fps_mode",
            "passthrough",
            "-c:v",
            "rawvideo",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    size = w * h * 3
    require(len(data) == len(ids) * size, "Missing samples / 抽帧缺失")
    cols = 3 if len(ids) > 6 else min(2, len(ids))
    sheet = Image.new("RGB", (w * cols, (h + 35) * ((len(ids) + cols - 1) // cols)), "#111B2A")
    for i, n in enumerate(ids):
        x = (i % cols) * w
        y = (i // cols) * (h + 35)
        im = Image.frombytes("RGB", (w, h), data[i * size : (i + 1) * size])
        sheet.paste(im, (x, y))
        ImageDraw.Draw(sheet).text(
            (x + 14, y + h + 6), clock(n).replace(",", "."), fill="#EDF3FF", font=font(18, 2)
        )
    sheet.save(out / "frames.jpg", quality=94, subsampling=0)
    media.invoke(
        [
            *media.FF,
            "-n",
            "-threads",
            "1",
            *media.infile(movie),
            "-an",
            "-frames:v",
            "1",
            "-vf",
            "scale=1280:720",
            "-update",
            "1",
            "-q:v",
            "2",
            "-threads",
            "1",
            str(out / "poster.jpg"),
        ]
    )
    return ids


def render_into(plan, out, size, progress=None):
    """Inside new_folder, keep private sound buffers out of the final directory."""
    out.mkdir(exist_ok=True)
    shape = resolution(size)
    readiness = stage.preflight(plan)
    movie = out / "movie.mp4"
    if progress:
        progress(f"{plan.total} frames · {shape[0]}×{shape[1]} · {len(plan.shots)} shots")
    count = 0
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        audio = Path(tmp) / "mix.s16"
        media.audio_master(plan, audio)
        with (
            media.encoder(movie, shape, audio) as send,
            closing(stage.frame_stream(plan)) as images,
        ):
            for count, im in enumerate(images, 1):
                send(im if shape == im.size else im.resize(shape, R.LANCZOS))
                if progress and (count % 300 == 0 or count == plan.total):
                    progress(f"{count}/{plan.total}")
    require(count == plan.total, "Unexpected number of frames / 渲染长度不符")
    report = verify(movie, plan.total, size)
    report.update(
        version=__version__,
        project=plan.summary(),
        preflight=readiness,
        review="Check speech, cuts, subtitles and appropriateness of imagery before publishing.",
    )
    write_new(out / "edit.csv", build_edl(plan))
    if plan.captions:
        write_new(out / "subtitles.srt", captions.serialize(plan.captions))
    report["sampled_frames"] = samples(movie, plan, out)
    report["chapters"] = review(plan, out, report)
    report["sidecars"] = {
        p.name: checksum(p) for p in sorted(out.iterdir()) if p.is_file() and p != movie
    }
    write_new(out / "qa.json", dump(report))
    return report


def check_bundle(out):
    from .common import read_json

    report = read_json(out / "qa.json")
    actual = verify(out / "movie.mp4", report["frames"], report["height"])
    require(report["sha256"] == actual["sha256"], "Edited movie differs / 视频与记录不一致")
    expected = {"review.html", "edit.csv", "frames.jpg", "poster.jpg"}
    if report["project"]["captions"]:
        expected.add("subtitles.srt")
    require(set(report["sidecars"]) == expected, "Check sidecar manifest / 附件清单不一致")
    for name in expected:
        require(
            checksum(out / name) == report["sidecars"][name], f"Changed sidecar / 附件已变更 {name}"
        )
    return actual


def background(theme, brand, out, seconds, size):
    from .common import frames

    shape = resolution(size)
    wall = WordWall(theme, brand)
    count = (
        frames(seconds)
        if seconds is not None
        else max(FPS, round(wall.period * FPS / (wall.speed or 13.9)))
    )
    require(count >= FPS, "At least one second for the background")
    with new_folder(out) as temp:
        dest = temp / "background.mp4"
        with media.encoder(dest, shape) as send:
            for n in range(count):
                pic = wall.frame(n, count)
                send(pic if pic.size == shape else pic.resize(shape, R.LANCZOS))
        report = verify(dest, count, size, False)
        write_new(temp / "qa.json", dump(report))
        return report
