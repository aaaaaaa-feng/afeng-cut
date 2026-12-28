"""Optional local whisper.cpp transcription. No network calls, credentials or bundled weights."""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from . import media
from .captions import Cue
from .common import FPS, read_json, require


def recognize(path, model, lang="zh", prompt=None, window=None):
    exe = shutil.which("whisper-cli")
    require(exe, "Use local whisper-cli or provide --srt / 需要本机 whisper-cli 或现成字幕")
    model = Path(model).expanduser().resolve()
    require(
        model.suffix == ".bin" and model.is_file(), "Need a local GGML .bin model / 需本地模型文件"
    )
    require(re.fullmatch("[a-z]{2,3}|auto", lang), "Use a language code like zh, en or auto")
    meta = media.info(path)
    require(meta.audio, "Input has no speech track / 原片没有音轨")
    start, end = window or (0, meta.frames)
    require(0 <= start < end <= meta.frames, "ASR range outside source")
    with tempfile.TemporaryDirectory(prefix="afeng-speech-") as folder:
        wav = Path(folder) / "mono.wav"
        # A time-zero audio track keeps captions aligned even if the phone started audio late.
        media.invoke(
            [
                *media.FF,
                *media.infile(path, start),
                "-map",
                "0:a:0",
                "-vn",
                "-af",
                f"aresample=16000:async=1:first_pts=0,atrim=end_sample={round((end - start) * 16000 / FPS)}",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(wav),
            ]
        )
        dest = Path(folder) / "speech"
        argv = [
            exe,
            "-m",
            str(model),
            "-l",
            lang,
            "-t",
            "2",
            "-ml",
            "18" if lang == "zh" else "38",
            "-sow",
            "-ojf",
            "-of",
            str(dest),
        ]
        if prompt:
            argv.extend(["--prompt", prompt])
        media.invoke([*argv, "-f", str(wav)])
        rows = read_json(dest.with_suffix(".json"))["transcription"]
    cues = []
    for i, s in enumerate(rows, 1):
        line = " ".join(s["text"].split()).replace("**", "")
        a = max(cues[-1].stop if cues else start, start + round(s["offsets"]["from"] * FPS / 1000))
        b = min(end, start + round(s["offsets"]["to"] * FPS / 1000))
        if line and b > a:
            cues.append(Cue(a, b, (line,), i))
    require(cues, "Whisper returned no usable cues / 没有可用的转写片段")
    return cues
