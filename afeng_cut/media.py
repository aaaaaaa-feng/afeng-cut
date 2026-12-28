"""Small, local-file-only FFmpeg bridge. No shell, services or download step."""

from __future__ import annotations

import json
import re
import shutil
import subprocess as sp
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass

from PIL import Image

from .common import FPS, RATE, SPF, CutError, require

DEMUX = {".mp4": "mov", ".mov": "mov", ".m4v": "mov", ".mkv": "matroska", ".webm": "matroska"}
STILLS = {".png", ".jpg", ".jpeg", ".webp"}
FF = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-filter_threads", "1"]


@dataclass(frozen=True)
class Info:
    frames: int
    width: int
    height: int
    audio: bool
    offset: float = 0.0


def invoke(args, output=sp.PIPE):
    try:
        p = sp.run(args, stdin=sp.DEVNULL, stdout=output, stderr=sp.PIPE, check=False)
    except FileNotFoundError as exc:
        raise CutError(f"Missing {args[0]} / 缺少工具，请运行 doctor") from exc
    if p.returncode:
        raise CutError(f"{args[0]} failed\n" + p.stderr.decode("utf-8", "replace")[-1500:])
    return p.stdout


def tools():
    for name in ("ffmpeg", "ffprobe"):
        require(shutil.which(name), f"{name} not on PATH / 请安装 FFmpeg 并配置 PATH")
    encoders = invoke(["ffmpeg", "-hide_banner", "-encoders"]).decode()
    for codec in ("libx264", "aac"):
        require(re.search(r"\s" + codec + r"\s", encoders), f"FFmpeg needs {codec}")
    return invoke(["ffmpeg", "-version"]).decode().splitlines()[0]


def infile(path, start=0):
    fmt = DEMUX.get(path.suffix.lower())
    require(fmt, f"Unsupported movie / 不支持此视频格式 {path.name}")
    seek = ["-ss", f"{start / FPS:.9f}"] if start else []
    return [*seek, "-protocol_whitelist", "file", "-f", fmt, "-i", str(path.resolve())]


def probe(path):
    data = invoke(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", *infile(path)]
    )
    return json.loads(data)


