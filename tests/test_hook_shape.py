"""How the six's head and the nine's tail turn into their ends.

``tools/measure_hook_shape.py`` reads the column the nine's tail turns at
(its ink bottom, by the crest rule the six's crown row uses) and how far each
hook's centreline turns over its last 0.48 of the glyph's height.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("nine_arc_bottom_over_ink_width", "six_head_turn_deg",
        "nine_tail_turn_deg", "six_arc_crown_over_ink_width")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


def test_the_rows_are_landed_by_class(rows):
    for row in ROWS[:3]:
        assert rows[row]["n"] >= 70, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_nine_turns_where_the_six_turns_mirrored(rows):
    """The nine is the six turned half round, and the population draws it
    so: in every class the nine's bottom column is one minus the six's crown
    column to within the narrower row's sd."""
    for klass, nine in rows["nine_arc_bottom_over_ink_width"]["classes"].items():
        six = rows["six_arc_crown_over_ink_width"]["classes"][klass]
        assert abs((1.0 - nine["mean"]) - six["mean"]) < min(nine["sd"], six["sd"]), klass


def test_the_two_hooks_turn_alike(rows):
    """The six's head and the nine's tail spend the same turn on their last
    stretch, class by class, to within either row's sd."""
    for klass, six in rows["six_head_turn_deg"]["classes"].items():
        nine = rows["nine_tail_turn_deg"]["classes"][klass]
        assert abs(six["mean"] - nine["mean"]) < min(six["sd"], nine["sd"]), klass


#: every shipped build and the class its genome takes its means from
SHIPPED = {"neutral-grotesque": "sans/grotesque", "demo-contrast": "sans/grotesque",
           "test-single-storey": "sans/grotesque",
           "test-double-storey": "sans/grotesque", "humanist": "sans/humanist"}


@pytest.fixture(scope="module")
def readings(tmp_path_factory):
    import measure_hook_shape as probe_mod
    from measure_settling import SettlingProfile
    from phene_type import api

    corpus = api.load_corpus()
    out = {}
    for name in SHIPPED:
        result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                           seed=7, epoch=0)
        path = tmp_path_factory.mktemp("hooks") / f"{name}.otf"
        api.save_font(result.font, path)
        out[name] = probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))
    return out


@pytest.mark.parametrize("name", sorted(SHIPPED))
@pytest.mark.parametrize("measure", ("six_head_turn_deg", "nine_tail_turn_deg"))
def test_each_hook_turns_as_its_class(rows, readings, name, measure):
    """The decision rule on the hooks' turn, read with the probe's own
    instrument (seed 7, grotesque renderer).  Measured once an arc leaving a
    ring tangentially is cut short of the ring: six / nine 68.4 / 47.5 on the
    neutral grotesque and both test builds, 76.7 / 77.9 demo-contrast,
    34.4 / 31.2 humanist -- where the ends standing as their own extremes
    read 91.1 / 66.7 and 96.1 / 83.6, the sixes more than a class sd over.
    With the six's crown quadrant standing on its side's own extreme the
    sixes read 70.9 (neutral and test builds), 75.5 (demo-contrast) and
    34.4 (humanist).  Demo-contrast's reading is two-valued under sub-unit
    moves of the outline (75.5 or 86.1, the skeleton tip's fork taking one
    corner of the cut or the other) and 86.1 is 1.4 degrees past its class's
    sd: a reading here that jumps by ten degrees is that fork, not a shape.
    With the nine's tail turning under from its side's own extreme
    (`nine@arc_widest`) at its row-read bottom column (`arc_bottom`) the
    nines read 74.5 (neutral and test builds), 80.0 (demo-contrast) and 33.6
    (humanist); the waypoint without the column read demo-contrast 65.2 and
    the column without the waypoint 85.0, past its class's sd."""
    cls = rows[measure]["classes"][SHIPPED[name]]
    got = readings[name][measure]
    assert abs(got - cls["mean"]) <= cls["sd"], (name, got, cls["mean"], cls["sd"])


@pytest.mark.parametrize("name", sorted(SHIPPED))
def test_each_nine_turns_under_at_its_class_column(rows, readings, name):
    """The decision rule on the column the nine's tail turns under at, read
    with the probe's own instrument (seed 7, grotesque renderer).  The tail
    passing a waypoint at the frame's centre read 0.490 on the neutral
    grotesque and both test builds, 0.492 demo-contrast and 0.233 humanist;
    bound to its row (`arc_bottom`), with the side's extreme stated, 0.438,
    0.433 and 0.242 against the classes' 0.432 sd 0.072 and 0.310 sd
    0.094."""
    measure = "nine_arc_bottom_over_ink_width"
    cls = rows[measure]["classes"][SHIPPED[name]]
    got = readings[name][measure]
    assert abs(got - cls["mean"]) <= cls["sd"], (name, got, cls["mean"], cls["sd"])
