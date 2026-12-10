"""The centreline locator, its geometry, and the refusal it recorded.

The locator was REFUSED at its control, so there is no population row to test
and no ledger value to check.  What is testable is the part a next design
would build on: that the medial axis this module extracts is the medial axis,
that the module states the bar it was refused by, and that the refusal is on
the six rows in the ledger's own structured channel.

The control itself is not run here: it builds four genomes, which is a tool's
job (``python tools/measure_centreline_node.py``), not a fast test's.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


@pytest.fixture(scope="module")
def probe():
    """The module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_centreline_node                            # noqa: E402

    return measure_centreline_node


def test_a_bar_thins_to_its_own_centreline(probe):
    """A thick bar's medial axis is one pixel down its middle."""
    mask = np.zeros((40, 80), bool)
    mask[15:25, 10:70] = True

    axis = probe.thin(mask)

    rows, cols = np.nonzero(axis)
    assert rows.size, "a bar has an axis"
    assert set(rows) <= {19, 20}, "one pixel high, at the bar's own middle"
    assert cols.min() <= 20 and cols.max() >= 60, "and it runs the bar's length"
    assert probe.forks(axis) == [], "a bar does not fork"


def test_a_tee_forks_once_where_its_two_bars_cross(probe):
    """Three limbs meet at one fork, and the fork is where they meet."""
    mask = np.zeros((60, 60), bool)
    mask[25:35, 5:55] = True                 # the cross bar
    mask[25:55, 25:35] = True                # the stem, hanging from it

    axis = probe.thin(mask)
    found = probe.forks(axis)

    assert len(found) == 1, found
    row, col = found[0]
    assert abs(row - 29.5) <= 3.0 and abs(col - 29.5) <= 3.0, found


def test_pruning_removes_a_spur_and_the_fork_it_made(probe):
    """A short spur is the raster's noise; erosion takes it and its fork."""
    mask = np.zeros((60, 60), bool)
    mask[25:35, 5:55] = True
    mask[19:35, 25:35] = True                # a six-pixel spur upwards

    axis = probe.thin(mask)
    assert probe.forks(axis), "the spur makes a fork before pruning"
    assert probe.forks(probe.prune(axis, 12)) == [], "and none after"


def test_the_bar_and_the_sites_are_declared_before_any_reading(probe):
    """The bar is 2 degrees, and it is stated, not implied."""
    assert probe.CONTROL_TOL == 2.0
    assert probe.METHOD.strip()
    assert set(probe.DECLARED) == {site[0] for site in probe.SITES}
    assert set(probe.SETTLES) == set(probe.DECLARED)


def test_the_control_refused_every_site_on_every_house(probe):
    """The recorded control, read against the recorded bar."""
    misses = []
    for house, sites in probe.CONTROL.items():
        for key, (fork, cross) in sites.items():
            for got in (fork, cross):
                if got is not None:
                    misses.append(probe._delta(got, probe.DECLARED[key]))
    assert misses, "the control read something"
    assert min(misses) > probe.CONTROL_TOL, \
        "not one reading came inside the bar, which is why nothing landed"


def test_the_probe_lands_no_row_and_is_not_in_the_registry(probe):
    """A module that lands no row is not part of the artifact's derivation."""
    import probe as probe_base                                # noqa: E402

    assert probe.PROBE.landed == ()
    assert probe.PROBE.module not in {spec.module
                                      for spec in probe_base.PROBES}


def test_the_six_seeds_carry_the_rounds_refusal():
    """The numbers live in the ledger's own structured channel, not in prose."""
    from phene_type.schema.loader import load_corpus

    rows = load_corpus(ROOT / "corpus").observations
    for key in ("Q_tail_joint_angle", "g_ear_root_angle", "g_link_top_angle",
                "g_link_foot_angle", "six_joint_angle", "nine_joint_angle"):
        row = rows.get(key)
        assert row is not None and row.kind == "seed", key
        refusal = row.refused
        assert refusal is not None, key
        text = (refusal.gate or refusal.reason or "")
        assert "centreline" in text, key
