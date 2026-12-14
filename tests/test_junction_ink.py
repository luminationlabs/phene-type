"""Which stroke narrows where strokes meet, and by how much.

``tools/measure_junction_ink.py`` finds a node on the outline's ridge, pairs
the arms leaving it into strokes passing through it and strokes ending at
it, and reads each stroke's width square to its course out to 3 stems, over
the stroke's own plain run.  Its decision rule was committed before the
population was read: per style class, N is the control's reading (a plain
stem's least width over the same window) less a stroke's least width ratio;
a crossing's strokes hold their width at N <= 0.03, a stroke narrows at
N >= 0.06, and between the two the reading is inconclusive.  The rows carry
class means, which is what these tests read.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DECIDING = ("sans/grotesque", "sans/humanist")
HOLD, NARROW = 0.03, 0.06


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "junction-ink"}


def _n(rows, measure, klass):
    control = rows["l_stem_least_width_ratio"]["classes"][klass]["mean"]
    return control - rows[measure]["classes"][klass]["mean"]


def test_the_probe_lands_its_rows(rows):
    """Fifty-two rows; the t's and f's crossings, the k's and K's arms, the
    R's leg and the E's and F's tee densities are read on too few faces to
    clear the population bar."""
    assert len(rows) == 52
    assert rows["B_waist_fork_density_ratio"]["n"] == 72
    assert rows["R_leg_root_density_ratio"]["n"] == 71
    assert rows["x_cross_density_ratio"]["n"] == 69
    assert rows["X_cross_density_ratio"]["n"] == 70
    assert rows["plus_cross_stem_least_width_ratio"]["n"] == 64
    assert rows["four_cross_stem_least_width_ratio"]["n"] == 51
    assert "t_cross_stem_least_width_ratio" not in rows
    for measure in ("R_leg_root_h_over_ink_width", "R_leg_root_v_over_cap_height",
                    "R_leg_root_gap_over_cap_stem"):
        assert rows[measure]["n"] == 71, measure


def test_the_r_leg_roots_off_its_bowl_further_out_in_a_grotesque(rows):
    """Sixth amendment (2026-12-13): where the R's leg leaves its bowl.  The
    grotesque class roots it furthest from the stem, the serif class
    nearest, in the ink width and in capital stems alike."""
    h = rows["R_leg_root_h_over_ink_width"]["classes"]
    gap = rows["R_leg_root_gap_over_cap_stem"]["classes"]
    for cells in (h, gap):
        assert cells["sans/grotesque"]["mean"] == max(c["mean"] for c in cells.values())
        assert cells["serif"]["mean"] < cells["sans/geometric"]["mean"]
    assert gap["sans/grotesque"]["mean"] == pytest.approx(2.956, abs=0.001)
    assert gap["serif"]["mean"] == pytest.approx(2.159, abs=0.001)


def test_the_control_reads_a_plain_stem_as_plain(rows):
    """The least-of-a-window statistic on a stem that meets nothing."""
    for measure in ("l_stem_least_width_ratio", "I_stem_least_width_ratio"):
        for klass, cell in rows[measure]["classes"].items():
            assert cell["mean"] >= 0.995, (measure, klass, cell)


@pytest.mark.parametrize("site", ("four_cross_stem", "four_cross_bar",
                                  "plus_cross_stem", "plus_cross_bar"))
def test_a_square_crossing_holds_both_strokes(rows, site):
    """The rule's reading at the 4's and the plus's crossings: N at most
    0.03 on both strokes in the deciding classes."""
    for klass in DECIDING:
        assert _n(rows, f"{site}_least_width_ratio", klass) <= HOLD, klass


@pytest.mark.parametrize("site", ("x_cross_down", "x_cross_up"))
def test_the_x_crossing_reads_inconclusive(rows, site):
    """The x's diagonals narrow toward their crossing by more than the hold
    threshold and less than the narrowing one, in both deciding classes."""
    for klass in DECIDING:
        n = _n(rows, f"{site}_least_width_ratio", klass)
        assert HOLD < n < NARROW, (klass, n)


@pytest.mark.parametrize("site", ("T_tee_attaching", "H_tee_left_attaching",
                                  "H_tee_right_attaching", "E_tee_through",
                                  "H_tee_left_through", "h_branch_through",
                                  "k_branch_through"))
def test_a_straight_stroke_at_a_tee_keeps_its_width(rows, site):
    """The T's stem under its bar, the H's bar at its stems, and every stem a
    stroke meets read their plain width in every sans class."""
    for klass in ("sans/geometric", "sans/grotesque", "sans/humanist"):
        assert rows[f"{site}_least_width_ratio"]["classes"][klass]["mean"] >= 0.985


def test_the_arch_thins_where_it_leaves_its_stem(rows):
    """The h's arch is the one stroke read here that narrows at its node."""
    for klass in DECIDING:
        assert _n(rows, "h_branch_attaching_least_width_ratio", klass) >= NARROW


