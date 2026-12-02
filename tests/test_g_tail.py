"""Where the single-storey g's tail turns off its stem.

``tools/measure_g_tail.py`` reads, on the faces whose g has no eye, the
stem's and tail's outer edge from 0.30 of the x-height down to the tail's
bottom and fits the arc's own model to it -- a superellipse quadrant from a
top on the stem's plumb edge to the tail's bottom -- so the fitted top is
where the turn starts, in descenders, positive downward.  Beside it, read
off the profile with no fit, is how far the edge has left the plumb at half
the tail's depth, over the turn's own width.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

ROWS = ("g_tail_turn_over_descender",
        "g_tail_outer_inset_mid_over_turn_width")
CLASSES = {"sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data}


@pytest.mark.parametrize("row", ROWS)
def test_the_rows_read_every_single_storey_face_by_class(rows, row):
    """Both rows read the faces whose g has no eye -- the 26 the single-
    storey g's bowl rows read -- split by class."""
    assert rows[row]["n"] == rows["g_bowl_crown_h_over_ink_width"]["n"] == 26
    assert set(rows[row]["classes"]) == CLASSES


def test_every_class_turns_its_tail_above_the_baseline(rows):
    """Every class's mean turn stands above the baseline (a negative depth),
    and no class's mean stands as far down as a fifth of the descender: the
    turn starts at the baseline or above it, not down the descender."""
    classes = rows["g_tail_turn_over_descender"]["classes"]
    for klass in CLASSES:
        assert -0.2 < classes[klass]["mean"] < 0.0, klass
