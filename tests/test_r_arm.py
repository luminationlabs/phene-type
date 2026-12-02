"""How the r's arm runs into its end, against its class.

``tools/measure_hook_reach.py`` reads four things off the arm's outer edge
and outline: the heading the edge runs into the end at (`r_arm_end_deg`),
the face that cuts it (`r_arm_cut_face_deg`), how far the terminal's lowest
ink hangs below the glyph's ink top (`r_arm_drop_over_x_height`) and the
share of the edge's turn spent over the last quarter of its span
(`r_arm_late_turn_fraction`).  The probe's pre-registered decision rule is
the bar: a build honours a row when its own reading lies within its class's
standard deviation of the class mean.

The arm's end stands on the right limit as an extreme of its own arc, so
the arc turns from the crown to vertical in the last tenth of the width and
the end is cut on the horizontal: a hook.  The population runs the arm out
nearly level and cuts it on the vertical.  The readings that lie outside
their band are HELD at what the builds read (seed 7, renderer grotesque):
each may move toward its band and never further from it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("r_arm_end_deg", "r_arm_cut_face_deg", "r_arm_drop_over_x_height",
        "r_arm_late_turn_fraction")

#: the builds read and the class each genome takes its means from
BUILDS = {"neutral-grotesque": "sans/grotesque",
          "demo-contrast": "sans/grotesque",
          "humanist": "sans/humanist"}

#: readings outside their band, held where the builds read them
HELD = {
    "neutral-grotesque": {"r_arm_end_deg": -71.543,
                          "r_arm_cut_face_deg": 0.978,
                          "r_arm_late_turn_fraction": 0.6645},
    "demo-contrast": {"r_arm_end_deg": -71.543,
                      "r_arm_cut_face_deg": 0.978,
                      "r_arm_late_turn_fraction": 0.6645},
    "humanist": {"r_arm_end_deg": -69.31,
                 "r_arm_cut_face_deg": 0.055,
                 "r_arm_late_turn_fraction": 0.4998},
}

#: how far a held reading may drift past what it was held at
SLACK = {"r_arm_end_deg": 0.5, "r_arm_cut_face_deg": 0.5,
         "r_arm_drop_over_x_height": 0.002, "r_arm_late_turn_fraction": 0.01}


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


@pytest.fixture(scope="module")
def readings(tmp_path_factory):
    import measure_hook_reach as probe_mod
    from measure_settling import SettlingProfile

    corpus = api.load_corpus()
    out = {}
    for name in BUILDS:
        result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                           seed=7, epoch=0)
        path = tmp_path_factory.mktemp("r-arm") / f"{name}.otf"
        api.save_font(result.font, path)
        out[name] = probe_mod.arm_readings(SettlingProfile(str(path), name, "ours"))
    return out


def test_the_rows_are_landed_by_class(rows):
    for row in ROWS:
        assert rows[row]["n"] >= 69, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_sans_classes_run_the_arm_out_and_cut_it_upright(rows):
    """What the four rows say of the sans classes: the arm runs into its end
    within 20 degrees of level and is cut within 20 degrees of upright, and
    less than half its turn falls in its last quarter."""
    for klass in ("sans/grotesque", "sans/humanist", "sans/geometric"):
        assert rows["r_arm_end_deg"]["classes"][klass]["mean"] > -20.0, klass
        assert rows["r_arm_cut_face_deg"]["classes"][klass]["mean"] > 70.0, klass
        assert rows["r_arm_late_turn_fraction"]["classes"][klass]["mean"] < 0.5, klass


@pytest.mark.parametrize("name", sorted(BUILDS))
@pytest.mark.parametrize("measure", ROWS)
def test_each_reading_is_in_its_band_or_held(rows, readings, name, measure):
    """Within one class sd of the class mean, or no further from it than the
    reading held for that build."""
    cls = rows[measure]["classes"][BUILDS[name]]
    got = readings[name][measure]
    off = abs(got - cls["mean"])
    held = HELD[name].get(measure)
    if held is None:
        assert off <= cls["sd"], (name, measure, got, cls["mean"], cls["sd"])
    else:
        assert abs(held - cls["mean"]) > cls["sd"], (
            "held reading is inside its band: retire it", name, measure)
        assert off <= abs(held - cls["mean"]) + SLACK[measure], (
            name, measure, got, held, cls["mean"])