def info(path):
    data = probe(path)
    v = next(
        (
            s
            for s in data["streams"]
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    require(v and v.get("width") and v.get("height"), f"Missing video track / 无画面 {path.name}")
    require(
        v.get("color_transfer") not in {"smpte2084", "arib-std-b67"},
        f"Convert HDR to SDR before editing / 请先转 SDR {path.name}",
    )
    seconds = float(v.get("duration") or data["format"].get("duration") or 0)
    count = int(seconds * FPS + 0.5)
    require(count > 0, f"Unknown duration / 无法读取时长 {path.name}")
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    shift = float(a.get("start_time", 0)) - float(v.get("start_time", 0)) if a else 0.0
    return Info(count, int(v["width"]), int(v["height"]), bool(a), round(shift, 6))


def clock_audio(stream, path, start, length, has_audio, fade_in=False, fade_out=False, gain=0):
    """Render one 48 kHz stereo s16 region. Exactly 1600 samples per picture frame."""
    n = length * SPF
    before = stream.tell()
    if not has_audio:
        block = bytes(4 * RATE)
        for _ in range(n // RATE):
            stream.write(block)
        stream.write(bytes(n % RATE * 4))
    else:
        af = [
            "aresample=48000:async=1:first_pts=0",
            f"apad=whole_len={n}",
            f"atrim=end_sample={n}",
            f"volume={gain}dB",
        ]
        if fade_in:
            af.append("afade=t=in:ss=0:ns=144")
        if fade_out:
            af.append(f"afade=t=out:ss={n - 144}:ns=144")
        stream.flush()
        invoke(
            [
                *FF,
                "-threads",
                "1",
                *infile(path, start),
                "-map",
                "0:a:0",
                "-vn",
                "-af",
                ",".join(af),
                "-ar",
                str(RATE),
                "-ac",
                "2",
                "-f",
                "s16le",
                "pipe:1",
            ],
            stream,
        )
    require(
        stream.tell() - before == n * 4, f"Audio sample count differs / 原声样本数不符 {start}f"
    )


def audio_master(plan, target):
    with target.open("xb") as out:
        for i, (a, b) in enumerate(plan.cuts):
            clock_audio(
                out,
                plan.source,
                a,
                b - a,
                plan.info.audio,
                i > 0 and plan.cuts[i - 1][1] != a,
                i + 1 < len(plan.cuts) and plan.cuts[i + 1][0] != b,
                plan.gain,
            )
        if plan.outro:
            clock_audio(out, plan.outro, 0, plan.tail.frames, plan.tail.audio)
    require(target.stat().st_size == plan.total * SPF * 4, "Internal PCM length mismatch")


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=4)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()


def diagnostic(log):
    log.seek(0)
    return log.read().decode("utf-8", "replace")[-900:]


@contextmanager
def video(path, start, count, size, anchor=(0.5, 0.5), flip=False, fit="cover"):
    """FFmpeg handles rotation and VFR before cropping. The frame clock is shared by all layouts."""
    w, h = size
    x, y = anchor
    center = [
        f"scale={w}:{h}:force_original_aspect_ratio=increase",
        f"crop={w}:{h}:(iw-ow)*{x}:(ih-oh)*{y}",
    ]
    if fit == "contain":
        center = [
            f"scale={w}:{h}:force_original_aspect_ratio=decrease",
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x101928",
        ]
    vf = [f"fps={FPS}:start_time=0:round=near", *center, "setsar=1"]
    if flip:
        vf.append("hflip")
    vf += ["format=rgb24"]
    # A final source frame may cover a fractional CFR boundary, particularly in VFR clips.
    vf.append("tpad=stop_mode=clone:stop=1")
    with tempfile.TemporaryFile() as log:
        p = sp.Popen(
            [
                *FF,
                "-threads",
                "1",
                *infile(path, start),
                "-map",
                "0:V:0",
                "-an",
                "-vf",
                ",".join(vf),
                "-frames:v",
                str(count),
                "-c:v",
                "rawvideo",
                "-threads",
                "1",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            stdin=sp.DEVNULL,
            stdout=sp.PIPE,
            stderr=log,
        )
        consumed = 0

        def read():
            nonlocal consumed
            require(consumed < count, "Too many frames requested")
            data = p.stdout.read(w * h * 3)
            if len(data) != w * h * 3:
                raise CutError(f"{path.name} ended at frame {start + consumed}\n{diagnostic(log)}")
            consumed += 1
            return Image.frombytes("RGB", size, data)

        try:
            yield read
            if consumed == count:
                require(p.wait() == 0, f"Video decode failed {path.name}\n{diagnostic(log)}")
        finally:
            p.stdout.close()
            stop(p)


@contextmanager
def encoder(path, size, audio=None):
    w, h = size
    inputs = [
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s:v",
        f"{w}x{h}",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
    ]
    soundtrack = ["-an"]
    if audio:
        inputs += ["-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", str(audio)]
        soundtrack = ["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k"]
    cmd = [
        *FF,
        "-n",
        *inputs,
        "-map",
        "0:v:0",
        *soundtrack,
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-g",
        "60",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_range",
        "tv",
        "-video_track_timescale",
        "30000",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with tempfile.TemporaryFile() as log:
        p = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.DEVNULL, stderr=log)

        def send(image):
            require(image.mode == "RGB" and image.size == size, "Frame format mismatch")
            p.stdin.write(image.tobytes())

        try:
            yield send
            p.stdin.close()
            if p.wait() != 0:
                raise CutError(f"Encoding failed / 导出失败\n{diagnostic(log)}")
        except BrokenPipeError as exc:
            raise CutError(f"Encoder closed / 编码器中止\n{diagnostic(log)}") from exc
        finally:
            stop(p)
            if not p.stdin.closed:
                try:
                    p.stdin.close()
                except BrokenPipeError:
                    pass


def quiet_ranges(path, db, duration, padding, window=None):
    """Mark only the interior of pauses. No editing or claim that silence equals a mistake."""
    spec = info(path)
    require(spec.audio, "No source audio / 原片不含音轨")
    first, end = window or (0, spec.frames)
    require(0 <= first < end <= spec.frames, "Silence range outside source")
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "info",
        "-nostats",
        *infile(path, first),
        "-map",
        "0:a:0",
        "-af",
        f"aresample=48000:async=1:first_pts=0,atrim=end_sample={(end - first) * SPF},silencedetect=n={db}dB:d={duration}",
        "-f",
        "null",
        "-",
    ]
    r = sp.run(cmd, stdout=sp.DEVNULL, stderr=sp.PIPE, check=False)
    text = r.stderr.decode("utf-8", "replace")
    require(r.returncode == 0, text[-400:])
    spans = []
    a = None
    for key, value in re.findall(r"silence_(start|end):\s*(-?[.\d]+)", text):
        if key == "start":
            a = max(0, float(value))
        elif a is not None:
            start = first + int((a + padding) * FPS + 0.99)
            stop = min(first + int((float(value) - padding) * FPS), end)
            if stop > start:
                spans.append([f"{start}f", f"{stop}f"])
            a = None
    return {
        "fps": FPS,
        "threshold_db": db,
        "padding_seconds": padding,
        "review_only": True,
        "possible_removals": spans,
    }
