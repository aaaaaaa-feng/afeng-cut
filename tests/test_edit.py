"""Small plans, timestamp and safety tests. No personal media is needed."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from afeng_cut import captions, direction, draft, panels, plan, stage
from afeng_cut.common import ASSETS, CutError, clock, dump, frames, read_json, write_new
from afeng_cut.export import new_folder


class Timing(unittest.TestCase):
    def test_roundtrip_all_in_a_minute(self):
        for n in range(1801):
            self.assertEqual(frames(clock(n).replace(",", ".")), n)
        self.assertEqual(frames("01:02.5"), 1875)
        self.assertEqual(frames("123f"), 123)
        self.assertEqual(frames(0.05), 2)

    def test_invalid_time(self):
        for s in (-1, None, True, "NaN", "1:60", "00:99:00", "0.5f", "0:02:-1", "3:3:3:3"):
            with self.assertRaises(CutError, msg=str(s)):
                frames(s)

    def test_emphasis_and_clean_srt(self):
        raw = (
            "\ufeff1\r\n00:00:00,050 --> 00:00:01,500\r\n这是**重点**\r\nThis **matters**.\r\n\r\n"
        )
        cues = captions.parse(raw)
        self.assertEqual(cues[0].start, 2)
        self.assertEqual(cues[0].clean(), ("这是重点", "This matters."))
        text = captions.serialize(cues)
        self.assertNotIn("**", text)
        self.assertEqual(captions.parse(text)[0].stop, 45)

    def test_clipped_mapping(self):
        cues = captions.parse("0 --> 2\n甲\n\n2 --> 4\n乙")
        out, clips = captions.conform(cues, [(0, 22), (35, 65), (91, 117)], "source")
        self.assertEqual(clips, [1, 2])
        self.assertEqual([(c.start, c.stop) for c in out], [(0, 47), (47, 78)])

    def test_reorder_and_repeat(self):
        cues = captions.parse("0 --> 1\n甲\n\n1 --> 2\n乙")
        out, clips = captions.conform(cues, [(30, 60), (0, 60)], "source")
        self.assertEqual(clips, [])
        self.assertEqual([c.clean()[0] for c in out], ["乙", "甲", "乙"])
        self.assertEqual(out[-1].stop, 90)

    def test_bad_srt(self):
        for raw in [
            "",
            "1 --> 1.001\nx",
            "1 --> 2\nx\n\n1.4 --> 3\ny",
            "0 --> 1\n**oops",
            "0 --> 1\na\nb\nc",
            "not a time\nhello",
        ]:
            with self.assertRaises(CutError):
                captions.parse(raw)
        with self.assertRaises(CutError):
            captions.conform(captions.parse("0 --> 2\nx"), [(0, 15)], "output")

    def test_repeat_suggestions(self):
        cues = captions.parse(
            "0 --> 1\n这一句要重来！\n\n1.3 --> 2\n这一句要重来。\n\n2.4 --> 3\n好"
        )
        self.assertEqual(draft.repeated(cues), [(0, 30)])
        self.assertEqual(
            draft.remove_ranges(90, [(0, 12), (8, 17), (60, 83)]), [(17, 60), (83, 90)]
        )
        self.assertEqual(draft.repeated(captions.parse("0 --> 1\n嗯\n\n2 --> 3\n嗯")), [])


class Projects(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.file = ASSETS / "showcase" / "project.json"
        self.demo = read_json(self.file)
        self.demo.pop("srt")
        self.p = self.d / "source.json"

    def test_duplicate_keys_and_overwrites(self):
        write_new(self.p, '{"a": 1, "a": 3}')
        with self.assertRaises(CutError):
            read_json(self.p)
        with self.assertRaises(FileExistsError):
            write_new(self.p, "new")
        with self.assertRaises(CutError), new_folder(self.d):
            pass
        self.assertTrue(self.p.exists())

    def test_abort_cleanup(self):
        with self.assertRaises(RuntimeError), new_folder(self.d / "render") as temp:
            write_new(temp / "made", "1")
            raise RuntimeError("interrupted")
        self.assertEqual(list(self.d.iterdir()), [])

    def test_no_network_paths(self):
        for path in ("https://example.org/movie.mp4", "file:///secret.mp4", "not-there.mov"):
            with self.assertRaises(CutError):
                panels.prepare({"kind": "media", "path": path}, self.d, 45)

    def test_invalid_project_fields(self):
        for change in (
            {"version": True},
            {"layout": "full"},
            {"cuts": [[1, 1]]},
            {"shots": [{"at": 1, "layout": "full"}]},
            {"cuts": [[0, 70]]},
            {"shots": [{"at": 0, "layout": "full", "transition": 0.5}]},
            {"shots": [{"at": 0, "layout": "circle", "panel": {"kind": "untrusted"}}]},
            {"focus": [-1, 0.5]},
            {"gain_db": float("inf")},
        ):
            import json

            self.p.write_text(json.dumps({**self.demo, **change}))
            with self.assertRaises(CutError):
                plan.load(self.p)

    def test_all_showcase_layouts(self):
        p = plan.load(self.file)
        self.assertEqual((p.body, p.total), (660, 660))
        self.assertEqual(sum(p.summary()["layouts_frames"].values()), 660)
        self.assertEqual(len(stage.preflight(p)["panels"]), 4)
        for cue in p.captions:
            for native in (True, False):
                im, _ = stage.plate(cue, p.theme, native)
                self.assertGreaterEqual(im.getbbox()[0], 290)
                self.assertLessEqual(im.getbbox()[3] + 872, 1042)

    def test_revise_only_interval(self):
        before = plan.load(self.file)
        dest = self.d / "nested" / "v2.json"
        direction.revise(self.file, dest, at="212f", until="249f", layout="full")
        after = plan.load(dest)
        self.assertEqual(
            (after.cuts, after.captions, after.total), (before.cuts, before.captions, before.total)
        )

        def modes(p):
            return [s.layout for s in p.shots for _ in range(s.start, s.stop)]

        a = modes(before)
        b = modes(after)
        self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], list(range(212, 249)))

    def test_revise_whole_shot(self):
        result = direction.revise(self.file, self.p, at="245f", layout="full")
        self.assertEqual(result["intervals_frames"], [[180, 300]])
        self.assertEqual(result["after"]["layouts_frames"]["full"], 306)
        with self.assertRaises(FileExistsError):
            direction.revise(self.file, self.p, theme="midnight")

    def test_broll_resume_point(self):
        row = {
            "at": "10f",
            "layout": "wide",
            "panel": {"kind": "media", "path": "a.mov", "start": "60f"},
        }
        part = direction.slice_shot(row, 37)
        self.assertEqual(part["panel"]["start"], "87f")
        self.assertEqual(row["panel"]["start"], "60f")

    def test_increase_host_and_protect_pure_broll(self):
        result = direction.revise(self.file, self.p, percent=35)
        self.assertEqual(result["after"]["layouts_frames"]["full"], 231)
        self.assertEqual(result["after"]["layouts_frames"]["broll"], 120)
        with self.assertRaises(CutError):
            direction.revise(self.file, self.d / "more.json", percent=100)

    def test_style_is_opt_in_and_portable(self):
        data = direction.remember(self.file, None)
        self.assertEqual(set(data), set(direction.DEFAULT))
        self.assertNotIn("AFENG CUT", dump(data))
        self.assertNotIn("@studio", dump(data))
        self.assertEqual(data["full_percent"], 28.18)
        with self.assertRaises(CutError):
            direction.remember(self.file, self.p)
        self.assertFalse(self.p.exists())
        direction.remember(self.file, self.p, True)
        self.assertEqual(read_json(self.p), data)
        with self.assertRaises(CutError):
            direction.profile({**data, "secret": "bad"})

    def test_compare_detects_exact_intersection(self):
        from afeng_cut.comparison import timeline

        base = {"frames": 100, "fps": 30, "audio_sha256": "a", "sidecars": {"subtitles.srt": "b"}}
        full = {"at": 0, "stop": 100, "title": "x", "layout": "full"}
        a = {**base, "chapters": [full]}
        b = {
            **base,
            "chapters": [
                {**full, "stop": 20},
                {**full, "at": 20, "stop": 31, "layout": "circle"},
                {**full, "at": 31},
            ],
        }
        self.assertEqual([(r["at"], r["stop"]) for r in timeline(a, b) if r["changed"]], [(20, 31)])
        for changes in (
            {"fps": 25},
            {"frames": 99},
            {"audio_sha256": "different"},
            {"sidecars": {}},
            {"chapters": [{**full, "at": 1}]},
        ):
            with self.assertRaises(CutError):
                timeline(a, {**b, **changes})

    def test_timecodes_cannot_be_programs(self):
        with self.assertRaises(CutError):
            direction.revise(self.file, self.p, at="print(1)", layout="full")
        self.assertFalse(self.p.exists())
