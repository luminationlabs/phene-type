"""How the f's hook runs into its end, against its class.

``tools/measure_hook_reach.py`` (its 2026-12-06 amendment) reads three
things off the f's hook in the band above 1.05 x-heights: the direction its
centreline arrives at its tip in (`f_hook_end_deg`, by the a's centreline
reader), the heading of its outer edge over the last eighth of its span
(`f_hook_edge_end_deg`) and how far its tip stands right of the crest of
that edge (`f_hook_tip_past_crest_over_ink_width`).  The class means say the
sans classes run the hook level or rising into its end (grotesque 14.2,
humanist -0.4, geometric 2.7 degrees) and the serif class brings it down
past its crest (-18.6; the six slab faces' median -25.9).

The bar is the probe's decision rule: a build honours a row when its own
reading lies within its class's standard deviation of the class mean.  The
shipped builds read the centreline direction and the tip's run past the
crest in band; their outer edge arrives level (0.0: a level end cut upright)
where the grotesque and humanist classes' edges arrive at -15.1 (sd 11.5)
and -17.3 (sd 7.4), the edge falling off a rounder end.  Those two readings
are HELD at what the builds read (seed 7, renderer grotesque): each may
move toward its band and never further from it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("f_hook_end_deg", "f_hook_edge_end_deg",
        "f_hook_tip_past_crest_over_ink_width")

#: the builds read and the class each genome takes its means from
BUILDS = {"neutral-grotesque": "sans/grotesque",
          "demo-contrast": "sans/grotesque",
          "humanist": "sans/humanist"}

#: readings outside their band, held where the builds read them
HELD = {
    "neutral-grotesque": {"f_hook_edge_end_deg": 0.0},
    "demo-contrast": {"f_hook_edge_end_deg": 0.0},
    "humanist": {"f_hook_edge_end_deg": 0.0},
}

#: how far a held reading may drift past what it was held at
SLACK = {"f_hook_end_deg": 0.5, "f_hook_edge_end_deg": 0.5,
         "f_hook_tip_past_crest_over_ink_width": 0.005}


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
        path = tmp_path_factory.mktemp("f-hook") / f"{name}.otf"
        api.save_font(result.font, path)
        out[name] = probe_mod.f_hook_readings(SettlingProfile(str(path), name, "ours"))
    return out


def test_the_rows_are_landed_by_class(rows):
    for row in ROWS:
        assert rows[row]["n"] == 72, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_serif_class_brings_the_hook_down_and_the_sans_classes_do_not(rows):
    """What the direction row says: every sans class's hook arrives within 5
    degrees of level or rising, the serif class's descending by more than 10
    and past its crest by more than any sans class's."""
    classes = rows["f_hook_end_deg"]["classes"]
    for klass in ("sans/grotesque", "sans/humanist", "sans/geometric"):
        assert classes[klass]["mean"] > -5.0, klass
    assert classes["serif"]["mean"] < -10.0
    past = rows["f_hook_tip_past_crest_over_ink_width"]["classes"]
    assert past["serif"]["mean"] > max(
        past[k]["mean"] for k in ("sans/grotesque", "sans/humanist", "sans/geometric"))


@pytest.mark.parametrize("name", sorted(BUILDS))
@pytest.mark.parametrize("measure", ROWS)
def test_each_reading_is_in_its_band_or_held(rows, readings, name, measure):
    """Within one class sd of the class mean, or no further from it than the
    reading it is held at."""
    klass = rows[measure]["classes"][BUILDS[name]]
    mean, sd = klass["mean"], klass["sd"]
    got = readings[name][measure]
    held = HELD[name].get(measure)
    if held is None:
        assert abs(got - mean) <= sd, (name, measure, got, mean, sd)
    else:
        assert abs(got - mean) <= abs(held - mean) + SLACK[measure], (
            name, measure, got, held, mean)
