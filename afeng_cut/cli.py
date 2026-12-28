"""Command-line entry point for the same operations used by the Skill."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from PIL import __version__ as pillow_version

from . import __version__, direction, draft, export, graphics, media, panels, plan, stage
from .common import ASSETS, LAYOUTS, SIZES, dump, write_new


def export_args(p, optional=True):
    p.add_argument("--out", type=Path, required=True, help="新建输出目录，不覆盖已有版本")
    p.add_argument(
        "--size", type=int, choices=SIZES, default=720, help="输出高度，默认 720，画幅固定 16:9"
    )
    if optional:
        p.add_argument("--plan-only", action="store_true", help="只创建可编辑工程，不编码")


def parser():
    ap = argparse.ArgumentParser(
        prog="afeng-cut", description="阿峰剪辑 · 横版口播剪辑与分镜  |  Afeng Cut"
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="检查本地依赖与字体")
    demo = sub.add_parser("demo", help="原创无声样片，离线运行")
    export_args(demo)
    one = sub.add_parser("draft", help="从本地口播生成可复剪初版")
    one.add_argument("source", type=Path)
    export_args(one)
    one.add_argument("--title")
    one.add_argument(
        "--range",
        dest="window",
        nargs=2,
        metavar=("START", "END"),
        help="只剪一段原片样片，例如 --range 00:12 00:42，终点不含",
    )
    one.add_argument("--brand", help="动态字墙文字")
    one.add_argument("--theme", help="ivory、midnight 或自定义主题文件")
    one.add_argument("--profile", type=Path, help="本机风格 JSON")
    rec = one.add_mutually_exclusive_group()
    rec.add_argument("--srt", type=Path, help="原片时码、单行或双语 SRT")
    rec.add_argument("--model", type=Path, help="本机 whisper.cpp GGML 模型，生成单语初稿")
    one.add_argument("--lang", default="zh")
    one.add_argument("--prompt", help="提供给本地转写器的术语")
    one.add_argument(
        "--broll",
        type=Path,
        action="append",
        default=[],
        help="按次序放入辅画面，可以重复使用此参数",
    )
    one.add_argument("--outro", type=Path)
    one.add_argument("--keep-pauses", action="store_true", help="保留所有停顿")
    one.add_argument(
        "--remove-repeats", action="store_true", help="试删相邻完全重复的前一句，需复听"
    )
    one.add_argument("--flip", action="store_true", help="将原片左右翻转")
    one.add_argument("--focus", type=float, nargs=2, metavar=("X", "Y"))
    one.add_argument("--crop", type=float, nargs=2, metavar=("X", "Y"))
    valid = sub.add_parser("validate", help="验证工程和字幕排版，不渲染")
    valid.add_argument("project", type=Path)
    render = sub.add_parser("render", help="按自定义分镜导出影片与审阅页")
    render.add_argument("project", type=Path)
    export_args(render, False)
    edit = sub.add_parser("revise", help="另存分镜修订，锁定原声与字幕时序")
    edit.add_argument("project", type=Path)
    export_args(edit)
    edit.add_argument("--at", help="定位镜头，配合 --until 可精确指定区间")
    edit.add_argument("--until")
    edit.add_argument("--layout", choices=LAYOUTS)
    edit.add_argument("--panel", type=Path, help="替换演示图的 JSON")
    edit.add_argument("--full-percent", type=float, help="提高全屏真人占比至指定百分数")
    edit.add_argument("--focus", type=float, nargs=2, metavar=("X", "Y"))
    edit.add_argument("--theme")
    edit.add_argument("--brand")
    profile = sub.add_parser("profile", help="预览风格参数，经确认后另存")
    profile.add_argument("project", type=Path)
    profile.add_argument("--out", type=Path, help="新的本地 JSON 文件")
    profile.add_argument("--confirmed", action="store_true", help="确认保存这份配置")
    profile.add_argument("--keep-brand", action="store_true", help="同时保留明确授权的字墙文字")
    notes = sub.add_parser("notes", help="验证审阅意见与视频摘要，定位镜头")
    notes.add_argument("review", type=Path)
    notes.add_argument("feedback", type=Path)
    pair = sub.add_parser("compare", help="锁定帧号切换两版画面，生成本地对照页")
    pair.add_argument("before", type=Path)
    pair.add_argument("after", type=Path)
    pair.add_argument("--at", help="打开页面时的帧号或时码")
    pair.add_argument("--out", type=Path, required=True, help="新的 .html 文件")
    verify = sub.add_parser("check", help="重新解码视频并核验审阅附件")
    verify.add_argument("review", type=Path)
    wall = sub.add_parser("wall", help="单独导出静音循环字墙")
    wall.add_argument("--theme", default="ivory")
    wall.add_argument("--brand", default="AFENG CUT")
    wall.add_argument("--seconds", help="循环秒数，默认依据主题速度")
    export_args(wall, False)
    return ap


def progress(text):
    print(text, file=sys.stderr, flush=True)


def action(a):
    if a.cmd == "doctor":
        ff = media.tools()
        return {
            "version": __version__,
            "python": sys.version.split()[0],
            "pillow": pillow_version,
            "ffmpeg": ff,
            "fonts": [graphics.font(36, i).getname() for i in range(3)],
            "layouts": list(LAYOUTS),
            "panels": panels.kinds(),
            "whisper_cli_optional": bool(shutil.which("whisper-cli")),
        }
    if a.cmd == "profile":
        return direction.remember(a.project, a.out, a.confirmed, a.keep_brand)
    if a.cmd == "notes":
        return direction.read_notes(a.review, a.feedback)
    if a.cmd == "validate":
        job = plan.load(a.project)
        return {**job.summary(), **stage.preflight(job)}
    if a.cmd == "compare":
        from . import comparison

        return comparison.create(a.before, a.after, a.out, a.at)
    if a.cmd == "check":
        if a.review.is_file():
            return export.verify(a.review, with_audio=media.info(a.review).audio)
        return export.check_bundle(a.review)
    media.tools()
    if a.cmd == "wall":
        from .common import label

        theme = plan.load_theme(a.theme, Path.cwd())
        label(a.brand, "brand", 24)
        return export.background(theme, a.brand, a.out, a.seconds, a.size)
    with export.new_folder(a.out) as root:
        if a.cmd == "render":
            job = plan.load(a.project)
            out = root
        else:
            dest = root / "project.json"
            out = root / "review"
            if a.cmd == "demo":
                for name in ("demo.srt", "project.json"):
                    shutil.copyfile(ASSETS / "showcase" / name, root / name)
            elif a.cmd == "draft":
                draft.make_project(
                    a.source,
                    root,
                    srt=a.srt,
                    model=a.model,
                    lang=a.lang,
                    prompt=a.prompt,
                    profile_file=a.profile,
                    broll=a.broll,
                    outro=a.outro,
                    keep_pauses=a.keep_pauses,
                    drop_repeats=a.remove_repeats,
                    title=a.title,
                    brand=a.brand,
                    theme=a.theme,
                    focus=a.focus,
                    crop=a.crop,
                    flip=a.flip,
                    window=a.window,
                )
            elif a.cmd == "revise":
                changes = direction.revise(
                    a.project,
                    dest,
                    at=a.at,
                    until=a.until,
                    layout=a.layout,
                    panel_file=a.panel,
                    percent=a.full_percent,
                    theme=a.theme,
                    brand=a.brand,
                    focus=a.focus,
                )
                write_new(root / "changes.json", dump(changes))
            job = plan.load(dest)
            if a.plan_only:
                return {
                    "project": str(a.out / "project.json"),
                    **job.summary(),
                    **stage.preflight(job),
                }
        result = export.render_into(job, out, a.size, progress)
        location = a.out / out.relative_to(root)
        return {
            "review": str(location / "review.html"),
            "movie": str(location / "movie.mp4"),
            "qa": str(location / "qa.json"),
            "sha256": result["sha256"],
            **job.summary(),
        }


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        print(dump(action(args)), end="")
        return 0
    except (OSError, ValueError, KeyError, OverflowError) as exc:
        print(f"afeng-cut: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted / 生成已取消", file=sys.stderr)
        return 130
