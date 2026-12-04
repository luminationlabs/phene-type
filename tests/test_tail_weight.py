"""How heavy a tail is through its turn.

``tools/measure_tail_weight.py`` walks a tail's outer edge down from the
plain stroke above its turn and reads the stroke's thickness along the
edge's inward normal where the edge first runs at 45 degrees and where it
first runs horizontal: over the face's stem, and over the same reading on
the face's round (the o's, or the O's for a capital-framed site, lower right
quadrant).  The sites are named by structure: the single-storey g's, the j's
and the y's tails, the t's foot, the J's hook, and the comma's and question
mark's tails at 45 degrees.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANS = ("sans/geometric", "sans/grotesque", "sans/humanist")

#: the hooks whose turn runs through the horizontal on most faces
BOTTOMS = ("g_tail_weight_bottom_over_o_bottom",
           "j_tail_weight_bottom_over_o_bottom",
           "J_tail_weight_bottom_over_O_bottom")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "tail-weight"}


def test_the_probe_lands_its_rows(rows):
    """Twenty-eight rows: four per hook, two for each tail that does not run
    horizontal, and the round's own four."""
    assert len(rows) == 28
    assert rows["g_tail_weight_45_over_lc_stem"]["n"] == 26
    assert rows["J_tail_weight_45_over_cap_stem"]["n"] == 72
    assert rows["o_round_weight_bottom_over_lc_stem"]["n"] == 72


@pytest.mark.parametrize("row", BOTTOMS)
def test_a_sans_tail_bottom_is_as_heavy_as_the_round(rows, row):
    """The pre-registered rule's reading: in every sans class a tail's bottom
    reads 1 of the round's bottom within the class's sd -- the round's
    weight, not the stem's, which would read 1 / bowl.weight."""
    for klass in SANS:
        cell = rows[row]["classes"][klass]
        assert abs(cell["mean"] - 1.0) <= cell["sd"], (klass, cell)


def test_the_round_bottom_thins_with_the_class_contrast(rows):
    """The round the tails are read against thins at its bottom as the
    class's contrast rises: serif under every sans class."""
    classes = rows["o_round_weight_bottom_over_lc_stem"]["classes"]
    assert classes["serif"]["mean"] < min(classes[k]["mean"] for k in SANS)

