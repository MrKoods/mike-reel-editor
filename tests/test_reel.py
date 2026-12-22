"""Fast tests: no model, no rendering. Run: python -m pytest -q"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reel import audio, compose, lint, motion, shots  # noqa: E402

SR = 16000


def tone(sec, amp):
    t = np.arange(int(sec * SR)) / SR
    return (amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(sec):
    return (np.random.default_rng(0).normal(0, 0.0005, int(sec * SR))).astype(np.float32)


def test_islands_split_on_long_pause_only():
    a = np.concatenate([silence(0.5), tone(1.0, .3), silence(0.3), tone(1.0, .3), silence(1.2), tone(1.0, .3), silence(.5)])
    words = [{"text": "x", "start": t, "end": t + .2} for t in (0.6, 1.9, 4.1)]
    isl = audio.speech_islands(a, words, min_gap=0.7)
    assert len(isl) == 2                       # the 0.3 s pause stays inside one shot
    assert abs(isl[0][0] - 0.5) < 0.05 and abs(isl[1][0] - 4.0) < 0.05


def test_island_without_words_is_dropped():
    a = np.concatenate([silence(.5), tone(.5, .3), silence(1.5), tone(1.0, .3), silence(.5)])
    isl = audio.speech_islands(a, [{"text": "hi", "start": 2.6, "end": 2.9}], min_gap=0.7)
    assert len(isl) == 1 and isl[0][0] > 2


def test_soft_word_stays_inside_an_island():
    # "Hey" at 0.6 s is too quiet for the loudness threshold; the transcript still heard it.
    a = np.concatenate([silence(.5), tone(.3, .0008), silence(.1), tone(1.0, .3), silence(.5)])
    words = [{"text": "Hey", "start": 0.55, "end": 0.75}, {"text": "guys", "start": 0.95, "end": 1.4}]
    isl = audio.speech_islands(a, words, min_gap=0.7)
    assert len(isl) == 1 and isl[0][0] <= 0.55


def test_shot_stops_before_reach():
    mask = np.zeros(300, bool)
    mask[int(5.0 * 30):int(6.0 * 30)] = True   # reaching for the phone at 5.0 s
    sh = shots.plan_shots([(1.0, 4.8)], mask, 10.0)
    assert sh[0]["ve"] <= 5.0 - shots.MARGIN + 1e-6
    assert sh[0]["ve"] >= 4.8 + shots.MIN_BEAT - 1e-6


def test_shot_keeps_beat_when_still():
    sh = shots.plan_shots([(1.0, 3.0), (5.0, 7.0)], np.zeros(300, bool), 10.0)
    assert sh[0]["ve"] == pytest.approx(3.0 + shots.BEAT)
    assert sh[1]["a"] == pytest.approx(5.0 - shots.HEAD)


def test_reach_extends_lean_backwards():
    lean = np.ones(100); lean[60:70] = 5          # lean at frame 60
    move = np.ones(100); move[50:62] = 6          # hand moving from frame 50, continuous into the lean
    move[20:25] = 6                               # an earlier gesture that settled: ignored
    m = motion.moving_mask((lean, move))
    assert m[50] and not m[49] and not m[22]


def test_anchor_resolution():
    words = [{"text": "And", "start": 1.0, "end": 1.2}, {"text": "and,", "start": 2.0, "end": 2.1}]
    assert compose.resolve({"word": "and", "nth": 2, "offset": -0.1}, words) == pytest.approx(1.9)
    assert compose.resolve({"t": 3}, words) == 3
    with pytest.raises(KeyError):
        compose.resolve({"word": "missing"}, words)


def test_caption_groups_max_three_words():
    words = [{"text": w, "start": i * .3, "end": i * .3 + .25} for i, w in enumerate("one two three four five".split())]
    assert [len(g) for g in compose.caption_groups(words)] == [3, 2]


def test_example_plan_builds_without_warnings():
    root = Path(__file__).resolve().parent.parent
    plan = json.loads((root / "examples" / "work-coverage.plan.json").read_text(encoding="utf-8"))
    text = ("Your work life insurance isn't a plan it's a perk free or cheap take it but usually it's tied to "
            "the job and if you quit switch jobs or get laid off and it goes and the coverage is smaller than you think "
            "the stuck the mortgage income so keep it your whole plan comment")
    words = [{"text": w, "start": i * .25, "end": i * .25 + .2} for i, w in enumerate(text.split())]
    style = json.loads((root / "brand" / "styles" / "editor.json").read_text(encoding="utf-8"))
    lay = {"graphics_top": 1000, "caption_top": 1196, "hook_top": 930}
    doc, sfx, warns = compose.build(words, 40, lay, style, plan)
    assert warns == []
    assert doc.count('class="pop clip') == 7 and "top:1000px" in doc


def test_lint_flags():
    f = lint.check({"caption": "Guaranteed coverage with New York Life for $20/month"})
    hits = {x["text"] for x in f}
    assert {"guaranteed", "new york life"} <= hits and any(x["text"].startswith("$") for x in f)
    assert lint.check({"caption": "Mike can help you check what your work plan covers."}) == []


def test_lint_whole_word():
    assert lint.check({"x": "Quoted someone? No: requoted."}) == []   # "quote" only as a whole word
    assert lint.check({"x": "Get a quote"})


def test_reconcile_takes_full_clip_word():
    from reel.pipeline import reconcile
    shot = [{"text": t, "start": i, "end": i + .5} for i, t in enumerate("your whole plant.".split())]
    src = [{"text": t, "start": 40 + i, "end": 40 + i + .5} for i, t in enumerate("it your whole plan.".split())]
    r = reconcile(shot, src)
    assert [w["text"] for w in r] == ["your", "whole", "plan."] and r[2]["start"] == 2
