"""How far the k's and K's arm reaches against the leg.

``tools/measure_arm_reach.py`` reads, on each face's overlap-removed outline,
the rightmost x the outline reaches from 0.85 of the reference line (the
x-height for k, the cap height for K) up to the ink top -- the arm's end --
and from the ink bottom up to 0.15 of it -- the leg's end -- both from the
ink left, and lands the arm's reach over the leg's.  These tests hold the
instrument on a drawn polygon, our own builds' reading through it, and the
landed rows' shape.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_arm_reach as probe_mod  # noqa: E402


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "arm-reach"}


def test_the_probe_lands_its_rows(rows):
    """Two FREE rows over every population face (2026-12-14)."""
    assert set(rows) == set(probe_mod.LANDED)
    for measure, row in rows.items():
        assert row["verdict"] == "FREE", measure
        assert row["n"] == 72, measure
        assert set(row["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}, measure


def test_the_population_ends_the_arm_short_of_the_leg(rows):
    """Every class's mean arm ends inboard of its leg, and the k's grotesque
    column stands 0.958 (sd 0.016, n 15), where our builds end the arm level
    with the leg."""
    for measure, row in rows.items():
        for klass, cell in row["classes"].items():
            assert cell["mean"] < 0.99, (measure, klass)
    grotesque = rows["k_arm_reach_over_leg_reach"]["classes"]["sans/grotesque"]
    assert grotesque["mean"] == pytest.approx(0.9578, abs=0.0005)
    assert grotesque["n"] == 15


def _k(arm_right: float, leg_right: float):
    """A k drawn as polygons: a stem 0-80 up to 700, an arm whose top edge
    on the x-height (500) runs out to ``arm_right``, a leg whose foot on the
    baseline runs out to ``leg_right``."""
    stem = [(0, 0), (80, 0), (80, 700), (0, 700)]
    arm = [(60, 200), (arm_right - 90, 500), (arm_right, 500), (90, 260)]
    leg = [(60, 300), (leg_right - 90, 0), (leg_right, 0), (90, 240)]
    contours = [stem, arm, leg]
    xs = [x for c in contours for x, _y in c]
    ys = [y for c in contours for _x, y in c]
    return SimpleNamespace(contours=contours,
                           bounds=(min(xs), min(ys), max(xs), max(ys)))


@pytest.mark.parametrize("arm_right, leg_right", [(400, 400), (380, 400), (410, 400)])
def test_the_instrument_reads_a_drawn_reach(arm_right, leg_right):
    """The arm's corner on the x-height is read where it stands, not at the
    nearest scanline below it."""
    got = probe_mod.reaches(_k(arm_right, leg_right), 500.0)
    assert got is not None
    arm, leg, width = got
    assert arm == pytest.approx(arm_right)
    assert leg == pytest.approx(leg_right)
    assert width == pytest.approx(max(arm_right, leg_right))


def test_our_arm_reads_level_with_the_leg():
    """The arm's cut corner stands on the body's right limit, as the leg's
    does.  The arm's end is authored a lattice step inboard of the limit,
    where its level cut face would cross the limit, so the resolver brings
    it further in until the face's corner lands on the limit, and the row
    reads 1 (neutral-grotesque, renderer grotesque, its own seed)."""
    got = probe_mod.read_build("neutral-grotesque", "grotesque")
    for measure in probe_mod.LANDED:
        assert got[measure] == pytest.approx(1.0, abs=0.0005), measure
