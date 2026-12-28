"""End-to-end tests using small generated fixtures, with no network or saved speech."""

from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from afeng_cut import cli, direction, draft, export, plan
from afeng_cut.common import CutError, checksum, dump, read_json, write_new


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = cli.main([str(arg) for arg in args])
    if result:
        raise AssertionError(err.getvalue())
    return out.getvalue()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MediaRoundtrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name) / "一条 口播"
        cls.root.mkdir()
        cls.movie = cls.root / "source 视频.mp4"
        cls.end = cls.root / "end.mp4"
        command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i"]
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-threads", "1"]
        subprocess.run(
            [
                *command,
                "testsrc2=size=640x360:rate=30:duration=3",
                "-f",
                "lavfi",
                "-i",
                "anoisesrc=amplitude=0.1:sample_rate=48000:seed=23:duration=3",
                "-af",
                "volume=0:enable='between(t,0.52,2.43)'",
                *enc,
                "-c:a",
                "aac",
                str(cls.movie),
            ],
            check=True,
        )
        subprocess.run(
            [
                *command,
                "color=c=orange:size=320x180:rate=30:duration=0.4",
                *enc,
                "-an",
                str(cls.end),
            ],
            check=True,
        )
        Image.new("RGB", (128, 170), "teal").save(cls.root / "portrait.png")
        cls.subs = cls.root / "source.srt"
        write_new(cls.subs, "0 --> 0.5\n留一点\nHold here.\n\n2.5 --> 3\n再开始\nStart again.\n")
        cls.spec = {
            "version": 1,
            "title": "Say </script> again",
            "source": cls.movie.name,
            "cuts": [[0, 0.7], [2.3, 3]],
            "srt": cls.subs.name,
            "srt_basis": "source",
            "outro": cls.end.name,
            "shots": [
                {"at": 0, "layout": "full"},
                {
                    "at": "8f",
                    "layout": "circle",
                    "transition": "4f",
                    "panel": {"kind": "media", "path": "portrait.png", "credit": "示意"},
                },
                {
                    "at": "18f",
                    "layout": "split",
                    "transition": "4f",
                    "panel": {
                        "kind": "media",
                        "path": cls.movie.name,
                        "start": "5f",
                        "fit": "cover",
                    },
                },
                {
                    "at": "27f",
                    "layout": "wide",
                    "panel": {"kind": "media", "path": cls.movie.name, "start": "1f"},
                },
            ],
        }
        cls.project = cls.root / "project.json"
        write_new(cls.project, dump(cls.spec))
        cls.out = cls.root / "v01"
        cls.initial = checksum(cls.movie)
        run_cli("render", cls.project, "--out", cls.out, "--size", 360)
        cls.report = read_json(cls.out / "qa.json")

    def test_export_with_outro_and_escaped_text(self):
        result = export.check_bundle(self.out)
        self.assertEqual((result["frames"], result["decoded"]), (54, 54))
        self.assertEqual((result["width"], result["height"]), (640, 360))
        self.assertEqual(self.report["project"]["captions"], 2)
        self.assertEqual(result["black_starts"], [])
        self.assertEqual(self.report["chapters"][-1]["at"], 42)
        self.assertGreater(float(result["lufs"]), -60)
        self.assertNotIn("Say </script>", (self.out / "review.html").read_text(encoding="utf-8"))
        self.assertEqual(self.initial, checksum(self.movie))

    def test_silence_and_supplied_caption_guards(self):
        for key, kwargs in (
            ("auto", {}),
            ("keep", {"keep_pauses": True}),
            ("covered", {"srt": self.root / "cover.srt"}),
        ):
            if key == "covered":
                write_new(kwargs["srt"], "0 --> 3\n有意留白\n")
            target = self.root / key
            target.mkdir()
            draft.make_project(self.movie, target, **kwargs)
            project = plan.load(target / "project.json")
            self.assertEqual(project.info.frames, 90)
            if key == "auto":
                self.assertGreaterEqual(project.body, 30)
                self.assertLess(project.body, 75)
                self.assertEqual(len(project.cuts), 2)
            else:
                self.assertEqual(project.body, 90)

    def test_excerpt_keeps_absolute_source_time(self):
        dest = self.root / "part"
        run_cli(
            "draft",
            self.movie,
            "--range",
            "01f",
            "87f",
            "--srt",
            self.subs,
            "--out",
            dest,
            "--plan-only",
        )
        part = plan.load(dest / "project.json")
        self.assertEqual((part.cuts[0][0], part.cuts[-1][1]), (1, 87))
        self.assertEqual(part.clipped, [1, 2])
        self.assertEqual(len(part.cuts), 2)
        self.assertEqual(read_json(dest / "decisions.json")["source_window_frames"], [1, 87])
        self.assertEqual((part.captions[0].start, part.captions[-1].stop), (0, part.body))

    def test_excerpt_fails_closed(self):
        for i, window in enumerate((("0f", "91f"), ("18f", "72f"), ("75f", "8f"))):
            path = self.root / f"bad-{i}"
            with self.assertRaises(CutError), export.new_folder(path) as root:
                draft.make_project(self.movie, root, srt=self.subs, window=window)
            self.assertFalse(path.exists())

    def test_revision_changes_visuals_only(self):
        folder = self.root / "v02"
        run_cli(
            "revise",
            self.project,
            "--at",
            "20f",
            "--layout",
            "full",
            "--out",
            folder,
            "--size",
            360,
        )
        revised = export.check_bundle(folder / "review")
        self.assertEqual(revised["audio_sha256"], self.report["audio_sha256"])
        self.assertNotEqual(revised["sha256"], self.report["sha256"])
        self.assertEqual(
            (folder / "review" / "subtitles.srt").read_bytes(),
            (self.out / "subtitles.srt").read_bytes(),
        )
        self.assertEqual(read_json(folder / "changes.json")["intervals_frames"], [[18, 27]])
        self.assertEqual(checksum(self.movie), self.initial)

    def test_ab_page_local_and_non_destructive(self):
        copy = self.root / "版本 #2"
        shutil.copytree(self.out, copy)
        out = self.root / "方案 A B.html"
        run_cli("compare", self.out, copy, "--out", out)
        html = out.read_text(encoding="utf-8")
        self.assertIn("%20%232", html)
        self.assertNotIn(str(self.root), html)
        self.assertNotIn("Say </script>", html)
        self.assertNotIn("/*AFENG_VERSIONS*/", html)
        with self.assertRaises(AssertionError):
            run_cli("compare", self.out, copy, "--out", out)
        self.assertEqual(checksum(copy / "movie.mp4"), self.report["sha256"])

    def test_detect_modified_review(self):
        changed = self.root / "altered"
        shutil.copytree(self.out, changed)
        (changed / "subtitles.srt").write_text("different", encoding="utf-8")
        with self.assertRaisesRegex(CutError, "sidecar"):
            export.check_bundle(changed)

    def test_review_feedback_must_match_movie(self):
        path = self.root / "notes.json"
        feedback = {
            "fps": 30,
            "sha256": self.report["sha256"],
            "notes": [{"frame": 19, "note": "原声保留"}],
        }
        write_new(path, dump(feedback))
        self.assertEqual(direction.read_notes(self.out, path)[0]["chapter"]["layout"], "split")
        for changes in ({"sha256": "old"}, {"fps": 25}, {"notes": [{"frame": 54, "note": "end"}]}):
            path.write_text(dump({**feedback, **changes}), encoding="utf-8")
            with self.assertRaises(CutError):
                direction.read_notes(self.out, path)

    def test_reject_short_broll(self):
        bad = self.root / "short.json"
        write_new(
            bad,
            dump(
                {
                    **self.spec,
                    "shots": [
                        {
                            "at": 0,
                            "layout": "wide",
                            "panel": {"kind": "media", "path": self.end.name},
                        }
                    ],
                }
            ),
        )
        with self.assertRaisesRegex(CutError, "short"):
            plan.load(bad)

    def test_background_loop_has_no_audio_stream(self):
        folder = self.root / "wall"
        run_cli(
            "wall",
            "--brand",
            "测试",
            "--theme",
            "midnight",
            "--seconds",
            "1",
            "--size",
            "360",
            "--out",
            folder,
        )
        check = export.verify(folder / "background.mp4", 30, 360, False)
        self.assertIsNone(check["audio"])
        self.assertEqual(check["decoded"], 30)

    def test_cli_project_only_and_profile(self):
        target = self.root / "plan"
        run_cli("demo", "--out", target, "--plan-only")
        self.assertFalse((target / "review").exists())
        recipe = self.root / "look.json"
        run_cli("profile", target / "project.json", "--confirmed", "--out", recipe)
        self.assertEqual(read_json(recipe)["theme"], "ivory")
        self.assertNotIn("brand", read_json(recipe))
        self.assertIn("660", run_cli("validate", target / "project.json"))
