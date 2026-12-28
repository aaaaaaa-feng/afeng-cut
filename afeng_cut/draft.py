"""Generate a reversible first pass. Candidate heuristics are deliberately exposed in the bundle."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from . import captions, media, speech
from .common import FPS, dump, frames, label, read_json, require, write_new
from .direction import DEFAULT, profile, relpath


def repeated(cues):
    """Only consecutive, complete, identical normalized lines are even candidates."""

    def text(item):
        return re.sub(r"[\W_]+", "", item.clean()[0]).casefold()

    result = []
    for i, (a, b) in enumerate(zip(cues, cues[1:])):
        if (
            6 <= len(text(a))
            and text(a) == text(b)
            and 6 <= b.start - a.stop <= 4 * FPS
            and (i == 0 or a.start - cues[i - 1].stop >= 5)
        ):
            result.append((a.start, a.stop))
    return result


def remove_ranges(length, removals):
    merged = []
    for a, b in sorted(removals):
        require(0 <= a < b <= length, "Invalid cut candidate")
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    kept = []
    cursor = 0
    for a, b in merged:
        if a > cursor:
            kept.append((cursor, a))
        cursor = b
    if cursor < length:
        kept.append((cursor, length))
    return kept


def trim_pauses(path, meta, cues, keep_pauses, drop_repeats, recognised=False, window=None):
    begin, end = window or (0, meta.frames)
    length = end - begin
    quiet = []
    # A repeat must have both complete takes inside the requested excerpt.
    repeats = repeated([c for c in cues if c.start >= begin and c.stop <= end])
    log = {
        "exact_repeat_candidates": repeats,
        "dropped_repeats": repeats if drop_repeats else [],
        "quiet_candidates": [],
        "shortened_pauses": [],
        "reason": "kept",
    }
    if meta.audio and not keep_pauses:
        # A provided transcript protects the entirety of each sentence. Uncaptioned
        # video uses a lower threshold so that a soft voice does not disappear.
        threshold = -34 if cues else -43
        marked = media.quiet_ranges(path, threshold, 1.05, 0.27, window)
        log["threshold_db"] = threshold
        if recognised:
            # Whisper sometimes pads a word with several seconds of room tone.
            # Adjust only ASR edges inside long pauses, never an owner's supplied SRT.
            moved = []
            for i, c in enumerate(cues):
                start, stop = c.start, c.stop
                for x, y in marked["possible_removals"]:
                    a, b = frames(x), frames(y)
                    if start + 14 <= a < stop - 7 and b >= stop:
                        stop = a
                    if a <= start and start + 7 < b <= stop - 14:
                        start = b
                if (start, stop) != (c.start, c.stop):
                    moved.append(
                        {"id": c.source_id, "before": [c.start, c.stop], "after": [start, stop]}
                    )
                    cues[i] = replace(c, start=start, stop=stop)
            log["asr_edge_adjustments"] = moved
        log["quiet_candidates"] = marked["possible_removals"]
        for x, y in marked["possible_removals"]:
            a, b = frames(x), frames(y)
            # Protect every provided cue, even when a quiet speaker falls under the threshold.
            pieces = [(a, b)]
            for c in cues:
                if c.start >= b:
                    break
                if c.stop <= a:
                    continue
                pieces = [
                    p
                    for l, r in pieces
                    for p in ((l, min(r, c.start)), (max(l, c.stop), r))
                    if p[1] > p[0]
                ]
            quiet.extend((l, r) for l, r in pieces if r - l >= 10)
    if quiet and sum(b - a for a, b in quiet) > 0.7 * length:
        log["reason"] = "mostly quiet; manual review"
        quiet = []
    discard = quiet + (repeats if drop_repeats else [])
    keep_relative = remove_ranges(length, [(a - begin, b - begin) for a, b in discard])
    kept = [(begin + a, begin + b) for a, b in keep_relative]
    if sum(b - a for a, b in kept) < min(length, FPS):
        kept = [(begin, end)]
        log.update(reason="not enough speech; original kept", dropped_repeats=[])
        quiet = []
    if quiet:
        log["reason"] = "interior of long pauses removed; review edit.csv"
        log["shortened_pauses"] = quiet
    return kept, log


def beats(length, cues, style):
    """Prefer sentence starts near the desired cadence. Avoid a final sliver."""
    cadence = round(style["shot_seconds"] * FPS)
    starts = [0]
    candidates = [c.start for c in cues]
    while length - starts[-1] >= cadence + round(1.65 * FPS):
        target = starts[-1] + cadence
        options = [
            k
            for k in candidates
            if abs(k - target) <= cadence * 0.35
            and k - starts[-1] >= 1.55 * FPS
            and length - k >= 1.55 * FPS
        ]
        starts.append(min(options, key=lambda n: abs(n - target)) if options else target)
    return list(zip(starts, starts[1:] + [length]))


def speaker_slots(intervals, percent):
    """Opening, closing and evenly spaced returns. Prefer natural cuts over chasing a percentage."""
    if percent == 0:
        return set()
    slots = {0}
    current = intervals[0][1]
    goal = round(intervals[-1][1] * percent / 100)
    while current < goal and len(slots) < len(intervals):
        options = [i for i in range(len(intervals)) if i not in slots]
        i = max(options, key=lambda k: (min(abs(k - j) for j in slots), k))
        duration = intervals[i][1] - intervals[i][0]
        if abs(goal - current - duration) > abs(goal - current):
            break
        slots.add(i)
        current += duration
    return slots


def excerpt(cues, start, stop):
    # Use only text actually present in this time interval. Never make up a claim or contextual media.
    phrases = []
    for c in cues:
        if c.stop <= start or c.start >= stop:
            continue
        clean = c.clean()[0].strip()
        parts = [p.strip() for p in re.split(r"[，。！？、；]|(?<=[.!?])\s+", clean) if p.strip()]
        for p in parts:
            if len(p) <= 19 or (p.isascii() and len(p) <= 35):
                phrases.append(p)
        if len(phrases) >= 2:
            break
    if len(phrases) >= 2:
        return {"kind": "quote", "kicker": "原声选句", "title": phrases[0], "accent": phrases[1]}
    return None


def sequences(length, cues, style, broll, root):
    intervals = beats(length, cues, style)
    slots = speaker_slots(intervals, style["full_percent"])
    shots = []
    cycle_index = 0
    clip_index = 0
    for i, (a, b) in enumerate(intervals):
        mode = "full"
        panel = None
        if i not in slots:
            wanted = style["cycle"][cycle_index % len(style["cycle"])]
            if clip_index < len(broll):
                clip = broll[clip_index]
                panel = {"kind": "media", "path": relpath(clip, root), "fit": "contain"}
                clip_index += 1
            else:
                panel = excerpt(cues, a, b)
                if wanted == "wide":
                    wanted = "broll"
            if panel:
                mode = wanted
                cycle_index += 1
        words = next((c.clean()[0] for c in cues if a <= c.start < b), None)
        name = words[:33] if words else f"镜头 {i + 1:02d}"
        if mode == "full" and shots and shots[-1]["layout"] == "full":
            continue
        row = {"at": f"{a}f", "title": name, "layout": mode}
        if panel:
            row["panel"] = panel
        if shots:
            pair = {shots[-1]["layout"], mode}
            if (
                len(pair) == 2
                and pair <= {"full", "circle", "split"}
                and style["transition_frames"]
            ):
                row["transition"] = f"{min(style['transition_frames'], b - a)}f"
        shots.append(row)
    return shots, len(broll) - clip_index


def make_project(
    source,
    root,
    *,
    srt=None,
    brand=None,
    theme=None,
    title=None,
    model=None,
    lang="zh",
    prompt=None,
    profile_file=None,
    broll=(),
    outro=None,
    keep_pauses=False,
    drop_repeats=False,
    focus=None,
    crop=None,
    flip=False,
    window=None,
):
    """Write a project with paths relative to its own folder, never to the process cwd."""
    source = Path(source).resolve()
    require(source.is_file(), "File missing / 找不到原片")
    meta = media.info(source)
    span = (0, meta.frames) if window is None else tuple(map(frames, window))
    require(
        len(span) == 2 and 0 <= span[0] < span[1] <= meta.frames,
        f"Choose a range inside the source / 请指定原片内的起止点，原片共 {meta.frames} 帧",
    )
    choices = profile(read_json(profile_file) if profile_file else DEFAULT)
    require(not (srt and model), "Choose --srt or --model, not both")
    transcript = "none"
    if srt:
        cues = captions.parse(Path(srt).read_text(encoding="utf-8-sig"))
        transcript = "provided"
    elif model:
        cues = speech.recognize(source, model, lang, prompt, span)
        transcript = "whisper.cpp draft / 机器初稿，待核"
        srt = root / "transcript.srt"
        write_new(root / "recognition-original.srt", captions.serialize(cues))
    else:
        cues = []
    cuts, analysis = trim_pauses(source, meta, cues, keep_pauses, drop_repeats, bool(model), span)
    analysis["source_window_frames"] = list(span)
    if model:
        write_new(srt, captions.serialize(cues))
    aligned, clipped = captions.conform(cues, cuts, "source")
    length = sum(b - a for a, b in cuts)
    require(not srt or aligned, "No subtitles inside selection / 所选区间没有字幕，检查原片时码")
    shots, unused = sequences(length, aligned, choices, broll, root)
    settings = theme or choices["theme"]
    doc = {
        "version": 1,
        "title": label(title or source.stem, "title"),
        "source": relpath(source, root),
        "theme": settings if settings in ("ivory", "midnight") else relpath(settings, root),
        "brand": brand or choices.get("brand", "AFENG CUT"),
        "flip": flip,
        "focus": focus or [0.5, 0.45],
        "crop": crop or [0.5, 0.5],
        "cuts": [[f"{a}f", f"{b}f"] for a, b in cuts],
        "shots": shots,
    }
    if srt:
        doc.update(srt=relpath(srt, root), srt_basis="source")
    if outro:
        doc["outro"] = relpath(outro, root)
    analysis.update(
        transcription=transcript,
        raw_frames=meta.frames,
        body_frames=length,
        source_clipped_cues=clipped,
        unused_broll=unused,
        requested_full_percent=choices["full_percent"],
        warnings=[
            "Check silences and ASR before final approval.",
            "No invented B-roll. Shots without adequate source material remain full screen.",
        ],
    )
    write_new(root / "project.json", dump(doc))
    write_new(root / "decisions.json", dump(analysis))
    return doc
