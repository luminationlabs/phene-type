"""The shape of a capital's bowl.

``tools/measure_cap_bowl.py`` reads B's two bowls, D's, P's and R's on the
ink: how far each contour -- the outer top, the counter's top and bottom,
and the outer bottom where the bowl's lower edge is free -- runs within 5
degrees of level from the stem's flank, as a share of its reach, and the
superellipse exponent of the quarter boxed by the flank and the contour's
two extremes.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANS = ("sans/geometric", "sans/grotesque", "sans/humanist")
GLYPHS = ("R", "P", "B_upper", "B_lower", "D")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "cap-bowl"}


def test_the_probe_lands_its_rows(rows):
    """Thirty-four rows: a level share and an exponent on each contour read,
    three on R and on B's upper and lower bowls, four on P and on D."""
    assert len(rows) == 34
    assert rows["R_bowl_outer_top_straight_over_reach"]["n"] == 71
    assert rows["D_bowl_outer_top_exponent"]["n"] == 72


@pytest.mark.parametrize("site", ("R", "P", "B_upper", "D"))
def test_the_serif_class_turns_its_bowls_earlier_than_any_sans_class(rows, site):
    """The reading the probe was registered for: on the outer top, the serif
    class's level share stands under every sans class's."""
    classes = rows[f"{site}_bowl_outer_top_straight_over_reach"]["classes"]
    assert classes["serif"]["mean"] < min(classes[k]["mean"] for k in SANS)


@pytest.mark.parametrize("site", GLYPHS)
def test_a_counter_contour_reads_squarer_than_the_outer_one(rows, site):
    """The counter's quarter is squarer than the outer contour's in every
    class: the stroke thickens as it turns, so the inner edge turns later."""
    outer = (f"{site}_bowl_outer_top_exponent" if site != "B_lower"
             else f"{site}_bowl_outer_bottom_exponent")
    inner = (f"{site}_bowl_counter_top_exponent" if site != "B_lower"
             else f"{site}_bowl_counter_bottom_exponent")
    for klass, cell in rows[outer]["classes"].items():
        assert rows[inner]["classes"][klass]["mean"] > cell["mean"], klass