def test_square_and_oblique_crossings_do_not_overlap_in_angle(rows):
    """The 4's and the plus's strokes cross within 1.4 degrees of square on
    every face; the x's and the X's never come within 5 degrees of it."""
    square = min(rows[m]["min"] for m in ("four_cross_angle_deg", "plus_cross_angle_deg"))
    oblique = max(rows[m]["max"] for m in ("x_cross_angle_deg", "X_cross_angle_deg"))
    assert square > 88.6 and oblique < 85.0


def test_the_straight_tees_stand_square(rows):
    """The T's, E's, F's and H's ending strokes meet their through strokes
    within a degree of square on every face: inside the square side of the
    crossings' gap (the 4's least, 88.696)."""
    for site in ("T_tee", "E_tee", "F_tee", "H_tee_left", "H_tee_right"):
        assert rows[f"{site}_angle_deg"]["min"] > 89.0, site
        assert rows[f"{site}_angle_deg"]["min"] > rows["four_cross_angle_deg"]["min"], site


def _band(cells):
    """The square crossings' band method over class cells: the lowest
    mean - 2 sd to the highest mean + 2 sd, clipped to the observed range,
    rounded outward to two places."""
    import math
    low = max(min(c["mean"] - 2 * c["sd"] for c in cells), min(c["min"] for c in cells))
    high = min(max(c["mean"] + 2 * c["sd"] for c in cells), max(c["max"] for c in cells))
    return (math.floor(low * 100 + 1e-9) / 100, math.ceil(high * 100 - 1e-9) / 100)


def test_the_oblique_crossing_band_is_read_off_its_rows(rows):
    """Section b's oblique-crossing band per class is the x's and the X's
    density rows under the square crossings' method (third amendment,
    2026-12-06), and every site it holds names its own row."""
    from phene_type.evaluate import junctions
    sites = ("x_cross_density_ratio", "X_cross_density_ratio")
    assert set(junctions.OBLIQUE_CROSS_SITES.values()) == set(sites)
    for klass, band in junctions.OBLIQUE_CROSS_BANDS.items():
        assert _band([rows[m]["classes"][klass] for m in sites]) == band, klass
    pooled = [{"mean": rows[m]["mean"], "sd": rows[m]["sd"], "min": rows[m]["min"],
               "max": rows[m]["max"]} for m in sites]
    assert _band(pooled) == junctions.OBLIQUE_CROSS_POOLED


def test_the_curve_limb_band_is_read_off_its_row(rows):
    """Section b's band for a straight limb leaving a curve per class is the
    R's leg-root density row under the square crossings' method (fourth
    amendment, 2026-12-06), and every site it holds names its own row."""
    from phene_type.evaluate import junctions
    row = "R_leg_root_density_ratio"
    assert set(junctions.CURVE_LIMB_SITES.values()) == {row}
    for klass, band in junctions.CURVE_LIMB_BANDS.items():
        assert _band([rows[row]["classes"][klass]]) == band, klass
    r = rows[row]
    assert _band([{"mean": r["mean"], "sd": r["sd"], "min": r["min"],
                   "max": r["max"]}]) == junctions.CURVE_LIMB_POOLED


def test_the_tangential_fork_band_is_read_off_its_row(rows):
    """Section b's band for two curved strokes parting along a shared run per
    class is the B's waist-fork density row under the square crossings'
    method (fifth amendment, 2026-12-06), and every site it holds names its
    own row."""
    from phene_type.evaluate import junctions
    row = "B_waist_fork_density_ratio"
    assert set(junctions.TANGENTIAL_FORK_SITES.values()) == {row}
    for klass, band in junctions.TANGENTIAL_FORK_BANDS.items():
        assert _band([rows[row]["classes"][klass]]) == band, klass
    r = rows[row]
    assert _band([{"mean": r["mean"], "sd": r["sd"], "min": r["min"],
                   "max": r["max"]}]) == junctions.TANGENTIAL_FORK_POOLED
